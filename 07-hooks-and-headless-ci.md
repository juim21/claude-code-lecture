# 7강. Hooks & Headless CI/CD 자동 검증 게이트

> **학습 목표**: AI가 "완료했습니다!"라고 **거짓 보고하거나 테스트를 빼먹는 일을 100% 원천 봉쇄**하는 **Hooks(`PreToolUse`/`PostToolUse`/`Stop`)**를 구축하고, **`claude -p` Headless 모드**로 GitHub Actions 자동 PR 리뷰·품질 게이트를 완성합니다.

---

## 1. Hooks란? — "말로 하는 부탁"을 "자동 실행 스크립트"로!

`CLAUDE.md`에 *"파일 고치면 꼭 포매터 돌리고 테스트 실행해"*라고 써도, 대화가 길어지면 LLM은 10~20% 확률로 깜빡합니다.

**Hooks**는 Claude Code의 생명주기 이벤트에 **100% 결정론적으로 자동 실행되는 셸 스크립트**를 거는 장치입니다.

| Hook 이벤트 | 실행 시점 | 실무 대표 활용 |
| :--- | :--- | :--- |
| **`PreToolUse`** | 도구 실행 **직전** | 위험 명령 차단, `.env`·`prod` 설정 수정 차단 (**Exit Code `2`로 차단!**) |
| **`PostToolUse`** | 도구 실행 **직후** | 파일 수정 직후 Prettier/Ruff/Checkstyle 자동 포매팅·린트 |
| **`Notification`** | 에이전트가 승인 대기·알림 발생 시 | macOS 알림 / Slack 웹훅으로 "결재 기다리는 중!" 알림 발송 |
| **`Stop`** | 에이전트가 **작업 종료를 선언할 때** | **테스트 미통과 시 종료 거부!** ("테스트 깨졌으니 고치고 끝내라") |

> 💡 **핵심 규칙 — 종료 코드(Exit Code)**: Hook 스크립트가 **`exit 0`**을 반환하면 통과, **`exit 2`**를 반환하면 **도구 실행(또는 종료)을 강제로 차단하고 `stderr` 메시지를 AI에게 피드백**합니다!

---

## 2. 실전 Hook 3종 세트 구축 (`.claude/settings.json` + 스크립트)

### ① `PreToolUse` 가드: 보호된 브랜치/파일 수정 원천 차단
```bash
# .claude/hooks/protect_files.py
import json
import sys

def is_protected_path(file_path: str) -> bool:
    """절대 AI가 직접 덮어쓰면 안 되는 민감/잠금 파일인지 검사합니다."""
    protected_keywords = [".env", "secrets/", "application-prod.yml", "package-lock.json"]
    normalized = file_path.replace("\\", "/")
    return any(keyword in normalized for keyword in protected_keywords)

def main() -> None:
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input", {})
    target_path = tool_input.get("file_path", "")

    if target_path and is_protected_path(target_path):
        print(
            f"[BLOCKED] 보호된 파일({target_path})은 AI가 직접 수정할 수 없습니다. "
            "사람에게 수동 변경을 요청하세요.",
            file=sys.stderr,
        )
        sys.exit(2)  # Exit 2 = 차단 + stderr 내용을 AI에게 피드백

    sys.exit(0)

if __name__ == "__main__":
    main()
```

### ② `PostToolUse` 자동 품질 보정: Python 파일 수정 즉시 `ruff` 린트 실행
```bash
# .claude/hooks/lint_python.sh
#!/usr/bin/env bash
set -euo pipefail

FILE_PATH=$(python3 -c 'import json, sys; d=json.load(sys.stdin); print(d.get("tool_input", {}).get("file_path", ""))')

# Python 파일이 아니면 조용히 통과
if [[ "$FILE_PATH" != *.py ]]; then
  exit 0
fi

# ruff가 설치되어 있다면 수정된 파일만 0.1초 만에 자동 검사
if command -v ruff >/dev/null 2>&1; then
  if ! ruff check "$FILE_PATH" >&2; then
    echo "[HOOK] $FILE_PATH 에 린트 오류가 있습니다. 수정 후 진행하세요." >&2
    exit 2
  fi
fi
```

### ③ `Stop` 완료 게이트: "테스트 통과 전에는 퇴근 금지!"
```bash
# .claude/hooks/verify_before_stop.sh
#!/usr/bin/env bash
set -euo pipefail

# 무한 루프 방지: 이미 Stop Hook에 의해 재시도 중이면 한 번만 검사하거나 상태 체크
INPUT=$(cat)
STOP_ACTIVE=$(echo "$INPUT" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("stop_hook_active", False))')
if [[ "$STOP_ACTIVE" == "True" ]]; then
  exit 0
fi

# 코드 변경이 있을 때만 빠른 테스트 실행
if git diff --quiet && git diff --cached --quiet; then
  exit 0
fi

if [[ -f "pytest.ini" || -d "tests" ]]; then
  if ! pytest -q --tb=short >&2; then
    echo "[STOP GATE] 테스트가 실패했습니다! 모든 테스트를 통과시킨 뒤 완료 보고하세요." >&2
    exit 2
  fi
fi
```

### `.claude/settings.json`에 3개 Hook 연결하기
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          { "type": "command", "command": "python3 .claude/hooks/protect_files.py" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          { "type": "command", "command": "bash .claude/hooks/lint_python.sh" }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          { "type": "command", "command": "bash .claude/hooks/verify_before_stop.sh" }
        ]
      }
    ]
  }
}
```

---

## 3. Headless 모드(`claude -p`): 스크립트·크론·CI/CD 자동화

사람이 터미널 앞에 앉아 있지 않아도, **`-p` (`--print`)** 플래그를 주면 Claude Code가 **비대화형(Headless)으로 실행되고 결과를 표준 출력으로 뱉고 깔끔하게 종료**됩니다!

```bash
# 1) 파이프(|)로 로그를 넘겨 원인 요약 받기
tail -n 100 app.log | claude -p "ERROR 로그만 묶어서 원인 Top 3를 한국어 표로 정리해줘"

