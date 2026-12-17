"""Day74 旧基线复现与统一评测入口（AI 提供，不要求学员重写本文件）。

用途：
- 在固定语料快照、固定题集、固定 k 下跑三种检索模式：
  vector（仅向量）、keyword（BM25 关键词）、hybrid（向量 + 关键词 RRF 融合）；
- 用 Week06 已验收的指标函数算单题与整批指标，写成 JSON，供 Day74/75 对照；
- `--scope python` 只读 notes/python-notes.md，用来复现 Week06 的历史数字；
  `--scope all` 读 notes/ 下 4 份 Markdown，作为项目基线。

约定：
- 旧定长切块 = rag_core.chunk_documents(8 行, 重叠 2)；语义切块 = chunking.chunk_heading；
- 每题独立检索一次，三条路径使用同一批切块与同一份相关编号；
- 只跑 dev 题；holdout 题不检索、不写入报告，避免提前暴露。
- 本文件只做「跑与记录」，不解释结果；结论由学员在 Day75 写。
"""

import argparse
import hashlib
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from projects.notes_rag import evaluation, questions, rag_core
from projects.notes_rag.chunking import chunk_heading

REPO_ROOT = rag_core.REPO_ROOT
CORPUS_ALL = [
    "notes/python-notes.md",
    "notes/check_env逐行讲解.md",
    "notes/卡住了怎么办.md",
    "notes/流式块解剖.md",
]
COLLECTION = "notes"
DEFAULT_MODES = ["vector", "keyword", "hybrid"]


def corpus_paths(scope: str) -> list[str]:
    """按范围返回语料相对路径。

    scope（str）："python" 只返回 python-notes.md；"all" 返回 notes/ 下全部 4 份。
    返回值：list[str]，按固定顺序；非法 scope 抛 ValueError。
    """
    if scope == "python":
        return ["notes/python-notes.md"]
    if scope == "all":
        return list(CORPUS_ALL)
    raise ValueError(f"scope 只能是 python 或 all，收到 {scope!r}")


def snapshot_sha256(paths: list[str]) -> str:
    """计算语料快照的 SHA256（按给定顺序把文件字节拼接后哈希）。

    paths（list[str]）：相对仓库根的文件路径。
    返回值：str，64 位十六进制；用于确认两次运行读的是同一份原文。
    """
    digest = hashlib.sha256()
    for relative in paths:
        digest.update(relative.encode("utf-8"))
        digest.update((REPO_ROOT / relative).read_bytes())
    return digest.hexdigest()


def file_sha256(path: Path) -> str:
    """计算单个文件的 SHA256，返回 64 位十六进制字符串。"""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_chunks(corpus: list[str], chunk_mode: str) -> list[Any]:
    """读取语料并按指定方式切块。

    corpus（list[str]）：相对路径清单；chunk_mode（str）："fixed" 或 "heading"。
    返回值：list[Document]；fixed 用 8 行/重叠 2，heading 调学员的 chunk_heading。
    """
    documents = rag_core.load_sources(REPO_ROOT, corpus)
    if chunk_mode == "fixed":
        return rag_core.chunk_documents(documents, chunk_lines=8, overlap_lines=2)
    if chunk_mode == "heading":
        return chunk_heading(documents)
    raise ValueError(f"chunk_mode 只能是 fixed 或 heading，收到 {chunk_mode!r}")


def create_model() -> TextEmbedding:
    """加载本地固定的中文 embedding 模型；只读缓存，不联网下载。"""
    return TextEmbedding(
        model_name=rag_core.MODEL_NAME,
        cache_dir=str(rag_core.MODEL_CACHE),
        threads=2,
        cuda=False,
        local_files_only=True,
    )


def build_client(chunks: list[Any], model: TextEmbedding) -> QdrantClient:
    """把片段编码后写入内存 Qdrant 集合，返回已建好索引的客户端。

    chunks（list[Document]）：待建索引的片段，必须有 id 与行号 metadata。
    model（TextEmbedding）：与查询共用的模型。
    返回值：QdrantClient（":memory:"），调用方负责 close；空片段也建空集合。
    """
    client = QdrantClient(":memory:")
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(
            size=rag_core.VECTOR_SIZE, distance=Distance.COSINE
        ),
    )
    embedded = rag_core.vectorize_chunks(chunks, model)
    rag_core.store_chunks(client, COLLECTION, embedded)
    return client


