# 9강. [실전 프로젝트 2] Python 데이터 파이프라인 자동화

> **프로젝트 목표**: 매일 쌓이는 원천 매출 CSV/JSON 로그를 **수집(Extract) → 정제·검증(Transform & Data Quality Gate) → 일일 리포트 자동 생성(Load & Report)**하는 Python 데이터 파이프라인을 Claude Code와 구축하고, **Headless 모드(`claude -p`)**로 일일 인사이트 요약까지 자동화합니다.

---

## 1. 데이터 파이프라인에서 AI가 가장 자주 내는 사고

웹 개발보다 데이터 파이프라인은 **조용한 실패(Silent Failure)**가 훨씬 무섭습니다.

- ❌ CSV에 `amount = "-5000"`(음수)이나 빈 문자열이 섞였는데 에러 없이 넘어가 매출 총합이 틀어짐
- ❌ 같은 날짜 파일을 두 번 돌렸더니 매출이 **2배로 중복 적재(비멱등성)**됨
- ❌ AI가 결측치(NaN)를 그냥 `0`으로 메워버려 평균 객단가가 왜곡됨

그래서 데이터 파이프라인 하네스의 핵심은 **코드 문법 검사가 아니라 "데이터 품질 계약(Data Quality Gate)"**입니다!

```mermaid
flowchart LR
    R["📥 raw/2026-12-10.csv<br/>(중복·결측·음수 포함 원천 데이터)"] --> E["1. Extract & Clean<br/>중복 order_id 제거 · 타입 정규화"]
    E --> Q{"2. Data Quality Gate<br/>(격리 테이블 분기)"}
    Q -- "정상 행" --> C["✅ clean/orders_clean.json<br/>집계 메트릭 계산"]
    Q -- "불량 행" --> B["🚨 quarantine/bad_rows.json<br/>사유 기록 + 알림"]
    C --> H["3. Headless Claude (-p)<br/>일일 경영 요약 리포트.md 생성"]
```

---

## 2. Step 1 — 파이프라인 전용 `CLAUDE.md` 규칙 세우기

```markdown
# BeanCafe Daily Sales Pipeline — CLAUDE.md

## Commands
- Pipeline Run: `python3 -m pipeline.run --date 2026-12-10`
- Test Suite: `pytest -q`

## Data Engineering Invariants (절대 깨지면 안 되는 불변식)
1. **멱등성(Idempotency)**: 같은 날짜로 파이프라인을 2번 이상 실행해도 출력 파일 결과가 완전히 동일해야 한다.
2. **무손실 격리(Quarantine)**: 음수 금액, 필수값 누락, 알 수 없는 상태값 행은 조용히 버리지 말고 반드시 `quarantine/`에 오류 사유와 함께 저장한다.
3. **Zero-Drop 보존 법칙**: `입력 건수 == 정상 건수 + 중복 제거 건수 + 격리 건수` 등식이 항상 성립해야 한다.
```

---

## 3. Step 2 — 핵심 파이프라인 구현 (`pipeline/run.py`)

모든 헬퍼 함수와 검증 로직이 포함된 완전한 파이프라인 코드입니다.

