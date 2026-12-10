# 6강. MCP 연동 & Python 커스텀 MCP 서버 제작

> **학습 목표**: AI가 로컬 파일을 넘어 **GitHub 이슈·DB·브라우저(Playwright)·사내 API**까지 직접 조작하게 해주는 **MCP(Model Context Protocol)**의 구조를 이해하고, 기존 MCP 서버 연결은 물론 **Python `FastMCP`로 나만의 사내 MCP 서버**를 직접 만들어 연결합니다.

---

## 1. MCP란 무엇인가? — "AI 세계의 USB-C 포트"

예전에는 AI 도구가 GitHub, PostgreSQL, Slack, Jira에 접근하려면 모델마다 제각각 플러그인을 따로 만들어야 했습니다. **MCP(Model Context Protocol)**는 이 연결 방식을 하나로 통일한 개방형 표준 프로토콜입니다.

- **MCP Host (클라이언트)**: Claude Code
- **MCP Server (도구 제공자)**: GitHub 서버, PostgreSQL 서버, Playwright 브라우저 서버, 내가 만든 사내 Python 서버
- **표준 전송 방식**:
  - **`stdio`**: 내 컴퓨터에서 로컬 프로세스(Python/Node)를 띄워 표준 입출력으로 통신 (가장 흔함, 로컬 DB/사내 CLI에 최적)
  - **`http` (Streamable HTTP / SSE)**: 원격 서버 URL에 HTTP로 연결 (팀 공용 SaaS·사내 서버 연동에 최적)

```mermaid
flowchart LR
    CC["🛠️ Claude Code<br/>(MCP Client)"]
    CC <-->|"stdio (로컬 프로세스)"| M1["🐍 Custom Python MCP<br/>(사내 주문·로그 조회)"]
    CC <-->|"stdio (npx)"| M2["🎭 Playwright MCP<br/>(브라우저 E2E 테스트)"]
    CC <-->|"HTTP / OAuth"| M3["🐙 GitHub / Notion MCP<br/>(이슈·PR·문서 연동)"]
```

---

## 2. 실무 필수 MCP 서버 30초 연결하기 (`claude mcp add`)

Claude Code CLI에서 명령어 한 줄이면 MCP 서버를 등록할 수 있습니다.

```bash
# 1) Playwright MCP (브라우저를 직접 띄워 화면 클릭·스크린샷·콘솔 에러 확인)
claude mcp add playwright -- npx -y @playwright/mcp@latest

# 2) HTTP 원격 MCP 서버 추가 예시 (예: 공식 GitHub 또는 문서 서버)
claude mcp add --transport http github https://api.githubcopilot.com/mcp/

# 3) 등록된 MCP 목록 및 연결 상태 확인
claude mcp list

# 4) 세션 안에서 MCP 연결 상태·도구 목록 확인
# (claude 실행 후)
> /mcp
```

### 설정 저장 범위(`--scope`) 구분
| 스코프 | 저장 위치 | 용도 |
| :--- | :--- | :--- |
| `--scope local` (기본) | `~/.claude.json` (현재 프로젝트 전용) | 내 개인 토큰이 필요한 로컬 실험 |
| `--scope project` | `<repo>/.mcp.json` (**Git 공유!**) | 팀원 모두가 공통으로 쓸 MCP 서버 (토큰은 `${ENV_VAR}`로 참조!) |
| `--scope user` | `~/.claude.json` (전체 프로젝트 공통) | 내 모든 프로젝트에서 쓰고 싶은 개인 도구 |

> ⚠️ **보안 절대 규칙**: `.mcp.json`에 API 키나 DB 비밀번호를 절대 평문으로 적지 마세요! `${GITHUB_TOKEN}`처럼 환경변수 참조로 적어두고 실제 값은 각자 PC의 환경변수로 주입합니다.

---

## 3. 직접 만들기: Python `FastMCP`로 커스텀 MCP 서버 구현

이제 남이 만든 서버만 쓰는 단계를 넘어, **우리 팀의 BeanCafe 주문 DB와 로그를 조회하는 전용 MCP 서버**를 Python 50줄로 직접 만들어 보겠습니다!

### Step 1: 환경 준비
```bash
mkdir -p ~/dev/beancafe-mcp && cd ~/dev/beancafe-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install "mcp[cli]"
```

