"""Day74 检查器：题集、旧基线、语义切块三段验收。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 -m projects.notes_rag.check_day74

三段各自独立：任一段失败只影响自己，最后打印 通过 n/3。
本文件只做检查，不替学员实现 chunk_heading、不扩题、不跑新基线。
"""

import json
import re
from pathlib import Path

from langchain_core.documents import Document

from projects.notes_rag import questions, rag_core
from projects.notes_rag.chunking import chunk_heading

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "projects/notes_rag/data"
QUESTIONS_V1 = DATA_DIR / "questions_v1.json"
QUESTIONS_V2 = DATA_DIR / "questions_v2.json"
BASELINE = REPO_ROOT / "projects/notes_rag/baselines/baseline_fixed_python.json"
PYTHON_NOTES = "notes/python-notes.md"
TYPES = {"keyword", "paraphrase", "multi_hop", "list_table_code", "no_answer"}

BASELINE_EXPECTED = {
    "chunk_count": 23,
    "k": 3,
    "case_count": 24,
    "mean_hit": {
        "vector": 0.8947368421052632,
        "keyword": 0.8421052631578947,
        "hybrid": 0.8421052631578947,
    },
    "mean_recall": 0.8157894736842105,
    "mean_precision": 0.4385964912280701,
}


def _lines(relative: str) -> list[str]:
    """读取语料全文并按行返回（供行号校验与标题路径计算用）。"""
    return (REPO_ROOT / relative).read_text(encoding="utf-8").splitlines()


def _heading_paths(lines: list[str]) -> list[str]:
    """按与题面相同的规则，算出每一行所属的标题路径（独立于学员实现）。"""
    paths: list[str] = []
    stack: list[tuple[int, str]] = []
    in_fence = False
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            match = re.match(r"^(#{1,6})[ \t]+([^ \t].*?)[ \t]*$", line)
            if match:
                level = len(match.group(1))
                while stack and stack[-1][0] >= level:
                    stack.pop()
                stack.append((level, match.group(2)))
        paths.append(" > ".join(title for _level, title in stack))
    return paths


def check_question_set() -> list[str]:
    """检查题集：数量、题型、留出比例、依据行号与 id 唯一。"""
    problems: list[str] = []
    path = QUESTIONS_V2 if QUESTIONS_V2.exists() else QUESTIONS_V1
    if path is QUESTIONS_V1:
        problems.append(
            "还没有 questions_v2.json：任务 B（扩到 60～90 题、覆盖 5 类、冻结新留出）未做"
        )
    try:
        cases = questions.load_cases(path)
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    count = len(cases)
    if path is QUESTIONS_V2 and not 60 <= count <= 90:
        problems.append(f"v2 题数应在 60～90，实际 {count}")
    if path is QUESTIONS_V2:
        missing_types = TYPES - {case.get("type") for case in cases}
        if missing_types:
            problems.append(f"v2 缺少题型：{sorted(missing_types)}")
        dev = sum(1 for case in cases if case["split"] == "dev")
        holdout = count - dev
        if holdout == 0 or not 3 <= dev / holdout <= 5:
            problems.append(f"dev/holdout 比例应约 4:1，实际 {dev}/{holdout}")
    questions_text = [case["question"].strip() for case in cases]
    if len(set(questions_text)) != len(questions_text):
        problems.append("存在重复问题原文")
    line_counts: dict[str, int] = {}
    for case in cases:
        evidence = case["evidence"]
        if case["answerable"] and not evidence:
            problems.append(f"{case['id']} 说有答案但没有 evidence")
        for item in evidence:
            source = item.get("source")
            start = item.get("line_start")
            end = item.get("line_end")
            if source not in {
                PYTHON_NOTES,
                "notes/check_env逐行讲解.md",
                "notes/卡住了怎么办.md",
                "notes/流式块解剖.md",
            }:
                problems.append(f"{case['id']} evidence source 不认识：{source!r}")
                continue
            if not isinstance(start, int) or not isinstance(end, int):
                problems.append(f"{case['id']} evidence 行号不是整数")
                continue
            if not 1 <= start <= end:
                problems.append(f"{case['id']} evidence 行号不合法：{start}-{end}")
                continue
            if source not in line_counts:
                line_counts[source] = len(_lines(source))
            if end > line_counts[source]:
                problems.append(
                    f"{case['id']} evidence 行号超出 {source}（共 {line_counts[source]} 行）：{start}-{end}"
                )
    return problems


