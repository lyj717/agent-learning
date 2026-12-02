# Day72 题目：agent 最小可运行（MCP client + 工具表 + 假模型 + trace v1）

> 目标一句话：把 Week09 的 MCP client 和 Week03 的循环接成一个宿主，先用假模型跑通，不接真实模型。
> 你只写一个文件：`projects/personal_agent/host.py` 里的 `run_agent`。其余文件是 AI 提供的教具，不用改。
> 预算：约 1 个自然日。

## 0. 今天要跑通什么

一次完整流程：

```text
用户问题
  -> 建 MCP 会话（stdio 子进程）
  -> tools/list 转成模型能看的工具表
  -> 假模型说「我要调 search_notes」
  -> 宿主执行 call_tool，把结果回填成 tool 消息
  -> 假模型说「答案是这个」
  -> 宿主收尾，写 trace
```

今天不写回答质量、不写引用校验（Day73/74 再做）。今天只把「会话、工具、循环、回填、trace、失败不崩」接起来。

## 1. 开工第一步

先跑演示，看清 client 给了你什么（0 次模型调用）：

```powershell
.venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day72\day72_mcp_client_demo.py
```

然后打开 `projects/personal_agent/host.py`，把 `run_agent` 里的 `NotImplementedError` 换成实现。

## 2. 调用点：谁调用你

CLI 和检查器都这样调用：

```python
from projects.personal_agent.fake_model import FakeModel, scenario_script
from projects.personal_agent.host import run_agent

model = FakeModel(scenario_script("normal"))
result = await run_agent(
    "我的笔记里函数默认参数有什么坑？",
    model,
    max_steps=4,
)
print(result.stop_reason)  # answer / max_steps
print(result.answer)
```

检查器会注入进程内会话，避免起子进程：

```python
result = await run_agent(question, model, session_factory=lambda: Client(mcp))
```

所以你**不要**在 `run_agent` 里写死 `Client(...)`；会话从 `session_factory` 来。

## 3. 输入与返回结构

`run_agent` 的参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `question` | `str` | 用户问题 |
| `model` | `FakeModel` | 有 `chat(messages, tools) -> ModelReply` 的对象；今天不读网络 |
| `session_factory` | `Callable[[], Any] \| None` | 无参，返回 `async with` 可用的 MCP Client；`None` 时用 `build_stdio_session(notes_root)` |
| `notes_root` | `Path \| None` | 语料根目录；`None` 用默认 `notes/` |
| `max_steps` | `int` | 最多几轮模型调用，默认 4 |

`ModelReply` 字段：`content: str | None`、`tool_calls: list[ToolCall]`、`usage: dict`、`reasoning: str`。
`ToolCall` 字段：`id: str`、`name: str`、`arguments: dict[str, Any] | str`。
注意 `arguments` 可能是 dict，也可能是坏字符串——这是故意留的失败场景。

`AgentResult` 字段：`answer: str`、`stop_reason: str`、`messages: list[dict]`、`trace: list[dict]`、`usage: dict`。

`messages` 形状：

```python
{"role": "system", "content": "..."}
{"role": "user", "content": question}
{"role": "assistant", "content": "...", "tool_calls": [{"id": "call_1", "type": "function",
    "function": {"name": "search_notes", "arguments": "{\"keyword\": \"默认参数\"}"}}]}
{"role": "tool", "tool_call_id": "call_1", "content": "工具返回的文本"}
```

## 4. trace 契约（检查器按这个判）

`trace` 是 list[dict]，按发生顺序；只要求这三种事件：

| event | 字段 | 何时写 |
|---|---|---|
| `request` | `event`, `question`, `tools`（工具名列表）, `max_steps` | 开场，list_tools 之后 |
| `tool` | `event`, `step`, `tool`, `arguments`, `ok`, `result`（文本前 200 字）, `error` | 每次工具调用一条 |
| `final` | `event`, `stop_reason`, `steps`, `answer` | 收尾一条，必须是最后一条 |

`ok=False` 时 `error` 必须非空；`ok=True` 时 `result` 至少有内容（可以是空串）。

## 5. 六个判分场景

假模型脚本在 `projects/personal_agent/fake_model.py`，检查器逐场景断言：

| 场景 | 假模型动作 | 期望 stop_reason | 期望 tool 事件 | 期望 answer |
|---|---|---|---|---|
| `normal` | 调一次 `search_notes`，拿到结果后回答 | `answer` | 1 条，`ok=True` | 非空 |
| `bad_args` | 调 `read_note` 读 `missing.md` | `answer` | 1 条，`ok=False` | 非空 |
| `unknown_tool` | 调不存在的 `delete_all` | `answer` | 1 条，`ok=False` | 非空 |
| `bad_json` | 调 `search_notes`，参数是坏 JSON 字符串 | `answer` | 1 条，`ok=False` | 非空 |
| `max_steps` | 每轮都要调 `search_notes` | `max_steps` | 等于 `max_steps` 条 | 非空兜底 |
| `no_tool` | 不调工具，直接回答 | `answer` | 0 条 | 非空 |

