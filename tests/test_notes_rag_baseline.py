"""Day74 离线测试：题集契约、旧定长切块、指标函数。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -m pytest -p no:cacheprovider tests/test_notes_rag_baseline.py -q

这些测试不加载 embedding、不联网；语义切块与基线数字由 check_day74 检查。
"""

from pathlib import Path

from projects.notes_rag import evaluation, questions, rag_core

REPO_ROOT = Path(__file__).resolve().parents[1]
PYTHON_NOTES = "notes/python-notes.md"


def test_questions_v1_contract() -> None:
    """v1 题集：30 题、24 dev/6 holdout、24 道有答案。"""
    cases = questions.load_cases(
        REPO_ROOT / "projects/notes_rag/data/questions_v1.json"
    )
    assert len(cases) == 30
    assert questions.summarize_splits(cases) == {"dev": 24, "holdout": 6}
    assert sum(1 for case in cases if case["answerable"]) == 24


def test_fixed_chunks_cover_python_notes() -> None:
    """旧定长切块：23 块、从第 1 行开始、行号连续、覆盖全文。"""
    documents = rag_core.load_sources(REPO_ROOT, [PYTHON_NOTES])
    total_lines = len(
        (REPO_ROOT / PYTHON_NOTES).read_text(encoding="utf-8").splitlines()
    )
    chunks = rag_core.chunk_documents(documents, chunk_lines=8, overlap_lines=2)
    assert len(chunks) == 23
    assert chunks[0].metadata["line_start"] == 1
    previous_end = 0
    for chunk in chunks:
        start = chunk.metadata["line_start"]
        end = chunk.metadata["line_end"]
        assert start <= previous_end + 1  # 允许 2 行重叠，但不得跳行
        assert end > start
        assert chunk.id == f"{PYTHON_NOTES}#L{start}-L{end}"
        previous_end = end
    assert previous_end == total_lines


def test_score_query_contract() -> None:
    """score_query：排名 2 条、相关 1 题、k=2 时 hit=1、recall=1、precision=0.5。"""
    metrics = evaluation.score_query(["a", "b"], {"b"}, 2)
    assert metrics["hit"] == 1.0
    assert metrics["recall"] == 1.0
    assert metrics["precision"] == 0.5


def test_split_cases_keeps_order() -> None:
    """split_cases 只过滤，不改变原顺序。"""
    cases = questions.load_cases(
        REPO_ROOT / "projects/notes_rag/data/questions_v1.json"
    )
    dev = questions.split_cases(cases, "dev")
    assert [case["id"] for case in dev] == [
        case["id"] for case in cases if case["split"] == "dev"
    ]
