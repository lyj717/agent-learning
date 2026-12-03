"""Day73 练习：证据池、接地回答提示词、JSON 校验与渲染。

题面在 `weeks/week10_portfolio/demos/day73/day73_题目说明.md`。
你要实现四个函数；宿主（host.py）负责决定走 plain 还是 grounded、重试几次、
以及把结果写进 trace。这里不调用模型、不发请求，只做纯数据处理。

证据只来自知识工具 `search_notes` 的成功结果：每条命中是一段 JSON
（source / line / text），多个命中会拼在同一段文本里。read_note 返回整篇
原文、没有行号，因此不进证据池；这一点写在题目说明里，属于已知限制。
"""

import json
from typing import Any

from projects.personal_agent.agent_types import Evidence

STATUS_ANSWERED = "answered"
"""接地回答：有引用、正文可展示。"""

STATUS_INSUFFICIENT = "insufficient"
"""证据不足：正文可展示，但不带引用。"""


class AnswerValidationError(ValueError):
    """接地回答 JSON 不合法时抛出；消息里要写清哪一条规则没通过。"""


def collect_evidence(tool_events: list[dict[str, Any]]) -> list[Evidence]:
    """把成功的 search_notes 工具结果解析成证据池。

    参数：
        tool_events（list[dict]）：trace 里 event="tool" 的事件；每项至少有
            tool、ok、result 字段。result 是工具返回文本，搜索命中时里面是
            一个或多个 JSON 对象（source / line / text）。

    返回：
        list[Evidence]：按出现顺序编号 ev_1、ev_2……；同样的
        (source, line, text) 只保留一条。解析失败的片段跳过，不抛异常。
    """
    evidence: list[Evidence] = []
    seen = set()
    for event in tool_events:
        if event["tool"] == "search_notes" and event["ok"] is True:
            id = 1
            decoder = json.JSONDecoder()
            index = 0
            while True:
                start = event["result"].find("{", index)
                if start == -1:
                    break
                try:
                    result, end = decoder.raw_decode(event["result"], start)
                except json.JSONDecodeError:
                    index = start + 1
                    continue
                key = result["source"], result["line"], result["text"]
                if key not in seen:
                    evidence.append(
                        Evidence(
                            id=f"ev_{id}",
                            source=result["source"],
                            line=result["line"],
                            text=result["text"],
                        )
                    )
                    seen.add(key)
                    id += 1
                index = end
    return evidence


def build_answer_messages(
    question: str,
    evidence: list[Evidence],
    draft: str | None,
) -> list[dict[str, str]]:
    """组装「不带工具」的接地回答提示词。

    参数：
        question（str）：用户原问题。
        evidence（list[Evidence]）：非空证据池，编号会写进提示词。
        draft（str | None）：循环阶段模型写的草稿；可以为 None。

    返回：
        list[dict]：两条消息，第一条 role=system（回答规则和 JSON 格式），
        第二条 role=user（问题、草稿、编号资料）。
    """
    text = []
    for cited in evidence:
        text.append(f"[{cited.id}] {cited.source}:{cited.line} {cited.text}")
    content = "\n".join(text)
    messages = [
        {
            "role": "system",
            "content": "你是一位笔记检索小助手,不能使用工具，要求按照用户提供的证据和之前模型的草稿回答问题，"
            "输出json文本，要求恰有status，answer，cited_ids这三个键"
            "status必须为'answered'或'insufficient',answer说明证据能够回答问题，insufficient说明证据不足"
            "answer中是自然语言回答，要求按证据事实回答，status为'insufficient'就如实回答证据不足"
            "cited_ids是编号列表，里面是被引用的证据，status为'answer'时值为可以佐证答案的证据编号，status为'insufficient'时值必须为[]",
        },
        {"role": "user", "content": f"问题: {question} 草稿: {draft} 证据: {content}"},
    ]
    return messages


def validate_grounded_reply(
    reply_text: str, evidence: list[Evidence]
) -> dict[str, Any]:
    """校验回答阶段的 JSON，返回解析后的 payload；不合法抛异常。

    参数：
        reply_text（str）：模型这一轮返回的文本，期望是一个 JSON 对象。
        evidence（list[Evidence]）：当前证据池，用来检查引用编号范围。

    返回：
        dict：原样返回解析出的 payload，键为 status、answer、cited_ids。

    抛出：
        AnswerValidationError：不是 JSON 对象、status 非法、answer 为空、
            cited_ids 不是字符串列表、answered 时没有引用、insufficient
            时带了引用、引用编号不在证据池或重复。
    """
    try:
        payload = json.loads(reply_text)
    except json.JSONDecodeError:
        raise AnswerValidationError("不是 JSON 对象")
    if {"status", "answer", "cited_ids"} != set(payload.keys()):
        raise AnswerValidationError("键错误")
    status = payload["status"]
    answer = payload["answer"]
    cited_ids = payload["cited_ids"]
    if status != "answered" and status != "insufficient":
        raise AnswerValidationError("status 非法")
    if not answer:
        raise AnswerValidationError("answer 为空")
    if not isinstance(cited_ids, list):
        raise AnswerValidationError("cited_ids 不是字符串列表")
    else:
        for id in cited_ids:
            cited_ok = False
            if not isinstance(id, str):
                raise AnswerValidationError("cited_ids 不是字符串列表")
            for cited in evidence:
                if id == cited.id:
                    cited_ok = True
                    break
            if cited_ok is False:
                raise AnswerValidationError("引用编号不在证据池")
    if status == "answered" and cited_ids == []:
        raise AnswerValidationError("answered 时没有引用")
    if status == "insufficient" and cited_ids != []:
        raise AnswerValidationError("insufficient时带了引用")
    if len(cited_ids) != len(set(cited_ids)):
        raise AnswerValidationError("引用编号重复")
    return payload


def render_grounded_answer(payload: dict[str, Any], evidence: list[Evidence]) -> str:
    """把校验通过的 payload 渲染成用户看到的自然语言。

    参数：
        payload（dict）：validate_grounded_reply 的返回值。
        evidence（list[Evidence]）：当前证据池，按 id 查来源与行号。

    返回：
        str：answered 时是正文 + 「依据：」清单（每行 - 文件:行号）；
        insufficient 时只有正文，不附依据。
    """
    if payload["status"] == "answered":
        text = []
        by_id = {item.id: item for item in evidence}
        for cited_id in payload["cited_ids"]:
            item = by_id[cited_id]
            text.append(f"- {item.source}:{item.line}")
        content = "\n".join(text)
        return f"{payload['answer']}\n\n依据：\n{content}"
    else:
        return payload["answer"]
