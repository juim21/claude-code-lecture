# 🛠️ Claude Code 실전 완전판 — 혼자 만드는 AI 개발팀

> **대상**: 터미널 기반 AI 코딩 에이전트 **Claude Code**를 단순 질문 도구가 아닌 **"실전 AI 개발팀"**으로 구축해 웹 서비스·데이터 파이프라인·사내 자동화 도구까지 직접 완주하고 싶은 모든 개발자  
> **선행 추천**: [하네스 엔지니어링 강의](https://juim21.github.io/harness-engineering-lecture/)에서 원리를 익힌 뒤 이 강의로 실전 구축하면 시너지가 극대화됩니다! (이 강의만 단독으로 시작해도 모든 개념을 처음부터 설명합니다.)

---

## 🎯 왜 "Claude Code 실전 완전판"인가?

채팅창에 코드를 복사·붙여넣기 하던 시대에서, 이제는 **터미널 안에서 파일을 직접 읽고·수정하고·테스트를 돌리고·Git PR까지 올리는 에이전트 개발**로 패러다임이 바뀌었습니다.

하지만 막상 Claude Code를 켜보면 대부분 여기서 막힙니다.

- ❌ "명령어를 뭐부터 쳐야 할지 모르겠고, 대화가 길어지면 헛소리를 해요."
- ❌ "매번 같은 코딩 규칙을 다시 설명하느라 지쳐요."
- ❌ "수정해달랬더니 테스트를 지워버리거나 엉뚱한 파일까지 건드려요."
- ❌ "혼자서 기획·구현·코드리뷰·QA·배포까지 AI 팀처럼 굴리는 구조가 궁금해요."

이 강의는 **터미널 기초 조작 → 하네스(`CLAUDE.md`·권한·Hook) → AI 개발팀(Skills·Subagents·MCP·Headless CI/CD) → 3대 실전 프로젝트 완주**까지 한 번에 연결하는 실전 완전판입니다.

```mermaid
flowchart LR
    A["1~3강<br/>터미널·Plan·CLAUDE.md·권한"] --> B["4~5강<br/>Skills & Subagents<br/>(AI 개발팀 구성)"]
    B --> C["6~7강<br/>MCP & Hooks & Headless<br/>(외부 연동 + 자동 검증)"]
    C --> D["8~11강<br/>4대 실전 프로젝트<br/>(웹·데이터·사내도구·Spring)"]
```

---

## 🗺️ 전체 커리큘럼 로드맵 (총 13챕터)

### Part 1. Claude Code 터미널 & 하네스 기초
| 강 | 제목 | 핵심 키워드 |
| :---: | :--- | :--- |
| **1강** | [설치부터 터미널 핵심 조작까지](01-setup-and-basics.md) | 설치·인증, `@파일참조`, `!배시`, `/init`, `/cost`, 에이전트 루프 |
| **2강** | [워크플로우 & 컨텍스트 완전 정복](02-workflow-and-context.md) | Plan Mode(`Shift+Tab`), Auto-Accept, `/compact`, `/clear`, `/rewind`, `--resume` |
| **3강** | [계층형 CLAUDE.md·Rules & 권한 통제](03-claude-md-and-permissions.md) | 3계층 메모리, `.claude/rules/`, `settings.json` allow/deny/ask, 샌드박스 |

### Part 2. 혼자 만드는 AI 개발팀 (확장 & 자동화)
| 강 | 제목 | 핵심 키워드 |
| :---: | :--- | :--- |
| **4강** | [Skills & 커스텀 명령어로 업무 표준화](04-skills-and-commands.md) | `.claude/skills/`, `SKILL.md`, `$ARGUMENTS`, 반복 작업 원클릭화 |
| **5강** | [Subagents & Worktree 병렬 AI 개발팀](05-subagents-and-team.md) | `.claude/agents/`, 기획·구현·리뷰·QA 역할 분리, `git worktree` 병렬 실행 |
| **6강** | [MCP 연동 & Python 커스텀 MCP 서버 제작](06-mcp-and-custom-server.md) | `claude mcp add`, stdio vs HTTP, GitHub·DB·Playwright, `FastMCP` 직접 구현 |
| **7강** | [Hooks & Headless CI/CD 자동 검증 게이트](07-hooks-and-headless-ci.md) | `PreToolUse`/`PostToolUse`/`Stop`, `claude -p`, JSON 출력, GitHub Actions 게이트 |

### Part 3. 4대 실전 프로젝트 완주 (기획 → 구현 → 검증 → 배포)
| 강 | 제목 | 핵심 키워드 |
| :---: | :--- | :--- |
| **8강** | [실전 프로젝트 1: 웹 서비스 풀스택 구축](08-project-web-service.md) | BeanCafe 주문 관리 대시보드, FastAPI+SQLite+UI 완결판, Playwright E2E |
| **9강** | [실전 프로젝트 2: Python 데이터 파이프라인](09-project-data-pipeline.md) | 일일 매출 수집·정제·검증(`pytest`), 불량률 임계치 가드, Headless 리포트 |
| **10강** | [실전 프로젝트 3: 사내 운영 자동화 도구](10-project-internal-tool.md) | PII 마스킹 장애 로그 분석 + 릴리즈 노트 CLI & MCP `pyproject.toml` 패키징 |
| **11강** | [실전 프로젝트 4: Java/Spring (`beancafe-core`) 하네스 풀세트](11-project-spring-beancafe.md) | Java 21·Gradle `Stop` Hook·`spring-di.md`·`spring-reviewer` 싱글톤 감사 |

### 부록
| 강 | 제목 | 핵심 키워드 |
| :---: | :--- | :--- |
| **12강** | [치트시트 & 실전 트러블슈팅 Q&A 15선](12-cheatsheet-and-qa.md) | 단축키·슬래시 명령·CLI 플래그 총정리 + 현장 문제 해결 FAQ 15개 |

---

## ✅ 학습 전 준비물 체크리스트

1. **터미널 환경**: macOS Terminal/iTerm2, Windows WSL2(권장) 또는 Git Bash
2. **런타임**: Node.js 20+ (Claude Code CLI 및 웹 실습), Python 3.11+ (데이터 파이프라인·FastMCP 실습), Git
3. **계정**: Claude Pro/Max 구독 계정 또는 Anthropic API 키
4. **연습용 저장소**: 기존 `beancafe-core` 프로젝트 또는 빈 연습 폴더(`mkdir claude-practice && cd claude-practice && git init`)

> 💡 **팁**: 모든 실습은 **Git이 초기화된 폴더**에서 시작하세요! AI가 예상과 다르게 수정해도 `git diff`와 `git checkout` 또는 `/rewind`로 1초 만에 안전하게 되돌릴 수 있습니다.
