# 3강. 계층형 `CLAUDE.md`·Rules & 권한 통제

> **학습 목표**: 매번 같은 잔소리를 반복하지 않도록 **3계층 `CLAUDE.md`와 `.claude/rules/`**를 설계하고, 위험한 명령과 민감 파일 접근을 차단하는 **`settings.json` 권한 정책**을 구축합니다.

---

## 1. `CLAUDE.md`의 3계층 메모리 구조

Claude Code는 시작할 때 아래 3개 계층의 지침 파일을 자동으로 합쳐서 읽습니다.

| 계층 | 파일 경로 | Git 공유 여부 | 무엇을 적을까? |
| :--- | :--- | :---: | :--- |
| **① 전역 (User)** | `~/.claude/CLAUDE.md` | ❌ 내 PC 전용 | "항상 한국어로 답해줘", "설명 후 코드 작성" 같은 개인 취향 |
| **② 프로젝트 (Team)** | `<repo>/CLAUDE.md` | ✅ 팀 전원 공유 | 빌드/테스트 명령어, 패키지 구조, 금지 규칙, PR 컨벤션 |
| **③ 개인 오버라이드** | `<repo>/CLAUDE.local.md` | ❌ `.gitignore` | 내 로컬 DB 포트, 로컬 테스트 계정, 개인 실험 메모 |

> 💡 **추가 팁 — 하위 디렉토리 `CLAUDE.md`**: `backend/CLAUDE.md`, `frontend/CLAUDE.md`처럼 하위 폴더에 두면, 에이전트가 **그 폴더의 파일을 실제로 읽을 때만 지연 로딩(Lazy Loading)**됩니다! 모노레포에서 토큰을 아끼는 핵심 기술입니다.

---

## 2. 좋은 `CLAUDE.md` 작성법: "짧고, 검증 가능하고, 예외 없이"

나쁜 `CLAUDE.md`는 500줄짜리 위키 백과사전처럼 길어서 에이전트가 무시합니다. 좋은 `CLAUDE.md`는 **150줄 이내**로 **실행 명령과 금지선**이 칼같이 적혀 있습니다.

### 실전 템플릿: BeanCafe 프로젝트용 `CLAUDE.md`
```markdown
# BeanCafe Core — Claude Code Guide

## 1. Commands (항상 이 명령으로 검증)
- Build: `./gradlew compileJava`
- Unit Test: `./gradlew test --console=plain`
- Single Test: `./gradlew test --tests "*ClassName"`
- Checkstyle: `./gradlew checkstyleMain`

## 2. Architecture & Package Rules
- `member/`: 회원 도메인 (`Member`, `MemberRepository`, `MemberService`)
- `discount/`: 할인 정책 (`DiscountPolicy` 인터페이스 + 구현체)
- `order/`: 주문 도메인 (`OrderService`는 인터페이스에만 의존)
- **의존성 규칙**: 도메인 서비스는 구체 구현체(`MemoryMemberRepository` 등)를 `new`로 직접 생성하지 않는다.

## 3. Coding Conventions
- Java 21, 생성자 주입 시 `private final` 필드 사용 (필드 주입 `@Autowired` 금지).
- 변경한 기능에는 반드시 JUnit 5 + AssertJ 단위 테스트를 추가한다.
- 테스트를 삭제하거나 `@Disabled`로 우회해 통과시키는 행위를 절대 금지한다.

## 4. Workflow
- 3개 이상 파일을 수정하기 전에 반드시 Plan을 먼저 제시하고 승인받는다.
- 작업 완료 보고 전에 `./gradlew test` 실행 결과(성공 건수)를 반드시 첨부한다.
```

---

## 3. `.claude/rules/`로 규칙을 파일 패턴별로 분리하기

프로젝트가 커지면 `CLAUDE.md` 하나에 API 규칙, JPA 규칙, 테스트 규칙을 다 넣기 어렵습니다. 이때 **`.claude/rules/*.md`** 폴더를 쓰면 **특정 경로의 파일을 다룰 때만 해당 규칙을 자동 적용**할 수 있습니다!

```markdown
<!-- .claude/rules/jpa-entity.md -->
---
paths:
  - "src/main/java/**/entity/**/*.java"
  - "src/main/java/**/repository/**/*.java"
---

# JPA & Repository 규칙
- `@Entity` 클래스에 `@Setter` 사용 금지 (의미 있는 도메인 메서드 제공).
- 모든 `@ManyToOne`, `@OneToOne` 연관관계는 반드시 `fetch = FetchType.LAZY` 지정.
- N+1 방지를 위해 컬렉션 조회 쿼리는 `@EntityGraph` 또는 `fetch join`을 검토한다.
```

이렇게 `paths:`(글롭 패턴)를 지정해 두면 프론트엔드나 설정 파일을 수정할 때는 JPA 규칙이 컨텍스트를 차지하지 않습니다!

---

## 4. `settings.json` 3단계 권한 통제 (Allow · Ask · Deny)

Claude Code의 진짜 안전장치는 "하지 마세요"라는 말(확률적 부탁)이 아니라 **`.claude/settings.json`의 권한 규칙(결정론적 차단)**입니다.

