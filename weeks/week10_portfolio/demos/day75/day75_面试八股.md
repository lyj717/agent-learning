# Day75 面试八股｜RAG 对照评测、错误分析与报告（2026-12-17）

> 用法：先只看「一、题目速览」，每题口述 60 秒；再对照「二、参考答案」。
> 答案对着 `projects/notes_rag/baseline.py`、`evaluation.py`、`misses.py` 与
> `baselines/v2_*.json` 讲，被追问时指函数、字段或报告文件。
> 本组对应通用题库 [agent面试八股文.md](../../../../docs/agent面试八股文.md) 的 Q34（常用指标）、
> Q63（手写 RRF 融合）、Q32（评测）、Q25（检索不到怎么办）、Q19（RAG 链路）的项目版。
> 设计依据：[day75_题目说明.md](day75_题目说明.md)、[day75_报告.md](day75_报告.md)。

## 一、题目速览

| # | 问题 | 考什么 |
|---|---|---|
| 1 | E1、E2、E3 各控制什么变量？为什么要跑 4 组 k=3、2 组 k=5、1 次 holdout？ | 对照实验设计 |
| 2 | hybrid 怎么融合？为什么 heading 下 hybrid 并不优于 keyword？什么是「融合稀释」？ | RRF 机制与失效 |
| 3 | hit / recall / precision / MRR / 拒答率各怎么算，分母是什么？ | 指标口径 |
| 4 | 31 个 miss 事件怎么归到 6 类？「语料没有」为什么单列？`misses.py` 能做什么？ | 错误分析 |
| 5 | `index_seconds`、`latency_seconds_mean` 各包含什么？为什么默认选 heading+keyword？ | 成本与取舍 |
| 6 | holdout 11/12 与 dev 45/48 能说明什么？什么条件改默认、什么条件才接回 agent？ | 结论边界 |
| — | 速答追问：`misses.py` 名次低恒为 0 / 拒答率 0 的含义 / python 组 32 道有答案 / hybrid 全量名次随 k 变 / 1 题差凭什么叫测不出 | 细节是否真懂 |

## 二、参考答案

### 1. E1、E2、E3 各控制什么变量？为什么要跑 4 组 k=3、2 组 k=5、1 次 holdout？

**一句话**：先在 dev 上用 k=3 的四组（scope × chunk）看范围影响，再用 k=5 的 all 两组做
主对照——E1 只换切块，E2 只换检索模式；默认方案定死后，最后才用 holdout 跑一次 E3。

**展开**

- 固定量：题集 v2（60 dev = 48 有答案 + 12 无答案，五类各 12）、语料快照
  （`corpus_snapshot_sha256` 记进每组 JSON）、同一套 `evidence → 相关块` 映射、同一 k、
  每题独立检索。
- 4 组 k=3（12 格）：`v2_fixed_python_k3` / `v2_fixed_all_k3` / `v2_heading_python_k3` /
  `v2_heading_all_k3`。变量是 scope（python 1 篇 vs all 4 篇）× chunk_mode（fixed vs heading）。
  k=3 是沿用 Day74 的 k，主要看 python scope（组 1、3）与 all 结果。
- 主对照 k=5 只跑 all（6 格）：E1 固定 `scope=all`、k、题集、`project_relevance` 与 mode，
  只改 `chunk_mode`；E2 固定 `scope=all`、chunk、k，只改 `vector/keyword/hybrid`。
  两组各三行，互为对照（同一张表看：E1 看列、E2 看行）。
- 为什么不再跑 k=5 的 python：主问题是「默认方案取什么」，all 的 48 道有答案才是完整分母；
  python 的 32 道是复现 Day74 用的子集。
- python scope 的分母不是 48：只索引 `python-notes.md`，dev 中有 16 道题证据在别的笔记，
  `project_relevance` 映射为空 → `answerable_count=32`、无答案 28。**28 道无答案里 16 道是
  口径造成的假性无答案，不能和 all 的 48/12 混比。**
- k=3 与 k=5 分表：k 影响 precision（matched/k）和能否命中，混合比较没有意义；报告里
  「1 题≈2.08pp」只在 48 道有答案上有意义。
- E3：见第 6 题；只跑一次、只用于核对方向。

