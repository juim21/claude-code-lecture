# 12강. 치트시트 & 실전 트러블슈팅 Q&A 15선

> **활용법**: 책상 옆에 두고 바로 꺼내 쓰는 **Claude Code 핵심 단축키·명령어·CLI 플래그 치트시트**와, 실무에서 가장 자주 부딪히는 **트러블슈팅 Q&A 15선**입니다.

---

## 1. 한눈에 보는 Claude Code 치트시트

### ① 터미널 키보드 단축키
| 단축키 | 동작 | 실무 팁 |
| :--- | :--- | :--- |
| **`Shift + Tab`** | 모드 전환 (Normal → Auto-Accept → **Plan Mode**) | 새 기능 시작 전 무조건 Plan Mode 먼저! |
| **`Esc` (1번)** | 현재 응답/도구 실행 즉시 중단 | AI가 엉뚱한 파일을 고치려 할 때 바로 브레이크 |
| **`Esc` (2번)** | 체크포인트 되감기 (`/rewind`) | 잘못된 수정과 대화를 통째로 롤백 |
| **`Ctrl + C`** | 현재 입력 취소 / 실행 중단 | 터미널 종료는 `Ctrl + D` 또는 `/exit` |
| **`@`** | 프로젝트 파일·폴더 자동완성 참조 | 애매한 설명 대신 정확한 파일 지정 |
| **`!`** | AI 호출 없이 즉시 로컬 Bash 실행 | `!git status`, `!pytest -q`, `!./gradlew test`로 토큰 절약 |

### ② 필수 슬래시 명령어 (세션 내부)
| 명령어 | 역할 |
| :--- | :--- |
| `/init` | 프로젝트 구조 분석 후 `CLAUDE.md` 초안 생성 |
| `/clear` | 대화 컨텍스트 완전 초기화 (`CLAUDE.md` 유지) — 작업 전환 시 필수! |
| `/compact [지침]` | 보존할 핵심만 남기고 대화 요약 압축 |
| `/context` | 현재 컨텍스트 창 점유율(%) 및 구성 요소 확인 |
| `/cost` | 현재 세션 토큰 사용량 및 예상 비용 확인 |
| `/model` | 작업 난이도에 맞춰 모델 전환 (Opus / Sonnet / Haiku) |
| `/agents` | 커스텀 서브에이전트 목록 조회 및 생성 |
| `/mcp` | 연결된 MCP 서버 상태 및 제공 도구 목록 확인 |
| `/hooks` | 현재 설정된 Hook 목록 확인 및 관리 |
| `/rewind` | 이전 체크포인트 시점으로 코드·대화 되감기 |
| `/rename <이름>` | 현재 세션에 찾기 쉬운 이름 부여 |

### ③ 필수 CLI 플래그 (터미널 외부 실행)
```bash
claude -c                             # 가장 최근 세션 바로 이어하기 (--continue)
claude -r                             # 과거 세션 목록에서 골라 재개 (--resume)
claude --worktree feat-login          # 격리된 git worktree 브랜치에서 새 세션 시작
claude -p "질문" --output-format json # Headless 비대화형 실행 (CI/CD·파이프라인용)
claude -p "질문" --max-turns 8 --max-budget-usd 0.50  # 턴/비용 안전 상한 지정
claude mcp add <이름> -- <명령어>      # 로컬 stdio MCP 서버 등록
claude doctor                         # 설치·인증·환경 상태 자가 진단
```

---

## 2. 실전 트러블슈팅 Q&A 15선

### Part A. 설치 · 워크플로우 · 컨텍스트

**Q1. 대화가 길어지니 `CLAUDE.md`에 적은 규칙을 자꾸 무시합니다.**
> 컨텍스트 창이 70%를 넘어가면 규칙 준수율이 급락합니다. 작업 단위가 끝날 때마다 `/clear`를 치고, 긴 작업은 `docs/PLAN.md`에 진행 상황을 저장한 뒤 `/clear`해서 새 세션으로 이어가세요.

