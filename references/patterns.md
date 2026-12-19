# 32 项 AI 写作模式完整手册（中英双语）

本清单整合自 `blader/humanizer` v5.0.0、`op7418/Humanizer-zh`（2026-09-23 31 项中文重写版）与 `MrGeDiao/shuorenhua` v3.0.0 实测回归。它用于辅助发现空泛、重复或机械的表达，**不是词语黑名单，也不能用来判断文本是否由 AI 生成**。

除非该条另有例外说明，标有 `【弱单独信号】` 的条目单次出现不构成修改理由，须结合上下文和其他问题综合判断。

**范围约束优先级**：本手册中所有涉及删整句、并句或重排的动作，在 `bounded` / `in-place` 模式下均服从 `SKILL.md` §2（不直接从正文删整句或跨句合并）。

---

## A. 铺垫代替陈述（Staging Instead of Stating）

### P1. 假对比（不是 X，而是 Y / Not X, but Y）
- **识别**：用无人持有的反面立场做跳板抬高语气（“这不仅是……更是……”、“重要的不是……而是……”、“It's not just X, it's Y”、“less X, more Y”、“rather than simply”、断句式的“no guessing”或前句否定后句拔高）。
- **处理**：删去空洞的否定半句，直接陈述真实内容；若后半句同样无实质信息，整句一并删去。
- **改前**：这不仅是一个导出按钮，更是通往高效工作的全新入口。它可以导出 CSV。
- **改后**：这个按钮可以导出 CSV。
- **保留**：两部分各自提供独立信息，或否定半句纠正真实误解、排除真实怀疑原因（“错误发生在保存阶段，而不是上传阶段”、“We didn't lose the backups. We lost the encryption keys.”、“重在服务，不靠低价”）；保留排除事实即可，不必硬留僵硬的“不是因为……而是……”模板（可按语境改写为“报错跟内存无关，是缺了……”等更自然的表达）。

### P2. 单句收尾、空总结与戏剧性碎片（One-line Closers, Empty Verdicts & Dramatic Fragments）
- **识别**：段末复述前文或强行升华的总结句（“这才是真正的价值”、“Overall / Ultimately”空总结、“That is the real win”、“Let that sink in.”、“Read that again.”、“This matters because...”、“That distinction matters.”）；解释前文例子已经说明白的事的句子；刻意拆散计数的两三字装腔碎片句。
- **处理**：删掉空总结后**就此收尾**，绝不再编一句新道理填空；把只用来计数的碎片短句合回自然句子。
- **改前**：The printer jammed. Then it jammed again. And again. All in ten minutes. Overall, it was a frustrating morning that tested everyone's patience.
- **改后**：The printer jammed three times in ten minutes.
- **保留**：短句承载新事实、读者无法自行推导的后果，或作者有意的节奏、反驳与中途转折（“我不同意。现在的数据还不够。”）。

### P3. 伪深度格言（Sayings That Sound Deep）
- **识别**：“归根结底真正重要的是……”、“X 是 Y 的货币/语言/底色”、“At its core”、“what really matters”、“the deeper issue”、“the currency of”、“the architecture of”、“a quiet revolution”。
- **处理**：落回原文具体的事实或判断；比喻含义不清时，不要替作者猜新论点，也不编造原文没有的人称与场景。
- **改前**：Trust is the currency of remote work. At its core, it's about keeping commitments across time zones.
- **改后**：Trust in remote work comes down to keeping commitments across time zones.
- **保留**：被引用或分析的格言，以及确实帮助理解陌生概念的恰当比喻。

