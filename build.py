#!/usr/bin/env python3
"""Build a polished, mobile-first standalone HTML viewer for Claude Code Practical Guide."""

import html
import json
import re
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
OUT_FILE = SRC_DIR / "index.html"

CHAPTERS = [
    ("intro", "README.md", "🏠", "강의 소개 & 전체 로드맵", "Claude Code 소개"),
    ("ch01", "01-setup-and-basics.md", "1강", "설치부터 터미널 핵심 조작까지", "1강. 설치·터미널 기초"),
    ("ch02", "02-workflow-and-context.md", "2강", "워크플로우 & 컨텍스트 완전 정복", "2강. Plan·컨텍스트"),
    ("ch03", "03-claude-md-and-permissions.md", "3강", "계층형 CLAUDE.md·Rules & 권한", "3강. CLAUDE.md·권한"),
    ("ch04", "04-skills-and-commands.md", "4강", "Skills & 커스텀 명령어 표준화", "4강. Skills & 명령어"),
    ("ch05", "05-subagents-and-team.md", "5강", "Subagents & Worktree AI 개발팀", "5강. Subagents 팀"),
    ("ch06", "06-mcp-and-custom-server.md", "6강", "MCP 연동 & Python 커스텀 서버", "6강. MCP & FastMCP"),
    ("ch07", "07-hooks-and-headless-ci.md", "7강", "Hooks & Headless CI/CD 게이트", "7강. Hooks & CI/CD"),
    ("ch08", "08-project-web-service.md", "8강", "[프로젝트 1] 웹 서비스 풀스택", "8강. 프로젝트 1: 웹"),
    ("ch09", "09-project-data-pipeline.md", "9강", "[프로젝트 2] 데이터 파이프라인", "9강. 프로젝트 2: 데이터"),
    ("ch10", "10-project-internal-tool.md", "10강", "[프로젝트 3] 사내 자동화 도구", "10강. 프로젝트 3: 사내도구"),
    ("ch11", "11-project-spring-beancafe.md", "11강", "[프로젝트 4] Java/Spring 하네스", "11강. 프로젝트 4: Spring"),
    ("ch12", "12-cheatsheet-and-qa.md", "부록", "치트시트 & 트러블슈팅 Q&A 15선", "부록. 치트시트 & Q&A"),
]

FILE_TO_ID = {fname: cid for cid, fname, *_ in CHAPTERS}


def highlight_java(code: str) -> str:
    escaped = html.escape(code)
    token_pattern = re.compile(
        r'(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)'
        r'|(?P<string>&quot;(?:\\.|[^&])*?&quot;)'
        r'|(?P<annotation>@[A-Za-z_][A-Za-z0-9_]*)'
        r'|(?P<keyword>\b(?:public|private|protected|class|interface|enum|record|abstract|extends|implements|new|return|if|else|for|while|try|catch|finally|throw|throws|static|final|void|int|long|boolean|import|package|this|super|null|true|false)\b)'
        r'|(?P<number>\b\d[\d_]*\b)'
    )
    return token_pattern.sub(lambda m: f'<span class="tok-{m.lastgroup}">{m.group(0)}</span>', escaped)


def highlight_python(code: str) -> str:
    escaped = html.escape(code)
    token_pattern = re.compile(
        r'(?P<comment>#[^\n]*)'
        r'|(?P<string>&quot;&quot;&quot;[\s\S]*?&quot;&quot;&quot;|&quot;(?:\\.|[^&])*?&quot;|&#x27;(?:\\.|[^&])*?&#x27;)'
        r'|(?P<annotation>@[A-Za-z_][A-Za-z0-9_.]*)'
        r'|(?P<keyword>\b(?:def|class|return|if|elif|else|for|while|in|not|and|or|try|except|finally|raise|with|as|import|from|pass|continue|break|assert|None|True|False)\b)'
        r'|(?P<number>\b\d+\b)'
    )
    return token_pattern.sub(lambda m: f'<span class="tok-{m.lastgroup}">{m.group(0)}</span>', escaped)


def highlight_json(code: str) -> str:
    escaped = html.escape(code)
    token_pattern = re.compile(
        r'(?P<comment>//[^\n]*)'
        r'|(?P<annotation>&quot;[^&]+?&quot;)(?=\s*:)'
        r'|(?P<string>&quot;(?:\\.|[^&])*?&quot;)'
        r'|(?P<number>\b\d+\b)'
        r'|(?P<keyword>\b(?:true|false|null)\b)'
    )
    return token_pattern.sub(lambda m: f'<span class="tok-{m.lastgroup}">{m.group(0)}</span>', escaped)


def render_inline_no_links(text: str) -> str:
    text = text.replace(r'$N^2$', '`N^2`')
    text = text.replace(r'\$', '$')
    text = html.escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)', r'<em>\1</em>', text)
    return text


def render_inline(text: str) -> str:
    text = text.replace(r'$N^2$', '`N^2`')
    text = text.replace(r'\$', '$')

    code_placeholders = []

    def save_code(m: re.Match) -> str:
        idx = len(code_placeholders)
        code_placeholders.append(f'<code>{html.escape(m.group(1))}</code>')
        return f"\x00CODE{idx}\x00"

    text = re.sub(r'`([^`]+)`', save_code, text)

    link_placeholders = []

    def save_link(m: re.Match) -> str:
        label_raw, href = m.group(1), m.group(2).strip()
        label = render_inline_no_links(label_raw)
        clean_href = href.lstrip("./")
        if clean_href in FILE_TO_ID:
            cid = FILE_TO_ID[clean_href]
            tag = f'<a href="#{cid}" class="chapter-link" data-chapter="{cid}">{label}</a>'
        else:
            tag = f'<a href="{html.escape(href)}" target="_blank" rel="noopener">{label}</a>'
        idx = len(link_placeholders)
        link_placeholders.append(tag)
        return f"\x00LINK{idx}\x00"

    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', save_link, text)
    text = render_inline_no_links(text)
    for idx, tag in enumerate(link_placeholders):
        text = text.replace(f"\x00LINK{idx}\x00", tag)
    for idx, tag in enumerate(code_placeholders):
        text = text.replace(f"\x00CODE{idx}\x00", tag)
    return text


