# 8강. [실전 프로젝트 1] 웹 서비스 풀스택 구축

> **프로젝트 목표**: 혼자서 AI 개발팀(Plan Mode + `CLAUDE.md` + `qa-verifier` + `code-reviewer` + Playwright MCP + Stop Hook)을 지휘해 **BeanCafe 주문 관리 웹 대시보드(FastAPI + SQLite + 단일 HTML/JS 프론트엔드)**를 기획 → 구현 → E2E 검증 → 배포 준비까지 완주합니다.

---

## 1. 프로젝트 아키텍처 & AI 팀 역할 분담

이번 프로젝트는 무거운 설정 없이 **Python FastAPI + SQLite + 순수 HTML/CSS/JS**로 10분 만에 실행 가능한 풀스택 웹 서비스를 만듭니다. *(Java/Spring Boot 백엔드로 바꿔 적용해도 워크플로우는 100% 동일합니다!)*

```mermaid
flowchart LR
    UI["🌐 대시보드 UI<br/>(static/index.html)<br/>주문 생성 · 상태 필터 · 취소"] <-->|"REST JSON"| API["⚡ FastAPI 백엔드<br/>(app/main.py)<br/>입력 검증 · 상태 전이"]
    API <--> DB[("🗄️ SQLite DB<br/>(orders.db)")]
    PW["🎭 Playwright MCP<br/>실제 브라우저 클릭 & 검증"] -.-> UI
    PT["🧪 pytest + TestClient<br/>Stop Hook 자동 게이트"] -.-> API
```

### 폴더 구조 (스캐폴드)
```text
beancafe-web/
├── CLAUDE.md
├── .claude/
│   ├── settings.json           # pytest allow + .env deny + Stop Hook
│   └── agents/
│       ├── code-reviewer.md
│       └── qa-verifier.md
├── docs/
│   └── SPEC.md                 # 1단계: 스펙 문서 (SSOT)
├── app/
│   ├── db.py                   # SQLite 연결 및 테이블 초기화
│   ├── models.py               # Pydantic 요청/응답 스키마
│   └── main.py                 # FastAPI 엔드포인트 + 정적 UI 서빙
├── static/
│   └── index.html              # 주문 관리 대시보드 UI
└── tests/
    └── test_orders.py          # API + 상태 전이 자동 테스트
```

---

## 2. Step 1 — 스펙 문서(`docs/SPEC.md`) 먼저 합의하기 (Plan Mode)

코드를 한 줄도 짜기 전에 **`Shift + Tab` (Plan Mode)**에서 스펙을 확정합니다.

```markdown
<!-- docs/SPEC.md -->
# BeanCafe 주문 관리 웹 대시보드 SPEC

## 핵심 기능 (In Scope)
1. `POST /api/orders`: 주문 생성 (고객명, 메뉴명, 수량 1~99, 단가 > 0). 초기 상태는 `PENDING`.
2. `GET /api/orders?status=ALL|PENDING|PAID|CANCELLED`: 주문 목록 조회 + 총 결제 금액 요약.
3. `PATCH /api/orders/{id}/status`: 상태 전이 (`PENDING -> PAID`, `PENDING -> CANCELLED`만 허용).
4. `/` 대시보드 화면: 주문 등록 폼, 상태 필터 버튼, 주문 테이블, 결제/취소 액션 버튼.

## 비범위 (Out of Scope)
- 회원가입/로그인(OAuth), 외부 PG 결제 연동은 이번 버전에 포함하지 않는다.

## 완료 기준 (Acceptance Criteria)
- 이미 `PAID` 또는 `CANCELLED` 된 주문을 다시 변경하면 `409 Conflict`를 반환한다.
- `pytest -q`가 100% 통과하고, Playwright MCP로 브라우저에서 주문 생성 → 결제 완료까지 확인된다.
```

---

## 3. Step 2 — 핵심 백엔드 & 테스트 코드 구현 (Vertical Slice)

AI에게 한 번에 전체를 던지지 말고 **슬라이스 1(DB + API + pytest) → 슬라이스 2(프론트 UI + Playwright E2E)** 순서로 지시합니다.

```text
> @docs/SPEC.md 를 읽고 슬라이스 1을 구현해줘:
> - app/db.py, app/models.py, app/main.py 작성
> - tests/test_orders.py 에 정상 생성/조회/상태전이 및 409 예외 테스트 작성
> - pytest -q 실행해 모든 테스트 통과 확인 후 보고해줘.
```