def ranking_for(
    query: str,
    chunks: list[Any],
    client: QdrantClient,
    model: TextEmbedding,
    mode: str,
    k: int,
) -> list[str]:
    """对一个问题按指定模式返回前 k 个片段编号。

    query（str）：非空问题；chunks：全库片段；client：已建好的向量库；
    model：与库内向量一致的模型；mode：vector / keyword / hybrid；k：正整数。
    返回值：list[str]，按排名顺序，最多 k 条；空结果返回 []。
    """
    vector_ids: list[str] = []
    if mode in {"vector", "hybrid"}:
        query_vector = rag_core.vectorize_question(query, model)
        pairs = rag_core.retrieve_chunks(client, COLLECTION, query_vector, limit=k)
        vector_ids = [chunk.id for chunk, _score in pairs]
    if mode == "vector":
        return vector_ids
    keyword_ids = evaluation.rank_keywords(query, chunks, limit=k)
    if mode == "keyword":
        return keyword_ids
    if mode == "hybrid":
        return evaluation.fuse_rankings(vector_ids, keyword_ids, limit=k)
    raise ValueError(f"未知检索模式：{mode!r}")


def reciprocal_rank(ranked_ids: list[str], relevant_ids: set[str]) -> float | None:
    """返回第一个相关片段的倒数名次（MRR 的单题值）。

    ranked_ids（list[str]）：按排名排列的候选编号。
    relevant_ids（set[str]）：事先标好的相关编号；为空表示无答案题。
    返回值：float|None；无答案题返回 None；有答案但前 k 条没命中返回 0.0。
    """
    if not relevant_ids:
        return None
    for index, chunk_id in enumerate(ranked_ids, start=1):
        if chunk_id in relevant_ids:
            return 1.0 / index
    return 0.0


def first_relevant_rank(ranked_ids: list[str], relevant_ids: set[str]) -> int | None:
    """返回第一个相关片段在完整排名中的名次（1 起），用于区分「没检索到」与「名次低」。

    ranked_ids（list[str]）：本题完整候选排名（最多 k 条）。
    relevant_ids（set[str]）：相关编号；无答案题返回 None。
    返回值：int|None；相关片段不在排名里返回 None。
    """
    if not relevant_ids:
        return None
    for index, chunk_id in enumerate(ranked_ids, start=1):
        if chunk_id in relevant_ids:
            return index
    return None


def type_breakdown(
    cases: list[dict], per_mode_cases: dict[str, Any]
) -> dict[str, dict[str, int | float | None]]:
    """按题型汇总指标（有答案题平均；无答案题只报计数）。

    cases（list[dict]）：本题集；per_mode_cases：evaluate 里逐题结果，含 metrics 与 mrr。
    返回值：dict[type] -> {total, answerable, no_answer, mean_hit, mean_recall,
        mean_precision, mean_mrr}；某题型没有有答案题时四个均值为 None。
    """
    grouped: dict[str, list[dict]] = {}
    for case in cases:
        grouped.setdefault(case["type"], []).append(case)
    result: dict[str, dict[str, int | float | None]] = {}
    for type_name, type_cases in grouped.items():
        answerable = [
            case
            for case in type_cases
            if per_mode_cases[case["id"]]["metrics"]["hit"] is not None
        ]
        payload: dict[str, int | float | None] = {
            "total": len(type_cases),
            "answerable": len(answerable),
            "no_answer": len(type_cases) - len(answerable),
            "mean_hit": None,
            "mean_recall": None,
            "mean_precision": None,
            "mean_mrr": None,
        }
        if answerable:
            count = len(answerable)
            payload["mean_hit"] = (
                sum(per_mode_cases[case["id"]]["metrics"]["hit"] for case in answerable)
                / count
            )
            payload["mean_recall"] = (
                sum(
                    per_mode_cases[case["id"]]["metrics"]["recall"]
                    for case in answerable
                )
                / count
            )
            payload["mean_precision"] = (
                sum(
                    per_mode_cases[case["id"]]["metrics"]["precision"]
                    for case in answerable
                )
                / count
            )
            payload["mean_mrr"] = (
                sum(per_mode_cases[case["id"]]["mrr"] for case in answerable) / count
            )
        result[type_name] = payload
    return result


