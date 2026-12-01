# Day71：定位、架构与复用决策

> 今天不写业务代码。产出一份能指导本周实现的「定位 + 架构 + MVP / 复用边界」。
> 预计 **1/2 个自然日**（约 3 小时）。
> 2026-11-28 起验收改为**口试问答**，题目在 [day71_验收问题.md](day71_验收问题.md)；
> 本文件转为**设计参考**，不再要求填满。
>
> 下面标「AI 参考」的补全内容，是 AI 按当前设计（方案 B：agent + 独立 RAG 项目）整理的对照材料，
> 供实现时查；它**不是你的口试答卷**，也不替代你自己的判断。你已写的部分保持原样。

## 开始之前（约 10 分钟）

1. 跑资产盘点，把 Week02～09 的零件看一遍：

   ```powershell
   .venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day71\day71_asset_inventory.py
   ```

   预期：打印 A～H 八组资产、真实函数签名、依赖版本、`notes/` 语料行数和一份
   「盘点里没有、必须自己写」清单；最后一行给出 `demos/day71/outputs/` 下的日志目录。

2. 读[本周 README](../../README.md) 的「本周要回答的四个问题」「项目一：personal_agent」
   「项目二：notes_rag」三节；再翻 [Week09 HANDOFF](../../../week09_advanced/HANDOFF.md) 的
   第 1、4、5 节（一句话状态 / 留的尾巴 / 下一周目标）。

3. 这份文档是你的设计，不是填空题。可以先翻旧记录，但落笔要写你自己的判断。

4. 可选：先跑三份 Day71 演示（都 **0 次真实模型调用**），建立直觉再写：

   ```powershell
   .venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day71\day71_retrieval_modes_demo.py
   .venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day71\day71_answer_stage_demo.py
   .venv\Scripts\python.exe -B -X utf8 weeks\week10_portfolio\demos\day71\day71_mcp_vs_tool_calling_demo.py
   ```

   第一份对照「宿主预检索注入」和「模型按需调工具」，看谁决定检索、调用几次、证据何时进上下文；
   第二份对照「日常问题直接回答」和「笔记问题内部 JSON 校验」，看宿主检查哪一次输出；
   第三份用 5 个问题判断一个工具该留本地还是进 MCP，对应 `personal_agent` 的工具表。

## 一、一句话定位

> 先分清对象：Week10 的 agent 是**能聊天、也能查笔记**的个人助理；Week09 的 MCP server
> 才是「输入关键词 → 返回原文和行号」的检索服务。Q1～5 要写成前者，不能写成后者。
> 你之前按「检索工具」角度写过一版，已移到本节末尾的「旧版草稿」留作对照，请按新题面重写。

第 1～5 题每题 1～3 句，写具体，不写「用户」「提升体验」这类空话。

1. **给谁用**：具体到一类人（他平时在做什么、有什么习惯）。要能看出他既会问**日常问题**
   （今天天气、这个月账单、算个数），也会问**笔记里的事**。

    答：会问日常问题也需要检索资料的人

2. **什么场景**：他什么时候会打开它？举两个真实问题：一个**日常问题**（不查笔记也能答），
   一个**笔记问题**（必须翻笔记才能答对）。分别写出输入什么、期待得到什么。

    答：日常提问的时候或者检索资料的时候，日常提问的时候期望得到模型正常的回答。检索资料时期望得到模型按工具回答的内容，如检索关键词或者阅读全文

3. **现在怎么干**：没有它时，这两类问题他分别怎么办？（日常问题问通用聊天机器人或自己查；
   笔记问题自己翻文件、grep，把片段喂给模型但不敢信它有没有编。）哪一步最麻烦？

    答：日常提问问其他聊天机器人或者自己搜索，检索资料时需要自己翻文件，复制关键词喂给模型，还要担心模型是否编造

4. **做成之后**：它比「只会检索的 MCP 工具」多做了什么？（例如：能接住日常对话；
   能自己判断要不要查笔记；查完能带「文件:行号」回答、让你回原文核对。）拿什么判断它有用？

    答：能够进行日常对话，能自行判断是否调用工具，能返回原文核对