### P4. 起跑式铺垫与悬空指代（Staged Run-up & "the part" Stand-ins）
- **识别**：无信息量的预告句（“接下来让我们深入探讨”、“以下是你需要了解的”、“Let's dive in”、“Here's the thing”、“Honestly?”、“I'm thrilled to announce”、“the part worth sharing”）；以及用 `"the part"` 悬空铺垫（`"the hard part is X"`、`"the part nobody tells you about"` 指向未点名的对象）。
- **处理**：删去起跑预告，直接进正题；把悬空指代改成具体主语。
- **改前**：Here's what you need to know. Sharing a build folder saves space. The part nobody tells you about? One checkout can run another checkout's code.
- **改后**：Sharing a build folder saves space, but one checkout can run another checkout's code.
- **保留**：真实比较（`"the slowest step"`）、整体中的字面部分（`"the top part of the valve"`）、必要风险警告，以及自然口语中的“说实话，我还没想好” / `"Look"`。

### P5. 与假想敌辩论与假想免责叠甲（Arguing with No One & Phantom Disclaimers）
- **识别**：无具体对象的自我辩护、稻草人铺垫或替没人提出的极端指责叠甲（“不要误会，我并不是说……”、“当然，这绝不是说微服务一无是处……”、“或许有人会认为……”、“Don't get me wrong”、“Some might say”、“A tempting approach would be”）。
- **处理**：**删前先查：删掉后读者会不会误读前文的数字或论断**；确认不会误读再删去虚拟对手与空叠甲，直接写主张、边界或取舍。
- **改前**：不要误会，我并不是在制造焦虑。我想说的是，删除前需要确认备份是否存在。
- **改后**：删除前需要确认备份是否存在。
- **保留**：读者确实面临的权衡、真实反对意见、技术限制与防止误读数字的澄清（“重启服务会断开所有活跃会话，所以我们原地轮换 token”、“退款申请少了一半。这不代表质量更好了，退货入口也换了位置。”）。

---

## B. 公式化节奏（Rhythm by Rule）

### P6. 强凑三段式与段落套路（Forced Triads & Paragraph Formulas）
- **识别**：为了凑齐三个并列项塞入同义空词；或相邻多段机械套用同一模板（如每段固定“例子 + 想象的好处 + 教训”）。
- **处理**：逐项核对是否各自提供独立信息，删去凑数项；打破重复段落套路。打破空洞对称时，**不要把具体名词换成外延更宽或更窄的近义词**。
- **改前**：这次更新带来了创新、突破和全新的可能。它新增导出、搜索和批量重命名。
- **改后**：这次更新新增导出、搜索和批量重命名。
- **保留**：真实的三项独立功能、约束或事实（保留原顺序与主次，不要为了避开三项而硬删或硬凑第四项）。

### P7. 句式开头复读（Repeated Sentence Openings）
- **识别**：连续多句机械重复同一主语或动作序列，或整段反复走同一种起承转合模板。
- **处理**：自然合并或调整句首结构，保留各项动作与时间关系。
- **改前**：She checked the address. She checked the number on the door. She knocked.
- **改后**：She checked the address and the number on the door, then knocked.
- **保留**：有意的排比与修辞节奏（“我看过记录。我问过当事人。我仍然不能确定。” / `"She came. She saw. She conquered."`）。

### P8. 万能破折号连接（Dashes as the Universal Connector）`【弱单独信号】`
- **识别**：高频使用破折号（`——` / `—` / `--`）替代逗号、句号、冒号或连词，甚至一句连插多个破折号。判断密度时按“插入处”算，中文成对 `——插入——` 计为一处。
- **处理**：改为逗号、句号、冒号或明确连词，让逻辑关系直接落地。
- **改前**：The policy — announced overnight — affects thousands of workers — and it takes effect today.
- **改后**：The policy, announced overnight, takes effect today and affects thousands of workers.
- **保留**：有意的停顿或转折（“我们只改了标题——正文和附件都没动” / `"I was going to say yes — then I saw the deposit."`）、作者样本习惯、直接引文，以及代码、命令、路径、URL、数值范围与固定记号（`20–25 °C`、`7–2`、`pp. 12–18`）。

