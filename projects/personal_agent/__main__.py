"""Day72 CLI：用假模型跑一次最小 agent，并把 trace 写成 JSON。

用法（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 -m projects.personal_agent --fake
    .venv\\Scripts\\python.exe -B -X utf8 -m projects.personal_agent --fake --scenario bad_args

默认问题会走 normal 场景：假模型先搜「默认参数」，拿到结果后再收尾。
输出目录默认 weeks/week10_portfolio/demos/day72/outputs/，已被 gitignore。
"""

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from projects.personal_agent.agent_types import AgentResult
from projects.personal_agent.fake_model import SCENARIOS, FakeModel, scenario_script
from projects.personal_agent.host import run_agent
from projects.personal_agent.tools import REPO_ROOT

DAY72 = REPO_ROOT / "weeks/week10_portfolio/demos/day72"
DEFAULT_QUESTION = "我的笔记里函数默认参数有什么坑？"


def _print_run(result: AgentResult, scenario: str, question: str) -> None:
    """打印一次运行的轨迹摘要；参数是 AgentResult、场景名与问题。"""
    trace = result.trace
    print("== 运行 ==")
    print(f"问题：{question}")
    print(f"场景：{scenario}")
    print()
    print("== 轨迹 ==")
    for event in trace:
        kind = event.get("event")
        if kind == "request":
            print(f"[request] 可用工具：{'、'.join(event.get('tools', []))}")
        elif kind == "tool":
            mark = "成功" if event.get("ok") else "失败"
            preview = str(event.get("result") or event.get("error") or "")[:80]
            print(
                f"[tool] 第 {event.get('step')} 轮 "
                f"{event.get('tool')} {mark}：{preview}"
            )
        elif kind == "final":
            print(f"[final] stop_reason={event.get('stop_reason')}")
        else:
            print(f"[{kind}] {event}")
    print()
    print("== 最终 ==")
    print(f"answer：{result.answer}")
    print(f"stop_reason：{result.stop_reason}")
    print(f"消息条数：{len(result.messages)}；usage：{result.usage}")


async def _run(args: argparse.Namespace) -> None:
    """按参数建假模型、跑宿主、保存 trace。"""
    model = FakeModel(scenario_script(args.scenario), repeat_last=False)
    session_factory = None
    if args.in_process:
        # 诊断模式：不启动子进程，直接连进程内的 MCP server。
        from mcp import Client

        from projects.mcp_server.server import mcp

        session_factory = lambda: Client(mcp)
    result = await run_agent(
        args.question,
        model,
        session_factory=session_factory,
        notes_root=Path(args.notes_root) if args.notes_root else None,
        max_steps=args.max_steps,
    )
    _print_run(result, args.scenario, args.question)

    output_dir = Path(args.output_dir) if args.output_dir else DAY72 / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S_%f")
    path = output_dir / f"fake_{args.scenario}_{stamp}.json"
    payload = {
        "mode": "fake",
        "scenario": args.scenario,
        "question": args.question,
        "finished_at": datetime.now().astimezone().isoformat(),
        "answer": result.answer,
        "stop_reason": result.stop_reason,
        "trace": result.trace,
        "messages": result.messages,
        "usage": result.usage,
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print()
    print(f"trace 已保存：{path}")


def main() -> None:
    """解析参数并运行；--fake 是 Day72 唯一的模型模式。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fake",
        action="store_true",
        help="用脚本化假模型跑（Day72 只支持这一种）",
    )
    parser.add_argument(
        "--scenario",
        choices=SCENARIOS,
        default="normal",
        help="假模型场景：正常 / 工具失败 / 未知工具 / 坏 JSON / 不用工具 / 达到轮数",
    )
    parser.add_argument("--question", default=DEFAULT_QUESTION, help="用户问题")
    parser.add_argument(
        "--notes-root",
        default=None,
        help="语料根目录；默认仓库 notes/",
    )
    parser.add_argument("--max-steps", type=int, default=4, help="最多几轮模型调用")
    parser.add_argument(
        "--in-process",
        action="store_true",
        help="诊断用：进程内直连 MCP server，不启动子进程；学员终端用默认 stdio",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="trace 输出目录；默认 demos/day72/outputs/",
    )
    args = parser.parse_args()
    if not args.fake:
        parser.error("Day72 只支持 --fake；真实模型 Day73 再接")
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