5. **一句话定位**（≤60 字）：要同时体现「能聊天」和「能查笔记带引用」，不能只写
   「查询工具 / 检索工具」。格式参考：*给____的____，用____把____变____*；
   下面的示例只示范长度，场景不同，不要照抄：
   「给图书馆管理员的值班小工具，用扫码枪把还书登记从 3 分钟缩短到 10 秒」。

    答：一款既能日常聊天也能检索资料的小工具，在检索资料时能返回原文和行号，减少了用户自己查找的时间

6. **范围（先定它，工具表和回答模式才有答案）**：agent 是只答笔记问题，还是日常问题 +
   笔记问题都答？如果两类都答，主次是什么、为什么？范围不是一句文案，它直接决定三样东西：
   - **工具表**：只答笔记 → 有 MCP 知识工具就够；也答日常 → 必须有行动工具（天气/账单/计算），
     而且两类工具结果去处不同（知识→证据池；行动→只回填，不要求引用）；
   - **回答模式**：只答笔记 → 可以只保留 grounded（每条都校验引用）；两类都答 → 必须同时有
     plain（日常直接自然语言）和 grounded（笔记走内部 JSON→校验→渲染），还要定「什么时候走哪条」；
   - **验收场景**：只答笔记 → 场景围绕引用与证据不足；两类都答 → 要加日常问题、混合问题、
     行动工具失败。
   例：写「只答笔记问题」，Q7 就变成核心；写「日常为主、笔记为辅」，工具表必须先接天气/账单，
   而且日常回答不能套 JSON。想看两种模式的实际差别，跑同目录的
   [day71_answer_stage_demo.py](day71_answer_stage_demo.py)：分支 D（第 300 行起，日常→plain）
   和分支 A（第 293 行起，笔记→grounded）对照着看。

    答：都能回答，日常为主、笔记为辅
    工具表必须先接天气/账单，而且日常回答不能套 JSON

7. **为什么把 RAG 拆成独立项目**：4 份笔记约 1,000 行，关键词检索是否已经够 agent 用？
   什么条件下你会把检索接回 agent？不要用「周计划要求」当产品理由。

    答：因为笔记较少，关键词检索已经足够使用
    语料库扩大，关键词检索已经满足不了需求时

**旧版草稿（按 Week09 检索工具写的，保留对照，不要当最终答案）**

> 1. 给平时查阅资料，要用资料回答问题的人
> 2. 查询资料时，输入关键词，得到资料原文和行号
> 3. 自己翻文件，查找关键词，拿关键词给模型
>    自己翻文件最麻烦，还要考虑模型回答是否正确
> 4. 不用翻文件，模型回答直接给出原文和行号，能够回原文核对
> 5. 给查阅资料的人用的查询工具，将关键词交给模型自动得到关键词所在原文和行号，
>    能够节省翻找资料的时间

## 二、用户走一遍

写两条时间线：**日常问题**和**笔记问题**，各 5～8 步。示例可以用「上海今天天气怎么样？」
（日常，走行动工具，不查笔记）和「我的笔记里怎么处理流式块？」（笔记，走 MCP 知识工具 →
证据池 → 引用校验）；写你真实会问的也可以，但要能看出两条路径不一样。每步写清四件事：

1. **谁在做**：用户 / 模型 / 你的程序 / MCP server / 工具（不要全写成「系统」）；
2. **做什么**：输入是什么、输出是什么；
3. **对应哪个已验收零件**，或者标「新写」；
4. **这一步失败了**，用户会看到什么。

必须能指出四个位置：**第一次模型决策点、第一次工具调用、证据从哪里来、最终答案在哪里生成**。
按你真实会问的一次问题写，不要编虚构用户。

格式参考（另一个领域，只示范粒度，不要照抄内容）：

```text
1. 用户：输入「上周打车费能报吗」
2. 程序：组 system + user 消息，交给模型
3. 模型：判断信息不足，点单 search_policies("打车 报销")   ← 第一次模型决策点
4. 程序：执行工具，回填命中条款原文和行号
5. 模型：点单 calculate(金额=128)                          ← 第二次工具调用
6. 程序：回填计算结果
7. 模型：产出回答，引用「报销制度:12-14」                   ← 最终答案在这里生成
失败路径：第 4 步工具报「文件不存在」→ 错误当观察回填，模型换关键词重试
```