### Step 2: `server.py` 작성 (모든 헬퍼 함수 포함 완전판)
```python
# server.py
from datetime import datetime
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("beancafe-ops")

# 실습용 인메모리 주문 데이터 (실무에서는 읽기 전용 DB 커넥션이나 사내 API 호출)
SAMPLE_ORDERS = [
    {"id": "ORD-1001", "customer": "김자바", "grade": "VIP", "amount": 18000, "status": "PAID"},
    {"id": "ORD-1002", "customer": "이스프링", "grade": "BASIC", "amount": 6500, "status": "FAILED"},
    {"id": "ORD-1003", "customer": "박하네스", "grade": "VIP", "amount": 32000, "status": "PAID"},
]


def format_order_row(order: dict) -> str:
    """주문 딕셔너리 한 건을 읽기 쉬운 한 줄 문자열로 변환합니다."""
    return (
        f"[{order['id']}] 고객={order['customer']}({order['grade']}) | "
        f"금액={order['amount']:,}원 | 상태={order['status']}"
    )


@mcp.tool()
def list_orders(status: str = "ALL") -> str:
    """BeanCafe 주문 목록을 상태별(ALL, PAID, FAILED)로 조회합니다."""
    normalized = status.strip().upper()
    if normalized == "ALL":
        matched = SAMPLE_ORDERS
    else:
        matched = [o for o in SAMPLE_ORDERS if o["status"] == normalized]

    if not matched:
        return f"상태 '{normalized}'에 해당하는 주문이 없습니다."

    lines = [format_order_row(o) for o in matched]
    return "\n".join(lines)


@mcp.tool()
def summarize_sales() -> dict:
    """결제 완료(PAID) 주문의 총 매출과 실패 건수를 집계합니다."""
    paid_orders = [o for o in SAMPLE_ORDERS if o["status"] == "PAID"]
    failed_orders = [o for o in SAMPLE_ORDERS if o["status"] == "FAILED"]
    return {
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "paid_count": len(paid_orders),
        "failed_count": len(failed_orders),
        "total_paid_amount": sum(o["amount"] for o in paid_orders),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
```

### Step 3: Claude Code에 연결 & 실행 테스트!
```bash
# 프로젝트에 내가 만든 Python MCP 서버 등록
claude mcp add beancafe-ops -- /Users/$USER/dev/beancafe-mcp/.venv/bin/python /Users/$USER/dev/beancafe-mcp/server.py

# Claude Code 실행 후 자연어로 호출!
claude
> 결제 실패(FAILED) 상태인 BeanCafe 주문 목록과 오늘 총 매출 요약을 알려줘.
```

> ⚠️ **`stdio` MCP 개발 시 치명적 함정 1가지**: `stdio` 서버 안에서는 **절대 `print("디버그")`를 표준 출력(`stdout`)으로 찍으면 안 됩니다!** `stdout`은 JSON-RPC 프로토콜 전용 통로이므로 일반 `print()`가 섞이는 순간 통신이 깨집니다. 로그는 반드시 `sys.stderr`로 보내세요!

---

## 🔬 심화 학습 (Deep Dive): MCP 도구 폭발(Tool Bloat)과 읽기 전용 설계 원칙

MCP가 신기하다고 GitHub, Slack, Jira, Notion, Linear, Sentry, DB 10개를 한꺼번에 켜두면 어떻게 될까요?

1. **컨텍스트 사전 잠식**: MCP 서버 하나가 도구를 25개씩 등록하면, 10개 서버 × 25개 = 250개 도구의 JSON 스키마만으로 **대화 시작 전부터 3만~5만 토큰**이 날아갑니다!
2. **도구 선택 정확도 하락**: 비슷한 이름의 도구가 너무 많으면 LLM이 엉뚱한 도구를 호출합니다.

### 시니어의 MCP 운영 3원칙
- **원칙 1 (필요한 것만 켜기)**: 프로젝트 `.mcp.json`에는 **그 프로젝트에서 진짜 쓰는 2~3개만** 등록하고, 안 쓰는 서버는 비활성화합니다.
- **원칙 2 (CLI가 이미 좋으면 CLI 쓰기)**: `gh`(GitHub CLI), `psql`, `aws`처럼 잘 만든 CLI가 이미 로컬에 있다면 굳이 무거운 MCP를 띄울 필요 없이 `Bash(gh pr view*)`로 쓰는 게 훨씬 가볍고 빠릅니다.
- **원칙 3 (운영 DB MCP는 무조건 `READ ONLY`)**: DB 조회 MCP를 붙일 때는 **반드시 DB 계정 자체에 `SELECT` 권한만 부여**하세요. 프롬프트로 "DELETE 하지 마"라고 부탁하는 것보다 DB 계정 권한으로 막는 것이 100배 안전합니다.

---

## 📝 6강 실습 & 자가 점검 퀴즈

### 실습 미션
1. 위 `server.py`에 `@mcp.tool() def find_order_by_id(order_id: str) -> str:` 도구를 직접 하나 추가해 보세요.
2. `claude mcp add`로 등록한 뒤, Claude Code에서 `/mcp`로 도구가 정상 인식되었는지 확인하고 자연어로 `"ORD-1002 주문 상세를 조회해줘"`를 실행해 보세요.

### 퀴즈
> **Q1.** `stdio` 방식으로 동작하는 Python MCP 서버 코드를 작성할 때, 디버깅을 위해 `print("debug info")`를 코드 안에 넣으면 어떤 문제가 발생하며 어떻게 고쳐야 할까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p><code>stdio</code> MCP는 <strong>표준 출력(<code>stdout</code>)을 JSON-RPC 메시지 통신 채널</strong>로 사용합니다. 일반 <code>print()</code>가 <code>stdout</code>에 섞이면 JSON 파싱 에러가 발생해 MCP 연결이 즉시 깨집니다. 디버그 로그는 반드시 <code>print("debug", file=sys.stderr)</code> 또는 <code>logging</code>(stderr 핸들러)으로 출력해야 합니다.</p>
</details>