def check_baseline() -> list[str]:
    """检查旧基线报告：存在、参数正确、数字与 Week06 一致。"""
    if not BASELINE.exists():
        return [
            (
                "缺少 projects/notes_rag/baselines/baseline_fixed_python.json；"
                "先跑：.venv\\Scripts\\python.exe -B -X utf8 -m projects.notes_rag.baseline "
                "--scope python --chunk-mode fixed --modes vector,keyword,hybrid"
            )
        ]
    try:
        report = json.loads(BASELINE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return ["baseline 报告不是合法 JSON"]
    problems: list[str] = []
    for key in ("chunk_count", "k", "case_count"):
        expected = BASELINE_EXPECTED[key]
        actual = report.get(key)
        if actual != expected:
            problems.append(f"{key} 应为 {expected}，实际 {actual}")
    modes = report.get("modes")
    if not isinstance(modes, dict):
        return problems + ["报告缺少 modes"]
    for mode, expected_hit in BASELINE_EXPECTED["mean_hit"].items():
        if mode not in modes:
            problems.append(f"报告缺少模式 {mode}")
            continue
        summary = modes[mode].get("summary", {})
        if abs(summary.get("mean_hit", -1) - expected_hit) > 1e-9:
            problems.append(
                f"{mode} mean_hit 应为 {expected_hit}，实际 {summary.get('mean_hit')}"
            )
        for key in ("mean_recall", "mean_precision"):
            expected = BASELINE_EXPECTED[key]
            if abs(summary.get(key, -1) - expected) > 1e-9:
                problems.append(
                    f"{mode} {key} 应为 {expected}，实际 {summary.get(key)}"
                )
    return problems


def check_chunking() -> list[str]:
    """检查 chunk_heading：覆盖、行号、标题路径、id 与 metadata。"""
    documents = rag_core.load_sources(REPO_ROOT, [PYTHON_NOTES])
    lines = _lines(PYTHON_NOTES)
    try:
        chunks = chunk_heading(documents)
    except NotImplementedError as exc:
        return [f"chunk_heading 还没实现：{exc}"]
    except (ValueError, TypeError) as exc:
        return [f"chunk_heading 抛出了不该有的异常：{exc!r}"]
    if not isinstance(chunks, list) or not chunks:
        return ["chunk_heading 应返回非空 list[Document]"]
    problems: list[str] = []
    expected_heading = _heading_paths(lines)
    expected_start = 1
    expected_keys = {"source", "line_start", "line_end", "heading"}
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, Document):
            problems.append(f"第 {index} 项不是 Document")
            continue
        meta = chunk.metadata
        if set(meta) != expected_keys:
            problems.append(
                f"第 {index} 项 metadata 键应为 {sorted(expected_keys)}，实际 {sorted(meta)}"
            )
            continue
        start = meta["line_start"]
        end = meta["line_end"]
        if start != expected_start:
            problems.append(
                f"第 {index} 项应从第 {expected_start} 行开始，实际 {start}"
            )
        if (
            not isinstance(start, int)
            or not isinstance(end, int)
            or not 1 <= start <= end <= len(lines)
        ):
            problems.append(f"第 {index} 项行号不合法：{start}-{end}")
            continue
        if end - start + 1 > 40:
            problems.append(f"第 {index} 项超过 40 行：{start}-{end}")
        if chunk.page_content != "\n".join(lines[start - 1 : end]):
            problems.append(f"第 {index} 项正文与原文第 {start}-{end} 行不一致")
        expected_id = f"{PYTHON_NOTES}#L{start}-L{end}"
        if chunk.id != expected_id:
            problems.append(f"第 {index} 项 id 应为 {expected_id}，实际 {chunk.id}")
        if meta["heading"] != expected_heading[start - 1]:
            problems.append(
                f"第 {index} 项 heading 应为 {expected_heading[start - 1]!r}，"
                f"实际 {meta['heading']!r}"
            )
        expected_start = end + 1
    if expected_start != len(lines) + 1:
        problems.append(
            f"块没有覆盖到文末：最后停在 {expected_start - 1} 行，全文 {len(lines)} 行"
        )
    return problems


def main() -> int:
    """依次跑三段检查并打印结果；全部通过返回 0，否则返回 1。"""
    checks = [
        ("题集（任务 B）", check_question_set),
        ("旧基线（任务 C 第 1 步）", check_baseline),
        ("语义切块（任务 A）", check_chunking),
    ]
    passed = 0
    for index, (title, func) in enumerate(checks, start=1):
        print(f"[{index}/{len(checks)}] {title}")
        problems = func()
        if problems:
            for problem in problems:
                print(f"  - {problem}")
        else:
            print("  PASS")
            passed += 1
    print(f"\n结果：通过 {passed}/{len(checks)}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
