#!/usr/bin/env python3
"""Zero-dependency validator for scsfu/humanizer skill & Markdown structure preservation.

Modes:
  python3 scripts/validate_skill.py
      Run static consistency checks on SKILL.md, references/*.md, tests/cases.md,
      optional .shuorenhua.example.md, and optional bilingual README files.
  python3 scripts/validate_skill.py --self-test
      Run unit/mutation tests for Markdown structure extraction and edge-case parsing.
  python3 scripts/validate_skill.py --check-markdown ORIGINAL.md EDITED.md
      Verify that all 12 protected Markdown structural elements remain identical after editing.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "SKILL.md",
    "references/patterns.md",
    "references/editing-guide.md",
    "references/revision-mode.md",
    "references/examples.md",
    "tests/cases.md",
    "tests/fixtures/structure.md",
]

EXPECTED_PATTERNS = list(range(1, 33))
EXPECTED_WEAK_SIGNALS = {8, 9, 10, 11, 12, 21, 25}

README_DETAILS_P1_P32_RE = re.compile(
    r"<details>(?:(?!</details>).)*?P1[–-]P32(?:(?!</details>).)*?</details>",
    flags=re.DOTALL,
)

REF_LINK_DEF_RE = re.compile(
    r"^(?: {0,3}>[ \t]?)*[ \t]{0,3}\[((?:\\.|[^\\\]\n])+)\]:"
    r"(?:[ \t]*\r?\n(?: {0,3}>[ \t]?)*)?[ \t]*(?:<([^>\n]+)>|(\S+))"
    r"(?:(?:[ \t]+|[ \t]*\r?\n(?: {0,3}>[ \t]?)*[ \t]*)"
    r'(\"(?:\\.|[^\"\\\n])*\"|\'(?:\\.|[^\'\\\n])*\'|\((?:\\.|[^()\\\n])*\)))?[ \t]*\r?$',
    flags=re.MULTILINE,
)

AUTOLINK_RE = re.compile(
    r"<((?:https?://|mailto:)[^>\s]+|[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)>"
)


def _extract_readme_weak_signals(details_block: str) -> Set[int]:
    weak: Set[int] = set()
    tag_re = re.compile(r"（弱单独信号）|\(weak standalone signal\)")
    for seg in re.split(r"[｜|\n]", details_block):
        for m in tag_re.finditer(seg):
            nums = [
                g1 or g2
                for g1, g2 in re.findall(r"`P(\d+)`|\bP(\d+)\b", seg[: m.start()])
            ]
            if nums:
                weak.add(int(nums[-1]))
    return weak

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


_YAML_DOUBLE_ESC_MAP = {'"': '"', "\\": "\\", "n": "\n", "r": "\r", "t": "\t", "/": "/"}


def _parse_yaml_scalar(value: str) -> Tuple[str, Optional[str]]:
    """Parse a YAML scalar, returning (value, error_message_or_none)."""
    value = value.strip()
    if not value or value.startswith("#"):
        return "", None
    if value[0] in ("'", '"'):
        quote = value[0]
        out: List[str] = []
        i = 1
        while i < len(value):
            if quote == '"' and value[i] == "\\" and i + 1 < len(value):
                nxt = value[i + 1]
                out.append(_YAML_DOUBLE_ESC_MAP.get(nxt, value[i : i + 2]))
                i += 2
                continue
            if quote == "'" and value[i] == "'" and i + 1 < len(value) and value[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            if value[i] == quote:
                rest = value[i + 1 :]
                rest_stripped = rest.strip()
                if rest_stripped and not (rest[0] in (" ", "\t") and rest_stripped.startswith("#")):
                    return "".join(out), f"引号标量闭合后存在非法尾随内容：{rest_stripped!r}"
                return "".join(out), None
            out.append(value[i])
            i += 1
        return "".join(out), f"引号标量未正确闭合：{value!r}"
    # Unquoted scalar: strip inline `# ...` comment preceded by whitespace
    comment_match = re.search(r"[ \t]+#", value)
    if comment_match:
        value = value[: comment_match.start()].rstrip()
    if value.startswith("[") and not value.endswith("]"):
        return value, f"YAML 流式序列未闭合：{value!r}"
    if value.startswith("{") and not value.endswith("}"):
        return value, f"YAML 流式映射未闭合：{value!r}"
    is_flow_collection = (value.startswith("[") and value.endswith("]")) or (
        value.startswith("{") and value.endswith("}")
    )
    if not is_flow_collection and re.search(r":(?:[ \t]|$)", value):
        return value, f"未加引号的 YAML 纯标量包含非法映射分隔符 ':'：{value!r}"
    return value, None


def _split_yaml_key_value(line: str) -> Optional[Tuple[str, str]]:
    """Split a top-level YAML `key: value` line, handling quoted keys containing colons."""
    if not line:
        return None
    if line[0] in ("'", '"'):
        quote = line[0]
        out: List[str] = []
        i = 1
        while i < len(line):
            if quote == '"' and line[i] == "\\" and i + 1 < len(line):
                nxt = line[i + 1]
                out.append(_YAML_DOUBLE_ESC_MAP.get(nxt, line[i : i + 2]))
                i += 2
                continue
            if quote == "'" and line[i] == "'" and i + 1 < len(line) and line[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            if line[i] == quote:
                rest = line[i + 1 :].lstrip(" \t")
                if re.match(r"^:(?:[ \t]|$)", rest):
                    return "".join(out), rest[1:]
                return None
            out.append(line[i])
            i += 1
        return None
    sep = re.search(r":(?:[ \t]|$)", line)
    if not sep:
        return None
    key = line[: sep.start()].strip()
    if not key:
        return None
    return key, line[sep.start() + 1 :]


def _leading_indent_cols(line: str) -> int:
    cols = 0
    for ch in line:
        if ch == " ":
            cols += 1
        elif ch == "\t":
            cols += 4 - (cols % 4)
        else:
            break
    return cols


def _dedent_by_cols(line: str, target_cols: int) -> str:
    cols = 0
    idx = 0
    while idx < len(line) and cols < target_cols:
        if line[idx] == " ":
            cols += 1
            idx += 1
        elif line[idx] == "\t":
            cols += 4 - (cols % 4)
            idx += 1
        else:
            break
    return line[idx:]


def extract_frontmatter_block(text: str, *, strict_yaml: bool = True) -> str:
    """Extract YAML frontmatter block supporting UTF-8 BOM, LF, CRLF, and empty frontmatter.

    When strict_yaml=True, rejects non-empty blocks that lack a top-level YAML key
    or contain unindented non-comment prose lines without `:`, preventing a leading
    thematic break (`---`) from swallowing Markdown content into frontmatter.
    """
    match = re.match(r"\A\ufeff?---[ \t]*\r?\n(.*?\r?\n)?---[ \t]*(?:\r?\n|\Z)", text, flags=re.DOTALL)
    if not match:
        return ""
    if not strict_yaml:
        return match.group(0)
    inner = match.group(1) or ""
    if not inner.strip():
        return match.group(0)
    yaml_key_re = re.compile(r"""^(?:[A-Za-z0-9_.-]+|"(?:\\.|[^"\\\n])+"|'(?:''|[^'\n])+')[ \t]*:(?:[ \t]|$)""")
    has_key = False
    for ln in inner.splitlines():
        stripped = ln.strip()
        if not stripped or stripped.startswith("#") or ln[0].isspace():
            continue
        if yaml_key_re.match(ln):
            has_key = True
        else:
            return ""
    return match.group(0) if has_key else ""


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], List[str]]:
    errors: List[str] = []
    block = extract_frontmatter_block(text, strict_yaml=False)
    if not block:
        return {}, ["SKILL.md 缺少合法的 YAML frontmatter（须以 --- 开头并闭合）"]

    inner_lines = block.splitlines()[1:-1]
    meta: Dict[str, str] = {}
    i = 0
    while i < len(inner_lines):
        line = inner_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if line[0].isspace():
            i += 1
            continue
        kv = _split_yaml_key_value(line)
        if kv is None:
            errors.append(f"SKILL.md frontmatter 存在无法解析的行：{line!r}")
            i += 1
            continue
        key, raw_val = kv
        if key in meta:
            errors.append(f"SKILL.md frontmatter 存在重复字段：{key!r}")
        raw_trimmed = raw_val.strip()
        is_quoted = bool(raw_trimmed and raw_trimmed[0] in ("'", '"'))
        val_stripped, scalar_err = _parse_yaml_scalar(raw_val)
        if scalar_err:
            errors.append(f"SKILL.md frontmatter 字段 {key!r} 解析失败：{scalar_err}")
        if not is_quoted and re.match(r"^[|>](?:[+-]?\d?|\d[+-]?)$", val_stripped):
            raw_block: List[str] = []
            i += 1
            while i < len(inner_lines):
                nxt = inner_lines[i]
                if not nxt.strip():
                    raw_block.append("")
                    i += 1
                elif nxt[0].isspace():
                    raw_block.append(nxt)
                    i += 1
                else:
                    break
            non_empty = [ln for ln in raw_block if ln.strip()]
            min_cols = min((_leading_indent_cols(ln) for ln in non_empty), default=0)
            dedented = [_dedent_by_cols(ln, min_cols) if ln.strip() else "" for ln in raw_block]
            if val_stripped.startswith("|"):
                meta[key] = "\n".join(dedented).strip()
            else:
                paras: List[str] = []
                cur: List[str] = []
                for ln in dedented:
                    if not ln:
                        if cur:
                            paras.append(" ".join(cur))
                            cur = []
                    else:
                        cur.append(ln.strip())
                if cur:
                    paras.append(" ".join(cur))
                meta[key] = "\n".join(paras).strip()
            continue
        if not is_quoted and val_stripped:
            cont_parts = [val_stripped]
            j = i + 1
            while j < len(inner_lines):
                nxt = inner_lines[j]
                nxt_s = nxt.strip()
                if not nxt_s or nxt_s.startswith("#"):
                    j += 1
                    continue
                if nxt[0].isspace():
                    cont_val, cont_err = _parse_yaml_scalar(nxt_s)
                    if cont_err:
                        errors.append(f"SKILL.md frontmatter 字段 {key!r} 续行解析失败：{cont_err}")
                    if cont_val:
                        cont_parts.append(cont_val)
                    j += 1
                else:
                    break
            if len(cont_parts) > 1:
                meta[key] = " ".join(cont_parts)
                i = j
                continue
        meta[key] = val_stripped
        i += 1

    for bad_key in sorted(FORBIDDEN_FRONTMATTER_KEYS & set(meta.keys())):
        errors.append(f"SKILL.md frontmatter 包含禁止字段：{bad_key}")

    if meta.get("name") != "humanizer":
        errors.append(f"SKILL.md frontmatter name 应为 'humanizer'，实际为 {meta.get('name')!r}")
    if not meta.get("description"):
        errors.append("SKILL.md frontmatter 缺少非空 description")
    if meta.get("license") != "MIT":
        errors.append(f"SKILL.md frontmatter license 应为 'MIT'，实际为 {meta.get('license')!r}")

    return meta, errors


def _match_fence_open(line: str, *, allow_indented: bool = False) -> Optional[Tuple[str, str, int, int]]:
    """Match a CommonMark fenced code opener (including inside blockquotes or list items).

    Returns (blockquote_prefix_pattern, fence_char, fence_len, indent_cols) or None.
    Per CommonMark, top-level indentation is 0-3 spaces (not tabs); 4+ space/tab
    indentation is only permitted when `allow_indented=True` (inside a list item).
    Backtick fence info strings may not contain backticks.
    """
    indent_pat = r"[ \t]*" if allow_indented else r" {0,3}"
    m = re.match(rf"^((?: {{0,3}}>[ \t]?)*)({indent_pat})(`{{3,}}|~{{3,}})(.*)$", line)
    if not m:
        return None
    bq_raw, indent_str, fence, info = m.group(1), m.group(2), m.group(3), m.group(4)
    fence_char = fence[0]
    if fence_char == "`" and "`" in info:
        return None
    bq_depth = bq_raw.count(">")
    bq_re = r"(?: {0,3}>[ \t]?){" + str(bq_depth) + r"}" if bq_depth else ""
    indent_cols = len(indent_str.expandtabs(4))
    return bq_re, fence_char, len(fence), indent_cols


_BQ_PREFIX_RE = re.compile(r"^(?: {0,3}>[ \t]?)+")
_INDENTED_CODE_RE = re.compile(r"^(?: {4,}|\t)")
_ATX_HEADING_RE = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+|$)")
_THEMATIC_BREAK_RE = re.compile(r"^ {0,3}(?:[-*_][ \t]*){3,}$")
_LIST_ITEM_RE = re.compile(r"^ {0,3}(?:[-*+]|\d+[.)])\s+")
_HTML_COMMENT_OPEN_RE = re.compile(r"^ {0,3}<!--")


