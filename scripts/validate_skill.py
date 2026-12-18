#!/usr/bin/env python3
"""Zero-dependency static validator and Markdown structure checker for scsfu/humanizer.

Usage:
  python3 scripts/validate_skill.py
  python3 scripts/validate_skill.py --self-test
  python3 scripts/validate_skill.py --check-markdown original.md edited.md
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

# Soft size ceiling for SKILL.md to prevent prompt bloat / attention dilution.
MAX_SKILL_BYTES = 24_000


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], str, List[str]]:
    errors: List[str] = []
    if not text.startswith("---\n"):
        return {}, text, ["SKILL.md must start with YAML frontmatter ('---')."]
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text, ["SKILL.md YAML frontmatter closing '---' not found."]
    raw = text[4:end]
    body = text[end + 5 :]
    meta: Dict[str, str] = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    for bad in FORBIDDEN_FRONTMATTER_KEYS:
        if bad in meta:
            errors.append(f"SKILL.md frontmatter contains unsupported key: '{bad}'")
    if meta.get("name") != "humanizer":
        errors.append(f"SKILL.md frontmatter 'name' must be 'humanizer', got {meta.get('name')!r}")
    if not meta.get("description"):
        errors.append("SKILL.md frontmatter 'description' must be non-empty.")
    if meta.get("license") != "MIT":
        errors.append(f"SKILL.md frontmatter 'license' must be 'MIT', got {meta.get('license')!r}")
    return meta, body, errors


def strip_fenced_blocks(text: str) -> str:
    """Return text with fenced code blocks replaced by blank lines (preserving line count)."""
    out_lines: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
        if not in_fence:
            if m:
                in_fence = True
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                out_lines.append("")
            else:
                out_lines.append(line)
        else:
            close_re = rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_re, line):
                in_fence = False
                fence_char = ""
                fence_len = 0
            out_lines.append("")
    return "\n".join(out_lines)


def extract_sections(text: str) -> Set[int]:
    """Extract top-level numbered section numbers from '## N. ...' headings outside code fences."""
    clean = strip_fenced_blocks(text)
    return {int(m.group(1)) for m in re.finditer(r"^##\s+(\d+)\.", clean, re.MULTILINE)}


def check_patterns_and_weak_signals(skill_text: str, patterns_text: str) -> List[str]:
    errors: List[str] = []

    # Locate section 4 in SKILL.md
    m4 = re.search(r"^## 4\..*?(?=^## 5\.)", skill_text, re.MULTILINE | re.DOTALL)
    if not m4:
        return ["Could not locate section '## 4.' in SKILL.md."]
    sec4 = m4.group(0)

    # Extract P1..P32 in SKILL.md §4 (detecting duplicates before building set)
    skill_p_list = [int(m.group(1)) for m in re.finditer(r"\bP(\d+)\.\s", sec4)]
    skill_dups = sorted({n for n in skill_p_list if skill_p_list.count(n) > 1})
    if skill_dups:
        errors.append(f"Duplicate pattern numbers in SKILL.md §4: {skill_dups}")
    if sorted(set(skill_p_list)) != EXPECTED_PATTERNS:
        errors.append(
            f"SKILL.md §4 pattern numbers mismatch: expected 1..32, got {sorted(set(skill_p_list))}"
        )

    # Extract weak-alone signals in SKILL.md §4
    skill_weak: Set[int] = set()
    for seg in re.split(r"[｜\n]", sec4):
        if "(弱单独信号)" in seg:
            pm = re.search(r"\bP(\d+)\.", seg)
            if pm:
                skill_weak.add(int(pm.group(1)))
    if skill_weak != EXPECTED_WEAK_SIGNALS:
        errors.append(
            f"SKILL.md §4 weak-alone signals mismatch: expected {sorted(EXPECTED_WEAK_SIGNALS)}, got {sorted(skill_weak)}"
        )

    # Extract ### P1..P32 in references/patterns.md (detecting duplicates)
    pat_headings = re.findall(r"^###\s+P(\d+)\.\s+(.+)$", patterns_text, re.MULTILINE)
    pat_p_list = [int(num) for num, _ in pat_headings]
    pat_dups = sorted({n for n in pat_p_list if pat_p_list.count(n) > 1})
    if pat_dups:
        errors.append(f"Duplicate pattern headings in references/patterns.md: {pat_dups}")
    if sorted(set(pat_p_list)) != EXPECTED_PATTERNS:
        errors.append(
            f"references/patterns.md pattern numbers mismatch: expected 1..32, got {sorted(set(pat_p_list))}"
        )

    pat_weak = {int(num) for num, title in pat_headings if "【弱单独信号】" in title}
    if pat_weak != EXPECTED_WEAK_SIGNALS:
        errors.append(
            f"references/patterns.md weak-alone signals mismatch: expected {sorted(EXPECTED_WEAK_SIGNALS)}, got {sorted(pat_weak)}"
        )

    return errors


def check_cross_refs_and_paths(files_map: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    sections_map = {rel: extract_sections(txt) for rel, txt in files_map.items()}

    for rel, text in files_map.items():
        clean = strip_fenced_blocks(text)

        # 1. Check relative references/*.md path mentions exist on disk
        for m in re.finditer(r"`?(references/[a-zA-Z0-9._-]+\.md)`?", clean):
            target = m.group(1)
            if not (ROOT / target).is_file():
                errors.append(f"{rel}: referenced file '{target}' does not exist.")

        # 2. Check explicit file + §N (or §N–§M) references
        # Mask explicit cross-file refs so internal-ref scan doesn't double-match them
        def verify_sec(target_file: str, num_str: str, ctx: str) -> None:
            num = int(num_str.split(".")[0])
            if target_file not in sections_map:
                errors.append(f"{rel}: unknown reference target '{target_file}' in '{ctx}'")
            elif num not in sections_map[target_file]:
                errors.append(
                    f"{rel}: broken reference '{ctx}' — section {num} not found in {target_file} (has {sorted(sections_map[target_file])})"
                )

        masked = clean
        for m in re.finditer(
            r"`?(SKILL\.md|references/[a-zA-Z0-9._-]+\.md)`?\s*§(\d+(?:\.\d+)?)(?:[–-]§(\d+(?:\.\d+)?))?",
            clean,
        ):
            target_file, s1, s2 = m.group(1), m.group(2), m.group(3)
            verify_sec(target_file, s1, m.group(0))
            if s2:
                verify_sec(target_file, s2, m.group(0))
            masked = masked.replace(m.group(0), " " * len(m.group(0)))

        # 3. Check remaining internal §N references
        for m in re.finditer(r"§(\d+(?:\.\d+)?)", masked):
            verify_sec(rel, m.group(1), m.group(0))

    return errors


def check_runtime_leaks(files_map: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    for rel, text in files_map.items():
        for token in FORBIDDEN_RUNTIME_LEAKS:
            if token in text:
                errors.append(f"{rel}: contains forbidden runtime/platform leak '{token}'")
    return errors


def check_tone_down_parity(skill_text: str, rev_text: str) -> List[str]:
    errors: List[str] = []
    m_skill = re.search(r"写平实 / 去营销味.*", skill_text)
    m_rev = re.search(r"【降调】.*", rev_text)
    if not m_skill:
        errors.append("SKILL.md: missing '写平实 / 去营销味' rule line.")
    if not m_rev:
        errors.append("references/revision-mode.md: missing '【降调】' rule line.")
    if m_skill and m_rev:
        s_line = m_skill.group(0)
        r_line = m_rev.group(0)
        for term in TONE_DOWN_PROTECTED_TERMS:
            if term not in s_line:
                errors.append(f"SKILL.md 写平实 rule missing protected term: '{term}'")
            if term not in r_line:
                errors.append(f"references/revision-mode.md 【降调】 rule missing protected term: '{term}'")
    return errors


def validate_repo() -> List[str]:
    errors: List[str] = []

    for rel in REQUIRED_FILES:
        if not (ROOT / rel).is_file():
            errors.append(f"Missing required file: {rel}")
    if errors:
        return errors

    skill_path = ROOT / "SKILL.md"
    skill_bytes = skill_path.stat().st_size
    if skill_bytes > MAX_SKILL_BYTES:
        errors.append(
            f"SKILL.md size ({skill_bytes} bytes) exceeds soft ceiling ({MAX_SKILL_BYTES} bytes)."
        )

    skill_files = {
        rel: read_text(ROOT / rel)
        for rel in [
            "SKILL.md",
            "references/patterns.md",
            "references/editing-guide.md",
            "references/revision-mode.md",
            "references/examples.md",
        ]
    }

    _, _, fm_errors = parse_frontmatter(skill_files["SKILL.md"])
    errors.extend(fm_errors)
    errors.extend(check_patterns_and_weak_signals(skill_files["SKILL.md"], skill_files["references/patterns.md"]))
    errors.extend(check_cross_refs_and_paths(skill_files))
    errors.extend(check_runtime_leaks(skill_files))
    errors.extend(check_tone_down_parity(skill_files["SKILL.md"], skill_files["references/revision-mode.md"]))
    return errors


# ---------------------------------------------------------------------------
# --check-markdown: 11-element protected Markdown structure comparator
# ---------------------------------------------------------------------------

def extract_markdown_structures(raw_bytes: bytes) -> Dict[str, object]:
    """Extract all 11 protected Markdown elements defined in SKILL.md §1.2."""
    has_crlf = b"\r\n" in raw_bytes
    has_lf_only = b"\n" in raw_bytes.replace(b"\r\n", b"")
    if has_crlf and has_lf_only:
        line_ending = "MIXED"
    elif has_crlf:
        line_ending = "CRLF"
    else:
        line_ending = "LF"

    trailing_newline = raw_bytes.endswith(b"\n")
    text = raw_bytes.decode("utf-8").replace("\r\n", "\n")

    # 1. YAML frontmatter
    frontmatter = ""
    body = text
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            frontmatter = text[: end + 5]
            body = text[end + 5 :]

    # 2. Fenced code blocks (```, ````, ~~~) + prose-only view
    fenced_blocks: List[str] = []
    prose_lines: List[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    buf: List[str] = []

    for line in body.splitlines():
        m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
        if not in_fence:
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
                fenced_blocks.append("\n".join(buf))
                in_fence = False
                fence_char = ""
                fence_len = 0
                buf = []
    if buf:
        fenced_blocks.append("\n".join(buf))

    prose = "\n".join(prose_lines)

    # 3. Headings (exact level + text + count)
    headings = [line for line in prose_lines if re.match(r"^#{1,6}\s+", line)]

    # 4. Inline code spans
    inline_code = re.findall(r"`+[^`\n]+`+", prose)

    # 5. Link targets (excluding inline code)
    prose_no_code = re.sub(r"`+[^`\n]+`+", "", prose)
    link_targets = re.findall(r"!?\[[^\]]*\]\(([^)\s]+(?:\s+\"[^\"]*\")?)\)", prose_no_code)

    # 6. Placeholders ([TBD], {{var}}, [待补：...])
    placeholders = re.findall(r"\[TBD\]|\{\{[^}]+\}\}|\[待补：[^\]]+\]", prose_no_code)

    # 7. Table rows (Markdown pipe tables)
    table_rows = [line.strip() for line in prose_lines if re.match(r"^\s*\|.*\|\s*$", line)]

    # 8. Ordered steps (1. ..., 2. ...)
    ordered_steps = [line for line in prose_lines if re.match(r"^\s*\d+\.\s+", line)]

    # 9. Explicit HTML IDs (<a id="...">, <div id='...'>)
    explicit_ids = re.findall(r"<[a-zA-Z][^>]*\bid=([\"'])([^\"']+)\1", prose_no_code)
    explicit_id_values = [val for _, val in explicit_ids]

    return {
        "frontmatter": frontmatter,
        "headings": headings,
        "fenced_code": fenced_blocks,
        "inline_code": inline_code,
        "link_targets": link_targets,
        "placeholders": placeholders,
        "table_rows": table_rows,
        "ordered_steps": ordered_steps,
        "explicit_ids": explicit_id_values,
        "line_endings": line_ending,
        "trailing_newline": trailing_newline,
    }


def compare_markdown_bytes(orig_bytes: bytes, edited_bytes: bytes) -> List[str]:
    orig = extract_markdown_structures(orig_bytes)
    edited = extract_markdown_structures(edited_bytes)
    diffs: List[str] = []
    for key in orig:
        if orig[key] != edited[key]:
            diffs.append(f"Protected Markdown element changed: '{key}'\n  before: {orig[key]!r}\n  after : {edited[key]!r}")
    return diffs


def run_self_test() -> List[str]:
    errors: List[str] = []
    sample = (
        "---\ntitle: Demo\n---\n\n"
        "# Heading One\n\n"
        '<a id="sec-intro"></a>\n'
        "这是一个很棒的功能，使用 `npm run build` 并查看 [文档](https://example.com/docs) 与 {{env}} / [TBD]。\n\n"
        "````markdown\n"
        "```bash\n"
        "# Not a real heading\n"
        "echo hi\n"
        "```\n"
        "````\n\n"
        "~~~yaml\n"
        "key: value\n"
        "~~~\n\n"
        "| Col A | Col B |\n"
        "| --- | --- |\n"
        "| 1 | 2 |\n\n"
        "1. First step\n"
        "2. Second step\n"
    ).encode("utf-8")

    # Prose-only edit must pass with 0 diffs
    prose_edited = sample.decode("utf-8").replace("这是一个很棒的功能", "这个功能很实用").encode("utf-8")
    if compare_markdown_bytes(sample, prose_edited):
        errors.append("Self-test failed: prose-only edit unexpectedly triggered structure diff.")

    # Each mutation must be caught
    mutations = [
        ("frontmatter", sample.replace(b"title: Demo", b"title: Changed")),
        ("headings", sample.replace(b"# Heading One", b"# Heading 1")),
        ("fenced_code", sample.replace(b"key: value", b"key: changed")),
        ("inline_code", sample.replace(b"`npm run build`", b"`npm build`")),
        ("link_targets", sample.replace(b"https://example.com/docs", b"https://example.com/v2")),
        ("placeholders", sample.replace(b"{{env}}", b"prod")),
        ("table_rows", sample.replace(b"| 1 | 2 |", b"| 1 | 3 |")),
        ("ordered_steps", sample.replace(b"1. First step", b"1. Step one")),
        ("explicit_ids", sample.replace(b'id="sec-intro"', b'id="sec-1"')),
        ("line_endings", sample.replace(b"\n", b"\r\n")),
        ("trailing_newline", sample[:-1]),
    ]
    for expected_key, mutated in mutations:
        diffs = compare_markdown_bytes(sample, mutated)
        if not any(f"'{expected_key}'" in d for d in diffs):
            errors.append(f"Self-test failed: mutation to '{expected_key}' was not detected.")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate scsfu/humanizer skill files and Markdown preservation.")
    parser.add_argument(
        "--check-markdown",
        nargs=2,
        metavar=("ORIGINAL", "EDITED"),
        help="Verify 11 protected Markdown elements are unchanged between ORIGINAL and EDITED.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in self-tests for the 11-element Markdown structure checker.",
    )
    args = parser.parse_args()

    if args.self_test:
        errs = run_self_test()
        if errs:
            for e in errs:
                print(f"[FAIL] {e}", file=sys.stderr)
            return 1
        print("[OK] All 11 Markdown protection self-tests passed.")
        return 0

    if args.check_markdown:
        orig_p, edit_p = Path(args.check_markdown[0]), Path(args.check_markdown[1])
        diffs = compare_markdown_bytes(orig_p.read_bytes(), edit_p.read_bytes())
        if diffs:
            for d in diffs:
                print(f"[FAIL] {d}", file=sys.stderr)
            return 1
        print(f"[OK] All 11 protected Markdown elements preserved: {orig_p} -> {edit_p}")
        return 0

    errs = validate_repo()
    if errs:
        for e in errs:
            print(f"[FAIL] {e}", file=sys.stderr)
        return 1
    print("[OK] humanizer skill validation passed (frontmatter, P1-P32, 7 weak signals, cross-refs, paths, leaks, 【降调】 parity).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