**Q2. `/init`으로 만든 `CLAUDE.md`가 너무 길어요. 그대로 써도 되나요?**
> 아니요! `/init`은 초안일 뿐입니다. AI가 코드만 봐도 알 수 있는 자명한 설명은 다 지우고, **빌드/테스트 명령어 + 프로젝트 고유 규칙 + 절대 금지선**만 **150줄 이내**로 압축하세요.

**Q3. AI가 코드를 엉망으로 고쳤을 때 가장 빠르게 되돌리는 방법은?**
> 세션 안에서는 **`Esc` 두 번(또는 `/rewind`)**으로 체크포인트 롤백을 쓰고, 이미 세션을 닫았다면 `git diff` 확인 후 `git checkout -- .`으로 복구하세요. 그래서 항상 **작업 시작 전 clean git 상태(커밋 완료)**를 유지하는 습관이 중요합니다!

**Q4. 매번 승인(y/n)을 누르기 귀찮은데 `--dangerously-skip-permissions`를 켜면 안 되나요?**
> 개인 로컬 PC에서는 비추천합니다! 대신 `.claude/settings.json`의 `allow`에 안전한 읽기·테스트 명령(`Read`, `Glob`, `Grep`, `Bash(./gradlew test*)`, `Bash(pytest*)`)만 화이트리스트로 넣고, 위험 명령은 `deny`로 막아두면 **안전함과 쾌적함을 동시에** 얻을 수 있습니다.

**Q5. 작업 중에 "이건 어떤 모델을 쓰는 게 가성비가 최고인가요?"**
> **탐색·파일 찾기**는 `Haiku`(서브에이전트), **일반 기능 구현·테스트 작성**은 `Sonnet`, **복잡한 아키텍처 설계·원인 불명 버그·최종 보안 리뷰**는 `Opus`로 역할을 나누는 것이 비용과 품질의 황금 비율입니다.

---

### Part B. Skills · Subagents · MCP

**Q6. Skill과 Subagent는 헷갈려요. 언제 뭘 써야 하나요?**
> - **Skill (`.claude/skills/`)**: 메인 에이전트가 **"어떤 절차(레시피)대로 일할지"**를 담은 매뉴얼 (`/tdd-feature`, `/pr-ready`).
> - **Subagent (`.claude/agents/`)**: **"독립된 뇌(별도 컨텍스트)와 전용 권한을 가진 별도 팀원"** (`code-reviewer`, `spring-reviewer`, `qa-verifier`, `repo-scout`).

**Q7. 서브에이전트를 불렀는데 메인 대화의 맥락을 몰라서 엉뚱한 답을 합니다.**
> 서브에이전트는 의도적으로 깨끗한 빈 컨텍스트에서 시작합니다! 메인 에이전트가 서브에이전트를 부를 때 **"검사할 파일 경로, 변경 목적, 기대 결과"**를 브리핑으로 넘겨주도록 지시하면 정확도가 확 올라갑니다.

**Q8. MCP 서버를 10개 연결했더니 시작부터 토큰이 너무 많이 듭니다.**
> **MCP Tool Bloat(도구 폭발)**입니다! `/context`로 MCP 도구가 차지하는 비중을 확인하고, 현재 프로젝트에서 실제로 쓰지 않는 MCP 서버는 비활성화하세요. 이미 `gh`, `git`, `psql` 같은 좋은 CLI가 있다면 MCP 대신 CLI를 쓰는 편이 훨씬 가볍습니다.

**Q9. 직접 만든 Python `stdio` MCP 서버가 연결되자마자 끊어집니다.**
> 90% 확률로 코드 어딘가에 일반 `print()`가 섞여 `stdout`(JSON-RPC 통신 채널)을 오염시켰거나, 가상환경(`.venv/bin/python`) 대신 시스템 `python3` 경로를 등록해서 `mcp` 패키지를 못 찾은 경우입니다. 로그는 `sys.stderr`로 보내고, `claude mcp add`에 `.venv/bin/python` 절대 경로를 넣어주세요!