### P9. 限定词堆叠（Stacked Qualifiers）`【弱单独信号】`
- **识别**：同一层级叠放多个表不确定或缓和的词（“也许可能会”、“某种程度上似乎”、“could potentially arguably”）。
- **处理**：只留一层准确匹配原文证据强度的限定词。
- **改前**：在缓存开启的情况下，这项调整也许可能会减少读取时间，目前尚未验证。
- **改后**：缓存开启时，这项调整可能减少读取时间，目前尚未验证。
- **保留**：真实的证据强度、适用前提、安全/法律提示、误差范围与精确的普通限定词（`perhaps`、`tends to`）。

### P10. 生造复合词与多余连字符（Forced Compounds & Hyphens）`【弱单独信号】`
- **识别**：中文硬造名词串标签（“文稿-校对-发布一体化机制”）；英文在系动词后乱加连字符（`the process is well-documented`）。
- **处理**：中文拆回自然动作（“在同一个页面完成写稿、校对和发布”）；英文遵循作者或出版物的体裁规范（`the process is well documented`）。
- **保留**：固定专业术语（“端到端加密”、“数据驱动测试”）、词典固有连字符复合词与前置定语必要的连字符（`a well-documented process`）。

### P11. 不必要的被动与缺主语（Passive Voice & Missing Subjects）`【弱单独信号】`
- **识别**：施事者明确、却用被动语态回避责任或制造官僚腔（尤其在道歉、退款、失误说明中）。
- **处理**：改为主动句并补回原文已明确的施事者。
- **改前**：An error was made on our end and you were charged twice. A refund was issued today.
- **改后**：We made an error and charged you twice. We refunded the extra charge today.
- **保留**：施事者未知、不重要、紧凑界面标签（`"No configuration needed"`）或体裁要求客观时（“样本已被污染，原因尚未确认”），**绝不凭空编造**“系统”“团队”“研究人员”当主语。

---

## C. 拔高与借权威（Inflation and Borrowed Authority）

### P12. 空泛 AI 高频词（Overused AI Words）`【弱单独信号】`
- **排查线索**：
  - 中文：赋能、抓手、闭环、沉淀、打通、生态、维度、全方位、至关重要、深入探讨、无缝衔接、底层逻辑、深度融合。
  - 英文：`additionally`, `crucial`, `delve`, `enduring`, `intricate`, `landscape`（抽象义）, `meaningful`, `pivotal`, `quietly`, `robust`, `showcase`, `tapestry`, `testament`, `underscore`。
- **处理**：仅在成片空泛、重复或失准时替换为贴合上下文的具体词；**绝不按黑名单机械替换**。真实技术/业务术语与字面义（“闭环控制”、`turned the key quietly`）保留。

### P13. 意义拔高与虚构反响（Inflated Significance & Generic Reactions）
- **识别**：“标志着……新时代”、“具有里程碑意义”、“marks a pivotal moment”、“changes how teams think about work”；或套路化的“挑战/奖项/未来展望”小节；或用虚构的“周二下午某位同事的感受”来烘托效果。
- **处理**：删去拔高评价和虚构反响，直接停在具体结果上。
- **改前**：Exporting a 2 GB file used to take 14 minutes. Now it takes 11. That's the kind of improvement that changes how teams think about work. You feel it on a Tuesday afternoon when someone's waiting for a file.
- **改后**：Exporting a 2 GB file now takes 11 minutes, down from 14.
- **保留**：真实奖项、计划、结果、作者明确判断，以及作者亲述的具体经历（`"On Tuesday I used those three minutes to ring my dad back. He was still at the post office."`）。

### P14. 模糊关联（Vague Association）
- **识别**：用含糊的关系词掩盖具体角色或动作（“与……关系密切/有关联”、`associated with`、`connected to`、`linked to`、`involved in`）。
- **处理**：原文已交代具体角色或动作时直接写明；原文未交代时保持原概括度，**不猜测职位或关系**。
- **改前**：I was involved in the family bakery from the age of ten, with responsibility for folding boxes. / 他与该乐团关系密切，具体负责票务。
- **改后**：From age ten, I folded boxes in the family bakery. / 他负责该乐团的票务。
- **保留**：原文未交代具体角色的客观陈述（“他与该乐团有关联，具体角色尚不清楚”），以及统计/研究中的“相关性”结论（不可改成因果）。

