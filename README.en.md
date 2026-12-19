<div align="center">

# Humanizer

**Bilingual (Chinese / English) Agent Skill for Removing AI Writing Patterns, Drafting from Raw Notes, and Interactive Revision Lists**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language](https://img.shields.io/badge/Language-中文%20%2F%20English-2ea44f.svg)](README.en.md)
[![Checkpoints](https://img.shields.io/badge/Checkpoints-P1--P32-orange.svg)](references/patterns.md)
[![Format](https://img.shields.io/badge/Format-Agent%20Skill-555555.svg)](SKILL.md)

[简体中文](README.md) · **English**

</div>

Humanizer is an editing and drafting skill for AI coding and writing agents. It consolidates rules and regression boundaries from three MIT-licensed upstream projects: [blader/humanizer](https://github.com/blader/humanizer) (`v5.0.0`), [op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh) (`2026-09-23`), and [MrGeDiao/shuorenhua](https://github.com/MrGeDiao/shuorenhua) (`v3.0.0`).

It removes formulaic AI phrasing, throat-clearing run-ups, false contrasts, forced triads, and stiff translationese across articles, reports, technical docs, emails, reviews, interviews, and code documentation. It also drafts plain first versions from raw notes, meeting minutes, or `git diff` without inventing unstated facts.

> **Scope**: The goal is clear prose that sounds like the author addressing the intended reader. It does **not** detect AI authorship, target AI-detector bypass, or output an "AI score".

## Contents

- [Core Design Principles](#core-design-principles)
- [Five Modes](#five-modes)
- [32 Checkpoints (`P1`–`P32`)](#32-checkpoints-p1p32)
- [Before / After Example](#before--after-example)
- [Installation](#installation)
- [Project Preferences (`.shuorenhua.md`)](#project-preferences-shuorenhuamd)
- [Repository Layout & Validation](#repository-layout--validation)
- [Credits & License](#credits--license)

## Core Design Principles

1. **Strict Priority Order**: `Hard constraints (facts / quotes / code / safety) > Explicit user instruction > Writing samples > .shuorenhua.md > 32 checkpoints (P1–P32)`. Pattern matches are clues, never overrides.
2. **Zero Fabrication by Default**: Never add numbers, dates, names, sources, or anecdotes missing from the input. Preserve negation scope, conditions, tense, completion status, and the author's judgment strength.
3. **Structure & Code Protection**: Code/config/log/command fences (```` ``` ````, ````` ```` `````, and `~~~`), inline code, paths, URLs, YAML frontmatter, table rows, ordered steps, explicit IDs, direct quotes, and local or TOC-anchored Markdown heading text, casing, hierarchy, count, heading Emoji, and anchors stay intact by default.
4. **Anti-Over-Editing Guardrails**: Every edit goes through a read-aloud check and a two-way fact check to prevent common rewriting artifacts—choppy fake-casual fragments, forced filler phrases, newly invented closing morals, or imagined reader reactions.

## Five Modes

| Mode | Trigger Examples | Behavior & Output |
| :--- | :--- | :--- |
| **Default Edit** | humanize / polish / remove AI tone / aggressive cleanup | Edits only affected parts; processes long docs section-by-section without collapsing into a summary; returns clean text unchanged if no issues exist. |
| **Review Only** | review only / annotate without rewriting | Flags vague claims, missing sources, contradictions, logical leaps, disputed conclusions, and wordiness with concrete fix directions—no full rewrite, no file changes. |
| **Draft from Notes** | draft from bullet points / minutes / `git diff` | Scales length strictly to source material; reports only observed facts and marks required missing fields as `[待补：...]` (or `[TBD: ...]` / `[TBD]` in English drafts). |
| **Plain / De-hype** | tone down marketing / write plainly | Opt-in only. Strips empty hype and superlatives while keeping verifiable claims, rankings, guarantees, effect magnitudes, metrics, fact-backed degree, and author arguments/criticism. |
| **Grouped Revision List** | revision list / annotated edits / replace jargon | Classifies jargon/AI-template density, lists protected `不动：` terms, groups edits into **Needs Approval (`【猜的】`)** and **Safe Edits (`【等义】/【删除】/【校对】`, plus `【降调】` when combined with Plain mode)** (uses **Safe Suggestions / `### 稳妥建议`** without appending the full draft when only a revision list is requested), and supports per-item undo. |

**Scope, Intensity, Source Policy & Disk-Write Controls**:
- **Scope & Intensity**: Supports `structural` (free restructuring), `bounded` (no deleting, merging, splitting, or reordering sentences; keep paragraph structure), and `in-place` (edit strictly within existing sentences and keep sentence count), plus legacy intensity flags `minimal` / `standard` / `aggressive` (adjusts intensity without changing scope).
- **Unsourced-Claim Policy**: Keeps attribution intact by default and flags missing sources outside the body when needed; also supports `rewrite-safe` (remove unsourced claims), `audit-only` (keep claims and flag gaps while still editing the rest of the text), and `rewrite-with-placeholder` (insert `[待补：来源]` or `[TBD: source]` in English drafts without fabricating citations).
- **Disk-Write Guard**: Requests stating "don't modify file / list only / suggestions only" never touch disk; otherwise local files are modified on disk (and read back after writing to verify) only when the user's verb explicitly asks to edit or write back the file (e.g., "edit / clean / polish / humanize / write back `<file>`", including "list edits and write back"). Review, suggestion, annotated revision draft, or revision-list requests without an explicit write-back instruction leave files untouched by default.

## 32 Checkpoints (`P1`–`P32`)

Checkpoints use `P1`–`P32` so they never collide with `SKILL.md` sections `§1`–`§6`. Unless an entry notes a specific exception, entries marked as weak standalone signals never trigger edits in isolation.

| Category | Range | Focus |
| :--- | :--- | :--- |
| **A. Staging Instead of Stating** (check first) | `P1`–`P5` | False contrasts ("not just X, but Y"), empty one-line closers & dramatic fragments, faux-deep aphorisms, staged run-ups & `"the part"` stand-ins, arguing with no one & phantom disclaimers |
| **B. Rhythm by Rule** | `P6`–`P11` | Forced triads & paragraph templates, repeated openings, dash overuse, stacked qualifiers, forced compounds, unnecessary passive voice |
| **C. Inflation & Borrowed Authority** | `P12`–`P18` | Overused AI vocabulary, inflated significance & generic reactions, vague association, shallow `-ing` tails, brochure language, vague authority appeals, avoiding `is`/`has` & synonym drift |
| **D. Formatting by Rule** | `P19`–`P21` | Decorative bold & pseudo-lists, decorative headings & emoji clutter, punctuation & quote consistency (preserves consistent `「」` usage and English quote style) |
| **E. Chat & Draft Leftovers** | `P22`–`P25` | Chatbot residue, knowledge-cutoff disclaimers & speculative filler, first sentence repeating the heading, meta-narration & layout self-reference |
| **F. Chinese-Specific & Reply Checks** | `P26`–`P32` | Stacked `的` modifiers, verbose `进行 + verb`, passive stacking, empty four-character idioms, generic "as technology develops" openers, cliché closing wishes, and re-explaining what the reader already knows (bilingual) |

<details>
<summary>Expand full P1–P32 checklist (detailed rules and keep-boundaries in <code>references/patterns.md</code>)</summary>

- **A. Staging Instead of Stating**: `P1` False contrasts｜`P2` One-line closers, empty verdicts & dramatic fragments｜`P3` Faux-deep aphorisms｜`P4` Staged run-ups & `"the part"` stand-ins｜`P5` Arguing with no one & phantom disclaimers
- **B. Rhythm by Rule**: `P6` Forced triads & paragraph templates｜`P7` Repeated sentence openings｜`P8` Dashes as universal connector (weak standalone signal)｜`P9` Stacked qualifiers (weak standalone signal)｜`P10` Forced compounds & stray hyphens (weak standalone signal)｜`P11` Unnecessary passive voice & missing subjects (weak standalone signal)
- **C. Inflation & Borrowed Authority**: `P12` Overused AI words (weak standalone signal)｜`P13` Inflated significance & generic reactions｜`P14` Vague association｜`P15` Shallow `-ing` / “彰显了” tails｜`P16` Sales / brochure language｜`P17` Borrowed authority｜`P18` Avoiding simple `is`/`has` & synonym drift
- **D. Formatting by Rule**: `P19` Decorative bold & pseudo-lists｜`P20` Decorative / clickbait headings & emoji clutter｜`P21` Quotation marks & punctuation consistency (Simplified Chinese curly quotes normalized directly; consistent `「」` preserved) (weak standalone signal)
- **E. Chat & Draft Leftovers**: `P22` Chatbot residue & dialogue wrappers｜`P23` Knowledge-cutoff disclaimers & speculative filler｜`P24` First sentence repeating the heading｜`P25` Meta-narration & layout self-reference (weak standalone signal)
- **F. Chinese-Specific & Reply Checks**: `P26` Stacked `的` attributives｜`P27` Verbose `进行 + verb`｜`P28` Stacked passive `被`｜`P29` Empty four-character idioms｜`P30` Generic "as technology develops" openers｜`P31` Cliché closing wishes｜`P32` Re-explaining what the reader already knows (bilingual)

</details>

## Before / After Example

**Before**
> As you know, our SLA requires 99.9% monthly uptime. An error was made on our end during Tuesday's deploy, and the checkout endpoint experienced 18 minutes of downtime. Overall, we remain deeply committed to reliability and are taking steps to ensure this doesn't happen again.

**After**
> During Tuesday's deploy, the checkout endpoint was offline for 18 minutes due to an error on our end. Our 99.9% SLA allows about 43 minutes of downtime in a 30-day month. That was our mistake, and we're putting steps in place to prevent a repeat.

More bilingual examples (technical postmortems, workplace emails, casual rants, note-to-draft, and keep-unchanged counterexamples) are in [`references/examples.md`](references/examples.md).

<details>
<summary>Expand Grouped Revision List & interactive undo example (Chinese output format)</summary>

The Grouped Revision List uses fixed Chinese section headers (`判断：` / `不动：` / `### 需你拍板` / `### 已稳妥处理` / `### 稳妥建议`) and accepts both Chinese and English undo commands (e.g., `undo 1, 2`, `keep safe edits only`, `accept all`).

```text
判断：黑话/AI 模板较多
不动：翻台率、“先活下来”（引语）

## 改动清单

### 需你拍板（猜的，共 1 处）

1. 【猜的】
原文：把用户心智焊死在平台上
改为：让用户牢牢记住这个平台
理由：“心智”选了“记住”这种读法，也可能指使用习惯

### 已稳妥处理（等义 / 删除 / 校对，共 1 处）

2. 【等义】
原文：打通数据的任督二脉
改为：连通各处的数据
理由：比喻，上下文只能指数据连通

## 修订稿
（仅对话交付修订稿时附全文；改本地文件时省略本节并汇报文件状态与审阅节数，仅看清单时稳妥组改用 ### 稳妥建议 且省略本节）

回复“只留稳妥的”可一键撤回全部“猜的”并定稿；也可回复“撤销 1、2”“猜的只保留第 1 条”“只接受第 1、2 条”“全部撤销”“全收”“再过一遍”。
```

</details>

## Installation

Clone into your agent's skills directory (compatible with Claude Code, Codex, Cursor, Gemini, and other `SKILL.md`-based runtimes):

```bash
# Claude Code (global)
git clone https://github.com/scsfu/humanizer.git ~/.claude/skills/humanizer

# Codex (global)
git clone https://github.com/scsfu/humanizer.git ~/.codex/skills/humanizer

# Project-local
git clone https://github.com/scsfu/humanizer.git .claude/skills/humanizer
```

### Common Prompts

- **Default edit**: `"Humanize this draft: [paste text]"`
- **Keep structure**: `"Remove AI tone without deleting or merging sentences (bounded): [paste text]"`
- **Review only**: `"Review only without rewriting: docs/guide.md"`
- **Draft from notes**: `"Draft release notes from these bullet points without inventing facts: [paste notes]"`
- **Grouped revision list**: `"Give me a grouped revision list and replace jargon: [paste text]"` (then reply with per-item undo/keep commands in Chinese—`只留稳妥的`, `撤销 1`, `全收`—or natural English equivalents like `"keep safe edits only"`, `"undo 1"`, or `"accept all"`)
- **Plain / De-hype**: `"Tone down the marketing hype while keeping numbers, rankings, and guarantees: [paste text]"`

## Project Preferences (`.shuorenhua.md`)

Copy [`.shuorenhua.example.md`](.shuorenhua.example.md) to `.shuorenhua.md` in your project root (keep the three Chinese section headings verbatim so the skill matches them reliably; entries underneath can be in English or Chinese):
- `## 不动` (*Keep Verbatim*) — brand names, domain terms, and metric definitions preserved word-for-word.
- `## 必改` (*Always Replace*) — project-banned buzzwords or fixed replacements.
- `## 语感样本` (*Voice Samples*) — 2–3 short passages representing your tone (used strictly for rhythm and register, never for facts).

You can also ask the agent to initialize a `<= 50`-line `.shuorenhua.md` draft directly from your project's `README` / `CHANGELOG`.

## Repository Layout & Validation

Built for progressive on-demand loading: short routine edits read only `SKILL.md`, while edge cases and Grouped Revision List sessions load the matching files under `references/` only when needed.

```text
humanizer/
├── SKILL.md                       # Core skill instructions, priority rules, mode routing, P1–P32 index
├── references/
│   ├── patterns.md                # Full P1–P32 reference with bilingual examples and keep-boundaries
│   ├── editing-guide.md           # Edge-case guardrails, informal voice protection, drafting rules
│   ├── revision-mode.md           # Grouped revision list format, disk-write protocol, undo commands
│   └── examples.md                # 7 calibrated editing scenarios and counterexamples
├── scripts/
│   └── validate_skill.py          # Zero-dependency validator (P1–P32 parity, refs, leaks, 12 Markdown guards)
├── tests/
│   ├── cases.md                   # 60 behavioral regression cases (Chinese spec, bilingual inputs)
│   └── fixtures/
│       └── structure.md           # Multi-element Markdown preservation fixture
├── .github/
│   └── workflows/
│       └── validate.yml           # GitHub Actions CI workflow
├── .shuorenhua.example.md         # Project preference template
├── README.md                      # Simplified Chinese README
├── README.en.md                   # English README
└── LICENSE                        # MIT License
```

### Local Validation & Regression Checks

Run the zero-dependency validator after editing skill files or before pushing:

```bash
# Validate skill structure, P1–P32 parity, cross-references, paths, and zero runtime tool leaks
python3 scripts/validate_skill.py

# Run built-in self-tests (including all 12 protected Markdown structure checks)
python3 scripts/validate_skill.py --self-test

# Verify protected Markdown elements are preserved before/after editing a local file
python3 scripts/validate_skill.py --check-markdown <before.md> <after.md>
```

## Credits & License

Consolidated from three MIT-licensed upstream repositories:
- [blader/humanizer](https://github.com/blader/humanizer) (`v5.0.0`, `a7d8ee0`)
- [op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh) (`2026-09-23`, `f4518a8`)
- [MrGeDiao/shuorenhua](https://github.com/MrGeDiao/shuorenhua) (`v3.0.0`, `7e4f6e6`)

Licensed under the [MIT License](LICENSE).
