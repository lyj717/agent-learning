# Day75 RAG 对照评测报告

> 数据来源：`projects/notes_rag/baselines/*.json`；结论只基于 v2 **dev**，holdout 在文末第 8 节最后一步单独运行，不用于调参。
> 计数口径：所有分数默认 `scope=all`；python 组的 `answerable_count` 只有 32，不能和 48 混用。

## 1. 问题与语料

- 解决什么问题：
  - 在冻结的 v2 题集 dev 上，用同一个评测入口比较「切块方式（fixed vs heading）× 检索模式（vector / keyword / hybrid）」对检索指标的影响，并回答：heading 是否优于 fixed、哪种 mode 值得作为默认、成本与延迟是否值得、无答案题应该怎么处理。
  - 这是**检索层评测**：只测返回片段是否命中/召回，不接生成模型，不测最终回答正确率。历史 v1 数字只作方向对照，不与 v2 的 48 道有答案题直接合并。
- 语料规模、块数（fixed / heading）、已知天花板：
  - 语料为 4 份 Markdown 笔记，共 1042 行：`notes/python-notes.md` 137 行、`notes/check_env逐行讲解.md` 502 行、`notes/卡住了怎么办.md` 214 行、`notes/流式块解剖.md` 189 行。语料快照的 `corpus_snapshot_sha256`：all 组各报告（`v2_*_all_*.json` 及 holdout）为 `1081cf3a21e6322cac9e45b58ce2471e45ec8416e3957cc8e8b263ce65100211`；python 组见各自 JSON（`d4afa48f21a1661318070c43d8a637ed2e4839d90c3d2f23fc0d0ce9bdbc1b0c`）。
  - v2 题集共 75 题=60 dev+15 holdout；dev 60 题中 48 道有答案、12 道无答案（`no_answer` 类型），五类各 12 题。`question_set_sha256 = afa172b5348885bbf9e34551c91578b8c219734662c41fe4749d61b1fbeff8ba`。本报告所有主表只用 dev 的 60 题；holdout 未参与前面的数字。
  - 块数：python scope 下 fixed 23 块、heading 15 块（少 8 块）；all scope 下 fixed 175 块、heading 59 块（少 116 块，约降到 1/3）。fixed 为 8 行/重叠 2 行；heading 为按标题切块、默认 `max_lines=40`。
  - 已知天花板：48 道有答案题是 hit/recall/MRR 的**最大分母**（hit 最高 48/48，recall 最高 48/48 等效）；12 道 `no_answer` 题按题集定义就没有证据，检索层没有阈值/拒答出口时只能返回 top-k 候选。dev 有答案 48 题上 1 题≈2.08 个百分点；分题型每题 12 题上 1 题≈8.33 个百分点；holdout 为 12 道有答案+3 道无答案，1 题≈8.3 个百分点。python scope 的 32 道有答案题另有 16 道因证据在别的笔记而被映射为无答案，不能拿它的 28 道无答案当真实拒答率。

## 2. 方法

- 切块方式（fixed 参数 / heading 规则）：
  - fixed：`rag_core.chunk_documents(documents, chunk_lines=8, overlap_lines=2)`，每块最多 8 行、相邻块重叠 2 行，按文件分别切。python 23 块 / all 175 块。
  - heading：`chunking.chunk_heading(documents, max_lines=40)`。第一块从第 1 行开始，之后每个 Markdown 标题行（1～6 个 `#` 后跟空格；代码围栏内的行不算标题）开新块；一段持续到下一个标题前或文末，超过 40 行先按 40 行截断，下一块接着切。块不重叠、覆盖全文，metadata 含 `source`、`line_start`、`line_end`、`heading`（标题路径用 ` > ` 连接），id 为 `source#Lstart-Lend`；`page_content` 是原文行用换行连接，不额外加行号。python 15 块 / all 59 块。
  - 例：python 的 fixed 块 `L31-L38`、`L37-L44` 与 heading 块 `L31-L44` 的边界不同；heading 把 `L67-L79` 合并为一块，fixed 则切在 `L67-L74`、`L73-L80`，这会改变哪些证据落在同一块里（第 5、6 节会用到这个差别）。
