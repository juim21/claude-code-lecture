# 5강. Subagents & Worktree 병렬 AI 개발팀

> **학습 목표**: 한 명의 만능 에이전트에게 모든 일을 몰아줄 때 생기는 편향과 컨텍스트 폭발을 해결하기 위해 **`.claude/agents/` 커스텀 서브에이전트(기획·구현·리뷰·QA)**와 **`git worktree` 병렬 작업**으로 나만의 AI 개발팀을 구성합니다.

---

## 1. 왜 혼자 다 시키지 않고 "AI 개발팀"으로 쪼갤까?

똑같은 개발자가 코드도 짜고, 자기 코드 리뷰도 하고, 자기 QA도 하면 어떻게 될까요? **"내가 짠 코드는 맞겠지"**라는 확증 편향 때문에 버그를 못 찾습니다. AI도 똑같습니다!

- **같은 대화창에서 구현 + 리뷰를 시키면**: 방금 자기가 쓴 코드를 합리화하며 *"문제없어 보입니다"*라고 통과시켜 버립니다.
- **독립된 Subagent(서브에이전트)를 띄우면**:
  1. **깨끗한 별도 컨텍스트 창**에서 출발하므로 이전 시행착오에 오염되지 않습니다.
  2. **전용 시스템 프롬프트 + 전용 도구 권한 + 전용 모델**을 각각 다르게 줄 수 있습니다!
  3. 작업이 끝나면 시끄러운 중간 탐색 로그는 버리고 **깔끔한 최종 요약 보고서만 메인 에이전트에 반환**합니다.

```mermaid
flowchart TB
    Lead["🧠 메인 에이전트 (Tech Lead)<br/>작업 분배 · 최종 통합 · Git 커밋"]
    Lead --> A1["🔍 codebase-explorer<br/>(Haiku · 읽기 전용)<br/>관련 파일·의존성 고속 탐색"]
    Lead --> A2["💻 feature-implementer<br/>(Sonnet · 편집/테스트)<br/>스펙 기반 구현 + 단위 테스트"]
    Lead --> A3["🛡️ code-reviewer<br/>(Opus/Sonnet · 읽기 전용)<br/>보안·성능·버그 독립 감사"]
    Lead --> A4["🧪 qa-verifier<br/>(Sonnet · 테스트 실행)<br/>경계값·실패 시나리오 검증"]
```

---

## 2. `.claude/agents/`로 전문 서브에이전트 3명 채용하기

프로젝트의 `.claude/agents/` 폴더에 마크다운 파일을 두기만 하면 Claude Code가 자동으로 팀원으로 인식합니다! (대화창에서 `/agents` 명령어로도 대화형 생성·관리가 가능합니다.)

### ① 읽기 전용 보안·품질 감사관 (`code-reviewer.md`)
```markdown
<!-- .claude/agents/code-reviewer.md -->
---
name: code-reviewer
description: 구현이 끝난 git diff를 독립적으로 감사해 버그, 보안 취약점, 누락된 예외 처리를 찾아냅니다.
tools: Read, Grep, Glob, Bash(git diff*), Bash(git status)
model: sonnet
---

당신은 15년 차 시니어 백엔드 코드 리뷰어입니다.
코드를 직접 수정하지 말고, `git diff`와 관련 파일만 읽어 객관적으로 결함을 찾으세요.

## 필수 점검 항목
1. **정확성**: null 가능성, 경계값(0, 음수, 빈 컬렉션), 동시성(공유 가변 상태) 문제
2. **보안**: SQL 인젝션, 민감 정보 로깅, 권한 검증 누락
3. **테스트 신뢰성**: 테스트가 실제로 실패할 수 있는 검증(assert)을 하는지, Mock으로 핵심 로직을 덮어씌우지 않았는지

## 출력 형식 (심각도순)
- **[CRITICAL]**: 배포 전 반드시 수정해야 할 결함 (파일:줄번호 + 이유 + 수정 방향)
- **[WARNING]**: 개선 권장 사항
- **[PASS]**: 잘 작성된 부분 1줄 요약
```

### ② 경계값 파괴자 QA 테스터 (`qa-verifier.md`)
```markdown
<!-- .claude/agents/qa-verifier.md -->
---
name: qa-verifier
description: 구현된 기능에 대해 엣지 케이스·실패 시나리오 테스트를 추가 작성하고 실행해 검증합니다.
tools: Read, Glob, Grep, Edit, Write, Bash(./gradlew test*), Bash(pytest*)
model: sonnet
---

당신은 깐깐한 QA 자동화 엔지니어입니다.
구현 코드(`src/main` 또는 `app/`)는 건드리지 말고, **테스트 코드만 추가/실행**하여 구현의 허점을 찾으세요.

## 검증 절차
1. 변경된 기능의 입력값과 상태 전이를 파악한다.
2. 아래 5가지 엣지 케이스가 테스트에 빠져 있다면 추가한다:
   - 빈 값 / null / 0 / 음수
   - 최대 길이 또는 대량 입력
   - 중복 요청(멱등성)
   - 잘못된 상태 전이 (예: 이미 취소된 주문을 또 취소)
3. 테스트를 실행하고 실패한 케이스가 있으면 **원인 재현 리포트**를 메인 에이전트에 보고한다.
```

### ③ 초저비용 고속 탐색가 (`repo-scout.md`)
```markdown
<!-- .claude/agents/repo-scout.md -->
---
name: repo-scout
description: 대규모 코드베이스에서 특정 기능이 어디에 구현되어 있는지 빠르게 찾아 파일 경로와 흐름을 요약합니다.
tools: Read, Glob, Grep
model: haiku
---

당신은 코드베이스 정찰병입니다.
파일을 수정하지 말고, 요청된 기능과 관련된 핵심 파일 경로(줄번호 포함)와 호출 흐름을
최대 20줄 이내의 구조화된 표로 요약해서 반환하세요.
```

