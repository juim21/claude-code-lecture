# 10강. [실전 프로젝트 3] 사내 운영 자동화 도구 (CLI & MCP)

> **프로젝트 목표**: 우리 팀 개발자들이 매일 반복하는 **"장애 로그 분석 + 릴리즈 노트 자동 생성"** 업무를 **설치 가능한 Python 패키지(`pyproject.toml`) + CLI(`ops-helper`) + 공용 MCP 서버 + 팀 전용 Skill**로 완성해 동료 PC에서도 `pip install -e .` 한 줄로 바로 쓸 수 있게 패키징합니다.

---

## 1. 개인용 프롬프트 → 팀용 "사내 자동화 패키지" 아키텍처

```mermaid
flowchart TB
    Dev["👩‍💻 팀원 A / B / C"]
    Dev -->|"1. 터미널 직접 실행"| CLI["⚙️ ops-helper CLI<br/>(ops_helper/cli.py)"]
    Dev -->|"2. Claude Code 자연어 호출"| MCP["🔌 ops-helper MCP<br/>(ops_helper/mcp_server.py)"]
    Dev -->|"3. 슬래시 명령 1방"| SK["📘 /incident-triage Skill<br/>(.claude/skills/ 팀 공유)"]
    CLI --> CORE["📦 핵심 엔진 (ops_helper/core.py)<br/>PII 마스킹 · 로그 집계 · Git 릴리즈 노트"]
    MCP --> CORE
    SK --> MCP
```

### 패키지 전체 구조
```text
team-ops-helper/
├── pyproject.toml              # pip install -e . 한 줄 설치 + CLI 등록
├── .mcp.json                   # 팀 공유 MCP 연결 설정
├── .claude/skills/incident-triage/SKILL.md
├── ops_helper/
│   ├── __init__.py
│   ├── core.py                 # 핵심 로직 (PII 마스킹 + 로그 분석 + 릴리즈 노트)
│   ├── cli.py                  # 터미널 CLI 진입점 (ops-helper 명령)
│   └── mcp_server.py           # FastMCP 서버 진입점
└── tests/
    └── test_ops_helper.py      # PII 마스킹 + 로그 분석 자동 테스트
```

---

## 2. Step 1 — 공통 핵심 엔진 구현 (`ops_helper/core.py`)

```python
# ops_helper/core.py
import re
import subprocess
from collections import Counter
from pathlib import Path

LOG_PATTERN = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+\[(?P<level>INFO|WARN|ERROR)\]\s+(?P<service>[\w-]+)\s+-\s+(?P<message>.+)$"
)


def mask_sensitive_text(text: str) -> str:
    """로그에 섞인 이메일·JWT·API 키·전화번호 형태를 마스킹해 외부 전송 사고를 예방합니다."""
    masked = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[REDACTED_EMAIL]", text)
    masked = re.sub(r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]+)", "[REDACTED_TOKEN]", masked)
    masked = re.sub(r"\b010-\d{3,4}-\d{4}\b", "[REDACTED_PHONE]", masked)
    return masked


def analyze_log_file(log_path: Path, top_n: int = 5) -> dict:
    """서버 로그 파일에서 ERROR/WARN 건수와 가장 빈번한 에러 원인 Top N을 추출합니다."""
    if not log_path.exists():
        raise FileNotFoundError(f"로그 파일을 찾을 수 없습니다: {log_path}")

    level_counts: Counter[str] = Counter()
    service_errors: Counter[str] = Counter()
    error_messages: Counter[str] = Counter()

    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = LOG_PATTERN.match(line.strip())
        if not match:
            continue
        level = match.group("level")
        service = match.group("service")
        message = mask_sensitive_text(match.group("message"))
        level_counts[level] += 1
        if level == "ERROR":
            service_errors[service] += 1
            error_messages[f"[{service}] {message}"] += 1

    return {
        "file": str(log_path),
        "levels": dict(level_counts),
        "errors_by_service": dict(service_errors),
        "top_errors": [
            {"error": msg, "count": cnt} for msg, cnt in error_messages.most_common(top_n)
        ],
    }


def collect_release_commits(since_ref: str = "HEAD~10", repo_path: Path = Path(".")) -> dict:
    """지정한 Git 기준(태그/커밋) 이후의 커밋을 feat/fix/refactor 카테고리로 분류합니다."""
    result = subprocess.run(
        ["git", "-C", str(repo_path), "log", f"{since_ref}..HEAD", "--pretty=format:%h|%s"],
        capture_output=True,
        text=True,
        check=True,
    )
    groups: dict[str, list[str]] = {"feat": [], "fix": [], "refactor": [], "other": []}
    for line in result.stdout.splitlines():
        if "|" not in line:
            continue
        sha, subject = line.split("|", 1)
        entry = f"- `{sha}` {subject}"
        if subject.startswith("feat"):
            groups["feat"].append(entry)
        elif subject.startswith("fix"):
            groups["fix"].append(entry)
        elif subject.startswith("refactor"):
            groups["refactor"].append(entry)
        else:
            groups["other"].append(entry)
    return groups
```