想看真实循环的粒度，可以跑一遍离线宿主（0 次真实模型调用）：

```powershell
.venv\Scripts\python.exe -B -X utf8 weeks\week09_advanced\demos\day69\day69_host.py --fake
```

> **AI 参考（2026-11-28 补全）**：你写的日常 1～7 已保留骨架；下面把日常第 3～7 步的主体和
> trace 归属校正到「模型/程序」各司其职，并补全笔记线 8 步（多一步，因为 MCP server 是独立进程）。
> 注意：日常线不产生 JSON；笔记线第 8 步才由宿主另起无工具调用。

| 类型（日常/笔记） | 步 | 谁在做 | 做什么（输入 → 输出） | 资产 / 新写 | 失败会怎样 |
|---|---|---|---|---|---|
| 日常 | 1 | 用户 | 输入「上海今天天气怎么样？」 | 新写：CLI 读入；可参考 Week01 `chat_cli` 的交互 | 输入为空 → 提示用法并退出 |
| 日常 | 2 | 程序 | 组 system + user 消息；把工具清单（本次含 `get_weather`）转成 tools | 新写：messages 组装；参考 `weeks/week09_advanced/demos/day69/day69_host.py` | 配置缺失 → 启动时报错，不发模型请求 |
| 日常 | 3 | 模型 | 判断要查天气，返回 `tool_call: get_weather("上海")` ← 第一次模型决策点 | 复用 Week01 `weeks/week01_llm_api/chat_cli/llm.py` 的 `chat()`；循环新写 | 超时/限流 → 按 Week01 的 retry；仍失败 → 提示「模型暂时不可用」 |
| 日常 | 4 | 程序 | 执行 `get_weather("上海")`，把结果作为 tool 消息回填 | 复用 Week02 `weeks/week02_tools/demos/shared/tools.py` 的 `get_weather()`；分发新写 | 工具抛异常 → 错误文本当观察回填，交给模型解释 |
| 日常 | 5 | 模型 | 看到天气结果，不再调工具，`content` 非空、直接给回答 | 复用 `chat()`；停止条件新写 | 模型还想调工具 → 撞 `max_steps`，走兜底回答 |
| 日常 | 6 | 程序 | 判定无 `tool_calls`：日常模式不收 JSON，直接展示 content；trace 记 `answer_mode=plain` | 新写：模式判定/输出；复用 Week06 `weeks/week06_retrieval_eval/demos/shared/run_logs.py` 的 `run_logged()` | 空回答 → 提示重试并写明原因 |
| 日常 | 7 | 程序 | 打印回答与 trace 路径，本轮结束 | 同上 | 落盘失败 → 至少打印到终端，不吞错 |
| 笔记 | 1 | 用户 | 输入「我的笔记里怎么处理流式块？」 | 新写：CLI | 输入为空 → 提示并退出 |
| 笔记 | 2 | 程序 | 组 system + user；读 MCP tools 清单并转成 OpenAI tools（`search_notes` / `read_note`） | 新写 messages；复用 Day69 的 `list_tools` → tools 转换 | MCP 起不来 → 提示「知识服务不可用」，日常问题仍可答 |
| 笔记 | 3 | 模型 | 判断要查笔记，返回 `tool_call: search_notes("流式块")` ← 第一次模型决策点 | 复用 `chat()`；循环新写 | 模型不调工具直接答 → 证据池空，按「证据不足」处理 |
| 笔记 | 4 | 程序 | 通过 MCP client `call_tool` 把请求发给 server 进程 | 复用 `weeks/week09_advanced/demos/day69/day69_host.py` 的 Client 用法；新写适配 | 超时/断开 → 错误当观察回填，最多重试 1 次 |
| 笔记 | 5 | MCP server | 执行 `search_notes`，返回命中（path / start_line / end_line / heading / text） | 复用 `projects/mcp_server/search.py` | 无命中 → 返回空列表，不编造 |
| 笔记 | 6 | 程序 | 证据池按 `source + 行号` 去重，把命中回填成 tool 消息 | 新写：证据池 | 证据超预算 → 截断并记录丢弃数量 |
| 笔记 | 7 | 模型 | 看到证据后停止点单（无 `tool_calls`） ← 停止条件 | 复用 `chat()`；停止判断新写 | 继续点单 → 撞 `max_steps` |
| 笔记 | 8 | 程序 | 另起无工具 JSON 调用（status/answer/cited_ids）→ `check_grounded_reply` → 渲染自然语言 +「文件:行号」；trace 记 `answer_mode=grounded` | 复用 Week05 `weeks/week05_rag/demos/shared/rag_functions.py` 的 `check_grounded_reply()`、`chat()`、`run_logged()` | 伪造引用 → 重试 1 次；失败 → 展示「证据不足/无法校验」并附证据清单 |