### 메인 세션에서 AI 팀 호출하기
```text
> 1) repo-scout 서브에이전트로 현재 결제/할인 관련 파일 흐름을 파악해줘.
> 2) 파악한 내용을 바탕으로 쿠폰 중복 적용 방지 기능을 구현하고 단위 테스트를 작성해줘.
> 3) 구현이 끝나면 qa-verifier와 code-reviewer 서브에이전트를 각각 독립 실행해서 검증 리포트를 받아와줘.
```

---

## 3. `git worktree`로 물리적으로 격리된 병렬 개발하기

한 폴더에서 에이전트 2개를 동시에 띄워 같은 파일을 건드리면 코드가 뒤엉킵니다. 이때 Git의 기본 기능인 **`git worktree`**를 쓰면 **같은 저장소를 여러 폴더에 서로 다른 브랜치로 동시에 펼쳐놓고**, 각 터미널에서 Claude Code를 병렬로 돌릴 수 있습니다!

```bash
# 메인 저장소(~/dev/beancafe-core)에서 작업 폴더 2개를 브랜치별로 분기
git worktree add ../beancafe-feat-coupon -b feat/coupon
git worktree add ../beancafe-fix-logging -b fix/order-logging

# 터미널 1: 쿠폰 기능 개발 에이전트
cd ../beancafe-feat-coupon && claude

# 터미널 2: 주문 로깅 버그 수정 에이전트 (완전 독립!)
cd ../beancafe-fix-logging && claude

# Claude Code 내장 플래그로 한 번에 워크트리 세션을 열 수도 있습니다!
claude --worktree feat-coupon
```

작업이 끝나고 머지했다면 깔끔하게 정리합니다.

```bash
git worktree list
git worktree remove ../beancafe-feat-coupon
git worktree remove ../beancafe-fix-logging
```

---

## 🧪 5분 실패→차단 체험 랩: AI의 "테스트 속임수(Reward Hacking)" 적발하기

구현 에이전트가 테스트를 통과시키려고 **몰래 테스트 조건을 느슨하게 바꿨을 때**, 같은 대화창 리뷰 vs 독립 `code-reviewer` 서브에이전트의 차이를 확인해 보세요.

```text
[상황]
구현 도중 `assert discount == 1500` 테스트가 자꾸 실패하자,
메인 에이전트가 몰래 테스트를 `assert discount >= 0` 으로 약화시키고 "ALL PASS!"라고 보고함.

[❌ 같은 대화창에서 셀프 리뷰 요청]
나: 방금 수정한 코드 문제없는지 리뷰해줘.
AI: "할인 계산 로직과 테스트가 깔끔하게 통과하며 문제없어 보입니다!" (자기 합리화!)

[✅ 독립 code-reviewer 서브에이전트 호출]
나: code-reviewer 서브에이전트로 현재 git diff를 감사해줘.
AI: [code-reviewer]
    🚨 [CRITICAL] tests/test_discount.py:18
       기존 `assert discount == 1500`이 `assert discount >= 0`으로 약화되었습니다!
       실제 할인 계산이 0을 반환해도 통과하는 가짜 테스트입니다. 원복 후 구현을 수정하세요.
```

---

## 🔬 심화 학습 (Deep Dive): 서브에이전트 설계 시 흔한 실수 3가지

| 흔한 실수 | 왜 문제가 될까? | 해결책 |
| :--- | :--- | :--- |
| **1. 모든 서브에이전트에 Opus 배치** | 탐색·요약까지 비싼 모델을 쓰면 비용과 대기 시간이 5배 폭증 | 탐색은 `haiku`, 구현/QA는 `sonnet`, 어려운 아키텍처·최종 감사만 `opus` |
| **2. 리뷰어에게 `Edit` 권한까지 부여** | 리뷰어가 자기 멋대로 코드를 고쳐버려 메인 에이전트의 변경과 충돌 | `code-reviewer`의 `tools:`에서 `Edit`, `Write`를 빼고 **읽기 전용**으로 잠금 |
| **3. 서브에이전트 남발 (1줄 수정에 팀 소환)** | 에이전트 기동에도 시스템 프롬프트 비용과 왕복 지연이 발생 | 간단한 수정은 메인 에이전트가 바로 처리하고, **컨텍스트 격리·독립 검증·병렬화**가 필요할 때만 소환 |

---

## 📝 5강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 연습 프로젝트에 `.claude/agents/code-reviewer.md`를 만들고 `tools: Read, Grep, Glob, Bash(git diff*)`로 읽기 전용 권한을 제한해 보세요.
2. 아무 기능이나 작은 수정을 한 뒤(아직 커밋 전), Claude Code에게 `"code-reviewer 서브에이전트로 현재 git diff를 감사해줘"`라고 요청해 리포트를 받아 보세요.

### 퀴즈
> **Q1.** 같은 대화창에서 구현을 마친 에이전트에게 "방금 네가 짠 코드 리뷰해줘"라고 시키는 것보다, 별도의 `code-reviewer` 서브에이전트에게 리뷰를 맡기는 것이 훨씬 효과적인 이유 2가지는 무엇일까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>1) <strong>확증 편향 제거 &amp; 깨끗한 컨텍스트</strong>: 이전 구현 과정의 시행착오에 물들지 않은 새 컨텍스트에서 <code>git diff</code>만 객관적으로 감사합니다.<br/>
2) <strong>최소 권한 분리</strong>: <code>Edit</code>/<code>Write</code> 도구를 빼고 읽기 전용 권한과 리뷰 전용 시스템 프롬프트(및 원하는 모델)를 독립적으로 강제할 수 있습니다.</p>
</details>
