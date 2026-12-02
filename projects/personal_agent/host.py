"""Day72 练习：把 MCP client、工具表和循环接成一个最小 agent。

题面在 `weeks/week10_portfolio/demos/day72/day72_题目说明.md`；
这里只放接口与 trace 契约，实现由你写。

你要实现的是 `run_agent`：建会话、拿工具表、跑假模型循环、执行工具、回填、
写 trace、处理失败与轮数上限。今天不接真实模型，也不做引用校验。
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from projects.personal_agent.agent_types import AgentResult
from projects.personal_agent.fake_model import FakeModel
from projects.personal_agent.tools import (
    build_stdio_session,
    mcp_tools_to_openai,
    tool_result_text,
)

SessionFactory = Callable[[], Any]
"""无参、返回一个 async with 可用的 MCP 会话。"""


async def run_agent(
    question: str,
    model: FakeModel,
    *,
    session_factory: SessionFactory | None = None,
    notes_root: Path | None = None,
    max_steps: int = 4,
) -> AgentResult:
    """跑一次最小 agent 循环，返回回答、停止原因、消息与 trace。
    参数：
        question（str）：用户问题。
        model（FakeModel）：今天用假模型；它有 chat(messages, tools)，
            返回 ModelReply（content / tool_calls / usage / reasoning）。
        session_factory（SessionFactory | None，默认 None）：无参、返回
            `async with` 可用的 MCP 会话；None 时用
            `build_stdio_session(notes_root)`。检查器会注入进程内会话。
        notes_root（Path | None，默认 None）：语料根目录；None 用默认 notes/。
        max_steps（int，默认 4）：最多几轮模型调用。
    返回：
        AgentResult：字段为 answer（str）、stop_reason（answer / max_steps）、
            messages（list[dict]）、trace（list[dict]）、usage（dict）。
    trace 契约（检查器按这个判）：
        request：event / question / tools（工具名列表）/ max_steps，最先写。
        tool：event / step / tool / arguments / ok / result / error，
            每次工具调用一条；ok=False 时 error 非空。
        final：event / stop_reason / steps / answer，最后写。
    """
    trace: list[dict] = []
    step = 0
    usage: dict = {}
    factory = (
        session_factory()
        if session_factory is not None
        else build_stdio_session(notes_root)
    )
    async with factory as session:
        tools = mcp_tools_to_openai(tools=(await session.list_tools()).tools)
        tool_names = [tool["function"]["name"] for tool in tools]
        trace.append(
            {
                "event": "request",
                "question": question,
                "tools": tool_names,
                "max_steps": max_steps,
            }
        )
        messages = [
            {
                "role": "system",
                "content": "你是一位笔记检索小助手，一切回答都要来源于资料原文，先查笔记再回答，如果笔记中没有相关内容就如实回答没有，不能编造事实",
            },
            {"role": "user", "content": question},
        ]
        for index in range(max_steps):
            step = index + 1
            reply = model.chat(messages, tools)
            usage = reply.usage
            if not reply.tool_calls:
                answer = reply.content
                trace.append(
                    {
                        "event": "final",
                        "stop_reason": "answer",
                        "steps": step,
                        "answer": answer,
                    }
                )
                return AgentResult(
                    answer=answer,
                    stop_reason="answer",
                    messages=messages,
                    trace=trace,
                    usage=usage,
                )
            else:
                tool_calls = reply.tool_calls
                messages.append(
                    {
                        "role": "assistant",
                        "content": reply.content,
                        "tool_calls": [
                            {
                                "id": tool_call.id,
                                "type": "function",
                                "function": {
                                    "name": tool_call.name,
                                    "arguments": tool_call.arguments,
                                },
                            }
                            for tool_call in tool_calls
                        ],
                    }
                )
                for tool_call in tool_calls:
                    id = tool_call.id
                    name = tool_call.name
                    arguments = tool_call.arguments
                    json_error = False
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except json.JSONDecodeError:
                            json_error = True
                    else:
                        if not isinstance(arguments, dict):
                            json_error = True
                    if json_error:
                        trace.append(
                            {
                                "event": "tool",
                                "step": step,
                                "tool": name,
                                "arguments": arguments,
                                "ok": False,
                                "result": None,
                                "error": f"参数不是合法 JSON: {arguments}",
                            }
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": id,
                                "content": f"参数不是合法 JSON: {arguments}",
                            }
                        )
                        continue
                    if name not in tool_names:
                        trace.append(
                            {
                                "event": "tool",
                                "step": step,
                                "tool": name,
                                "arguments": arguments,
                                "ok": False,
                                "result": None,
                                "error": f"未知工具: {name}",
                            }
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": id,
                                "content": f"未知工具: {name}",
                            }
                        )
                        continue
                    result = await session.call_tool(name, arguments)
                    ok = not result.is_error
                    text = tool_result_text(result)
                    trace.append(
                        {
                            "event": "tool",
                            "step": step,
                            "tool": name,
                            "arguments": arguments,
                            "ok": ok,
                            "result": text if ok else None,
                            "error": None if ok else text,
                        }
                    )
                    messages.append(
                        {"role": "tool", "tool_call_id": id, "content": text}
                    )
        if step == max_steps:
            trace.append(
                {
                    "event": "final",
                    "stop_reason": "max_steps",
                    "steps": step,
                    "answer": "兜底回答",
                }
            )
            return AgentResult(
                answer="兜底回答",
                stop_reason="max_steps",
                messages=messages,
                trace=trace,
                usage=usage,
            )