- 三种检索与 RRF、去重、k：
  - 统一使用同一批块、同一套 `project_relevance` 证据到块编号的映射、同一题集和同一 k；每题独立检索。
  - vector：本地 `BAAI/bge-small-zh-v1.5`（512 维、余弦）编码块到内存 Qdrant，查询向量取 top-k。
  - keyword：BM25Okapi；固定分词语法 `[a-z_][a-z_0-9]*|[0-9]+|[\u4e00-\u9fff]`，`casefold`，不去停用词、不做同义词扩展；只保留正分，按分数降序、完整编号升序，取 limit。
  - hybrid：两路各取 k，再按 RRF 融合，`score(id) = Σ 1/(rank+60)`（rank 从 1 开始，`rank_constant=60`）；同一编号在两路出现时分数相加，同路重复会抛 `ValueError`；按总分降序、编号升序，截取 limit。输出按编号唯一。
  - k：4 组对照用 k=3，E1/E2 主对照和 holdout 用 k=5；k=3 与 k=5 不混表。
- 固定接口与复现命令：
  - 统一入口：`projects/notes_rag/baseline.py`。示例：
    ```text
    .venv\Scripts\python.exe -m projects.notes_rag.baseline --scope all --chunk-mode heading --questions projects/notes_rag/data/questions_v2.json --split dev --k 5 --modes vector,keyword,hybrid --out projects/notes_rag/baselines/v2_heading_all_k5.json
    ```
  - k=3 四组依次为 `v2_fixed_python_k3.json`、`v2_fixed_all_k3.json`、`v2_heading_python_k3.json`、`v2_heading_all_k3.json`；k=5 两组为 `v2_fixed_all_k5.json`、`v2_heading_all_k5.json`。每个 JSON 的 `modes.*` 里有 `summary`、`by_type`、`cases`、`latency_seconds_mean`，顶层有 `index_seconds`、`chunk_count`、`chunk_mode`、`scope`、`split`、`question_set_sha256`、`corpus_snapshot_sha256`，可回溯到本报告数字。

## 3. 基线（v1，历史对照）

| 方案 | hit | recall | precision | 样本（有答案/总） | 来源 |
|---|---|---|---|---|---|
| 旧切块 + vector | 17/19（0.894737） | 15.5/19（0.815789） | 8.333333/19（0.438596） | 19/24 | `baseline_fixed_python.json`（v1 dev，k=3，23 块，python scope） |
| 旧切块 + hybrid=fused | 16/19（0.842105） | 15.5/19（0.815789） | 8.333333/19（0.438596） | 19/24 | 同文件；fused 与 hybrid 同值，Week06 口径 |

说明：这两行是 **v1 的 24 道 dev**（19 有答案/5 无答案）在固定切块、python scope、k=3 下的历史基线，用来核对 Week06 的方向，不与第 4 节的 48/60 直接做百分点差。旧 JSON 没有 MRR/拒答率字段；旧组的无答案题同样是 5/5 返回候选、拒答率未实现。

## 4. 对照实验 E1 / E2

### 4.1 k=3 四组（12 格）

数据来源：组 1 `v2_fixed_python_k3.json`、组 2 `v2_fixed_all_k3.json`、组 3 `v2_heading_python_k3.json`、组 4 `v2_heading_all_k3.json`（均 `split=dev`、60 题；每行数字来自对应报告该 mode 的 `summary`）。

| 组 | scope | 切块 | mode | hit | recall | MRR | precision | 有答案/总 |
|---|---|---|---|---|---|---|---|---|
| 1 | python | fixed | vector | 29/32 | 0.812500（26.0/32） | 0.807292（25.833333/32） | 0.437500（14.0/32） | 32/60 |
| 1 | python | fixed | keyword | 28/32 | 0.843750（27.0/32） | 0.812500（26.0/32） | 0.468750（15.0/32） | 32/60 |
| 1 | python | fixed | hybrid | 29/32 | 0.843750（27.0/32） | 0.828125（26.5/32） | 0.458333（14.666667/32） | 32/60 |
| 2 | all | fixed | vector | 37/48 | 0.583912（28.027778/48） | 0.604167（29.0/48） | 0.333333（16.0/48） | 48/60 |
| 2 | all | fixed | keyword | 38/48 | 0.648148（31.111111/48） | 0.704861（33.833333/48） | 0.381944（18.333333/48） | 48/60 |
| 2 | all | fixed | hybrid | 39/48 | 0.662037（31.777778/48） | 0.690972（33.166667/48） | 0.375000（18.0/48） | 48/60 |
| 3 | python | heading | vector | 29/32 | 0.906250（29.0/32） | 0.791667（25.333333/32） | 0.312500（10.0/32） | 32/60 |
| 3 | python | heading | keyword | 32/32 | 0.984375（31.5/32） | 0.916667（29.333333/32） | 0.333333（10.666667/32） | 32/60 |
| 3 | python | heading | hybrid | 32/32 | 0.984375（31.5/32） | 0.869792（27.833333/32） | 0.333333（10.666667/32） | 32/60 |
| 4 | all | heading | vector | 35/48 | 0.697917（33.5/48） | 0.590278（28.333333/48） | 0.243056（11.666667/48） | 48/60 |
| 4 | all | heading | keyword | 42/48 | 0.836806（40.166667/48） | 0.760417（36.5/48） | 0.291667（14.0/48） | 48/60 |
| 4 | all | heading | hybrid | 40/48 | 0.805556（38.666667/48） | 0.684028（32.833333/48） | 0.277778（13.333333/48） | 48/60 |

