# Day74：RAG 项目 v1（打包复用、切块升级、评测脚本、扩展题集）

约 1 个自然日。今天不写 agent，也不改 Week05/06 的旧练习；把已经验收过的检索与评测
代码收进一个能独立跑的项目，再补上 Day75 要用的题集与基线。

前置已通过：Week05/06 闭卷复验（2026-12-04）。

## 0. 先看清楚目录

```text
projects/notes_rag/
├─ PLAN.md                 # 六步提升方案（今天做第 1～4 步）
├─ rag_core.py             # 复用 Week05：加载/切块/向量化/检索/校验（AI 搬好）
├─ evaluation.py           # 复用 Week06：关键词/融合/指标（AI 搬好）
├─ questions.py            # 题集结构校验（AI 提供）
├─ chunking.py             # 任务 A：你要实现的 chunk_heading
├─ baseline.py             # 任务 C：评测入口（AI 提供，不用改）
├─ check_day74.py          # 检查器（三部分）
├─ data/questions_v1.json  # 旧 30 题，只读，不要改
└─ baselines/              # 基线报告输出目录
```

先读 `projects/notes_rag/PLAN.md` 第 1～4 步，再按下面顺序做。

## 1. 任务 A：实现 `chunk_heading`

在 `projects/notes_rag/chunking.py` 里实现：

```python
def chunk_heading(documents: list[Document], max_lines: int = 40) -> list[Document]:
```

完整规则在函数的 docstring 里，交付前逐条对照：

- 标题行 = 行首 1～6 个 `#` + 一个空格 + 标题文字；代码围栏 ``` 内不算标题；
- 第一块从第 1 行开始；每遇到标题行开新块；超长段按 `max_lines` 续切；
- 块不重叠、覆盖全文；`metadata` 恰有 `source` / `line_start` / `line_end` / `heading`；
- `heading` 是「函数 > 默认参数」这种标题路径，首行无标题时为 `""`；
- `id` 为 `"notes/python-notes.md#L1-L8"` 这种格式；`page_content` 是原行用 `\n` 连接。

自查（不用等全部做完）：

```powershell
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.check_day74
```

先只看第 3 段；它会逐项说哪一块行号/标题路径/id 不对。

如果「什么算标题行」「heading 填当前标题还是完整路径」不清楚，先跑这个 0 模型调用的
小演示（手写样本 + 真实笔记的标题行 + 块起点示例）：

```powershell
.venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day74\day74_heading_detection_demo.py
```

如果没接触过正则表达式或栈，先补这两个前置演示（各约 5 分钟，0 模型调用）：

```powershell
.venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day74\day74_regex_basics_demo.py
.venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day74\day74_stack_basics_demo.py
```

## 2. 任务 B：扩题集 `data/questions_v2.json`

出题清单、分批与五类判据见
[day74_questions_v2_出题清单.md](<weeks/week10_portfolio/demos/day74/day74_questions_v2_出题清单.md>)。
`questions_v2.json` 骨架已由 AI 建好（30 道 v1 题、`type` 留空、旧 holdout 降为 dev）。

新建 `projects/notes_rag/data/questions_v2.json`（不要改 v1）。顶层：

```json
{"schema_version": 2, "cases": [case, ...]}
```

每道 case 的必需字段与 v1 相同：`id`、`split`（dev/holdout）、`question`、
`answerable`（bool）、`expected`、`evidence`（`[{source, line_start, line_end}]`），
v2 起**每题必须带 `type`**，取以下五类之一：

| type | 考什么 | 例子方向 |
|---|---|---|
| `keyword` | 关键词命中 | 问「setdefault 怎么用」，原文有 `setdefault` |
| `paraphrase` | 换个说法也能找到 | 问「怎样给函数参数一个默认列表」，原文写「默认可变参数」 |
| `multi_hop` | 需要两段证据/两个小节 | 问「列表 append 和字符串 join 怎么配合拼多行」 |
| `list_table_code` | 列表/表格/代码块 | 问「README 里列了哪几种异常处理顺序」 |
| `no_answer` | 原文没有答案 | 问「怎么部署到 Kubernetes」，expected 写「原文未涉及」，evidence 为 `[]` |

数量与比例：**60～90 题**，dev : holdout 约 **4 : 1**，五类都要有；holdout 至少 12 题。
出题依据只用 `notes/` 下 4 份原文；每题 evidence 的 `line_start/line_end` 必须是真实行号
（1 起、闭区间、`line_start <= line_end`）。`no_answer` 不要给假证据。

规则：

- 新留出集出完就冻结：出完题后不要再用它调切块/检索/参数，也不要看它的检索结果；
- 题目沿用 v1 的 id 风格（`q01`…，不要和 v1 重号；可另起 `v2_q01`）；
- 顶部加 `annotation_provenance`，写清哪些题是你自己读原文出的、哪些参考了 v1；
- 自查：检查器第 1 段会查数量、题型、比例、重复题、evidence 行号范围。

## 3. 任务 C：跑基线矩阵

旧基线（Week06 数字）已经由 AI 跑好：`baselines/baseline_fixed_python.json`，
检查器第 2 段会核对它。你要跑的是**两种切块 × 两个语料范围**：

```powershell
# 1) 旧切块 + 单文件（应复现 Week06：23 块、vector 0.894737、hybrid 0.842105）
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.baseline --scope python --chunk-mode fixed --modes vector,keyword,hybrid