def evaluate(
    cases: list[dict],
    chunks: list[Any],
    client: QdrantClient,
    model: TextEmbedding,
    modes: list[str],
    k: int,
) -> dict[str, Any]:
    """逐题跑所有模式并汇总指标，返回可直接写 JSON 的字典。

    cases（list[dict]）：dev 题；chunks/client/model：建好的索引；
    modes：要跑的模式列表；k：正整数。
    返回值：dict，含 modes -> {mode: {"summary": ..., "cases": {...}}}；
        summary 是 evaluation.evaluate_queries 的汇总，cases 存每题排名与指标。
    """
    relevance = {
        case["id"]: evaluation.project_relevance(case["evidence"], chunks)
        for case in cases
    }
    rankings: dict[str, dict[str, list[str]]] = {mode: {} for mode in modes}
    per_mode_cases: dict[str, dict[str, Any]] = {mode: {} for mode in modes}
    latencies: dict[str, list[float]] = {mode: [] for mode in modes}
    for case in cases:
        for mode in modes:
            started = time.perf_counter()
            ranked_ids = ranking_for(case["question"], chunks, client, model, mode, k)
            latencies[mode].append(time.perf_counter() - started)
            rankings[mode][case["id"]] = ranked_ids
            metrics = evaluation.score_query(ranked_ids, relevance[case["id"]], k)
            per_mode_cases[mode][case["id"]] = {
                "ranked_ids": ranked_ids,
                "relevant_ids": sorted(relevance[case["id"]]),
                "metrics": metrics,
                "mrr": reciprocal_rank(ranked_ids, relevance[case["id"]]),
                "first_relevant_rank": first_relevant_rank(
                    ranked_ids, relevance[case["id"]]
                ),
            }
    result: dict[str, Any] = {}
    for mode in modes:
        samples = [
            {
                "ranked_ids": rankings[mode][case["id"]],
                "relevant_ids": relevance[case["id"]],
            }
            for case in cases
        ]
        answerable = [case for case in cases if relevance[case["id"]]]
        count = len(answerable)
        mrr_values = [per_mode_cases[mode][case["id"]]["mrr"] for case in answerable]
        no_answer = [case for case in cases if not relevance[case["id"]]]
        refused = [case for case in no_answer if not rankings[mode][case["id"]]]
        summary = evaluation.evaluate_queries(samples, k)
        summary["mean_mrr"] = sum(mrr_values) / count if count else None
        summary["correct_refusal_rate"] = (
            len(refused) / len(no_answer) if no_answer else None
        )
        result[mode] = {
            "summary": summary,
            "cases": per_mode_cases[mode],
            "by_type": type_breakdown(cases, per_mode_cases[mode]),
            "latency_seconds_total": sum(latencies[mode]),
            "latency_seconds_mean": (
                sum(latencies[mode]) / len(latencies[mode]) if latencies[mode] else None
            ),
        }
    return result


