"""宿主与假模型之间的数据结构契约。

这些 dataclass 由 AI 提供，学员不用改；Day72 写 host.py 里的循环，
Day73 在 answer.py 里用 Evidence 表示证据池的一条资料。
字段含义都写在 docstring 里，写循环时照这里回填即可。
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Evidence:
    """一条可引用的资料证据，来自知识工具的命中结果。

    参数：
        id（str）：证据编号，形如 ev_1；给模型引用、校验引用范围时用。
        source（str）：来源文件，例如 python-notes.md。
        line（int）：命中片段在来源文件里的起始行号（1 起）。
        text（str）：片段原文，回答阶段会原样放进提示词。
    """

    id: str
    source: str
    line: int
    text: str


@dataclass
class ToolCall:
    """模型请求的一次工具调用。

    参数：
        id（str）：调用编号，回填 tool 消息时要用它和 assistant 消息对应。
        name（str）：工具名，必须来自 tools/list。
        arguments（dict[str, Any] | str）：参数字典。正常情况是 dict；
            假模型可能故意给一段坏 JSON 字符串，模拟模型输出不合法参数，
            宿主需要自己判断并兜底。
    """

    id: str
    name: str
    arguments: dict[str, Any] | str


@dataclass
class ModelReply:
    """模型一轮回复的归一化结果。

    参数：
        content（str | None）：最终回答文本；要调工具时通常为 None。
        tool_calls（list[ToolCall]）：本轮要执行的工具调用；空列表表示
            模型已经给出最终回答。
        usage（dict[str, int]）：token 统计，键固定为 prompt_tokens 和
            completion_tokens；假模型恒为 0。
        reasoning（str）：thinking 模型的思考内容。假模型为空串；回填
            assistant 消息时如果非空，要带上 reasoning_content 字段。
    """

    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict[str, int] = field(
        default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0}
    )
    reasoning: str = ""


@dataclass
class AgentResult:
    """一次 run_agent 的结果，CLI、检查器和测试都读它。

    参数：
        answer（str）：最终回答文本；达到最大轮数时是兜底说明，不能为空。
        stop_reason（str）：停止原因，只能是 "answer" 或 "max_steps"。
            answer 表示模型自己收尾，max_steps 表示轮数用完被宿主截停。
        messages（list[dict[str, Any]]）：完整对话消息，含 system、user、
            assistant（带 tool_calls）和 tool 消息，方便事后核查。
        trace（list[dict[str, Any]]）：轨迹事件列表，至少含 event 为
            "request"、"tool"、"final" 的条目，字段见题目说明。
        usage（dict[str, int]）：整次运行累计的 token，键同 ModelReply。
    """

    answer: str
    stop_reason: str
    messages: list[dict[str, Any]]
    trace: list[dict[str, Any]]
    usage: dict[str, int]