class _BlockIndentedState:
    """Shared CommonMark indented-code-block & list-continuation state tracker."""

    def __init__(self) -> None:
        self.in_indented_code = False
        self.in_list = False
        self.list_content_col = 0
        self.prev_can_start_code = True
        self.prev_blank = True
        self.prev_bq = 0

    def split_bq(self, line: str) -> Tuple[int, str, bool]:
        bq = m.group(0).count(">") if (m := _BQ_PREFIX_RE.match(line)) else 0
        unquoted = _BQ_PREFIX_RE.sub("", line)
        changed = bq != self.prev_bq
        if changed:
            self.in_indented_code = False
            self.in_list = False
            self.list_content_col = 0
            self.prev_can_start_code = True
            self.prev_blank = True
            self.prev_bq = bq
        return bq, unquoted, changed

    def mark_blank(self) -> None:
        self.prev_can_start_code = True
        self.prev_blank = True

    def try_consume_indented_code(self, unquoted: str) -> bool:
        if not _INDENTED_CODE_RE.match(unquoted):
            return False
        if self.in_indented_code or (not self.in_list and self.prev_can_start_code):
            self.in_indented_code = True
            self.prev_can_start_code = False
            self.prev_blank = False
            return True
        return False

    def advance_non_code_line(self, unquoted: str) -> None:
        if not _INDENTED_CODE_RE.match(unquoted):
            self.in_indented_code = False
            if m_list := _LIST_ITEM_RE.match(unquoted):
                self.in_list = True
                self.list_content_col = len(m_list.group(0).expandtabs(4))
                self.prev_can_start_code = False
            elif _ATX_HEADING_RE.match(unquoted) or _THEMATIC_BREAK_RE.match(unquoted):
                self.in_list = False
                self.list_content_col = 0
                self.prev_can_start_code = True
            elif self.in_list and (unquoted.startswith(" ") or not self.prev_blank):
                self.in_list = True
                self.prev_can_start_code = False
            else:
                self.in_list = False
                self.list_content_col = 0
                self.prev_can_start_code = False
        else:
            self.prev_can_start_code = False
        self.prev_blank = False


def _has_closing_backticks_in_paragraph(
    lines: List[str], start_idx: int, bq_depth: int, tick_len: int
) -> bool:
    """Check whether an exact-length closing backtick run appears before the paragraph ends."""
    for nxt in lines[start_idx + 1 :]:
        bq = m.group(0).count(">") if (m := _BQ_PREFIX_RE.match(nxt)) else 0
        if bq != bq_depth:
            return False
        unquoted = _BQ_PREFIX_RE.sub("", nxt)
        if not unquoted.strip():
            return False
        if _ATX_HEADING_RE.match(unquoted) or _THEMATIC_BREAK_RE.match(unquoted) or _match_fence_open(nxt, allow_indented=False):
            return False
        k = 0
        n = len(unquoted)
        while k < n:
            if unquoted[k] == "`":
                m_end = k
                while m_end < n and unquoted[m_end] == "`":
                    m_end += 1
                if m_end - k == tick_len:
                    return True
                k = m_end
            else:
                k += 1
    return False


def _scan_line_comment_and_code_state(
    lines: List[str],
    idx: int,
    unquoted: str,
    bq_depth: int,
    in_comment: bool,
    open_ticks: int,
) -> Tuple[bool, int]:
    """Advance (in_html_comment, open_inline_code_ticks) across one unquoted Markdown line."""
    i = 0
    n = len(unquoted)
    while i < n:
        if open_ticks > 0:
            if unquoted[i] == "`":
                j = i
                while j < n and unquoted[j] == "`":
                    j += 1
                if j - i == open_ticks:
                    open_ticks = 0
                i = j
            else:
                i += 1
            continue
        if in_comment:
            end = unquoted.find("-->", i)
            if end == -1:
                return True, 0
            in_comment = False
            i = end + 3
            continue
        if unquoted[i] == "\\":
            j = i
            while j < n and unquoted[j] == "\\":
                j += 1
            if (j - i) % 2 == 1 and j < n and (unquoted[j] == "`" or unquoted.startswith("<!--", j)):
                i = j + 1
                continue
            i = j
            continue
        if unquoted[i] == "`":
            j = i
            while j < n and unquoted[j] == "`":
                j += 1
            tick_len = j - i
            k = j
            found = -1
            while k < n:
                if unquoted[k] == "`":
                    m_end = k
                    while m_end < n and unquoted[m_end] == "`":
                        m_end += 1
                    if m_end - k == tick_len:
                        found = m_end
                        break
                    k = m_end
                else:
                    k += 1
            if found != -1:
                i = found
                continue
            if _has_closing_backticks_in_paragraph(lines, idx, bq_depth, tick_len):
                open_ticks = tick_len
            i = j
            continue
        if unquoted.startswith("<!--", i):
            in_comment = True
            i += 4
            continue
        i += 1
    return in_comment, open_ticks


def _split_fenced_lines(text: str) -> Tuple[List[str], List[str], List[str]]:
    """Split text into (fenced_blocks, prose_lines, stripped_lines_preserving_line_numbers).

    Closes any open blockquoted fence automatically when a line drops below its
    blockquote prefix depth (per CommonMark container rules). Supports fenced code
    blocks nested inside list items (4+ spaces/tab indent while in a list) without
    misclassifying top-level indented code blocks that begin with ``` or ~~~.
    """
    fenced_blocks: List[str] = []
    prose_lines: List[str] = []
    stripped_lines: List[str] = []
    in_fence = False
    bq_re = ""
    fence_char = ""
    fence_len = 0
    fence_indent_cols = 0
    fence_min_close_col = 0
    fence_max_close_col = 0
    buf: List[str] = []

    state = _BlockIndentedState()
    in_html_comment = False
    open_ticks = 0
    lines = text.splitlines()

    for idx, line in enumerate(lines):
        if in_fence and bq_re and not re.match(rf"^{bq_re}", line):
            # Blockquote container ended: close the open fence before processing this line
            fenced_blocks.append("\n".join(buf))
            buf = []
            in_fence = False
            bq_re = ""
            fence_char = ""
            fence_len = 0
            fence_indent_cols = 0
            fence_min_close_col = 0
            fence_max_close_col = 0
            state.in_indented_code = False
            in_html_comment = False
            open_ticks = 0
            state.prev_can_start_code = True
            state.prev_blank = True

        if not in_fence:
            bq, unquoted_raw, bq_changed = state.split_bq(line)
            if bq_changed:
                in_html_comment = False
                open_ticks = 0

            if in_html_comment:
                in_html_comment, open_ticks = _scan_line_comment_and_code_state(
                    lines, idx, unquoted_raw, bq, True, 0
                )
                state.prev_can_start_code = not in_html_comment
                state.prev_blank = False
                prose_lines.append(line)
                stripped_lines.append(line)
                continue

            if not unquoted_raw.strip():
                open_ticks = 0
                state.mark_blank()
                prose_lines.append(line)
                stripped_lines.append(line)
                continue

            if _INDENTED_CODE_RE.match(unquoted_raw):
                if state.try_consume_indented_code(unquoted_raw):
                    open_ticks = 0
                    prose_lines.append(line)
                    stripped_lines.append(line)
                    continue
                opened = _match_fence_open(line, allow_indented=True) if (state.in_list and open_ticks == 0) else None
            else:
                state.in_indented_code = False
                if open_ticks == 0 and _HTML_COMMENT_OPEN_RE.match(unquoted_raw):
                    in_html_comment, open_ticks = _scan_line_comment_and_code_state(
                        lines, idx, unquoted_raw, bq, False, 0
                    )
                    state.prev_can_start_code = not in_html_comment
                    state.prev_blank = False
                    prose_lines.append(line)
                    stripped_lines.append(line)
                    continue
                opened = _match_fence_open(line, allow_indented=False) if open_ticks == 0 else None

            if opened:
                in_fence = True
                open_ticks = 0
                bq_re, fence_char, fence_len, fence_indent_cols = opened
                if fence_indent_cols >= 4:
                    if state.list_content_col > 0 and fence_indent_cols <= state.list_content_col + 3:
                        fence_min_close_col = state.list_content_col
                        fence_max_close_col = state.list_content_col + 3
                    else:
                        fence_min_close_col = max(1, fence_indent_cols - 3)
                        fence_max_close_col = fence_indent_cols + 3
                else:
                    fence_min_close_col = 0
                    fence_max_close_col = 3
                buf = [line]
                if prose_lines and prose_lines[-1] != "":
                    prose_lines.append("")
                stripped_lines.append("")
                state.prev_blank = False
            else:
                state.advance_non_code_line(unquoted_raw)
                in_html_comment, open_ticks = _scan_line_comment_and_code_state(
                    lines, idx, unquoted_raw, bq, False, open_ticks
                )
                if in_html_comment:
                    state.prev_can_start_code = False
                prose_lines.append(line)
                stripped_lines.append(line)
        else:
            buf.append(line)
            stripped_lines.append("")
            close_re = rf"^{bq_re}([ \t]*){re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            cm = re.match(close_re, line)
            is_valid_close = False
            if cm:
                close_cols = len(cm.group(1).expandtabs(4))
                if fence_indent_cols >= 4:
                    is_valid_close = max(1, fence_min_close_col) <= close_cols <= fence_max_close_col
                else:
                    is_valid_close = close_cols <= 3 and "\t" not in cm.group(1)
            if is_valid_close:
                fenced_blocks.append("\n".join(buf))
                buf = []
                in_fence = False
                bq_re = ""
                fence_char = ""
                fence_len = 0
                fence_indent_cols = 0
                fence_min_close_col = 0
                fence_max_close_col = 0
                state.in_indented_code = False
                in_html_comment = False
                open_ticks = 0
                state.prev_can_start_code = True
                state.prev_blank = False

    if in_fence and buf:
        fenced_blocks.append("\n".join(buf))

    return fenced_blocks, prose_lines, stripped_lines


def strip_fenced_blocks(text: str) -> str:
    """Replace fenced code blocks (```, ````, ~~~, including inside blockquotes) with empty lines."""
    _, _, stripped_lines = _split_fenced_lines(text)
    return "\n".join(stripped_lines)


def _mask_html_comments_outside_inline_code(text: str) -> str:
    """Mask HTML comments (`<!--...-->`) with spaces (preserving newlines) while skipping inline code spans."""
    out = list(text)
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\\":
            j = i
            while j < n and text[j] == "\\":
                j += 1
            if (j - i) % 2 == 1 and j < n and (text[j] == "`" or text.startswith("<!--", j)):
                i = j + 1
                continue
            i = j
            continue
        if text[i] == "`":
            j = i
            while j < n and text[j] == "`":
                j += 1
            tick_len = j - i
            blank_match = re.search(r"\r?\n[ \t]*\r?\n", text[j:])
            para_end = j + blank_match.start() if blank_match else n
            k = j
            found = -1
            while k < para_end:
                if text[k] == "`":
                    m = k
                    while m < para_end and text[m] == "`":
                        m += 1
                    if m - k == tick_len:
                        found = m
                        break
                    k = m
                else:
                    k += 1
            if found != -1:
                i = found
                continue
            i = j
            continue
        if text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            close_end = end + 3 if end != -1 else n
            for idx in range(i, close_end):
                if out[idx] not in ("\n", "\r"):
                    out[idx] = " "
            i = close_end
            continue
        i += 1
    return "".join(out)


