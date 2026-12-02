"""Day72 演示：MCP client 到底给了 agent 什么。

这份演示不调用模型，只回答三个问题：
1. 模型看到的工具表（OpenAI tools 形状）是从哪来的；
2. 一次 call_tool 成功/失败时，客户端拿到什么；
3. 同一个工具协议，进程内和 stdio 子进程两种传输有什么区别。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day72\\day72_mcp_client_demo.py
加 --stdio 会另起一个 MCP server 子进程（AI 沙箱里会 WinError 5，学员终端可以跑）。
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp import Client, StdioServerParameters

from projects.mcp_server.server import mcp
from projects.personal_agent.tools import (
    mcp_tools_to_openai,
    tool_result_text,
)


def print_intro() -> None:
    """打印演示目标，先讲清这份文件负责整条链路的哪一段。"""
    print("== 0. 这份演示要回答什么 ==")
    print("Day72 的 agent 链路有三段：")
    print("  ① MCP client：连上 server，拿工具表，调工具；")
    print("  ② 工具表交给模型：把 MCP tools 转成 OpenAI tools；")
    print("  ③ 假模型循环：模型点单、宿主执行并回填、最后收尾。")
    print("这份演示只展开 ①：client 连上 server 之后拿到了什么、怎么调用。")
    print("① 对应 host.run_agent 的开场两步；②③ 在 host.py 里由你写。")
    print("模型调用次数：0。")
    print()


async def inspect_session(session: object, label: str) -> None:
    """对一个已连接的 MCP 会话做 list_tools / call_tool 观察。"""
    result = await session.list_tools()
    tools = result.tools
    print(f"== 2. tools/list（{label}）：{len(tools)} 个工具 ==")
    for tool in tools:
        print(f"  - {tool.name}：{(tool.description or '').strip()[:50]}")
    print()

    converted = mcp_tools_to_openai(tools)
    print("== 3. 转成 OpenAI tools 之后，模型看到的第一项 ==")
    print(json.dumps(converted[0], ensure_ascii=False, indent=2)[:600])
    print("……（name / description / parameters 三样，就是模型能看到的全部）")
    print()

    print("== 4. call_tool：成功一次、失败一次 ==")
    ok = await session.call_tool("search_notes", {"keyword": "默认", "limit": 3})
    print(f"[成功] is_error={ok.is_error}，命中的 {len(ok.content)} 段文本：")
    print(tool_result_text(ok)[:400])
    print()

    bad = await session.call_tool("read_note", {"name": "missing.md"})
    print(f"[工具内报错] is_error={bad.is_error}，客户端读到的文本：")
    print(tool_result_text(bad)[:160])
    print()

    unknown = await session.call_tool("delete_all", {})
    print(f"[不存在的工具] is_error={unknown.is_error}，客户端读到的文本：")
    print(tool_result_text(unknown)[:160])
    print()
    print("关键区别：工具自己 raise ToolError、以及调用不存在的工具，")
    print("在这套 SDK 里都会变成 is_error=True 的 result，而不是抛异常。")
    print("连接断开、协议消息不合规等更底层的问题，才会抛 MCPError。")
    print("所以宿主两种都要兜：result.is_error=True 就回填，异常也要回填。")
    print()


async def main() -> None:
    """跑进程内会话；--stdio 时再跑一次 stdio 子进程会话。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="另起 MCP server 子进程（AI 沙箱会失败，学员终端可跑）",
    )
    args = parser.parse_args()

    print_intro()

    print("== 1. 进程内传输：不走子进程，直接把 server 对象交给 Client ==")
    async with Client(mcp) as session:
        await inspect_session(session, "进程内")

    if args.stdio:
        print("== 5. stdio 传输：另起 python -m projects.mcp_server.server ==")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "projects.mcp_server.server"],
            cwd=str(REPO_ROOT),
        )
        async with Client(params) as session:
            await inspect_session(session, "stdio")
    else:
        print("== 5. 没有跑 stdio ==")
        print("AI 沙箱不能起子进程（CreateFile pipe -> WinError 5）；")
        print("学员在自己的终端加 --stdio，可看到同样的工具表和结果。")
        print()
        print(
            "两种传输对 host 的写法没有区别：都是 async with Client(...) as session，"
        )
        print("区别只在 Client 的构造参数（server 对象 vs StdioServerParameters）。")


if __name__ == "__main__":
    asyncio.run(main())
