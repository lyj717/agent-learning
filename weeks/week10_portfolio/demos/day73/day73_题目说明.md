# Day73：证据池与两种回答模式

> 2026-12-03。约 1 个自然日。Day72 的 agent 已经能检索、能回填工具结果；
> 今天把它变成「能聊天、也能查笔记」：日常问题直接答，笔记问题要带引用。
> 不接真实模型，仍用假模型；真实模型 Day74 再接。

## 0. 今天要交出什么

| 文件 | 谁写 | 内容 |
|---|---|---|
| `projects/personal_agent/answer.py` | 你 | 四个纯函数 + 一个异常类（骨架已给） |
| `projects/personal_agent/host.py` | 你 | 在 Day72 循环上加：合并工具表、证据池、grounded/plain 分支、重试、trace |
| 其余 | AI | `action_tools.py`、假模型 6 场景、`check_day73.py`、测试、演示 |

第一步（仓库根目录，先跑演示再动代码）：

```powershell
.venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day73\day73_answer_modes_demo.py
```

看不懂 `search_notes` 的 result 长什么样、为什么要「一段文本里拆多个 JSON」时，
再跑 `day73_tool_result_text_demo.py`：它打印 content 块、拼接文本和逐个对象扫描，
0 次模型调用。看完再写 `collect_evidence`。

## 1. 今天的 agent 比 Day72 多了什么

- 工具表从「只有 MCP 知识工具」变成两类：
  - 知识工具（MCP）：`search_notes` / `read_note`，结果可能是回答依据；
  - 行动工具（本地，AI 提供）：`get_weather` / `query_orders` / `calculator`，
    只回填观察，不要求引用。
- 循环结束后不再直接把模型的话交给用户，而是先看证据池：
  - 证据非空 → **grounded**：另起一次「不带工具」的模型调用，让模型交内部 JSON，
    宿主校验引用后再渲染成「自然语言 + 依据：文件:行号」；
  - 证据为空 → **plain**：直接把循环里的自然语言给用户，不产生 JSON、不校验引用。
- trace 的 final 事件要能解释「为什么这么答」：模式、状态、引用、证据数、尝试次数。

## 2. 调用点

## 2. 宿主要改什么（在 Day72 的 `host.py` 上加）

`answer.py` 四个函数是纯数据函数；`host.py` 负责「什么时候调用、失败怎么重试、写什么 trace」。
一共四处改动，按顺序做：

### 2.1 工具表与分发：MCP 工具 + 行动工具

- 工具表 = `mcp_tools_to_openai(list_tools 的结果)` + `ACTION_TOOLS`；
  `host.py` 顶部已经导入了 Day73 要用的函数；没写到对应代码前 ruff 会报
  未使用（F401），写完就消失，不用管；
- 循环里按工具名分发：
  - 名字在 `ACTION_NAMES` 里 → `execute_action(name, arguments)`，它返回 JSON 文本；
    参数不合法会抛 `ValueError`，按工具失败记录；
  - 否则 → `await session.call_tool(name, arguments)`，用 `tool_result_text(result)` 转成文本；
- 两种工具都照旧写一条 `tool` 事件（`event/tool/ok/result/error`），失败也要回 tool 消息；
- 行动工具的结果只回填观察，**不进证据池**。

### 2.2 循环结束后：先取证据

```python
tool_events = [e for e in trace if e["event"] == "tool"]   # 只筛事件类型
evidence = collect_evidence(tool_events)                   # tool 名/ok 由函数自己筛
```

### 2.3 分支一：plain（证据池为空）

- `answer` 用循环里最后一轮模型的 `content`；为空就给兜底文案；
- `answer_mode="plain"`、`status="not_applicable"`、`cited_ids=[]`、
  `evidence_count=0`、`attempts=0`；
- 不发起回答调用、不产生 `answer` 事件、不校验引用；
- 如果循环是被 `max_steps` 截停（没有正常收尾），也走这条兜底，不要为了补回答再发调用。

### 2.4 分支二：grounded（证据池非空）

1. `draft` = 循环最后一轮 assistant 的 `content`（`None` 也可以）；
2. `messages = build_answer_messages(question, evidence, draft)`；
3. 第 1 次：`reply = await model.chat(messages, [])`（第二个参数是**空工具表**）；
4. `payload = validate_grounded_reply(reply.content or "", evidence)`；
5. 校验失败：在 `messages` 后追加「assistant 坏输出 + user 错误原因」，回到第 3 步，
   **最多 2 次尝试**；
