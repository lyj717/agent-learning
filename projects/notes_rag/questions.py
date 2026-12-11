"""题目集加载与校验（AI 提供的辅助，不是 Day74 要学员实现的逻辑）。

题目集 JSON 的顶层结构：
    {"schema_version": 1, "cases": [case, ...]}
每个 case 的必需字段：
    id: str，题目编号，如 "q01"；同一文件内唯一。
    split: "dev" 或 "holdout"；holdout 题当天不查看检索结果。
    question: str，问题原文。
    answerable: bool，原文能否回答。
    expected: str，期望答案要点。
    evidence: list[dict]，原文依据；每项含
        source: str（相对仓库根的笔记路径，如 "notes/python-notes.md"）、
        line_start: int、line_end: int（1 起、闭区间）。
可选字段：
    type: str，五种题型之一：keyword / paraphrase / multi_hop /
        list_table_code / no_answer（questions_v2 起要求）。

本模块只做结构校验，不判断问题、答案和标注质量；语义质量由人复核。
"""

import json
from pathlib import Path

TYPES = {"keyword", "paraphrase", "multi_hop", "list_table_code", "no_answer"}
SPLITS = {"dev", "holdout"}
CASE_KEYS = {"id", "split", "question", "answerable", "expected", "evidence"}


def load_cases(path: Path) -> list[dict]:
    """读取题目集 JSON 并校验基本结构，返回 cases 列表。

    path（Path）：题目集 JSON 路径，必须是 UTF-8 文件。
    返回值：list[dict]，每项含 SPLITS 中一个 split 和 CASE_KEYS 全部字段；
        不修改文件内容，按文件顺序返回。
    注意：文件不存在、JSON 非法、缺字段、类型不符或 id 重复时抛 ValueError；
        顶层结构不是含 cases 列表的字典时抛 TypeError。
        只校验结构，不判断 evidence 行号是否真的在原文范围内（check_day74 做）。
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"题目集不是合法 JSON：{path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
        raise TypeError("题目集顶层必须是含 cases 列表的字典")
    cases = data["cases"]
    seen: set[str] = set()
    for case in cases:
        problems = validate_case(case)
        if problems:
            raise ValueError(f"{case.get('id', '?')}：{'；'.join(problems)}")
        if case["id"] in seen:
            raise ValueError(f"题目 id 重复：{case['id']}")
        seen.add(case["id"])
    return cases


def validate_case(case: dict) -> list[str]:
    """检查一道题的结构，返回问题列表（空列表表示通过）。

    case（dict）：一道题的原始字典。
    返回值：list[str]，每条是一句可读的问题说明；不改输入。
    注意：这是结构校验，不判断题型、答案或标注是否正确。
    """
    problems: list[str] = []
    if not isinstance(case, dict):
        return ["不是字典"]
    missing = CASE_KEYS - set(case)
    if missing:
        problems.append(f"缺少字段 {sorted(missing)}")
        return problems
    if not isinstance(case["id"], str) or not case["id"]:
        problems.append("id 必须是非空字符串")
    if case["split"] not in SPLITS:
        problems.append("split 必须是 dev 或 holdout")
    if not isinstance(case["question"], str) or not case["question"].strip():
        problems.append("question 必须是非空字符串")
    if not isinstance(case["answerable"], bool):
        problems.append("answerable 必须是布尔值")
    if not isinstance(case["expected"], str) or not case["expected"].strip():
        problems.append("expected 必须是非空字符串")
    if not isinstance(case["evidence"], list):
        problems.append("evidence 必须是列表")
    return problems


def split_cases(cases: list[dict], split: str) -> list[dict]:
    """按 split 字段过滤题目，返回新列表（不修改输入）。

    cases（list[dict]）：已通过 load_cases 的题目列表。
    split（str）："dev" 或 "holdout"。
    返回值：list[dict]，保持原顺序；非法 split 抛 ValueError。
    """
    if split not in SPLITS:
        raise ValueError(f"split 只能是 {sorted(SPLITS)}")
    return [case for case in cases if case["split"] == split]


def summarize_splits(cases: list[dict]) -> dict[str, int]:
    """统计各 split 的题数，返回 {"dev": n, "holdout": m}。

    cases（list[dict]）：题目列表；不修改输入。
    注意：只计数，不判断比例是否满足作品集要求。
    """
    counts = {"dev": 0, "holdout": 0}
    for case in cases:
        counts[case["split"]] += 1
    return counts
