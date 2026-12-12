# 11강. [실전 프로젝트 4] Java/Spring (`beancafe-core`) 하네스 풀세트

> **프로젝트 목표**: 지금까지 Java & Spring 강의에서 직접 키워 온 **`beancafe-core` (Java 21 + Spring Boot + Gradle + JUnit 5)** 프로젝트에 Claude Code 하네스 풀세트(`CLAUDE.md` + `.claude/rules/spring-di.md` + `spring-reviewer` + Gradle `Stop` Hook)를 장착하고, 새 할인 정책 기능을 **설계 → TDD → 싱글톤 동시성 버그 적발 → 수정 → `./gradlew test` 통과**까지 실전 완주합니다.

---

## 1. Spring 백엔드 프로젝트에서 AI가 가장 자주 치는 사고 4가지

Java/Spring 프로젝트는 Python 스크립트보다 아키텍처 규칙이 까다롭기 때문에, 하네스 없이 AI에게 맡기면 아래 4가지 사고가 반복됩니다.

| 사고 유형 | AI가 흔히 짜는 잘못된 코드 | Spring 실무에 치명적인 이유 |
| :--- | :--- | :--- |
| **① 싱글톤 빈에 상태 필드 추가** | `private int lastDiscount;`를 `@Component` 필드에 선언 | 멀티스레드 환경에서 **회원 A의 할인 금액이 회원 B에게 섞이는 대형 장애** (Spring 기본편 5강!) |
| **② DIP 위반 (`new` 직접 생성)** | `OrderServiceImpl` 안에서 `new RateDiscountPolicy()` 호출 | 스프링 컨테이너·DI·테스트 대역 교체가 모두 깨짐 |
| **③ 필드 주입 `@Autowired` 남발** | `@Autowired private MemberRepository repo;` | `final` 불변성 상실 + 순수 단위 테스트 불가 |
| **④ `@SpringBootTest` 남발** | 단순 계산 로직에도 스프링 컨테이너 전체 기동 | 테스트 1회 실행에 15초씩 걸려 **Stop Hook과 TDD 피드백 루프가 느려짐** |

```mermaid
flowchart TB
    CC["🛠️ Claude Code<br/>(beancafe-core 세션)"]
    CC --> R1["📘 CLAUDE.md + .claude/rules/spring-di.md<br/>Java 21 · private final · 무상태 싱글톤 규칙"]
    CC --> R2["🔒 .claude/settings.json<br/>./gradlew test* allow / application-prod.yml deny"]
    CC --> R3["🛡️ spring-reviewer Subagent<br/>싱글톤 공유 필드 · DIP · @Transactional 독립 감사"]
    CC --> R4["🚦 Stop Hook (verify_gradle.sh)<br/>./gradlew test 실패 시 완료 보고 차단 (exit 2)"]
```

---

## 2. Step 1 — `beancafe-core` 전용 하네스 4종 파일 복사·적용하기

### ① 경로 한정 규칙 (`.claude/rules/spring-di.md`)
`src/main/java/` 아래 자바 파일을 건드릴 때만 자동으로 로드됩니다.

```markdown
<!-- .claude/rules/spring-di.md -->
---
paths:
  - "src/main/java/**/*.java"
---

# BeanCafe Spring 백엔드 코딩 규칙
1. **생성자 주입 + 불변성**: 모든 스프링 빈 의존성은 `private final` 필드 + 생성자 주입만 사용한다. (`@Autowired` 필드 주입 금지)
2. **싱글톤 무상태(Stateless)**: `@Component`, `@Service`, `@Repository` 클래스에 요청별로 값이 바뀌는 인스턴스 필드를 절대 선언하지 않는다.
3. **DIP 준수**: `order` 패키지는 `DiscountPolicy` 인터페이스에만 의존하며 구현체를 `new`로 직접 생성하지 않는다.
4. **빠른 단위 테스트 우선**: 순수 도메인/정책 로직 테스트는 `@SpringBootTest` 없이 순수 JUnit 5 + AssertJ로 작성한다.
```

### ② Spring 전용 감사관 서브에이전트 (`.claude/agents/spring-reviewer.md`)
```markdown
<!-- .claude/agents/spring-reviewer.md -->
---
name: spring-reviewer
description: Java/Spring 변경사항(git diff)에서 싱글톤 공유 상태, DIP 위반, 필드 주입, 테스트 약화를 독립적으로 감사합니다.
tools: Read, Grep, Glob, Bash(git diff*), Bash(git status)
model: sonnet
---

당신은 15년 차 Java/Spring 백엔드 아키텍트입니다.
코드를 수정하지 말고 `git diff`와 변경된 자바 파일만 읽어 아래 4가지를 엄격히 검사하세요.

## 필수 체크리스트
1. **싱글톤 상태 오염**: `@Component`/`@Service` 클래스에 `final`이 아닌 가변 필드가 추가되었는가?
2. **DI/DIP 위반**: 서비스 계층에서 구현체를 `new`로 생성하거나 `@Autowired` 필드 주입을 썼는가?
3. **경계값·오버플로**: 금액 계산에서 음수 가격, 0원, `BASIC` 등급, 정수 나눗셈 버림 오차가 고려되었는가?
4. **테스트 신뢰성**: 기존 테스트를 삭제하거나 `@Disabled`로 우회하지 않았는가?

결과는 `[CRITICAL]`, `[WARNING]`, `[PASS]`로 구분해 파일명:줄번호와 함께 보고하세요.
```