**追问与坑**：把 scope 当无关变量；拿 python 的 32 和 all 的 48 放同一列；把 E1 三个 mode
的方向说成一致；忘了 k 也是控制变量。

### 2. hybrid 怎么融合？为什么 heading 下 hybrid 并不优于 keyword？

**一句话**：hybrid 是两路各取 top-k 后的 RRF——`score(id) = Σ 1/(rank + 60)`，同一编号
跨路出现就累加，同路重复抛 `ValueError`；一个相关块若只被一路命中、而错误块被两路同时
提名，错误块拿两份分，这就是「融合稀释」。

**展开**

- 实现（`baseline.ranking_for` + `evaluation.fuse_rankings`）：hybrid 先取
  `vector_ids`（向量 top-k）与 `keyword_ids`（BM25 top-k），再 `fuse_rankings(..., limit=k)`，
  `rank_constant=60`，名次从 1 起；同 id 跨路相加；按总分降序、编号升序截取 limit；
  单路为空仍处理另一路；只给名次不给原始分。
- 数据（heading、k=5、all）：hybrid hit 46/48、recall 0.920139、MRR 0.709028、
  precision 0.195833，延迟 0.011763 秒；keyword hit 45/48、recall 0.909722、MRR 0.775、
  precision 0.191667，延迟 0.004804 秒。**hybrid 比 keyword 只多 1/48 hit、recall 多
  0.5/48，MRR 反而少 3.166667/48，延迟约 2.4 倍。**
- 融合稀释实例（主对照 heading+hybrid 的 2 个 miss 都在这里）：q14 在 heading+keyword
  第 4 名命中，heading vector 把相关块排到全量第 43；hybrid 的候选池里相关块只拿 keyword
  那一份分，而两路都靠前的错误块（`卡住了怎么办` 排错章节）拿两份分，相关块被挤出 top-5。
  q40 同理：keyword 第 5 命中、vector 第 6，hybrid miss。
- 融合的边界：RRF 只看名次、忽略分差；hybrid 的候选池就是两路 top-k，**全量名次会随 k
  变化**，所以报告第 6 节把「全量探查名次」只当找原因的工具，不当正式指标。
- 对照：E1（heading vs fixed）在 k=5 下 hit 差是 vector −2/48、keyword +3/48、hybrid +2/48
  ——方向随 mode 翻转，不能写「heading 全面优于 fixed」。

**追问与坑**：把 RRF 说成「向量分 + 关键词分」；忘了 RRF 用 `1/(rank+60)` 而不是原始分；
把 hybrid 当「一定最好」；拿 hybrid 的全量名次当指标跨 k 比较。

### 3. hit / recall / precision / MRR / 拒答率各怎么算，分母是什么？

**一句话**：全部只对有答案题平均（48）；hit 是 0/1，recall = 命中相关块数 / 相关块总数，
precision = 命中块数 / **k**，MRR = 首个相关块名次的倒数（前 k 没中为 0）；无答案题只计数，
不进均值，拒答率单独报。

**展开**

- 单题 `score_query`（`evaluation.py`）：`hit = int(bool(matched))`、
  `recall = matched_count / relevant_count`、`precision = matched_count / k`。
  `retrieved_count` 只记录，**不进 precision 的分母**；无相关时三项返回 `None`。
- 「相关块」来自 `project_relevance(evidence, chunks)`：同 source 且行区间相交的块 id 集合；
  一条 evidence 可映射多个块，多个 evidence 命中同块去重；只覆盖部分 evidence 也算相关。
  heading 不重叠，all 组 48 道有答案 dev 里相关集合大小为 1 的 44 道、2 的 3 道、6 的 1 道
  （q53 六招各占一块）；fixed 的 8 行/重叠 2 会把证据行映射到多个块：大小 1 的 16 道、
  2 的 26 道、3 的 4 道、4 和 9 各 1 道——所以两组 recall 的「相关块总数」口径并不天然
  相等；q53 需要 6 个块而 k=5 最多给 5 个，hit=1 也不代表六招全召回。
