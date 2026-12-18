#!/usr/bin/env python3
"""Zero-dependency validator for scsfu/humanizer skill & Markdown structure preservation.

Modes:
  python3 scripts/validate_skill.py
      Run static consistency checks on SKILL.md, references/*.md, optional .shuorenhua.example.md,
      and optional bilingual README files.
  python3 scripts/validate_skill.py --self-test
      Run unit/mutation tests for Markdown structure extraction and edge-case parsing.
  python3 scripts/validate_skill.py --check-markdown ORIGINAL.md EDITED.md
      Verify that all 11 protected Markdown structural elements remain identical after editing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "SKILL.md",
    "references/patterns.md",
    "references/editing-guide.md",
    "references/revision-mode.md",
    "references/examples.md",
    "tests/cases.md",
]

EXPECTED_PATTERNS = list(range(1, 33))
EXPECTED_WEAK_SIGNALS = {8, 9, 10, 11, 12, 21, 25}

FORBIDDEN_FRONTMATTER_KEYS = {
    "version",
    "compatibility",
    "allowed-tools",
    "file_names",
}

FORBIDDEN_RUNTIME_LEAKS = [
    "get_skill_resources",
    "lookup_skills",
    "view_file",
    "write_to_file",
    "execute_bash",
    "user:humanizer",
]

TONE_DOWN_PROTECTED_TERMS = [
    "可核查声明",
    "排名",
    "保证",
    "效果幅度",
    "数字",
    "有事实支撑的程度",
    "作者论证判断",
    "批评",
]

SHUORENHUA_REQUIRED_HEADINGS = ["## 不动", "## 必改", "## 语感样本"]
MAX_SHUORENHUA_EXAMPLE_LINES = 50
MAX_SKILL_BYTES = 24_000


def _strip_yaml_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def extract_frontmatter_block(text: str) -> str:
    """Extract YAML frontmatter block supporting LF, CRLF, and empty frontmatter."""
    match = re.match(r"\A---\r?\n(.*?\r?\n)?---(?:\r?\n|\Z)", text, flags=re.DOTALL)
    return match.group(0) if match else ""


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], List[str]]:
    errors: List[str] = []
    block = extract_frontmatter_block(text)
    if not block:
        return {}, ["SKILL.md 缺少合法的 YAML frontmatter（须以 --- 开头并闭合）"]

    inner_lines = block.splitlines()[1:-1]
    meta: Dict[str, str] = {}
    for line in inner_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[0].isspace():
            continue
        if ":" not in line:
            errors.append(f"SKILL.md frontmatter 存在无法解析的行：{line!r}")
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        meta[key] = _strip_yaml_quotes(val)

    for bad_key in sorted(FORBIDDEN_FRONTMATTER_KEYS & set(meta.keys())):
        errors.append(f"SKILL.md frontmatter 包含禁止字段：{bad_key}")

    if meta.get("name") != "humanizer":
        errors.append(f"SKILL.md frontmatter name 应为 'humanizer'，实际为 {meta.get('name')!r}")
    if not meta.get("description"):
        errors.append("SKILL.md frontmatter 缺少非空 description")
    if meta.get("license") != "MIT":
        errors.append(f"SKILL.md frontmatter license 应为 'MIT'，实际为 {meta.get('license')!r}")

    return meta, errors


def strip_fenced_blocks(text: str) -> str:
    """Replace fenced code blocks (```, ````, ~~~) with empty lines, preserving line count."""
    lines = text.splitlines()
    out: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in lines:
        if not in_fence:
            m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
            if m:
                in_fence = True
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                out.append("")
            else:
                out.append(line)
        else:
            close_re = rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_re, line):
                in_fence = False
                fence_char = ""
                fence_len = 0
            out.append("")
    return "\n".join(out)


def extract_sections(text: str) -> Tuple[Set[int], Set[str]]:
    """Extract top-level `## N.` sections and subsection numbers (`N.M`).

    Subsections are recognized from either `### N.M` headings or top-level ordered list
    items (`^M\\.\\s+`) directly inside `## N.` (e.g. `SKILL.md §1.2`).
    """
    cleaned = strip_fenced_blocks(text)
    top_level: Set[int] = set()
    subsections: Set[str] = set()
    current_top: int | None = None

    for line in cleaned.splitlines():
        m_top = re.match(r"^##\s+(\d+)\.", line)
        if m_top:
            current_top = int(m_top.group(1))
            top_level.add(current_top)
            continue

        m_sub_heading = re.match(r"^###\s+(\d+\.\d+)\b", line)
        if m_sub_heading:
            subsections.add(m_sub_heading.group(1))
            continue

        if current_top is not None:
            m_item = re.match(r"^(\d+)\.\s+", line)
            if m_item:
                subsections.add(f"{current_top}.{m_item.group(1)}")

    return top_level, subsections


def check_patterns_and_weak_signals(skill_text: str, patterns_text: str) -> List[str]:
    errors: List[str] = []

    sec4_match = re.search(r"^## 4\..*?(?=^## 5\.)", skill_text, flags=re.MULTILINE | re.DOTALL)
    if not sec4_match:
        return ["SKILL.md 未找到 `## 4.` 至 `## 5.` 的 32 项检查点速查区"]

    sec4 = sec4_match.group(0)
    skill_nums = [int(n) for n in re.findall(r"\bP(\d+)\.\s", sec4)]
    if len(skill_nums) != len(set(skill_nums)):
        dups = sorted({n for n in skill_nums if skill_nums.count(n) > 1})
        errors.append(f"SKILL.md §4 存在重复模式编号：{dups}")
    if sorted(set(skill_nums)) != EXPECTED_PATTERNS:
        errors.append(f"SKILL.md §4 模式编号未覆盖 P1–P32：实际 {sorted(set(skill_nums))}")

    skill_weak: Set[int] = set()
    for segment in re.split(r"[｜|\n]", sec4):
        if "(弱单独信号)" in segment:
            m = re.search(r"\bP(\d+)\.", segment)
            if m:
                skill_weak.add(int(m.group(1)))
    if skill_weak != EXPECTED_WEAK_SIGNALS:
        errors.append(
            f"SKILL.md §4 弱单独信号不匹配：期望 {sorted(EXPECTED_WEAK_SIGNALS)}，实际 {sorted(skill_weak)}"
        )

    pat_matches = re.findall(r"^###\s+P(\d+)\.\s+(.+)$", patterns_text, flags=re.MULTILINE)
    pat_nums = [int(n) for n, _ in pat_matches]
    if len(pat_nums) != len(set(pat_nums)):
        dups = sorted({n for n in pat_nums if pat_nums.count(n) > 1})
        errors.append(f"references/patterns.md 存在重复模式编号：{dups}")
    if sorted(set(pat_nums)) != EXPECTED_PATTERNS:
        errors.append(f"references/patterns.md 模式编号未覆盖 P1–P32：实际 {sorted(set(pat_nums))}")

    pat_weak = {int(n) for n, title in pat_matches if "【弱单独信号】" in title}
    if pat_weak != EXPECTED_WEAK_SIGNALS:
        errors.append(
            f"references/patterns.md 弱单独信号不匹配：期望 {sorted(EXPECTED_WEAK_SIGNALS)}，实际 {sorted(pat_weak)}"
        )

    return errors


def check_cross_refs_and_paths(files_map: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    sections_map: Dict[str, Tuple[Set[int], Set[str]]] = {
        rel: extract_sections(txt) for rel, txt in files_map.items()
    }

    def verify_sec(src: str, target: str, num_str: str) -> None:
        if target not in sections_map:
            errors.append(f"{src} 引用了未知文件章节：{target} §{num_str}")
            return
        top_set, sub_set = sections_map[target]
        if "." in num_str:
            major = int(num_str.split(".", 1)[0])
            if major not in top_set or num_str not in sub_set:
                errors.append(f"{src} 引用了不存在的子节：{target} §{num_str}")
        else:
            if int(num_str) not in top_set:
                errors.append(f"{src} 引用了不存在的章节：{target} §{num_str}")

    cross_re = re.compile(
        r"`?(SKILL\.md|references/[a-zA-Z0-9._-]+\.md)`?\s*§(\d+(?:\.\d+)?)(?:[–-]§(\d+(?:\.\d+)?))?"
    )

    for rel, txt in files_map.items():
        cleaned = strip_fenced_blocks(txt)

        for ref_path in set(re.findall(r"`?(references/[a-zA-Z0-9._-]+\.md)`?", cleaned)):
            if not (ROOT / ref_path).is_file():
                errors.append(f"{rel} 引用了不存在的参考文件：{ref_path}")

        masked = list(cleaned)
        for m in cross_re.finditer(cleaned):
            target, start_sec, end_sec = m.group(1), m.group(2), m.group(3)
            verify_sec(rel, target, start_sec)
            if end_sec:
                verify_sec(rel, target, end_sec)
            for idx in range(m.start(), m.end()):
                masked[idx] = " "

        remaining = "".join(masked)
        for m in re.finditer(r"§(\d+(?:\.\d+)?)", remaining):
            verify_sec(rel, rel, m.group(1))

    return errors


def check_runtime_leaks(files_map: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    for rel, txt in files_map.items():
        for leak in FORBIDDEN_RUNTIME_LEAKS:
            if leak in txt:
                errors.append(f"{rel} 存在平台运行期标识符泄漏：{leak!r}")
    return errors


def check_tone_down_parity(skill_text: str, rev_text: str) -> List[str]:
    errors: List[str] = []
    m_skill = re.search(r"^\|\s*\*\*写平实 / 去营销味\*\*.*$", skill_text, flags=re.MULTILINE)
    m_rev = re.search(r"^-\s*\*\*`【降调】`\*\*.*$", rev_text, flags=re.MULTILINE)

    if not m_skill:
        errors.append("SKILL.md 未找到 `| **写平实 / 去营销味**` 路由表定义行")
        return errors
    if not m_rev:
        errors.append("references/revision-mode.md 未找到 `- **`【降调】`**` 规范定义行")
        return errors

    skill_line = m_skill.group(0)
    rev_line = m_rev.group(0)
    for term in TONE_DOWN_PROTECTED_TERMS:
        if term not in skill_line:
            errors.append(f"SKILL.md 写平实模式定义缺少保护词：{term}")
        if term not in rev_line:
            errors.append(f"references/revision-mode.md 【降调】定义缺少保护词：{term}")
    return errors


def check_optional_repo_docs() -> List[str]:
    errors: List[str] = []

    example_path = ROOT / ".shuorenhua.example.md"
    if example_path.is_file():
        content = example_path.read_text(encoding="utf-8")
        line_count = len(content.splitlines())
        if line_count > MAX_SHUORENHUA_EXAMPLE_LINES:
            errors.append(
                f".shuorenhua.example.md 共 {line_count} 行，超过约定上限 {MAX_SHUORENHUA_EXAMPLE_LINES} 行"
            )
        for heading in SHUORENHUA_REQUIRED_HEADINGS:
            if not re.search(rf"^{re.escape(heading)}\s*$", content, flags=re.MULTILINE):
                errors.append(f".shuorenhua.example.md 缺少必要栏目标题：{heading}")

    for readme_name in ("README.md", "README.en.md"):
        readme_path = ROOT / readme_name
        if not readme_path.is_file():
            continue
        txt = readme_path.read_text(encoding="utf-8")
        for leak in FORBIDDEN_RUNTIME_LEAKS:
            if leak in txt:
                errors.append(f"{readme_name} 存在平台运行期标识符泄漏：{leak!r}")
        cleaned = strip_fenced_blocks(txt)
        for rel_path in set(
            re.findall(
                r"(?<![/\w.-])((?:references|scripts|tests)/[a-zA-Z0-9._/-]+\.(?:md|py|yml))",
                cleaned,
            )
        ):
            if not (ROOT / rel_path).is_file():
                errors.append(f"{readme_name} 引用了不存在的仓库路径：{rel_path}")

    return errors


def validate_repo() -> List[str]:
    errors: List[str] = []
    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            errors.append(f"缺少必要文件：{rel}")
    if errors:
        return errors

    skill_path = ROOT / "SKILL.md"
    skill_bytes = skill_path.stat().st_size
    if skill_bytes > MAX_SKILL_BYTES:
        errors.append(f"SKILL.md 体积为 {skill_bytes} 字节，超过软上限 {MAX_SKILL_BYTES} 字节")

    core_files = [
        "SKILL.md",
        "references/patterns.md",
        "references/editing-guide.md",
        "references/revision-mode.md",
        "references/examples.md",
    ]
    files_map = {rel: (ROOT / rel).read_text(encoding="utf-8") for rel in core_files}

    _, fm_errors = parse_frontmatter(files_map["SKILL.md"])
    errors.extend(fm_errors)
    errors.extend(check_patterns_and_weak_signals(files_map["SKILL.md"], files_map["references/patterns.md"]))
    errors.extend(check_cross_refs_and_paths(files_map))
    errors.extend(check_runtime_leaks(files_map))
    errors.extend(check_tone_down_parity(files_map["SKILL.md"], files_map["references/revision-mode.md"]))
    errors.extend(check_optional_repo_docs())
    return errors


# ---------------------------------------------------------------------------
# 11-element Markdown structure preservation check
# ---------------------------------------------------------------------------


def extract_and_mask_inline_code(prose: str) -> Tuple[List[str], str]:
    """Scan inline code spans per CommonMark multi-backtick rules (single-line)."""
    spans: List[str] = []
    out_chars: List[str] = []
    i = 0
    n = len(prose)

    while i < n:
        if prose[i] == "`":
            j = i
            while j < n and prose[j] == "`":
                j += 1
            tick_len = j - i
            line_end = prose.find("\n", j)
            if line_end == -1:
                line_end = n

            k = j
            close_pos = -1
            while k < line_end:
                if prose[k] == "`":
                    m = k
                    while m < line_end and prose[m] == "`":
                        m += 1
                    if m - k == tick_len:
                        close_pos = m
                        break
                    k = m
                else:
                    k += 1

            if close_pos != -1:
                spans.append(prose[i:close_pos])
                out_chars.append(" " * (close_pos - i))
                i = close_pos
            else:
                out_chars.append(prose[i:j])
                i = j
        else:
            out_chars.append(prose[i])
            i += 1

    return spans, "".join(out_chars)


def extract_link_targets(prose_no_code: str) -> List[str]:
    """Extract inline links (with balanced parentheses), autolinks, and reference definitions."""
    targets: List[str] = []
    n = len(prose_no_code)
    i = 0

    while i < n:
        ch = prose_no_code[i]
        if ch == "[" or (ch == "!" and i + 1 < n and prose_no_code[i + 1] == "["):
            start = i + 1 if ch == "!" else i
            # Find matching ] allowing escaped \]
            j = start + 1
            found_close = -1
            while j < n and prose_no_code[j] != "\n":
                if prose_no_code[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if prose_no_code[j] == "]":
                    found_close = j
                    break
                j += 1

            if found_close != -1 and found_close + 1 < n and prose_no_code[found_close + 1] == "(":
                p = found_close + 2
                depth = 1
                while p < n and prose_no_code[p] != "\n" and depth > 0:
                    if prose_no_code[p] == "\\" and p + 1 < n:
                        p += 2
                        continue
                    if prose_no_code[p] == "(":
                        depth += 1
                    elif prose_no_code[p] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    p += 1
                if depth == 0:
                    raw_dest = prose_no_code[found_close + 2 : p].strip()
                    if raw_dest:
                        targets.append(raw_dest)
                    i = p + 1
                    continue
        i += 1

    # Autolinks <https://...> / <http://...>
    for m in re.finditer(r"<(https?://[^>\s]+)>", prose_no_code):
        targets.append(m.group(1))

    # Reference link definitions: [label]: https://...
    for m in re.finditer(r"^[ \t]{0,3}\[([^\]]+)\]:[ \t]*(\S+)", prose_no_code, flags=re.MULTILINE):
        targets.append(f"[{m.group(1)}]: {m.group(2)}")

    return targets


def extract_explicit_ids(prose_no_code: str) -> List[str]:
    """Extract HTML id attributes (double/single/unquoted) and Markdown `{#id}` anchors."""
    ids: List[str] = []
    html_id_re = re.compile(
        r"<[a-zA-Z][^>]*?\bid\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s\"'=<>`]+))"
    )
    for m in html_id_re.finditer(prose_no_code):
        val = m.group(1) or m.group(2) or m.group(3)
        if val:
            ids.append(val)

    for m in re.finditer(r"\{#([a-zA-Z0-9_-]+)\}", prose_no_code):
        ids.append(m.group(1))

    return ids


def extract_markdown_structures(raw_bytes: bytes) -> Dict[str, object]:
    has_crlf = b"\r\n" in raw_bytes
    has_lf_only = b"\n" in raw_bytes.replace(b"\r\n", b"")
    if has_crlf and has_lf_only:
        line_endings = "MIXED"
    elif has_crlf:
        line_endings = "CRLF"
    else:
        line_endings = "LF"

    trailing_newline = raw_bytes.endswith(b"\n")
    text = raw_bytes.decode("utf-8")

    frontmatter = extract_frontmatter_block(text)
    body = text[len(frontmatter) :] if frontmatter else text

    fenced_code: List[str] = []
    prose_lines: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    buf: List[str] = []

    for line in body.splitlines():
        if not in_fence:
            m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
            if m:
                in_fence = True
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                buf = [line]
            else:
                prose_lines.append(line)
        else:
            buf.append(line)
            close_re = rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_re, line):
                fenced_code.append("\n".join(buf))
                buf = []
                in_fence = False
                fence_char = ""
                fence_len = 0

    if in_fence and buf:
        fenced_code.append("\n".join(buf))

    prose = "\n".join(prose_lines)
    headings = [line for line in prose_lines if re.match(r"^[ \t]{0,3}#{1,6}\s+", line)]
    inline_code, prose_no_code = extract_and_mask_inline_code(prose)
    link_targets = extract_link_targets(prose_no_code)
    placeholders = re.findall(
        r"\[TBD\]|\{\{[^}]+\}\}|\[待补[：:][^\]]+\]",
        prose_no_code,
        flags=re.IGNORECASE,
    )
    table_rows = [line.strip() for line in prose_lines if re.match(r"^\s*\|.*\|\s*$", line)]
    ordered_steps = [line for line in prose_lines if re.match(r"^\s*\d+\.\s+", line)]
    explicit_ids = extract_explicit_ids(prose_no_code)

    return {
        "line_endings": line_endings,
        "trailing_newline": trailing_newline,
        "frontmatter": frontmatter,
        "fenced_code": fenced_code,
        "headings": headings,
        "inline_code": inline_code,
        "link_targets": link_targets,
        "placeholders": placeholders,
        "table_rows": table_rows,
        "ordered_steps": ordered_steps,
        "explicit_ids": explicit_ids,
    }


def compare_markdown_bytes(orig_bytes: bytes, edited_bytes: bytes) -> List[str]:
    orig = extract_markdown_structures(orig_bytes)
    edited = extract_markdown_structures(edited_bytes)
    diffs: List[str] = []
    for key in orig:
        if orig[key] != edited[key]:
            diffs.append(f"{key} 发生变化：\n  原值: {orig[key]!r}\n  现值: {edited[key]!r}")
    return diffs


def run_self_test() -> List[str]:
    errors: List[str] = []

    sample = (
        "---\n"
        "title: Demo\n"
        "version: 1.0\n"
        "---\n"
        "# Guide\n"
        "<a id=\"top\"></a>\n"
        "<span id='sub'></span>\n"
        "<div id=bare></div>\n"
        "这不仅是一次升级，更是新起点。配置在 `config.yaml` 与 ``foo ` bar``，"
        "详见 [文档](https://en.wikipedia.org/wiki/Markdown_(markup)) 和 <https://example.com>。\n"
        "区域 {{region}}，进度 [TBD]，超时 [待补：新超时秒数]，旧项 [待补:legacy]。\n"
        "\n"
        "[ref1]: https://example.org/ref\n"
        "\n"
        "```bash\n"
        "echo ok\n"
        "```\n"
        "\n"
        "````markdown\n"
        "```txt\n"
        "nested\n"
        "```\n"
        "````\n"
        "\n"
        "| col1 | col2 |\n"
        "| --- | --- |\n"
        "| a | b |\n"
        "\n"
        "## Steps {#steps-id}\n"
        "1. First step\n"
        "2. Second step\n"
    ).encode("utf-8")

    # 1. Prose-only edit must pass
    prose_edit = sample.replace(
        "这不仅是一次升级，更是新起点。".encode("utf-8"),
        "这是一次升级。".encode("utf-8"),
    )
    if compare_markdown_bytes(sample, prose_edit):
        errors.append("self-test 失败：纯散文修改被误报为结构变更")

    # 2. 11 single-element mutations must each be caught
    mutations = [
        ("line_endings", sample.replace(b"\n", b"\r\n")),
        ("trailing_newline", sample[:-1]),
        ("frontmatter", sample.replace(b"version: 1.0", b"version: 2.0")),
        ("fenced_code", sample.replace(b"echo ok", b"echo bad")),
        ("headings", sample.replace(b"# Guide", b"# Updated Guide")),
        ("inline_code", sample.replace(b"``foo ` bar``", b"``foo ` baz``")),
        (
            "link_targets",
            sample.replace(
                b"https://en.wikipedia.org/wiki/Markdown_(markup)",
                b"https://en.wikipedia.org/wiki/Markdown_(changed)",
            ),
        ),
        ("placeholders", sample.replace("[待补：新超时秒数]".encode("utf-8"), b"30s")),
        ("table_rows", sample.replace(b"| a | b |", b"| a | c |")),
        ("ordered_steps", sample.replace(b"1. First step", b"1. Changed step")),
        ("explicit_ids", sample.replace(b"{#steps-id}", b"{#steps-renamed}")),
    ]
    for expected_key, mutated in mutations:
        diffs = compare_markdown_bytes(sample, mutated)
        if not any(d.startswith(f"{expected_key} ") for d in diffs):
            errors.append(f"self-test 失败：未捕获 {expected_key} 变更")

    # 3. CRLF frontmatter must be detected and mutation caught
    crlf_sample = sample.replace(b"\n", b"\r\n")
    crlf_struct = extract_markdown_structures(crlf_sample)
    if crlf_struct["line_endings"] != "CRLF" or not crlf_struct["frontmatter"]:
        errors.append("self-test 失败：CRLF 文件的 frontmatter 未正确提取")
    crlf_mutated = crlf_sample.replace(b"version: 1.0", b"version: 9.9")
    if not any(d.startswith("frontmatter ") for d in compare_markdown_bytes(crlf_sample, crlf_mutated)):
        errors.append("self-test 失败：未捕获 CRLF 文件的 frontmatter 变更")

    # 4. MIXED line endings must be detected
    mixed_sample = sample.replace(b"# Guide\n", b"# Guide\r\n", 1)
    if extract_markdown_structures(mixed_sample)["line_endings"] != "MIXED":
        errors.append("self-test 失败：未识别 MIXED 换行格式")

    # 5. Single-quoted, unquoted, and {#id} explicit IDs must all be extracted
    ids = extract_markdown_structures(sample)["explicit_ids"]
    if ids != ["top", "sub", "bare", "steps-id"]:
        errors.append(f"self-test 失败：explicit_ids 提取不完整，实际 {ids!r}")

    # 6. Fixture file smoke check (if present)
    fixture_path = ROOT / "tests/fixtures/structure.md"
    if fixture_path.is_file():
        fix_bytes = fixture_path.read_bytes()
        fix_edited = fix_bytes.replace(
            "这不仅是一次简单的升级，更是通往高效运维的全新入口。".encode("utf-8"),
            "这次升级简化了运维配置。".encode("utf-8"),
        )
        if compare_markdown_bytes(fix_bytes, fix_edited):
            errors.append("self-test 失败：tests/fixtures/structure.md 纯散文修改被误报")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate scsfu/humanizer skill & Markdown structure.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in structure check self-tests.")
    parser.add_argument(
        "--check-markdown",
        nargs=2,
        metavar=("ORIGINAL", "EDITED"),
        help="Compare protected Markdown structures between ORIGINAL and EDITED files.",
    )
    args = parser.parse_args()

    if args.self_test:
        errs = run_self_test()
        if errs:
            print("SELF-TEST FAILED:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print("OK: all self-tests passed.")
        return 0

    if args.check_markdown:
        orig_p, edit_p = Path(args.check_markdown[0]), Path(args.check_markdown[1])
        errs = compare_markdown_bytes(orig_p.read_bytes(), edit_p.read_bytes())
        if errs:
            print("MARKDOWN STRUCTURE DIFF DETECTED:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print("OK: all 11 protected Markdown structures match.")
        return 0

    errs = validate_repo()
    if errs:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in errs:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("OK: repository static validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