---

## 3. Step 2 — CLI, MCP 서버, `pyproject.toml` 패키징 (완전 코드)

### ① 터미널 CLI 진입점 (`ops_helper/cli.py`)
```python
# ops_helper/cli.py
import argparse
import json
from pathlib import Path
from ops_helper.core import analyze_log_file, collect_release_commits


def main() -> None:
    parser = argparse.ArgumentParser(prog="ops-helper", description="사내 장애 로그 분석 및 릴리즈 노트 CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_log = sub.add_parser("triage", help="서버 로그 파일 ERROR 통계 및 Top N 원인 분석")
    p_log.add_argument("log_file", type=Path, help="분석할 로그 파일 경로")
    p_log.add_argument("--top", type=int, default=5, help="상위 N개 에러 출력 (기본 5)")

    p_rel = sub.add_parser("release-notes", help="Git 커밋 기반 릴리즈 노트 JSON 생성")
    p_rel.add_argument("--since", default="HEAD~10", help="기준 Git ref (예: v1.0.0)")
    p_rel.add_argument("--repo", type=Path, default=Path("."), help="Git 저장소 경로")

    args = parser.parse_args()
    if args.command == "triage":
        output = analyze_log_file(args.log_file, top_n=args.top)
    else:
        output = collect_release_commits(since_ref=args.since, repo_path=args.repo)

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
```

### ② MCP 서버 진입점 (`ops_helper/mcp_server.py`)
```python
# ops_helper/mcp_server.py
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from ops_helper.core import analyze_log_file, collect_release_commits

mcp = FastMCP("team-ops-helper")


@mcp.tool()
def triage_incident_log(log_file: str, top_n: int = 5) -> dict:
    """서버 로그 파일에서 민감정보를 자동 마스킹한 뒤 ERROR 통계와 Top N 원인을 반환합니다."""
    return analyze_log_file(Path(log_file), top_n=top_n)


@mcp.tool()
def draft_release_notes(since_ref: str = "HEAD~10", repo_dir: str = ".") -> dict:
    """지정한 태그/커밋 이후 변경 이력을 feat/fix/refactor별로 묶어 반환합니다."""
    return collect_release_commits(since_ref=since_ref, repo_path=Path(repo_dir))


if __name__ == "__main__":
    mcp.run(transport="stdio")
```

### ③ 1줄 설치 패키징 (`pyproject.toml`)
```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "team-ops-helper"
version = "0.1.0"
description = "BeanCafe 팀용 장애 로그 분석 & 릴리즈 노트 CLI/MCP 도구"
requires-python = ">=3.11"
dependencies = ["mcp[cli]>=1.2.0"]

[project.scripts]
ops-helper = "ops_helper.cli:main"

[tool.setuptools.packages.find]
include = ["ops_helper*"]
```

### ④ PII 마스킹 & 로그 파싱 자동 테스트 (`tests/test_ops_helper.py`)
```python
# tests/test_ops_helper.py
from pathlib import Path
from ops_helper.core import analyze_log_file, mask_sensitive_text


def test_mask_sensitive_text_redacts_pii_and_tokens() -> None:
    raw = "user=kim@beancafe.kr phone=010-1234-5678 auth=Bearer eyJhbGciOi.secret token=sk-live12345678"
    masked = mask_sensitive_text(raw)
    assert "kim@beancafe.kr" not in masked
    assert "010-1234-5678" not in masked
    assert "eyJhbGciOi" not in masked
    assert "sk-live12345678" not in masked
    assert "[REDACTED_EMAIL]" in masked
    assert "[REDACTED_PHONE]" in masked
    assert "[REDACTED_TOKEN]" in masked


def test_analyze_log_file_groups_errors_and_masks_pii(tmp_path: Path) -> None:
    log_file = tmp_path / "app.log"
    log_file.write_text(
        "2026-12-10 09:00:01 [INFO] order-api - server started\n"
        "2026-12-10 09:01:10 [ERROR] payment-api - timeout for user kim@test.com\n"
        "2026-12-10 09:01:15 [ERROR] payment-api - timeout for user lee@test.com\n"
        "2026-12-10 09:02:00 [WARN] order-api - slow query 1200ms\n",
        encoding="utf-8",
    )
    report = analyze_log_file(log_file, top_n=3)
    assert report["levels"] == {"INFO": 1, "ERROR": 2, "WARN": 1}
    assert report["errors_by_service"] == {"payment-api": 2}
    # 두 명의 다른 이메일이 마스킹되어 동일한 에러 패턴 2건으로 깔끔하게 합쳐짐!
    assert report["top_errors"][0]["count"] == 2
    assert "[REDACTED_EMAIL]" in report["top_errors"][0]["error"]
```