### 4.2 k=5 主对照（E1：fixed vs heading；E2：三模式）

数据来源：`v2_fixed_all_k5.json` 与 `v2_heading_all_k5.json`（均 `split=dev`、`scope=all`、k=5；数字来自 `modes.*.summary`）。

| 切块 | mode | hit@5 | recall@5 | MRR | precision@5 | 样本（有答案/总） |
|---|---|---|---|---|---|---|
| fixed | vector | 41/48 | 0.656829（31.527778/48） | 0.622917（29.9/48） | 0.229167（11.0/48） | 48/60 |
| fixed | keyword | 42/48 | 0.750579（36.027778/48） | 0.725694（34.833333/48） | 0.266667（12.8/48） | 48/60 |
| fixed | hybrid | 44/48 | 0.755787（36.277778/48） | 0.729861（35.033333/48） | 0.262500（12.6/48） | 48/60 |
| heading | vector | 39/48 | 0.812500（39.0/48） | 0.609028（29.233333/48） | 0.175000（8.4/48） | 48/60 |
| heading | keyword | 45/48 | 0.909722（43.666667/48） | 0.775000（37.2/48） | 0.191667（9.2/48） | 48/60 |
| heading | hybrid | 46/48 | 0.920139（44.166667/48） | 0.709028（34.033333/48） | 0.195833（9.4/48） | 48/60 |

控制变量：

- E1 固定 `scope=all`、`k`、同一批题、同一证据映射和同一 mode，只改 `chunk_mode`（fixed vs heading）；E2 固定 `scope=all`、同一 `chunk_mode`、同一 k，只改 `vector / keyword / hybrid`。两边都只跑 dev 60 题（48 有答案/12 无答案）。
- python 组只索引 `python-notes.md`，32 道有答案、28 道无答案（其中 16 道是证据在别的笔记、映射不到片段而被算成无答案），因此**不能**把 python 的 32/28 和 all 的 48/12 放同一列比较，也不能混用 19/24/48 分母。
- k=3 与 k=5 表分开；本节的 1 题在 48 道有答案上≈2.08pp。主对照的 48 道有答案/60 道总题是同一口径，无答案题不计入 hit/MRR 分母。
- 直接看 E1（k=5、all）：hybrid 下 heading 比 fixed hit 多 2/48（46 vs 44）、recall 多 7.888889/48（44.166667 vs 36.277778），但 MRR 少 1.0/48、precision 少 3.2/48；vector 下 heading 比 fixed hit 少 2/48（39 vs 41）；keyword 下 heading 多 3/48（45 vs 42），同时 recall/MRR 上升、precision 少 3.6/48。方向随 mode 变化，且差值在 1～3 题，不能写成「heading 全面稳定优于 fixed」。
- 直接看 E2（k=5、all、heading）：hybrid 相对 keyword 只多 1/48 hit（46 vs 45）、recall 多 0.5/48（44.166667 vs 43.666667），但 MRR 少 3.166667/48（34.033333 vs 37.2）、precision 多 0.2/48，且查询延迟约为 keyword 的 2.4 倍（0.011763 vs 0.004804 秒）。hybrid 相对 keyword 的收益只有 1 题，**测不出稳定差异**。

## 5. 分题型结果

以下主表取自 `v2_fixed_all_k5.json` 与 `v2_heading_all_k5.json` 的 `modes.hybrid.by_type`（k=5、scope=all、**hybrid**；主对照的融合行）。固定组为基准，差异列是 heading − fixed；MRR/recall 的分母都是 12 道有答案题，**1 题≈8.33pp**。