- `evaluate_queries` 只对有答案题平均，并单独计 `answerable_count` / `no_answer_count` /
  `no_answer_with_candidates`。`by_type` 的 answerable 用 `metrics.hit is not None` 判定，
  所以 python 组每类的有答案/无答案和 all 不同（如 keyword 7/5）。
- MRR：`baseline.reciprocal_rank` 返回首个相关块名次的倒数，前 k 没中返回 0.0，无答案题
  `None`；mean_mrr 在 `evaluate` 里对有答案题求平均。
- 拒答率：`correct_refusal_rate = refused / len(no_answer)`，`refused` 是「排名为空」的
  无答案题数。当前检索器永远返回 top-k → dev 与 holdout 的拒答率都是 **0.0**，
  `no_answer_with_candidates`：all 组 12/12、python 组 28/28。它测的是「有没有拒答出口」，
  不等于回答质量。
- 换算：48 道有答案上 1 题 = 2.08pp；每类 12 题上 1 题 = 8.33pp；holdout 12 有答案上
  1 题 = 8.3pp；v1 的 19 题上 1 题 ≈ 5.26pp。**不同分母的百分点不能互换。**

**追问与坑**：precision 用 `retrieved_count` 当分母；把 `mean_hit` 当「答对率」；把 12 道
无答案题算进 hit 分母；拿 recall 的差值乘 48 说成「几题」（recall 是相关块数的平均值，
不是 0/1）。

### 4. 31 个 miss 事件怎么归到 6 类？「语料没有」为什么单列？

**一句话**：31 是 6 组 k=5、all、dev 配置的 miss 之和（同题跨配置重复计），按主因人工归成
切块错 9、关键词没命中 9、向量漂移 7、融合稀释 3、排序错 3；12 道「语料没有」是题集里
`evidence=[]` 的无答案题，不属于「检索没命中」，单列。

**展开**

- 31 怎么来：fixed 组 vector 48−41=7、keyword 48−42=6、hybrid 48−44=4；heading 组
  vector 48−39=9、keyword 48−45=3、hybrid 48−46=2，合计 31。**不是独立题数**；主对照
  `heading+hybrid` 本身只有 2 个 miss（q14、q40）。
- 五类各有代表：切块错 q20（fixed 把 `L67-74` 与 `L73-80` 拆开，两处证据不在同一块；
  heading 的 `L67-79` 合并后 keyword 第 2、hybrid 第 4 命中）；关键词没命中 q25（问题说
  「打印表示」，原文没有 `repr` 字样，keyword 进不了前 k，vector 第 2 命中）；向量漂移 q14（相关块
  全量第 43，前 5 被排错章节占据）；融合稀释 q14/q40（第 2 题）；排序错 q29/q40（相关块
  刚好在第 6 名被 k=5 截断）。
- 「语料没有」单列：12 道无答案题 `answerable=false`、`evidence=[]`，不是切块/排序问题；
  该修的是拒答（阈值、覆盖检查或回答阶段判断证据不足），别去调切块。all 组 6 个配置都是
  `correct_refusal_rate=0.0`、`no_answer_with_candidates=12`。
- `misses.py` 能做什么：读报告 JSON，打印每个 miss 的 id、题型、问题、`first_relevant_rank`、
  top-k 与相关编号，并统计 miss 数、无答案返回候选数、拒答率；`first_relevant_rank` 为
  `None` →「候选里没有相关片段（先查切块/召回）」，否则 →「排在 k 外」。**它不做语义归因**，
  6 类主因是你结合全库排名探查和 query/证据对照人工判断的。
- 证据：2026-12-17 复跑 `misses --report v2_heading_all_k5.json --mode hybrid` 得 2 miss
  （q14、q40），「候选里没有=2、名次低=0」；fixed all k=5 vector 为 7 miss，全部同类。

**追问与坑**：把 31 当独立题数；拿 `misses.py` 的两类标签当结论；忘了全量探查的 hybrid 名次
随 k 变；把「无答案题返回候选」写成「模型答了」。

### 5. 成本与延迟：`index_seconds`、`latency_seconds_mean` 各包含什么？为什么默认 heading+keyword？

**一句话**：`index_seconds` 是从读语料、切块、加载本地 bge-small、编码到写入内存 Qdrant 的
总耗时（三 mode 共享，不含生成）；`latency_seconds_mean` 是 60 道题每题一次的单 mode
平均。heading 少块、索引更快；hybrid 多 2.4 倍延迟只换来 1/48 hit，不值得作默认。

