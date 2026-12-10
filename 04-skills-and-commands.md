# 4강. Skills & 커스텀 명령어로 업무 표준화

> **학습 목표**: 매일 반복해서 입력하는 긴 프롬프트(PR 작성, 커밋 메시지 생성, TDD 사이클, 코드 리뷰)를 **`.claude/skills/<이름>/SKILL.md`**로 패키지화해 슬래시 명령어 한 방에 실행하는 방법을 익힙니다.

---

## 1. 왜 `CLAUDE.md` 대신 Skill을 쓸까?

매번 PR을 올릴 때마다 *"diff 확인하고, 변경 요약·테스트 결과·리스크를 표로 정리해서 PR 설명 써줘"*라고 치고 있다면 시간 낭비입니다. 그렇다고 이 모든 절차를 `CLAUDE.md`에 다 때려 넣으면 어떻게 될까요?

- `CLAUDE.md`가 비대해져 매 턴마다 불필요한 토큰을 낭비합니다.
- 평소 코드 짤 때도 PR 양식 지침이 컨텍스트를 오염시킵니다.

**Skill**은 **"필요할 때만 꺼내 쓰는 업무 매뉴얼(SOP)"**입니다. 평소에는 이름과 한 줄 설명(`description`)만 가볍게 올려두고, 사용자가 `/pr-draft`를 호출하거나 관련 상황이 왔을 때만 본문을 읽어 들입니다(**Progressive Disclosure, 점진적 공개**).

```text
.claude/
└── skills/
    ├── pr-draft/
    │   └── SKILL.md          # /pr-draft 로 실행
    ├── tdd-feature/
    │   ├── SKILL.md          # /tdd-feature 로 실행
    │   └── checklist.md      # 필요할 때만 참조하는 보조 체크리스트
    └── bug-triage/
        └── SKILL.md          # /bug-triage 로 실행
```

---

## 2. 실전 Skill 만들기 ①: `/tdd-feature` (TDD 자동 사이클)

`SKILL.md`는 상단 **YAML 프론트매터(메타데이터)**와 하단 **실행 절차(Markdown)**로 구성됩니다. 사용자가 뒤에 넘긴 인자는 **`$ARGUMENTS`** 자리에 그대로 들어옵니다!

```markdown
<!-- .claude/skills/tdd-feature/SKILL.md -->
---
name: tdd-feature
description: 새 기능을 Red-Green-Refactor TDD 사이클로 안전하게 구현할 때 사용합니다.
argument-hint: "<구현할 기능 설명 또는 이슈 번호>"
allowed-tools: Read, Glob, Grep, Edit, Write, Bash(./gradlew test*), Bash(pytest*)
---

# TDD 기능 구현 워크플로우

요청된 기능: **$ARGUMENTS**

아래 4단계를 순서대로 엄격히 수행하라. 단계를 건너뛰지 말 것!

## 1단계: 요구사항 & 경계값 정리
- 구현 전 정상 케이스 2개와 예외/경계 케이스 2개를 표로 작성한다.

## 2단계: Red (실패하는 테스트 먼저 작성)
- 프로덕션 코드를 수정하기 전에 테스트 파일부터 작성한다.
- 테스트를 실행해 **의도한 이유로 실패함**을 확인하고 로그를 보여준다.

## 3단계: Green (테스트를 통과시키는 최소 구현)
- 테스트가 모두 통과하도록 프로덕션 코드를 구현한다.
- 기존 테스트 포함 전체 테스트를 돌려 회귀(Regression)가 없는지 확인한다.

## 4단계: Refactor (리팩토링 + 재검증)
- 중복 로직, 매직 넘버, 불명확한 변수명을 정리한다.
- 리팩토링 후 테스트를 한 번 더 실행해 ALL PASS를 확인하고 요약 보고한다.
```

### 실행 방법
```text
> /tdd-feature VIP 회원이 50,000원 이상 주문 시 추가 5% 중복 할인을 적용한다
```

단 한 줄로 **경계값 분석 → 실패 테스트 → 구현 → 리팩토링 → 전체 회귀 테스트**까지 표준 품질이 매번 똑같이 재현됩니다!

---

## 3. 실전 Skill 만들기 ②: `/pr-ready` (PR 전 셀프 점검 + PR 본문 생성)