| 切块 | 题型 | 有答案 | hit | recall | MRR | 相对另一组的差异 |
|---|---|---|---|---|---|---|
| fixed | keyword | 12 | 11/12 | 0.791667（9.5/12） | 0.861111（10.333333/12） | 基准 |
| fixed | paraphrase | 12 | 11/12 | 0.875000（10.5/12） | 0.579167（6.95/12） | 基准 |
| fixed | multi_hop | 12 | 10/12 | 0.652778（7.833333/12） | 0.715278（8.583333/12） | 基准 |
| fixed | list_table_code | 12 | 12/12 | 0.703704（8.444444/12） | 0.763889（9.166667/12） | 基准 |
| heading | keyword | 12 | 12/12 | 1.000000（12.0/12） | 0.652778（7.833333/12） | hit +1/12；recall +2.5/12；MRR -2.5/12（排序变差） |
| heading | paraphrase | 12 | 10/12 | 0.833333（10.0/12） | 0.569444（6.833333/12） | hit -1/12；recall -0.5/12；MRR -0.116667/12（受损） |
| heading | multi_hop | 12 | 12/12 | 0.916667（11.0/12） | 0.773611（9.283333/12） | hit +2/12；recall +3.166667/12；MRR +0.7/12（受益最明显） |
| heading | list_table_code | 12 | 12/12 | 0.930556（11.166667/12） | 0.840278（10.083333/12） | hit 0/12；recall +2.722222/12；MRR +0.916667/12 |

五类题型的样本（`by_type` 的 `total / answerable / no_answer`）：

| 题型 | dev 总数 | all 组有答案/无答案 | python 组有答案/无答案 |
|---|---|---|---|
| keyword | 12 | 12/0 | 7/5 |
| paraphrase | 12 | 12/0 | 9/3 |
| multi_hop | 12 | 12/0 | 10/2 |
| list_table_code | 12 | 12/0 | 6/6 |
| no_answer | 12 | 0/12 | 0/12 |
| 合计 | 60 | 48/12 | 32/28 |

补充：默认候选 heading+keyword（k=5、all）的 `by_type` 中，相对 fixed+keyword 的 hit 变化是 keyword +1/12、paraphrase +1/12、multi_hop +1/12、list_table_code 0/12；recall 变化分别是 +2.0/12、+1.0/12、+2.666667/12、+1.972222/12；MRR 变化分别是 -0.833333/12、+1.616667/12、+0.5/12、+1.083333/12；precision 四类都下降。方向以 hit/recall 为主，但这是 12 题/类、每类 1 题≈8.33pp 的结果，不能过度解释成「哪一类稳定提升」。

两个具体例子（题号 + 问题 + 排名变化）：

1. **q20（multi_hop，受益）**：「用 Pydantic 描述外部数据时，一个列表字段希望允许省略，另一个字段只允许固定几个值，分别采用什么写法？」证据是 `notes/python-notes.md:72`（`= Field(default_factory=list)`）和 `:76`（`class X(StrEnum)`）。fixed 块 `L67-L74` 只覆盖前一写法、`L73-L80` 只覆盖后一写法，两个证据被边界拆开，fixed 三种 mode 都 miss；heading 块 `L67-L79` 同时覆盖两行，heading+keyword 第 2 名、heading+hybrid 第 4 名命中。这是「切块合并两块证据」带来的直接收益。
2. **q14（paraphrase，受损）**：「记录中某个键必须存在，缺失时希望立即报错，不采用默认值，笔记建议怎样读取？」证据是 `notes/python-notes.md:39`（`d["k"]`）。fixed+hybrid 命中第 5 名；heading 后 keyword 仍能单独命中第 4 名，但 vector 把它排到第 43 名，hybrid 的 RRF 被 vector 拖出 top-5，heading+hybrid 变为 miss。这是 heading 下 paraphrase 类从 11/12 降到 10/12 的一个具体损失。

## 6. 错误分析

计数口径：主对照 `v2_heading_all_k5.json` 的 hybrid 只有 2 个 miss（q14、q40），不足以覆盖 5 类；下表把 **6 组 k=5、scope=all**（fixed/heading × vector/keyword/hybrid）的 **31 个 miss 事件**按主因归类（同一题在不同配置重复出现会重复计数，每个事件只归一类）；12 道 `no_answer` 题单列为「语料没有」，不并入 31。数据来源为各组 `cases.*.metrics.hit=0` 与 `first_relevant_rank=null`，辅以 `misses` 输出和逐块全量排名探查（全量探查只用于找原因，不是正式指标；hybrid 的全量名次会随 k 变化，不能直接和 k=5 图表比较）。