**展开**

- 计时位置（`baseline.run`）：`started` 在 `corpus_paths` 之前，`index_seconds =
  perf_counter − started`，所以含 `build_chunks`、`create_model`、`build_client`；
  `evaluate` 内逐题逐 mode 用 `perf_counter` 计时取平均。模型只读本地缓存，检索 0 次生成调用。
- 数字（k=3）：fixed all 175 块 / 11.94 秒，heading all 59 块 / 4.99 秒；fixed python
  23 块 / 1.056 秒，heading python 15 块 / 1.0 秒，块数 all 175→59（降到约 1/3）。
- 单次检索（k=5、all）：fixed vector/keyword/hybrid = 0.007058 / 0.006724 / 0.013541 秒；
  heading = 0.006910 / 0.004804 / 0.011763 秒。hybrid 约为 keyword 的 2.4 倍
  （0.011763 / 0.004804）。
- 精度注意：单次运行、无重复、无预热；每次 `rank_keywords` 内部都新建 `BM25Okapi`（每题
  一次），所以 keyword 延迟含每查询重建索引，不是最优实现（更慢也证明赢）；同条件不同 k 的
  fixed 11.94 vs 11.532 秒（同为 175 块）说明单次测量有约 3.5% 波动。没有单独测 keyword-only
  建索引时间，不编造。
- 取舍（k=5、all）：heading+keyword hit 45/48、recall 0.909722、MRR 0.775、precision
  0.191667；相对 fixed+keyword：hit +3/48、recall +7.638889/48、MRR +2.366667/48，
  **precision −3.6/48**（块更长）；块 175→59、index 11.532→4.904 秒。默认选 keyword 而非
  hybrid：延迟 2.4×，hit 只 +1/48，MRR −3.166667/48。vector 单独更差（heading 39/48）。
- vector 是唯一需要查询时跑 embedding 的模式；heading 的收益主要在块数与索引耗时，mode 的
  收益只在 1～3 题量级。

**追问与坑**：把 `index_seconds` 当纯 embedding 时间；拿 k=3 的延迟和 k=5 比；把延迟说成
「端到端」；忽略 keyword 每查询重建 BM25；说「heading 一定快」不看 precision 代价。

### 6. holdout 11/12 与 dev 45/48 能说明什么？什么条件改默认、什么条件才接回 agent？

**一句话**：holdout 11/12（折合 44/48）与 dev 45/48 只差 1 题，判「基本一致」，不据此改
默认；dev 上 heading vs fixed、hybrid vs keyword 的差只有 1～3/48 且方向随 mode 变，测不出
稳定差异；当前不接回 agent，先补拒答。

**展开**

- 纪律：默认方案在 holdout 之前就固定为 `scope=all + chunk=heading + mode=keyword + k=5`；
  2026-12-17 20:21:17 只跑一次，15 题（12 有答案 + 3 无答案）、59 块、`index_seconds=5.481`、
  keyword 单次 0.004871 秒。
- 结果：hit 11/12（0.916667）、recall 0.833333（10/12）、MRR 0.875（10.5/12）、
  precision 0.2（2.4/12）；无答案 3 道仍全部返回候选、正确拒答率 0.0（0/3），与 dev 的
  0/12 一致。dev 对应值为 45/48（0.9375）、0.909722、0.775、0.191667。
- 边界：holdout 每 1 题 = 8.3pp，1～2 题差不能当稳定效应；只能写「方向是否一致」，
  不能写成「证明了泛化能力」。
- 什么条件改默认：① 更大的独立 dev 上新结果稳定显示 hybrid 比 keyword 多 >2 题且 MRR/延迟
  可接受 → 可改 hybrid；② 精度/可读性优先（heading precision 0.191667 低于 fixed
  0.266667）→ 调小 `max_lines`、按小节再切或改回 fixed+keyword；③ 笔记结构/标题约定改变 →
  必须重跑 dev 再改；④ 业务要求无答案必须拒答 → 先补拒答方案，不能只换 mode。