6. 成功：`answer = render_grounded_answer(payload, evidence)`；
   `answer_mode="grounded"`、`status=payload["status"]`、`cited_ids=payload["cited_ids"]`、
   `attempts=实际尝试次数`；
7. 两次都失败：展示兜底文案，`status="failed"`、`cited_ids=[]`、`attempts=2`，
   绝不能把没通过校验的正文给用户。

每次尝试都写一条 `answer` 事件：成功带 `status`，失败带 `error`。

### 2.5 补齐 final 事件

在 Day72 的 `final` 字段上增加：`answer_mode`、`status`、`cited_ids`、
`evidence_count`、`attempts`。检查器按这几个字段判。

### 2.6 边界

- `answer.py` 不调用模型、不发 MCP 请求；
- 最终 `answer` 里不能出现 JSON 或代码块；「依据：」由 `render_grounded_answer` 拼，
  宿主不要自己拼；
- plain 分支不要复用 grounded 的 status。

## 3. 数据结构与四个函数

### 3.1 Evidence（已在 `agent_types.py` 提供）

```python
Evidence(id="ev_1", source="python-notes.md", line=113, text="### 1. 可变默认参数")
```

- `id`：证据编号，从 1 开始按出现顺序编号；
- `source` / `line`：来源文件与起始行号（1 起）；
- `text`：片段原文。

### 3.2 `collect_evidence(tool_events: list[dict[str, Any]]) -> list[Evidence]`

- 只处理 `event="tool"` 且 `tool="search_notes"` 且 `ok=True` 的事件；
- 成功结果的 `result` 文本里是**一个或多个** JSON 对象（`source` / `line` / `text`），
  多个命中会拼在同一段文本里，不能只 `json.loads` 一次；
- 去掉重复的 `(source, line, text)`；解析失败的片段跳过，不抛异常；
- `read_note` 不进证据池：整篇原文没有起始行号，无法渲染 `文件:行号`（已知限制）。

### 3.3 `build_answer_messages(question, evidence, draft) -> list[dict[str, str]]`

返回两条消息（system + user）。system 要写清回答规则和 JSON 格式；user 里包含
问题、草稿、带编号的资料（至少形如 `[ev_1] python-notes.md:113` + 原文）。

### 3.4 `validate_grounded_reply(reply_text, evidence) -> dict[str, Any]`

回答阶段模型必须交：

```json
{"status": "answered", "answer": "给用户看的自然语言", "cited_ids": ["ev_1"]}
{"status": "insufficient", "answer": "资料不足的说明", "cited_ids": []}
```

下列任一情况抛 `AnswerValidationError`（消息写清原因）：