### ③ Gradle `Stop` Hook 스크립트 (`.claude/hooks/verify_gradle.sh`)
```bash
# .claude/hooks/verify_gradle.sh
#!/usr/bin/env bash
set -euo pipefail

INPUT=$(cat)
STOP_ACTIVE=$(echo "$INPUT" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("stop_hook_active", False))')
if [[ "$STOP_ACTIVE" == "True" ]]; then
  exit 0
fi

# 자바 소스나 테스트에 변경이 있을 때만 Gradle 테스트 실행
if ! git diff --name-only HEAD | grep -qE '\.(java|gradle|kts)$'; then
  exit 0
fi

if ! ./gradlew test --console=plain --quiet >&2; then
  echo "[STOP GATE] ./gradlew test가 실패했습니다! 컴파일/테스트 오류를 모두 수정한 뒤 보고하세요." >&2
  exit 2
fi
```

### ④ `.claude/settings.json` 연결
```json
{
  "permissions": {
    "allow": [
      "Read",
      "Glob",
      "Grep",
      "Bash(./gradlew test*)",
      "Bash(./gradlew compileJava*)",
      "Bash(git status)",
      "Bash(git diff*)"
    ],
    "deny": [
      "Read(./.env)",
      "Read(./src/main/resources/application-prod*)",
      "Edit(./src/main/resources/application-prod*)",
      "Bash(rm -rf *)"
    ]
  },
  "hooks": {
    "Stop": [
      {
        "hooks": [
          { "type": "command", "command": "bash .claude/hooks/verify_gradle.sh" }
        ]
      }
    ]
  }
}
```

---

## 3. Step 2 — 실전 기능 구현: `TieredVipDiscountPolicy` (완전 Java 21 코드)

**요구사항**: 기존 `DiscountPolicy` 인터페이스를 유지하면서, `VIP` 회원이 **50,000원 이상 주문하면 15% 할인, 50,000원 미만이면 10% 할인**, `BASIC` 회원은 0원 할인하는 `TieredVipDiscountPolicy`를 추가합니다.

### ① 구현 클래스 (`TieredVipDiscountPolicy.java`)
```java
package spring.beancafecore.discount;

import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Component;
import spring.beancafecore.member.Grade;
import spring.beancafecore.member.Member;

@Component
@Qualifier("tieredVipDiscountPolicy")
public class TieredVipDiscountPolicy implements DiscountPolicy {

    private static final int HIGH_ORDER_THRESHOLD = 50_000;
    private static final int STANDARD_VIP_PERCENT = 10;
    private static final int HIGH_VIP_PERCENT = 15;

    @Override
    public int discount(Member member, int price) {
        if (member == null) {
            throw new IllegalArgumentException("회원 정보는 null일 수 없습니다.");
        }
        if (price < 0) {
            throw new IllegalArgumentException("주문 금액은 음수일 수 없습니다: " + price);
        }
        if (member.getGrade() != Grade.VIP) {
            return 0;
        }
        int rate = (price >= HIGH_ORDER_THRESHOLD) ? HIGH_VIP_PERCENT : STANDARD_VIP_PERCENT;
        return price * rate / 100;
    }
}
```

### ② 순수 JUnit 5 단위 테스트 (`TieredVipDiscountPolicyTest.java`)
스프링 컨테이너를 띄우지 않아 **0.05초 만에 실행**됩니다!

```java
package spring.beancafecore.discount;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import spring.beancafecore.member.Grade;
import spring.beancafecore.member.Member;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class TieredVipDiscountPolicyTest {

    private final DiscountPolicy discountPolicy = new TieredVipDiscountPolicy();

    @Test
    @DisplayName("VIP 회원이 50,000원 미만 주문 시 10% 할인이 적용된다")
    void vipUnderThresholdGets10Percent() {
        Member vip = new Member(1L, "김자바", Grade.VIP);
        int discount = discountPolicy.discount(vip, 30_000);
        assertThat(discount).isEqualTo(3_000);
    }

    @Test
    @DisplayName("VIP 회원이 정확히 50,000원 이상 주문 시 15% 할인이 적용된다")
    void vipAtOrOverThresholdGets15Percent() {
        Member vip = new Member(1L, "김자바", Grade.VIP);
        int discount = discountPolicy.discount(vip, 50_000);
        assertThat(discount).isEqualTo(7_500);
    }

    @Test
    @DisplayName("BASIC 회원은 50,000원 이상 주문해도 할인 금액이 0원이다")
    void basicGetsNoDiscount() {
        Member basic = new Member(2L, "이초보", Grade.BASIC);
        int discount = discountPolicy.discount(basic, 60_000);
        assertThat(discount).isZero();
    }

    @Test
    @DisplayName("주문 금액이 음수이거나 회원이 null이면 예외가 발생한다")
    void invalidInputsThrowException() {
        Member vip = new Member(1L, "김자바", Grade.VIP);
        assertThatThrownBy(() -> discountPolicy.discount(vip, -1_000))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> discountPolicy.discount(null, 10_000))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
```

