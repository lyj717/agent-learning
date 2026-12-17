# Day74 面试八股｜RAG 项目 v1：语义切块、题集与基线矩阵（2026-12-17）

> 用法：先只看「一、题目速览」，每题口述 60 秒；再对照「二、参考答案」。
> 答案对着 `projects/notes_rag/chunking.py`、`baseline.py`、`evaluation.py` 与
> `baselines/baseline_<chunk>_<scope>.json` 讲，被追问时指函数、字段或报告文件。
> 本组对应通用题库 [agent面试八股文.md](../../../../docs/agent面试八股文.md) 的 Q20（切分策略）、
> Q19（RAG 链路）、Q34（常用指标）、Q63（手写 RRF 融合）、Q25（检索不到怎么办）、
> Q23（表述差异大）、Q32（评测）的项目版。
> 设计依据：[day74_题目说明.md](day74_题目说明.md)、[day74_记录.md](day74_记录.md)。

## 一、题目速览

| # | 问题 | 考什么 |
|---|---|---|
| 1 | 为什么把 RAG 单拆成独立项目，先跑四组基线？ | 项目边界与可复现实验 |
| 2 | `chunk_heading` 怎么决定块边界和标题路径？围栏为什么要在扫描循环里维护？ | 切块实现细节 |
| 3 | 为什么题集要 dev/holdout 分开、留出出完即冻结？Day74 的入口怎么防止偷看？ | 评测集设计 |
| 4 | evidence 到「相关块」怎么映射？为什么旧切块的 recall 不能直接和语义切块比？ | 指标口径与相关集合 |
| 5 | `mean_hit` / `recall` / `precision` 的分母各是什么？5 道无答案题怎么算？ | 指标定义 |
| 6 | 四组基线数字能说明什么、不能说明什么？ | 结论边界与样本量 |
| — | 速答追问：无答案题拒答口径 / recall 差多少来自相关集合 / 扩语料为何全降 / `#\t` 与 docstring / holdout 防偷看 | 细节是否真懂 |

## 二、参考答案

### 1. 为什么把 RAG 单拆成独立项目，先跑四组基线？

**一句话**：把散在 Week05/06 练习里的检索与评测代码收进一个能独立跑的项目，用固定语料、
固定题集、固定 k 跑出可对照的基线；后面的每次改动才有参照。

**展开**

- 拆分理由：两条检索路径能力重复、失败难归因（agent 走 MCP 关键词，notes_rag 做对照与评测）；
  项目把 `rag_core.py`、`evaluation.py`、`questions.py`、`baseline.py` 收拢，Day75 的对照才能
  反复跑同一入口。
- `baseline.py` 固定了条件：语料快照 `corpus_snapshot_sha256`、题集 `question_set_sha256`、
  切块方式 `chunk_params`、`k=3`、每题独立检索；三条路径共用同一批切块与同一份相关编号；
  报告写 JSON，含块数、题数、每题的排名与指标，事后可对账。
- 基线矩阵是两个变量：切块（`fixed` 8 行/重叠 2 vs `heading`）× 语料范围（`python` 1 篇 vs `all` 4 篇），
  共四组。`--scope python --chunk-mode fixed` 要复现 Week06 的旧数字（23 块、vector 0.894737、
  hybrid 0.842105）——组 1 就是复现验证，也是最小反证样本。
- 只跑 dev：`baseline.py` 里 `questions.split_cases(all_cases, "dev")`，holdout 题不检索、不进报告。

**追问与坑**：把「项目能跑」理解成「写个脚本」；不复现旧基线直接跑新切块——旧数字对不上，
新差异就无法解释；报告不记录语料/题集 sha，事后说不清两次数字是否同条件。

### 2. `chunk_heading` 的规则是什么？

**一句话**：单行判标题、扫描维护围栏与标题路径、建块时「标题行起新块 + 超长按 40 行续切」，
块不重叠、覆盖全文，每块带真实行号与完整标题路径。

**展开**

- `_find_heading`（单行）：行首 1～6 个 `#`，后接空格或制表符、再有非空标题；7 个 `#`、
  无空格、缩进都返回 `None`，返回 `(级别, 文字)`。**实现用 `rest[0] in " \t"`，docstring 写
  「紧跟一个空格」——`#\t标题` 实际也算标题，这是文档与代码的小不一致**。
- `_scan`（跨行）：`in_fence` 维护三反引号围栏；围栏行自身切状态且不算标题，围栏内沿用当前
  路径；遇到新标题时 `while stack and stack[-1][0] >= level: stack.pop()` 再压栈——同级/更浅
  标题要把更深的层级弹掉；`levels` 与 `paths` 每行各 append 一次，保证与 `lines` 对齐。
- `_build_chunks`（建块）：从 `start=1` 起遍历 1 起的行号 `i`；当
  `i > start and (levels[i-1] is not None or i - start + 1 > max_lines)` 就收块 `[start, i-1]`
  并令 `start = i`；循环后补最后一块。标题行是新块起点；超过 40 行的段在 40 行处切开，
  下一块从上一块末行 + 1 继续；`heading = paths[start-1]`，`id = "{source}#L{start}-L{end}"`，
  `metadata` 恰四键（source/line_start/line_end/heading）。