```python
# pipeline/run.py
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

VALID_STATUSES = {"PAID", "CANCELLED", "REFUNDED"}


def validate_and_parse_row(raw_row: dict) -> tuple[dict | None, str | None]:
    """원천 CSV 1행을 검증해 (정상 레코드, None) 또는 (None, 실패 사유)를 반환합니다."""
    order_id = (raw_row.get("order_id") or "").strip()
    menu = (raw_row.get("menu") or "").strip()
    status = (raw_row.get("status") or "").strip().upper()
    amount_raw = (raw_row.get("amount") or "").strip()

    if not order_id:
        return None, "missing_order_id"
    if not menu:
        return None, "missing_menu"
    if status not in VALID_STATUSES:
        return None, f"invalid_status:{status}"

    try:
        amount = int(amount_raw)
    except ValueError:
        return None, f"non_integer_amount:{amount_raw}"

    if amount <= 0:
        return None, f"non_positive_amount:{amount}"

    return {
        "order_id": order_id,
        "menu": menu,
        "amount": amount,
        "status": status,
    }, None


def build_summary(clean_rows: list[dict], duplicate_count: int, bad_rows: list[dict]) -> dict:
    """정제된 주문 리스트로부터 일일 매출 요약 지표를 계산합니다."""
    menu_sales: dict[str, int] = defaultdict(int)
    paid_total = 0
    paid_count = 0
    cancelled_count = 0

    for row in clean_rows:
        if row["status"] == "PAID":
            paid_total += row["amount"]
            paid_count += 1
            menu_sales[row["menu"]] += row["amount"]
        elif row["status"] in {"CANCELLED", "REFUNDED"}:
            cancelled_count += 1

    top_menus = sorted(menu_sales.items(), key=lambda x: x[1], reverse=True)[:3]
    return {
        "clean_count": len(clean_rows),
        "duplicate_count": duplicate_count,
        "quarantine_count": len(bad_rows),
        "paid_count": paid_count,
        "cancelled_count": cancelled_count,
        "paid_total": paid_total,
        "avg_order_value": round(paid_total / paid_count) if paid_count > 0 else 0,
        "top_menus": [{"menu": m, "sales": s} for m, s in top_menus],
    }


def run_pipeline(input_csv: Path, output_dir: Path) -> dict:
    """CSV 파일을 읽어 정제·중복제거·격리 후 결과 JSON을 멱등하게 덮어씁니다."""
    output_dir.mkdir(parents=True, exist_ok=True)
    seen_ids: set[str] = set()
    clean_rows: list[dict] = []
    bad_rows: list[dict] = []
    duplicate_count = 0
    total_input = 0

    with input_csv.open("r", encoding="utf-8", newline="") as f:
        for line_no, raw_row in enumerate(csv.DictReader(f), start=2):
            total_input += 1
            parsed, error = validate_and_parse_row(raw_row)
            if error is not None:
                bad_rows.append({"line": line_no, "reason": error, "raw": raw_row})
                continue
            if parsed["order_id"] in seen_ids:
                duplicate_count += 1
                continue
            seen_ids.add(parsed["order_id"])
            clean_rows.append(parsed)

    # Zero-Drop 보존 법칙 단언 (데이터 유실 즉시 탐지!)
    assert total_input == len(clean_rows) + duplicate_count + len(bad_rows), "Row count mismatch!"

    summary = build_summary(clean_rows, duplicate_count, bad_rows)
    (output_dir / "clean_orders.json").write_text(
        json.dumps(clean_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "quarantine.json").write_text(
        json.dumps(bad_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="BeanCafe 일일 매출 데이터 파이프라인")
    parser.add_argument("--input", type=Path, required=True, help="원천 CSV 파일 경로")
    parser.add_argument("--out", type=Path, required=True, help="출력 디렉토리 경로")
    args = parser.parse_args()
    summary = run_pipeline(args.input, args.out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
```

---

## 4. Step 3 — 불변식 검증 `pytest` + Headless 자동 리포트 연결

### 데이터 품질 불변식 테스트 (`tests/test_pipeline.py`)
```python
# tests/test_pipeline.py
import json
from pathlib import Path
from pipeline.run import run_pipeline


def write_sample_csv(path: Path) -> None:
    """정상·중복·음수·상태오류가 섞인 테스트용 원천 CSV를 생성합니다."""
    path.write_text(
        "order_id,menu,amount,status\n"
        "O1,아메리카노,4500,PAID\n"
        "O1,아메리카노,4500,PAID\n"      # 중복 ID
        "O2,카페라떼,5500,PAID\n"
        "O3,바닐라라떼,-3000,PAID\n"     # 음수 불량
        "O4,에스프레소,4000,UNKNOWN\n",  # 잘못된 상태
        encoding="utf-8",
    )


def test_pipeline_quality_gate_and_idempotency(tmp_path: Path) -> None:
    csv_path = tmp_path / "sales.csv"
    out_dir = tmp_path / "out"
    write_sample_csv(csv_path)

    first = run_pipeline(csv_path, out_dir)
    second = run_pipeline(csv_path, out_dir)  # 2번 실행해도 완전히 같아야 함!

    assert first == second
    assert first["clean_count"] == 2
    assert first["duplicate_count"] == 1
    assert first["quarantine_count"] == 2
    assert first["paid_total"] == 10000

    bad_rows = json.loads((out_dir / "quarantine.json").read_text(encoding="utf-8"))
    assert len(bad_rows) == 2
```