### P15. 句尾浅层分词与“彰显了”尾巴（Shallow -ing Phrases & “彰显了” Tails）
- **识别**：句尾挂一段没有新信息的抽象赞美（“彰显了/体现了……不懈追求”、“为……奠定了坚实基础”、`highlighting / underscoring / showcasing / symbolizing / reflecting its commitment to...`）。
- **处理**：直接删去尾巴；若后半句交代了真实后果，改写成直接服务读者的句子。
- **改前**：页面提供全文搜索，彰显了团队对用户体验的不懈追求。
- **改后**：页面提供全文搜索。
- **保留**：交代真实原因、目的或具体结果的后半句（“页面提供全文搜索，方便读者按术语定位原文”），并区分“读者/观众的解读”与“创作者的意图”。

### P16. 宣传册腔调（Sales Language）
- **识别**：旅游/软文宣传册式的空泛形容词套话（“堪称……梦想天堂”、“breathtaking”、“nestled in the heart of”、“must-visit”）。
- **处理**：默认改稿下，仅将上述旅游/软文宣传册套话替换为原文已提供的客观特征；没有参数时不造参数。保留作者的主观评价为评价，不要改写成实测结论。**产品/商业推介中的真实热情、具体优惠条款与有效行动号召（CTA）默认保留（即便开启“写平实 / 去营销味”，也只清理空泛吹捧，不删真实优惠条件与可行动项）；产品自身的纯程度夸饰（如“全新”“极致”“完美融合”）与无对象/条件/承诺的空营销口号同样默认保留，仅在用户明确开启“写平实 / 去营销味”模式时才降调或删除**（保留项见 `SKILL.md` §2；报道中转述他方宣传语则保留归属、不代为降调）。

### P17. 空洞借权威（Borrowed Authority）
- **处理**：区分合理的履历/信用背书与空洞借威（如用“研究表明/专家认为”或仅罗列一串媒体名代替具体论据与报道内容）。原文已有实名信源或实测数据时，直接用实测数据替代泛称（`Experts say our invoice is confusing. When we asked ten people to read it, seven missed the due date.` → `We asked ten people to read our invoice. Seven missed the due date.`）。若原文只有无出处的“研究表明/专家认为”且带有实质论断，**既不编造机构名，也不删掉归因把观点变成既定事实**；保留归因边界，必要时在正文外提示补充来源。若整句既无出处又无任何实质论断（如 `Experts agree that good design matters.`），按空话处理（默认改稿与 `audit-only` 下均按空话直接删；受 `bounded` / `in-place` 范围限制时按 `SKILL.md` §2 处理）。个人简介中的真实发表媒体与订阅数（如 `Financial Times`, `80,000 subscribers`）保留。

### P18. 回避简单系动词与同一对象连换大词（Avoiding is/are/has & Synonym Drift）
- **识别**：把简单的“是/有”硬拉长成“作为……而存在”、“坐拥/设有/具备……”、“serves as / stands as / boasts / features”；或在同一段里把同一个模块无故连换“检索组件→知识底座→认知引擎”几个大词。
- **处理**：改回平实的“是/有”或 `is / has`，并把同一对象统一回最清楚的原称呼。
- **改前**：该工具作为本地索引引擎而存在，坐拥全文搜索能力。这个知识底座支持增量更新。
- **改后**：这个工具是本地索引引擎，支持全文搜索和增量更新。
- **保留**：数量、比较与范围限定（“超过”≠“等于”，“可以提供”≠“已提供”）、表达临时角色/服务的动词（如 `serves as the fallback host`），以及作者刻意区分的不同概念名。

---

## D. 公式化排版（Formatting by Rule）

