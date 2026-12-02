"""脚本化假模型：Day72 用它代替真实模型，专门制造正常与失败两类回合。

假模型不联网、不看消息内容，只按脚本顺序返回 ModelReply；同一套
FakeModel 可以演「正常检索」「工具报错」「未知工具」「坏 JSON」「达到轮数」。
真实模型 Day73 再接，接口保持 `.chat(messages, tools) -> ModelReply`。
"""

from projects.personal_agent.agent_types import ModelReply, ToolCall

SCENARIOS = (
    "normal",
    "bad_args",
    "unknown_tool",
    "bad_json",
    "no_tool",
    "max_steps",
)
"""CLI 的 --scenario 可选值。"""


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
