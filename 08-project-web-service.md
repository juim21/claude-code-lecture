# 8강. [실전 프로젝트 1] 웹 서비스 풀스택 구축

> **프로젝트 목표**: 혼자서 AI 개발팀(Plan Mode + `CLAUDE.md` + `qa-verifier` + `code-reviewer` + Playwright MCP + Stop Hook)을 지휘해 **BeanCafe 주문 관리 웹 대시보드(FastAPI + SQLite + 단일 HTML/JS 프론트엔드)**를 기획 → 구현 → E2E 검증 → 배포 준비까지 **생략 없는 100% 실행 가능한 코드**로 완주합니다.

---

## 1. 프로젝트 아키텍처 & 실행 준비

이번 프로젝트는 무거운 프론트엔드 빌드 도구 없이 **Python FastAPI + SQLite + 순수 HTML/CSS/JS**로 10분 만에 실행하고 테스트까지 돌릴 수 있는 풀스택 웹 서비스입니다. *(11강에서는 Java/Spring Boot `beancafe-core` 전용 하네스 실전 프로젝트도 다룹니다!)*

```mermaid
flowchart LR
    UI["🌐 대시보드 UI<br/>(static/index.html)<br/>주문 생성 · 상태 필터 · 취소"] <-->|"REST JSON"| API["⚡ FastAPI 백엔드<br/>(app/main.py)<br/>입력 검증 · 상태 전이"]
    API <--> DB[("🗄️ SQLite DB<br/>(orders.db)")]
    PW["🎭 Playwright MCP<br/>실제 브라우저 클릭 & 검증"] -.-> UI
    PT["🧪 pytest + TestClient<br/>Stop Hook 자동 게이트"] -.-> API
```

### 폴더 구조 & 의존성 설치
```text
beancafe-web/
├── requirements.txt
├── CLAUDE.md
├── .claude/
│   ├── settings.json           # pytest allow + .env deny + Stop Hook
│   └── agents/
│       ├── code-reviewer.md
│       └── qa-verifier.md
├── docs/
│   └── SPEC.md                 # 1단계: 스펙 문서 (SSOT)
├── app/
│   ├── __init__.py
│   └── main.py                 # FastAPI 엔드포인트 + SQLite + 정적 UI 서빙
├── static/
│   └── index.html              # 주문 관리 대시보드 UI (완전판)
└── tests/
    └── test_orders.py          # API + 상태 전이 + 경계값 자동 테스트 (완전판)
```

