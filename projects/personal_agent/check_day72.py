"""Day72 离线检查器：用进程内 MCP 会话把 6 个场景跑一遍并核对 trace。

它不联网、不起子进程，所以 AI 与学员都能在仓库根目录直接跑：
    .venv\\Scripts\\python.exe -B -X utf8 -m projects.personal_agent.check_day72

检查的是 host.run_agent 的契约，不是代码写法；失败项会打印断言原因。
"""

import asyncio
import sys
from typing import Any

from mcp import Client

from projects.mcp_server.server import mcp
from projects.personal_agent.agent_types import AgentResult
from projects.personal_agent.fake_model import FakeModel, scenario_script
from projects.personal_agent.host import run_agent

QUESTION = "我的笔记里函数默认参数有什么坑？"


def _events(result: AgentResult, kind: str) -> list[dict[str, Any]]:
    """取某类 trace 事件；参数是运行结果与 event 名，返回事件列表。"""
    return [event for event in result.trace if event.get("event") == kind]


def _tool_events(result: AgentResult) -> list[dict[str, Any]]:
    """取所有 tool 事件。"""
    return _events(result, "tool")


async def _run(
    scenario: str, *, max_steps: int = 4, repeat_last: bool = False
) -> AgentResult:
    """用进程内会话跑一个场景；参数是场景名与轮数设置，返回运行结果。"""
    model = FakeModel(scenario_script(scenario), repeat_last=repeat_last)
    return await run_agent(
        QUESTION,
        model,
        session_factory=lambda: Client(mcp),
        max_steps=max_steps,
    )


async def check_normal() -> str:
    """正常场景：检索成功、拿到最终回答，trace 三段齐全。"""
    result = await _run("normal")
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    assert result.answer.strip(), "answer 为空"
    assert _events(result, "request"), "缺 request 事件"
    tools = _tool_events(result)
    assert tools, "缺 tool 事件"
    assert tools[0]["ok"] is True, f"工具应成功：{tools[0]}"
    assert _events(result, "final"), "缺 final 事件"
    assert any(message["role"] == "assistant" for message in result.messages)
    assert any(message["role"] == "tool" for message in result.messages)
    ids = {
        call["id"]
        for message in result.messages
        if message["role"] == "assistant"
        for call in message.get("tool_calls", [])
    }
    tool_ids = {
        message.get("tool_call_id")
        for message in result.messages
        if message["role"] == "tool"
    }
    assert ids and ids <= tool_ids, f"tool_call 与 tool 消息对不上：{ids} / {tool_ids}"
    return f"工具 {tools[0]['tool']} 成功，answer={result.answer[:30]}…"


async def check_bad_args() -> str:
    """坏参数场景：读不存在的笔记，is_error 要记为失败，但不能崩。"""
    result = await _run("bad_args")
    tools = _tool_events(result)
    assert tools, "缺 tool 事件"
    assert tools[0]["ok"] is False, f"应记为失败：{tools[0]}"
    assert tools[0]["error"], "失败时 error 不能为空"
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    return f"失败被记录：{tools[0]['error'][:40]}…"


async def check_unknown_tool() -> str:
    """未知工具场景：协议层报错要被兜住，回填成 tool 消息后继续。"""
    result = await _run("unknown_tool")
    tools = _tool_events(result)
    assert tools, "缺 tool 事件"
    assert tools[0]["ok"] is False, f"应记为失败：{tools[0]}"
    assert tools[0]["error"], "失败时 error 不能为空"
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    return "未知工具被兜住"


async def check_bad_json() -> str:
    """坏 JSON 场景：参数字符串不是合法 JSON，应跳过执行并记失败。"""
    result = await _run("bad_json")
    tools = _tool_events(result)
    assert tools, "缺 tool 事件"
    assert tools[0]["ok"] is False, f"应记为失败：{tools[0]}"
    assert "JSON" in str(tools[0]["error"]).upper(), f"error 没提 JSON：{tools[0]}"
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    return "坏 JSON 被兜住"


async def check_max_steps() -> str:
    """轮数场景：模型一直要调工具，宿主必须截停并给兜底回答。"""
    result = await _run("max_steps", max_steps=2, repeat_last=True)
    assert result.stop_reason == "max_steps", f"stop_reason={result.stop_reason}"
    assert result.answer.strip(), "兜底 answer 不能为空"
    assert len(_tool_events(result)) == 2, "应执行 2 轮工具调用"
    final = _events(result, "final")[-1]
    assert final["stop_reason"] == "max_steps", f"final={final}"
    return f"2 轮后截停：{result.answer[:40]}…"


async def check_no_tool() -> str:
    """不用工具场景：模型直接回答，不应有 tool 事件。"""
    result = await _run("no_tool")
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    assert result.answer.strip(), "answer 为空"
    assert not _tool_events(result), "这一场景不该有 tool 事件"
    return "直接回答，无 tool 事件"


CASES = (
    ("normal", check_normal),
    ("bad_args", check_bad_args),
    ("unknown_tool", check_unknown_tool),
    ("bad_json", check_bad_json),
    ("max_steps", check_max_steps),
    ("no_tool", check_no_tool),
)


async def main() -> int:
    """逐个跑场景并打印结果；有失败返回 1，全过返回 0。"""
    failed = 0
    for name, check in CASES:
        try:
            detail = await check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL  {name:<12} {error}")
        except Exception as error:  # noqa: BLE001
            failed += 1
            print(f"ERROR {name:<12} {type(error).__name__}: {error}")
        else:
            print(f"PASS  {name:<12} {detail}")
    total = len(CASES)
    print()
    print(f"{total - failed}/{total} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
