# Day75：RAG 项目 v2 对照实验与评测报告

> 目标：在冻结的 v2 题集上，把「切块方式 × 检索模式」的四组对照跑出来，按题型拆指标，
> 做错误分类，写一份能追溯到 JSON 的报告。
>
> 预计约 1 个自然日：跑命令 0.5～1 小时；整理表格与错误分析 2～3 小时；写报告 2～3 小时；
> 留出复核 0.5 小时。**不要为了凑时间加实验**，矩阵固定，见下。

## 0. 开始之前

先确认两件事：

1. `check_day74` 仍 3/3，题集 75 题（60 dev + 15 holdout）没改过；
2. 读懂报告 JSON 里有什么：`projects/notes_rag/baseline.py` 会写
   `summary`（整批）、`by_type`（分题型）、`cases`（逐题排名与指标）、
   `latency_seconds_*`（单次检索延迟）、`index_seconds`（建索引耗时）。
   报告里的 `mean_mrr`、`correct_refusal_rate`、`first_relevant_rank` 是 Day75 新增字段。

**留出纪律**：下面所有命令都只跑 dev；holdout 只在报告结论写完后跑一次（见任务 D），
跑前不看、跑后不改题、不拿它调参数。

## 1. 任务 A：四组对照 + 两种 k

统一命令模板（仓库根目录）：

```text
.venv\Scripts\python.exe -m projects.notes_rag.baseline `
  --scope <python|all> --chunk-mode <fixed|heading> `
  --questions projects/notes_rag/data/questions_v2.json --split dev `
  --k <3|5> --modes vector,keyword,hybrid `
  --out projects/notes_rag/baselines/<文件名>.json
```

先跑 4 组 k=3（共 12 格）：

| 组 | scope | chunk-mode | 输出文件 |
|---|---|---|---|
| 1 | python | fixed | `v2_fixed_python_k3.json` |
| 2 | all | fixed | `v2_fixed_all_k3.json` |
| 3 | python | heading | `v2_heading_python_k3.json` |
| 4 | all | heading | `v2_heading_all_k3.json` |

再跑 E1/E2 的主对照 k=5（只跑 all，共 6 格）：

| 对照 | scope | chunk-mode | 输出文件 |
|---|---|---|---|
| E1 旧切块 | all | fixed | `v2_fixed_all_k5.json` |
| E1/E2 新切块 | all | heading | `v2_heading_all_k5.json` |

**注意分母**：`scope=python` 只建 `python-notes.md` 的索引，v2 dev 里有些题的证据在别的
笔记里，`project_relevance` 映射不到片段，会被算成「无答案题」。所以 python 组的
`answerable_count` 会小于 48，这是正常的，报告里必须写该组实际分母，不能拿 48 当分母。
`scope=all` 的 dev 有答案题应为 48 道。

每跑完一组，先看控制台打印的 `[配置] 块数=… 题数=60`、每个 mode 的 `mean_mrr`
和分题型行；数字异常先停下来查，不要继续跑后面的。

## 2. 任务 B：分题型与错误分析

### 2.1 分题型

`by_type` 已经在每组 JSON 里。报告要回答：

- 五类题型（`keyword` / `paraphrase` / `multi_hop` / `list_table_code` / `no_answer`）
  分别有多少有答案题、多少无答案题；
- 哪类题 heading 切块相对 fixed 有收益、哪类受损；
- 至少举 2 个具体 query 的例子（题号 + 问题原文 + 排名变化）。

### 2.2 错误分类

先机械列出 miss：

```text
.venv\Scripts\python.exe -m projects.notes_rag.misses `
  --report projects/notes_rag/baselines/v2_heading_all_k5.json --mode hybrid
