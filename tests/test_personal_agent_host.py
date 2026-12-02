"""Day72 契约测试：假模型 + 进程内 MCP 会话，不联网、不起子进程。

运行：
    .venv\\Scripts\\python.exe -m pytest -p no:cacheprovider --basetemp=.pytest_tmp tests\\test_personal_agent_host.py
"""

import asyncio

from mcp import Client

from projects.mcp_server.server import mcp
from projects.personal_agent.fake_model import FakeModel, scenario_script
from projects.personal_agent.host import run_agent

QUESTION = "我的笔记里函数默认参数有什么坑？"


def _run(scenario: str, *, max_steps: int = 4, repeat_last: bool = False):
    """同步跑一个场景，方便测试里直接断言；参数是场景名与轮数设置。"""

    async def go():
        model = FakeModel(scenario_script(scenario), repeat_last=repeat_last)
        return await run_agent(
            QUESTION,
            model,
            session_factory=lambda: Client(mcp),
            max_steps=max_steps,
        )

    return asyncio.run(go())


def _tool_events(result):
    """取所有 tool 事件。"""
    return [event for event in result.trace if event["event"] == "tool"]


def test_normal_run_has_request_tool_and_final():
    """正常场景：一次工具检索后收尾，trace 三段齐全。"""
    result = _run("normal")
    assert result.stop_reason == "answer"
    assert result.answer.strip()
    kinds = [event["event"] for event in result.trace]
    assert kinds[0] == "request"
    assert "tool" in kinds
    assert kinds[-1] == "final"
    tools = _tool_events(result)
    assert tools[0]["tool"] == "search_notes"
    assert tools[0]["ok"] is True


def test_tool_call_ids_match_tool_messages():
    """assistant 里的 tool_call id 必须和回填的 tool 消息一一对应。"""
    result = _run("normal")
    call_ids = {
        call["id"]
        for message in result.messages
        if message["role"] == "assistant"
        for call in message.get("tool_calls", [])
    }
    tool_ids = {
        message["tool_call_id"]
        for message in result.messages
        if message["role"] == "tool"
    }
    assert call_ids
    assert call_ids <= tool_ids


def test_max_steps_stops_and_returns_fallback():
    """轮数用完：截停，给非空兜底，并为每次调用留下 tool 事件。"""
    result = _run("max_steps", max_steps=2, repeat_last=True)
    assert result.stop_reason == "max_steps"
    assert result.answer.strip()
    assert len(_tool_events(result)) == 2


def test_bad_arguments_recorded_as_failed_tool():
    """工具报错：记成 ok=False 的 tool 事件，不把异常抛给调用方。"""
    result = _run("bad_args")
    tools = _tool_events(result)
    assert tools[0]["ok"] is False
    assert tools[0]["error"]
    assert result.stop_reason == "answer"
