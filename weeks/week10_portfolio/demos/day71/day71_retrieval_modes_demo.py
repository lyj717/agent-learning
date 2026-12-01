"""Day71 演示：RAG 在整合架构里的两种接法——预检索注入 vs 按需工具。

Week10 要把工具调用、循环控制、RAG、MCP 接成一个产品。接之前先回答一个问题：
**证据是宿主一开始就查好塞给模型，还是模型需要时自己点单要？**

本演示用同一批假资料、同一个脚本化假模型，把两种接法各跑一遍，只打印四件事：
- 谁决定「要不要检索」；
- 模型被调用几次、检索被调用几次；
- 每次请求的 messages 里有什么（截断显示）；
- 最终答案里的引用从哪来。

不连 MCP、不读真实文件、不调用真实模型；它只回答「什么时候检索」这一个问题。
学完应能说清：两种接法各自省什么、费什么，本周项目为什么选其中一种。

注意（2026-11-27 方案 B）：agent 的知识工具只有 MCP 的 search_notes，向量 RAG 已拆到
projects/notes_rag/ 独立项目；本演示的「按需工具」接法不变，只是 B 的工具名换成 MCP 知识工具。

用法（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day71\\day71_retrieval_modes_demo.py
"""

import json

QUESTION = "流式块里哪个字段是增量文本？"

# 固定假资料：每项只有 id、来源、行号范围和正文，和 Week05/06 的 Document 形状一致。
CHUNKS: list[dict[str, str]] = [
    {
        "id": "notes/流式块解剖.md#L26-L31",
        "source": "notes/流式块解剖.md",
        "line_start": "26",
        "line_end": "31",
        "text": "流式块里 delta.content 是增量文本，choices[0].delta 里还可能带 reasoning 内容。",
    },
    {
        "id": "notes/流式块解剖.md#L48-L52",
        "source": "notes/流式块解剖.md",
        "line_start": "48",
        "line_end": "52",
        "text": "流式结束后要检查 finish_reason；length 说明被截断，不是内容错误。",
    },
    {
        "id": "notes/python-notes.md#L12-L15",
        "source": "notes/python-notes.md",
        "line_start": "12",
        "line_end": "15",
        "text": "dict.get 取不到键时返回默认值，和直接下标取值不同。",
    },
]

# 按需工具模式下，模型能看到的工具定义（只保留一个问题需要的知识工具）。
TOOLS: list[dict[str, object]] = [
    {
        "type": "function",
        "function": {
            "name": "search_notes",
            "description": (
                "用关键词在笔记里检索，返回来源文件、行号与正文（MCP 知识工具）。"
                "日常问题不需要调用它。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "要检索的问题或关键词"}
                },
                "required": ["query"],
            },
        },
    }
]


def fake_retrieve(question: str, limit: int = 2) -> list[dict[str, str]]:
    """从固定假资料里挑片段：只按「流式」命中，返回最多 limit 条；不读真实文件。"""
    hits = [chunk for chunk in CHUNKS if "流式" in chunk["text"]]
    return hits[:limit]


def print_messages(messages: list[dict[str, object]], title: str) -> None:
    """按顺序打印 messages 的 role 与截断后的 content，方便对照两种接法。"""
    print(f"\n  {title}")
    for index, message in enumerate(messages, start=1):
        content = str(message.get("content"))[:72].replace("\n", " ")
        print(f"    {index}. role={message['role']:<9} content={content}…")


def run_pipeline(question: str) -> dict[str, object]:
    """接法 A：宿主先检索，把证据塞进 user 消息，再让模型回答一次。"""
    evidence = fake_retrieve(question)
    messages: list[dict[str, object]] = [
        {"role": "system", "content": "只能依据资料回答，引用来源与行号。"},
        {
            "role": "user",
            "content": json.dumps(
                {"question": question, "evidence": evidence}, ensure_ascii=False
            ),
        },
    ]
    # 假模型只做一件事：从 user 消息里的证据抄一个 id 作为引用。
    answer = {
        "status": "answered",
        "answer": "delta.content 是增量文本。",
        "cited_ids": [evidence[0]["id"]] if evidence else [],
    }
    print_messages(messages, "模型看到的 messages：")
    return {
        "mode": "A 预检索注入",
        "decided_by": "宿主",
        "retrieval_calls": 1,
        "model_calls": 1,
        "messages": messages,
        "answer": answer,
    }