### 팀 공유 설정 (`.mcp.json` + `.claude/skills/incident-triage/SKILL.md`)
```json
// .mcp.json (팀 Git 저장소에 커밋)
{
  "mcpServers": {
    "team-ops-helper": {
      "command": "python3",
      "args": ["-m", "ops_helper.mcp_server"]
    }
  }
}
```

```markdown
<!-- .claude/skills/incident-triage/SKILL.md -->
---
name: incident-triage
description: 서버 장애 로그를 분석해 근본 원인 후보, 관련 코드 위치, 즉시 대응 체크리스트를 생성합니다.
argument-hint: "<로그 파일 경로>"
---

# 장애 1차 분석(Incident Triage)

대상 로그: **$ARGUMENTS**

1. `team-ops-helper` MCP의 `triage_incident_log` 도구로 로그를 분석한다. (직접 로그 전체를 통째로 읽지 말 것 — 민감정보 마스킹 & 토큰 절약!)
2. Top 3 에러 메시지와 관련된 프로젝트 소스 파일을 `Grep`으로 찾아 `파일:줄번호`를 매핑한다.
3. 아래 3단 포맷으로 사내 슬랙 공유용 장애 보고 초안을 출력한다:
   - **영향 범위 & 빈도**
   - **추정 근본 원인 (코드 위치 포함)**
   - **즉시 확인/복구 체크리스트 3가지**
```

---

## 4. Step 3 — 팀원 온보딩 1분 실행 & 실전 세션 로그

```bash
# 팀원 PC에서 설치 (딱 1줄!)
pip install -e .

# 1) 터미널 CLI로 직접 사용
ops-helper triage sample.log --top 3
ops-helper release-notes --since HEAD~5

# 2) Claude Code에서 /incident-triage 스킬로 호출!
```

```text
[실전 터미널 세션 — /incident-triage sample.log]
나: /incident-triage sample.log
AI: → MCP 호출: team-ops-helper.triage_incident_log(log_file="sample.log", top_n=5)
    → 응답(20줄 JSON): payment-api timeout 2건([REDACTED_EMAIL] 마스킹 완료!)
    → Grep("payment-api")로 결제 클라이언트 타임아웃 설정(OrderPaymentClient.java:42) 확인
    → 슬랙 공유용 3단 장애 보고 초안 출력 완료!
```

---

## 🔬 심화 학습 (Deep Dive): 왜 "로그 전체 `Read`"보다 "MCP 사전 집계 + 마스킹"이 압도적인가?

실무 운영 서버 로그 파일은 하루치만 해도 **50MB(수십만 줄)**를 쉽게 넘깁니다.

- ❌ 에이전트에게 `Read(app.log)`를 시키면: 컨텍스트 창이 순식간에 터지고, 고객 이메일·인증 토큰이 그대로 LLM 프롬프트에 유출될 위험이 생깁니다.
- ✅ `triage_incident_log` MCP 도구를 거치면:
  1. 로컬 Python이 50MB를 0.2초 만에 파싱해 **핵심 에러 Top 5 (20줄 JSON)**로 압축하고,
  2. 개인정보·토큰을 **로컬에서 선제 마스킹**해 보안을 지키며,
  3. 놀랍게도 이메일이 `[REDACTED_EMAIL]`로 치환되면서 **서로 다른 고객에게 발생한 같은 버그가 하나의 에러 그룹으로 자동 집계**되는 보너스 효과까지 얻습니다!

---

## 📝 10강 실습 & 자가 점검 퀴즈

### 실습 미션
1. `team-ops-helper` 폴더를 만들고 `pip install -e . && pytest -q`가 통과하는지 확인하세요.
2. `sample.log`를 만들어 `ops-helper triage sample.log` CLI 실행과 Claude Code의 `/incident-triage sample.log` 실행 결과를 비교해 보세요!

### 퀴즈
> **Q1.** 사내 로그 분석 MCP 도구에서 로그 원본을 AI에게 넘기기 전에 로컬 Python 코드로 먼저 수행해야 하는 필수 보안 처리 1가지와 성능 처리 1가지는 무엇일까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>1) <strong>보안 처리 (PII/시크릿 마스킹)</strong>: 이메일, 전화번호, JWT, API 키 같은 민감 정보를 LLM으로 전송되기 전에 로컬에서 <code>[REDACTED]</code>로 치환합니다.<br/>
2) <strong>성능/컨텍스트 처리 (사전 필터링·집계)</strong>: 수만 줄 로그 전체를 보내지 않고 <code>ERROR</code> 빈도 Top N만 압축 요약해 컨텍스트 폭발과 토큰 낭비를 막습니다.</p>
</details>