| 类型 | 数量 | 例子（题号/query） | 判断依据 | 可修性 |
|---|---|---|---|---|
| 切块错 | 9 | q20（fixed 三种 mode 全 miss、heading vector 也 miss，heading 关键词/融合命中）；q43；heading vector 的 q02、q13、q34、q53 | fixed 的 q20 把 `L67-L74` 与 `L73-L80` 拆开，heading 的 `L67-L79` 合并后命中；q43 的 `L31-L38`/`L37-L44` 在 heading 合并为 `L31-L44` 后 vector 从 miss 变第 4；q34 的 heading 块 `L134-L146` 把五条规则混在一起，vector 从 fixed 第 4 掉到 miss（全量探查第 14） | 可修：调整 heading 的 `max_lines`/小节内再切、必要时保留重叠或按行把过长小节拆开；对多行证据用合并块或允许一个块内多小节 |
| 关键词没命中 | 9 | q25（「把它的表示打印出来」无 `repr` 字样）；q39（「怎样导入」无 `import` 字样）；q01、q07、q40 等 | q25 的 keyword 在 fixed/heading 都是 rank 7/15 之外，vector 能命中第 2 名；q39 keyword rank 7/16，vector 命中第 2；q01 的「消息/各占一行」和原文「一堆东西/一行一行」词面不一致 | 可修：扩展同义词/中英标识符映射、停用词处理，或用 hybrid/查询扩展；但会改变冻结的评测口径，需要新版本题集一起重跑 |
| 向量漂移 | 7 | q14（「必须存在、缺失立即报错」）；q27；q29（fixed vector）；q40（fixed vector、fixed hybrid） | q14 的 vector 全量排到第 43，前 5 被「卡住了/check_env」的排错章节占据，而正确表在 python `L31-L44`，keyword 单独能命中第 4；q27/q29 的 query 也被流式/check_env 邻近块吸引 | 可修但成本高：领域内 reranker、标题/小节路径参与召回或换 embedding；短笔记上单靠 vector 对「报错/JSON」等词容易漂到同主题章节 |
| 融合稀释 | 3 | fixed hybrid q07；heading hybrid q14、q40（主对照的 2 个 miss 都在这里） | q14：heading keyword 命中第 4、vector 第 43，hybrid 的 RRF 结果 miss；q40：heading keyword 命中第 5、vector 第 6，hybrid miss；q07 fixed vector 命中而 keyword miss，hybrid 也 miss | 可修：调 RRF 的 rank_constant/权重、只对两路都靠前的候选加权，或融合后加 reranker；但参与调参会消耗 holdout 纪律，需在 dev 上做独立验证 |
| 排序错 | 3 | fixed vector q01；heading vector q29、q40 | 全量排名探查中 q01 的相关块在 fixed/heading 为第 8/4（同一证据 `python:24`）；heading vector 的 q29/q40 都在第 6 名，刚好被 k=5 截断；keyword 在 q29 能进前 2、q40 能进第 5 | 可修：增大 k、rerank 或对多证据题做聚合；但 k=5 是冻结的主对照，不能拿 holdout 调 k |
| 语料没有（单列） | 12 | q06「这份笔记建议每天花多少分钟复习 Python？」 | `no_answer` 类 12 道题 `answerable=false`、`evidence=[]`；all 组每组 `no_answer_count=12`、`no_answer_with_candidates=12`、`correct_refusal_rate=0.0`；语料没有「每天复习分钟」的规则（「20 分钟规则」说的是卡住时，不是每日时长） | 不能靠切块/加块修；需要阈值、拒答分类器或覆盖检查。否则检索层永远给候选 |

无答案题：正确拒答率 = **0/12（0.0）**；返回候选 = **12/12（100%）**；解释：
- all scope 的 6 组（fixed/heading × 三 mode）都是 `correct_refusal_rate=0.0`、`no_answer_with_candidates=12`：每题都返回了 top-k 候选。检索层没有分数阈值、没有拒答动作，所以这不是「模型答了」，而是系统没有拒答出口；只要下游把候选当答案，就有 12/12 的误答风险。
- python scope 的 28 道无答案中有 16 道是「证据在别的笔记、映射不到片段」造成的，不是题集真正的无答案；该组 28/28 返回候选、拒答率 0/28，不能拿来估计真实无答案率。
- 改进优先于换模型：先在 dev 上建立 no-answer 分数/证据覆盖阈值并单独测拒答率，不要用 holdout 调阈值。

## 7. 成本与延迟

下表为 k=3 的四组（数据来自 `v2_fixed_python_k3.json`、`v2_fixed_all_k3.json`、`v2_heading_python_k3.json`、`v2_heading_all_k3.json`；k=5 的 all 两组另有记录，来自 `v2_fixed_all_k5.json`、`v2_heading_all_k5.json`）。`index_seconds` 为建索引耗时（含加载本地 embedding 模型），单次检索平均秒取自各报告 `modes.*.latency_seconds_mean`；所有检索都只做本地 bge-small + 内存 Qdrant，无外部向量库服务，检索阶段 0 次模型生成调用。

