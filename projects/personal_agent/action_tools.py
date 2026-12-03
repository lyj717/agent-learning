"""行动工具：本地纯函数，加上给模型看的 OpenAI 工具说明。

Day73 起宿主把两类工具合成一张表：
- 知识工具：MCP server 的 search_notes / read_note，取资料原文，进证据池；
- 行动工具：本文件的 get_weather / query_orders / calculator，只回填观察，
  不要求引用。

说明数据是模拟的：天气是固定快照，订单来自 Week02 种子的 SQLite，
计算器只放行四则运算。执行失败（城市不支持、缺参数等）抛 ValueError，
由宿主记成一次失败的工具调用，不抛给用户。

工具说明（JSON Schema）与函数分开写：模型只能看到说明里的 name、description
和 parameters；宿主收到同名调用后再用 execute_action 执行。
"""

import json
from typing import Any

from weeks.week02_tools.demos.shared.tools import (
    calculator,
    get_weather,
    query_orders,
)

ACTION_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询城市的模拟天气快照，返回温度与天气状况。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "城市名，目前支持 杭州、上海、北京",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_orders",
            "description": "查询某个城市已支付订单的笔数与总金额（本地模拟库）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "城市名，例如 上海",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "计算只含 + - * / 和括号的算式，返回数字结果。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "算式，例如 (1 + 2) * 3",
                    }
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
]

ACTION_NAMES = [tool["function"]["name"] for tool in ACTION_TOOLS]
"""行动工具名列表，宿主用它判断一次调用该走本地还是走 MCP。"""


def execute_action(name: str, arguments: dict[str, Any]) -> str:
    """执行一次行动工具，返回给模型看的文本。

    参数：
        name（str）：ACTION_NAMES 里的工具名。
        arguments（dict[str, Any]）：模型给的参数字典，必须含该工具必填字段。

    返回：
        str：JSON 字符串。get_weather / query_orders 返回结果字典；
        calculator 返回 {"expression": ..., "result": ...}。

    抛出：
        ValueError：工具名不在 ACTION_NAMES、缺必填参数、城市不支持、
            算式不合法等；宿主应把它记成失败的工具调用，不中断循环。
    """
    if name == "get_weather":
        return _dump(get_weather(_require_str(arguments, "city")))
    if name == "query_orders":
        return _dump(query_orders(_require_str(arguments, "city")))
    if name == "calculator":
        expression = _require_str(arguments, "expression")
        return _dump({"expression": expression, "result": calculator(expression)})
    raise ValueError(f"不是行动工具：{name}")


def _require_str(arguments: dict[str, Any], key: str) -> str:
    """取必填字符串参数；缺参数或类型不对时抛 ValueError。"""
    value = arguments.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"缺少参数 {key}，或它不是非空字符串")
    return value


def _dump(value: Any) -> str:
    """把行动工具的结果转成模型可读的 JSON 文本。"""
    return json.dumps(value, ensure_ascii=False)