| 规则 | 说明 |
|---|---|
| 不是 JSON 对象 | 允许外面包一层 ```json 代码块，但内容必须是对象 |
| `status` 非法 | 只能是 `answered` 或 `insufficient` |
| `answer` 为空 | 必须是非空字符串 |
| `cited_ids` 不是字符串列表 | 不能是字符串、不能混类型 |
| 引用不在证据池 | 例如池里只有 ev_1，却引用 ev_99 |
| 编号重复 | 同一个 id 不能出现两次 |
| answered 没引用 | `answered` 时 `cited_ids` 至少一条 |
| insufficient 带引用 | `insufficient` 时 `cited_ids` 必须为空 |

### 3.5 `render_grounded_answer(payload, evidence) -> str`

- `answered`：正文 + `"\n\n依据：\n"` + 每条 `- 文件:行号`；
- `insufficient`：只给正文，不附依据。

## 4. 宿主要怎么改（行为表）

| 场景 | 假模型做什么 | 期望结果 |
|---|---|---|
| `grounded_ok` | 搜「默认参数」→ 草稿 → JSON 引用 ev_1 | grounded / answered / 1 次 / 回答含 `python-notes.md:113` |
| `grounded_bad_citation` | 同上，但第一次 JSON 引用 ev_99 | 第一次拒收，重试后 grounded / answered / 2 次 |
| `grounded_fail` | 两次回答都是坏格式 | grounded / failed / 2 次；展示兜底文案，不展示坏回答 |
| `insufficient` | 搜「函数」→ 草稿 → JSON `insufficient` | grounded / insufficient / 回答无「依据：」，引用为空 |
| `plain_weather` | 调 `get_weather(上海)` → 直接回答 | plain / not_applicable / 0 次回答调用 / 回答里没有 JSON |
| `mixed` | 同时调天气与 search_notes → 草稿 → JSON 引用 ev_1 | grounded / answered / 回答含 25℃ 与来源行号 |

判定规则一句话：**知识工具用过且证据池非空**才走 grounded；否则 plain。

错误信息的**措辞不判分**：只要能让排错的人看出是「引用编号不在证据池」就算通过；
带上具体编号（如 `ev_99`）更方便排查，但不作为通过条件。

重试规则：校验失败时，在回答消息后面追加「assistant 坏输出 + user 错误原因」，
再调用一次；**最多两次尝试**，都失败就展示兜底文案，`status="failed"`，
`cited_ids=[]`，不能把没通过校验的正文展示给用户。

## 5. trace 契约（检查器按这个判）

在 Day72 的 `request` / `tool` / `final` 基础上增加：

- `answer`：每次回答阶段调用一条
  `{event:"answer", attempt: 1|2, ok: true|false, status?: str, error?: str}`；
- `final` 必须含：
  `answer_mode`（plain/grounded）、`status`（answered/insufficient/failed/not_applicable）、
  `cited_ids`（list[str]）、`evidence_count`（int）、`attempts`（int）。

## 6. 验收命令

```powershell
# 6 个固定场景
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent.check_day73
# 契约测试（≥8 个）
.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp=.pytest_tmp tests\test_personal_agent_answer.py
# CLI 手看 grounded / plain
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent --fake --in-process --scenario grounded_ok
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent --fake --in-process --scenario plain_weather
```

## 7. 判分点（6 条）

1. `answer.py` 四个函数签名、职责正确，是纯函数（无模型调用、无网络）。
2. grounded 路径：只有证据非空才触发；使用内部 JSON；校验通过才展示。
3. plain 路径：日常/行动问题不产生 JSON、不发起回答调用。
4. 引用与失败：伪造引用被拒；最多重试一次；最终失败不展示未校验正文；
   `insufficient` 不附依据。
5. trace 能解释「为什么这么答」：final 的 5 个新字段齐全，answer 事件记录每次尝试。
6. 检查器 6/6、pytest 全绿、`ruff check` 与 `format --check` 通过。

## 8. 分步提示

1. 先跑第 0 节的演示，把「证据 → 校验 → 渲染 → 模式」四步在纸上写一遍。
2. 写 `collect_evidence`，先在演示数据上打印 ev_1/ev_2 的 source 与 line。
3. 写 `build_answer_messages`，先打印两条消息，确认资料编号进了 user。
4. 写 `validate_grounded_reply`：先只测「合法」与「伪造引用」两组，再补其余规则。
5. 写 `render_grounded_answer`：先测 answered，再测 insufficient。
6. 改 `host.py`：先合并工具表并按 `ACTION_NAMES` 分发，跑 `plain_weather` 确认
   行动工具能走 plain；再加证据池与 grounded 分支。
7. 接回答调用与重试，最后用 `check_day73.py` 逐个场景修。

## 9. 常见坑

- 只调用一次 `json.loads` 解析 search_notes 结果：多命中时会失败或只拿到第一条。
- 把 `read_note` 的结果硬塞进证据池：没有行号，渲染不出 `文件:行号`。
- 回答阶段仍然把 `tools` 传进去：模型可能继续点工具，回答阶段应该无工具。
- 校验失败后直接展示正文：宁可说「没能生成带依据的回答」，也不展示未校验内容。
- 重试时丢掉错误原因：要把「上次为什么被拒」告诉模型，否则它只会原样输出。
- 把 `answer_mode` 写成「有没有引用」：plain 也可能提到事实，但没有证据池。
- 在 `answer.py` 里读文件或调 MCP：今天这四个函数只做纯数据处理。

## 10. 已有材料与下一步

- 演示：`day73_answer_modes_demo.py`（0 模型调用，先看它）；
- 工具：`projects/personal_agent/action_tools.py`（AI 提供，不用改）；
- 假模型：`fake_model.py` 的 `DAY73_SCENARIOS` 6 个；
- 检查器：`check_day73.py`；测试：`tests/test_personal_agent_answer.py`；
- 完成后告诉 AI，按这 6 条判分点验收；Day74 接真实模型，把 `plain` / `grounded`
  在真实模型上跑一遍，并记录真实 token 账。