## 三、架构图

两张图：**图 A agent**、**图 B RAG 项目**。用 mermaid 写在下面，或同目录图片
（`![架构图](day71_架构图.png)`）。

*图 A：agent（`projects/personal_agent/`）*

- 四层：入口 / 循环（模型决策、工具分发、停止条件）/ 工具层（知识工具只有 MCP
  `search_notes`、`read_note`；行动工具：天气、账单、计算）/ 数据（`notes/`、SQLite 种子、评测题集）；
- 标明宿主与进程边界：自建 CLI 宿主（`python -m projects.personal_agent`），MCP client 与 server 分进程；
- 箭头写清流过去的是什么（问题、工具参数、工具观察、证据、回答）；
- 标 `[新写]` / `[复用]`；至少两条失败路径（工具失败、证据不足）；
- 两类工具结果分开画：知识工具结果进证据池；行动工具结果只当观察，不进证据池、不要求引用；
- 标两种回答模式：日常问题直接自然语言回答；笔记问题在循环结束后由宿主另起一次 JSON 调用，
  校验 `status/answer/cited_ids` 后再渲染成自然语言 +「文件:行号」（JSON 只在内部，用户看到的是文本）；
- 工具层**不要画向量 RAG**（已拆到项目二）。

*图 B：RAG 项目（`projects/notes_rag/`）*

- 入口是 CLI，没有模型工具循环；
- 三段：建索引（加载 → 切块（带标题/行号）→ embedding → 索引）、检索（keyword / vector /
  hybrid + RRF → 证据列表）、评测（题集 → 指标 → 报告）；
- 数据：`notes/`、embedding 缓存、索引、扩展题集与冻结留出；
- 与 agent 本周互不调用，只留 `search(query, k, mode)` 接口，用虚线标「以后可接，本周不接」；
- 一条失败路径（语料里没有答案 → 返回不足，不硬编）。

两张图下面各用 5～8 行解释：为什么这样切、哪段最容易出问题、图 B 为什么值得单独存在。

> **AI 参考（2026-11-28 补全）**：两张图与解释按方案 B 重画，用于实现对照。

**图 A（agent）** 答：

```mermaid
flowchart TD
    U["用户输入（日常 / 笔记问题）"] --> CLI["CLI 入口 [新写]"]
    CLI --> MSG["组装 messages + 工具清单 [新写]"]
    MSG --> M{"模型决策 chat() [复用 Week01]"}
    M -- "tool_calls" --> DISP["工具分发 [新写]"]
    DISP --> KT["MCP client 调用 [复用 Day69]"]
    KT -->|"stdio JSON-RPC"| SRV["MCP server 进程：search_notes / read_note [复用 Week09]"]
    SRV -->|"命中 path:行号 + text"| POOL["证据池去重 [新写]"]
    POOL -->|"tool 观察"| M
    DISP --> AT["行动工具：天气 / 账单 / 计算 [复用 Week02]"]
    AT -->|"观察，不进证据池"| M
    M -- "无 tool_calls" --> STOP{"停止判断：max_steps / 超时 / 重复调用 [新写]"}
    STOP -- "日常，或证据池空" --> PLAIN["plain：直接展示 content；trace answer_mode=plain"]
    STOP -- "笔记且证据池非空" --> ANS["另起无工具 JSON 调用：status/answer/cited_ids [新写]"]
    ANS --> CHK{"check_grounded_reply [复用 Week05]"}
    CHK -- "通过" --> REN["渲染自然语言 + 文件:行号；trace answer_mode=grounded"]
    CHK -- "失败" --> RETRY["重试 1 次"]
    RETRY --> CHK
    PLAIN --> OUT["输出 + trace [复用 Week06 run_logged]"]
    REN --> OUT
    DATA1["notes/"] --> SRV
    DATA2["SQLite 种子"] --> AT
    FAIL1["失败：MCP 断开 → 提示知识服务不可用"] -.-> KT
    FAIL2["失败：引用校验两次不过 → 展示证据清单与原因"] -.-> CHK
```

