"""Day73 契约测试：证据解析、JSON 校验、渲染，以及一次 grounded 联调。

运行：
    .venv\\Scripts\\python.exe -m pytest -p no:cacheprovider --basetemp=.pytest_tmp tests\\test_personal_agent_answer.py
"""

import asyncio
import json

import pytest
from mcp import Client

from projects.mcp_server.server import mcp
from projects.personal_agent.agent_types import Evidence
from projects.personal_agent.answer import (
    AnswerValidationError,
    build_answer_messages,
    collect_evidence,
    render_grounded_answer,
    validate_grounded_reply,
)
from projects.personal_agent.fake_model import FakeModel, scenario_script
from projects.personal_agent.host import run_agent


def _hit(source: str, line: int, text: str) -> str:
    """造一段与 search_notes 返回一致的命中 JSON 文本。"""
    return json.dumps(
        {"source": source, "line": line, "text": text},
        ensure_ascii=False,
        indent=2,
    )


def _event(result_text: str, tool: str = "search_notes", ok: bool = True) -> dict:
    """造一条 trace tool 事件。"""
    return {
        "event": "tool",
        "tool": tool,
        "ok": ok,
        "result": result_text if ok else None,
    }


def test_collect_evidence_parses_and_dedupes():
    """两段命中 JSON、其中一条重复：编号连续，重复只留一条。"""
    text = (
        _hit("a.md", 1, "甲")
        + "\n"
        + _hit("a.md", 1, "甲")
        + "\n"
        + _hit("b.md", 2, "乙")
    )
    evidence = collect_evidence([_event(text)])
    assert [item.id for item in evidence] == ["ev_1", "ev_2"]
    assert evidence[1].source == "b.md"
    assert evidence[1].line == 2


def test_collect_evidence_skips_failed_and_read_note():
    """失败的 search_notes 与 read_note 都不进证据池。"""
    events = [
        _event("", ok=False),
        _event(_hit("a.md", 1, "甲"), tool="read_note"),
    ]
    assert collect_evidence(events) == []


def test_validate_accepts_answered_with_known_ids():
    """合法 JSON：status=answered，引用都在证据池里。"""
    evidence = [Evidence(id="ev_1", source="a.md", line=1, text="甲")]
    payload = validate_grounded_reply(
        '{"status": "answered", "answer": "甲", "cited_ids": ["ev_1"]}', evidence
    )
    assert payload["status"] == "answered"
    assert payload["cited_ids"] == ["ev_1"]


def test_validate_rejects_fabricated_citation():
    """伪造引用编号：必须抛校验错误。"""
    evidence = [Evidence(id="ev_1", source="a.md", line=1, text="甲")]
    with pytest.raises(AnswerValidationError):
        validate_grounded_reply(
            '{"status": "answered", "answer": "甲", "cited_ids": ["ev_9"]}',
            evidence,
        )


def test_validate_rejects_insufficient_with_citation():
    """insufficient 不该带引用。"""
    evidence = [Evidence(id="ev_1", source="a.md", line=1, text="甲")]
    with pytest.raises(AnswerValidationError):
        validate_grounded_reply(
            '{"status": "insufficient", "answer": "不知道", "cited_ids": ["ev_1"]}',
            evidence,
        )


def test_render_appends_source_line_and_skips_it_for_insufficient():
    """answered 渲染依据；insufficient 只给正文。"""
    evidence = [Evidence(id="ev_1", source="python-notes.md", line=113, text="甲")]
    answered = render_grounded_answer(
        {"status": "answered", "answer": "结论", "cited_ids": ["ev_1"]}, evidence
    )
    assert "结论" in answered
    assert "依据：" in answered
    assert "- python-notes.md:113" in answered
    insufficient = render_grounded_answer(
        {"status": "insufficient", "answer": "资料不足", "cited_ids": []}, evidence
    )
    assert "依据：" not in insufficient


def test_build_messages_puts_evidence_ids_in_prompt():
    """提示词里应能看到编号、来源和原文，方便模型引用。"""
    evidence = [Evidence(id="ev_1", source="a.md", line=1, text="甲")]
    messages = build_answer_messages("问题", evidence, "草稿")
    assert messages[0]["role"] == "system"
    assert "[ev_1] a.md:1" in messages[1]["content"]
    assert "草稿" in messages[1]["content"]


def test_grounded_run_exposes_mode_and_status():
    """联调：grounded_ok 跑完后 trace 应说明模式、状态和引用。"""
    model = FakeModel(scenario_script("grounded_ok"))

    async def go():
        return await run_agent(
            "我的笔记里函数默认参数有什么坑？",
            model,
            session_factory=lambda: Client(mcp),
        )

    result = asyncio.run(go())
    final = [event for event in result.trace if event["event"] == "final"][-1]
    assert final["answer_mode"] == "grounded"
    assert final["status"] == "answered"
    assert final["cited_ids"] == ["ev_1"]
    assert "python-notes.md:113" in result.answer
