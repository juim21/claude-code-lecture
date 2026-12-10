# 10강. [실전 프로젝트 3] 사내 운영 자동화 도구 (CLI & MCP)

> **프로젝트 목표**: 우리 팀 개발자들이 매일 반복하는 **"장애 로그 분석 + 릴리즈 노트 자동 생성"** 업무를 **사내 CLI 도구 + 공용 MCP 서버 + 팀 전용 Skill 패키지**로 만들어 동료 PC에서도 1분 만에 설치·실행할 수 있게 배포합니다.

---

## 1. 개인용 프롬프트 → 팀용 "사내 자동화 도구"로 진화하기

지금까지 내 컴퓨터에서만 잘 돌던 자동화를 **팀 전체의 자산**으로 승격시키는 3단계 아키텍처입니다.

```mermaid
flowchart TB
    Dev["👩‍💻 팀원 A / B / C"]
    Dev -->|"1. 터미널 직접 실행"| CLI["⚙️ ops-helper CLI<br/>(Python 패키지)"]
    Dev -->|"2. Claude Code 자연어 호출"| MCP["🔌 ops-helper MCP<br/>(.mcp.json 팀 공유)"]
    Dev -->|"3. 슬래시 명령 1방"| SK["📘 /incident-triage Skill<br/>(.claude/skills/ 팀 공유)"]
    CLI --> CORE["📦 핵심 엔진 (ops_helper/core.py)<br/>로그 파싱 · 에러 그룹핑 · Git 릴리즈 노트"]
    MCP --> CORE
    SK --> MCP
```

> 💡 **설계 핵심**: 비즈니스 로직(`core.py`)을 한 곳에 두고 **CLI 진입점**과 **MCP 진입점**이 같은 함수를 공유하면, 사람이 터미널로 쓰든 AI가 MCP로 호출하든 **항상 100% 똑같은 결과**를 얻습니다!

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
    """로그에 섞인 이메일·JWT·API 키 형태를 마스킹해 외부 전송 사고를 예방합니다."""
    masked = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[REDACTED_EMAIL]", text)
    masked = re.sub(r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]+)", "[REDACTED_TOKEN]", masked)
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
    """지정한 Git 기준(태그/커밋) 이후의 커밋을 feat/fix/etc 카테고리로 분류합니다."""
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

## 3. Step 2 — CLI와 MCP 서버 두 얼굴로 감싸기

### ① MCP 서버 (`ops_helper/mcp_server.py`)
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

### ② 팀 공유 설정 (`.mcp.json` + `.claude/skills/incident-triage/SKILL.md`)
프로젝트 루트에 아래 2개 파일을 커밋하면 팀원 누구든 `git pull`만 해도 사내 AI 운영 도구가 즉시 활성화됩니다!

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

## 4. Step 3 — 팀 배포 & 온보딩 체크리스트

사내 도구는 **"내 PC에서만 잘 됨"**을 넘어야 진짜 완성입니다.

1. **`pyproject.toml` 패키징**: `pip install -e .` 한 줄로 CLI(`ops-helper`)와 MCP(`python3 -m ops_helper.mcp_server`)를 함께 설치되게 패키징합니다.
2. **PII(개인정보) 자동 마스킹 내장**: 위 `mask_sensitive_text()`처럼 이메일·토큰·전화번호를 **LLM에 전달하기 전에 코드 레벨에서 미리 마스킹**합니다.
3. **읽기 전용 기본값**: 사내 운영 1단계 도구는 **로그 분석·이슈 요약·초안 작성(Read-Only)**까지만 자동화하고, 실제 재기동·롤백·배포는 사람이 최종 승인하도록 경계를 긋습니다.

---

## 🔬 심화 학습 (Deep Dive): 왜 "로그 전체 `Read`"보다 "MCP 사전 집계 + 마스킹"이 압도적인가?

실무 운영 서버 로그 파일은 하루치만 해도 **50MB(수십만 줄)**를 쉽게 넘깁니다.

- ❌ 에이전트에게 `Read(app.log)`를 시키면: 컨텍스트 창이 순식간에 터지고, 고객 이메일·인증 토큰이 그대로 LLM 프롬프트에 유출될 위험이 생깁니다.
- ✅ `triage_incident_log` MCP 도구를 거치면:
  1. 로컬 Python이 50MB를 0.2초 만에 파싱해 **핵심 에러 Top 5 (20줄 JSON)**로 압축하고,
  2. 개인정보·토큰을 **로컬에서 선제 마스킹**한 뒤 안전한 요약만 Claude Code에 전달합니다!

이것이 바로 **엔터프라이즈급 AI 사내 도구 설계의 핵심 패턴(Local Pre-processing + PII Redaction + LLM Reasoning)**입니다.

---

## 📝 10강 실습 & 자가 점검 퀴즈

### 실습 미션
1. `sample.log`에 `INFO`, `WARN`, `ERROR`(이메일과 `Bearer secret123` 포함) 10줄을 임의로 작성하세요.
2. `pytest`로 `mask_sensitive_text`가 이메일과 토큰을 `[REDACTED_...]`로 치환하는지 테스트한 뒤, Claude Code에서 `/incident-triage sample.log`를 실행해 보세요!

### 퀴즈
> **Q1.** 사내 로그 분석 MCP 도구에서 로그 원본을 AI에게 넘기기 전에 로컬 Python 코드로 먼저 수행해야 하는 필수 보안 처리 1가지와 성능 처리 1가지는 무엇일까요?

<details class="quiz-answer">
<summary>정답 확인</summary>
<p>1) <strong>보안 처리 (PII/시크릿 마스킹)</strong>: 이메일, 전화번호, JWT, API 키 같은 민감 정보를 LLM으로 전송되기 전에 로컬에서 <code>[REDACTED]</code>로 치환합니다.<br/>
2) <strong>성능/컨텍스트 처리 (사전 필터링·집계)</strong>: 수만 줄 로그 전체를 보내지 않고 <code>ERROR</code> 빈도 Top N만 압축 요약해 컨텍스트 폭발과 토큰 낭비를 막습니다.</p>
</details>
