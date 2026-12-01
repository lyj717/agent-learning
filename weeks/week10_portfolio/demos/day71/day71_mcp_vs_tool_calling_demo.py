"""Day71 演示：一个工具该放进 MCP，还是留在宿主里用 tool calling？

这份演示只回答一个问题。它不连真实模型、不启动真实 MCP 子进程：
- 用脚本化的「假模型 / 假 MCP 传输」把两条执行路径的**线缆**打印出来；
- 把 6 个候选工具逐个过一遍 5 条判断，给出放置结论与代价；
- 最后给出在当前项目里落地时，两边的代码分别长什么样。

运行：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day71\\day71_mcp_vs_tool_calling_demo.py
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

# ---------------------------------------------------------------------------
# 第 1 部分：模型看到的工具表
#
# 不管是本地函数还是 MCP 工具，最后都要转成同一种 OpenAI tools 格式。
# 模型只认 name / description / parameters，它不知道也不关心谁执行。
# ---------------------------------------------------------------------------

LOCAL_TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "计算只含 + - * / 和括号的算式",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查城市天气快照，支持杭州/上海/北京",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    },
]

# 这些是 MCP server 端 list_tools 返回的工具，形状由 server 决定；
# 宿主拿到后再转成上面的 OpenAI 格式。
MCP_TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "search_notes",
        "description": "在笔记里按关键词检索，返回来源文件、行号与正文",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_note",
        "description": "读取一份笔记的完整正文，按行返回",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
]


def to_openai_tool(mcp_tool: dict[str, Any]) -> dict[str, Any]:
    """把 MCP 的 tool 描述转成 OpenAI tools 格式。

    参数：
        mcp_tool: MCP server 的 list_tools 返回的一项，含 name/description/inputSchema。
    返回：
        可直接放进请求 tools 字段的 dict。-ttgttgg
    """
    return {
        "type": "function",
        "function": {
            "name": mcp_tool["name"],
            "description": mcp_tool["description"],
            "parameters": mcp_tool["inputSchema"],
        },
    }


# ---------------------------------------------------------------------------
# 第 2 部分：两条执行路径
#
# 本地：函数就在宿主进程里，模型点单后宿主直接调用。
# MCP：宿主把 tool_call 序列化成 JSON-RPC，发给另一个进程；对方执行后
#      再把结果序列化回来。本演示用同进程的「假 server」模拟这一步，
#      但把两条消息的字节数如实打出来；真实时还多一次子进程 IPC。
# ---------------------------------------------------------------------------


def local_calculator(expression: str) -> float:
    """本地工具：只认数字、括号和四则运算的算式求值。"""
    import ast
    import operator

    binary_ops = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
    }

    def eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in binary_ops:
            return binary_ops[type(node.op)](
                eval_node(node.left), eval_node(node.right)
            )
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -eval_node(node.operand)
        raise ValueError(f"算式里出现了不支持的东西：{ast.dump(node)}")

    tree = ast.parse(expression, mode="eval")
    return eval_node(tree.body)


class FakeMcpServer:
    """模拟 MCP server：只实现本演示用到的 list_tools 与 call_tool。

    参数：
        tools: 工具名 -> 可调用对象；调用参数是关键字参数。
    """

    def __init__(self, tools: dict[str, Callable[..., Any]]) -> None:
        self._tools = tools
        self.call_count = 0

    def handle(self, payload: dict[str, Any]) -> dict[str, Any]:
        """处理一条 JSON-RPC 请求，返回响应 dict（模拟真实 server 的边界）。"""
        self.call_count += 1
        method = payload.get("method")
        params = payload.get("params", {})
        if method == "tools/call":
            name = params["name"]
            if name not in self._tools:
                return {"error": {"code": -32602, "message": f"未知工具：{name}"}}
            try:
                result = self._tools[name](**params.get("arguments", {}))
            except Exception as exc:  # noqa: BLE001 - 演示：错误也要能跨进程回传
                return {
                    "result": {
                        "content": [{"type": "text", "text": str(exc)}],
                        "isError": True,
                    }
                }
            return {
                "result": {
                    "content": [{"type": "text", "text": str(result)}],
                    "isError": False,
                }
            }
        return {"error": {"code": -32601, "message": f"未知方法：{method}"}}


class FakeMcpClient:
    """模拟宿主侧的 MCP client：序列化 → 传输 → 反序列化。

    参数：
        server: 假 server；真实时这里是子进程的 stdin/stdout。
    """

    def __init__(self, server: FakeMcpServer) -> None:
        self._server = server
        self.bytes_on_wire = 0

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """走一遍真实的「请求 → 传输 → 响应」流程，并累计线上字节数。"""
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        raw_request = json.dumps(request, ensure_ascii=False).encode("utf-8")
        response = self._server.handle(json.loads(raw_request))
        raw_response = json.dumps(response, ensure_ascii=False).encode("utf-8")
        self.bytes_on_wire += len(raw_request) + len(raw_response)
        return response


def bench_us(fn: Callable[[], Any], repeats: int = 20000) -> float:
    """重复调用 fn，返回单次平均耗时（微秒）。用于对比本地调用与协议开销。"""
    start = time.perf_counter()
    for _ in range(repeats):
        fn()
    return (time.perf_counter() - start) / repeats * 1_000_000


# ---------------------------------------------------------------------------
# 第 3 部分：判断一个工具放哪里
#
# 5 个问题，全部答「否」→ 留本地；任一答「是」→ 再考虑 MCP，
# 但仍要算代价，不是自动搬。
# ---------------------------------------------------------------------------

DECISION_QUESTIONS = [
    "工具要访问的资源不在宿主机器上？",
    "要被多个宿主/客户端复用？",
    "需要独立部署、扩容或换语言实现？",
    "需要独立权限、密钥、限流或审计？",
    "工具崩溃需要和宿主隔离？",
]

TOOL_DECISIONS: list[dict[str, Any]] = [
    {
        "name": "calculator",
        "answers": [False, False, False, False, False],
        "placement": "本地",
        "reason": "纯函数、无状态、毫秒级；进 MCP 只会多两次序列化和一次进程往返",
    },
    {
        "name": "get_weather",
        "answers": [False, False, False, False, False],
        "placement": "本地（本周）",
        "reason": "查到的是仓库里的模拟快照，没有外部服务；若将来接真实 API 且多客户端共用密钥，再考虑 MCP",
    },
    {
        "name": "query_orders",
        "answers": [False, False, False, False, False],
        "placement": "本地（本周）",
        "reason": "读的是本地 SQLite 种子；若订单库独立部署、多客户端共享，则 MCP/HTTP 更合适",
    },
    {
        "name": "search_notes",
        "answers": [True, True, True, True, True],
        "placement": "MCP",
        "reason": "已是独立检索服务，要被多个宿主调用，检索逻辑可单独升级/评测；进程隔离让 server 挂了不拖垮宿主",
    },
    {
        "name": "read_note",
        "answers": [True, True, True, True, True],
        "placement": "MCP",
        "reason": "和 search_notes 同一数据源、同一权限边界，放同一服务里，不拆成两套",
    },
    {
        "name": "web_search（将来）",
        "answers": [True, True, True, True, False],
        "placement": "MCP 或独立服务",
        "reason": "网络、密钥、限流都在外部；但要单独评估延迟与成本，不是「有外部依赖就必须 MCP」",
    },
]


# ---------------------------------------------------------------------------
# 主程序：按「这是什么 → 为什么 → 场景 → 代码 → 注意」讲
# ---------------------------------------------------------------------------


def main() -> None:
    """跑完整个演示并打印解释。"""
    print("=" * 78)
    print("Day71 演示：什么工具进 MCP，什么工具留在宿主里用 tool calling")
    print("=" * 78)
    print(
        """