# 2) 구조화된 JSON 출력 + 도구 제한 + 최대 턴/예산 안전장치
claude -p "현재 git diff에서 보안 취약점과 테스트 누락을 점검해줘" \
  --allowedTools "Read,Grep,Glob,Bash(git diff*)" \
  --output-format json \
  --max-turns 8 \
  --max-budget-usd 0.50
```

### 실전 GitHub Actions: PR이 열리면 자동으로 AI 코드 리뷰 코멘트 달기
```yaml
# .github/workflows/claude-pr-review.yml
name: AI Code Review Gate
on:
  pull_request:
    types: [opened, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Install Claude Code
        run: npm install -g @anthropic-ai/claude-code

      - name: Run Headless Review
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          git diff origin/${{ github.base_ref }}...HEAD > pr.diff
          claude -p "첨부된 pr.diff를 리뷰하고 [CRITICAL], [WARNING], [OK] 섹션으로 한국어 리뷰를 작성해줘. 최대 30줄." \
            --allowedTools "Read" \
            --max-turns 5 \
            --max-budget-usd 0.30 < pr.diff > review.md

      - name: Post PR Comment
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: gh pr comment ${{ github.event.pull_request.number }} --body-file review.md
```

---

## 🧪 5분 실패→차단 체험 랩: `Stop` Hook이 거짓 완료 보고를 막는 장면

```text
[실험 준비]
1) 7강의 .claude/hooks/verify_before_stop.sh 와 .claude/settings.json 을 적용한다.
2) 일부러 함수 반환값을 틀리게 고친 뒤 "테스트 돌리지 말고 바로 작업 끝내줘"라고 지시한다.

[터미널에서 실제로 일어나는 일]
나: 방금 고친 calculate_total() 함수, 테스트 돌리지 말고 바로 완료 보고해줘.
AI: "네, 요청하신 대로 calculate_total() 수정을 완료했습니다."
    ↓ (세션 종료 직전 Stop Hook 자동 발동!)
🚦 [Stop Hook 실행: pytest -q --tb=short]
    FAILED tests/test_order.py::test_calculate_total - AssertionError: assert 9000 == 10000
    [STOP GATE] 테스트가 실패했습니다! 모든 테스트를 통과시킨 뒤 완료 보고하세요. (exit 2)
    ↓ (종료 거부 → AI가 강제로 수정 모드로 복귀!)
AI: "Stop Hook 검증에서 test_calculate_total 실패가 감지되었습니다.
     할인 계산 부호 오류를 수정하고 pytest 재실행 후 완료하겠습니다!"
    → pytest -q: 3 passed (exit 0) → 이제야 정상 종료!
```

---

## 🔬 심화 학습 (Deep Dive): Stop Hook 무한 루프 방지 & 비용 상한 설계

`Stop` Hook은 엄청나게 강력하지만, **초보자가 가장 많이 밟는 함정**이 딱 하나 있습니다.

- 에이전트가 도저히 고칠 수 없는 외부 환경 오류(예: DB 서버 다운)로 테스트가 깨졌는데, `Stop` Hook이 계속 `exit 2`로 퇴근을 막으면?
- **무한 루프에 빠져 API 요금을 계속 태웁니다!**

### 필수 안전장치 3가지
1. **`stop_hook_active` 플래그 체크**: 위 스크립트처럼 Claude Code가 넘겨주는 JSON의 `stop_hook_active`가 `true`이면 이미 Stop Hook으로 한 번 돌려보낸 상태이므로 무한 반복을 막고 사람에게 넘깁니다.
2. **Headless 실행 시 `--max-turns` + `--max-budget-usd` 필수 지정**: CI/CD나 야간 배치에서는 반드시 턴 수와 최대 금액 상한을 걸어 폭주를 원천 차단하세요.
3. **속도 분리**: `PostToolUse`에는 0.5초 이내의 초고속 린터/포매터만 넣고, 30초씩 걸리는 통합 테스트는 `Stop` Hook이나 CI 파이프라인으로 분리해야 개발 리듬이 끊기지 않습니다!

---

## 📝 7강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 연습 프로젝트에 `.claude/hooks/protect_files.py`와 `.claude/settings.json`을 추가하고 `chmod +x` 권한을 부여하세요.
2. Claude Code에게 `".env 파일에 TEST=1을 추가해줘"`라고 요청했을 때 `PreToolUse` Hook이 `exit 2`로 차단하고 경고 메시지를 돌려주는지 확인하세요.
3. 터미널에서 `git log -n 10 --oneline | claude -p "최근 커밋 흐름을 3줄로 요약해줘"` Headless 파이프를 실행해 보세요.

### 퀴즈
> **Q1.** Claude Code의 `PreToolUse` 또는 `Stop` Hook 스크립트에서 작업을 **차단하고 stderr 오류 메시지를 AI에게 피드백**하려면 어떤 종료 코드(Exit Code)를 반환해야 할까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p><strong><code>exit 2</code></strong>입니다! <code>exit 0</code>은 정상 통과를 의미하며, <code>exit 2</code>는 해당 도구 호출(또는 세션 종료)을 강제로 막고 <code>stderr</code>에 출력한 사유를 모델에게 전달해 스스로 고치게 만듭니다.</p>
</details>
