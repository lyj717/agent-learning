"""Day72 练习：把 MCP client、工具表和循环接成一个最小 agent。

题面在 `weeks/week10_portfolio/demos/day72/day72_题目说明.md`；
Day73 要在这份实现上加「工具表合并、证据池、plain/grounded 回答阶段」，
题面在 `weeks/week10_portfolio/demos/day73/day73_题目说明.md`。
Day73 需要的函数已经在文件顶部导入好；在没写对应代码之前，ruff 会报
未使用（F401），写完就消失，不用管。

你要实现的是 `run_agent`：建会话、拿工具表、跑假模型循环、执行工具、回填、
写 trace、处理失败与轮数上限。今天不接真实模型，也不做引用校验。
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from projects.personal_agent.action_tools import (
    ACTION_NAMES,
    ACTION_TOOLS,
    execute_action,
)
from projects.personal_agent.agent_types import AgentResult
from projects.personal_agent.answer import (
    AnswerValidationError,
    build_answer_messages,
    collect_evidence,
    render_grounded_answer,
    validate_grounded_reply,
)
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
    stop_reason = "answer"
    draft = ""
    factory = (
        session_factory()
        if session_factory is not None
        else build_stdio_session(notes_root)
    )
    async with factory as session:
        mcp_tools = mcp_tools_to_openai(tools=(await session.list_tools()).tools)
        tools = mcp_tools + ACTION_TOOLS
        mcp_tools_name = [tool["function"]["name"] for tool in mcp_tools]
        tool_names = mcp_tools_name + ACTION_NAMES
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
                draft = reply.content
                break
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
                    if name in ACTION_NAMES:
                        ok = True
                        try:
                            text = execute_action(name, arguments)
                        except ValueError as e:
                            ok = False
                            text = e
                    else:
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
        else:
            stop_reason = "max_steps"
    tool_events = [e for e in trace if e["event"] == "tool"]
    evidence = collect_evidence(tool_events)
    if not evidence and stop_reason == "answer" or stop_reason == "max_steps":
        answer = draft if stop_reason == "answer" else "兜底回答"
        trace.append(
            {
                "event": "final",
                "stop_reason": stop_reason,
                "steps": step,
                "answer": answer,
                "answer_mode": "plain",
                "status": "not_applicable",
                "cited_ids": [],
                "evidence_count": 0,
                "attempts": 0,
            }
        )
    else:
        draft = reply.content
        attempts = 0
        answer_messages = build_answer_messages(question, evidence, draft)
        for attempt in (1, 2):
            reply = model.chat(answer_messages, [])
            attempts += 1
            try:
                payload = validate_grounded_reply(reply.content or "", evidence)
            except AnswerValidationError as error:
                trace.append(
                    {
                        "event": "answer",
                        "attempt": attempt,
                        "ok": False,
                        "error": str(error),
                    }
                )
                answer_messages.append(
                    {"role": "assistant", "content": reply.content or ""}
                )
                answer_messages.append(
                    {
                        "role": "user",
                        "content": f"上次输出不合法：{error}，只输出 JSON。",
                    }
                )
            else:
                trace.append(
                    {
                        "event": "answer",
                        "attempt": attempt,
                        "ok": True,
                        "status": payload["status"],
                    }
                )
                answer = render_grounded_answer(payload, evidence)
                status = payload["status"]
                cited_ids = payload["cited_ids"]
                break
        else:
            answer = "抱歉，这次没能生成带依据的回答，请换个问法或稍后再试。"
            status, cited_ids = "failed", []
        trace.append(
            {
                "event": "final",
                "stop_reason": stop_reason,
                "steps": step,
                "answer": answer,
                "answer_mode": "grounded",
                "status": status,
                "cited_ids": cited_ids,
                "evidence_count": len(evidence),
                "attempts": attempts,
            }
        )
    return AgentResult(
        answer=answer,
        stop_reason=stop_reason,
        messages=messages,
        trace=trace,
        usage=usage,
    )
