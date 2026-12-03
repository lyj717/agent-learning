"""Day73 离线检查器：6 个固定场景，进程内 MCP 会话，不联网、不起子进程。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 -m projects.personal_agent.check_day73

检查的是 host.run_agent 的 Day73 契约：两种回答模式、证据池、内部 JSON、
引用校验、重试与失败兜底、trace 字段。不检查代码写法。
"""

import asyncio
import sys
from typing import Any

from mcp import Client

from projects.mcp_server.server import mcp
from projects.personal_agent.agent_types import AgentResult
from projects.personal_agent.fake_model import (
    FakeModel,
    scenario_script,
)
from projects.personal_agent.host import run_agent

QUESTION = "我的笔记里函数默认参数有什么坑？"
GROUNDED_SOURCE = "python-notes.md:113"
"""search_notes 搜「默认参数」命中的第一条来源与行号。"""


def _events(result: AgentResult, kind: str) -> list[dict[str, Any]]:
    """取某类 trace 事件；参数是运行结果与 event 名，返回事件列表。"""
    return [event for event in result.trace if event.get("event") == kind]


def _tool_events(result: AgentResult) -> list[dict[str, Any]]:
    """取所有 tool 事件。"""
    return _events(result, "tool")


def _final(result: AgentResult) -> dict[str, Any]:
    """取最后一条 final 事件；缺了直接断言失败。"""
    finals = _events(result, "final")
    assert finals, "缺 final 事件"
    final = finals[-1]
    assert "answer_mode" in final, (
        "final 事件缺 answer_mode：host.py 还没接上回答阶段（见题目说明第 3～5 步）"
    )
    return final


async def _run(scenario: str, *, max_steps: int = 4) -> AgentResult:
    """用进程内会话跑一个 Day73 场景；参数是场景名，返回运行结果。"""
    model = FakeModel(scenario_script(scenario))
    return await run_agent(
        QUESTION,
        model,
        session_factory=lambda: Client(mcp),
        max_steps=max_steps,
    )


async def check_grounded_ok() -> str:
    """知识检索后走 grounded：JSON 合法，引用渲染成 文件:行号。"""
    result = await _run("grounded_ok")
    final = _final(result)
    assert result.stop_reason == "answer", f"stop_reason={result.stop_reason}"
    assert final["answer_mode"] == "grounded", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "answered", f"status={final['status']}"
    assert final["cited_ids"] == ["ev_1"], f"cited_ids={final['cited_ids']}"
    assert final["attempts"] == 1, f"attempts={final['attempts']}"
    assert GROUNDED_SOURCE in result.answer, f"回答缺来源行号：{result.answer}"
    assert "{" not in result.answer, "最终回答里不应出现 JSON"
    answers = _events(result, "answer")
    assert len(answers) == 1 and answers[0]["ok"] is True, f"answer 事件={answers}"
    return f"grounded 成功，依据 {GROUNDED_SOURCE}"


async def check_grounded_bad_citation() -> str:
    """第一次引用伪造编号，校验拒绝后重试一次，第二次通过。"""
    result = await _run("grounded_bad_citation")
    final = _final(result)
    assert final["answer_mode"] == "grounded", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "answered", f"status={final['status']}"
    assert final["attempts"] == 2, f"attempts={final['attempts']}"
    assert final["cited_ids"] == ["ev_1"], f"cited_ids={final['cited_ids']}"
    answers = _events(result, "answer")
    assert len(answers) == 2, f"answer 事件数={len(answers)}"
    assert answers[0]["ok"] is False, f"第一次应失败：{answers[0]}"
    first_error = str(answers[0]["error"])
    # 不规定措辞：只要错误信息能说明是「引用编号」的问题就算过；
    # 带上 ev_99 更好排错，但不作为通过条件。
    assert first_error, f"第一次失败但没有错误信息：{answers[0]}"
    assert "ev_99" in first_error or (
        "引用" in first_error and ("证据" in first_error or "编号" in first_error)
    ), f"错误没说明是引用编号问题：{answers[0]}"
    assert answers[1]["ok"] is True, f"第二次应通过：{answers[1]}"
    assert GROUNDED_SOURCE in result.answer
    return "伪造引用被拒，重试后通过"