- 什么条件才考虑接回 agent：① 无答案题拒答率从 0/12 做起来（阈值、覆盖检查或回答阶段
  证据不足判断，并在 no-answer 上单独验证）；② 有更大评测集（>48 道有答案）且 holdout
  一致，确认差异不是 1～3 题噪声；③ 生成层能带证据引用、拒答和可追溯失败处理，成本/延迟
  满足预算。当前只有检索层指标、48 道 dev、手工归因，**不建议直接接回 agent**。
- 原则：holdout 结果只用于核对，不作为本轮调参依据；改了就重新冻结题集。

**追问与坑**：把「基本一致」说成「证明了泛化」；跑完 holdout 再改默认；把 1 题差说成显著；
拿 dev 的 `mean_hit` 直接和 holdout 的 12 题比百分点而不折算题数。

## 三、速答追问

| 追问 | 参考答法 |
|---|---|
| `misses.py` 的「名次低」为什么恒为 0？ | 报告里 `ranked_ids` 已截断到 top-k，`first_relevant_rank` 只在这 k 个 id 上找；有答案题 miss ⇒ 前 k 没有相关块 ⇒ 返回 None，只会落进「候选里没有」一类。要区分「全库没检索到」和「排 k 外」得看全库排名（或更大 k 再查）；报告第 6 节的全量探查就是干这个，且 hybrid 的全量名次会随 k 变。 |
| `correct_refusal_rate` 全是 0.0，能说「模型答错了」吗？ | 不能。它定义为「无答案题中排名为空的比例」，当前检索器永远返回 top-k，结构上就是 0。它测的是有没有拒答出口，不是回答质量；正确拒答要靠回答阶段判断证据不足。 |
| python 组有答案 32 道、无答案 28 道，这不是矛盾吗？ | 不矛盾：`scope=python` 只索引 python-notes.md，dev 有 16 道题证据在别的笔记，`project_relevance` 为空 → 在这个口径里被算成无答案。28 道无答案里 16 道是假性无答案，不能拿 32/28 和 all 的 48/12 混比，也不能当拒答能力。 |
| 为什么说 hybrid 的「全量名次」随 k 变？ | hybrid 先让两路各取 top-k 再融合，k 改大改小，参与 RRF 的候选池就变，融后名次自然变；所以报告只把全量探查当找原因工具，不作为正式指标。 |
| hybrid 的 hit 比 keyword 多 1 题，为什么仍写「测不出稳定差异」？ | 1/48 = 2.08pp，在 holdout 12 题上一题就是 8.3pp；此外 MRR 还降 3.166667/48、延迟约 2.4 倍，且单次运行、无重复、无置信区间。差异和噪声同阶，不能声称稳定收益。 |

## 四、自检清单（对着自己的项目回答，不背材料）

- [ ] 能说出 E1/E2/E3 各控制哪些变量，并说清为什么 k=3 与 k=5 分表、python scope 分母是 32。
- [ ] 能口述 RRF 公式与「融合稀释」的成因（单路命中一份分、双路候选两份分）。
- [ ] 能背出 48 / 12 / 19 三个分母与 1 题 = 2.08pp / 8.33pp / 8.3pp 的对应关系。
- [ ] 能说出 31 个 miss 事件的构成，并解释「语料没有」为什么单列 12 道。
- [ ] 能说出默认方案是 `all + heading + keyword + k=5` 的三条理由（块少、索引快、hit/recall/MRR 同向）与代价（precision 下降）。
- [ ] 敢说四处局限：拒答率结构上为 0；样本小、无置信区间；单次运行无预热；`misses.py` 两类塌缩且 `rank_keywords` 每查询重建 BM25。

> 数据口径：数字来自 `projects/notes_rag/baselines/v2_*.json`（dev 60 题 = 48 有答案 + 12 无答案；
> k=3 四组、k=5 两组；all 组 175/59 块，python 组 23/15 块）与 `v2_holdout_default_k5.json`
> （15 题 = 12 + 3；只跑一次）；2026-12-17 复跑 `misses --report v2_heading_all_k5.json --mode hybrid`
> （2 miss，拒答率 0.0）；`check_day74` 3/3、`tests/test_notes_rag_baseline.py` 4 passed。