`bad_json` 场景的工具**不能被执行**：JSON 解析失败就直接回填错误，不要调 server。
`unknown_tool` 在这种 SDK 里通常返回 `is_error=True` 的 result；也可能抛 `MCPError`，两种都要兜住。

## 6. 行为与边界

- 循环：每轮先 `await model.chat(messages, tools)`。没有 `tool_calls` 就收尾，`stop_reason="answer"`。
- 有 `tool_calls`：先追加一条 assistant 消息（包含这一轮全部 tool_calls），再逐个执行、逐个追加 tool 消息。
- 参数解析：`dict` 直接用；`str` 用 `json.loads`；失败就不执行工具，回填「参数不是合法 JSON」这类错误文本。
- 工具结果：`is_error=True` → `ok=False`，`error` 写工具返回的文本；`ok=True` → `result` 写文本。
- 异常：`MCPError` 和其他异常都要变成失败的 tool 事件，**不要抛出 `run_agent`**。
- `max_steps` 用满：不再调模型，`answer` 给一句非空兜底（说明被截停），`stop_reason="max_steps"`。
- 任何路径都必须有 `final` 事件，且 `answer.strip()` 非空。

## 7. 验收命令

```powershell
# 6 个场景，期望 6/6 通过
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent.check_day72

# 4 个离线测试，期望 4 passed
.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp=.pytest_tmp tests\test_personal_agent_host.py -q

# CLI：默认走 stdio 子进程，在你自己的终端跑
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent --fake --scenario normal

# 沙箱里不能起子进程时，用诊断模式（不启动 server 子进程）
.venv\Scripts\python.exe -B -X utf8 -m projects.personal_agent --fake --in-process
```

CLI 会把 trace 存到 `weeks/week10_portfolio/demos/day72/outputs/fake_<scenario>_<时间戳>.json`。
验收看三样：检查器 6/6、测试 4 passed、CLI 有 `[request]/[tool]/[final]` 且 trace 文件存在。

## 8. 判分点（6 条）

1. 会话与工具表：从 `session_factory` 建会话，`list_tools` 后转成 OpenAI tools，名字/描述/schema 都传进去。
2. 循环与回填：能按 `tool_calls` 调 `call_tool`，把结果作为 tool 消息回填，再进入下一轮。
3. 消息对应：assistant 一条消息带全部 tool_calls；每个 tool 消息的 `tool_call_id` 能对上，不重不漏。
4. trace 完整：`request` 最先、`final` 最后、每次工具调用一条 `tool`，字段齐全。
5. 失败边界：坏 JSON、ToolError、未知工具、max_steps 都不崩，且都有非空回答。
6. 运行证据：检查器 6/6、4 个测试通过、CLI 生成的 trace 文件可打开。

## 9. 分步提示（卡住时按顺序做）

1. 先只跑 `no_tool`：不建会话也能过？不行，request 需要工具表，所以先建会话 + `list_tools`，写 `request` 事件。
2. 再跑 `normal`：先手动让模型脚本给一次 tool_call，执行它、回填、收尾。
3. 补 `bad_args`/`unknown_tool`：把 `is_error` 和异常两条路都变成失败的 tool 事件。
4. 补 `bad_json`：在调 server **之前**解析参数，失败直接回填。
5. 补 `max_steps`：循环用满后写兜底 answer 和 `final`，不调用模型。
6. 最后跑检查器和测试，按失败项的断言修，不要改检查器。

## 10. 已知的坑

- **直接运行检查器**会报 `No module named 'projects'`：要用 `-m projects.personal_agent.check_day72`，不要用 `python projects\personal_agent\check_day72.py`。
- **不要新建 `types.py`**：它会遮蔽标准库 `types`，直接脚本运行时报 `ImportError: cannot import name 'GenericAlias'`。类型已放在 `agent_types.py`。
- **tool_call id 要对齐**：assistant 里 `tool_calls[i].id` 和 tool 消息的 `tool_call_id` 不一致，下一轮就对不上。
- **AI 沙箱不能起子进程**：`Client(StdioServerParameters(...))` 会 `WinError 5`。沙箱里用检查器或 `--in-process`；你自己终端跑默认 stdio。
- **中文输出乱码**：命令加 `-X utf8`。
- 假模型只是按脚本消费，不读你传的 messages；不要为了让它「更聪明」去改它的脚本。