# 2) 旧切块 + 全部 4 份笔记
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.baseline --scope all --chunk-mode fixed --modes vector,keyword,hybrid

# 3) 语义切块 + 单文件（需要先完成任务 A）
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.baseline --scope python --chunk-mode heading --modes vector,keyword,hybrid

# 4) 语义切块 + 全部 4 份笔记
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.baseline --scope all --chunk-mode heading --modes vector,keyword,hybrid
```

每次会打印块数、k、题数、三种模式的 `mean_hit` / `mean_recall` / `mean_precision`，
并把完整报告写到 `projects/notes_rag/baselines/baseline_<chunk>_<scope>.json`。
把四组数字填进 `weeks/week10_portfolio/demos/day74/day74_记录.md` 的表格。

今天是**复现与记录**，不是下结论：不要写「语义切块更好」，先看数字和样本量。

## 4. 验收

```powershell
# 三段检查：题集、旧基线、语义切块
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.check_day74

# 离线测试（4 个，不联网、不加载模型）
.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider tests/test_notes_rag_baseline.py -q

# 风格
.venv\Scripts\python.exe -m ruff check projects/notes_rag tests/test_notes_rag_baseline.py
.venv\Scripts\python.exe -m ruff format --check projects/notes_rag tests/test_notes_rag_baseline.py
```

判分点（6 条，验收时逐条对照）：

1. `chunk_heading` 按规则实现：行号连续、标题路径正确、id/metadata 正确、40 行截断；
2. `questions_v2.json` 60～90 题、五类齐全、dev/holdout 约 4:1、留出出完即冻结；
3. 题集 evidence 行号真实、`no_answer` 不给假证据、没有重复题；
4. `baseline --scope python --chunk-mode fixed` 数字与 Week06 一致（23 块、0.894737/0.842105）；
5. 四组基线都跑完，记录文件里的数字与报告 JSON 对得上；
6. 记录里的观察只写「看到了什么」，不把 1 题差异说成整体优劣；能说出样本量的约束。

## 5. 常见坑

- 行号从 1 开始，`line_end` 是闭区间；`splitlines()` 会去掉行尾换行，别让块正文多/少一行；
- 标题路径是从顶层到当前标题用 `" > "` 连接，不是只存当前标题；
- 旧切块有 2 行重叠，块起点不一定是上一块末行 + 1；语义切块才要求不重叠；
- 代码块里的 `# 注释` 不是标题，别把围栏内算进去；围栏状态要在**扫描循环**里维护，
  单行判定函数只负责「这一行长什么样」。
- 出题时先读原文再写 evidence 行号，不要凭印象写；写完用检查器第 1 段核对；
- holdout 出完就冻结，跑基线和调参只看 dev 的题集（`split_cases` 已按 dev 过滤）。