def run_agentic(question: str) -> dict[str, object]:
    """接法 B：检索是工具，模型先点单，宿主执行后回填，模型再回答。"""
    messages: list[dict[str, object]] = [
        {"role": "system", "content": "只能依据工具返回的资料回答，引用来源与行号。"},
        {"role": "user", "content": question},
    ]
    retrieval_calls = 0
    model_calls = 0
    answer: dict[str, object] = {}
    for _round in range(1, 4):
        model_calls += 1
        # 假模型：还没看到 tool 结果就点单检索；看到了就给最终回答。
        has_tool_result = any(item["role"] == "tool" for item in messages)
        if not has_tool_result:
            tool_call = {
                "id": "call_1",
                "name": "search_notes",
                "arguments": {"query": question},
            }
            messages.append(
                {"role": "assistant", "content": None, "tool_calls": [tool_call]}
            )
            retrieval_calls += 1
            evidence = fake_retrieve(str(tool_call["arguments"]["query"]))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": "call_1",
                    "content": json.dumps(evidence, ensure_ascii=False),
                }
            )
            continue
        answer = {
            "status": "answered",
            "answer": "delta.content 是增量文本。",
            "cited_ids": [fake_retrieve(question)[0]["id"]],
        }
        messages.append({"role": "assistant", "content": answer["answer"]})
        break
    print_messages(messages, "模型看到的 messages（两轮）：")
    return {
        "mode": "B 按需工具",
        "decided_by": "模型",
        "retrieval_calls": retrieval_calls,
        "model_calls": model_calls,
        "messages": messages,
        "answer": answer,
    }


def show_comparison() -> None:
    """打印两种接法的对照与选择标准，并指出第三种折中。"""
    print("\n" + "=" * 72)
    print("对照：同一问题、同一批资料，只换了「谁决定检索」")
    print("=" * 72)
    rows = [
        ("谁决定要不要检索", "宿主（永远先查）", "模型（需要才点单）"),
        ("模型调用次数", "1 次", "2 次（检索轮 + 回答轮）"),
        ("检索调用次数", "1 次", "1 次（也可以 0 次）"),
        ("证据何时进上下文", "开场就在 user 消息里", "模型点单后才回填"),
        ("不需要检索的问题", "照样查、照样塞，费 token", "模型可以不调工具，直接回答"),
        (
            "知识工具何时调用",
            "宿主每次先查，模型没有选择权",
            "模型按问题决定调不调 MCP 知识工具",
        ),
        ("失败形态", "检索失败则整条流水线失败", "检索失败当观察回填，模型可换词重试"),
    ]
    for label, pipeline, agentic in rows:
        print(f"  - {label}：A＝{pipeline}；B＝{agentic}")
    print("\n第三种折中：宿主先注入一份便宜的「索引/目录」，正文仍按需读。")
    print("  Day69 的 --with-index 就是这种：把 note://index 拼进 system 提示，")
    print("  列表只占少量 token，模型知道有哪些笔记，但读正文仍要调工具。")
    print("  见 weeks/week09_advanced/demos/day69/day69_host.py 第 156～162 行。")


def main() -> None:
    """先交代本演示只回答什么，再各跑一遍两种接法，最后给对照与选择标准。"""
    print(
        "Week10 的 agent 要把工具调用、循环控制、MCP 接成一个产品；RAG 拆成独立项目。"
    )
    print("本演示只回答一个问题：知识是「宿主先查好塞给模型」，")
    print("还是「模型需要时自己点单」？两种都合法，代价不同。")
    print(f"\n固定问题：{QUESTION}")
    print("固定资料：3 段假笔记（不读磁盘、不联网、不调真实模型）。")

    print("\n" + "=" * 72)
    print("接法 A：预检索注入（Week05/06 的 RAG 流水线就是这种）")
    print("=" * 72)
    pipeline = run_pipeline(QUESTION)
    print(
        f"  谁决定检索：{pipeline['decided_by']}；模型 {pipeline['model_calls']} 次，"
        f"检索 {pipeline['retrieval_calls']} 次"
    )
    print(f"  答案：{pipeline['answer']}")

    print("\n" + "=" * 72)
    print("接法 B：按需工具（本周 agent 要用的接法）")
    print("=" * 72)
    print("  模型能看到 tools：")
    print(f"    {TOOLS[0]['function']['name']}：{TOOLS[0]['function']['description']}")
    agentic = run_agentic(QUESTION)
    print(
        f"  谁决定检索：{agentic['decided_by']}；模型 {agentic['model_calls']} 次，"
        f"检索 {agentic['retrieval_calls']} 次"
    )
    print(f"  答案：{agentic['answer']}")

    show_comparison()

    print("\n" + "=" * 72)
    print("本周为什么选 B")
    print("=" * 72)
    print("  1. 日常问题可以不查笔记；只有笔记问题才调 MCP 知识工具（search_notes）。")
    print("  2. 不需要检索的问题可以不查，省一次工具调用与一段上下文 token。")
    print("  3. 工具失败可以当观察回填、换词重试；漏斗式流水线一失败就整条挂。")
    print(
        "  4. 但 B 多一轮模型调用；所以笔记类回答仍由宿主强制「只依据已收集证据」并校验引用，"
    )
    print("     不能让模型在没证据时自由回答；日常问题则直接自然语言回答，不套 JSON。")
    print("\n注意：B 里的「模型决定」仍受工具描述影响；描述含糊，模型会漏调、错调。")
    print("这不是「模型直接拥有资料」——它只看到工具清单，点单之后才拿到证据。")
    print("\n注：按 2026-11-27 方案 B，agent 不再内置向量 RAG；")
    print("    向量检索与评测在 projects/notes_rag/ 独立项目里，本演示只保留接法对照。")


if __name__ == "__main__":
    main()