### Headless Claude로 매일 아침 자동 리포트 생성 (`scripts/daily_job.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

TARGET_DATE="${1:-$(date +%Y-%m-%d)}"
OUT_DIR="data/processed/${TARGET_DATE}"

# 1) 결정론적 Python 파이프라인 실행 (숫자 집계는 100% 코드가 담당!)
python3 -m pipeline.run --input "data/raw/${TARGET_DATE}.csv" --out "${OUT_DIR}"

# 2) 숫자 해석과 리포트 문장 작성만 Headless Claude에게 위임!
claude -p "첨부된 summary.json과 quarantine.json을 바탕으로 경영진용 10줄 이내 일일 매출 브리핑을 마크다운으로 작성해줘. 불량 데이터(quarantine)가 1건 이상이면 반드시 [주의] 섹션에 원인을 명시해." \
  --allowedTools "Read" \
  --max-turns 4 \
  --max-budget-usd 0.20 \
  < "${OUT_DIR}/summary.json" > "${OUT_DIR}/daily_report.md"
```

---

## 🔬 심화 학습 (Deep Dive): 황금 원칙 — "계산은 코드(결정론), 해석은 LLM(추론)"

초보자가 가장 많이 하는 실수는 **"CSV 파일 5,000줄을 통째로 LLM에 넣고 합계랑 평균 계산해줘"**라고 시키는 것입니다.

| 방식 | 정확도 | 비용 | 재현성 |
| :--- | :---: | :---: | :---: |
| ❌ LLM에 원천 CSV 직접 투입해 합산 | 낮음 (산술 환각 발생!) | 매우 비쌈 (수만 토큰) | 실행마다 흔들림 |
| ✅ **Python으로 집계·검증 → 요약 JSON만 LLM에 전달** | **100% 정확** | **수십 원 수준** | **완벽한 재현성** |

파이프라인에서 **합산·중복 제거·불량 격리·보존 법칙(`assert`)**은 100% 결정론적 Python 코드로 고정하고, Claude Code는 **(1) 그 파이프라인과 테스트 코드를 빠르게 구축·유지보수하는 개발 파트너**이자 **(2) 완성된 `summary.json`을 사람이 읽기 좋은 브리핑으로 바꾸는 리포터**로 쓰는 것이 정석입니다!

---

## 📝 9강 실습 & 자가 점검 퀴즈

### 실습 미션
1. `pipeline/run.py`에 **"특정 날짜의 불량률(`quarantine_count / total_input`)이 20%를 넘으면 종료 코드 `1`로 파이프라인을 실패 처리"**하는 품질 임계치 가드를 Claude Code의 `/tdd-feature` 스킬로 추가해 보세요.
2. `pytest -q`가 기존 테스트 + 신규 임계치 테스트까지 모두 통과하는지 확인하세요.

### 퀴즈
> **Q1.** 데이터 파이프라인에서 **멱등성(Idempotency)**과 **격리(Quarantine)**가 중요한 이유는 무엇일까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p><strong>멱등성</strong>이 보장되면 네트워크 오류나 배치 재실행으로 같은 날짜 작업을 2~3번 돌려도 데이터가 중복 적재되지 않습니다. <strong>격리(Quarantine)</strong>가 있으면 불량 행 때문에 전체 배치가 멈추거나 조용히 유실되는 대신, 정상 데이터는 안전하게 처리하고 불량 행만 사유와 함께 추적·복구할 수 있습니다.</p>
</details>
