<div align="center">

# Humanizer

**中英文去 AI 味、自然化润色、按材料起草与分组修订 Agent Skill**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Language](https://img.shields.io/badge/Language-中文%20%2F%20English-2ea44f.svg)](README.md)
[![Checkpoints](https://img.shields.io/badge/Checkpoints-P1--P32-orange.svg)](references/patterns.md)
[![Format](https://img.shields.io/badge/Format-Agent%20Skill-555555.svg)](SKILL.md)

**简体中文** · [English](README.en.md)

</div>

Humanizer 是一个面向 AI Coding / Writing Agent 的写作编辑技能，整合了 [blader/humanizer](https://github.com/blader/humanizer)（`v5.0.0`）、[op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh)（`2026-09-23`）与 [MrGeDiao/shuorenhua](https://github.com/MrGeDiao/shuorenhua)（`v3.0.0`）三个 MIT 开源项目的规则体系与实测边界。

它用来清理文章、报告、技术文档、邮件、评论、访谈与代码说明中的 AI 模板腔、空话铺垫、假对比、强凑三段式与生硬翻译腔，并支持根据零散笔记、会议纪要或 `git diff` 直接起草平实初稿。

> **定位说明**：本技能的目标是让文字回到作者本人写给目标读者的表达方式——**不判断文本是否由 AI 生成，不以规避或通过 AI 检测器为目的，也不输出“AI 味评分”。**

## 目录

- [核心设计原则](#核心设计原则)
- [五种工作模式](#五种工作模式)
- [32 项检查点（P1–P32）](#32-项检查点p1p32)
- [效果示例](#效果示例)
- [安装与使用](#安装与使用)
- [项目写作偏好（`.shuorenhua.md`）](#项目写作偏好shuorenhuamd)
- [目录结构与校验](#目录结构与校验)
- [致谢与开源协议](#致谢与开源协议)

## 核心设计原则

改稿时最常见的问题是“为了顺口把原意改偏”，或“清掉旧套话后又塞进新的 AI 味短句”。Humanizer 通过四条硬规则约束编辑边界：

1. **约束优先级明确**：`硬约束（事实 / 引文 / 代码 / 安全） > 本次用户明确指令 > 本次写作样本 > .shuorenhua.md > 32 项检查点（P1–P32）`。模式命中只是排查线索，绝不能推翻事实与边界。
2. **默认零编造**：不补充原文未提供的数字、日期、人名、来源或个人经历；严格保留否定范围、条件、时态、完成状态与作者判断力度。原文笼统时不替作者猜细节。
3. **保护代码与非散文结构**：代码/配置/日志/命令围栏（含 ```` ``` ````、````` ```` ````` 与 `~~~`）、行内代码、路径、URL、YAML frontmatter、表格数据、有序步骤、显式 ID、直接引文以及本地或带目录锚点的 Markdown 标题文字、大小写、层级、标题内 Emoji 与锚点默认原样保留。
4. **防“越改越像 AI”**：交稿前执行默读反查与双向语义与事实核对，专门拦截刻意拆碎短句、硬塞口头禅（“说白了”“老实说”）、新编道理填空与虚构反响。

## 五种工作模式

直接用自然语言说明需求即可触发对应模式，无需记忆命令：

| 模式 | 典型说法 | 行为与交付 |
| :--- | :--- | :--- |
| **默认改稿** | 去 AI 味、说人话、humanize、润色、改狠一点 | 局部有问题只动局部；长文按节逐段处理，不跨节合并、不压成摘要；直接输出最终稿，原文无问题则原样返回。 |
| **只标问题** | 只标问题，不改写 / 只审稿 | 先通读全文，指出表达累赘、缺数据、缺来源、前后矛盾、逻辑跳跃或有争议结论，给出修改方向，不输出改写全文、不改文件。 |
| **按材料起草** | 根据要点 / 笔记 / 纪要 / `git diff` 写初稿 | 材料多厚写多长，零脑补；只报告观察到的事实，缺必填项或材料冲突时标 `[待补：具体项]`（英文稿用 `[TBD: ...]` 或 `[TBD]`）。 |
| **写平实 / 去营销味** | 别吹、写平实点、去掉营销味 | 仅明确要求时开启。将纯程度夸饰降调，删空口号；保留可核查声明、排名、保证、效果幅度、数字、有事实支撑的程度及作者论证判断与批评。 |
| **分组修订清单** | 修订稿、修订清单、批注格式、黑话都换大白话 | 首行判黑话/AI 模板程度，次行列 `不动：` 保护词；改动按**需你拍板（`【猜的】`）**与**已稳妥处理（`【等义】/【删除】/【校对】`，叠加写平实时含 `【降调】`）**双组置顶输出（仅看清单时改用**稳妥建议**且不附全文），支持按编号逐条撤销。 |

**范围、力度、来源策略与写盘控制**：
- **范围与力度参数**：支持通过自然语言或旧参数限制范围——`structural`（自由删并重排）、`bounded`（不删句、不并句）、`in-place`（只在原句内改、保留句数）；同时兼容力度参数 `minimal` / `standard` / `aggressive`（仅调整力度，不改变范围）。
- **无来源论断策略**：默认连同归属一起保留，必要时文外提示缺来源；同时兼容 `rewrite-safe`（整条删去无源论断）、`audit-only`（保留论断并指出缺口，正文其余部分照改）、`rewrite-with-placeholder`（标 `[待补：来源]`，英文稿用 `[TBD: source]`，不编出处）。
- **本地文件写盘门禁**：仅当动词明确要求落盘（如“直接改 / 清理 / 写回 `<文件>`”）才修改磁盘并在写回后回读核对；仅要求“出修订清单 / 给建议 / 审阅”默认不动磁盘。

## 32 项检查点（P1–P32）

检查点统一编号为 `P1`–`P32`，按六大类组织，与文档章节号 `§1`–`§6` 严格隔离。标有 `弱单独信号` 的条目单次出现不构成修改理由，须结合上下文判断。

| 分类 | 编号范围 | 重点排查内容 |
| :--- | :--- | :--- |
| **A. 铺垫代替陈述**（优先查） | `P1`–`P5` | 假对比（不是 X 而是 Y）、单句空总结与装腔碎片、伪深度格言、起跑式铺垫与悬空指代、与假想敌辩论与假想免责叠甲 |
| **B. 公式化节奏** | `P6`–`P11` | 强凑三段式与段落套路、句式开头复读、万能破折号连接、限定词堆叠、生造复合词、不必要的被动与缺主语 |
| **C. 拔高与借权威** | `P12`–`P18` | 空泛 AI 高频词、意义拔高与虚构反响、模糊关联、句尾浅层分词与“彰显了”尾巴、宣传册腔调、空洞借权威、回避简单系动词与连换大词 |
| **D. 公式化排版** | `P19`–`P21` | 装饰性粗体与伪清单标签、装饰性/卖关子标题与多余 Emoji、中英文标点与引号规范（自动沿用繁体 `「」` 与英文原有引号风格） |
| **E. 聊天与草稿残留** | `P22`–`P25` | 客服腔与对话外壳、知识边界免责与猜测填充、首句复读标题、编辑过程与版面自指 |
| **F. 中文专项与沟通回复** | `P26`–`P32` | 层叠“的”字长定语、冗长“进行+动词”、被字句堆叠、空泛四字词排比、“随着……的发展”万能背景、套话祝愿收尾、向读者重复已知背景（中英通用） |

<details>
<summary>展开查看 P1–P32 完整清单（详细规则与保留边界见 <code>references/patterns.md</code>）</summary>

- **A. 铺垫代替陈述**：`P1` 假对比｜`P2` 单句收尾、空总结与戏剧性碎片｜`P3` 伪深度格言｜`P4` 起跑式铺垫与悬空指代｜`P5` 与假想敌辩论与假想免责叠甲
- **B. 公式化节奏**：`P6` 强凑三段式与段落套路｜`P7` 句式开头复读｜`P8` 万能破折号连接（弱单独信号）｜`P9` 限定词堆叠（弱单独信号）｜`P10` 生造复合词与多余连字符（弱单独信号）｜`P11` 不必要的被动与缺主语（弱单独信号）
- **C. 拔高与借权威**：`P12` 空泛 AI 高频词（弱单独信号）｜`P13` 意义拔高与虚构反响｜`P14` 模糊关联｜`P15` 句尾浅层分词与“彰显了”尾巴｜`P16` 宣传册腔调｜`P17` 空洞借权威｜`P18` 回避简单系动词与同一对象连换大词
- **D. 公式化排版**：`P19` 装饰性粗体与伪清单标签｜`P20` 装饰性/卖关子标题与多余 Emoji｜`P21` 标点与引号规范（弱单独信号）
- **E. 聊天与草稿残留**：`P22` 客服腔与对话外壳｜`P23` 知识边界免责与猜测填充｜`P24` 首句复读标题｜`P25` 编辑过程与版面/文档自指（弱单独信号）
- **F. 中文专项与沟通回复**：`P26` 层叠“的”字长定语｜`P27` 冗长“进行+动词”｜`P28` 被字句堆叠｜`P29` 空泛四字词排比｜`P30` “随着……的发展”万能背景｜`P31` 套话祝愿收尾｜`P32` 向读者重复已知背景（中英通用）

</details>

## 效果示例

### 中文技术复盘（去叠甲、假对比与伪标签，保留故障排除与适用边界）

**改前**
> 当然，这绝不是说微服务架构一文不值，这点想必不用再反复解释。但回到我们的账单库，这次调整不是一次简单的配置微调，而是一场围绕查询效率的深度突围：
> - **核心卡点维度**：高峰期慢查询把主库连接池打满，报错不是因为内存不足，而是缺了 `(tenant_id, created_at)` 联合索引。
> - **落地治理闭环**：补上该联合索引后，该账单库的 P99 延迟从 420ms 降到了 35ms。
> 本方案仅适用于单表 8,000 万行以内、峰值写入低于 4,000 TPS 的实例；跨区多活仍需走分片路由。这次优化为系统未来的无限可能奠定了坚实的基础。

**改后**
> 这次调整主要解决账单库的查询效率问题。高峰期慢查询把主库连接池打满，报错跟内存无关，是缺了 `(tenant_id, created_at)` 联合索引。补上索引后，账单库的 P99 延迟从 420ms 降到了 35ms。这套做法只适用于单表 8,000 万行以内、峰值写入低于 4,000 TPS 的实例，跨区多活还是得走分片路由。

### 英文故障说明（先给结论 + 客观换算 + 主动担责）

**改前**
> As you know, our SLA requires 99.9% monthly uptime. An error was made during Tuesday's deploy, and the checkout endpoint experienced 18 minutes of downtime. Overall, we remain deeply committed to reliability and are taking steps to ensure this doesn't happen again.

**改后**
> During Tuesday's deploy, checkout was offline for 18 minutes due to an error on our end. Our 99.9% SLA allows about 43 minutes of downtime in a 30-day month. That was our mistake, and we're putting steps in place to prevent a repeat.

<details>
<summary>展开查看分组修订清单与交互式撤销示例</summary>

分组修订清单同时兼容中英文交互口令（如 `undo 1, 2`、`keep safe edits only`、`accept all`）。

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

回复“只留稳妥的”可一键撤回全部“猜的”并定稿；也可回复“撤销 1、2”“猜的只保留第 1 条”“只接受第 1、2 条”“全部撤销”“全收”“再过一遍”。
```

</details>

## 安装与使用

### 克隆安装

将本仓库克隆到你所用 Agent 的技能目录即可（兼容遵循 `SKILL.md` + `references/` 规范的 Claude Code、Codex、Cursor、Gemini 等工具）：

```bash
# Claude Code（全局技能目录）
git clone https://github.com/scsfu/humanizer.git ~/.claude/skills/humanizer

# Codex（全局技能目录）
git clone https://github.com/scsfu/humanizer.git ~/.codex/skills/humanizer

# 或克隆到当前项目内
git clone https://github.com/scsfu/humanizer.git .claude/skills/humanizer
```

### 常用指令

- **常规去 AI 味**：“帮我把这段文字去一下 AI 味：[粘贴文本]”
- **保结构精修**：“去 AI 味，不删句、不并句，保留原来的段落结构：[粘贴文本]”
- **只审不改**：“只标问题不改写，帮我审一下 `docs/guide.md`”
- **按材料起草**：“根据这几条零散笔记写一版更新说明，别脑补：[粘贴要点]”
- **分组修订清单**：“出修订清单，把黑话都换成大白话：[粘贴文本]”（随后可回复 `只留稳妥的`、`撤销 1、3`、`全收` 等指令）
- **去营销味**：“把这段产品介绍写平实点，别吹，保留具体数据和承诺”

## 项目写作偏好（`.shuorenhua.md`）

如果在固定项目或专栏中反复使用，可将仓库内的 [`.shuorenhua.example.md`](.shuorenhua.example.md) 复制到你的项目根目录并重命名为 `.shuorenhua.md`：

- `## 不动`：品牌名、专有术语、角色名与固定指标口径，命中后逐字保护。
- `## 必改`：项目内明确禁用的黑话、旧称呼或固定替代表达。
- `## 语感样本`：2–3 段代表项目真实语气的原文，仅用于匹配句长与口语程度，不会复用样本中的事实或数字。

也可以直接让 Agent 根据当前项目的 `README` / `CHANGELOG` 初始化一份 50 行以内的 `.shuorenhua.md` 草稿。

## 目录结构与校验

采用按需加载设计：日常短文本只读主指令 `SKILL.md`，遇到复杂边界或修订清单模式时再按需读取对应参考手册，节省上下文。

```text
humanizer/
├── SKILL.md                       # 主技能定义：约束优先级、模式路由、四步流程与 P1–P32 速查
├── references/
│   ├── patterns.md                # P1–P32 完整规则、中英改前后示例与保留边界
│   ├── editing-guide.md           # 高风险防误改指南、非正式文本保护、按材料起草与偏好规范
│   ├── revision-mode.md           # 分组修订清单规范、双组置顶模板、本地文件写回与撤销口令
│   └── examples.md                # 7 类场景校准示例（含“保留不动”反例）
├── scripts/
│   └── validate_skill.py          # 零依赖静态校验脚本（检查编号对称、引用、泄漏与 12 类 Markdown 结构）
├── tests/
│   ├── cases.md                   # 52 条双语高风险边界行为回归用例
│   └── fixtures/
│       └── structure.md           # 复合 Markdown 结构保真测试夹具
├── .github/
│   └── workflows/
│       └── validate.yml           # GitHub Actions 自动校验工作流
├── .shuorenhua.example.md         # 项目级写作偏好配置模板
├── README.md                      # 简体中文说明
├── README.en.md                   # 英文说明
└── LICENSE                        # MIT 开源协议
```

### 本地校验与回归检查

修改规则或改写本地 Markdown 文件后，可运行零依赖校验脚本：

```bash
# 校验技能文件完整性、P1–P32 对称性、§ 引用、路径与零平台工具名泄漏
python3 scripts/validate_skill.py

# 运行脚本内置自测（含 12 类受保护 Markdown 结构校验）
python3 scripts/validate_skill.py --self-test

# 对比本地 Markdown 文档编辑前后是否完整保留受保护结构
python3 scripts/validate_skill.py --check-markdown <原文件.md> <改后文件.md>
```

## 致谢与开源协议

本项目的规则体系与实测边界整合自以下三个 MIT 开源项目，感谢原作者的贡献：

- [blader/humanizer](https://github.com/blader/humanizer)（`v5.0.0`, `a7d8ee0`）
- [op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh)（`2026-09-23`, `f4518a8`）
- [MrGeDiao/shuorenhua](https://github.com/MrGeDiao/shuorenhua)（`v3.0.0`, `7e4f6e6`）

本项目基于 [MIT License](LICENSE) 开源。