async def check_grounded_fail() -> str:
    """两次校验都失败：展示兜底文案，不展示未校验回答。"""
    result = await _run("grounded_fail")
    final = _final(result)
    assert final["answer_mode"] == "grounded", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "failed", f"status={final['status']}"
    assert final["attempts"] == 2, f"attempts={final['attempts']}"
    assert final["cited_ids"] == [], f"cited_ids={final['cited_ids']}"
    assert result.answer.strip(), "兜底 answer 为空"
    assert "缺 cited_ids" not in result.answer, "把坏 JSON 展示了"
    assert "这不是 JSON" not in result.answer, "把坏 JSON 展示了"
    answers = _events(result, "answer")
    assert len(answers) == 2 and all(item["ok"] is False for item in answers)
    return "两次校验失败后兜底，未展示坏回答"


async def check_insufficient() -> str:
    """证据不足：status=insufficient，正文可展示，不附依据。"""
    result = await _run("insufficient")
    final = _final(result)
    assert final["answer_mode"] == "grounded", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "insufficient", f"status={final['status']}"
    assert final["cited_ids"] == [], f"cited_ids={final['cited_ids']}"
    assert final["attempts"] == 1, f"attempts={final['attempts']}"
    assert "笔记里没有直接说明" in result.answer, f"answer={result.answer}"
    assert "依据：" not in result.answer, "insufficient 不该附依据"
    return "证据不足如实说明，无引用"


async def check_plain_weather() -> str:
    """只有行动工具：plain 回答，不发起回答调用。"""
    result = await _run("plain_weather")
    final = _final(result)
    assert final["answer_mode"] == "plain", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "not_applicable", f"status={final['status']}"
    assert final["attempts"] == 0, f"attempts={final['attempts']}"
    assert final["evidence_count"] == 0, f"evidence={final['evidence_count']}"
    assert "25" in result.answer and "晴" in result.answer, f"answer={result.answer}"
    assert "{" not in result.answer, "日常回答里不应出现 JSON"
    tools = _tool_events(result)
    assert any(item["tool"] == "get_weather" for item in tools), f"tools={tools}"
    assert not _events(result, "answer"), "plain 模式不该有 answer 事件"
    return "日常天气走 plain，无 JSON"


async def check_mixed() -> str:
    """知识 + 行动混合：只校验笔记引用，天气事实可转述。"""
    result = await _run("mixed")
    final = _final(result)
    assert final["answer_mode"] == "grounded", f"answer_mode={final['answer_mode']}"
    assert final["status"] == "answered", f"status={final['status']}"
    assert final["cited_ids"] == ["ev_1"], f"cited_ids={final['cited_ids']}"
    tools = _tool_events(result)
    assert len(tools) == 2, f"应各有一次天气与检索：{tools}"
    assert "25" in result.answer, f"answer={result.answer}"
    assert "python-notes.md" in result.answer, f"answer={result.answer}"
    return "混合问题：天气转述 + 笔记引用"


CASES = (
    ("grounded_ok", check_grounded_ok),
    ("grounded_bad_citation", check_grounded_bad_citation),
    ("grounded_fail", check_grounded_fail),
    ("insufficient", check_insufficient),
    ("plain_weather", check_plain_weather),
    ("mixed", check_mixed),
)


async def main() -> int:
    """逐个跑 6 个场景并打印结果；有失败返回 1，全过返回 0。"""
    failed = 0
    for name, check in CASES:
        try:
            detail = await check()
        except AssertionError as error:
            failed += 1
            print(f"FAIL  {name:<22} {error}")
        except Exception as error:  # noqa: BLE001
            failed += 1
            print(f"ERROR {name:<22} {type(error).__name__}: {error}")
        else:
            print(f"PASS  {name:<22} {detail}")
    total = len(CASES)
    print()
    print(f"{total - failed}/{total} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