def run(
    scope: str,
    chunk_mode: str,
    modes: list[str],
    k: int,
    out_path: Path,
    *,
    questions_path: Path | None = None,
    split: str = "dev",
    allow_holdout: bool = False,
) -> dict[str, Any]:
    """完成一次完整评测并写成 JSON，返回报告字典。

    scope/chunk_mode/modes/k：见模块说明与 argparse。
    out_path（Path）：报告输出路径，父目录自动创建；已存在则覆盖。
    questions_path（Path|None）：题集路径，默认 v1；Day75 传 v2。
    split（str）："dev" 或 "holdout"；holdout 必须显式 allow_holdout=True。
    allow_holdout（bool）：防止误跑留出集；只允许在最后复核时打开。
    """
    if split not in {"dev", "holdout"}:
        raise ValueError(f"split 只能是 dev 或 holdout，收到 {split!r}")
    if split == "holdout" and not allow_holdout:
        raise ValueError("holdout 只能在最后复核时跑，需显式传 allow_holdout=True")
    started = time.perf_counter()
    paths = corpus_paths(scope)
    chunks = build_chunks(paths, chunk_mode)
    qpath = questions_path or (REPO_ROOT / "projects/notes_rag/data/questions_v1.json")
    if not qpath.is_absolute():
        qpath = REPO_ROOT / qpath
    all_cases = questions.load_cases(qpath)
    cases = questions.split_cases(all_cases, split)
    if not cases:
        raise ValueError(f"题集 {qpath} 在 split={split} 下没有题目")
    question_set = (
        str(qpath.relative_to(REPO_ROOT))
        if qpath.is_relative_to(REPO_ROOT)
        else str(qpath)
    )
    model = create_model()
    client = build_client(chunks, model)
    index_seconds = time.perf_counter() - started
    try:
        eval_started = time.perf_counter()
        modes_result = evaluate(cases, chunks, client, model, modes, k)
        eval_seconds = time.perf_counter() - eval_started
    finally:
        client.close()
    report = {
        "schema_version": 2,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scope": scope,
        "corpus_paths": paths,
        "corpus_snapshot_sha256": snapshot_sha256(paths),
        "question_set": question_set,
        "question_set_sha256": file_sha256(qpath),
        "split": split,
        "chunk_mode": chunk_mode,
        "chunk_params": {"chunk_lines": 8, "overlap_lines": 2}
        if chunk_mode == "fixed"
        else {"max_lines": 40},
        "chunk_count": len(chunks),
        "k": k,
        "case_count": len(cases),
        "index_seconds": round(index_seconds, 3),
        "eval_seconds": round(eval_seconds, 3),
        "total_seconds": round(time.perf_counter() - started, 3),
        "modes": modes_result,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def print_summary(report: dict[str, Any]) -> None:
    """把报告的关键数字打印到控制台，便于和 Week06 旧数字对照。"""
    print(
        f"[配置] scope={report['scope']} "
        f"chunk_mode={report['chunk_mode']} 块数={report['chunk_count']} "
        f"k={report['k']} 题数={report['case_count']}"
    )
    for mode, payload in report["modes"].items():
        summary = payload["summary"]
        print(
            f"[{mode}] mean_hit={summary['mean_hit']} "
            f"mean_recall={summary['mean_recall']} "
            f"mean_precision={summary['mean_precision']} "
            f"mean_mrr={summary.get('mean_mrr')} "
            f"有答案={summary['answerable_count']} "
            f"无答案={summary['no_answer_count']} "
            f"无答案有候选={summary['no_answer_with_candidates']} "
            f"正确拒答率={summary.get('correct_refusal_rate')}"
        )
        for type_name, type_payload in payload["by_type"].items():
            print(
                f"  [{type_name}] 有答案={type_payload['answerable']} "
                f"无答案={type_payload['no_answer']} "
                f"hit={type_payload['mean_hit']} "
                f"recall={type_payload['mean_recall']} "
                f"mrr={type_payload['mean_mrr']}"
            )


def main() -> int:
    """命令行入口：解析参数、跑评测、写 JSON、打印摘要。"""
    parser = argparse.ArgumentParser(description="notes_rag 基线/对照评测")
    parser.add_argument("--scope", choices=["python", "all"], default="python")
    parser.add_argument("--chunk-mode", choices=["fixed", "heading"], default="fixed")
    parser.add_argument(
        "--modes",
        default=",".join(DEFAULT_MODES),
        help="逗号分隔：vector,keyword,hybrid",
    )
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument(
        "--questions",
        type=Path,
        default=None,
        help="题集路径；默认 v1；Day75 传 projects/notes_rag/data/questions_v2.json",
    )
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument(
        "--allow-holdout",
        action="store_true",
        help="只有最后复核留出集时才加；防止误跑未冻结的留出题",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="报告路径；默认 projects/notes_rag/baselines/baseline_<chunk>_<scope>.json",
    )
    args = parser.parse_args()
    modes = [mode.strip() for mode in args.modes.split(",") if mode.strip()]
    for mode in modes:
        if mode not in DEFAULT_MODES:
            parser.error(f"未知模式：{mode}")
    if args.k < 1:
        parser.error("--k 必须是正整数")
    if args.split == "holdout" and not args.allow_holdout:
        parser.error("跑 holdout 需同时加 --allow-holdout（最后复核才允许）")
    out_path = args.out
    if out_path is None:
        out_path = (
            REPO_ROOT
            / "projects/notes_rag/baselines"
            / f"baseline_{args.chunk_mode}_{args.scope}.json"
        )
    report = run(
        args.scope,
        args.chunk_mode,
        modes,
        args.k,
        out_path,
        questions_path=args.questions,
        split=args.split,
        allow_holdout=args.allow_holdout,
    )
    print_summary(report)
    print(f"[写出] {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