### P19. 装饰性粗体与伪清单标签（Bold as Decoration & Pseudo-Lists）
- **识别**：每个条目机械加粗普通名词，或出现“**搜索**：搜索现在支持按发票号查询”这类复读标签，或把连贯经过硬拆成“- **核心痛点维度**：…… - **治理闭环落地**：……”。
- **处理**：去掉机械加粗与空洞标签，并避免顺手删掉括号补充、对比信息或原有列表项；把连贯叙述或只剩一两句的复读标签列表并回自然段落。
- **保留**：新手需要的术语定义、操作步骤、API 参数表、独立原则、关键警告，以及长文中真正帮助跳读和对比选项的视觉锚点。

### P20. 装饰性/卖关子标题与多余 Emoji（Decorative Headings）
- **识别**：每个标题前机械堆砌 🚀、💡、✨ 等装饰性 Emoji，无意义水平分隔线、重复标题，以及哗众取宠/卖关子式标题（headings written for effect，如 `All Six Options, On One Screen`）。
- **处理**：清理装饰性 Emoji；将哗众取宠/卖关子式标题改回直白说明本节内容的标题（如 `All Six Options, On One Screen` → `How the six options compare`）；英文标题优先 Sentence case（除非出版规范要求 Title Case）。编辑本地文件或带目录锚点的 Markdown 文档时，默认保留原标题文字、大小写、层级、数量与标题内的 Emoji，避免破坏锚点；若用户要求改标题或重排章节，同步核查站内链接。
- **保留**：传达真实状态或禁忌/警告的符号（如状态表与操作清单里的 ✅/⚠️/❌/✗；清理装饰性符号时绝不得丢失否定或禁忌语义）、流程箭头，以及契合作者声音的零星表情。

### P21. 标点与引号规范（Quotation Marks & Punctuation）`【弱单独信号】`
- **处理**：
  - **中文正文**：简体全角标点与中文弯引号（`“”`）直接统一（不按弱单独信号放行）；**原文已统一使用 `「」`（含繁体或简体技术专栏）或用户指定 `「」` 时直接沿用 `「」`**；报道、访谈与技术文档仅要求去 AI 味且原本标点已统一时，不顺手为改引号做全篇校对。
  - **英文正文**：弯引号与直引号（Curly vs. Straight quotation marks）混用属弱单独信号，按原稿或目标出版格式保持一致，不在纯文本/直引号环境中机械强转弯引号。
  - **严格保护**：代码、JSON、命令行与直接引文严格保留原分隔符与原有引号。

---

## E. 聊天与草稿残留（Leftovers from Chat and Draft）

### P22. 客服腔与对话外壳（Chatbot Residue）
- **识别**：独立正文首尾残留的“好问题！”、“当然可以，以下是……”、“希望这对您有帮助！”、“Great question!”、“You're absolutely right”、“Want me to go deeper?”。
- **处理**：全部删除。
- **保留**：邮件、书信、工作沟通中真实的礼貌寒暄、致谢与具体请求；消息里自然的 `"let me know by noon"` / “有事告诉我”保留。

### P23. 知识边界免责与猜测填充（Disclaimers & Speculative Filler）
- **识别**：正文中多余的“可用信息比较有限”或模型知识截止期说明；以及资料缺失时顺手补上的心理猜测（“这表明她偏爱低调”）。
- **处理**：资料缺失直接写“现有材料没有记载”（若缺口与主题无关可直接省略），删掉猜测填充。保留界定时效的“截至某日”，以及作者本人的明确推测标记（“我猜可能是九十年代，但没有证据”）。

### P24. 首句复读标题（Heading Repeated in First Sentence）
- **识别**：小标题下第一句只是把标题换几个词重说一遍（如标题 `## Uptime` 下写 `Uptime is critical.`，或标题“导出限制”下写“本节介绍导出限制。”）。
- **处理**：删去复读句，直接进入实质内容。保留紧接标题的条件、定义与数据。

