# Day72 面试八股｜MCP client、工具表与最小循环（2026-12-02）

> 用法：先只看「一、题目速览」，每题口述 60 秒；再对照「二、参考答案」。
> 答案对着 `projects/personal_agent/host.py` 讲，不是背概念；被追问时指出行号或 trace 字段。
> 本组对应通用题库 [agent面试八股文.md](../../../../docs/agent面试八股文.md) 的 Q7（工具调用完整流程）、
> Q9（工具报错怎么办）、Q10（一次调多个工具）、Q4（终止条件）、Q41（可观测性）、
> Q59（手写最小循环）、Q60（函数生成工具定义）的项目版；MCP 概念见 Q51。
> 设计依据：[day72_题目说明.md](day72_题目说明.md)；代码 [`host.py`](../../../../projects/personal_agent/host.py)。

## 一、题目速览

| # | 问题 | 考什么 |
|---|---|---|
| 1 | 一次 `run_agent` 从头到尾发生了什么？`request` 事件为什么在 `list_tools` 之后写？ | 循环骨架与因果顺序 |
| 2 | `tools/list` 到模型能用的工具表，中间做了什么？为什么不把 MCP 对象直接给模型？ | 协议转换层 |
| 3 | 工具结果为什么回填成 `role: "tool"`，不塞回 assistant 的 `content`？`tool_call_id` 对不上会怎样？ | 消息协议与多调用对齐 |
| 4 | 坏 JSON、未知工具、工具返回 `is_error`、工具抛异常，这四种失败分别在哪一层拦？ | 失败分层 |
| 5 | 撞 `max_steps` 为什么还要给非空兜底回答？`stop_reason` 为什么必须进 trace？ | 停止语义与评测口径 |
| 6 | 今天为什么用假模型？它能测什么、测不了什么？ | 工程判断 |
| — | 速答追问：usage 谁累计 / reasoning 回填 / 检查器为何不起子进程 / 事件顺序 / arguments 类型 | 细节是否真懂 |

## 二、参考答案

### 1. 一次 `run_agent` 从头到尾发生了什么？`request` 为什么在 `list_tools` 之后写？

**一句话**：建会话 → 拿工具表并写 `request` → 循环「调模型、有 tool_calls 就执行并回填、没有就收尾」→
撞轮数上限给兜底 → 每条路径都写 `final`。

**展开**

- 会话来源：`session_factory` 不为空就用它，为空才回落 `build_stdio_session(notes_root)`；
  会话是 `async with` 的，退出即关子进程。
- 工具表：`(await session.list_tools()).tools` → `mcp_tools_to_openai`；**先拿表再写 `request`**，
  因为 `request` 的 `tools` 字段就是这次交给模型的名字列表，没拿到表就写不出真实值。
- 循环 `for index in range(max_steps)`：`model.chat(messages, tools)`；无 `tool_calls` 立刻
  `final` + `stop_reason="answer"`；有则追加 assistant（一条带全部 tool_calls）→ 逐个执行 →
  逐个追加 tool 消息 → 下一轮。
- 循环用满：不再调模型，`answer` 写非空兜底、`stop_reason="max_steps"`，`final` 收尾。

**追问与坑**：把 `request` 写在建会话之前（`tools` 只能填假值）；每轮重新 `list_tools`（工具表在一次
运行内不变，白花 IPC）；退出 `async with` 才写 `final`（会话异常时丢事件）。

### 2. `tools/list` 到模型能用的工具表，中间做了什么？为什么不直接给 MCP 对象？

**一句话**：把 MCP 的 `name / description / input_schema` 搬到 OpenAI 的
`{"type": "function", "function": {...}}` 里，名字原样保留；模型只认自己那套 schema。

**展开**

- 三个字段一一对应：`tool.name` → `function.name`，`tool.description` → `function.description`
  （空则补 `""`），`tool.input_schema` → `function.parameters`。
- 名字不改：模型看到 `search_notes`，宿主发 `call_tool("search_notes", ...)`，server 也只认这个名字；
  中间改名，三处要同步维护，迟早漂移。
- 参数 schema 不手写：直接搬 server 的 `input_schema`，参数说明来自 server 的 docstring，
  宿主不二次编造；改工具只需改 server。