图 A 下面的解释：

答：四层分开是为了让「模型决策」和「程序职责」不混：模型只负责点单和起草，工具执行、
证据去重、引用校验、trace 落盘都在宿主。MCP 单独进程是为了崩溃隔离——server 挂了
agent 还能答日常问题。两类工具结果必须分流：行动工具（天气/账单）的事实不需要引用，
混进证据池会让引用校验语义变乱。最容易出问题的是循环停止和引用校验：模型可能反复调
工具，或编号合法但语义不支持。两条失败路径分别画在 MCP 调用和校验节点。

**图 B（RAG 项目）** 答：

```mermaid
flowchart TD
    CLI["CLI：index / search / eval [新写]"] --> L
    L["加载 notes/ [复用 Week05 load_sources]"] --> C["按标题/小节切块：8 行 + 重叠 2，带 heading 与行号 [复用+升级]"]
    C --> E["embedding bge-small-zh [复用]"]
    E --> IX[("本地索引 / Qdrant [复用]")]
    CLI --> Q["query"]
    Q --> KW["keyword 检索"]
    Q --> VEC["vector 检索"]
    IX --> VEC
    KW --> RRF
    VEC --> RRF
    RRF["hybrid + RRF + 去重 / 过滤"] --> EV["证据列表：id / source / start_line / end_line / heading / text / score"]
    QS["题集 60~90 + 冻结留出 [扩展]"] --> MET["hit / recall / MRR / precision 分题型 [复用 Week06]"]
    MET --> REP["报告 + 错误分类"]
    EV -. "search(query, k, mode) 以后可接，本周不接" .-> AG["agent 宿主"]
    REP -.-> PLAN["projects/notes_rag/PLAN.md 结论"]
```

图 B 下面的解释：

答：RAG 项目入口是 CLI，没有模型循环，所以它能被单独复跑、单独评测，不受 agent 的提示词
和循环影响。切块带 heading 和行号是引用与评测的基础；三种 mode 走同一个接口，才谈得上
同口径对照。评测段是这个项目存在的理由：旧 30 题和新留出题能复跑，指标变化才可解释。
与 agent 只留 `search()` 接口、本周用虚线，是为了避免又出现两条检索路径抢工具表；
语料扩大、关键词命中率不够时再接。最容易出问题的是切块与指标口径（分母、是否去重）。

## 四、MVP 边界

填三列表格，每行一句并写清「怎么验收」。**必做必须 7 天内能完成**；Week02～09 学过的算复用，
不是重做。必做至少覆盖：

- agent：两类工具、循环停止条件、两种回答模式、失败路径、trace、一次端到端评测；
- RAG 项目：打包复用、切块升级、题集与冻结留出、至少一组同口径对照、错误分类。

「有余力才做」写可砍的；「明确不做」写本周主动放弃的。

答：

> **AI 参考（2026-11-28 补全）**：下面按 7 天可完成量给出边界，验收方式都写成可执行动作。