本周目标：把 Week02～09 的零件接成「能聊天、也能查笔记」的个人助理，
外加一个独立的 RAG 项目。这份演示只解决其中一个设计决定：
一个工具，应该留在宿主里直接调用，还是包成 MCP 服务？

学完你应该能：
1. 说出模型看到的 tools 列表里，本地工具和 MCP 工具长得一模一样；
2. 说出两者的真正差别是「谁执行、跨不跨进程」，不是模型能力；
3. 用 5 个问题给任意一个工具做放置判断，并说出代价。
"""
    )

    # ---------- 第 1 部分 ----------
    print("-" * 78)
    print("第 1 部分：模型看到的工具表——两条路最后汇成同一张表")
    print("-" * 78)
    merged = LOCAL_TOOL_SPECS + [to_openai_tool(t) for t in MCP_TOOL_SPECS]
    print("宿主发给模型的 tools（合并后）：")
    for spec in merged:
        fn = spec["function"]
        source = "本地" if spec in LOCAL_TOOL_SPECS else "MCP"
        print(f"  - {fn['name']:<14} 来源={source:<4} 说明={fn['description']}")
    print(
        """
模型只看到 name / description / parameters，它不知道哪个函数在本机、
哪个在另一个进程。两种工具在**调用协议**上是同一种东西：
模型返回 tool_calls，宿主负责执行并回填 tool 消息。
"""
    )
    sample_call = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city": "上海"}'},
            }
        ],
    }
    print("模型可能返回的一条 tool_call（本地/MCP 同形状）：")
    print(json.dumps(sample_call, ensure_ascii=False, indent=2))

    # ---------- 第 2 部分 ----------
    print("-" * 78)
    print("第 2 部分：执行位置的差别——本地函数 vs MCP 的两条线上消息")
    print("-" * 78)
    local_us = bench_us(lambda: local_calculator("(128 + 72) * 3"))
    print(
        f"本地调用 calculator('(128 + 72) * 3')：结果 600，平均 {local_us:.2f} 微秒，0 字节序列化"
    )
    print("  调用栈就在宿主进程里；函数抛异常，宿主直接看到堆栈。\n")

    server = FakeMcpServer(
        {
            "search_notes": lambda query: (
                "[{'source': 'notes/流式块解剖.md', 'start_line': 26, "
                "'end_line': 31, 'text': 'delta.content 是增量文本'}]"
                if query
                else "[]"
            )
        }
    )
    client = FakeMcpClient(server)
    mcp_us = bench_us(
        lambda: client.call_tool("search_notes", {"query": "流式块"}), repeats=5000
    )
    bytes_before = client.bytes_on_wire
    response = client.call_tool("search_notes", {"query": "流式块"})
    per_call_bytes = client.bytes_on_wire - bytes_before
    print("MCP 调用 client.call_tool('search_notes', {'query': '流式块'})：")
    request_preview = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "search_notes", "arguments": {"query": "流式块"}},
    }
    print("  线上消息 1（宿主 → server）：")
    print("   " + json.dumps(request_preview, ensure_ascii=False))
    print("  线上消息 2（server → 宿主）：")
    print("   " + json.dumps(response, ensure_ascii=False)[:120] + " ...")
    print(
        f"\n  本演示模拟开销：平均 {mcp_us:.2f} 微秒、本次线上 {per_call_bytes} 字节；"
        "真实运行时还要加上子进程 IPC 与 stdio 缓冲。"
    )
    print(
        """