- 转换层是宿主的职责：MCP 是「client ↔ server」的协议，模型 API 是另一套；宿主是唯一同时看见
  两边的角色。

**追问与坑**：手写工具 schema（和 server 对不上）；把 `input_schema` 当字符串塞进去；
description 留空——模型选工具主要靠它（见 Q8）。

### 3. 工具结果为什么回填成 `role: "tool"`？`tool_call_id` 对不上会怎样？

**一句话**：OpenAI 的消息协议要求「assistant 的 tool_calls[i].id ↔ 一条 tool 消息的
tool_call_id」；这是唯一的对应关系，塞进 `content` 就丢了它。

**展开**

- 一次 assistant 可以带多个 `tool_calls`，回填顺序是：一条 assistant（全部调用）→ 每个调用一条
  `{"role": "tool", "tool_call_id": id, "content": 文本}`；不重不漏。
- 对不上（id 拼错、漏回填、顺序反了）的后果：严格接口直接 400；宽松一点的会把结果当「用户说的话」
  或错配到另一个调用，模型下一轮基于错的结果编答案——比报错更难查。
- `tool` 消息的 `content` 是字符串：工具返回的 dict/list 由 `tool_result_text` 取文本，或
  `json.dumps` 后回填；不要塞 Python 对象。
- 你的实现还用 trace 的 `tool` 事件记同一件事（`step/tool/ok/result/error`），消息给模型看，
  trace 给人和评测看，两份不能互相替代。

**追问与坑**：把工具结果拼进 `content` 说「模型也能看懂」；只回填文本不回填 `tool_call_id`；
`ok=False` 时不回填错误文本（模型不知道失败，会重复调）。

### 4. 坏 JSON、未知工具、`is_error`、抛异常，四种失败分别在哪一层拦？

**一句话**：坏 JSON 在**调 server 之前**拦；未知工具在**宿主名单**或协议层拦；`is_error` 是
**正常返回里的失败**；异常是**调用本身炸了**，必须兜成 tool 事件。四层目的相同：都变成 `ok=False`
的观察回填，`run_agent` 不抛。

**展开**

- 坏 JSON：`arguments` 可能是 dict 也可能是字符串；字符串先 `json.loads`，失败就**不调 server**，
  直接回填「参数不是合法 JSON」。放在调 server 前是为了不把非法参数送进协议层，也省一次 IPC。
- 未知工具：这种 SDK 通常返回 `is_error=True` 的 result，也可能抛 `MCPError`。你的实现更前一步：
  `name not in tool_names` 就不调，trace 写「未知工具」。好处是错误文本可控、省一次调用；
  代价是自己维护一份名单，server 加工具而宿主没刷新时会误判。
- `is_error=True`（如 `read_note` 读 `missing.md`）：走正常路径拿到 result，`ok = not result.is_error`，
  `error` 写工具返回的文本，`result` 置 `None`。
- 异常（`MCPError` 或其他）：契约要求转成失败的 tool 事件。**注意**：当前 `host.py` 的
  `session.call_tool` 外层没有 `try/except`——6 个场景里没有一条会让 `call_tool` 抛异常（未知工具
  被名单提前拦了，坏参数是 server 正常返回 `is_error`），所以没暴露。接真实模型和更严格 server 前
  要补，否则违反「任何路径都有 `final`、都不抛」。

**追问与坑**：说「工具报错就重试」——重试要有次数上限且区分可重试错误；把 `is_error` 和抛异常
当成一回事（一个是结果，一个是控制流）；异常吞掉只打日志、不写 trace。

### 5. 撞 `max_steps` 为什么还给非空兜底？`stop_reason` 为什么必须进 trace？

**一句话**：截停是因为预算，不是因为没答案；给兜底说明能保住「程序可用」，`stop_reason` 让评测能
把「模型自己收尾」和「被宿主截停」分开算。

**展开**

- 你不是放弃回答：`max_steps` 只说明这一轮没收敛；兜底文本要写明「查了 N 轮被截停、已有信息不足」，
  用户拿到的是可解释的结果，不是空白。
- 检查器口径：`max_steps=2` + `repeat_last` 时，期望恰好 2 条 `tool` 事件、`stop_reason="max_steps"`、
  `final.stop_reason` 一致；少一条多一条都算错。