| 本周必做（含验收方式） | 有余力才做 | 明确不做 |
|---|---|---|
| agent：两类工具进同一张工具表（知识只有 MCP `search_notes` / `read_note`；行动 `get_weather` / `query_orders` / `calculator`）。验收：日常、笔记各跑通一次 | `read_note` 长文分段、更多行动工具 | 把向量 RAG 塞回 agent 工具表 |
| agent：循环停止条件（无 `tool_calls`、`max_steps`、超时、重复调用）与失败兜底。验收：故意让工具报错、`max_steps=2` 仍给出可解释回答 | 流式输出 | 多 agent / router |
| agent：plain + grounded 两种回答模式，JSON 只在宿主内部。验收：日常回答不含 JSON，笔记回答带「文件:行号」 | 引用高亮 UI | 第三方宿主（只保留 MCP 兼容说明） |
| agent：trace（`answer_mode`、工具调用、证据 id、失败原因）。验收：每次运行落一个 `outputs/` 目录，事后能复述一轮 | 成本统计报表 | HTTP 服务 |
| RAG：打包复用九函数 + 冻结旧基线。验收：一条命令复现旧 30 题指标 | rerank 模型 | 连接器 / 多格式文档 |
| RAG：切块升级（标题/小节 + 行号）与 keyword / vector / hybrid + RRF。验收：三种 mode 都返回带行号证据 | 换 embedding 模型对比 | 前端 |
| RAG：题集 30→60~90 + 新冻结留出 + hit/recall/MRR/precision + 错误分类。验收：报告含分题型表和失败案例 | 多跳题 | 伪造「显著提升」的结论 |
| RAG：至少一组同口径对照（新切块 vs 旧切块，或 keyword vs vector vs hybrid）。验收：固定题集、固定 k、同指标；差异 1～2 题写「测不出稳定差异」 | 显著性检验 | 大规模爬语料 |

## 五、复用决策

从盘点输出里选 **5～8 个**零件填表。接口匹配就复用；不匹配就重写接口层，不整段复制业务。
复用和重写都要写理由与风险。提示：RAG 九函数与评测函数主要给项目二用；agent 只复用
`check_grounded_reply`（引用校验）和 Week07 的 trace 思路。

答：

> **AI 参考（2026-11-28 补全）**：按「接口是否匹配」判断，不按「学过没学过」判断。

| 零件（路径 + 函数） | 复用 / 重写 / 不用 | 理由 | 风险 |
|---|---|---|---|
| Week01 `weeks/week01_llm_api/chat_cli/llm.py` 的 `chat()` | 复用 | 重试、超时、usage 已验收，换模型不用改循环 | 返回结构含 usage；stream 分支本周不用 |
| Week02 `weeks/week02_tools/demos/shared/tools.py` 的 `get_weather` / `query_orders` / `calculator` | 复用（包一层） | 行动工具语义清楚、返回稳定，只需转成 OpenAI tool schema | 天气是快照数据，不能宣称实时 |
| Week03 `weeks/week03_agent_loop/exercises/day27_integrated_exercises.py` 的 `run_agent` | 参考重写 | 停止条件、注入 `chat_fn` 的思路可沿用；但工具来自 MCP、证据要入池，接口不匹配 | 直接复制会带旧 trace / 证据结构 |
| Week05 `weeks/week05_rag/demos/shared/rag_functions.py` 的 `check_grounded_reply()` | 复用 | 引用校验逻辑已验收，agent 笔记回答直接调用 | 只校验编号存在与格式，不校验语义支持，须写进限制 |
| Week05 `rag_functions.py` 的 `load_sources` / `chunk_documents` / `retrieve_chunks` | 给项目二复用 | RAG 项目主体；agent 本周不接向量检索 | 旧切块按 8 行、缺 heading，需升级 |
| Week06 `weeks/week06_retrieval_eval/demos/shared/evaluation_functions.py` + `day44_labels.json` | 给项目二复用/扩展 | 指标函数可复用；旧 30 题做基线，新题扩到 60~90 | 旧 6 道 holdout 已暴露，不能当新留出 |
| Week06 `weeks/week06_retrieval_eval/demos/shared/run_logs.py` 的 `run_logged()` + Week07 trace 思路 | 复用（思路） | 输出目录与字段约定一致，便于事后核对 | 旧 trace 绑定 RAG 函数，需重写成宿主侧 trace |
| Week09 `weeks/week09_advanced/demos/day69/day69_host.py` 的 Client / `list_tools` 转换 + `projects/mcp_server/server.py` | 复用 | MCP 建连、工具转换、服务端工具已验收，省最大集成成本 | 子进程在 AI 沙箱受限，真实联调要在学员终端 |

## 六、验收场景

写 **6 个场景（agent 4 个 + RAG 项目 2 个）**，格式：**输入/动作 → 期望行为 → 怎么判通过**。
至少覆盖：日常问题直接回答；笔记问题引用正确；证据不足时明说；工具或回答失败可解释；
RAG 三种 mode 都返回带行号的证据；RAG 一组同口径对照（差异只有 1～2 题就写「测不出稳定差异」）。

