"""脚本化假模型：Day72/73 用它代替真实模型，专门制造正常与失败两类回合。

假模型不联网、不看消息内容，只按脚本顺序返回 ModelReply；同一套
FakeModel 可以演「正常检索」「工具报错」「未知工具」「坏 JSON」「达到轮数」，
Day73 再加「接地回答成功 / 引用伪造后重试 / 两次校验都失败 / 证据不足 /
日常问答 / 混合问题」。接口保持 `.chat(messages, tools) -> ModelReply`。
"""

import json

from projects.personal_agent.agent_types import ModelReply, ToolCall

SCENARIOS = (
    "normal",
    "bad_args",
    "unknown_tool",
    "bad_json",
    "no_tool",
    "max_steps",
    "grounded_ok",
    "grounded_bad_citation",
    "grounded_fail",
    "insufficient",
    "plain_weather",
    "mixed",
)
"""CLI 的 --scenario 可选值；前 6 个是 Day72 的，后 6 个是 Day73 的。"""

DAY73_SCENARIOS = (
    "grounded_ok",
    "grounded_bad_citation",
    "grounded_fail",
    "insufficient",
    "plain_weather",
    "mixed",
)
"""Day73 检查器用的 6 个固定场景。"""


def _search_default_parameters() -> ModelReply:
    """返回「按关键词搜默认参数」的工具调用轮。"""
    return ModelReply(
        content=None,
        tool_calls=[
            ToolCall(
                id="call_search_1",
                name="search_notes",
                arguments={"keyword": "默认参数", "limit": 3},
            )
        ],
    )


def _search_functions() -> ModelReply:
    """返回「按关键词搜函数」的工具调用轮。"""
    return ModelReply(
        content=None,
        tool_calls=[
            ToolCall(
                id="call_search_2",
                name="search_notes",
                arguments={"keyword": "函数", "limit": 3},
            )
        ],
    )


def _grounded_answer(cited_ids: list[str]) -> ModelReply:
    """返回一条声称有引用的接地回答 JSON。"""
    payload = {
        "status": "answered",
        "answer": "可变对象不能直接当默认参数，应该在函数里创建。",
        "cited_ids": cited_ids,
    }
    return ModelReply(content=json.dumps(payload, ensure_ascii=False))


def scenario_script(name: str) -> list[ModelReply]:
    """按场景名返回一段脚本，供 FakeModel 逐轮消费。

    参数：
        name（str）：SCENARIOS 里的一个场景名。

    返回：
        list[ModelReply]：第 1 轮通常是一次工具调用，第 2 轮是最终回答；
        max_steps 场景只有一条重复调用、不给最终回答。

    抛出：
        ValueError：场景名不在 SCENARIOS 里。
    """
    if name == "normal":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_search_1",
                        name="search_notes",
                        arguments={"keyword": "默认参数", "limit": 3},
                    )
                ],
            ),
            ModelReply(
                content=(
                    "（假模型）已拿到检索结果；Day73 再让模型基于证据写带引用的回答。"
                )
            ),
        ]
    if name == "bad_args":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_read_1",
                        name="read_note",
                        arguments={"name": "missing.md"},
                    )
                ],
            ),
            ModelReply(content="（假模型）读笔记失败，这一轮不再重试。"),
        ]
    if name == "unknown_tool":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(id="call_unknown_1", name="delete_all", arguments={})
                ],
            ),
            ModelReply(content="（假模型）工具不存在，改用已有信息收尾。"),
        ]
    if name == "bad_json":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_bad_json_1",
                        name="search_notes",
                        arguments='{"keyword": "默认参数", ',
                    )
                ],
            ),
            ModelReply(content="（假模型）参数不是合法 JSON，这一轮跳过。"),
        ]
    if name == "no_tool":
        return [ModelReply(content="（假模型）这个问题不需要工具，直接回答。")]
    if name == "max_steps":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_loop_1",
                        name="search_notes",
                        arguments={"keyword": "默认参数", "limit": 1},
                    )
                ],
            )
        ]
    if name == "grounded_ok":
        return [
            _search_default_parameters(),
            ModelReply(
                content="（假模型草稿）默认参数如果用可变对象，会在多次调用间共享。"
            ),
            _grounded_answer(["ev_1"]),
        ]
    if name == "grounded_bad_citation":
        return [
            _search_default_parameters(),
            ModelReply(content="（假模型草稿）草稿里先写一句，再去回答阶段补引用。"),
            _grounded_answer(["ev_99"]),
            _grounded_answer(["ev_1"]),
        ]
    if name == "grounded_fail":
        return [
            _search_default_parameters(),
            ModelReply(content="（假模型草稿）这一次回答阶段两次都会输出坏格式。"),
            ModelReply(content='{"status": "answered", "answer": "缺 cited_ids"}'),
            ModelReply(content="这不是 JSON，第二次也故意写坏。"),
        ]
    if name == "insufficient":
        return [
            _search_functions(),
            ModelReply(content="（假模型草稿）先搜到了几个片段，但不确定能否回答。"),
            ModelReply(
                content=(
                    '{"status": "insufficient", '
                    '"answer": "笔记里没有直接说明这个问题，我不能编造。", '
                    '"cited_ids": []}'
                )
            ),
        ]
    if name == "plain_weather":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_weather_1",
                        name="get_weather",
                        arguments={"city": "上海"},
                    )
                ],
            ),
            ModelReply(content="上海今天 25℃，晴。"),
        ]
    if name == "mixed":
        return [
            ModelReply(
                content=None,
                tool_calls=[
                    ToolCall(
                        id="call_weather_2",
                        name="get_weather",
                        arguments={"city": "上海"},
                    ),
                    ToolCall(
                        id="call_search_3",
                        name="search_notes",
                        arguments={"keyword": "默认参数", "limit": 3},
                    ),
                ],
            ),
            ModelReply(
                content="（假模型草稿）上海今天 25℃，晴；笔记里也提到函数的写法。"
            ),
            ModelReply(
                content=(
                    '{"status": "answered", '
                    '"answer": "上海今天 25℃，晴。函数写法可以参考笔记里的片段。", '
                    '"cited_ids": ["ev_1"]}'
                )
            ),
        ]
    raise ValueError(f"未知场景：{name}")


class FakeModel:
    """按脚本逐轮返回的假模型，实现与真实模型相同的 chat 接口。

    参数：
        script（list[ModelReply]）：逐轮消费的回复脚本。
        repeat_last（bool，默认 False）：为 True 时反复返回最后一条，
            用来模拟「模型一直要调工具」，测试最大轮数截停。
    """

    def __init__(self, script: list[ModelReply], *, repeat_last: bool = False) -> None:
        self._script = list(script)
        self._repeat_last = repeat_last
        self.call_count = 0

    def chat(
        self, messages: list[dict[str, object]], tools: list[dict[str, object]]
    ) -> ModelReply:
        """返回下一轮回复。

        参数：
            messages（list[dict]）：宿主当前对话，假模型不读它，保留参数
                是为了和真实模型接口一致。
            tools（list[dict]）：宿主转好的工具表，假模型同样不读。

        返回：
            ModelReply：脚本里的下一条；脚本耗尽时给一句兜底最终回答。
        """
        self.call_count += 1
        if not self._script:
            return ModelReply(content="（假模型）脚本用完，直接收尾。")
        if self._repeat_last and len(self._script) == 1:
            return self._script[0]
        return self._script.pop(0)