---

## 4. Step 3 — 실전 터미널 세션 로그 (`spring-reviewer`가 장애를 막는 순간!)

```text
[Turn 1 — Plan Mode]
나: @src/main/java/spring/beancafecore/discount/ 폴더 구조를 보고
    VIP 50,000원 이상 15%, 미만 10% 할인 정책(TieredVipDiscountPolicy) 추가 계획을 세워줘.
    기존 OrderServiceImpl에 빈 충돌이 나지 않도록 @Qualifier 전략도 포함해줘.
AI: 기존 Fix/Rate 빈과 충돌하지 않도록 @Qualifier("tieredVipDiscountPolicy")를 부여하고,
    순수 JUnit 5 단위 테스트 4건을 먼저 작성하는 계획을 제안합니다.

[Turn 2 — 구현 중 AI가 실수로 상태 필드를 넣었다고 가정!]
(가정: AI가 로깅용으로 `private int lastCalculatedDiscount;` 필드를 클래스에 선언함)
AI: TieredVipDiscountPolicy 구현과 단위 테스트를 마쳤습니다. ./gradlew test 통과!

[Turn 3 — spring-reviewer 독립 감사 호출]
나: spring-reviewer 서브에이전트로 현재 git diff를 감사해줘.
AI: [spring-reviewer 리포트]
    🚨 [CRITICAL] TieredVipDiscountPolicy.java:14
       싱글톤 @Component 빈에 가변 인스턴스 필드(`private int lastCalculatedDiscount`)가 선언됨!
       동시 요청 시 다른 회원의 할인 금액이 오염되는 스레드 안전성 장애가 발생합니다.
       → 즉시 해당 필드를 제거하고 지역 변수만 사용하세요.
    ✅ [PASS] @Qualifier 부여로 기존 빈 충돌 방지, 순수 단위 테스트 경계값 4건 우수.

[Turn 4 — 즉시 수정 + Stop Hook 자동 게이트 통과]
나: spring-reviewer의 CRITICAL 지적을 반영해 수정하고 마무리해줘.
AI: lastCalculatedDiscount 필드 제거 → Stop Hook 자동 실행: `./gradlew test --console=plain --quiet` (EXIT 0)
    → 최종 완료 보고!
```

---

## 🔬 심화 학습 (Deep Dive): Spring 프로젝트에서 Stop Hook을 빠르게 유지하는 2가지 비결

Spring Boot 프로젝트에서 `./gradlew test`가 1분씩 걸린다면 매 턴마다 `Stop` Hook이 너무 느려집니다. 실무에서는 아래 2가지로 **3~5초 이내 피드백 루프**를 유지합니다.

1. **단위 테스트 vs 통합 테스트 태그 분리 (`@Tag("integration")`)**:
   - 로컬 `Stop` Hook에서는 빠른 순수 단위 테스트(`./gradlew test --exclude-task integrationTest`)만 3초 안에 돌리고,
   - 무거운 `@SpringBootTest` + DB 통합 테스트는 PR 전 `/pr-ready` 스킬이나 GitHub Actions CI에서 돌립니다.
2. **Gradle 데몬 + `--console=plain --quiet` 옵션**:
   - 애니메이션 진행 바(`=====> 80%`) 출력은 LLM 토큰만 수천 개 낭비합니다. `--console=plain --quiet`를 붙이면 실패한 스택 트레이스 몇 줄만 깔끔하게 출력되어 **속도와 토큰을 동시에 절약**합니다!

---

## 📝 11강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 내 로컬 `beancafe-core` 저장소에 `.claude/rules/spring-di.md`, `.claude/agents/spring-reviewer.md`, `.claude/hooks/verify_gradle.sh`를 실제로 추가해 보세요.
2. `chmod +x .claude/hooks/verify_gradle.sh` 후 Claude Code에서 `TieredVipDiscountPolicy`를 구현하고 `spring-reviewer`로 감사를 받아 보세요!

### 퀴즈
> **Q1.** Spring Boot 프로젝트의 `Stop` Hook에서 `./gradlew test` 대신 `./gradlew test --console=plain --quiet`를 사용하고, 순수 단위 테스트를 `@SpringBootTest`보다 우선 권장하는 이유는 무엇일까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>1) <code>--console=plain --quiet</code>는 불필요한 진행률 바 로그를 없애 <strong>LLM 컨텍스트 토큰 낭비를 줄이고</strong> 실패 원인만 선명하게 전달합니다.<br/>
2) 순수 JUnit 5 단위 테스트는 스프링 컨테이너 기동 없이 <strong>수십 밀리초 만에 끝나므로</strong> Stop Hook과 TDD 피드백 루프가 끊기지 않고 쾌적하게 돌아갑니다.</p>
</details>