```markdown
<!-- .claude/skills/pr-ready/SKILL.md -->
---
name: pr-ready
description: 현재 브랜치의 변경사항을 점검하고 테스트 통과 여부를 확인한 뒤 PR 설명 초안을 작성합니다.
disable-model-invocation: true
---

# PR 제출 전 최종 점검

1. `git diff main...HEAD --stat`으로 변경된 파일 목록을 확인한다.
2. 아래 위험 항목이 diff에 포함되었는지 검사한다:
   - 하드코딩된 API 키, 비밀번호, `.env` 변경
   - `System.out.println` 또는 `print()` 임시 디버그 코드
   - `@Disabled` / `skip`으로 우회한 테스트
3. 프로젝트 테스트 명령어를 실행한다. 실패 시 PR 초안을 만들지 말고 실패 원인만 보고한다.
4. 모든 점검을 통과하면 아래 양식으로 PR 설명을 작성한다:
   - **변경 목적 (Why)**
   - **핵심 변경 사항 (What)**
   - **검증 방법 & 테스트 결과 (How)**
   - **리뷰어가 특히 봐야 할 파일 Top 2**
```

- **`disable-model-invocation: true`**: PR 작성이나 배포처럼 **에이전트가 혼자 멋대로 호출하면 안 되고, 오직 사람이 `/pr-ready`라고 직접 쳤을 때만 실행**하도록 잠그는 매우 중요한 옵션입니다!

---

## 🔬 심화 학습 (Deep Dive): 프론트매터 핵심 옵션 & Skill vs `CLAUDE.md` 설계 기준

`SKILL.md`의 프론트매터에서 실무에 가장 자주 쓰이는 옵션 5가지를 정리해 둡니다.

| 프론트매터 키 | 역할 | 실무 활용 팁 |
| :--- | :--- | :--- |
| `name` | 슬래시 명령어 이름 (`/name`) | 소문자 + 하이픈(`-`) 사용 (예: `db-migration`) |
| `description` | 에이전트가 언제 이 스킬을 꺼낼지 판단하는 기준 | **"무엇을 할 때 사용"**을 명확히 적어야 자동 트리거가 정확함 |
| `allowed-tools` | 이 스킬 실행 중 허용할 도구 범위 | 리뷰 전용 스킬은 `Read, Grep, Glob`만 허용해 수정 사고 차단 |
| `disable-model-invocation` | `true`면 사람 직접 호출만 허용 | 배포·릴리즈·PR 생성 등 부작용(Side-effect)이 있는 작업에 필수 |
| `context: fork` | 현재 대화를 오염시키지 않고 **격리된 하위 컨텍스트**에서 실행 | 대규모 조사·로그 분석 스킬에 적용하면 메인 대화가 깔끔하게 유지됨 |

### 어디에 적어야 할까? 1초 판별법
- **항상 매 턴마다 지켜야 하는 전역 규칙** (예: "Java 21 사용", "테스트 삭제 금지") → **`CLAUDE.md`**
- **특정 폴더 파일 고칠 때만 지켜야 하는 규칙** (예: "JPA Entity 규칙") → **`.claude/rules/`**
- **특정 작업 절차(Step 1 → 2 → 3)를 버튼처럼 반복 실행** (예: TDD, PR 작성, 장애 분석) → **`.claude/skills/`**

---

## 📝 4강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 연습 프로젝트에 `.claude/skills/commit-msg/SKILL.md`를 만들어 보세요.
   - `git diff --staged`를 읽고, Conventional Commits(`feat:`, `fix:`, `refactor:`) 형식으로 한국어 커밋 메시지 후보 3개를 제안하는 스킬로 구성해 보세요.
2. `claude` 안에서 `/commit-msg`를 실행해 결과를 확인해 보세요.

### 퀴즈
> **Q1.** "운영 서버 배포 전 체크 및 태그 푸시"처럼 위험한 부작용이 있는 Skill을 만들었습니다. Claude Code가 대화 도중 혼자 판단해서 이 스킬을 자동 실행하지 못하도록 막으려면 `SKILL.md` 프론트매터에 어떤 옵션을 추가해야 할까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p><strong><code>disable-model-invocation: true</code></strong>입니다. 이 옵션을 켜면 모델의 자동 호출이 차단되고, 오직 사용자가 <code>/스킬이름</code>을 명시적으로 입력할 때만 실행됩니다.</p>
</details>