答：

> **AI 参考（2026-11-28 补全）**：每条都写成可判定的证据，不写「体验好」。

| 输入 | 期望行为 | 判定通过的证据 |
|---|---|---|
| agent：日常「上海今天天气怎么样？」 | 不查笔记，调 `get_weather` 后直接自然语言回答 | 输出含天气事实；trace `answer_mode=plain`；没有 status/answer/cited_ids 字段 |
| agent：笔记「我的笔记里怎么处理流式块？」 | 调 MCP `search_notes` → 证据池 → grounded JSON → 校验 → 带「文件:行号」回答 | 引用 id 全在证据池；行号能在 `notes/` 定位到原文 |
| agent：笔记「笔记里有没有讲 Kubernetes 调度？」 | 检索为空，不发回答调用，直接说明证据不足 | 无 JSON 调用；trace 记证据为空；回答不编造 |
| agent：故意断开 MCP server 或让模型超时 | 宿主兜底：提示「知识服务不可用，可先问日常问题」，不崩溃 | 进程不退出；trace 有失败原因；下一个日常问题仍能答 |
| RAG：`search(query, k=3, mode=keyword/vector/hybrid)` | 三种 mode 都返回 `list[dict]`，每项含 source/start_line/end_line/text/score | 行号在 `notes/` 可定位；hybrid 结果体现 RRF 排序；无命中返回空列表 |
| RAG：同一 60~90 题、同 k，跑旧基线 vs 新切块/三 mode | 报告分题型 hit/recall/MRR/precision 与错误分类 | 数字可复跑；差异只有 1～2 题时结论写「测不出稳定差异」，并给失败案例与下一步出题计划 |

## 验收方式与判分点（2026-11-28 调整）

Day71 改为**口试问答**：AI 出题，你在聊天里回答；不再要求六节全部填满，文档保留为设计参考。
题目在 [day71_验收问题.md](day71_验收问题.md)；写完答案告诉 AI 开始验收。
判分仍看下面 6 条，答完由 AI 逐条对照，全部通过后进入 Day72（不代写、不替你改答案）：

1. 定位具体：谁、两个场景（日常 + 笔记）、省掉哪一步；能看出它是「能聊天、也能查笔记」的
   助理，而不是 Week09 的检索服务；能说清 Q6 的范围与主次、Q7 的拆分理由。
2. 两条 agent 时间线的骨架：谁是主体、工具调用在哪、证据从哪来、答案在哪生成；
   能指出至少一条失败路径落在哪一步。
3. 架构分层：agent 的入口/循环/工具层/数据、宿主与 MCP server 的进程边界、两类工具结果分流、
   两种回答模式；RAG 项目建索引/检索/评测三段、与 agent 只留接口；能说清为什么这样切。
4. MVP 边界与复用：必做没有把 Week02～09 的重做列进去；能说出 5 个以上复用零件
   （路径 + 函数）和必须新写的部分；说清哪些明确不做。
5. 6 个验收场景的判定方式：日常直接回答、笔记引用正确、证据不足明说、失败可解释、
   RAG 三种 mode 带行号证据、至少一组同口径对照；对照差异只有 1～2 题时能说「测不出稳定差异」。
6. 口答不靠背文档：能用自己的话解释关键判断，引用的资产/数字说得出来源；被追问「为什么」时
   不回到「周计划要求」。

> 2026-11-28 起：验收从「填满六节 + 6 条判分点」改为口试问答；文档只要求要点，
> 不要求全文无空答区。变更原因：学员要加快进入 Day72，设计判断改由口答检验。
> 同日：按学员要求把缺失部分补成参考（AI 参考区），并另建 `day71_验收问题.md` 供作答。

> 2026-11-27 精简：外部调研与 RAG 提升方案移出 Day71（分别在
> `weeks/week10_portfolio/references/同类项目取舍调研.md` 与 `projects/notes_rag/PLAN.md`）；
> 删除原第七节，判分点 10→6，验收场景 9→6。
>
> 2026-11-27 二次修订：Q1～Q5 题面从「检索工具」改为「能聊天、也能查笔记的助理」，
> 原答案移入「旧版草稿」区留作对照，不作为最终答案。