def parse_list(lines: list[str], start: int) -> tuple[str, int]:
    n = len(lines)
    i = start
    first_m = re.match(r'^(\s*)([-*]|\d+\.)\s+(.*)$', lines[i])
    base_indent = len(first_m.group(1))
    is_ordered = first_m.group(2).endswith(".")
    tag = "ol" if is_ordered else "ul"
    items = []

    while i < n:
        line = lines[i]
        if not line.strip():
            if i + 1 < n:
                nm = re.match(r'^(\s*)([-*]|\d+\.)\s+', lines[i + 1])
                if nm and len(nm.group(1)) >= base_indent:
                    i += 1
                    continue
            break

        m = re.match(r'^(\s*)([-*]|\d+\.)\s+(.*)$', line)
        if not m:
            if line.startswith(" " * (base_indent + 2)) and items:
                if line.strip().startswith("```"):
                    lang = line.strip()[3:].strip().lower()
                    code_lines = []
                    i += 1
                    while i < n and not lines[i].strip().startswith("```"):
                        cl = lines[i]
                        if cl.startswith(" " * (base_indent + 2)):
                            cl = cl[base_indent + 2:]
                        code_lines.append(cl)
                        i += 1
                    i += 1
                    raw_code = "\n".join(code_lines)
                    highlighted = highlight_python(raw_code) if lang == "python" else highlight_json(raw_code) if lang == "json" else html.escape(raw_code)
                    badge = lang.upper() if lang else "Code"
                    items[-1] += (
                        f'<div class="code-block">'
                        f'<div class="code-header"><span class="code-lang">{badge}</span>'
                        f'<button type="button" class="copy-btn" onclick="copyCode(this)">복사</button></div>'
                        f'<pre><code>{highlighted}</code></pre></div>'
                    )
                    continue
                items[-1] += "<br/>" + render_inline(line.strip())
                i += 1
                continue
            break

        indent = len(m.group(1))
        cur_ordered = m.group(2).endswith(".")
        if indent < base_indent:
            break
        if indent > base_indent:
            sub_html, i = parse_list(lines, i)
            if items:
                items[-1] += sub_html
            continue
        if cur_ordered != is_ordered:
            break

        items.append(render_inline(m.group(3).strip()))
        i += 1

    body = "".join(f"<li>{item}</li>" for item in items)
    return f"<{tag}>{body}</{tag}>", i


def parse_markdown(md: str, chapter_id: str) -> tuple[str, list[dict]]:
    lines = md.splitlines()
    out = []
    headings = []
    i = 0
    n = len(lines)

    def is_table_sep(line: str) -> bool:
        return bool(re.match(r'^\|?(\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?$', line.strip()))

    def split_table_row(line: str) -> list[str]:
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if s.endswith("|"):
            s = s[:-1]
        return [c.strip() for c in s.split("|")]

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip().lower()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            raw_code = "\n".join(code_lines)

            if lang == "mermaid":
                mermaid_src = re.sub(r'<([A-Z][^>]*)>', r'&lt;\1&gt;', raw_code)
                b64_safe = html.escape(mermaid_src, quote=True)
                out.append(
                    f'<div class="mermaid-card">'
                    f'<div class="mermaid-label">📊 다이어그램 (좌우 스크롤 가능)</div>'
                    f'<div class="mermaid-scroll"><div class="mermaid" data-source="{b64_safe}">{html.escape(raw_code)}</div></div>'
                    f'</div>'
                )
            else:
                if lang == "python":
                    highlighted, badge = highlight_python(raw_code), "Python"
                elif lang == "java":
                    highlighted, badge = highlight_java(raw_code), "Java"
                elif lang == "json":
                    highlighted, badge = highlight_json(raw_code), "JSON"
                elif lang == "html":
                    highlighted, badge = html.escape(raw_code), "HTML / JS"
                elif lang == "toml":
                    highlighted, badge = html.escape(raw_code), "TOML"
                elif lang == "yaml":
                    highlighted, badge = html.escape(raw_code), "YAML"
                elif lang == "markdown":
                    highlighted, badge = html.escape(raw_code), "Markdown"
                elif lang == "bash":
                    highlighted, badge = html.escape(raw_code), "Terminal"
                elif lang == "text":
                    highlighted, badge = html.escape(raw_code), "Prompt / Structure"
                else:
                    highlighted, badge = html.escape(raw_code), (lang.upper() or "Code")
                out.append(
                    f'<div class="code-block">'
                    f'<div class="code-header"><span class="code-lang">{badge}</span>'
                    f'<button type="button" class="copy-btn" onclick="copyCode(this)">복사</button></div>'
                    f'<pre><code>{highlighted}</code></pre></div>'
                )
            continue

        if stripped.startswith("<details") or stripped == "</details>":
            out.append('<details class="quiz-answer">' if stripped.startswith("<details") else "</details>")
            i += 1
            continue
        if stripped.startswith("<summary>"):
            inner = re.sub(r'^<summary>(.*)</summary>$', r'\1', stripped)
            out.append(f'<summary>{html.escape(inner)}</summary>')
            i += 1
            continue
        if stripped.startswith("<p>"):
            raw_html_lines = [stripped]
            while not raw_html_lines[-1].endswith("</p>") and i + 1 < n:
                i += 1
                raw_html_lines.append(lines[i].strip())
            out.append(" ".join(raw_html_lines))
            i += 1
            continue

        if re.match(r'^-{3,}$', stripped):
            out.append("<hr/>")
            i += 1
            continue

        hm = re.match(r'^(#{1,4})\s+(.+)$', stripped)
        if hm:
            level = len(hm.group(1))
            title_raw = hm.group(2).strip()
            title_html = render_inline(title_raw)
            hid = f"{chapter_id}-h{len(headings)}"
            is_deep = "심화" in title_raw or "🔬" in title_raw
            cls = ' class="deep-dive-heading"' if (level == 2 and is_deep) else ""
            if level == 2:
                headings.append({"id": hid, "text": title_raw, "deep": is_deep})
                out.append(f'<h2 id="{hid}"{cls}>{title_html}</h2>')
            else:
                out.append(f'<h{level}>{title_html}</h{level}>')
            i += 1
            continue

        if stripped.startswith(">"):
            bq_lines = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r'^>\s?', '', lines[i].strip()))
                i += 1
            bq_html = "<br/>".join(render_inline(l) for l in bq_lines if l)
            cls = "callout"
            if any(k in bq_lines[0] for k in ("⚠️", "🚨", "💥")):
                cls += " callout-warn"
            out.append(f'<blockquote class="{cls}">{bq_html}</blockquote>')
            continue

        if "|" in stripped and i + 1 < n and is_table_sep(lines[i + 1]):
            headers = split_table_row(line)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_table_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{render_inline(h)}</th>" for h in headers)
            tr_html = "".join(
                "<tr>" + "".join(f"<td>{render_inline(c)}</td>" for c in r) + "</tr>"
                for r in rows
            )
            out.append(f'<div class="table-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table></div>')
            continue

        if re.match(r'^(\s*)([-*]|\d+\.)\s+', line):
            list_html, i = parse_list(lines, i)
            out.append(list_html)
            continue

        para_lines = []
        while i < n:
            cur = lines[i]
            cs = cur.strip()
            if (
                not cs
                or cs.startswith(("#", ">", "```", "<details", "</details", "<summary", "<p>"))
                or re.match(r'^-{3,}$', cs)
                or re.match(r'^(\s*)([-*]|\d+\.)\s+', cur)
                or ("|" in cs and i + 1 < n and is_table_sep(lines[i + 1]))
            ):
                break
            para_lines.append(cs)
            i += 1
        out.append(f'<p>{" ".join(render_inline(p) for p in para_lines)}</p>')

    return "\n".join(out), headings