```bash
# 프로젝트 생성 및 패키지 설치
mkdir -p beancafe-web/app beancafe-web/static beancafe-web/tests beancafe-web/docs
cd beancafe-web && git init
python3 -m venv .venv && source .venv/bin/activate
cat << 'EOF' > requirements.txt
fastapi>=0.115.0
uvicorn>=0.32.0
pytest>=8.3.0
httpx>=0.28.0
EOF
pip install -r requirements.txt
touch app/__init__.py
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

## 3. Step 2 — 100% 실행 가능한 백엔드·프론트엔드·테스트 전체 코드

### ① 백엔드 API & SQLite (`app/main.py`)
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

### ② 대시보드 프론트엔드 (`static/index.html` — 누락 없는 완전 코드)
```html
<!-- static/index.html -->
<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>BeanCafe 주문 관리 대시보드</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 860px; margin: 28px auto; padding: 0 16px; background: #f8fafc; color: #0f172a; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 18px; margin-bottom: 18px; }
    form { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; }
    input, button { padding: 9px 12px; border-radius: 8px; border: 1px solid #cbd5e1; font-size: 14px; }
    button { background: #ea580c; color: #fff; border: 0; font-weight: 700; cursor: pointer; }
    .filters { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }
    .filter-btn { background: #e2e8f0; color: #334155; }
    .filter-btn.active { background: #0f172a; color: #fff; }
    table { width: 100%; border-collapse: collapse; font-size: 14px; }
    th, td { padding: 10px 8px; border-bottom: 1px solid #e2e8f0; text-align: left; }
    .badge { padding: 3px 8px; border-radius: 999px; font-size: 12px; font-weight: 700; }
    .PENDING { background: #fef3c7; color: #92400e; }
    .PAID { background: #d1fae5; color: #065f46; }
    .CANCELLED { background: #fee2e2; color: #991b1b; }
    .action-btn { padding: 5px 9px; font-size: 12px; margin-right: 4px; }
    .btn-cancel { background: #64748b; }
    #errorMsg { color: #dc2626; font-size: 13px; margin-top: 8px; font-weight: 600; }
  </style>
</head>
<body>
  <h1>☕ BeanCafe 주문 관리 대시보드</h1>

  <div class="card">
    <h3>새 주문 등록</h3>
    <form id="orderForm">
      <input id="customerName" placeholder="고객명 (예: 김자바)" required />
      <input id="menuName" placeholder="메뉴명 (예: 아메리카노)" required />
      <input id="quantity" type="number" min="1" max="99" value="1" required />
      <input id="unitPrice" type="number" min="100" step="100" value="4500" required />
      <button type="submit">주문 등록</button>
    </form>
    <div id="errorMsg"></div>
  </div>

  <div class="card">
    <div class="filters">
      <button type="button" class="filter-btn active" onclick="setFilter('ALL', this)">전체</button>
      <button type="button" class="filter-btn" onclick="setFilter('PENDING', this)">대기(PENDING)</button>
      <button type="button" class="filter-btn" onclick="setFilter('PAID', this)">결제완료(PAID)</button>
      <button type="button" class="filter-btn" onclick="setFilter('CANCELLED', this)">취소(CANCELLED)</button>
      <strong style="margin-left:auto;">결제 합계: <span id="paidTotal">0</span>원</strong>
    </div>
    <table>
      <thead>
        <tr><th>#</th><th>고객</th><th>메뉴</th><th>수량</th><th>합계</th><th>상태</th><th>액션</th></tr>
      </thead>
      <tbody id="orderRows"></tbody>
    </table>
  </div>

  <script>
    let currentStatus = 'ALL';

    function escapeHtml(text) {
      return String(text).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
    }

    async function loadOrders() {
      const res = await fetch('/api/orders?status=' + encodeURIComponent(currentStatus));
      const data = await res.json();
      document.getElementById('paidTotal').textContent = data.paid_total.toLocaleString();
      const tbody = document.getElementById('orderRows');
      tbody.innerHTML = data.items.map(o => `
        <tr>
          <td>${o.id}</td>
          <td>${escapeHtml(o.customer_name)}</td>
          <td>${escapeHtml(o.menu_name)}</td>
          <td>${o.quantity}</td>
          <td>${o.total_amount.toLocaleString()}원</td>
          <td><span class="badge ${o.status}">${o.status}</span></td>
          <td>
            ${o.status === 'PENDING'
              ? `<button class="action-btn" onclick="changeStatus(${o.id}, 'PAID')">결제 완료</button>`
                + `<button class="action-btn btn-cancel" onclick="changeStatus(${o.id}, 'CANCELLED')">취소</button>`
              : '-'}
          </td>
        </tr>
      `).join('');
    }

    function setFilter(status, btn) {
      currentStatus = status;
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      loadOrders();
    }

    async function changeStatus(orderId, nextStatus) {
      const errBox = document.getElementById('errorMsg');
      errBox.textContent = '';
      const res = await fetch(`/api/orders/${orderId}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus })
      });
      if (!res.ok) {
        const err = await res.json();
        errBox.textContent = err.detail || '상태 변경 실패';
      }
      await loadOrders();
    }

    document.getElementById('orderForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('errorMsg');
      errBox.textContent = '';
      const payload = {
        customer_name: document.getElementById('customerName').value.trim(),
        menu_name: document.getElementById('menuName').value.trim(),
        quantity: Number(document.getElementById('quantity').value),
        unit_price: Number(document.getElementById('unitPrice').value)
      };
      const res = await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        errBox.textContent = '입력값을 확인하세요 (수량 1~99, 단가 > 0).';
        return;
      }
      e.target.reset();
      document.getElementById('quantity').value = 1;
      document.getElementById('unitPrice').value = 4500;
      await loadOrders();
    });

    loadOrders();
  </script>
</body>
</html>
```

### ③ API + 경계값 자동 테스트 (`tests/test_orders.py` — 완전 코드)
```python
# tests/test_orders.py
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app


def make_client(tmp_path: Path) -> TestClient:
    """매 테스트마다 격리된 임시 SQLite DB로 FastAPI TestClient를 생성합니다."""
    app = create_app(db_path=tmp_path / "test_orders.db")
    return TestClient(app)


def test_create_list_and_pay_order(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    created = client.post(
        "/api/orders",
        json={"customer_name": "김자바", "menu_name": "아메리카노", "quantity": 2, "unit_price": 4500},
    )
    assert created.status_code == 201
    order = created.json()
    assert order["total_amount"] == 9000
    assert order["status"] == "PENDING"

    paid = client.patch(f"/api/orders/{order['id']}/status", json={"status": "PAID"})
    assert paid.status_code == 200
    assert paid.json()["status"] == "PAID"

    summary = client.get("/api/orders?status=PAID").json()
    assert summary["count"] == 1
    assert summary["paid_total"] == 9000


def test_reject_invalid_status_transition_with_409(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    order_id = client.post(
        "/api/orders",
        json={"customer_name": "이스프링", "menu_name": "라떼", "quantity": 1, "unit_price": 5500},
    ).json()["id"]

    assert client.patch(f"/api/orders/{order_id}/status", json={"status": "PAID"}).status_code == 200
    conflict = client.patch(f"/api/orders/{order_id}/status", json={"status": "CANCELLED"})
    assert conflict.status_code == 409


def test_reject_invalid_quantity_and_negative_price(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    bad_qty = client.post(
        "/api/orders",
        json={"customer_name": "테스터", "menu_name": "아메리카노", "quantity": 0, "unit_price": 4500},
    )
    bad_price = client.post(
        "/api/orders",
        json={"customer_name": "테스터", "menu_name": "아메리카노", "quantity": 1, "unit_price": -1000},
    )
    assert bad_qty.status_code == 422
    assert bad_price.status_code == 422
```

### 로컬 즉시 실행 & 테스트 확인
```bash
pytest -q                                  # 3 passed in 0.2s
uvicorn app.main:app --reload --port 8000  # 브라우저에서 http://localhost:8000 접속!
```

---

## 4. Step 3 — 실제 터미널 턴별 대화 시나리오 (Before → 검증 → 완성)

실제로 Claude Code와 어떻게 대화를 주고받는지 **4턴 실전 로그**로 확인해 보세요.

```text
[Turn 1 — Plan Mode (Shift+Tab)]
나: @docs/SPEC.md 를 읽고 구현 계획을 슬라이스 1(백엔드+pytest)과 슬라이스 2(프론트 UI)로 나눠서 제안해줘.
AI: (읽기 전용 분석) app/main.py 팩토리 패턴, tests/test_orders.py 3개 시나리오, static/index.html 구성을 제안합니다.

[Turn 2 — Normal/Auto Mode로 슬라이스 1 구현]
나: 계획 승인! 슬라이스 1 먼저 구현하고 pytest -q 통과 결과를 보여줘.
AI: app/main.py, tests/test_orders.py 작성 → Bash(pytest -q) 실행 → "3 passed in 0.18s"

[Turn 3 — 슬라이스 2 구현 + Playwright MCP 실제 브라우저 검증]
나: 이제 static/index.html 작성하고 서버 띄운 뒤 Playwright MCP로 주문 등록→결제 완료까지 눌러보고 콘솔 에러가 0건인지 검증해줘.
AI: static/index.html 작성 → Playwright 접속 → 폼 입력 & 클릭 →
    ⚠️ 발견: "고객명에 <script>가 들어가면 innerHTML XSS 위험이 있습니다!"
    → escapeHtml() 헬퍼 추가 후 재검증 → 콘솔 에러 0건, 결제 합계 9,000원 확인!

[Turn 4 — 독립 감사 (Subagent)]
나: code-reviewer 서브에이전트로 현재 git diff를 감사해줘.
AI: [code-reviewer] CRITICAL 0건, WARNING 1건(orders.db를 .gitignore에 추가 권장), PASS: create_app 팩토리 격리 우수.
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
1. 위 3개 파일(`app/main.py`, `static/index.html`, `tests/test_orders.py`)을 그대로 만들고 `pytest -q`와 `uvicorn app.main:app --port 8000`을 실행해 보세요.
2. 일부러 `ALLOWED_TRANSITIONS`에서 `PAID` 차단 로직을 망가뜨린 뒤 `Stop` Hook이 완료 보고를 막아주는지 테스트해 보세요!

### 퀴즈
> **Q1.** 웹 서비스 프로젝트에서 `pytest` API 테스트가 모두 통과했더라도, 추가로 **Playwright MCP**로 실제 브라우저 검증을 붙이면 어떤 버그들을 잡아낼 수 있을까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>백엔드 API 테스트만으로는 잡지 못하는 <strong>프론트엔드 JavaScript 런타임 콘솔 에러, 잘못된 API 경로(CORS/404), 버튼 클릭 이벤트 바인딩 누락, XSS·레이아웃 깨짐</strong> 등 사용자가 실제로 겪는 종단간(E2E) 결함을 AI가 직접 눈으로 확인하고 즉시 수정할 수 있습니다.</p>
</details>