| 组 | 块数 | 建索引秒 | 单次检索平均秒（vector/keyword/hybrid） | 备注 |
|---|---|---|---|---|
| fixed python | 23 | 1.056 | 0.006791 / 0.001277 / 0.007990 | k=3，32 有答案/28 无答案 |
| fixed all | 175 | 11.94 | 0.007100 / 0.006676 / 0.013722 | k=3，48 有答案/12 无答案 |
| heading python | 15 | 1.000 | 0.006719 / 0.001075 / 0.007747 | k=3，32 有答案/28 无答案 |
| heading all | 59 | 4.99 | 0.007007 / 0.004868 / 0.011796 | k=3，48 有答案/12 无答案 |

k=5 的 all 两组：fixed 175 块、`index_seconds=11.532`、latency `0.007058 / 0.006724 / 0.013541`；heading 59 块、`index_seconds=4.904`、latency `0.006910 / 0.004804 / 0.011763`（来自 `v2_fixed_all_k5.json`、`v2_heading_all_k5.json`）。块数 fixed vs heading：all 175→59（少 116 块），python 23→15（少 8 块）。本表的 `index_seconds` 是三 mode 共享的向量索引耗时；若系统只部署 keyword，可省掉向量索引/查询 embedding，但本次没有单独测 keyword-only 建索引时间，不编造数字。

值不值：
- **换 heading 切块：值。** all 上块数 175→59，建索引 11.94→4.99 秒（少 6.95 秒，约 58%），单次 keyword 约 6.68→4.87 毫秒；在 keyword 下 hit 42/48→45/48、recall 0.750579→0.909722、MRR 0.725694→0.775000，precision 0.266667→0.191667 有下降（块更长），但总体检索覆盖与排序收益大于精度损失；若引用粒度/精度优先，需要另调 `max_lines` 或加精排。
- **换 hybrid：作为默认不值。** heading 下 hybrid 比 keyword 只多 1/48 hit、recall 多 0.5/48，MRR 反而少 3.166667/48，查询延迟约 2.4 倍（0.011763 vs 0.004804 秒）；在测得稳定收益前，没有理由为默认方案引入 embedding 查询依赖。vector 单独更差（heading 39/48，低于 keyword 45/48 和 hybrid 46/48）。
- **总体：** 成本差异主要来自切块后的索引规模，heading 的优势明显；mode 的收益在 1～3 题量级，不值得为 hybrid 多付延迟。这个结论只针对本语料和 k=5。

## 8. 留出复核（E3，最后只跑一次）

> 已于 2026-12-17T20:21:17+08:00 只跑一次；默认方案在跑之前已固定为 **scope=all、chunk=heading、mode=keyword、k=5**（不因 holdout 结果改）。来源：`projects/notes_rag/baselines/v2_holdout_default_k5.json`（`split=holdout`、15 题=12 有答案+3 无答案、59 块、`index_seconds=5.481`、keyword 查询延迟 0.004871 秒）。

| 方案 | hit@5 | recall@5 | MRR | precision@5 | 样本（有答案/总） | 与 dev 一致？ |
|---|---|---|---|---|---|---|
| 选定的默认方案：all + heading + keyword | 11/12（0.916667） | 0.833333（10.0/12） | 0.875000（10.5/12） | 0.200000（2.4/12） | 12/15 | 基本一致（hit 折合 44/48 vs dev 45/48，差 1 题；recall 低、MRR/precision 高；均在 12 题样本的 1 题≈8.3pp 波动内） |

不一致时怎么解释：
- 判定为**基本一致、不据此改默认**：holdout 的 hit 11/12（91.67%，折合 44/48）与 dev 的 45/48（93.75%）只差 1 题；recall 0.833333（10/12）低于 dev 的 0.909722（43.666667/48），MRR 0.875（10.5/12）高于 dev 的 0.775（37.2/48），precision 0.200000（2.4/12）略高于 dev 的 0.191667（9.2/48）。holdout 只有 12 道有答案题（1 题≈8.3pp），1～2 题差异不能当成稳定效应；无答案 3 道仍全部返回候选、正确拒答率 0/3（0.0），与 dev 的 0/12 一致。语料、题集和默认方案均未因此改动。

## 9. 结论与边界