def build():
    sections_html = []
    nav_items = []
    search_index = []

    for idx, (cid, fname, badge, title, short_title) in enumerate(CHAPTERS):
        md_text = (SRC_DIR / fname).read_text(encoding="utf-8")
        body_html, headings = parse_markdown(md_text, cid)

        pills = []
        for h in headings:
            clean_label = re.sub(r'^\d+\.\s*', '', h["text"])
            pill_cls = "pill pill-deep" if h["deep"] else "pill"
            pills.append(
                f'<a href="#{h["id"]}" class="{pill_cls}" onclick="scrollToId(\'{h["id"]}\'); return false;">'
                f'{html.escape(clean_label)}</a>'
            )
        pills_html = f'<div class="section-pills">{"".join(pills)}</div>' if pills else ""

        if idx > 0:
            pcid, _, pbadge, ptitle, _ = CHAPTERS[idx - 1]
            prev_btn = (
                f'<button type="button" class="nav-btn prev" onclick="goChapter(\'{pcid}\')">'
                f'<span class="nav-dir">← 이전 강의</span>'
                f'<span class="nav-title">{html.escape(pbadge + " " + ptitle if pbadge != "🏠" else ptitle)}</span>'
                f'</button>'
            )
        else:
            prev_btn = '<div></div>'

        if idx < len(CHAPTERS) - 1:
            ncid, _, nbadge, ntitle, _ = CHAPTERS[idx + 1]
            next_btn = (
                f'<button type="button" class="nav-btn next" onclick="goChapter(\'{ncid}\')">'
                f'<span class="nav-dir">다음 강의 →</span>'
                f'<span class="nav-title">{html.escape(nbadge + " " + ntitle)}</span>'
                f'</button>'
            )
        else:
            next_btn = (
                f'<a class="nav-btn next" href="https://juim21.github.io/">'
                f'<span class="nav-dir">🎉 완주!</span>'
                f'<span class="nav-title">🏠 메인 포털로 이동</span>'
                f'</a>'
            )

        sections_html.append(
            f'<article id="sec-{cid}" class="chapter{" active" if idx == 0 else ""}" data-chapter="{cid}" data-short="{html.escape(short_title)}">'
            f'{pills_html}'
            f'<div class="prose">{body_html}</div>'
            f'<div class="complete-bar">'
            f'<button type="button" class="done-btn" data-done-btn="{cid}" onclick="toggleDone(\'{cid}\')">✓ 이 챕터 학습 완료 표시</button>'
            f'</div>'
            f'<div class="chapter-nav">{prev_btn}{next_btn}</div>'
            f'</article>'
        )

        nav_items.append(
            f'<button type="button" class="toc-item{" active" if idx == 0 else ""}" data-toc="{cid}" onclick="goChapter(\'{cid}\'); closeDrawer();">'
            f'<span class="toc-badge">{html.escape(badge)}</span>'
            f'<span class="toc-text">{html.escape(title)}</span>'
            f'<span class="toc-check" data-check="{cid}"></span>'
            f'</button>'
        )

        plain = re.sub(r'```[\s\S]*?```', ' ', md_text)
        plain = re.sub(r'[#*`>|_\[\]()]', ' ', plain)
        plain = re.sub(r'\s+', ' ', plain).strip()
        search_index.append({"id": cid, "badge": badge, "title": title, "text": plain[:4000]})

    search_json = json.dumps(search_index, ensure_ascii=False)

    final_html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="theme-color" content="#ea580c" />
  <title>🛠️ Claude Code 실전 완전판 — 혼자 만드는 AI 개발팀</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --surface: #ffffff;
      --surface-2: #f1f5f9;
      --text: #0f172a;
      --text-muted: #475569;
      --border: #e2e8f0;
      --accent: #ea580c;
      --accent-soft: #fff7ed;
      --accent-border: #fed7aa;
      --deep: #7c3aed;
      --deep-soft: #f5f3ff;
      --deep-border: #ddd6fe;
      --warn-bg: #fef2f2;
      --warn-border: #fecaca;
      --code-bg: #1e293b;
      --code-header: #0f172a;
      --code-text: #e2e8f0;
      --inline-code-bg: #f1f5f9;
      --inline-code-text: #be185d;
      --shadow: 0 4px 20px rgba(15, 23, 42, 0.06);
      --font-size: 16px;
      --header-h: 56px;
      --sidebar-w: 290px;
    }}
    [data-theme="dark"] {{
      --bg: #0b1120;
      --surface: #111827;
      --surface-2: #1e293b;
      --text: #f1f5f9;
      --text-muted: #94a3b8;
      --border: #263248;
      --accent: #fb923c;
      --accent-soft: rgba(234, 88, 12, 0.15);
      --accent-border: rgba(251, 146, 60, 0.35);
      --deep: #a78bfa;
      --deep-soft: rgba(124, 58, 237, 0.14);
      --deep-border: rgba(167, 139, 250, 0.35);
      --warn-bg: rgba(239, 68, 68, 0.12);
      --warn-border: rgba(248, 113, 113, 0.35);
      --code-bg: #0f172a;
      --code-header: #020617;
      --code-text: #e2e8f0;
      --inline-code-bg: #1e293b;
      --inline-code-text: #f472b6;
      --shadow: 0 4px 24px rgba(0, 0, 0, 0.4);
    }}

    * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0; background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Pretendard", "Noto Sans KR", "Malgun Gothic", sans-serif;
      font-size: var(--font-size); line-height: 1.75; word-break: keep-all; overflow-x: hidden;
    }}

    .topbar {{
      position: fixed; top: 0; left: 0; right: 0; height: var(--header-h);
      background: color-mix(in srgb, var(--surface) 94%, transparent);
      backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      display: flex; align-items: center; justify-content: space-between; padding: 0 10px; z-index: 250; gap: 6px;
    }}
    .topbar-left {{ display: flex; align-items: center; gap: 3px; min-width: 0; }}
    .gnb-home {{
      display: inline-flex; align-items: center; gap: 5px; padding: 6px 8px; border-radius: 10px;
      text-decoration: none; color: var(--text); font-size: 14px; font-weight: 800; white-space: nowrap;
    }}
    .gnb-home:hover {{ background: var(--surface-2); }}
    .gnb-nav {{ display: flex; align-items: center; gap: 2px; list-style: none; margin: 0; padding: 0; }}
    .gnb-item {{ position: relative; }}
    .gnb-trigger {{
      appearance: none; border: 0; background: transparent; color: var(--text);
      font-size: 13px; font-weight: 700; padding: 6px 8px; border-radius: 9px; cursor: pointer;
      display: inline-flex; align-items: center; gap: 3px; white-space: nowrap;
    }}
    .gnb-trigger:hover, .gnb-item.open > .gnb-trigger {{ background: var(--surface-2); }}
    .gnb-trigger.current {{ color: var(--accent); background: var(--accent-soft); }}
    .gnb-caret {{ font-size: 9px; opacity: 0.7; transition: transform 0.2s; }}
    .gnb-item.open .gnb-caret {{ transform: rotate(180deg); }}
    .gnb-dropdown {{
      position: absolute; top: calc(100% + 6px); left: 0; min-width: 235px;
      background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 6px;
      box-shadow: 0 14px 36px rgba(15, 23, 42, 0.18); opacity: 0; visibility: hidden;
      transform: translateY(-6px); transition: opacity 0.18s ease, transform 0.18s ease, visibility 0.18s; z-index: 300;
    }}
    .gnb-dropdown::before {{ content: ""; position: absolute; top: -10px; left: 0; right: 0; height: 10px; }}
    @media (hover: hover) and (pointer: fine) {{
      .gnb-item:hover > .gnb-dropdown {{ opacity: 1; visibility: visible; transform: translateY(0); }}
      .gnb-item:hover .gnb-caret {{ transform: rotate(180deg); }}
    }}
    .gnb-item.open > .gnb-dropdown {{ opacity: 1; visibility: visible; transform: translateY(0); }}
    .gnb-sublink {{
      display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 9px 11px;
      border-radius: 10px; text-decoration: none; color: var(--text); font-size: 13.5px; font-weight: 600;
    }}
    .gnb-sublink:hover {{ background: var(--surface-2); }}
    .gnb-sublink.active-course {{ background: var(--accent-soft); color: var(--accent); font-weight: 700; }}
    .gnb-sublink.disabled {{ color: var(--text-muted); opacity: 0.7; cursor: pointer; }}
    .gnb-subdesc {{ display: block; font-size: 11px; font-weight: 500; color: var(--text-muted); }}
    .gnb-pill {{ font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 999px; background: var(--surface-2); color: var(--text-muted); flex-shrink: 0; }}
    .gnb-pill.live {{ background: var(--accent-soft); color: var(--accent); }}
    .topbar-sep {{ display: none; width: 1px; height: 18px; background: var(--border); margin: 0 6px; }}
    .topbar-title {{ display: none; font-size: 13.5px; font-weight: 600; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .topbar-actions {{ display: flex; align-items: center; gap: 4px; flex-shrink: 0; }}
    .icon-btn {{
      appearance: none; border: 1px solid var(--border); background: var(--surface); color: var(--text);
      min-width: 32px; height: 32px; padding: 0 6px; border-radius: 9px; font-size: 12.5px; font-weight: 600;
      cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
    }}
    .icon-btn:active {{ transform: scale(0.95); }}
    .icon-btn:hover {{ background: var(--surface-2); }}
    .toast {{
      position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%) translateY(20px);
      background: #0f172a; color: #f8fafc; padding: 10px 16px; border-radius: 12px; font-size: 13px; font-weight: 600;
      box-shadow: 0 10px 28px rgba(0,0,0,0.28); opacity: 0; pointer-events: none; transition: opacity 0.2s, transform 0.2s; z-index: 500; white-space: nowrap;
    }}
    .toast.show {{ opacity: 1; transform: translateX(-50%) translateY(0); }}
    @media (max-width: 580px) {{
      .gnb-home-label {{ display: none; }}
      .gnb-emoji {{ display: none; }}
      .menu-label {{ display: none; }}
      .gnb-trigger {{ padding: 6px 6px; font-size: 12.5px; }}
    }}
    @media (min-width: 820px) {{
      .topbar-sep {{ display: inline-block; }}
      .topbar-title {{ display: block; }}
    }}

    .progress-bar {{
      position: fixed; top: var(--header-h); left: 0; height: 3px; width: 0%;
      background: linear-gradient(90deg, #ea580c, #f59e0b); z-index: 101; transition: width 0.08s linear;
    }}

    .drawer-backdrop {{
      position: fixed; inset: 0; background: rgba(15, 23, 42, 0.5); z-index: 190;
      opacity: 0; pointer-events: none; transition: opacity 0.2s;
    }}
    .drawer-backdrop.open {{ opacity: 1; pointer-events: auto; }}

    .sidebar {{
      position: fixed; top: 0; left: 0; bottom: 0; width: min(86vw, var(--sidebar-w));
      background: var(--surface); border-right: 1px solid var(--border); z-index: 200;
      display: flex; flex-direction: column; transform: translateX(-100%);
      transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1); padding-bottom: env(safe-area-inset-bottom);
    }}
    .sidebar.open {{ transform: translateX(0); }}
    .sidebar-header {{ padding: 16px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }}
    .brand {{ font-weight: 800; font-size: 15.5px; color: var(--accent); }}
    .progress-summary {{ font-size: 12px; color: var(--text-muted); margin-top: 2px; }}
    .sidebar-footer {{ padding: 10px 10px; border-top: 1px solid var(--border); display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
    .course-nav-btn {{
      display: flex; flex-direction: column; gap: 1px; padding: 8px 9px; border-radius: 10px;
      background: rgba(217, 119, 6, 0.10); border: 1px solid rgba(217, 119, 6, 0.35); color: #d97706;
      text-decoration: none; font-size: 12px; font-weight: 700; cursor: pointer; text-align: left;
    }}
    [data-theme="dark"] .course-nav-btn {{ color: #fbbf24; }}
    .course-nav-btn.next {{ text-align: right; background: var(--surface-2); border-color: var(--border); color: var(--text); }}
    .course-nav-btn .cn-dir {{ font-size: 10px; font-weight: 600; opacity: 0.8; }}
    .course-nav-btn .cn-name {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

    .search-box {{ padding: 10px 12px; border-bottom: 1px solid var(--border); }}
    .search-input {{
      width: 100%; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--border);
      background: var(--surface-2); color: var(--text); font-size: 14px; outline: none;
    }}
    .search-input:focus {{ border-color: var(--accent); }}
    .search-results {{ margin-top: 8px; max-height: 220px; overflow-y: auto; display: none; }}
    .search-results.has-results {{ display: block; }}
    .search-hit {{
      display: block; width: 100%; text-align: left; padding: 8px 10px; margin-bottom: 4px;
      border: 1px solid var(--border); border-radius: 8px; background: var(--surface); color: var(--text); font-size: 13px; cursor: pointer;
    }}
    .search-hit small {{ display: block; color: var(--text-muted); margin-top: 2px; }}

    .toc-list {{ flex: 1; overflow-y: auto; padding: 10px; -webkit-overflow-scrolling: touch; }}
    .toc-item {{
      width: 100%; display: flex; align-items: center; gap: 10px; padding: 11px 10px; margin-bottom: 4px;
      border: 1px solid transparent; border-radius: 12px; background: transparent; color: var(--text);
      text-align: left; font-size: 14px; cursor: pointer;
    }}
    .toc-item:hover {{ background: var(--surface-2); }}
    .toc-item.active {{ background: var(--accent-soft); border-color: var(--accent-border); font-weight: 700; color: var(--accent); }}
    .toc-badge {{
      flex-shrink: 0; font-size: 11px; font-weight: 700; padding: 3px 7px; border-radius: 999px;
      background: var(--surface-2); color: var(--text-muted); min-width: 38px; text-align: center;
    }}
    .toc-item.active .toc-badge {{ background: var(--accent); color: #fff; }}
    .toc-text {{ flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .toc-check {{ font-size: 13px; color: var(--accent); }}

    .main {{ padding: calc(var(--header-h) + 16px) 14px calc(48px + env(safe-area-inset-bottom)); max-width: 820px; margin: 0 auto; }}
    .chapter {{ display: none; }}
    .chapter.active {{ display: block; animation: fadeIn 0.2s ease; }}
    @keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: translateY(0); }} }}

    .section-pills {{ display: flex; gap: 6px; overflow-x: auto; padding: 4px 2px 12px; margin-bottom: 8px; -webkit-overflow-scrolling: touch; scrollbar-width: none; }}
    .section-pills::-webkit-scrollbar {{ display: none; }}
    .pill {{
      flex-shrink: 0; font-size: 12.5px; font-weight: 600; padding: 6px 12px; border-radius: 999px;
      background: var(--surface); border: 1px solid var(--border); color: var(--text-muted); text-decoration: none; white-space: nowrap;
    }}
    .pill-deep {{ background: var(--deep-soft); border-color: var(--deep-border); color: var(--deep); }}

    .prose {{ background: var(--surface); border: 1px solid var(--border); border-radius: 18px; padding: 22px 18px; box-shadow: var(--shadow); }}
    .prose h1 {{ font-size: 1.55em; line-height: 1.3; margin: 0 0 16px; letter-spacing: -0.02em; }}
    .prose h2 {{ font-size: 1.25em; line-height: 1.35; margin: 32px 0 14px; padding-bottom: 8px; border-bottom: 2px solid var(--border); scroll-margin-top: calc(var(--header-h) + 16px); }}
    .prose h2.deep-dive-heading {{ background: var(--deep-soft); border: 1px solid var(--deep-border); border-left: 5px solid var(--deep); color: var(--deep); padding: 12px 14px; border-radius: 12px; margin-top: 38px; }}
    .prose h3 {{ font-size: 1.07em; margin: 22px 0 10px; }}
    .prose h4 {{ font-size: 0.98em; margin: 16px 0 8px; color: var(--text-muted); }}
    .prose p {{ margin: 0 0 14px; }}
    .prose ul, .prose ol {{ margin: 0 0 16px; padding-left: 22px; }}
    .prose li {{ margin-bottom: 6px; }}
    .prose hr {{ border: 0; border-top: 1px solid var(--border); margin: 26px 0; }}
    .prose a {{ color: var(--accent); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; }}
    .prose code {{
      font-family: "SF Mono", Menlo, Monaco, Consolas, monospace; font-size: 0.86em;
      background: var(--inline-code-bg); color: var(--inline-code-text); padding: 2px 6px; border-radius: 6px; word-break: break-word;
    }}

    .callout {{ margin: 16px 0; padding: 14px 16px; border-radius: 12px; background: var(--accent-soft); border: 1px solid var(--accent-border); border-left: 4px solid var(--accent); font-size: 0.95em; }}
    .callout-warn {{ background: var(--warn-bg); border-color: var(--warn-border); border-left-color: #ef4444; }}

    .code-block {{ margin: 16px 0; border-radius: 12px; overflow: hidden; background: var(--code-bg); border: 1px solid rgba(148, 163, 184, 0.2); }}
    .code-header {{ display: flex; align-items: center; justify-content: space-between; padding: 7px 12px; background: var(--code-header); color: #94a3b8; font-size: 12px; font-weight: 600; }}
    .copy-btn {{ appearance: none; border: 1px solid rgba(148, 163, 184, 0.3); background: transparent; color: #cbd5e1; font-size: 11.5px; padding: 3px 9px; border-radius: 6px; cursor: pointer; }}
    .copy-btn.copied {{ border-color: #34d399; color: #34d399; }}
    .code-block pre {{ margin: 0; padding: 14px; overflow-x: auto; -webkit-overflow-scrolling: touch; line-height: 1.55; font-size: 13.5px; }}
    .code-block pre code {{ background: transparent; color: var(--code-text); padding: 0; font-size: inherit; word-break: normal; white-space: pre; }}
    .tok-keyword {{ color: #c084fc; font-weight: 600; }}
    .tok-annotation {{ color: #fbbf24; }}
    .tok-string {{ color: #86efac; }}
    .tok-comment {{ color: #64748b; font-style: italic; }}
    .tok-number {{ color: #38bdf8; }}

    .table-wrap {{ margin: 16px 0; overflow-x: auto; -webkit-overflow-scrolling: touch; border: 1px solid var(--border); border-radius: 12px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9em; min-width: 480px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
    th {{ background: var(--surface-2); font-weight: 700; white-space: nowrap; }}
    tr:last-child td {{ border-bottom: 0; }}

    .mermaid-card {{ margin: 18px 0; border: 1px solid var(--border); border-radius: 14px; background: var(--surface-2); overflow: hidden; }}
    .mermaid-label {{ font-size: 12px; font-weight: 700; color: var(--text-muted); padding: 8px 14px; border-bottom: 1px solid var(--border); background: var(--surface); }}
    .mermaid-scroll {{ padding: 14px; overflow-x: auto; -webkit-overflow-scrolling: touch; text-align: center; }}
    .mermaid {{ display: inline-block; min-width: 280px; font-size: 13px; white-space: pre-wrap; color: var(--text-muted); }}
    .mermaid svg {{ max-width: none !important; height: auto; }}

    details.quiz-answer {{ margin: 14px 0; border: 1px solid var(--accent-border); background: var(--accent-soft); border-radius: 12px; padding: 12px 14px; }}
    details.quiz-answer summary {{ cursor: pointer; font-weight: 700; color: var(--accent); list-style: none; display: flex; align-items: center; gap: 6px; }}
    details.quiz-answer summary::before {{ content: "▶"; font-size: 11px; transition: transform 0.2s; }}
    details.quiz-answer[open] summary::before {{ transform: rotate(90deg); }}
    details.quiz-answer summary::-webkit-details-marker {{ display: none; }}
    details.quiz-answer[open] summary {{ margin-bottom: 10px; }}

    .complete-bar {{ margin: 18px 0 12px; text-align: center; }}
    .done-btn {{
      appearance: none; width: 100%; padding: 13px 18px; border-radius: 14px;
      border: 1.5px solid var(--border); background: var(--surface); color: var(--text); font-size: 15px; font-weight: 700; cursor: pointer;
    }}
    .done-btn.completed {{ background: var(--accent); border-color: var(--accent); color: #fff; }}

    .chapter-nav {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 12px; }}
    .nav-btn {{
      appearance: none; border: 1px solid var(--border); background: var(--surface); color: var(--text);
      border-radius: 14px; padding: 13px 14px; text-align: left; cursor: pointer; display: flex; flex-direction: column; gap: 3px;
      box-shadow: var(--shadow); text-decoration: none;
    }}
    .nav-btn.next {{ text-align: right; }}
    .nav-dir {{ font-size: 12px; color: var(--accent); font-weight: 700; }}
    .nav-title {{ font-size: 13.5px; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}

    .fab-top {{
      position: fixed; right: 16px; bottom: calc(18px + env(safe-area-inset-bottom));
      width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--border);
      background: var(--surface); color: var(--text); box-shadow: 0 6px 18px rgba(0,0,0,0.15);
      font-size: 18px; cursor: pointer; opacity: 0; pointer-events: none; transition: opacity 0.2s; z-index: 90;
    }}
    .fab-top.show {{ opacity: 1; pointer-events: auto; }}

    @media (min-width: 1040px) {{
      .drawer-backdrop {{ display: none; }}
      .sidebar {{ transform: translateX(0); top: var(--header-h); z-index: 150; }}
      .menu-toggle {{ display: none; }}
      .topbar {{ left: 0; }}
      .progress-bar {{ left: var(--sidebar-w); }}
      .main {{ margin-left: var(--sidebar-w); max-width: none; padding: calc(var(--header-h) + 28px) 40px 64px; }}
      .chapter {{ max-width: 820px; margin: 0 auto; }}
      .prose {{ padding: 34px 36px; }}
      .close-drawer-btn {{ display: none; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-left">
      <button type="button" class="icon-btn menu-toggle" onclick="openDrawer()" aria-label="목차 열기">☰<span class="menu-label"> 목차</span></button>
      <a class="gnb-home" href="https://juim21.github.io/" title="메인 포털로 이동">🏠<span class="gnb-home-label"> DevStudy</span></a>
      <ul class="gnb-nav">
        <li class="gnb-item" data-dropdown>
          <button type="button" class="gnb-trigger" onclick="toggleGnbMenu(this)"><span class="gnb-emoji">☕ </span>Java <span class="gnb-caret">▼</span></button>
          <div class="gnb-dropdown">
            <a class="gnb-sublink" href="https://juim21.github.io/java-oop-lecture/">
              <div>기본편<span class="gnb-subdesc">클래스 · 메모리 · OOP · 다형성</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
            <a class="gnb-sublink" href="https://juim21.github.io/java-intermediate-lecture/">
              <div>중급편<span class="gnb-subdesc">컬렉션 · 예외 · 제네릭 · 람다</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
            <a class="gnb-sublink" href="https://juim21.github.io/java-advanced-lecture/">
              <div>고급편<span class="gnb-subdesc">멀티스레드 · 동시성 · WAS · 리플렉션</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
          </div>
        </li>
        <li class="gnb-item" data-dropdown>
          <button type="button" class="gnb-trigger" onclick="toggleGnbMenu(this)"><span class="gnb-emoji">🌱 </span>Spring <span class="gnb-caret">▼</span></button>
          <div class="gnb-dropdown">
            <a class="gnb-sublink" href="https://juim21.github.io/spring-core-lecture/">
              <div>기본편<span class="gnb-subdesc">IoC/DI · 싱글톤 · 스캔 · 스코프</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
            <a class="gnb-sublink" href="https://juim21.github.io/spring-intermediate-lecture/">
              <div>중급편<span class="gnb-subdesc">Spring MVC · JPA · 트랜잭션</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
            <a class="gnb-sublink disabled" href="#soon" onclick="showSoon('Spring 고급편'); return false;">
              <div>고급편<span class="gnb-subdesc">AOP · 캐시 · 성능 · 동시성</span></div>
              <span class="gnb-pill">준비 중</span>
            </a>
          </div>
        </li>
        <li class="gnb-item" data-dropdown>
          <button type="button" class="gnb-trigger current" onclick="toggleGnbMenu(this)"><span class="gnb-emoji">🤖 </span>AI <span class="gnb-caret">▼</span></button>
          <div class="gnb-dropdown">
            <a class="gnb-sublink" href="https://juim21.github.io/harness-engineering-lecture/">
              <div>하네스 엔지니어링<span class="gnb-subdesc">에이전트 · 가드레일 · Hook · 루프</span></div>
              <span class="gnb-pill live">이동</span>
            </a>
            <a class="gnb-sublink active-course" href="https://juim21.github.io/claude-code-lecture/">
              <div>Claude Code 실전<span class="gnb-subdesc">서브에이전트 · MCP · 3대 프로젝트</span></div>
              <span class="gnb-pill live">현재</span>
            </a>
          </div>
        </li>
      </ul>
      <span class="topbar-sep"></span>
      <div class="topbar-title" id="topbarTitle">🛠️ Claude Code 실전</div>
    </div>
    <div class="topbar-actions">
      <button type="button" class="icon-btn" onclick="changeFont(-1)" aria-label="글자 작게">가-</button>
      <button type="button" class="icon-btn" onclick="changeFont(1)" aria-label="글자 크게">가+</button>
      <button type="button" class="icon-btn" id="themeBtn" onclick="toggleTheme()" aria-label="테마 전환">🌙</button>
    </div>
  </header>
  <div class="progress-bar" id="progressBar"></div>

  <div class="drawer-backdrop" id="backdrop" onclick="closeDrawer()"></div>
  <aside class="sidebar" id="sidebar">
    <div class="sidebar-header">
      <div>
        <div class="brand">🛠️ Claude Code 실전</div>
        <div class="progress-summary" id="progressSummary">학습 완료: 0 / 13</div>
      </div>
      <button type="button" class="icon-btn close-drawer-btn" onclick="closeDrawer()" aria-label="닫기">✕</button>
    </div>
    <div class="search-box">
      <input type="search" class="search-input" id="searchInput" placeholder="키워드 검색 (예: Plan, MCP, Hook, pytest)" oninput="runSearch(this.value)" />
      <div class="search-results" id="searchResults"></div>
    </div>
    <nav class="toc-list">
      {"".join(nav_items)}
    </nav>
    <div class="sidebar-footer">
      <a class="course-nav-btn prev" href="https://juim21.github.io/harness-engineering-lecture/">
        <span class="cn-dir">← 이전 코스</span>
        <span class="cn-name">🤖 하네스 원리</span>
      </a>
      <a class="course-nav-btn next" href="https://juim21.github.io/">
        <span class="cn-dir">홈 →</span>
        <span class="cn-name">🏠 전체 포털</span>
      </a>
    </div>
  </aside>

  <main class="main">
    {"".join(sections_html)}
  </main>

  <button type="button" class="fab-top" id="fabTop" onclick="window.scrollTo({{top:0, behavior:'smooth'}})" aria-label="맨 위로">↑</button>
  <div class="toast" id="toast"></div>

  <script>
    const SEARCH_INDEX = {search_json};
    const STORAGE_KEY = 'claude_code_lecture_v1';
    const SHARED_THEME_KEY = 'devstudy_theme';

    let state = {{
      chapter: 'intro',
      theme: localStorage.getItem(SHARED_THEME_KEY) || (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'),
      fontSize: 16,
      done: {{}}
    }};

    try {{
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{{}}');
      const sharedTheme = localStorage.getItem(SHARED_THEME_KEY);
      state = {{ ...state, ...saved, theme: sharedTheme || saved.theme || state.theme, done: {{ ...(saved.done || {{}}) }} }};
    }} catch (e) {{}}

    function saveState() {{
      try {{
        localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
        localStorage.setItem(SHARED_THEME_KEY, state.theme);
      }} catch (e) {{}}
    }}
    function toggleGnbMenu(btn) {{
      const item = btn.closest('[data-dropdown]');
      const wasOpen = item.classList.contains('open');
      document.querySelectorAll('[data-dropdown].open').forEach(el => el.classList.remove('open'));
      if (!wasOpen) item.classList.add('open');
    }}
    document.addEventListener('click', (e) => {{
      if (!e.target.closest('[data-dropdown]')) {{
        document.querySelectorAll('[data-dropdown].open').forEach(el => el.classList.remove('open'));
      }}
    }});
    let toastTimer;
    function showSoon(name) {{
      const t = document.getElementById('toast');
      t.textContent = '⏳ ' + name + '은(는) 준비 중입니다!';
      t.classList.add('show');
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => t.classList.remove('show'), 2200);
    }}

    function applyTheme() {{
      document.documentElement.setAttribute('data-theme', state.theme);
      document.getElementById('themeBtn').textContent = state.theme === 'dark' ? '☀️' : '🌙';
    }}
    function toggleTheme() {{ state.theme = state.theme === 'dark' ? 'light' : 'dark'; applyTheme(); saveState(); renderMermaid(); }}
    function applyFont() {{ document.documentElement.style.setProperty('--font-size', state.fontSize + 'px'); }}
    function changeFont(d) {{ state.fontSize = Math.max(13, Math.min(22, state.fontSize + d)); applyFont(); saveState(); }}
    function openDrawer() {{ document.getElementById('sidebar').classList.add('open'); document.getElementById('backdrop').classList.add('open'); }}
    function closeDrawer() {{ document.getElementById('sidebar').classList.remove('open'); document.getElementById('backdrop').classList.remove('open'); }}

    function goChapter(cid, pushHash = true) {{
      const target = document.getElementById('sec-' + cid);
      if (!target) return;
      document.querySelectorAll('.chapter').forEach(el => el.classList.remove('active'));
      document.querySelectorAll('.toc-item').forEach(el => el.classList.remove('active'));
      target.classList.add('active');
      const tocBtn = document.querySelector('[data-toc="' + cid + '"]');
      if (tocBtn) tocBtn.classList.add('active');
      document.getElementById('topbarTitle').textContent = target.dataset.short || 'Claude Code 실전';
      state.chapter = cid;
      saveState();
      if (pushHash) history.replaceState(null, '', '#' + cid);
      window.scrollTo({{ top: 0, behavior: 'instant' }});
      updateScrollUI();
      renderMermaidIn(target);
    }}

    function scrollToId(id) {{ const el = document.getElementById(id); if (el) el.scrollIntoView({{ behavior: 'smooth', block: 'start' }}); }}
    function toggleDone(cid) {{ state.done[cid] = !state.done[cid]; saveState(); renderDoneUI(); }}

    function renderDoneUI() {{
      let count = 0;
      SEARCH_INDEX.forEach(ch => {{
        const isDone = !!state.done[ch.id];
        if (isDone) count++;
        const checkEl = document.querySelector('[data-check="' + ch.id + '"]');
        if (checkEl) checkEl.textContent = isDone ? '✓' : '';
        const btn = document.querySelector('[data-done-btn="' + ch.id + '"]');
        if (btn) {{
          btn.classList.toggle('completed', isDone);
          btn.textContent = isDone ? '✓ 학습 완료됨 (다시 누르면 해제)' : '✓ 이 챕터 학습 완료 표시';
        }}
      }});
      document.getElementById('progressSummary').textContent = '학습 완료: ' + count + ' / ' + SEARCH_INDEX.length;
    }}

    function copyCode(btn) {{
      const code = btn.closest('.code-block').querySelector('pre code').innerText;
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(code).then(() => showCopied(btn));
      }} else {{
        const ta = document.createElement('textarea'); ta.value = code; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta); showCopied(btn);
      }}
    }}
    function showCopied(btn) {{ btn.textContent = '복사됨!'; btn.classList.add('copied'); setTimeout(() => {{ btn.textContent = '복사'; btn.classList.remove('copied'); }}, 1400); }}

    function runSearch(q) {{
      const box = document.getElementById('searchResults');
      const query = q.trim().toLowerCase();
      if (!query) {{ box.innerHTML = ''; box.classList.remove('has-results'); return; }}
      const hits = SEARCH_INDEX.filter(ch => ch.title.toLowerCase().includes(query) || ch.text.toLowerCase().includes(query));
      if (!hits.length) {{ box.innerHTML = '<div style="font-size:12px;color:var(--text-muted);padding:6px;">검색 결과가 없습니다.</div>'; box.classList.add('has-results'); return; }}
      box.innerHTML = hits.map(ch => {{
        const idx = ch.text.toLowerCase().indexOf(query);
        const snippet = idx >= 0 ? '...' + ch.text.slice(Math.max(0, idx - 20), idx + 55) + '...' : ch.title;
        return '<button type="button" class="search-hit" onclick="goChapter(\\'' + ch.id + '\\'); closeDrawer();">'
          + '<strong>' + ch.badge + ' ' + ch.title + '</strong>'
          + '<small>' + snippet.replace(/</g, '&lt;') + '</small></button>';
      }}).join('');
      box.classList.add('has-results');
    }}

    function updateScrollUI() {{
      const scrollTop = window.scrollY || document.documentElement.scrollTop;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const pct = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
      document.getElementById('progressBar').style.width = pct + '%';
      document.getElementById('fabTop').classList.toggle('show', scrollTop > 320);
    }}

    document.addEventListener('click', (e) => {{
      const a = e.target.closest('a.chapter-link');
      if (a && a.dataset.chapter) {{ e.preventDefault(); goChapter(a.dataset.chapter); }}
    }});
    window.addEventListener('scroll', updateScrollUI, {{ passive: true }});

    function initMermaid() {{
      if (typeof mermaid === 'undefined') return;
      mermaid.initialize({{
        startOnLoad: false,
        theme: state.theme === 'dark' ? 'dark' : 'default',
        securityLevel: 'loose',
        flowchart: {{ useMaxWidth: false, htmlLabels: true }}
      }});
    }}
    async function renderMermaidIn(container) {{
      if (typeof mermaid === 'undefined') return;
      initMermaid();
      const nodes = container.querySelectorAll('.mermaid');
      for (const node of nodes) {{
        const src = node.getAttribute('data-source');
        if (!src) continue;
        node.removeAttribute('data-processed');
        node.textContent = src;
      }}
      try {{ await mermaid.run({{ nodes }}); }} catch (e) {{}}
    }}
    function renderMermaid() {{
      const active = document.querySelector('.chapter.active');
      if (active) renderMermaidIn(active);
    }}

    applyTheme(); applyFont(); renderDoneUI();
    const hashId = location.hash.replace('#', '');
    if (hashId && document.getElementById('sec-' + hashId)) goChapter(hashId, false);
    else goChapter(state.chapter, false);
  </script>
  <script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js" defer onload="renderMermaid()"></script>
</body>
</html>
"""
    OUT_FILE.write_text(final_html, encoding="utf-8")
    print(f"Built {OUT_FILE} ({OUT_FILE.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