注意：这里不是比「谁快」——跨进程慢是正常的。要问的是：
这次跨进程换来了什么？如果只是执行一个无状态的纯函数，换来的只有成本。
"""
    )

    # ---------- 第 3 部分 ----------
    print("-" * 78)
    print("第 3 部分：用 5 个问题给工具做放置判断")
    print("-" * 78)
    print("5 个问题（全部答「否」→ 留本地；任一答「是」→ 再考虑 MCP，但要算代价）：")
    for index, question in enumerate(DECISION_QUESTIONS, start=1):
        print(f"  Q{index}. {question}")
    print()
    for index, item in enumerate(TOOL_DECISIONS, start=1):
        flags = " ".join("是" if answer else "否" for answer in item["answers"])
        print(f"[{index}] {item['name']}")
        print(f"    Q1～Q5 回答：{flags}")
        print(f"    放置：{item['placement']}")
        print(f"    理由：{item['reason']}")
        print()

    # ---------- 第 4 部分 ----------
    print("-" * 78)
    print("第 4 部分：什么时候把一个本地工具「升级」成 MCP")
    print("-" * 78)
    print(
        """
触发条件（出现任意一条就可以考虑搬，不是必须搬）：
  1. 第二个宿主或客户端也要用这个工具；
  2. 工具需要独立部署、扩容，或换成别的语言写；
  3. 需要集中管理密钥、限流、审计或权限；
  4. 工具要访问的资源不在宿主机器上；
  5. 工具崩溃不能拖垮宿主，需要进程隔离。

反向触发条件（出现就优先留本地）：
  - 只有一个宿主在用；
  - 调用频率高、延迟敏感；
  - 纯函数、无状态、无外部依赖。

反例：把 calculator 放进 MCP 后，模型不会更聪明，只是每次算数多两条 JSON
消息和一次进程往返；server 崩了，连 1+1 都算不了。
反例：把 search_notes 留在宿主里，别的宿主就用不上，检索逻辑也没法单独升级和评测。
"""
    )

    # ---------- 第 5 部分 ----------
    print("-" * 78)
    print("第 5 部分：本周项目里怎么落地（示意，不是完整实现）")
    print("-" * 78)
    print(
        """
# projects/personal_agent/tools.py —— 行动工具留在本地
ACTION_TOOLS = [get_weather_spec, query_orders_spec, calculator_spec]
ACTION_DISPATCH = {
    "get_weather": get_weather,
    "query_orders": query_orders,
    "calculator": calculator,
}

# 宿主启动时 —— 知识工具从 MCP server 取
mcp_tools = await client.list_tools()
TOOLS = ACTION_TOOLS + [to_openai_tool(t) for t in mcp_tools.tools]
MCP_NAMES = {t.name for t in mcp_tools.tools}

# 循环里执行 tool_call
if name in ACTION_DISPATCH:
    result = ACTION_DISPATCH[name](**arguments)          # 本地函数调用
elif name in MCP_NAMES:
    result = await client.call_tool(name, arguments)     # 跨进程
else:
    result = f"未知工具：{name}"                          # 当观察回填，别崩溃

# 结果去处不同：知识工具进证据池；行动工具只回填，不要求引用。
"""
    )
    print("这份 Day71 决策演示到此结束。下一步：用 5 个问题检查你的工具表。")


if __name__ == "__main__":
    main()