- 为什么要进 trace：事后复盘「这次为什么答成这样」，第一个问题就是它是不是被截停的；
  评测里 `answer` 和 `max_steps` 必须分桶，否则截停会把成功率拉低却看不出原因。
- Day73 的延伸：撞上限但证据池非空时，仍可以走回答阶段（证据够），trace 同时记 `stop_reason`
  和 `answer_mode`。

**追问与坑**：撞上限返回空串（违反契约）；把兜底写成假装成功的答案；只记在返回值不写 trace；
`final.steps` 语义说不清（当前实现是最后一次模型调用的轮次序号）。

### 6. 今天为什么用假模型？它能测什么、测不了什么？

**一句话**：假模型和真模型同形（`.chat(messages, tools) -> ModelReply`），只按脚本消费；
它把「接线与契约」和「模型行为」分开测，接真模型时失败才定位得清。

**展开**

- 能测：会话与工具表、`tool_call_id` 对齐、回填顺序、四类失败、轮数截停、trace 三事件齐全、
  程序不崩。每个场景是确定性的，改坏一处必有一项红。
- 测不了：工具选得对不对、参数填得对不对、回答质量、token 预算（假模型 `usage` 恒 0）、
  真实模型的多调用/流式/thinking 行为。
- 成本与速度：0 次模型调用、秒级跑完，适合每次改循环都全跑；真模型留给 Day73 端到端。
- 假模型**不读**你传的 `messages` 和 `tools`——它只是按脚本吐 `ModelReply`，所以「把消息改对了」
  它不会变聪明，别为它改脚本。

**追问与坑**：把假模型通过当成「回答质量通过」；为了适配假模型去改宿主契约；只测 happy path，
失败分支靠人肉试。

## 三、速答追问

| 追问 | 参考答法 |
|---|---|
| `usage` 谁负责累计？ | `AgentResult.usage` 的契约是「整次运行累计」，`host.py` 现在每轮 `usage = reply.usage` 覆盖，最后只剩最后一轮；接真模型后 token 账会少算前面几轮，要改成逐轮相加 |
| `reasoning` 为什么必须回填 assistant？ | thinking 模型多轮工具调用要把 `reasoning_content` 带回，否则接口 400 或丢上下文；假模型 `reasoning` 恒空，今天测不出来（见 `agent_types.py` 的 `ModelReply`） |
| 检查器为什么不用起子进程？ | 注入 `session_factory=lambda: Client(mcp)` 进程内直连 server；只有不传时才回落 `build_stdio_session` 起 stdio 子进程 |
| 三条事件为什么 `request` 最先、`final` 最后？ | 顺序即因果，检查器断言 `kinds[0] == "request"`、`kinds[-1] == "final"`；中间不校验 `tool` 数量是因为它随场景变，数量在场景里单独断言 |
| assistant 里 `function.arguments` 该放字符串还是 dict？ | OpenAI 协议里是 JSON 字符串；当前实现把 `ModelReply` 的原始值直接放进去（dict 就是 dict），假模型不校验所以没暴露，接真模型前要统一 `json.dumps` |

## 四、自检清单（对着自己的项目回答，不背材料）

- [ ] 30 秒说清 `run_agent` 的骨架，能指出 `request` 为什么必须在 `list_tools` 之后。
- [ ] 能画「MCP tool → OpenAI function」三字段对应，并说出为什么名字不改。
- [ ] 能说出 `tool_call_id` 对不上的两种后果，以及为什么 `ok=False` 也要回填。
- [ ] 四类失败分别在哪一层拦，能指着 `host.py` 说；也敢说「异常这一层我还没 try/except」。
- [ ] `max_steps` 的期望行为能背出检查器口径（2 条 tool 事件、兜底非空、`final` 一致）。
- [ ] 能说出假模型测不了的三件事，以及为什么仍值得先测契约。

> 数据口径：6 个场景 6/6、4 个测试 4 passed（0.92s）为 2026-12-03 复跑结果；
> 工具表实际 3 个（`search_text` / `search_notes` / `read_note`），默认 `max_steps=4`，
> 检查器 `max_steps` 场景用 2 轮。这些数字都能用题面第 7 节的命令重跑出来。