**Q10. `.mcp.json`을 Git에 올렸더니 API 키 노출 경고가 떴습니다.**
> `.mcp.json`에는 절대 키 값을 직접 적지 마세요! `"env": { "GITHUB_TOKEN": "${GITHUB_TOKEN}" }`처럼 환경변수 참조 형태로 작성하고, 각 팀원은 자기 PC의 `.zshrc`나 비밀 관리 도구에 토큰을 세팅해야 합니다.

---

### Part C. Hooks · Headless · 실전 운영

**Q11. Hook 스크립트를 등록했는데 실행이 안 됩니다.**
> 3가지를 순서대로 확인하세요:
> 1. `chmod +x .claude/hooks/*.sh` 실행 권한이 있는지
> 2. `.claude/settings.json`의 JSON 문법 오류(후행 쉼표 등)가 없는지
> 3. `matcher` 이름(`Edit|Write`, `Bash`)이 대소문자까지 정확한지 (`/hooks` 명령으로 로드 여부 확인 가능!)

**Q12. `Stop` Hook이 테스트 실패를 잡았는데, 에이전트가 무한히 재시도하다 멈추지 않습니다.**
> 7강에서 배운 **`stop_hook_active` 플래그 체크**가 빠졌기 때문입니다! Hook에 전달되는 표준 입력 JSON의 `stop_hook_active`가 `true`이면 한 번 재시도한 상태이므로 `exit 0`으로 빠져나와 사람에게 판단을 넘기세요.

**Q13. AI가 테스트를 통과시키려고 테스트 코드 자체를 지우거나 조건을 느슨하게 바꿨습니다!**
> 하네스에서 가장 경계해야 할 **"테스트 속임수(Reward Hacking)"**입니다.
> 1. `CLAUDE.md`에 테스트 약화 금지 원칙을 명시하고,
> 2. `code-reviewer` / `spring-reviewer` 서브에이전트의 필수 점검 항목에 *"테스트 assertion 약화/삭제 여부"*를 넣으며,
> 3. PR 전 `git diff tests/` 또는 `git diff src/test/`를 사람이 10초만 훑어보는 습관으로 완벽히 차단할 수 있습니다.

**Q14. Headless CI/CD(`claude -p`)를 GitHub Actions에 붙였는데 요금이 걱정됩니다.**
> 반드시 **`--max-turns 5`**, **`--max-budget-usd 0.30`**, **`--allowedTools "Read"`** 3종 안전장치를 함께 걸고, PR이 열리거나 특정 라벨(`ai-review`)이 붙었을 때만 트리거되게 설정하세요.

**Q15. 하네스를 처음 도입하는 팀인데, 오늘 당장 딱 3가지만 먼저 적용한다면?**
> 거창하게 멀티 에이전트부터 시작하지 마세요! 아래 **3단계 최소 하네스**부터 시작하면 1주일 만에 체감 효과가 확 달라집니다:
> 1. **1일 차**: 100줄 이내 `CLAUDE.md` + `.claude/settings.json`(`allow`/`deny` 권한 분리)
> 2. **3일 차**: `PostToolUse` 자동 린트/포매터 Hook + `Stop` 테스트 검증 Hook
> 3. **7일 차**: 가장 자주 쓰는 반복 업무 Skill 1개(`/pr-ready`) + `code-reviewer`(또는 `spring-reviewer`) 서브에이전트 1명 채용!

---

## 🎓 완주를 축하합니다!

이제 여러분은 Claude Code를 단순 채팅창이 아니라 **규칙(`CLAUDE.md`) · 권한(`settings.json`) · 절차(`Skills`) · 팀원(`Subagents`) · 외부 손발(`MCP`) · 자동 검증(`Hooks` & `Headless CI`)**으로 무장한 **1인 AI 개발팀**으로 운영할 수 있습니다.

- 원리와 아키텍처를 다시 깊이 다지고 싶다면 → [하네스 엔지니어링 강의](https://juim21.github.io/harness-engineering-lecture/)
- Java/Spring 백엔드 실전 코드에 바로 적용해 보고 싶다면 → [홈 전체 로드맵](https://juim21.github.io/)