- 为什么围栏要在循环里：`# 注释` 长得像标题，但代码块内不能算；单行函数不知道上一行的围栏
  状态。把围栏塞进 `_find_heading` 会让单行判定变成有状态函数，职责说不清。
- 边界：空输入返回 `[]`；`max_lines` 非正整数（含 bool）抛 `ValueError`；不改传入全文。

**追问与坑**：标题路径只存当前标题而不是完整路径；把 `# 注释` 当标题；块之间重叠或漏行；
`splitlines()` 后用 1 起闭区间，块正文多/少一行。

### 3. 为什么题集要 dev/holdout 分开，出完冻结？Day74 怎么防止偷看？

**一句话**：dev 用来出题、调切块、调参数；holdout 只用来最后看泛化——一旦看它的结果去改方案，
它就成了 dev，最后报的是「参与了设计的分数」。

**展开**

- 题集构成：v2 共 75 题 = 60 dev + 15 holdout，五类各 15（每类 dev 12 + holdout 3）；
  v1 的 q25～q30 是已暴露的旧 holdout，全部降为 dev，不再当留出；新 holdout（q61～q75）出完
  即冻结：不改题面、不看检索结果、不拿它调切块或参数；`annotation_provenance` 写明来源。
- 入口限制：Day74 的 `baseline.py` 写死 `split_cases(all_cases, "dev")`，holdout 根本不进
  检索、不写入报告；要跑 holdout 得改代码（Day75 才加显式 `--split holdout --allow-holdout`
  这类开关）——这是流程纪律 + 入口限制，不是数据隔离。
- 结构校验（`questions.py`）只查字段、split 合法、id 唯一；数量、五类、比例、重复题、
  evidence 行号是否真实由 `check_day74` 第 1 段查。

**追问与坑**：以为「holdout 是随机抽的所以更可信」——这里是人工出题 + 人工标注，不是随机抽样；
15 题（12 有答案）样本小，holdout 只能「再看一眼」，不能下强结论；`questions_v2.json` 里
holdout 和 dev 在同一个文件，隔离靠纪律不靠权限。

### 4. evidence 到「相关块」怎么映射？为什么旧切块的 recall 不能直接和语义切块比？

**一句话**：`project_relevance(evidence, chunks)` 返回「同 source 且行区间有交集」的块 id 集合；
旧切块 8 行重叠 2 会把一段证据映射到两个块，相关集合变大、recall 分母变大，所以两组 recall
不是同口径比较。

**展开**

- `evaluation.project_relevance`：对每条 evidence、每个块，`source` 相同且闭区间有交集就收进
  set；一条 evidence 可映射多个块，多个 evidence 命中同块去重；只覆盖部分 evidence 也算相关。
- 旧切块（fixed，8 行/重叠 2，步长 6）下，行区间常横跨两个窗口：v1 dev 19 道有答案题里，
  fixed 有 12 道题的相关集合大小是 2、7 道是 1；heading（不重叠）下 18 道是 1、1 道是 2。
  → 同一份标注，旧切块的 recall 分母天然更大，precision 的 `matched` 也被摊薄。
- 所以组 1→3 的 recall 变化（vector 0.815789→0.894737、keyword/hybrid 0.815789→0.973684）
  不能直接说成「切块更好」：块边界、块大小、相关集合大小同时变了。
- 相关集合是「含证据行的块」，不是「答案所在块」；命中它不代表块里有完整答案，更不代表
  回答用对了。

**追问与坑**：把 relevant 集合当人工标注的答案块；忽略 overlap 的重复映射；拿 recall 的差
直接归因给切块方式。

### 5. 三项指标的分母各是什么？无答案题怎么算？

**一句话**：`mean_hit` / `mean_recall` / `mean_precision` 只对有答案题（相关集合非空）求平均；
v1 dev 24 题里 19 道有答案、5 道无答案。hit 是 0/1，recall = 命中块数/相关块总数，
precision = 命中块数/k（k=3）。

**展开**

- 单题 `score_query`：`hit = int(bool(matched))`、`recall = matched/relevant_count`、
  `precision = matched/k`；**precision 分母是 k，不是 `retrieved_count`**——返回不足 k 条
  也除以 k；无相关时三项返回 `None`。
- 均值只过有答案题：19 道 → 1 题 = 1/19 ≈ 0.052632；所以 17/19 = 0.894737、16/19 = 0.842105。
- 5 道无答案题不进三项均值，只报 `no_answer_with_candidates`（返回了至少一条候选的无答案题数）；
  四组报告里都是 5/5。想评拒答能力，Day74 的指标看不出来；Day75 加的 `correct_refusal_rate`
  按「排名为空」定义，top-k 检索几乎不为空，结构上会接近 0——它也不等于拒答能力。
- 无答案题 `evidence=[]` → 相关集合为空 → `hit/recall/precision` 为 `None`，但检索仍会返回
  k 条候选，这是「明知没有答案还硬给候选」的口径盲区。

