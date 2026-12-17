"""Day75 错误分析辅助：从基线/对照报告里列出「有答案但没命中」的题。

用法（仓库根目录）：
    python -m projects.notes_rag.misses --report projects/notes_rag/baselines/v2_fixed_all_k3.json --mode vector

输出：
- 每道 miss 的 id、题型、问题原文、首个相关片段在完整排名中的名次；
- 两类初步判断：名次为 None 表示候选里没有相关片段（先查切块/召回），
  名次 > k 表示相关片段被排到前 k 之外（先查排序/融合/去重）；
- 末尾统计 miss 数、两类各多少、无答案题中「返回了候选」的数量。

它只做机械分类，不替你判断「切块错 / 向量漂移 / 融合稀释」等语义原因；
那些判断和报告结论仍由学员完成。运行不加载模型、不联网。
"""

import argparse
import json
import sys
from pathlib import Path

from projects.notes_rag import questions, rag_core

REPO_ROOT = rag_core.REPO_ROOT


def load_report(path: Path) -> dict:
    """读取评测报告 JSON；路径不存在或不是对象时抛 ValueError。"""
    if not path.is_file():
        raise ValueError(f"报告不存在：{path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "modes" not in payload:
        raise ValueError(f"不是 notes_rag 评测报告：{path}")
    return payload


def load_case_index(report: dict) -> dict[str, dict]:
    """按报告里的题集路径加载题面，返回 id -> case 的字典。"""
    question_set = report.get("question_set")
    if not question_set:
        raise ValueError("报告缺少 question_set 字段")
    path = Path(question_set)
    if not path.is_absolute():
        path = REPO_ROOT / path
    return {case["id"]: case for case in questions.load_cases(path)}


def miss_rows(report: dict, mode: str, k: int) -> list[dict]:
    """返回该模式下有答案但没进前 k 的题目信息（按 id 排序）。"""
    if mode not in report["modes"]:
        raise ValueError(f"报告里没有 mode={mode}")
    payload = report["modes"][mode]
    cases = payload["cases"]
    index = load_case_index(report)
    rows: list[dict] = []
    for case_id, result in sorted(cases.items()):
        metrics = result["metrics"]
        if metrics["hit"] is None or metrics["hit"] == 1:
            continue
        case = index.get(case_id)
        if case is None:
            raise ValueError(f"题集里找不到 {case_id}")
        rank = result.get("first_relevant_rank")
        if rank is None:
            kind = "候选里没有相关片段（先查切块/召回）"
        else:
            kind = f"相关片段排在第 {rank}（前 k={k} 之外，先查排序/融合）"
        rows.append(
            {
                "id": case_id,
                "type": case["type"],
                "question": case["question"],
                "answerable": case["answerable"],
                "kind": kind,
                "first_relevant_rank": rank,
                "ranked_ids": result["ranked_ids"],
                "relevant_ids": result["relevant_ids"],
            }
        )
    return rows


def print_rows(rows: list[dict], k: int) -> None:
    """把 miss 明细打印成便于阅读的段落。"""
    for row in rows:
        print(f"[{row['id']}][{row['type']}] {row['question']}")
        print(f"  判断：{row['kind']}")
        print(f"  前 {k}：{row['ranked_ids']}")
        print(f"  相关：{row['relevant_ids']}")
        print()


def summarize(report: dict, mode: str) -> dict:
    """按 mode 汇总报告里的 hit 计数与无答案题返回候选数。"""
    summary = report["modes"][mode]["summary"]
    return {
        "answerable": summary["answerable_count"],
        "hit": round((summary["mean_hit"] or 0.0) * summary["answerable_count"]),
        "no_answer": summary["no_answer_count"],
        "no_answer_with_candidates": summary["no_answer_with_candidates"],
        "correct_refusal_rate": summary.get("correct_refusal_rate"),
    }


def main() -> int:
    """命令行入口：解析参数、打印 miss 明细与统计。"""
    parser = argparse.ArgumentParser(description="列出有答案但没命中的题")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--mode", choices=["vector", "keyword", "hybrid"], default="vector"
    )
    args = parser.parse_args()
    try:
        report = load_report(args.report)
        rows = miss_rows(report, args.mode, int(report["k"]))
    except ValueError as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1
    print(
        f"报告：{args.report}  mode={args.mode}  k={report['k']}  "
        f"题型集={report.get('question_set')}  split={report.get('split')}"
    )
    print()
    print_rows(rows, int(report["k"]))
    stats = summarize(report, args.mode)
    missed_ranked_low = sum(1 for row in rows if row["first_relevant_rank"])
    print("统计：")
    print(f"  有答案题：{stats['answerable']}  命中：{stats['hit']}")
    print(
        f"  miss：{len(rows)}  其中候选里没有={len(rows) - missed_ranked_low}  "
        f"名次低={missed_ranked_low}"
    )
    print(
        f"  无答案题：{stats['no_answer']}  "
        f"返回了候选：{stats['no_answer_with_candidates']}  "
        f"正确拒答率：{stats['correct_refusal_rate']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