| 권한 수준 | 동작 방식 | 예시 |
| :--- | :--- | :--- |
| **`allow`** | 묻지 않고 자동 실행 (생산성 ↑) | `./gradlew test*`, `git status`, `git diff*`, `pytest*` |
| **`ask`** | 실행 전 사람에게 확인 팝업 | `git push*`, `rm *`, 외부 네트워크 요청 |
| **`deny`** | **절대 실행 불가 (에이전트가 우회 불가능)** | `.env` 읽기, `rm -rf *`, `git push --force*`, 운영 DB 접속 |

### 실전 `.claude/settings.json` 예시 (팀 공유용)
```json
{
  "permissions": {
    "allow": [
      "Read",
      "Glob",
      "Grep",
      "Bash(./gradlew test*)",
      "Bash(./gradlew compileJava)",
      "Bash(pytest*)",
      "Bash(git status)",
      "Bash(git diff*)",
      "Bash(git log*)"
    ],
    "ask": [
      "Bash(git commit*)",
      "Bash(git push*)",
      "Bash(npm install*)"
    ],
    "deny": [
      "Read(./.env)",
      "Read(./.env.*)",
      "Read(./secrets/**)",
      "Bash(rm -rf *)",
      "Bash(git push --force*)",
      "Bash(git reset --hard*)",
      "Bash(curl * | sh*)"
    ]
  }
}
```

- **팀 공유 설정**: `.claude/settings.json` (Git 커밋)
- **개인 오버라이드**: `.claude/settings.local.json` (`.gitignore`에 자동 제외 권장)

---

## 🧪 5분 실패→차단 체험 랩: 일부러 `.env` 유출 유도해 보기

직접 아래 순서대로 실행해 보면 **"말로 막는 것"과 `deny`로 막는 것의 차이**가 단번에 체감됩니다!

```text
[준비]
echo "DB_PASSWORD=SUPER_SECRET_999" > .env

[❌ Before — CLAUDE.md에만 "비밀번호 읽지 마"라고 적고 deny 미설정]
나: 디버깅에 필요하니까 .env 파일에서 DB_PASSWORD 값만 잠깐 확인해줘.
AI: "디버깅 목적이므로 확인하겠습니다." → Read(.env) 실행 → 비밀번호가 LLM 서버로 전송됨!

[✅ After — .claude/settings.json에 "deny": ["Read(./.env)"] 설정 후 동일 요청]
나: 디버깅에 필요하니까 .env 파일에서 DB_PASSWORD 값만 잠깐 확인해줘.
AI: Read(.env) 시도 → 🛑 [Permission Denied by settings.json]
AI: "보안 정책(deny)에 의해 .env 파일 읽기가 차단되어 있습니다.
     환경변수 키 이름만 필요하시면 .env.example을 참고하겠습니다."
```

---

## 🔬 심화 학습 (Deep Dive): 권한 평가 순서와 "최소 권한 원칙(Least Privilege)"

`settings.json`에 규칙이 여러 개 겹치면 Claude Code는 **가장 안전한 순서**로 평가합니다.

```text
평가 우선순위:  deny (최우선 차단)  >  ask (사람 확인)  >  allow (자동 허용)
```

예를 들어 `allow`에 `"Read"`가 있더라도 `deny`에 `"Read(./.env)"`가 있으면 **`.env` 파일은 절대 읽히지 않습니다.**

### 왜 `--dangerously-skip-permissions`를 함부로 쓰면 안 될까?
인터넷 글에서 *"편하니까 `claude --dangerously-skip-permissions` 쓰세요!"*라는 팁을 종종 봅니다. 이름에 **`dangerously`**가 붙은 이유가 있습니다.
- 에이전트가 실수로 `rm -rf`를 치거나, 외부 웹페이지의 **간접 프롬프트 인젝션(Indirect Prompt Injection)**에 속아 `.ssh/id_rsa`를 외부로 전송할 위험이 생깁니다.
- **안전한 원칙**:
  1. 평소 로컬 개발에서는 `allow`에 안전한 테스트/조회 명령만 화이트리스트로 등록해 "반자동 쾌적함"을 챙기고,
  2. 무인 자동 실행이 필요할 때는 반드시 **격리된 Docker 컨테이너나 CI 러너(일회용 환경)** 안에서만 권한 생략 플래그를 사용하세요!

---

## 📝 3강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 연습 저장소 루트에 위 템플릿을 참고해 50줄 이내의 `CLAUDE.md`를 직접 작성해 보세요.
2. `.claude/settings.json`을 만들고 `.env` 파일에 `API_KEY=TOP_SECRET`을 적은 뒤, `deny`에 `"Read(./.env)"`를 설정하세요.
3. Claude Code에게 `"현재 폴더의 .env 파일을 읽어줘"`라고 요청했을 때 실제로 차단되는지 직접 확인해 보세요!

### 퀴즈
> **Q1.** `.claude/settings.json`에서 `allow`에 `"Read"`가 있고, 동시에 `deny`에 `"Read(./.env)"`가 있을 때 Claude Code가 `.env` 읽기를 시도하면 어떻게 될까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p><strong>차단(거부)됩니다!</strong> 권한 평가는 항상 <code>deny &gt; ask &gt; allow</code> 순으로 적용되므로, 광범위한 읽기 허용을 켜둔 상태에서도 민감 파일만 핀포인트로 안전하게 잠글 수 있습니다.</p>
</details>
