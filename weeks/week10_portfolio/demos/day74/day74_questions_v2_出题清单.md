# Day74 任务 B：`questions_v2.json` 出题清单

已建好 `projects/notes_rag/data/questions_v2.json`：前 30 题从 v1 搬来，`type` 留空，
原 `q25~q30`（已暴露的 holdout）统一改成 `dev`。现在 30 题全是 dev，holdout 为空。

目标：**75 题 = 60 dev + 15 holdout**，五类各约 15 题。新增 30 道 dev + 15 道新 holdout，
新 holdout 写完即冻结。

## 1. 先补 30 道 v1 题的 type

五类的判据（按题目考什么分类，不是按问题里有没有关键词）：

| type | 判据 | 数量目标 |
|---|---|---|
| `keyword` | 题面里有原文的独特词/函数名，靠词就能命中 | 15 |
| `paraphrase` | 题面换了说法，关键词对不上，要靠语义 | 15 |
| `multi_hop` | 要 2 段证据（两个小节/两处代码）才能答全 | 15 |
| `list_table_code` | 答案在列表、表格或代码块里 | 15 |
| `no_answer` | 原文没有答案；`expected` 写「原文未涉及」，`evidence` 为 `[]` | 15 |

补 type 时顺手检查：v1 里 `evidence` 为空的题是不是真的 `no_answer`；不是就补证据。

## 2. 新增题的 5 个方向（只给方向，题目、答案、行号由你写）

- **keyword**：`notes/python-notes.md` 的「踩过的坑 / 可变默认参数」；`notes/流式块解剖.md`
  的「四类块的真实取值」；`notes/check_env逐行讲解.md` 的「第 8 关 命令行参数」。
- **paraphrase**：把「怎样给参数一个默认的空列表」换成同义说法；把「脚本既直接跑、
  又被别的文件导入」换成同义说法；把「把流式增量拼成完整文本」换成同义说法。
- **multi_hop**：「列表推导 + 排序取前三」；「Pydantic 校验 + model_dump」；
  「流式块解析 + tool_calls 分片」。
- **list_table_code**：「check_env 六关分别讲什么」；「四类块的字段区别」；
  「卡住了怎么办的六招顺序」。
- **no_answer**：Kubernetes 部署、React 组件、数据库权限、视频转码——都别给假证据。

出题原则：一题只问一个事实；`expected` 一两句话说清可判定的要点；`evidence` 取能支撑
答案的最短行号区间；题面别写「笔记第几行」，否则换版本就失效。

## 3. 分批

- 第 0 批：把 30 道 v1 的 `type` 补完；
- 第 1 批：新写 5 道 dev（每类 1 道），发 AI 批改；
- 第 2 批：再写 25 道 dev（补到每类 6 道左右）；
- 第 3 批：写 15 道 holdout（每类 3 道），写完冻结，不再跑检索。

每批写完跑自查（见下），不要等 75 道全写完才第一次校验。

## 4. 自查

```powershell
# 检查器第 1 段：数量、题型、比例、重复题、evidence 行号
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.check_day74

# 统计题数 / split / 各 type 数量
.venv\Scripts\python.exe -B -X utf8 -c "from pathlib import Path; from collections import Counter; from projects.notes_rag import questions as q; c=q.load_cases(Path('projects/notes_rag/data/questions_v2.json')); print(len(c), q.summarize_splits(c), Counter(x['type'] for x in c))"

# 打印笔记行号（出 evidence 时用）
.venv\Scripts\python.exe -X utf8 -c "from pathlib import Path; p=Path('notes/python-notes.md'); [print(f'{i:4} {line}') for i,line in enumerate(p.read_text(encoding='utf-8').splitlines(),1)]"
```

## 5. 冻结规则

新 holdout 出完就冻结：不再改题面、不再看这 15 道的检索结果、不拿它调切块或参数。
Day75 之前只看 dev 的数字；holdout 只在最终对照时跑一次。
