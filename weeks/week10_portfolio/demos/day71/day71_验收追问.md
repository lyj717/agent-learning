# Day71 验收追问（第二轮，2026-12-01）

> 第一轮 6 条判分点里已通过 2 条、部分通过 1 条、需补 3 条；这 6 题只补缺口，不是重考。
>
> - 答在各题「答：」下面，可以写短句或要点，不要求长篇；
> - 尽量不翻文档，用自己的话；
> - 想不起来就写「不会」，AI 会讲解后换一种问法，不算失败；
> - 答完告诉 AI「Day71 追问答完了」，AI 对照判分点判定；通过就验收 Day71、进入 Day72。

## 1. 范围与主次

你的范围里，日常问题和笔记问题谁是主？这个主次怎么决定下面两件事：

- 工具表要不要行动工具；
- 回答模式 `plain` / `grounded` 怎么选。

答：日常为主、笔记为辅 ，工具表必须先接天气/账单等行动工具，而且日常回答不能套 JSON，
日常选plain，笔记选grounded



## 2. 笔记线时间线

从「用户问一个笔记问题」到「给出带文件:行号 的回答」，按顺序说：

- 每一步谁是主体（程序 / 模型 / MCP server）；
- 证据从哪来、答案在哪生成；
- 再给一条失败路径：落在哪一步、用户看到什么。

答：
以下依次为主体,做法和失败路径
用户 | 输入「我的笔记里怎么处理流式块？」| 输入为空 → 提示用法并退出 |
程序 | 组 system + user；读 MCP tools 清单并转成 OpenAI tools（`search_notes` / `read_note`） | MCP 起不来 → 提示「知识服务不可用」，日常问题仍可答 |
模型 | 判断要查笔记，返回 `tool_call: search_notes("流式块")` ← 第一次模型决策点 | 模型不调工具直接答 → 证据池空，按「证据不足」处理 |
程序 | 通过 MCP client `call_tool` 把请求发给 server 进程 | 超时/断开 → 错误当观察回填，最多重试 1 次 |
MCP server | 执行 `search_notes`，返回命中（path / start_line / end_line / heading / text）| 无命中 → 返回空列表，不编造 |
程序 | 证据池按 `source + 行号` 去重，把命中回填成 tool 消息 | 证据超预算 → 截断并记录丢弃数量 |
模型 | 看到证据后停止点单（无 `tool_calls`） ← 停止条件 | 继续点单 → 撞 `max_steps` |
程序 | 另起无工具 JSON 调用（status/answer/cited_ids）→ `check_grounded_reply` → 渲染自然语言 +「文件:行号」；trace 记 `answer_mode=grounded` | 伪造引用 → 重试 1 次；失败 → 展示「证据不足/无法校验」并附证据清单 |

证据从证据池来，答案在执行check_grounded_reply后生成

## 3. 进程边界与工具转换

- 谁调用 `list_tools`、谁把 MCP 工具定义转成模型能看的 `tools`？
- MCP server 挂掉时，为什么日常问题还能答？用户看到什么？

答：都是宿主
因为日常问题不需要mcp服务，工具在本地执行
用户能看到mcp不可用的提示




## 4. 回答阶段与 status

- 撞到 `max_steps` 但证据池非空时，还发不发回答调用？
- 「检查 status」发生在哪次模型调用之后？
- `status` 有哪两个值？各自之后宿主做什么？

答：撞到 `max_steps` 但证据池非空时，依旧发回答调用
「检查 status」发生在最后依次模型调用之后
answered：宿主随后用 check_grounded_reply 校验引用是否都来自证据池
insufficient：宿主展示“资料不足”，不硬编引用



## 5. 引用校验

- `check_grounded_reply` 到底校验什么（status 还是 cited_ids）？
- 伪造 id 会怎样、重试几次？
- 两次都失败展示什么？
- 它的盲区是什么？

答：校验cited_ids是否都来自证据池
伪造id会重试，默认重试一次
两次都失败展示证据不足
盲区是检查不了引用合法但不符合答案的情况



## 6. 场景判定证据

补 4 个场景的「判定通过的证据」：

- 笔记引用正确怎么判？
- 工具失败可解释怎么判？
- RAG 三种 mode 怎么判「带行号证据」？
- 同口径对照要固定哪些变量？

答：

| 输入 | 期望行为 | 判定通过的证据 |
|---|---|---|
| agent：笔记「我的笔记里怎么处理流式块？」 | 调 MCP `search_notes` → 证据池 → grounded JSON → 校验 → 带「文件:行号」回答 | 引用 id 全在证据池；行号能在 `notes/` 定位到原文 |
| agent：故意断开 MCP server 或让模型超时 | 宿主兜底：提示「知识服务不可用，可先问日常问题」，不崩溃 | 进程不退出；trace 有失败原因；下一个日常问题仍能答 |
| RAG：`search(query, k=3, mode=keyword/vector/hybrid)` | 三种 mode 都返回 `list[dict]`，每项含 source/start_line/end_line/text/score | 行号在 `notes/` 可定位；hybrid 结果体现 RRF 排序；无命中返回空列表 |
| RAG：同一 60~90 题、同 k，跑旧基线 vs 新切块/三 mode | 报告分题型 hit/recall/MRR/precision 与错误分类 | 数字可复跑；差异只有 1～2 题时结论写「测不出稳定差异」，并给失败案例与下一步出题计划 |