**追问与坑**：把 0.894737 说成「24 题的 89.47%」；把 5 道无答案题算成失败；把 recall/precision
的差值也乘 19 换成题数（它们不是 0/1）。

### 6. 四组基线数字能说明什么、不能说明什么？

**一句话**：能说「组 1 复现了 Week06」「同题集下看到了差值」；不能说「语义切块更好」——
19 道有答案题、1 题 = 0.0526，而且同时改了块数、相关集合与块内容。

**展开**

四组 hit（v1 dev 19 道有答案题，k=3；来源 `baselines/baseline_*.json`）：

| 组 | 切块 | 范围 | 块数 | vector | keyword | hybrid |
|---|---|---|---|---|---|---|
| 1 | fixed | python | 23 | 0.894737 | 0.842105 | 0.842105 |
| 2 | fixed | all | 175 | 0.789474 | 0.736842 | 0.736842 |
| 3 | heading | python | 15 | 0.894737 | 1.000000 | 1.000000 |
| 4 | heading | all | 59 | 0.684211 | 0.842105 | 0.736842 |

- 组 1 与 Week06 一致：23 块、vector 0.894737、hybrid 0.842105，recall/precision 同；
  keyword 那格 Week06 没单独跑，不能当旧基线。
- 组 1→3（同 python 范围，换切块）：块 23→15；vector 持平（17/19）；keyword 0.842105→1.000000
  （+3 题）；hybrid 0.842105→1.000000（+3 题）。但块数、相关集合大小、块内容同时变了。
- 组 1→2（fixed，语料 1→4 篇）：块 23→175；三种模式各降 0.105263（各少 2 题）。
- 组 3→4（heading，语料 1→4 篇）：块 15→59；vector −4 题、keyword −3 题、hybrid −5 题；
  hybrid 降最多、keyword 最少，没有一项上升。扩语料后干扰块变多，下降是预期，不是「切块变差」。
- 统计约束：19 道有答案题，1 题 ≈ 5.26 个百分点；没有重复运行/置信区间；没看答案质量和无答案题。
  Day75 在 v2 的 48 道有答案 dev 上重跑，并分题型、看 k 敏感性——今天只写「看到了什么」。

**追问与坑**：写「heading 提升 15.8%」；把 0.157895 当相对增长；忽略 5 道无答案题被排除；
拿组 1 的 keyword 0.842105 与 Week06 的 fused 0.842105 数值相同当旧基线。

## 三、速答追问

| 追问 | 参考答法 |
|---|---|
| `no_answer_with_candidates` 全是 5/5，说明什么？ | 说明检索器对 5 道无答案题都返回了候选（top-k 不会空），不能说明它能拒答；Day74 没有拒答指标。Day75 的 `correct_refusal_rate` 定义为「排名为空」，在这个检索器下接近 0；要评拒答得让回答阶段判断「证据不足」。 |
| 为什么 fixed_python 的 recall 0.815789 比 heading_python 的 0.973684 低这么多？ | 部分来自相关集合大小（fixed 下 12/19 题有 2 个相关块，heading 下 18/19 题只有 1 个）和块边界；不是同口径，不能只归因「命中能力」。 |
| 扩到 `--scope all` 后为什么三模式都降、没哪个升？ | 语料从 23 块变 175 块（heading 15→59），干扰变多；范围变更同时改块内容与相关集合。下降可理解，但不能量化归因。 |
| `#\t标题` 算不算标题？ | 当前实现算（`rest[0] in " \t"`），docstring 写「一个空格」——代码与文档不一致；要统一口径并补用例。 |
| Day74 怎么保证以后不误看 holdout？ | 代码上入口写死只取 dev，holdout 不进检索；纪律上出完冻结、不看结果。但 holdout 与 dev 同在 `questions_v2.json`，打开就能看，隔离靠流程不靠权限。 |

## 四、自检清单（对着自己的项目回答，不背材料）

- [ ] 能说清四组基线的两个变量（切块 × 范围）与组 1 复现 Week06 的意义。
- [ ] 能口述 `chunk_heading` 三步：单行判标题 / 扫描维护围栏与路径栈 / 建块（标题起新块、40 行截断、不重叠）。
- [ ] 能说出 `evidence → relevant_ids` 为什么让旧切块的 recall 分母变大，并用 fanout 数字支撑（12/19 题 vs 1/19 题）。
- [ ] 能背出三项指标的分母（19 道有答案题、相关块数、k），并说出 5 道无答案题怎么处理。
- [ ] 能说出四组差值折算成题数，并解释为什么不能说「语义切块更好」。
- [ ] 敢说当前三处口径问题：`#\t` 与 docstring 不一致；无答案题只有计数没有拒答指标；样本 19 题、无重复实验。

> 数据口径：四组数字来自 `projects/notes_rag/baselines/baseline_<chunk>_<scope>.json`
> （dev 24 题：19 有答案、5 无答案；k=3；fixed 8 行/重叠 2；heading max_lines=40）；v2 题集
> 75 题（60 dev + 15 holdout，五类各 15）；`check_day74` 3/3、`tests/test_notes_rag_baseline.py`
> 4 passed，均为 2026-12-17 复跑。命令见题面第 3、4 节。