### 완성된 핵심 API 예시 (`app/main.py` — 누락 없는 완전 코드)
```python
# app/main.py
import sqlite3
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

DB_PATH = Path("orders.db")
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"PAID", "CANCELLED"},
    "PAID": set(),
    "CANCELLED": set(),
}


class OrderCreate(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=50)
    menu_name: str = Field(..., min_length=1, max_length=50)
    quantity: int = Field(..., ge=1, le=99)
    unit_price: int = Field(..., gt=0)


class StatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(PAID|CANCELLED)$")


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """SQLite 커넥션을 열고 dict처럼 컬럼명으로 접근할 수 있게 row_factory를 설정합니다."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """orders 테이블이 없으면 생성합니다."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                menu_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                total_amount INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING'
            )
            """
        )


def create_app(db_path: Path = DB_PATH) -> FastAPI:
    """테스트 시 임시 DB 경로를 주입할 수 있도록 앱 팩토리로 구성합니다."""
    init_db(db_path)
    app = FastAPI(title="BeanCafe Order Dashboard")

    @app.get("/")
    def read_dashboard() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.post("/api/orders", status_code=201)
    def create_order(payload: OrderCreate) -> dict:
        total_amount = payload.quantity * payload.unit_price
        with get_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO orders (customer_name, menu_name, quantity, unit_price, total_amount, status)
                VALUES (?, ?, ?, ?, ?, 'PENDING')
                """,
                (payload.customer_name, payload.menu_name, payload.quantity, payload.unit_price, total_amount),
            )
            order_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row)

    @app.get("/api/orders")
    def list_orders(status: str = "ALL") -> dict:
        normalized = status.upper()
        with get_connection(db_path) as conn:
            if normalized == "ALL":
                rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM orders WHERE status = ? ORDER BY id DESC", (normalized,)
                ).fetchall()
        items = [dict(r) for r in rows]
        paid_total = sum(item["total_amount"] for item in items if item["status"] == "PAID")
        return {"items": items, "count": len(items), "paid_total": paid_total}

    @app.patch("/api/orders/{order_id}/status")
    def update_status(order_id: int, payload: StatusUpdate) -> dict:
        with get_connection(db_path) as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="주문을 찾을 수 없습니다.")
            current_status = row["status"]
            if payload.status not in ALLOWED_TRANSITIONS.get(current_status, set()):
                raise HTTPException(
                    status_code=409,
                    detail=f"'{current_status}' 상태에서는 '{payload.status}'로 변경할 수 없습니다.",
                )
            conn.execute("UPDATE orders SET status = ? WHERE id = ?", (payload.status, order_id))
            updated = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(updated)

    return app


app = create_app()
```

---

## 4. Step 3 — AI 개발팀 검증 3종 세트 (단위 테스트 → 브라우저 E2E → 독립 리뷰)

구현이 끝나면 혼자 "잘 됐네" 하고 끝내지 않고 **AI 개발팀 검증 파이프라인**을 돌립니다.

```text
# 1) QA 서브에이전트: 엣지 케이스 테스트 보강 (수량 0, 음수 가격, 이미 결제된 주문 재취소 409)
> qa-verifier 서브에이전트로 tests/test_orders.py의 누락된 경계값 테스트를 추가하고 pytest -q를 통과시켜줘.

# 2) Playwright MCP: 실제 서버를 띄우고 브라우저 화면에서 클릭·콘솔 에러·UI 검증!
> uvicorn app.main:app --port 8000 으로 서버를 띄운 뒤,
> Playwright MCP로 http://localhost:8000 에 접속해서:
> 1) 고객 '김자바', 메뉴 '아메리카노', 수량 2, 단가 4500 입력 후 등록 클릭
> 2) 테이블에 9,000원 PENDING 주문이 표시되는지 확인
> 3) '결제 완료' 버튼 클릭 후 상태가 PAID로 바뀌고 브라우저 콘솔 에러가 0건인지 검증해줘.

# 3) Code Reviewer 서브에이전트: 읽기 전용 독립 보안/버그 감사
> code-reviewer 서브에이전트로 현재 git diff를 리뷰해줘.
```

---

## 🔬 심화 학습 (Deep Dive): 왜 `create_app(db_path)` 팩토리 패턴이 AI 하네스에 결정적일까?

위 코드에서 전역 `app = FastAPI()` 대신 **`create_app(db_path: Path)` 함수(App Factory)**로 감싼 이유를 눈치채셨나요?

- 전역 DB 파일(`orders.db`)을 그대로 쓰면 AI가 `pytest`를 돌릴 때마다 **실제 개발용 DB 파일에 테스트 데이터가 쌓이고, 테스트 실행 순서에 따라 통과/실패가 흔들리는 Flaky Test**가 됩니다!
- 반대로 `create_app(tmp_path / "test.db")`처럼 **의존성 주입(DI)**을 열어두면:
  1. 매 테스트마다 완전히 격리된 임시 DB에서 0.1초 만에 실행되고,
  2. `Stop` Hook과 CI 파이프라인에서 100번 돌려도 100번 똑같이 통과하는 **결정론적 검증 루프**가 완성됩니다!
  *(우리가 Spring 핵심 원리에서 배운 DI의 위력이 Python + AI 하네스에서도 똑같이 빛납니다!)*

---

## 📝 8강 실습 & 자가 점검 퀴즈

### 실습 미션
1. `beancafe-web` 폴더를 만들고 `docs/SPEC.md` + `CLAUDE.md`를 먼저 작성한 뒤, 위 프롬프트 순서대로 Claude Code와 함께 대시보드를 완성해 보세요.
2. 일부러 `ALLOWED_TRANSITIONS`에서 `PAID` 차단 로직을 망가뜨린 뒤 `Stop` Hook이 완료 보고를 막아주는지 테스트해 보세요!

### 퀴즈
> **Q1.** 웹 서비스 프로젝트에서 `pytest` API 테스트가 모두 통과했더라도, 추가로 **Playwright MCP**로 실제 브라우저 검증을 붙이면 어떤 버그들을 잡아낼 수 있을까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>백엔드 API 테스트만으로는 잡지 못하는 <strong>프론트엔드 JavaScript 런타임 콘솔 에러, 잘못된 API 경로(CORS/404), 버튼 클릭 이벤트 바인딩 누락, 화면 레이아웃 깨짐</strong> 등 사용자가 실제로 겪는 종단간(E2E) 결함을 AI가 직접 눈으로 확인하고 즉시 수정할 수 있습니다.</p>
</details>
