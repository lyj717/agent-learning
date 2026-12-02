"""宿主要用的三个小工具：建 stdio 会话、转工具表、取工具结果文本。

这三个函数由 AI 提供，Day72 不用改；写循环时按 docstring 调用即可。
"""

import os
import sys
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

REPO_ROOT = Path(__file__).resolve().parents[2]
"""仓库根目录：projects/personal_agent/tools.py 往上两级。"""


def build_stdio_session(notes_root: Path | None = None) -> Client:
    """创建连接 notes MCP server 的 stdio 会话。

    参数：
        notes_root（Path | None，默认 None）：语料根目录。None 表示用
            仓库根的 notes/；CLI 的 --notes-root 会覆盖它。值会通过环境变量
            NOTES_ROOT 传给 server 子进程。

    返回：
        Client：可直接 `async with` 的客户端；进入后能 list_tools /
        call_tool，退出时自动关子进程。

    说明：
        子进程命令是 `python -m projects.mcp_server.server`，工作目录是
        仓库根；工作目录不对会 import 不到 server。
    """
    root = notes_root or REPO_ROOT / "notes"
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "projects.mcp_server.server"],
        env={
            **os.environ,
            "NOTES_ROOT": str(root),
            "PYTHONIOENCODING": "utf-8",
        },
        cwd=str(REPO_ROOT),
    )
    return Client(params)


def mcp_tools_to_openai(tools: list[Any]) -> list[dict[str, Any]]:
    """把 MCP 的 tools/list 结果转成模型能看的 tools 参数。

    参数：
        tools（list[Any]）：`(await session.list_tools()).tools`，每项有
            name、description、input_schema 三个属性。

    返回：
        list[dict[str, Any]]：OpenAI 风格的函数工具列表，每项形如
            {"type": "function",
             "function": {"name": "search_notes",
                          "description": "在本地 Markdown 笔记本里按关键词检索…",
                          "parameters": {"type": "object", "properties": {...}}}}
        name 和 parameters 原样搬自 MCP，模型看到的工具表和宿主发给 server
        的调用是同一套名字。
    """
    converted: list[dict[str, Any]] = []
    for tool in tools:
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema,
                },
            }
        )
    return converted


def tool_result_text(result: Any) -> str:
    """取出 CallToolResult 的全部文本内容，按顺序用换行拼起来。

    参数：
        result（Any）：`await session.call_tool(...)` 的返回，含 content
            与 is_error 字段；content 里每段通常是 TextContent。

    返回：
        str：所有文本段；没有 content 时返回空串。工具失败时这里就是
        ToolError 的错误消息，宿主应连同 is_error 一起回填给模型。
    """
    if not result.content:
        return ""
    texts = [item.text for item in result.content if getattr(item, "text", None)]
    return "\n".join(texts)