### P25. 编辑过程与版面/文档自指（Meta-narration & Layout Self-reference）`【弱单独信号】`
- **识别**：正文中残留的写作过程自白（“这一段是刚补充的说明”、“The table below was compiled from...”、“was added to replace...”），以及文档对自身版面或组织结构的冗余自指（如“下表从三个维度展示了……”、对显而易见的排版布局多作解说）。
- **处理**：独立残留的写作过程自白按草稿残留直接清理；冗余版面自指属弱单独信号，结合上下文判断是否删除。保留方法复现所需说明、读者无法自行推断的表格约定（如“空白表示未公开定价，0 表示免费”），以及变更日志、迁移指南或设计决策中的前后差异。

---

## F. 中文专项与沟通回复检查

### P26. 中文：层叠的“的”字长定语
- **改前**：这是一个十亿参数的开源小模型的微调的完整方案。
- **改后**：这是一套完整的微调方案，适用于一个十亿参数的开源小模型。
- **保留**：自然短句中的多个“的”（“我的同事看过你的稿子”）；**切勿顺手删掉决定施受或归属关系的“的”**。

### P27. 中文：冗长的“进行+动词”
- **改前**：我们正在对系统进行全面测试，并计划在周五进行配置调整。
- **改后**：我们正在全面测试系统，并计划在周五调整配置。
- **保留**：“正在/计划/已完成”等时态与状态（“正在测试”≠“测试了”，“优化”≠只表示操作过的“调了”）；正式公文或技术文档中单处自然的“进行”不必强删（仅清理成串堆叠或可直换动宾的冗长用法）。

### P28. 中文：被字句堆叠
- **改前**：该问题被社区多次报告，被认为可能与内存泄漏有关，但原因尚未确认。
- **改后**：社区多次报告这个问题。它被认为可能与内存泄漏有关，但原因尚未确认。
- **保留**：施事者未知或表达不确定归因的被动句；绝不把“被认为有关”改成“导致”，也不要默认报告者就是提出原因判断的人。

### P29. 中文：空泛四字词排比
- **改前**：该方案稳定可靠、快速响应、易于维护。
- **改后**：这套方案稳定可靠、响应快，也方便维护。
- **保留**：承载独立信息的四字约束（“数量不变、顺序不变、权限不变”）；不把汉语四字节奏本身当错误，不凭空补指标，也不把具体名词换成外延更宽或更窄的近义词。

### P30. 中文：“随着……的发展”万能背景
- **改前**：在技术不断发展的时代背景下，本文讨论文稿校对。
- **改后**：本文讨论文稿校对。
- **保留**：包含真实趋势、时间背景或因果的背景（“随着文件数量增加，检索时间也在增长”）。

### P31. 中文：套话祝愿收尾
- **改前**：总而言之，让我们拭目以待，期待更多可能。团队计划在周五继续测试。
- **改后**：团队计划在周五继续测试。
- **保留**：有实质内容的总结、真实情绪与行动计划（“综上，两种方案都无法满足离线要求，暂不采用”）。

### P32. 沟通回复（中英通用）：向读者重复已知背景（Re-explaining What the Reader Knows）
- **识别**：邮件回复、评审意见或工作消息中，先复述对方刚发来的条件或双方早已达成的共识，最后才给结论。
- **处理**：结合上下文，先直接给决定或答案，再附对方需要的证据、可能改变判断的关键事实与下一步；删掉已知背景复述。若受众不明确、包含新手或面向独立文章读者，保留必要上下文与解释；运维步骤或 FAQ 的执行前条件与安全警告必须留在操作前，不得为“先给答案”挪到后面。
- **中文改前**：如你所知，我们之前约定了接口 P99 必须控制在 400 ms 以内。压测结果已经出来了，41,228 次请求里有 99.4% 在 400 ms 内完成。所以我们今天可以上线。
- **中文改后**：今天可以上线。41,228 次压测请求中，99.4% 在 400 ms 内完成，达到既定的接口 P99 目标。
- **英文改前**：As you know, we agreed that we need 99% of requests under 400 ms. The results are in. Across 41,228 requests, 99.4% finished under 400 ms. So yes, we can ship today.
- **英文改后**：Yes, we can ship today. Across 41,228 requests, 99.4% finished under 400 ms, beating our 99% target.