- 默认方案与理由：
  - 默认选 **`scope=all` + `chunk_mode=heading` + `mode=keyword` + `k=5`**。理由：all 语料才覆盖 48 道有答案题（python 只有 32）；heading+keyword 在 k=5 上 hit 45/48、recall 0.909722（43.666667/48）、MRR 0.775000（37.2/48）；heading+hybrid 虽然 hit 46/48、recall 0.920139（44.166667/48），但只多 1/48 hit、recall 多 0.5/48，MRR 少 3.166667/48，查询延迟约 2.4 倍，**测不出稳定差异**，所以选更简单、查询时不依赖 embedding 的 keyword。相对 fixed+keyword，heading+keyword 的 hit 多 3/48（45 vs 42）、recall 多 7.638889/48、MRR 多 2.366667/48，块数 59 vs 175、建索引 4.904 vs 11.532 秒；代价是 precision 少 3.6/48（0.191667 vs 0.266667），这点必须保留。
  - 负结论：heading 相对 fixed 的 hit 差在三种 mode 下是 vector −2/48、keyword +3/48、hybrid +2/48，方向翻转且量级只有 1～3 题；hybrid 相对 keyword 也仅 +1/48～+2/48。**这些差异都测不出稳定差异**；选 heading+keyword 是工程取舍（少块、较快索引、hit/recall/MRR 同向），不是宣称统计上全面胜出。
- 哪类题有稳定收益、哪类没有：
  - 在 hybrid 的 k=5/all 分题型中，heading 对 multi_hop 最明显：hit 10/12→12/12（+2/12）、recall +3.166667/12、MRR +0.7/12；list_table_code 的 hit 不变（12/12）但 recall +2.722222/12、MRR +0.916667/12；keyword 的 hit +1/12 但 MRR −2.5/12；paraphrase 反而 hit 11/12→10/12（−1/12）、recall −0.5/12、MRR −0.116667/12，是受损项。默认 keyword 下 heading 对 keyword/paraphrase/multi_hop 的 hit 各 +1/12、list_table_code 0/12，keyword 类 MRR −0.833333/12，precision 四类都略降。
  - 因此**没有哪一类在所有 mode、所有题型上都稳定受益**：multi_hop 在 heading 上较一致地受益（和 q20 这类跨行证据合并有关），paraphrase 有明确反例（q14 被 vector 排名拖出、融合稀释）；每类只有 12 道有答案题（1 题≈8.33pp），不能把 +1/12 当成稳定结论。q53 六招列表需要 6 个块而 k=5 最多返回 5 块，这类多证据列表题也是 ceiling 限制之一。
- 样本量边界（48 题 1 题≈2.08pp；15 题留出上 1 题≈8.3pp）：
  - 48 道有答案 dev 上，hit 差 1 题=2.08pp、2 题=4.17pp、3 题=6.25pp；分题型 12 道有答案上 1 题=8.33pp。holdout 15 题（12 有答案/3 无答案）上 1 题≈8.3pp，所以 holdout 只适合看方向是否一致，不适合用来证明 1～2 题差异。题集 24/19（v1）不能和 v2 的 48/12 混用；python 的 32 有答案/28 无答案也不能当 48/12 解读。
- 什么条件下改变默认：
  - 若在更大的独立 dev/新版本题集上，hybrid 相对 keyword 的 hit 增益稳定超过 2 题且 MRR/延迟可接受，可把 mode 改为 hybrid；若引用精度、可读性优先（当前 heading 的 precision 0.191667 低于 fixed 的 0.266667），应调小 heading 的 `max_lines`、按小节再切或改回 fixed+keyword；若笔记结构/标题约定改变，必须重跑 dev 后再改默认；若业务要求答案必须覆盖所有无答案/未收录问题，先补拒答方案，不能只换检索 mode。holdout 结果只用于核对，不作为本轮的调参依据。
- 什么条件下才考虑接回 agent：
  - 先满足三个门槛再谈：① 无答案题拒答率从当前的 0/12 做起来（阈值或独立的覆盖/拒答判定，并在 no-answer 上单独验证），否则 12/12 返回候选会被 agent 当成可答；② 有比 48 道有答案 dev 更大的评测集与 holdout 一致结果，确认 hit/recall/MRR 的差异不是 1～3 题噪声；③ 生成层能带着证据引用、拒答和可追溯的失败处理，且成本/延迟满足预算。当前只有检索层指标、48 道 dev、`misses` 手工归因，**不建议现在把检索结果直接接回生成 agent**。

## 10. 已知缺陷与下一步