```

它把 miss 分成两类：「候选里没有相关片段」和「相关片段排在前 k 之外」，并打印题号、
题型、问题、排名。**它不替你判断语义原因**；你要按 PLAN 第七节的表归类
（切块错 / 关键词没命中 / 向量漂移 / 融合稀释 / 排序错 / 标注歧义 / 语料没有），
至少覆盖 5 类，每类写：数量、1 个例子、能不能修、怎么修。

无答案题的「正确拒答率」当前应是 0：检索永远返回 top-k，没有阈值。把它写进错误分析，
不要写成「模型答了」。

## 3. 任务 C：成本与延迟

从每组 JSON 抄：

- `index_seconds`：建索引耗时（含加载 embedding 模型）；
- `latency_seconds_mean`：单次检索平均延迟（每次 mode 单独记）；
- `chunk_count`：块数（fixed vs heading 的规模差）；
- 依赖：本地 bge-small 缓存，无外部向量库服务；检索 0 次模型调用。

判断「换来的收益值不值得这些代价」，结论可以是否定的。

## 4. 任务 D：留出复核（最后一步）

dev 上的结论、默认方案都写死之后，只跑一次：

```text
.venv\Scripts\python.exe -m projects.notes_rag.baseline `
  --scope all --chunk-mode <你选定的切块> --questions projects/notes_rag/data/questions_v2.json `
  --split holdout --allow-holdout --k 5 --modes vector,keyword,hybrid `
  --out projects/notes_rag/baselines/v2_holdout_default_k5.json
```

留出集 15 题（12 有答案 / 3 无答案），1 题 = 8.3 个百分点；只能写「一致/不一致」，
不能用它回头改默认方案。跑完把原始 JSON 保留，不覆盖。

## 5. 写报告

按 [day75_报告.md](day75_报告.md) 的十节填写。硬要求：

- 每个数字带分子/分母（如 `hit@5 = 38/48`），不要只写 0.7917；
- 报告里的数字必须能指回某一组 JSON；
- 结论要写样本量边界：48 题上 1 题 ≈ 2.08 个百分点，15 题留出上 1 题 ≈ 8.3 个百分点；
- 负结论如实写：如果 heading 与 fixed、三种 mode 之间的差异 ≤1～2 题，就写「测不出稳定差异」，
  并说明默认选哪个、为什么（通常选更简单、依赖更少的方案）。

## 6. 验收与判分点

交付物：

- 6 组 dev JSON（4 组 k=3、2 组 k=5）＋1 组 holdout JSON；
- `day75_报告.md` 十节填完，无「待填」；
- `misses` 至少跑过主对照的一组，错误分类表覆盖 ≥5 类。

判分点（每条都要有证据）：

1. **对照完整且同口径**：E1（fixed vs heading）和 E2（keyword/vector/hybrid）的控制变量
   写清，分母是各组实际 `answerable_count`，没有混用 19/24/48。
2. **分题型**：五类都有数字与至少 2 个具体例子，能说出哪类受益/受损。
3. **错误分析**：≥5 类，每类有数量、例子、可修性；无答案题拒答率如实写 0。
4. **成本/延迟**：建索引、单次检索、块数都有数字，读得出「值不值」。
5. **留出纪律**：只在最后跑一次，报告写清与 dev 一致/不一致，没有拿留出调参。
6. **结论边界**：默认方案与理由、什么条件下改变默认、什么条件下才考虑接回 agent；
   样本量小时不夸大差异，负结论不粉饰。

## 7. 常见坑

- **scope 混用**：python 组分母不是 48；不要跨 scope 直接比 hit。
- **k 混用**：k=3 和 k=5 的表分开写，不能把不同 k 的数字放进同一列。
- **把 no_answer 算进 hit 分母**：`mean_hit` 的分母是有答案题；无答案题单独报。
- **用 hit 下结论**：块少、k=5 时 hit 容易饱和，重点看 recall/MRR/precision 和分题型。
- **跑完 holdout 再改默认**：这是泄露；改了就重写题集、重新冻结。
- **手抄数字**：从 JSON 抄，别从旧聊天记录抄；旧数字只在「基线」一节作历史对照。

## 8. 做完之后

告诉 AI「Day75 报告写好了」，AI 会按上面的判分点检查：
先读报告与 JSON 是否对得上，再跑 `check_day74`、`pytest tests/test_notes_rag_baseline.py`
和 `ruff`，确认没有改坏 Day74 的东西。**验收通过前不清理、不提交。**