def extract_sections(text: str) -> Tuple[Set[int], Set[str]]:
    """Extract top-level `## N.` sections and subsection numbers (`N.M`).

    Subsections are recognized from either `### N.M` headings or top-level ordered list
    items (`^M\\.\\s+`) directly inside `## N.` (excluding items nested under unnumbered `###`).
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    cleaned = _mask_html_comments_outside_inline_code(strip_fenced_blocks(text))
    top_level: Set[int] = set()
    subsections: Set[str] = set()
    current_top: Optional[int] = None
    in_sub_heading = False

    for line in cleaned.splitlines():
        m_top = re.match(r"^ {0,3}##\s+(\d+)\.", line)
        if m_top:
            current_top = int(m_top.group(1))
            top_level.add(current_top)
            in_sub_heading = False
            continue

        if re.match(r"^ {0,3}##\s+", line):
            current_top = None
            in_sub_heading = False
            continue

        m_sub_heading = re.match(r"^ {0,3}###\s+(\d+\.\d+)\b", line)
        if m_sub_heading:
            subsections.add(m_sub_heading.group(1))
            in_sub_heading = True
            continue

        if re.match(r"^ {0,3}###\s+", line):
            in_sub_heading = True
            continue

        if current_top is not None and not in_sub_heading:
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
        if "【弱单独信号】" in segment:
            prefix = segment.split("【弱单独信号】", 1)[0]
            nums = re.findall(r"\bP(\d+)\.", prefix)
            if nums:
                skill_weak.add(int(nums[-1]))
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


def check_cross_refs_and_paths(
    files_map: Dict[str, str], *, existing_paths: Optional[Set[str]] = None
) -> List[str]:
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

    # Supports `SKILL.md §1`, `SKILL.md §1–§2`, `SKILL.md §7–8`, `SKILL.md §1, §2`, `SKILL.md §1 与/或/至/到 §2`
    cross_re = re.compile(
        r"`?(SKILL\.md|references/[a-zA-Z0-9._-]+\.md|tests/cases\.md)`?\s*"
        r"(§\d+(?:\.\d+)?(?:`?\s*(?:[–~～-]|[,，、/]|(?:与|和|至|到|或|及|and|or))\s*§?\d+(?:\.\d+)?)*)"
    )

    for rel, txt in files_map.items():
        cleaned = _mask_html_comments_outside_inline_code(strip_fenced_blocks(txt))

        # Precompute inline-code mask so multi-token code examples (e.g. `` `SKILL.md §99` `` or
        # `` `example: references/missing.md` ``) are skipped, while bare paths and standalone
        # backticked reference paths (e.g. `` `references/patterns.md` ``) are still validated.
        code_spans, cleaned_no_code = extract_and_mask_inline_code(cleaned)
        ref_paths = set(
            re.findall(
                r"(?<![/\w.-])(references/[a-zA-Z0-9._-]+\.md|scripts/[a-zA-Z0-9._-]+\.py|tests/[a-zA-Z0-9._/-]+\.md)",
                cleaned_no_code,
            )
        )
        for span in code_spans:
            inner = span.strip("`").strip()
            if re.fullmatch(
                r"references/[a-zA-Z0-9._-]+\.md|scripts/[a-zA-Z0-9._-]+\.py|tests/[a-zA-Z0-9._/-]+\.md",
                inner,
            ):
                ref_paths.add(inner)
        for ref_path in sorted(ref_paths):
            exists = (ref_path in existing_paths) if existing_paths is not None else (ROOT / ref_path).is_file()
            if not exists:
                errors.append(f"{rel} 引用了不存在的参考文件：{ref_path}")
        masked = list(cleaned_no_code)
        for m in cross_re.finditer(cleaned):
            target, sec_expr = m.group(1), m.group(2)
            t_start, t_end = m.start(1), m.end(1)
            target_is_bare = cleaned_no_code[t_start:t_end] == target
            target_starts_code_span = (
                t_start > 0
                and cleaned[t_start - 1] == "`"
                and cleaned_no_code[t_start - 1 : t_end].strip() == ""
            )
            if not (target_is_bare or target_starts_code_span):
                continue
            base_offset = m.start(2)
            matched_nums: List[Tuple[int, int, str]] = []
            for num_m in re.finditer(r"(§?)(\d+(?:\.\d+)?)", sec_expr):
                abs_start = base_offset + num_m.start()
                abs_end = base_offset + num_m.end()
                if cleaned_no_code[abs_start:abs_end] != num_m.group(0):
                    continue
                matched_nums.append((num_m.start(), num_m.end(), num_m.group(2)))
                verify_sec(rel, target, num_m.group(2))
                for idx in range(abs_start, abs_end):
                    if masked[idx] != "\n":
                        masked[idx] = " "
            # Also validate intermediate sections for integer range expressions like `§1–§6` or `§1 至 §3`
            for prev_item, next_item in zip(matched_nums, matched_nums[1:]):
                sep_between = sec_expr[prev_item[1] : next_item[0]]
                if (
                    "." not in prev_item[2]
                    and "." not in next_item[2]
                    and re.fullmatch(r"`?\s*(?:[–~～-]|至|到)\s*", sep_between)
                ):
                    lo, hi = int(prev_item[2]), int(next_item[2])
                    target_top = sections_map.get(target, (set(), set()))[0]
                    if lo > hi:
                        errors.append(f"{rel} 引用了倒序章节区间：{target} §{lo}–§{hi}")
                    elif hi - lo > 50:
                        if lo in target_top and hi in target_top:
                            errors.append(f"{rel} 引用了异常大跨度章节区间：{target} §{lo}–§{hi}")
                    elif lo + 1 < hi:
                        for mid in range(lo + 1, hi):
                            verify_sec(rel, target, str(mid))

        # Check remaining intra-file `§N` references outside inline code and HTML comments
        remaining_no_code = "".join(masked)
        for m in re.finditer(r"§(\d+(?:\.\d+)?)", remaining_no_code):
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


def _extract_case_nums(content: str) -> List[int]:
    cleaned = _mask_html_comments_outside_inline_code(strip_fenced_blocks(content))
    return [int(n) for n in re.findall(r"^###\s+Case\s+(\d+)[：:]", cleaned, flags=re.MULTILINE)]


def check_cases_and_readme_parity() -> Tuple[int, List[str]]:
    errors: List[str] = []
    cases_path = ROOT / "tests/cases.md"
    if not cases_path.is_file():
        return 0, errors

    content = cases_path.read_text(encoding="utf-8").lstrip("\ufeff")
    case_nums = _extract_case_nums(content)
    expected_seq = list(range(1, len(case_nums) + 1))
    if not case_nums:
        errors.append("tests/cases.md 未找到任何 `### Case NN：` 用例标题")
    elif case_nums != expected_seq:
        errors.append(f"tests/cases.md 用例编号不连续：期望 1..{len(case_nums)}，实际 {case_nums}")

    m_title = re.search(r"^#\s+.*?（(\d+)\s*项）", content, flags=re.MULTILINE)
    if not m_title:
        errors.append("tests/cases.md 首行标题缺少（N 项）用例数声明")
    elif int(m_title.group(1)) != len(case_nums):
        errors.append(
            f"tests/cases.md 标题声明 {m_title.group(1)} 项，但实际有 {len(case_nums)} 条用例"
        )

    return len(case_nums), errors


def _check_readme_doc_counts(
    readme_name: str,
    txt: str,
    case_count: int,
    example_count: int = 0,
) -> List[str]:
    errors: List[str] = []
    prose_cleaned = _mask_html_comments_outside_inline_code(strip_fenced_blocks(txt))

    if case_count > 0:
        for line in txt.splitlines():
            if "cases.md" in line:
                m_cnt = re.search(r"#\s*(\d+)\s*(?:条|(?:bilingual\s+)?behavioral\b|bilingual\b)", line)
                if m_cnt and int(m_cnt.group(1)) != case_count:
                    errors.append(
                        f"{readme_name} 声明 tests/cases.md 为 {m_cnt.group(1)} 条用例，实际为 {case_count} 条"
                    )
        for m_prose in re.finditer(
            r"(?<!\d)(\d+)\s*(?:(?:条|项)(?:双语)?(?:高风险边界)?(?:行为)?回归用例|(?:bilingual\s+)?behavioral\s+regression\s+cases\b)",
            prose_cleaned,
            flags=re.IGNORECASE,
        ):
            if int(m_prose.group(1)) != case_count:
                errors.append(
                    f"{readme_name} 正文声明回归用例数为 {m_prose.group(1)}，实际为 {case_count} 条"
                )

    if example_count > 0:
        for line in txt.splitlines():
            if "examples.md" in line:
                m_ex = re.search(r"#\s*(\d+)\s*(?:类|个|calibrated\b|scenarios?\b)", line)
                if m_ex and int(m_ex.group(1)) != example_count:
                    errors.append(
                        f"{readme_name} 声明 references/examples.md 为 {m_ex.group(1)} 类场景，实际为 {example_count} 类"
                    )
        for m_prose in re.finditer(
            r"(?<!\d)(\d+)\s*(?:(?:类|个)(?:场景)?校准示例|calibrated\s+(?:editing\s+)?scenarios\b)",
            prose_cleaned,
            flags=re.IGNORECASE,
        ):
            if int(m_prose.group(1)) != example_count:
                errors.append(
                    f"{readme_name} 正文声明校准示例数为 {m_prose.group(1)}，实际为 {example_count} 类"
                )

    return errors


def check_optional_repo_docs(case_count: int, example_count: int = 0) -> List[str]:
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
        cleaned = _mask_html_comments_outside_inline_code(strip_fenced_blocks(txt))
        code_spans, cleaned_no_code = extract_and_mask_inline_code(cleaned)
        repo_path_pattern = (
            r"(?:(?:references|scripts|tests|\.github/workflows)/[a-zA-Z0-9._/-]+\.(?:md|py|yml)"
            r"|\.shuorenhua\.example\.md|SKILL\.md)"
        )
        repo_paths = set(
            re.findall(
                rf"(?<![/\w.-])({repo_path_pattern})",
                cleaned_no_code,
            )
        )
        for span in code_spans:
            inner = span.strip("`").strip()
            if re.fullmatch(repo_path_pattern, inner):
                repo_paths.add(inner)
        for rel_path in sorted(repo_paths):
            if not (ROOT / rel_path).is_file():
                errors.append(f"{readme_name} 引用了不存在的仓库路径：{rel_path}")

        errors.extend(_check_readme_doc_counts(readme_name, txt, case_count, example_count))

        # Verify weak-alone signal parity inside any P1-P32 <details> summary block
        details_m = README_DETAILS_P1_P32_RE.search(txt)
        if details_m:
            details_block = details_m.group(0)
            readme_patterns = {int(n) for n in re.findall(r"`P(\d+)`", details_block)}
            if readme_patterns != set(range(1, 33)):
                errors.append(
                    f"{readme_name} 折叠清单中的检查点编号不完整或有误：期望 1..32，实际 {sorted(readme_patterns)}"
                )
            readme_weak = _extract_readme_weak_signals(details_block)
            if readme_weak != EXPECTED_WEAK_SIGNALS:
                errors.append(
                    f"{readme_name} 折叠清单中的弱单独信号集合不一致：期望 {sorted(EXPECTED_WEAK_SIGNALS)}，实际 {sorted(readme_weak)}"
                )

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
    xref_files = dict(files_map)
    for extra_xref in ("tests/cases.md", "README.md", "README.en.md", ".shuorenhua.example.md"):
        extra_xp = ROOT / extra_xref
        if extra_xp.is_file():
            xref_files[extra_xref] = extra_xp.read_text(encoding="utf-8")
    errors.extend(check_cross_refs_and_paths(xref_files))
    leak_files = dict(files_map)
    for extra_rel in (
        "tests/cases.md",
        "tests/fixtures/structure.md",
        ".shuorenhua.example.md",
        ".github/workflows/validate.yml",
    ):
        extra_p = ROOT / extra_rel
        if extra_p.is_file():
            leak_files[extra_rel] = extra_p.read_text(encoding="utf-8")
    errors.extend(check_runtime_leaks(leak_files))
    errors.extend(check_tone_down_parity(files_map["SKILL.md"], files_map["references/revision-mode.md"]))
    case_count, case_errors = check_cases_and_readme_parity()
    errors.extend(case_errors)
    example_count = len(re.findall(r"^##\s+\d+\.", files_map["references/examples.md"], flags=re.MULTILINE))
    errors.extend(check_optional_repo_docs(case_count, example_count))
    return errors


# ---------------------------------------------------------------------------
# 12-element Markdown structure preservation check
# ---------------------------------------------------------------------------


def extract_and_mask_inline_code(prose: str) -> Tuple[List[str], str]:
    """Scan inline code spans per CommonMark multi-backtick rules (within a paragraph).

    Handles escaped backticks (`\\``) outside code spans and multi-line inline code
    within the same paragraph (stopping at blank lines `\\n\\n`).
    """
    spans: List[str] = []
    out_chars: List[str] = []
    i = 0
    n = len(prose)

    while i < n:
        if prose.startswith("<!--", i):
            end_comment = prose.find("-->", i + 4)
            close_end = end_comment + 3 if end_comment != -1 else n
            masked_chunk = "".join(ch if ch in ("\n", "\r") else " " for ch in prose[i:close_end])
            out_chars.append(masked_chunk)
            i = close_end
            continue

        if prose[i] == "\\":
            j = i
            while j < n and prose[j] == "\\":
                j += 1
            run_len = j - i
            if run_len % 2 == 1 and j < n and (prose[j] == "`" or prose.startswith("<!--", j)):
                out_chars.append(prose[i : j + 1])
                i = j + 1
                continue
            out_chars.append(prose[i:j])
            i = j
            continue

        if prose[i] == "`":
            j = i
            while j < n and prose[j] == "`":
                j += 1
            tick_len = j - i
            blank_match = re.search(r"\r?\n[ \t]*\r?\n", prose[j:])
            para_end = j + blank_match.start() if blank_match else n

            k = j
            close_pos = -1
            while k < para_end:
                if prose[k] == "`":
                    m = k
                    while m < para_end and prose[m] == "`":
                        m += 1
                    if m - k == tick_len:
                        close_pos = m
                        break
                    k = m
                else:
                    k += 1

            if close_pos != -1:
                spans.append(prose[i:close_pos])
                # Preserve newlines when masking so line-based regexes stay aligned
                masked_chunk = "".join(ch if ch in ("\n", "\r") else " " for ch in prose[i:close_pos])
                out_chars.append(masked_chunk)
                i = close_pos
            else:
                out_chars.append(prose[i:j])
                i = j
        else:
            out_chars.append(prose[i])
            i += 1

    return spans, "".join(out_chars)


def _is_blank_line_at(text: str, pos: int) -> bool:
    """Return True if text[pos] is a newline immediately followed by a blank line."""
    if pos >= len(text) or text[pos] != "\n":
        return False
    k = pos + 1
    while k < len(text) and text[k] in (" ", "\t", "\r"):
        k += 1
    return k < len(text) and text[k] == "\n"


def _extract_inline_links(text: str) -> Tuple[List[str], str]:
    """Extract inline link/image destinations supporting nested brackets, angle-bracket URLs, and single-line breaks."""
    targets: List[str] = []
    masked = list(text)
    n = len(text)
    i = 0

    while i < n:
        ch = text[i]
        if ch == "[" or (ch == "!" and i + 1 < n and text[i + 1] == "["):
            bs_count = 0
            k = i - 1
            while k >= 0 and text[k] == "\\":
                bs_count += 1
                k -= 1
            if bs_count % 2 == 1:
                i += 1
                continue
            start = i + 1 if ch == "!" else i
            j = start + 1
            b_depth = 1
            found_close = -1
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if text[j] == "\n" and _is_blank_line_at(text, j):
                    break
                if text[j] == "[":
                    b_depth += 1
                elif text[j] == "]":
                    b_depth -= 1
                    if b_depth == 0:
                        found_close = j
                        break
                j += 1

            if found_close != -1 and found_close + 1 < n and text[found_close + 1] == "(":
                inner_label = text[start + 1 : found_close]
                if "[" in inner_label:
                    inner_targets, _ = _extract_inline_links(inner_label)
                    targets.extend(inner_targets)
                p = found_close + 2
                depth = 1
                in_quote: Optional[str] = None
                in_angle = False
                while p < n and depth > 0:
                    if text[p] == "\\" and p + 1 < n:
                        p += 2
                        continue
                    if text[p] == "\n" and (in_angle or _is_blank_line_at(text, p)):
                        break
                    if in_angle:
                        if text[p] == ">":
                            in_angle = False
                        p += 1
                        continue
                    if in_quote:
                        if text[p] == in_quote:
                            in_quote = None
                        p += 1
                        continue
                    if text[p] == "<" and depth == 1 and not text[found_close + 2 : p].strip():
                        in_angle = True
                    elif text[p] in ('"', "'") and p > found_close + 2 and text[p - 1].isspace():
                        in_quote = text[p]
                    elif text[p] == "(":
                        depth += 1
                    elif text[p] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    p += 1
                if depth == 0 and not in_angle:
                    raw_dest = text[found_close + 2 : p].strip()
                    if raw_dest:
                        targets.append(raw_dest)
                    for idx in range(i, p + 1):
                        if masked[idx] not in ("\n", "\r"):
                            masked[idx] = " "
                    i = p + 1
                    continue
        i += 1

    return targets, "".join(masked)


def extract_link_targets(prose_no_code: str) -> List[str]:
    """Extract inline links (with nested brackets & balanced parens), reference definitions, and autolinks."""
    targets, remaining = _extract_inline_links(prose_no_code)

    # Reference link definitions: [label]: https://... or [label]: <https://...> "optional title"
    ref_targets: List[str] = []
    rem_chars = list(remaining)
    for m in REF_LINK_DEF_RE.finditer(remaining):
        dest = m.group(2) if m.group(2) is not None else m.group(3)
        title_suffix = f" {m.group(4)}" if m.group(4) else ""
        ref_targets.append(f"[{m.group(1)}]: {dest}{title_suffix}")
        for idx in range(m.start(), m.end()):
            if rem_chars[idx] not in ("\n", "\r"):
                rem_chars[idx] = " "
    remaining_no_ref = "".join(rem_chars)

    # Autolinks <https://...> / <http://...> / <mailto:...> / <user@example.com>
    for m in AUTOLINK_RE.finditer(remaining_no_ref):
        targets.append(m.group(1))

    targets.extend(ref_targets)
    return targets


def extract_explicit_ids(prose_no_code: str, *, already_masked: bool = False) -> List[str]:
    """Extract HTML id / <a name> attributes (excluding HTML comments & data-id) and Markdown `{#id}` anchors."""
    ids: List[str] = []
    if already_masked:
        cleaned_no_code = prose_no_code
    else:
        _, cleaned_no_code = extract_and_mask_inline_code(prose_no_code)
    _, cleaned_no_links = _extract_inline_links(cleaned_no_code)
    cleaned_no_links = REF_LINK_DEF_RE.sub(" ", cleaned_no_links)
    cleaned_no_links = AUTOLINK_RE.sub(" ", cleaned_no_links)
    comment_or_tag_re = re.compile(
        r"(?<!\\)(?:\\\\)*<!--.*?-->|<([a-zA-Z][a-zA-Z0-9:-]*)(\s+(?:\"[^\"]*\"|'[^']*'|[^>'\"])*)?>",
        flags=re.DOTALL,
    )
    attr_re = re.compile(
        r"(?<![a-zA-Z0-9_-])([a-zA-Z_:][a-zA-Z0-9_.:-]*)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"'=<>`/]+))"
    )

    def _consume_token(m: re.Match[str]) -> str:
        tag_name = m.group(1)
        if tag_name is not None:
            tag_lower = tag_name.lower()
            attr_str = m.group(2) or ""
            for am in attr_re.finditer(attr_str):
                attr_lower = am.group(1).lower()
                if attr_lower == "id" or (tag_lower == "a" and attr_lower == "name"):
                    val = (am.group(2) or am.group(3) or am.group(4) or "").strip()
                    if val:
                        ids.append(val)
        return " "

    cleaned_no_tags = comment_or_tag_re.sub(_consume_token, cleaned_no_links)
    # Strip any trailing unclosed HTML comment before scanning Markdown `{#id}` anchors
    cleaned_no_tags = re.sub(r"(?<!\\)(?:\\\\)*<!--.*\Z", " ", cleaned_no_tags, flags=re.DOTALL)
    for m in re.finditer(r"((?:\\)*)\{#([\w.:-]+)\}", cleaned_no_tags):
        if len(m.group(1)) % 2 == 0:
            ids.append(m.group(2))

    return ids


def extract_markdown_structures(raw_bytes: bytes) -> Dict[str, object]:
    has_crlf = b"\r\n" in raw_bytes
    without_crlf = raw_bytes.replace(b"\r\n", b"")
    has_lf_only = b"\n" in without_crlf
    has_cr_only = b"\r" in without_crlf
    ending_kinds = int(has_crlf) + int(has_lf_only) + int(has_cr_only)
    if ending_kinds > 1:
        line_endings = "MIXED"
    elif has_crlf:
        line_endings = "CRLF"
    elif has_cr_only:
        line_endings = "CR"
    else:
        line_endings = "LF"

    trailing_newline = raw_bytes.endswith((b"\n", b"\r"))
    utf8_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes.decode("utf-8")

    frontmatter = extract_frontmatter_block(text)
    if frontmatter:
        body = text[len(frontmatter) :]
    else:
        body = text[1:] if text.startswith("\ufeff") else text

    fenced_code, prose_lines, _ = _split_fenced_lines(body)

    bq_prefix_re = _BQ_PREFIX_RE
    indented_code_re = _INDENTED_CODE_RE
    atx_heading_re = _ATX_HEADING_RE
    thematic_break_re = _THEMATIC_BREAK_RE
    list_item_re = _LIST_ITEM_RE

    # Mask CommonMark 4-space/tab indented code blocks (preserving list & paragraph continuations)
    indented_code_indices: Set[int] = set()
    ind_state = _BlockIndentedState()
    for idx, raw_ln in enumerate(prose_lines):
        _, unquoted_raw, _ = ind_state.split_bq(raw_ln)
        if not unquoted_raw.strip():
            ind_state.mark_blank()
            continue
        if ind_state.try_consume_indented_code(unquoted_raw):
            indented_code_indices.add(idx)
            continue
        ind_state.advance_non_code_line(unquoted_raw)

    prose = "\n".join("" if idx in indented_code_indices else ln for idx, ln in enumerate(prose_lines))
    inline_code, prose_no_code = extract_and_mask_inline_code(prose)
    prose_no_code_lines = prose_no_code.split("\n") if prose_lines else []

    bq_prefixes = [
        (m.group(0).count(">") if (m := bq_prefix_re.match(ln)) else 0)
        for ln in prose_no_code_lines
    ]
    unquoted_lines = [bq_prefix_re.sub("", ln) for ln in prose_no_code_lines]
    unquoted_raw_lines = [bq_prefix_re.sub("", ln) for ln in prose_lines]

    def _count_gfm_cells(line: str) -> int:
        s = line.strip()
        if s.startswith("|"):
            s = s[1:]
        if re.search(r"(?:^|[^\\])(?:\\\\)*\|$", s):
            s = s[:-1]
        return len(re.split(r"(?<!\\)(?:\\\\)*\|", s))

    # Detect GFM pipe tables (single-column pipe-bordered or multi-column with matching column counts; supports list-indented tables)
    table_indices: Set[int] = set()
    delim_re = re.compile(
        r"^[ \t]*(?:\|\s*:?-{1,}:?(?:\s*\|\s*:?-{1,}:?)*\s*\||\|?\s*:?-{1,}:?(?:\s*\|\s*:?-{1,}:?)+\s*\|?)\s*$"
    )
    for idx, uline in enumerate(unquoted_lines):
        if (
            idx > 0
            and idx not in indented_code_indices
            and (idx - 1) not in indented_code_indices
            and bq_prefixes[idx] == bq_prefixes[idx - 1]
            and delim_re.match(uline)
            and "|" in unquoted_lines[idx - 1]
            and not atx_heading_re.match(unquoted_lines[idx - 1])
            and not list_item_re.match(unquoted_lines[idx - 1])
            and not thematic_break_re.match(unquoted_lines[idx - 1])
            and _count_gfm_cells(unquoted_lines[idx - 1]) == _count_gfm_cells(uline)
        ):
            expected_cols = _count_gfm_cells(uline)
            table_indices.add(idx - 1)
            table_indices.add(idx)
            k = idx + 1
            while (
                k < len(unquoted_lines)
                and k not in indented_code_indices
                and bq_prefixes[k] == bq_prefixes[idx]
                and unquoted_lines[k].strip()
                and "|" in unquoted_lines[k]
                and not atx_heading_re.match(unquoted_lines[k])
                and not list_item_re.match(unquoted_lines[k])
                and not thematic_break_re.match(unquoted_lines[k])
                and _count_gfm_cells(unquoted_lines[k]) == expected_cols
            ):
                table_indices.add(k)
                k += 1
    table_rows = [prose_lines[idx].strip() for idx in sorted(table_indices)]

    # Extract ATX headings and CommonMark Setext headings (including multi-line Setext) in document order
    setext_underline_re = re.compile(r"^ {0,3}(?:=+|-+)\s*$")
    non_setext_prev_re = re.compile(
        r"^ {0,3}(?:#{1,6}(?:[ \t]+|$)|[-*+]\s+|\d+[.)]\s+|(?:=+|-+)\s*$|\[(?:\\.|[^\\\]\n])+\]:)"
    )

    def _is_setext_paragraph_line(line_idx: int) -> bool:
        return (
            line_idx not in table_indices
            and line_idx not in setext_underline_indices
            and line_idx not in indented_code_indices
            and bool(unquoted_lines[line_idx].strip())
            and not indented_code_re.match(unquoted_raw_lines[line_idx])
            and not thematic_break_re.match(unquoted_lines[line_idx])
            and not non_setext_prev_re.match(unquoted_lines[line_idx])
        )

    heading_entries: List[Tuple[int, str]] = []
    setext_underline_indices: Set[int] = set()
    for idx, uline in enumerate(unquoted_lines):
        if atx_heading_re.match(uline):
            heading_entries.append((idx, prose_lines[idx]))
        elif (
            idx > 0
            and idx not in table_indices
            and bq_prefixes[idx] == bq_prefixes[idx - 1]
            and setext_underline_re.match(uline)
            and _is_setext_paragraph_line(idx - 1)
        ):
            start = idx - 1
            while (
                start > 0
                and bq_prefixes[start - 1] == bq_prefixes[idx]
                and _is_setext_paragraph_line(start - 1)
            ):
                start -= 1
            heading_entries.append((start, "\n".join(prose_lines[start : idx + 1])))
            setext_underline_indices.add(idx)
    headings = [text_val for _, text_val in sorted(heading_entries, key=lambda pair: pair[0])]

    link_targets = extract_link_targets(prose_no_code)
    _, prose_no_links = _extract_inline_links(prose_no_code)
    prose_no_links = REF_LINK_DEF_RE.sub(" ", prose_no_links)
    prose_no_links = AUTOLINK_RE.sub(" ", prose_no_links)
    placeholders = re.findall(
        r"\[TBD(?:[：:][^\]\n]+)?\]|\{\{[^}\n]+\}\}|\[待补(?:[：:][^\]\n]+)?\]",
        prose_no_links,
        flags=re.IGNORECASE,
    )

    # Extract ordered list steps per CommonMark (supports `1.`, `1)`, and lazy continuation; excludes indented code)
    ordered_steps: List[str] = []
    ordered_step_re = re.compile(r"^(\s*)(\d+)([.)])\s+")
    block_interrupt_re = re.compile(r"^ {0,3}(?:#{1,6}\s+|[-*+]\s+|(?:[-*_][ \t]*){3,}$)")
    in_ordered_list = False
    in_lazy_cont = False
    last_step_num = 0
    last_step_delim = ""
    for idx, uline in enumerate(unquoted_lines):
        if idx > 0 and bq_prefixes[idx] != bq_prefixes[idx - 1]:
            in_ordered_list = False
            in_lazy_cont = False
        if not uline.strip():
            in_ordered_list = False
            in_lazy_cont = False
            continue
        m_step = ordered_step_re.match(uline)
        if m_step:
            indent_str = m_step.group(1)
            is_indented_code_line = (len(indent_str) >= 4 or "\t" in indent_str) and not in_ordered_list and not (
                idx > 0
                and bq_prefixes[idx] == bq_prefixes[idx - 1]
                and bool(re.match(r"^ {0,3}(?:[-*+]|\d+[.)])\s+", unquoted_lines[idx - 1]))
            )
            if is_indented_code_line:
                continue
            step_num = int(m_step.group(2))
            step_delim = m_step.group(3)
            prev_allows_list = (
                idx == 0
                or bq_prefixes[idx] != bq_prefixes[idx - 1]
                or not unquoted_lines[idx - 1].strip()
                or (idx - 1) in setext_underline_indices
                or (idx - 1) in table_indices
                or bool(thematic_break_re.match(unquoted_lines[idx - 1]))
                or bool(re.match(r"^ {0,3}(?:#{1,6}\s+|[-*+]\s+)", unquoted_lines[idx - 1]))
            )
            lazy_continues = in_lazy_cont and step_delim == last_step_delim and step_num == last_step_num + 1
            if step_num == 1 or prev_allows_list or (in_ordered_list and not in_lazy_cont) or lazy_continues:
                ordered_steps.append(prose_lines[idx])
                in_ordered_list = True
                in_lazy_cont = False
                last_step_num = step_num
                last_step_delim = step_delim
            else:
                in_ordered_list = False
                in_lazy_cont = False
        elif in_ordered_list and re.match(r"^\s+\S", uline):
            continue
        elif (
            in_ordered_list
            and idx not in table_indices
            and idx not in setext_underline_indices
            and not block_interrupt_re.match(uline)
        ):
            in_lazy_cont = True
            continue
        else:
            in_ordered_list = False
            in_lazy_cont = False

    explicit_ids = extract_explicit_ids(prose_no_code, already_masked=True)

    return {
        "line_endings": line_endings,
        "trailing_newline": trailing_newline,
        "utf8_bom": utf8_bom,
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
        "<div id=bare data-id=\"ignore-me\"></div>\n"
        "这不仅是一次升级，更是新起点。保留字面 \\` 反引号，配置在 `config.yaml` 与 ``foo ` bar``，"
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
        "> ```sh\n"
        "> echo quoted\n"
        "> ```\n"
        "\n"
        "| col1 | col2 |\n"
        "| --- | --- |\n"
        "| a | b |\n"
        "\n"
        "## Steps {#steps.1}\n"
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

    # 2. 12 single-element mutations must each be caught
    mutations = [
        ("line_endings", sample.replace(b"\n", b"\r\n")),
        ("trailing_newline", sample[:-1]),
        ("utf8_bom", b"\xef\xbb\xbf" + sample),
        ("frontmatter", sample.replace(b"version: 1.0", b"version: 2.0")),
        ("fenced_code", sample.replace(b"echo quoted", b"echo mutated")),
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
        ("explicit_ids", sample.replace(b"{#steps.1}", b"{#steps.2}")),
    ]
    for expected_key, mutated in mutations:
        diffs = compare_markdown_bytes(sample, mutated)
        if not any(d.startswith(f"{expected_key} ") for d in diffs):
            errors.append(f"self-test 失败：未捕获 {expected_key} 变更")

    # 3. CRLF frontmatter & UTF-8 BOM frontmatter must be detected
    crlf_sample = sample.replace(b"\n", b"\r\n")
    crlf_struct = extract_markdown_structures(crlf_sample)
    if crlf_struct["line_endings"] != "CRLF" or not crlf_struct["frontmatter"]:
        errors.append("self-test 失败：CRLF 文件的 frontmatter 未正确提取")
    crlf_mutated = crlf_sample.replace(b"version: 1.0", b"version: 9.9")
    if not any(d.startswith("frontmatter ") for d in compare_markdown_bytes(crlf_sample, crlf_mutated)):
        errors.append("self-test 失败：未捕获 CRLF 文件的 frontmatter 变更")

    bom_fm = "\ufeff---\nname: humanizer\ndescription: |\n  line 1\n  line 2\nlicense: MIT # ok\n---\n"
    bom_meta, bom_errs = parse_frontmatter(bom_fm)
    if bom_errs or bom_meta.get("license") != "MIT" or "line 2" not in bom_meta.get("description", ""):
        errors.append(f"self-test 失败：BOM/多行/注释 frontmatter 解析异常：{bom_errs!r}, {bom_meta!r}")

    # 4. MIXED line endings must be detected
    mixed_sample = sample.replace(b"# Guide\n", b"# Guide\r\n", 1)
    if extract_markdown_structures(mixed_sample)["line_endings"] != "MIXED":
        errors.append("self-test 失败：未识别 MIXED 换行格式")

    # 5. Explicit IDs: must ignore data-id and include dotted {#steps.1}
    ids = extract_markdown_structures(sample)["explicit_ids"]
    if ids != ["top", "sub", "bare", "steps.1"]:
        errors.append(f"self-test 失败：explicit_ids 提取异常，实际 {ids!r}")

    # 6. Escaped backtick & multi-line inline code span
    spans, _ = extract_and_mask_inline_code("Use \\` and `multi\nline` ok")
    if spans != ["`multi\nline`"]:
        errors.append(f"self-test 失败：转义反引号/跨行行内代码提取异常：{spans!r}")

    # 7. Backtick fence info string with backtick is NOT a fence (CommonMark)
    non_fence_struct = extract_markdown_structures(b"```foo`bar\nnot fenced\n")
    if non_fence_struct["fenced_code"]:
        errors.append(f"self-test 失败：含反引号的 info string 被误判为围栏：{non_fence_struct['fenced_code']!r}")

    # 8. Cross-ref multi-section & inline code masking
    fake_files = {
        "SKILL.md": "## 1. One\n## 2. Two\n",
        "references/patterns.md": "## 1. Only\nSee SKILL.md §1, §2 and `§99`.\n",
    }
    xref_errs = check_cross_refs_and_paths(fake_files)
    if xref_errs:
        errors.append(f"self-test 失败：多节跨引用或行内代码遮蔽误报：{xref_errs!r}")

    # 8b. Double-backslash before inline code, unclosed blockquoted fence, nested links, YAML '' & pipe-less GFM tables
    bs_spans, _ = extract_and_mask_inline_code("Path C:\\\\`code` here")
    if bs_spans != ["`code`"]:
        errors.append(f"self-test 失败：双反斜杠后行内代码提取异常：{bs_spans!r}")

    unclosed_bq = extract_markdown_structures(b"> ```sh\n> echo hi\n\n## Normal Heading\n[ok](https://example.com)\n")
    if unclosed_bq["headings"] != ["## Normal Heading"] or unclosed_bq["link_targets"] != ["https://example.com"]:
        errors.append(f"self-test 失败：引用块内未闭合围栏吞掉后续正文：{unclosed_bq!r}")

    nested_links = extract_link_targets(
        '[![img](https://a.com/a.png)](https://b.com/b.html) [t](https://c.com "a ) b") <ops@example.com>'
    )
    if nested_links != [
        "https://a.com/a.png",
        "https://b.com/b.html",
        'https://c.com "a ) b"',
        "ops@example.com",
    ]:
        errors.append(f"self-test 失败：嵌套链接/带括号标题/邮箱自动链接提取异常：{nested_links!r}")

    sq_meta, sq_errs = parse_frontmatter("---\nname: humanizer\ndescription: 'It''s great'\nlicense: MIT\n---\n")
    if sq_errs or sq_meta.get("description") != "It's great":
        errors.append(f"self-test 失败：YAML 单引号转义解析异常：{sq_errs!r}, {sq_meta!r}")

    pipeless_tbl = extract_markdown_structures(b"col1 | col2\n- | -\na | b\n")["table_rows"]
    if pipeless_tbl != ["col1 | col2", "- | -", "a | b"]:
        errors.append(f"self-test 失败：无外框 GFM 表格提取异常：{pipeless_tbl!r}")

    # 8c. Escaped link brackets, quoted HTML attr shadowing id=, YAML double-quote escapes, and `与` cross-refs
    esc_links = extract_link_targets(r"Literal \[not a link](https://example.com/no) and [ok](https://example.com/yes)")
    if esc_links != ["https://example.com/yes"]:
        errors.append(f"self-test 失败：转义方括号链接误提：{esc_links!r}")

    shadow_ids = extract_explicit_ids('<a title="id=fake" id="real"></a>')
    if shadow_ids != ["real"]:
        errors.append(f"self-test 失败：HTML 属性值内 id= 遮蔽真实 id：{shadow_ids!r}")

    dq_meta, dq_errs = parse_frontmatter('---\nname: humanizer\ndescription: "Say \\\"hi\\\""\nlicense: MIT\n---\n')
    if dq_errs or dq_meta.get("description") != 'Say "hi"':
        errors.append(f"self-test 失败：YAML 双引号反转义异常：{dq_errs!r}, {dq_meta!r}")

    conj_errs = check_cross_refs_and_paths({
        "SKILL.md": "## 1. A\n## 2. B\n",
        "references/patterns.md": "## 1. X\n详见 `SKILL.md` §1 与 §2。\n",
    })
    if conj_errs:
        errors.append(f"self-test 失败：跨文件引用连接词 `与` 误报：{conj_errs!r}")

    # 8d. Multiline inline code masking, HTML comments, angle-bracket/multiline links, frontmatter trailing spaces & `至` cross-refs
    ml_code_struct = extract_markdown_structures(b"Use `foo\n# NotHeading\n1. NotStep` here.\n")
    if ml_code_struct["headings"] or ml_code_struct["ordered_steps"]:
        errors.append(f"self-test 失败：多行行内代码泄漏为标题或有序步骤：{ml_code_struct!r}")

    comment_ids = extract_explicit_ids('<!-- <a id="commented"></a> -->\n<a id="live"></a>')
    if comment_ids != ["live"]:
        errors.append(f"self-test 失败：HTML 注释内 id 未被忽略：{comment_ids!r}")

    edge_links = extract_link_targets(
        '[ref]: <https://example.com/a> "title"\n[t](<https://example.com/a(b>)\n[foo\nbar](https://example.com/ml)'
    )
    if edge_links != [
        "<https://example.com/a(b>",
        "https://example.com/ml",
        '[ref]: https://example.com/a "title"',
    ]:
        errors.append(f"self-test 失败：尖括号参考/行内链接或跨行链接解析异常：{edge_links!r}")

    fm_ts_meta, fm_ts_errs = parse_frontmatter("---  \nname: humanizer\ndescription: >\n  Line one\n\n  Para two\nlicense: MIT\n---  \n")
    if fm_ts_errs or fm_ts_meta.get("description") != "Line one\nPara two":
        errors.append(f"self-test 失败：frontmatter 尾随空格或折叠块段落解析异常：{fm_ts_errs!r}, {fm_ts_meta!r}")

    range_errs = check_cross_refs_and_paths({
        "SKILL.md": "## 1. A\n## 2. B\n",
        "references/patterns.md": "## 1. X\n见 `SKILL.md` §1 至 §2。\n",
    })
    if range_errs:
        errors.append(f"self-test 失败：跨文件引用连接词 `至` 误报：{range_errs!r}")

    # 8e. Cross-fence isolation, BOM without frontmatter, self-closing id, {#id} in URL, blockquoted ref, `<` in URL, and cross-ref ranges/conjunctions/inline-code
    cross_fence = extract_markdown_structures(b"Literal ` in para 1.\n```bash\necho hi\n```\nLiteral ` in para 2.\n")
    if cross_fence["inline_code"]:
        errors.append(f"self-test 失败：跨围栏孤立反引号误配对：{cross_fence['inline_code']!r}")

    bom_no_fm = extract_markdown_structures("\ufeff# Top Heading\n".encode("utf-8"))
    if bom_no_fm["headings"] != ["# Top Heading"]:
        errors.append(f"self-test 失败：无 frontmatter 的 UTF-8 BOM 文件漏检标题：{bom_no_fm['headings']!r}")

    sc_ids = extract_explicit_ids('<a id=foo/> See [link](https://example.com/{#not-an-id}).')
    if sc_ids != ["foo"]:
        errors.append(f"self-test 失败：自闭合标签 id 或链接内 {{#id}} 提取异常：{sc_ids!r}")

    bq_and_lt = extract_link_targets("> [bq]: https://example.com/bq\n[x](https://example.com?a=1<2)\n")
    if bq_and_lt != ["https://example.com?a=1<2", "[bq]: https://example.com/bq"]:
        errors.append(f"self-test 失败：引用块参考链接或含裸 < 的 URL 解析异常：{bq_and_lt!r}")

    range_bad = check_cross_refs_and_paths({
        "SKILL.md": "## 1. A\n## 2. B\n",
        "references/editing-guide.md": "## 1. X\n## 8. Eight\nSee SKILL.md §1–99 and SKILL.md §1 或 §8 and `SKILL.md §99`.\n",
    })
    if not any("§99" in e and "SKILL.md" in e for e in range_bad) or not any("§8" in e and "SKILL.md" in e for e in range_bad):
        errors.append(f"self-test 失败：省略 § 范围或 `或` 连接词漏检：{range_bad!r}")
    if len(range_bad) != 2:
        errors.append(f"self-test 失败：行内代码内跨文件引用误报或错误数不符：{range_bad!r}")

    # 8f. Explicit ID masking in ref/autolink/HTML attrs, HTML comment & mixed inline-code cross-refs,
    # BOM/indented headings in extract_sections, blockquoted tables, and bare `[待补]` placeholder
    masked_ids = extract_explicit_ids(
        '[ref]: https://example.com/{#not-ref}\n'
        '<https://example.com/{#not-auto}>\n'
        '<a title="{#not-attr}" id="real-html"></a>\n'
        '## Heading {#real-md}\n'
    )
    if masked_ids != ["real-html", "real-md"]:
        errors.append(f"self-test 失败：参考链接/自动链接/HTML 属性内 {{#id}} 误提取：{masked_ids!r}")

    mixed_xref_files = {
        "SKILL.md": "## 1. A\n## 2. B\n",
        "references/editing-guide.md": "## 1. X\n<!-- §99 -->\nSee `SKILL.md §1`, §88 and tests/cases.md §1.\n",
        "tests/cases.md": "## 1. Cases\n",
    }
    mixed_xref_errs = check_cross_refs_and_paths(mixed_xref_files, existing_paths=set(mixed_xref_files))
    if len(mixed_xref_errs) != 1 or not ("SKILL.md §88" in mixed_xref_errs[0]):
        errors.append(f"self-test 失败：HTML 注释或混合行内代码跨文件引用校验异常：{mixed_xref_errs!r}")

    bom_top, bom_sub = extract_sections("\ufeff  ## 1. First\n   ### 1.1 Sub\n")
    if bom_top != {1} or bom_sub != {"1.1"}:
        errors.append(f"self-test 失败：extract_sections BOM 或缩进标题解析异常：{(bom_top, bom_sub)!r}")

    bq_table_struct = extract_markdown_structures(
        "> | 列1 | 列2 |\n> | --- | --- |\n> | a | b |\n状态：[待补]\n".encode("utf-8")
    )
    if len(bq_table_struct["table_rows"]) != 3 or bq_table_struct["placeholders"] != ["[待补]"]:
        errors.append(f"self-test 失败：引用块表格或裸 [待补] 占位符漏检：{bq_table_struct!r}")

    # 8g. Apostrophes in URLs, comment-only YAML scalars, and blockquoted headings/ordered steps
    apos_links = extract_link_targets(
        "[O'Reilly](https://en.wikipedia.org/wiki/O'Reilly_Media) and [ok](https://example.com \"it's ok\")"
    )
    if apos_links != [
        "https://en.wikipedia.org/wiki/O'Reilly_Media",
        'https://example.com "it\'s ok"',
    ]:
        errors.append(f"self-test 失败：含撇号 URL 或带引号标题链接解析异常：{apos_links!r}")

    comment_fm_meta, comment_fm_errs = parse_frontmatter(
        "---\nname: humanizer\ndescription:   # empty comment\nlicense: MIT\n---\n"
    )
    if comment_fm_meta.get("description") != "" or not any("缺少非空 description" in e for e in comment_fm_errs):
        errors.append(f"self-test 失败：纯注释 YAML 标量未归空或未触发非空报错：{comment_fm_meta!r}, {comment_fm_errs!r}")

    bq_head_step = extract_markdown_structures(b"> ## Quoted Heading\n> 1. Quoted Step\n")
    if bq_head_step["headings"] != ["> ## Quoted Heading"] or bq_head_step["ordered_steps"] != ["> 1. Quoted Step"]:
        errors.append(f"self-test 失败：引用块标题或有序步骤漏检：{bq_head_step!r}")

    # 8h. Inline-code reference path isolation, README.en.md case-count regex, escaped \{#id}, and CRLF inline code
    ref_code_errs = check_cross_refs_and_paths({
        "SKILL.md": "## 1. A\nExample: `demo: references/nonexistent.md` and `references/really-missing.md`.\n",
    })
    if len(ref_code_errs) != 1 or "references/really-missing.md" not in ref_code_errs[0]:
        errors.append(f"self-test 失败：行内代码内 references 路径校验异常：{ref_code_errs!r}")

    en_cnt_m = re.search(
        r"#\s*(\d+)\s*(?:条|(?:bilingual\s+)?behavioral\b|bilingual\b)",
        "│   └── cases.md                 # 40 behavioral regression cases (Chinese spec, bilingual inputs)",
    )
    if not en_cnt_m or int(en_cnt_m.group(1)) != 40:
        errors.append(f"self-test 失败：README.en.md 用例数正则未匹配：{en_cnt_m!r}")

    esc_ids = extract_explicit_ids("Literal \\{#not-an-id} and real {#ok-id}")
    if esc_ids != ["ok-id"]:
        errors.append(f"self-test 失败：反斜杠转义 \\{{#id}} 误提取：{esc_ids!r}")

    crlf_spans, _ = extract_and_mask_inline_code("unclosed `tick\r\n\r\nnext `real`")
    if crlf_spans != ["`real`"]:
        errors.append(f"self-test 失败：CRLF 段落分隔下反引号解析异常：{crlf_spans!r}")

    # 8i. Inline-code target isolation in cross-reference checks
    cross_target_errs = check_cross_refs_and_paths({
        "SKILL.md": "## 1. A\n## 2. B\nExample: `foo references/patterns.md` §2.\n",
        "references/patterns.md": "# Patterns\n## 1. Only\n",
    })
    if cross_target_errs:
        errors.append(f"self-test 失败：行内代码内目标文件名未正确隔离：{cross_target_errs!r}")

    # 8j. Wrapped year prose vs CommonMark ordered steps (`1)`), Setext headings, BOM without frontmatter,
    # HTML-commented placeholders, and standalone pipe-bordered line vs single-column pipe table
    wrap_steps = extract_markdown_structures(
        b"In year\n2025. We shipped.\n\n1) First\n   continuation\n2) Second\n"
    )["ordered_steps"]
    if wrap_steps != ["1) First", "2) Second"]:
        errors.append(f"self-test 失败：折行年份误判为有序步骤或 `1)` 漏检：{wrap_steps!r}")

    setext_orig = b"Main Title\n==========\n\nSub Heading\n-----------\n\n---\nBody\n"
    setext_struct = extract_markdown_structures(setext_orig)
    if setext_struct["headings"] != ["Main Title\n==========", "Sub Heading\n-----------"]:
        errors.append(f"self-test 失败：Setext 标题提取异常或分隔线误判：{setext_struct['headings']!r}")
    if not any(d.startswith("headings ") for d in compare_markdown_bytes(setext_orig, setext_orig.replace(b"Sub Heading", b"Changed Sub"))):
        errors.append("self-test 失败：未捕获 Setext 标题变更")

    bom_diffs = compare_markdown_bytes("\ufeff# Top\n".encode("utf-8"), b"# Top\n")
    if not any(d.startswith("utf8_bom ") for d in bom_diffs):
        errors.append(f"self-test 失败：无 frontmatter 的 UTF-8 BOM 丢失未被捕获：{bom_diffs!r}")

    comment_ph = extract_markdown_structures("<!-- [TBD] [待补：隐藏] -->\nVisible: [TBD]\n".encode("utf-8"))["placeholders"]
    if comment_ph != ["[TBD]"]:
        errors.append(f"self-test 失败：HTML 注释内占位符未被忽略：{comment_ph!r}")

    pipe_prose = extract_markdown_structures(b"| not a table |\n\n| col |\n| --- |\n| val |\n")["table_rows"]
    if pipe_prose != ["| col |", "| --- |", "| val |"]:
        errors.append(f"self-test 失败：独立竖线行误判或单列表格漏检：{pipe_prose!r}")

    # 8k. HTML-commented links and link reference definitions before `---`
    comment_link_struct = extract_markdown_structures(
        b"<!-- [hidden](https://hidden.example.com) <https://hidden-auto.example.com> -->\n"
        b"[visible](https://visible.example.com)\n"
        b"[ref]: https://ref.example.com\n"
        b"---\n"
    )
    if comment_link_struct["link_targets"] != ["https://visible.example.com", "[ref]: https://ref.example.com"]:
        errors.append(f"self-test 失败：HTML 注释内链接未被忽略：{comment_link_struct['link_targets']!r}")
    if comment_link_struct["headings"]:
        errors.append(f"self-test 失败：链接参考定义后的 `---` 误判为 Setext 标题：{comment_link_struct['headings']!r}")

    # 8l. Quoted YAML `|`/`>` scalars, leading thematic break `---`, ordered-list lazy continuation, and comment before `---`
    quoted_pipe_meta, quoted_pipe_errs = parse_frontmatter('---\nname: humanizer\ndescription: "|"\nlicense: MIT\n---\n')
    if quoted_pipe_errs or quoted_pipe_meta.get("description") != "|":
        errors.append(f"self-test 失败：带引号 `|` 标量误判为块标量：{quoted_pipe_errs!r}, {quoted_pipe_meta!r}")

    leading_hr = extract_markdown_structures(b"---\n# Heading 1\n---\n# Heading 2\n")
    if leading_hr["frontmatter"] or leading_hr["headings"] != ["# Heading 1", "# Heading 2"]:
        errors.append(f"self-test 失败：开头水平分隔线误吞为 frontmatter：{leading_hr!r}")

    lazy_steps = extract_markdown_structures(b"1. First step\nlazy continuation\n2. Second step\n")["ordered_steps"]
    if lazy_steps != ["1. First step", "2. Second step"]:
        errors.append(f"self-test 失败：有序列表懒续行导致后续步骤漏检：{lazy_steps!r}")

    comment_hr = extract_markdown_structures(b"<!-- note -->\n---\nBody\n")
    if comment_hr["headings"]:
        errors.append(f"self-test 失败：HTML 注释后的 `---` 误判为 Setext 标题：{comment_hr['headings']!r}")

    # 8m. Multi-line HTML comments, 4-space indented code, multi-line Setext, `{#id}` escapes/CJK, GFM table cols, multiline ref defs, and extract_sections
    ml_comment = extract_markdown_structures(
        b"<!--\n# Commented Heading\n1. Commented Step\n`commented_code`\n-->\n"
        b"<!-- a | b -->\n| --- | --- |\n| 1 | 2 |\n"
        b"Keep `<!-- inline -->` visible\n"
    )
    if ml_comment["headings"] or ml_comment["ordered_steps"] or ml_comment["table_rows"]:
        errors.append(f"self-test 失败：多行 HTML 注释内结构未被忽略：{ml_comment!r}")
    if ml_comment["inline_code"] != ["`<!-- inline -->`"]:
        errors.append(f"self-test 失败：HTML 注释与行内代码交互异常：{ml_comment['inline_code']!r}")

    indented_code = extract_markdown_structures(b"    indented code\n---\n\n    1. indented code step\n")
    if indented_code["headings"] or indented_code["ordered_steps"]:
        errors.append(f"self-test 失败：4 空格缩进代码块误判为标题或步骤：{indented_code!r}")

    ml_setext = extract_markdown_structures(b"First line\nSecond line\n===\n")["headings"]
    if ml_setext != ["First line\nSecond line\n==="]:
        errors.append(f"self-test 失败：多行 Setext 标题丢失前序行：{ml_setext!r}")

    cjk_ids = extract_markdown_structures("\\\\{#after-escaped-bs} \\{#still-escaped} {#中文-id}\n".encode("utf-8"))["explicit_ids"]
    if cjk_ids != ["after-escaped-bs", "中文-id"]:
        errors.append(f"self-test 失败：显式锚点转义或 CJK 识别异常：{cjk_ids!r}")

    bad_tbl = extract_markdown_structures(b"a | b\n--- | --- | ---\n1 | 2 | 3\n")["table_rows"]
    if bad_tbl:
        errors.append(f"self-test 失败：列数不匹配的伪表格被误提取：{bad_tbl!r}")

    ml_refs = extract_markdown_structures(b"[ref1]:\n  https://example.com/ml\n[a \\] b]: https://example.com/esc\n")["link_targets"]
    if ml_refs != ["[ref1]: https://example.com/ml", "[a \\] b]: https://example.com/esc"]:
        errors.append(f"self-test 失败：跨行或含转义括号的链接参考定义漏检：{ml_refs!r}")

    _, sec_subs = extract_sections("## 1. Top\n### 1.1 Sub\n1. First\n2. Second\n")
    if sec_subs != {"1.1"}:
        errors.append(f"self-test 失败：### N.M 子节内有序列表误造子节号：{sec_subs!r}")

    # 8n. Indented code block masking (preserving list continuations) and GFM table interrupted by ATX heading with `|`
    indented_mask = extract_markdown_structures(
        b"Intro paragraph.\n\n"
        b"    `hidden_code` [hidden](https://hidden.example.com) [TBD] <a id=\"hidden-id\"></a> {#hidden-md}\n\n"
        b"- List item\n"
        b"    continuation with `list_code` and [TBD: keep]\n"
    )
    if (
        indented_mask["inline_code"] != ["`list_code`"]
        or indented_mask["link_targets"]
        or indented_mask["placeholders"] != ["[TBD: keep]"]
        or indented_mask["explicit_ids"]
    ):
        errors.append(f"self-test 失败：缩进代码块遮罩或列表续行保护异常：{indented_mask!r}")

    tbl_atx = extract_markdown_structures(
        b"| A | B |\n| --- | --- |\n| 1 | 2 |\n## Next | Section\n\n## Header | Pipe\n| --- | --- |\n| x | y |\n"
    )
    if tbl_atx["table_rows"] != ["| A | B |", "| --- | --- |", "| 1 | 2 |"] or tbl_atx["headings"] != [
        "## Next | Section",
        "## Header | Pipe",
    ]:
        errors.append(f"self-test 失败：表格紧跟含 `|` 的 ATX 标题解析异常：{tbl_atx!r}")

    # 8o. List-indented fenced code, non-list indented code starting with ```, list item with pipe vs GFM table, and ordered steps after break/table
    list_fence = extract_markdown_structures(
        b"- item\n"
        b"    ```bash\n"
        b"    # NotHeading\n"
        b"    `not_inline` [hidden](https://hidden.example.com) [TBD] <a id=\"hidden\"></a> {#hidden-md}\n"
        b"    1. NotStep\n"
        b"    ```\n"
    )
    if (
        len(list_fence["fenced_code"]) != 1
        or list_fence["headings"]
        or list_fence["inline_code"]
        or list_fence["link_targets"]
        or list_fence["placeholders"]
        or list_fence["explicit_ids"]
        or list_fence["table_rows"]
        or list_fence["ordered_steps"]
    ):
        errors.append(f"self-test 失败：列表内缩进围栏提取或隔离异常：{list_fence!r}")

    indented_ticks = extract_markdown_structures(b"Intro\n\n    ```bash\n    echo hi\n    ```\n")
    if indented_ticks["fenced_code"]:
        errors.append(f"self-test 失败：非列表 4 空格缩进代码块被误判为围栏：{indented_ticks['fenced_code']!r}")

    list_pipe_tbl = extract_markdown_structures(
        b"- option A | option B\n--- | ---\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n- item | with pipe\n"
    )
    if list_pipe_tbl["table_rows"] != ["| A | B |", "| --- | --- |", "| 1 | 2 |"]:
        errors.append(f"self-test 失败：含 `|` 的列表项被误判或吞入 GFM 表格：{list_pipe_tbl['table_rows']!r}")

    steps_after = extract_markdown_structures(
        b"***\n2. After break\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n3. After table\n"
    )
    if steps_after["ordered_steps"] != ["2. After break", "3. After table"]:
        errors.append(f"self-test 失败：分隔线或表格后的有序步骤漏检：{steps_after['ordered_steps']!r}")

    # 8p. List-indented fenced code after 1-3 space or lazy continuation lines
    list_cont_fence = extract_markdown_structures(
        b"- item\n"
        b"  continuation line\n"
        b"    ```bash\n"
        b"    # NotHeading\n"
        b"    `not_inline` [TBD: hidden]\n"
        b"    ```\n"
        b"- second item\n"
        b"lazy continuation\n"
        b"    ~~~yaml\n"
        b"    key: value\n"
        b"    ~~~\n"
    )
    if (
        len(list_cont_fence["fenced_code"]) != 2
        or list_cont_fence["headings"]
        or list_cont_fence["inline_code"]
        or list_cont_fence["placeholders"]
    ):
        errors.append(f"self-test 失败：列表续行后缩进围栏代码块漏检或泄漏：{list_cont_fence!r}")

    # 8q. List-indented fence closing indent bounds (reject 0-space or over-indented inner fences)
    indented_close = extract_markdown_structures(
        b"- item\n"
        b"    ```bash\n"
        b"        ```\n"
        b"    echo still-inside\n"
        b"    ```\n"
    )
    if len(indented_close["fenced_code"]) != 1 or "echo still-inside" not in indented_close["fenced_code"][0]:
        errors.append(f"self-test 失败：列表缩进围栏被过度缩进内部反引号提前闭合：{indented_close['fenced_code']!r}")

    # 8r. Inline code `<!--` must not swallow subsequent sections or explicit IDs
    sec_top, _ = extract_sections("## 1. A\nUse `<!--` here.\n## 2. Real\nEnd -->\n")
    if sec_top != {1, 2}:
        errors.append(f"self-test 失败：行内代码中的 `<!--` 吞掉了后续章节：{sec_top!r}")
    ids_after_code_comment = extract_explicit_ids("Use `<!--` here <a id='real'></a> end -->")
    if ids_after_code_comment != ["real"]:
        errors.append(f"self-test 失败：行内代码中的 `<!--` 吞掉了显式 ID：{ids_after_code_comment!r}")

    # 8s. Thematic break before `---` must not be misclassified as a Setext heading; bare `##` is a heading
    tb_setext = extract_markdown_structures(b"***\n---\n\n##\nBody\n")
    if tb_setext["headings"] != ["##"]:
        errors.append(f"self-test 失败：分隔线后 `---` 误判或裸 `##` 漏检：{tb_setext['headings']!r}")

    # 8t. Reference link definition title changes must be detected
    ref_title_diff = compare_markdown_bytes(
        b'[doc]: https://example.com "Old Title"\n',
        b'[doc]: https://example.com "New Title"\n',
    )
    if not ref_title_diff:
        errors.append("self-test 失败：引用式链接定义 title 变更漏报")

    # 8u. 4-space indented GFM pipe table inside a list item must be protected
    list_indented_tbl = extract_markdown_structures(
        b"- item\n    | A | B |\n    | --- | --- |\n    | 1 | 2 |\n"
    )
    if list_indented_tbl["table_rows"] != ["| A | B |", "| --- | --- |", "| 1 | 2 |"]:
        errors.append(f"self-test 失败：列表内 4 空格缩进表格漏检：{list_indented_tbl['table_rows']!r}")

    # 8v. Non-greedy <details> regex must not span across an earlier unrelated <details> block
    two_details = (
        "<details><summary>Other</summary>`P99`</details>\n"
        "<details><summary>P1–P32</summary>`P1`</details>"
    )
    m_two = README_DETAILS_P1_P32_RE.search(two_details)
    if not m_two or "`P99`" in m_two.group(0):
        errors.append(f"self-test 失败：<details> 正则跨块吞并了前序折叠块：{m_two.group(0) if m_two else None!r}")

    # 8w. Unclosed stray backtick in another paragraph must not prevent masking HTML comments between paragraphs
    stray_sec, _ = extract_sections(
        "## 1. Real\nUnclosed backtick ` in para 1.\n\n<!--\n## 99. Commented Fake\n-->\n\nAnother stray ` in para 3.\n"
    )
    if stray_sec != {1}:
        errors.append(f"self-test 失败：跨段孤立反引号导致 HTML 注释内假标题泄漏：{stray_sec!r}")
    stray_ids = extract_explicit_ids(
        'Stray ` here.\n\n<!-- <a id="commented-bug"></a> -->\n\nAnother ` here.\n'
    )
    if stray_ids:
        errors.append(f"self-test 失败：跨段孤立反引号导致 HTML 注释内显式 ID 泄漏：{stray_ids!r}")

    # 8x. 1-space indented fence must not prematurely close a 4-space list-indented fence (list content col 2)
    list_under_indent = extract_markdown_structures(
        b"- item\n"
        b"    ```bash\n"
        b"    echo line1\n"
        b" ```\n"
        b"    echo line2\n"
        b"    ```\n"
    )
    if len(list_under_indent["fenced_code"]) != 1 or "echo line2" not in list_under_indent["fenced_code"][0]:
        errors.append(
            f"self-test 失败：列表缩进围栏被小于列表内容列宽的反引号提前闭合：{list_under_indent['fenced_code']!r}"
        )

    # 8y. Bare fence inside a multi-line HTML comment must not swallow the closing --> or later headings
    comment_fence = extract_markdown_structures(b"<!--\n```\n-->\n# After Comment\n")
    if comment_fence["fenced_code"] or comment_fence["headings"] != ["# After Comment"]:
        errors.append(
            f"self-test 失败：多行 HTML 注释内的裸围栏吞掉了后续内容："
            f"fenced={comment_fence['fenced_code']!r}, headings={comment_fence['headings']!r}"
        )
    comment_sec, _ = extract_sections("<!--\n```\n-->\n## 1. Real After Comment\n")
    if comment_sec != {1}:
        errors.append(f"self-test 失败：extract_sections 受 HTML 注释内裸围栏干扰：{comment_sec!r}")

    # 8z. Over-indented closing fence inside a list item (> list_content_col + 3) must not close the fence
    list_over_indent = extract_markdown_structures(
        b"- item\n"
        b"    ```bash\n"
        b"    echo line1\n"
        b"       ```\n"
        b"    echo line2\n"
        b"    ```\n"
    )
    if len(list_over_indent["fenced_code"]) != 1 or "echo line2" not in list_over_indent["fenced_code"][0]:
        errors.append(
            f"self-test 失败：列表缩进围栏被超出 list_content_col+3 的反引号提前闭合：{list_over_indent['fenced_code']!r}"
        )

    # 8aa. Backslash-escaped HTML comment opener (\<!--) must not mask subsequent visible anchors/sections
    esc_comment_ids = extract_explicit_ids(r'\<!-- <a id="visible"></a> -->')
    if esc_comment_ids != ["visible"]:
        errors.append(f"self-test 失败：转义的 \\<!-- 误遮蔽了可见显式 ID：{esc_comment_ids!r}")
    esc_comment_struct = extract_markdown_structures(b'\\<!-- <a id="visible"></a> -->\n')
    if esc_comment_struct["explicit_ids"] != ["visible"]:
        errors.append(
            f"self-test 失败：extract_markdown_structures 中转义的 \\<!-- 误遮蔽了显式 ID：{esc_comment_struct['explicit_ids']!r}"
        )

    # 8ab. Tab-indented YAML block scalar must dedent tabs consistently across lines
    tab_meta, tab_errs = parse_frontmatter(
        "---\nname: humanizer\ndescription: |\n\tline 1\n\tline 2\nlicense: MIT\n---\n"
    )
    if tab_errs or tab_meta.get("description") != "line 1\nline 2":
        errors.append(f"self-test 失败：YAML Tab 缩进块标量解析异常：meta={tab_meta!r}, errs={tab_errs!r}")

    # 8ac. Mid-line multi-line HTML comment containing a bare fence must not swallow following headings
    mid_comment_md = b"Intro <!--\n```\n-->\n# After Mid Comment\n"
    mid_comment_struct = extract_markdown_structures(mid_comment_md)
    if mid_comment_struct["fenced_code"] or mid_comment_struct["headings"] != ["# After Mid Comment"]:
        errors.append(
            f"self-test 失败：行中开启的多行 HTML 注释内裸围栏误吞了后续标题："
            f"fenced={mid_comment_struct['fenced_code']!r}, headings={mid_comment_struct['headings']!r}"
        )

    # 8ad. Unclosed HTML comment must consistently mask inline code, explicit IDs, and fences through EOF
    unclosed_comment_md = b'Visible\n<!-- unclosed `code` <a id="hidden"></a>\n```\necho hi\n```\n'
    unclosed_struct = extract_markdown_structures(unclosed_comment_md)
    if unclosed_struct["inline_code"] or unclosed_struct["explicit_ids"] or unclosed_struct["fenced_code"]:
        errors.append(
            f"self-test 失败：未闭合 HTML 注释内容泄漏到提取器：{unclosed_struct!r}"
        )

    # 8ae. Quoted YAML scalar with trailing garbage must be rejected; mixed space/tab block scalar must dedent cleanly
    _, bad_yaml_errs = parse_frontmatter('---\nname: humanizer\ndescription: ok\nlicense: "MIT" garbage\n---\n')
    if not bad_yaml_errs:
        errors.append("self-test 失败：YAML 引号闭合后的非法尾随内容未被拦截")
    mixed_meta, mixed_errs = parse_frontmatter(
        "---\nname: humanizer\ndescription: |\n    line 1\n\tline 2\nlicense: MIT\n---\n"
    )
    if mixed_errs or mixed_meta.get("description") != "line 1\nline 2":
        errors.append(f"self-test 失败：YAML 空格与 Tab 混用缩进块标量解析异常：meta={mixed_meta!r}, errs={mixed_errs!r}")

    # 8af. Placeholders inside inline link labels/URLs must not trigger false positives; CRLF must stay intact when masking
    link_tbd_struct = extract_markdown_structures(b"[TBD](https://example.com/[TBD]) and real [TBD: fill]\n")
    if link_tbd_struct["placeholders"] != ["[TBD: fill]"]:
        errors.append(
            f"self-test 失败：链接内 [TBD] 被误提取为占位符：{link_tbd_struct['placeholders']!r}"
        )
    _, crlf_masked = extract_and_mask_inline_code("foo\r\n`a\r\nb`\r\n")
    if "\r\n" not in crlf_masked or " \n" in crlf_masked:
        errors.append(f"self-test 失败：跨行行内代码遮蔽破坏了 CRLF：{crlf_masked!r}")

    # 8ag. Closing and re-opening an HTML comment on the same line must keep subsequent fences/headings suppressed
    reopen_comment_md = b"<!--\nfirst --> <!--\n```\n# HiddenHeading\n-->\n# VisibleHeading\n"
    reopen_struct = extract_markdown_structures(reopen_comment_md)
    if reopen_struct["fenced_code"] or reopen_struct["headings"] != ["# VisibleHeading"]:
        errors.append(
            f"self-test 失败：同行闭合并重开 HTML 注释导致后续内容泄漏："
            f"fenced={reopen_struct['fenced_code']!r}, headings={reopen_struct['headings']!r}"
        )

    # 8ah. Reference link definitions with escaped quotes in title and next-line titles must be tracked
    esc_ref_diff = compare_markdown_bytes(
        b'[doc]: https://example.com "Old \\"v1\\""\n',
        b'[doc]: https://example.com "New \\"v2\\""\n',
    )
    if not esc_ref_diff:
        errors.append("self-test 失败：含转义引号的引用式链接定义 title 变更漏报")
    nl_ref_struct = extract_markdown_structures(b'[doc]: https://example.com\n  "Next Line Title"\n')
    if nl_ref_struct["link_targets"] != ['[doc]: https://example.com "Next Line Title"']:
        errors.append(f"self-test 失败：次行 title 引用式链接定义解析异常：{nl_ref_struct['link_targets']!r}")

    # 8ai. Quoted YAML frontmatter key containing colon must parse intact
    qkey_meta, qkey_errs = parse_frontmatter(
        '---\nname: humanizer\n"a:b": kept\ndescription: ok\nlicense: MIT\n---\n'
    )
    if qkey_errs or qkey_meta.get("a:b") != "kept":
        errors.append(f"self-test 失败：带冒号的引号 YAML 键解析异常：meta={qkey_meta!r}, errs={qkey_errs!r}")

    # 8aj. HTML-like text inside inline link destination must not leak into explicit_ids
    link_html_ids = extract_explicit_ids('[text](https://example.com/<a id="fake">) and <a id="real"></a>')
    if link_html_ids != ["real"]:
        errors.append(f"self-test 失败：链接目标内假 HTML 标签泄漏到显式 ID：{link_html_ids!r}")

    # 8ak. README weak-signal extractor must attribute weak tag to the last P<n> in its segment
    multi_item_weak = _extract_readme_weak_signals("- `P6` foo `P8` bar（弱单独信号）｜`P12` baz (weak standalone signal)")
    if multi_item_weak != {8, 12}:
        errors.append(f"self-test 失败：README 弱信号提取器跨项归属错误：{multi_item_weak!r}")

    # 8al. Multiline inline code containing `<!--` must not swallow subsequent fenced code blocks or headings
    ml_code_comment_md = (
        b"Use `foo\n<!-- bar` here\n\n```bash\necho should_be_fenced\n```\n# ShouldBeHeading\n"
    )
    ml_code_struct = extract_markdown_structures(ml_code_comment_md)
    if (
        len(ml_code_struct["fenced_code"]) != 1
        or "echo should_be_fenced" not in ml_code_struct["fenced_code"][0]
        or ml_code_struct["headings"] != ["# ShouldBeHeading"]
    ):
        errors.append(
            f"self-test 失败：跨行行内代码内 <!-- 导致后续围栏或标题失同步："
            f"fenced={ml_code_struct['fenced_code']!r}, headings={ml_code_struct['headings']!r}"
        )

    # 8am. Escaped quotes in quoted YAML keys must match between strict_yaml and parse_frontmatter,
    # and unquoted `foo:bar` without space after `:` must be rejected
    esc_qkey_doc = '---\nname: humanizer\n"a\\"b": v1\n\'c\'\'d\': v2\n"e\\nf": v3\ndescription: ok\nlicense: MIT\n---\n'
    if not extract_frontmatter_block(esc_qkey_doc, strict_yaml=True):
        errors.append("self-test 失败：extract_frontmatter_block(strict_yaml=True) 拒收含转义引号的引号 YAML 键")
    esc_qkey_meta, esc_qkey_errs = parse_frontmatter(esc_qkey_doc)
    if (
        esc_qkey_errs
        or esc_qkey_meta.get('a"b') != "v1"
        or esc_qkey_meta.get("c'd") != "v2"
        or esc_qkey_meta.get("e\nf") != "v3"
    ):
        errors.append(f"self-test 失败：含转义引号/转义符的 YAML 键解析异常：meta={esc_qkey_meta!r}, errs={esc_qkey_errs!r}")
    if _split_yaml_key_value("foo:bar") is not None:
        errors.append("self-test 失败：_split_yaml_key_value 未拒绝冒号后无空格的 foo:bar")

    # 8an. check_cross_refs_and_paths(..., existing_paths=...) must work independently of real disk files
    iso_errs = check_cross_refs_and_paths(
        {
            "SKILL.md": "## 1. A\nSee references/virtual.md §1 and tests/missing.md.\n",
            "references/virtual.md": "## 1. V\n",
        },
        existing_paths={"SKILL.md", "references/virtual.md"},
    )
    if len(iso_errs) != 1 or "tests/missing.md" not in iso_errs[0]:
        errors.append(f"self-test 失败：check_cross_refs_and_paths existing_paths 隔离异常：{iso_errs!r}")

    # 8ao. Direct extract_link_targets() call must handle CRLF reference link definitions
    crlf_ref_links = extract_link_targets('[ref]: https://example.com "title"\r\n')
    if crlf_ref_links != ['[ref]: https://example.com "title"']:
        errors.append(f"self-test 失败：extract_link_targets 直接调用处理 CRLF 引用链接失败：{crlf_ref_links!r}")

    # 8ap. README weak-signal extractor must capture multiple weak tags in the same segment
    same_seg_weak = _extract_readme_weak_signals("- `P8` foo（弱单独信号）与 `P9` bar（弱单独信号）")
    if same_seg_weak != {8, 9}:
        errors.append(f"self-test 失败：README 弱信号提取器漏检同段多标记：{same_seg_weak!r}")

    # 8aq. extract_explicit_ids must not turn comment-like attribute values into whitespace IDs and must extract <a name>
    attr_comment_ids = extract_explicit_ids('<a id="<!-- fake -->"></a><a name="legacy-a"></a><div name="ignored"></div>')
    if attr_comment_ids != ["legacy-a"]:
        errors.append(f"self-test 失败：extract_explicit_ids 属性注释或 <a name> 解析异常：{attr_comment_ids!r}")

    # 8ar. CR-only line endings must be classified as 'CR' (not 'LF')
    cr_only_struct = extract_markdown_structures(b"a\rb\rc")
    if cr_only_struct["line_endings"] != "CR":
        errors.append(f"self-test 失败：纯 CR 换行符识别异常：{cr_only_struct['line_endings']!r}")
    cr_lf_mixed = extract_markdown_structures(b"a\rb\nc\n")
    if cr_lf_mixed["line_endings"] != "MIXED":
        errors.append(f"self-test 失败：CR+LF 混合换行符识别异常：{cr_lf_mixed['line_endings']!r}")

    # 8as. GFM table body must not swallow trailing pipe prose with mismatched column count
    mismatched_tbl = extract_markdown_structures(b"| a | b |\n| --- | --- |\n| 1 | 2 |\nnot_a_col | x | y | z |\n")
    if len(mismatched_tbl["table_rows"]) != 3 or any("not_a_col" in r for r in mismatched_tbl["table_rows"]):
        errors.append(f"self-test 失败：GFM 表格误吞列数不匹配的后续含竖线正文：{mismatched_tbl['table_rows']!r}")

    # 8at. parse_frontmatter must flag duplicate keys, fold plain multiline scalars, and reject unclosed flow collections
    dup_fm_errs = parse_frontmatter("---\nname: wrong\nname: humanizer\ndescription: ok\nlicense: MIT\n---\n")[1]
    if not any("重复字段" in e for e in dup_fm_errs):
        errors.append(f"self-test 失败：parse_frontmatter 未拦截重复字段：{dup_fm_errs!r}")
    ml_fm_meta, ml_fm_errs = parse_frontmatter("---\nname: humanizer\ndescription: line1\n  line2\nlicense: MIT\n---\n")
    if ml_fm_errs or ml_fm_meta.get("description") != "line1 line2":
        errors.append(f"self-test 失败：parse_frontmatter 未正确折叠多行纯标量：meta={ml_fm_meta!r}, errs={ml_fm_errs!r}")
    unclosed_fm_errs = parse_frontmatter("---\nname: humanizer\ndescription: [unclosed\nlicense: MIT\n---\n")[1]
    if not any("未闭合" in e for e in unclosed_fm_errs):
        errors.append(f"self-test 失败：parse_frontmatter 未拦截未闭合流式序列：{unclosed_fm_errs!r}")

    # 8au. check_cross_refs_and_paths must validate intermediate sections in range expressions like `§1–§3`
    range_errs = check_cross_refs_and_paths(
        {"SKILL.md": "## 1. A\n## 3. C\nSee SKILL.md §1–§3.\n"},
        existing_paths={"SKILL.md"},
    )
    if not any("§2" in e for e in range_errs):
        errors.append(f"self-test 失败：区间交叉引用 §1–§3 未校验缺失的中间节 §2：{range_errs!r}")

    # 8av. _extract_readme_weak_signals must handle both backticked and bare P<n> tokens
    bare_weak = _extract_readme_weak_signals("- P8 dash (weak standalone signal)｜`P9` qualifiers (weak standalone signal)")
    if bare_weak != {8, 9}:
        errors.append(f"self-test 失败：README 弱信号提取器未兼容无反引号编号：{bare_weak!r}")

    # 8aw. _parse_yaml_scalar / parse_frontmatter must reject unquoted `: ` or trailing `:` in plain scalars
    colon_fm_errs = parse_frontmatter("---\nname: humanizer\ndescription: a: b\nlicense: MIT\n---\n")[1]
    if not any("映射分隔符" in e for e in colon_fm_errs):
        errors.append(f"self-test 失败：parse_frontmatter 未拦截未加引号纯标量中的 ': '：{colon_fm_errs!r}")
    trailing_colon_errs = parse_frontmatter("---\nname: humanizer\ndescription: trailing:\nlicense: MIT\n---\n")[1]
    if not any("映射分隔符" in e for e in trailing_colon_errs):
        errors.append(f"self-test 失败：parse_frontmatter 未拦截纯标量末尾 ':'：{trailing_colon_errs!r}")
    url_fm_meta, url_fm_errs = parse_frontmatter(
        "---\nname: humanizer\ndescription: see https://example.com at 12:30\nlicense: MIT\n---\n"
    )
    if url_fm_errs or "https://example.com" not in url_fm_meta.get("description", ""):
        errors.append(f"self-test 失败：parse_frontmatter 误伤 URL 或时间标量：meta={url_fm_meta!r}, errs={url_fm_errs!r}")
    quoted_colon_meta, quoted_colon_errs = parse_frontmatter(
        '---\nname: humanizer\ndescription: "a: b"\nlicense: MIT\n---\n'
    )
    if quoted_colon_errs or quoted_colon_meta.get("description") != "a: b":
        errors.append(
            f"self-test 失败：parse_frontmatter 误伤带引号冒号标量：meta={quoted_colon_meta!r}, errs={quoted_colon_errs!r}"
        )

    # 8ax. check_cross_refs_and_paths must reject reversed (`§3–§1`) and oversized (`§1–§60`) ranges
    rev_range_errs = check_cross_refs_and_paths(
        {"SKILL.md": "## 1. A\n## 2. B\n## 3. C\nSee SKILL.md §3–§1.\n"},
        existing_paths={"SKILL.md"},
    )
    if not any("倒序章节区间" in e for e in rev_range_errs):
        errors.append(f"self-test 失败：未拦截倒序区间交叉引用 §3–§1：{rev_range_errs!r}")
    huge_range_errs = check_cross_refs_and_paths(
        {"SKILL.md": "## 1. A\n## 60. Z\nSee SKILL.md §1–§60.\n"},
        existing_paths={"SKILL.md"},
    )
    if not any("异常大跨度章节区间" in e for e in huge_range_errs):
        errors.append(f"self-test 失败：未拦截超大跨度区间交叉引用 §1–§60：{huge_range_errs!r}")

    # 8ay. _extract_case_nums must ignore `### Case` headings inside fenced blocks and HTML comments
    fenced_cases_doc = (
        "### Case 01：Real\n```markdown\n### Case 99：InFence\n```\n<!-- ### Case 98：InComment -->\n### Case 02：Real2\n"
    )
    if _extract_case_nums(fenced_cases_doc) != [1, 2]:
        errors.append(f"self-test 失败：_extract_case_nums 误提取围栏或注释内的用例标题：{_extract_case_nums(fenced_cases_doc)!r}")

    # 8az. _check_readme_doc_counts must catch stale prose counts and ignore HTML comments
    stale_readme_errs = _check_readme_doc_counts(
        "README.md",
        "包含 58 条双语高风险边界行为回归用例与 6 类场景校准示例。\n<!-- 99 条回归用例 -->\n",
        case_count=60,
        example_count=7,
    )
    if len(stale_readme_errs) != 2:
        errors.append(f"self-test 失败：_check_readme_doc_counts 未准确拦截正文中的过期计数：{stale_readme_errs!r}")

    # 8ba. extract_explicit_ids(already_masked=True) must match standard extraction on pre-masked prose
    _, pre_masked = extract_and_mask_inline_code('Text `<div id="fake">` <a name="real-a"></a> {#real-md}')
    if extract_explicit_ids(pre_masked, already_masked=True) != ["real-a", "real-md"]:
        errors.append(
            f"self-test 失败：extract_explicit_ids(already_masked=True) 结果异常："
            f"{extract_explicit_ids(pre_masked, already_masked=True)!r}"
        )

    # 9. Fixture file smoke check (if present)
    fixture_path = ROOT / "tests/fixtures/structure.md"
    if fixture_path.is_file():
        fix_bytes = fixture_path.read_bytes()
        fix_struct = extract_markdown_structures(fix_bytes)
        if (
            "`not_inline`" in fix_struct["inline_code"]
            or "[TBD: ignored]" in fix_struct["placeholders"]
            or "[TBD: inside-list-fence]" in fix_struct["placeholders"]
            or "[TBD: hidden comment placeholder]" in fix_struct["placeholders"]
            or "commented-out" in fix_struct["explicit_ids"]
            or "non-anchor" in fix_struct["explicit_ids"]
            or any("NotAHeading" in h for h in fix_struct["headings"])
            or any("HiddenInsideSecondComment" in h for h in fix_struct["headings"])
            or any("NotAStep" in s for s in fix_struct["ordered_steps"])
            or "https://example.com/ignored" in fix_struct["link_targets"]
            or "legacy-anchor" not in fix_struct["explicit_ids"]
            or any("不应被表格吞并" in r for r in fix_struct["table_rows"])
        ):
            errors.append(
                f"self-test 失败：tests/fixtures/structure.md 注释/缩进/嵌套代码块内容泄漏到外层提取器："
                f"inline={fix_struct['inline_code']!r}, placeholders={fix_struct['placeholders']!r}, "
                f"explicit_ids={fix_struct['explicit_ids']!r}, headings={fix_struct['headings']!r}, "
                f"ordered_steps={fix_struct['ordered_steps']!r}, link_targets={fix_struct['link_targets']!r}"
            )
        non_empty_keys = (
            "line_endings",
            "trailing_newline",
            "frontmatter",
            "fenced_code",
            "headings",
            "inline_code",
            "link_targets",
            "placeholders",
            "table_rows",
            "ordered_steps",
            "explicit_ids",
        )
        missing_keys = [k for k in non_empty_keys if not fix_struct.get(k)]
        if missing_keys:
            errors.append(f"self-test 失败：tests/fixtures/structure.md 缺少受保护结构覆盖：{missing_keys!r}")
        fix_edited = fix_bytes.replace(
            "这不仅是一次简单的升级，更是通往高效运维的全新入口。".encode("utf-8"),
            "这次升级简化了运维配置。".encode("utf-8"),
        )
        if fix_edited == fix_bytes:
            errors.append("self-test 失败：tests/fixtures/structure.md 散文替换未生效")
        elif compare_markdown_bytes(fix_bytes, fix_edited):
            errors.append("self-test 失败：tests/fixtures/structure.md 纯散文修改被误报")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate scsfu/humanizer skill & Markdown structure.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--self-test", action="store_true", help="Run built-in structure check self-tests.")
    mode_group.add_argument(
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
        try:
            orig_bytes = orig_p.read_bytes()
            edit_bytes = edit_p.read_bytes()
            errs = compare_markdown_bytes(orig_bytes, edit_bytes)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"ERROR: failed to read/decode Markdown file: {exc}", file=sys.stderr)
            return 1
        if errs:
            print("MARKDOWN STRUCTURE DIFF DETECTED:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        struct_count = len(extract_markdown_structures(orig_bytes))
        print(f"OK: all {struct_count} protected Markdown structures match.")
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