- 已知缺陷：
  - 无答案题没有阈值，6 个 all 组均 `correct_refusal_rate=0.0`、`no_answer_with_candidates=12`；python 组还有 16 道 scope 导致的假性无答案，跨 scope 不能直接比。
  - 样本小：dev 有答案 48 题、每类 12 题；holdout 只跑一次且只有 12 道有答案；很多差异是 1～3 题。没有置信区间/显著性检验，报告只给计数和边界。
  - 切块有长度/边界权衡：heading 块更长导致 precision 下降（all heading 各 mode 均低于 fixed）；fixed 对 q20/q43 等跨行证据会把证据拆开；q53 需要 6 个证据块而 k=5 最多 5 个块，hit 只要求第一个相关块，不能代表六招全部召回。
  - 错误分类的 31 个 miss 事件来自 6 组配置，存在同题跨配置重复计数；主因归类是人工判断（如 q53 归切块错/多证据结构），全量排名探查不是正式 JSON 指标，hybrid 的全量名次受 k 影响；`misses.py` 只能机械区分「候选无相关片段」和「相关片段在 k 外」。
  - keyword 只有固定分词/BM25，无同义词、无中英文映射、无停用词；vector 在短笔记上会漂到同主题章节；RRF 的固定 `rank_constant=60` 没有在 dev 上系统调参（避免污染 holdout，但也意味着未最优）。
  - 本任务只测检索，不测生成答案正确性、引用忠实度、延迟端到端；旧 v1 基线与 v2 题集/语料不同，只作历史方向对照。
- 下一步：
  - 在 dev 上单独设计并评估拒答阈值/覆盖检查（记录拒答率、误拒率、误答风险），不要用 holdout 调阈值；扩大 dev/按题型补题，给每题置信区间或至少做配对差异报告。
  - 针对切块做消融：heading `max_lines`、是否保留小节内重叠、多证据题是否合并/重排；针对排序做 reranker/聚合实验，均在独立 dev 验证后再考虑替换默认。
  - 对多证据/列表题单独看 recall 和完整覆盖（如 q53 的 6 招），不只用 hit；接生成 agent 前先完成拒答、引用、失败处理与更大评测集验证。

## 附：运行记录

| 时间 | 命令/报告 | 结果 | 备注 |
|---|---|---|---|
| 2026-12-11 20:53:54 | `v2_fixed_python_k3.json`（组 1） | 23 块；vector 29/32、keyword 28/32、hybrid 29/32（k=3） | 32 有答案/28 无答案；refusal 0.0 |
| 2026-12-11 20:54:16 | `v2_fixed_all_k3.json`（组 2） | 175 块；vector 37/48、keyword 38/48、hybrid 39/48（k=3） | 48 有答案/12 无答案；refusal 0.0 |
| 2026-12-11 20:54:28 | `v2_heading_python_k3.json`（组 3） | 15 块；vector 29/32、keyword 32/32、hybrid 32/32（k=3） | 32 有答案/28 无答案；refusal 0.0 |
| 2026-12-11 20:54:49 | `v2_heading_all_k3.json`（组 4） | 59 块；vector 35/48、keyword 42/48、hybrid 40/48（k=3） | 48 有答案/12 无答案；refusal 0.0 |
| 2026-12-11 20:55:11 | `v2_fixed_all_k5.json`（E1 旧切块） | 175 块；vector 41/48、keyword 42/48、hybrid 44/48（k=5） | 48 有答案/12 无答案；refusal 0.0 |
| 2026-12-11 20:55:34 | `v2_heading_all_k5.json`（E1/E2 新切块） | 59 块；vector 39/48、keyword 45/48、hybrid 46/48（k=5） | 48 有答案/12 无答案；refusal 0.0 |
| 2026-12-17 | `.venv\Scripts\python.exe -m projects.notes_rag.misses --report projects/notes_rag/baselines/v2_heading_all_k5.json --mode hybrid` | 48 有答案、46 命中、2 miss（q14、q40）；12 无答案、12 返回候选、拒答率 0.0 | 错误分类见第 6 节 |
| 2026-12-17 20:21:17 | `v2_holdout_default_k5.json`（scope=all、heading、keyword、k=5） | hit@5 11/12（0.916667）、recall@5 0.833333（10/12）、MRR 0.875（10.5/12）、precision@5 0.200000（2.4/12）；12 有答案/3 无答案；拒答率 0.0 | 只跑一次；index 5.481 秒；keyword 查询均值 0.004871 秒；结果与 dev 基本一致 |
| 2026-12-17 | `.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.check_day74`；`.venv\Scripts\python.exe -m pytest tests/test_notes_rag_baseline.py -q`；`.venv\Scripts\python.exe -m ruff check projects/notes_rag tests/test_notes_rag_baseline.py` | `check_day74` 3/3 PASS（题集/旧基线/语义切块）；pytest 4 passed in 1.50s；ruff All checks passed | 终验通过 |
