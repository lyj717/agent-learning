"""Day71 资产盘点：把 Week02～09 已经验收的零件摆在一张桌上，供你决定复用还是重写。

Week10 要交付两个项目：agent（工具调用 Week02、循环控制 Week03、MCP Week09）与独立的
RAG 项目（Week05/06 的切块、检索与评测升级）。今天不写业务代码，先回答
「我手里已经有什么、都藏在哪、哪些能直接拿来用、还缺什么」。

本脚本是 AI 提供的只读盘点教具：
- 只检查文件和函数是否存在，不导入业务模块、不加载模型、不发请求；
- 不替你判断复用哪一块，只把清单和真实签名摆出来；
- 结果要自己用去填 day71_定位与架构.md 的第四节（MVP）和第五节（复用决策）。

用法（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day71\\day71_asset_inventory.py

输出：控制台打印分组清单；同时在 demos/day71/outputs/ 下新建目录，保存
console.log 与 run_info.json（每次运行一个新目录，不覆盖历史）。
"""

import ast
import importlib.metadata
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
DAY71_DIR = Path(__file__).resolve().parent
LOG_ROOT = DAY71_DIR / "outputs"
NOTES_DIR = REPO_ROOT / "notes"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weeks.week06_retrieval_eval.demos.shared.run_logs import run_logged

# 每个资产：label 一句话；path 相对仓库根；names 要打印签名的函数名（空表示只看文件）；
# role 它干什么；reuse 本周建议。来源均为已验收的日/周记录，不在本脚本里再评价。
ASSET_GROUPS: list[tuple[str, list[dict[str, object]]]] = [
    (
        "A. LLM 客户端与消息",
        [
            {
                "label": "OpenAI 客户端 + 工具调用请求",
                "path": "weeks/week02_tools/demos/shared/llm_client.py",
                "names": ["make_client", "chat_json", "chat_with_tools"],
                "role": "读 .env 建客户端；带 tools 发一次请求，拿回完整 message",
                "reuse": "直接复用（Day69 宿主已在用 make_client）",
            },
            {
                "label": "多轮历史与裁剪",
                "path": "weeks/week01_llm_api/chat_cli/conversation.py",
                "names": ["Conversation"],
                "role": "维护 messages 列表；按轮数裁剪上下文",
                "reuse": "参考；本周只有单次问答也可不引入",
            },
        ],
    ),
    (
        "B. 工具定义与执行",
        [
            {
                "label": "工具本体（教学三件套）",
                "path": "weeks/week02_tools/demos/shared/tools.py",
                "names": ["calculator", "get_weather", "query_orders"],
                "role": "工具函数长什么样；schema 如何从类型注解长出来",
                "reuse": "参考写法，不直接塞进本周产品",
            },
            {
                "label": "工具分发、错误回填、轮数上限",
                "path": "weeks/week02_tools/info_toolbox/tool_calling.py",
                "names": [
                    "build_tools",
                    "execute_tool_call",
                    "tool_result_or_error",
                    "ask_with_recovery",
                ],
                "role": "工具失败变成观察结果回填，而不是让程序崩",
                "reuse": "参考；导入路径是旧的平铺写法，别照抄 import",
            },
        ],
    ),
    (
        "C. Agent 循环与停止条件",
        [
            {
                "label": "手写循环（停止条件最全）",
                "path": "weeks/week03_agent_loop/exercises/day27_integrated_exercises.py",
                "names": ["run_agent"],
                "role": "模型点单 → 执行工具 → 回填 → 再请求；覆盖 final、步数、预算、"
                "时限、单次超时、重复调用",
                "reuse": "直接复用；chat_fn 可替换成真实模型或假模型",
            },
            {
                "label": "重复调用检测",
                "path": "weeks/week03_agent_loop/exercises/day26b_repeat_exercises.py",
                "names": [
                    "same_stalled_call",
                    "repeated_tail_count",
                    "repeat_stop_reason",
                ],
                "role": "识别连续相同工具调用，防止死循环",
                "reuse": "直接复用",
            },
        ],
    ),
    (
        "D. RAG 检索、证据与引用",
        [
            {
                "label": "RAG 基础九函数",
                "path": "weeks/week05_rag/demos/shared/rag_functions.py",
                "names": [
                    "load_sources",
                    "chunk_documents",
                    "matches_source",
                    "vectorize_chunks",
                    "vectorize_question",
                    "store_chunks",
                    "retrieve_chunks",
                    "build_grounded_messages",
                    "check_grounded_reply",
                ],
                "role": "读文 → 按行切块（带 source/line）→ 向量化 → 本地库 → 检索 → "
                "组装接地消息 → 校验引用编号",
                "reuse": "RAG 项目直接复用（切块/检索/引用校验是它的主体）；agent 只复用 check_grounded_reply",
            },
            {
                "label": "检索指标与 RRF 融合",
                "path": "weeks/week06_retrieval_eval/demos/shared/evaluation_functions.py",
                "names": [
                    "rank_keywords",
                    "fuse_rankings",
                    "score_query",
                    "evaluate_queries",
                    "project_relevance",
                ],
                "role": "Hit/Recall/Precision；关键词与向量名次融合",
                "reuse": "RAG 项目直接复用（切块/检索对照的指标与 RRF）",
            },
            {
                "label": "引用回查、费用、汇总",
                "path": "weeks/week06_retrieval_eval/demos/shared/answer_functions.py",
                "names": [
                    "trace_citations",
                    "cost_of_call",
                    "summarize_reviews",
                ],
                "role": "按引用编号回查原片段；估算花费；汇总多题结果",
                "reuse": "RAG 项目直接用；agent 的引用展示可参考",
            },
            {
                "label": "四阶段问答与阶段事件",
                "path": "weeks/week07_production/demos/shared/rag_functions.py",
                "names": [
                    "build_grounded_messages",
                    "check_grounded_reply",
                    "trace_call",
                    "answer_with_trace",
                ],
                "role": "retrieve / prepare / generate / validate 四阶段 + 每阶段 start/ok/error",
                "reuse": "RAG 项目复用；agent 复用 check_grounded_reply 做引用校验",
            },
        ],
    ),
    (
        "E. 评测与回归",
        [
            {
                "label": "规则判分与冻结基线回归",
                "path": "weeks/week08_evaluation_reliability/exercises/day57_eval_exercises.py",
                "names": ["judge_answer", "compare_baseline"],
                "role": "按规则判 status/answer/cited_ids 与关键词；和冻结基线比四类结果",
                "reuse": "直接复用（Day75 改造成本产品的判分器）",
            },
            {
                "label": "延迟分位数与汇总",
                "path": "weeks/week08_evaluation_reliability/exercises/day59_measure_exercises.py",
                "names": ["percentile", "summarize_measurements"],
                "role": "P50/P95 与多题汇总，不靠单次感觉",
                "reuse": "直接复用",
            },
            {
                "label": "8 题教学评测集",
                "path": "weeks/week08_evaluation_reliability/demos/day57/day57_cases.json",
                "names": [],
                "role": "规则判分用的题目、期望字段与基线",
                "reuse": "参考格式；agent 的端到端判分可借用，题目要换成 notes 相关问题",
            },
            {
                "label": "30 题检索标注（24 dev + 6 留出）",
                "path": "weeks/week06_retrieval_eval/demos/day44/day44_labels.json",
                "names": [],
                "role": "片段级检索评测的固定标注",
                "reuse": "RAG 项目直接复用；注意 6 道留出已暴露，不能当新留出",
            },
        ],
    ),
    (
        "F. MCP Server（本周被调用的一方）",
        [
            {
                "label": "server 入口、三工具、两资源、一提示词",
                "path": "projects/mcp_server/server.py",
                "names": [
                    "notes_root",
                    "search_text",
                    "search_notes",
                    "note_index",
                    "note_body",
                    "review_note",
                    "read_note_tool",
                ],
                "role": "本周 agent 通过 stdio 连它；search_notes 返回 source/line/text",
                "reuse": "直接复用，不改功能",
            },
            {
                "label": "纯检索函数（可脱离 server 单测）",
                "path": "projects/mcp_server/search.py",
                "names": [
                    "find_matches",
                    "safe_subdir",
                    "search_files",
                    "resolve_note",
                    "list_note_paths",
                    "load_note",
                ],
                "role": "关键词按行命中、路径越界防护、读整篇",
                "reuse": "直接复用；测试时也可直接调",
            },
            {
                "label": "10 个 MCP 契约测试",
                "path": "tests/test_notes_mcp.py",
                "names": [],
                "role": "tools/list、调用、资源、提示词、stdio 冒烟",
                "reuse": "保留；CI 已经在跑",
            },
        ],
    ),
    (
        "G. MCP client 宿主（现有雏形）",
        [
            {
                "label": "Day69 宿主：MCP client + 模型循环",
                "path": "weeks/week09_advanced/demos/day69/day69_host.py",
                "names": [
                    "mcp_tools_to_openai",
                    "fake_model",
                    "live_model",
                    "run_host",
                ],
                "role": "启动 stdio server、列工具、回填 tool 消息、最多 4 轮、"
                "thinking 模型收尾兜底",
                "reuse": "参考，不照抄；agent 宿主你要自己写出更完整的一版",
            },
        ],
    ),
    (
        "H. 运行留证、服务化与 CI",
        [
            {
                "label": "每次运行留 console.log + run_info.json",
                "path": "weeks/week06_retrieval_eval/demos/shared/run_logs.py",
                "names": ["run_logged"],
                "role": "新目录、不覆盖历史；标记运行来源",
                "reuse": "两个项目的运行留证都用它（本脚本自己就在用）",
            },
            {
                "label": "限额、重试、追踪、错误映射组合",
                "path": "weeks/week07_production/exercises/day56_integration_exercises.py",
                "names": ["serve_question"],
                "role": "服务化那套组合；本周是 CLI，不是 HTTP",
                "reuse": "参考；不把 FastAPI 搬进本周产品",
            },
            {
                "label": "CI 离线检查",
                "path": ".github/workflows/ci.yml",
                "names": [],
                "role": "ruff + pytest + MCP 测试",
                "reuse": "Day73/75 往里加两个项目的离线测试；注意 CI 不装 fastembed/qdrant",
            },
        ],
    ),
]

# 盘点里没有、本周必须自己新写的东西。列在这里是为了防止「把复用当成不用写」。
# 2026-11-27 起按两个项目分组：agent 只走 MCP 关键词；RAG 独立成项目。
MUST_WRITE = [
    "【agent】宿主控制器：把 MCP client、行动工具、证据池、两种回答模式与停止条件串成一次运行",
    "【agent】工具桥：MCP/本地工具 → 模型 tools；call 结果 → 观察；行动工具结果不进证据池",
    "【agent】证据池：MCP 知识工具结果统一成 id/source/行号/正文，并去重",
    "【agent】回答模式接线：日常问题直接自然语言展示；笔记问题走证据池→JSON→校验→渲染",
    "【agent】引用渲染：把 cited_ids 变成用户能回查的「文件:行号」",
    "【agent】trace：这次运行每一步、每份证据、用量、停止原因与 answer_mode",
    "【agent】端到端评测脚本与固定场景（Day73，含日常题、笔记题、失败路径）",
    "【RAG 项目】包结构与 CLI：建索引、检索、跑评测（可离线复现）",
    "【RAG 项目】切块升级：按标题/小节切，带 heading 与真实 start_line/end_line",
    "【RAG 项目】检索升级：keyword/vector/hybrid + RRF、相邻块去重、按文件/标题过滤",
    "【RAG 项目】扩展题集：60～90 题、5 类题型、新建冻结留出（旧 6 道已暴露，不能当新留出）",
    "【RAG 项目】评测脚本：hit/recall/MRR/precision（按题型）、错误分类、成本与延迟",
    "【RAG 项目】评测报告：基线 vs 改动、同口径对照、样本边界；测不出收益就写负结论",
]

PACKAGES = [
    "openai",
    "mcp",
    "fastembed",
    "qdrant-client",
    "langchain-core",
    "rank-bm25",
    "fastapi",
    "opentelemetry-sdk",
    "pytest",
    "ruff",
]


def extract_signatures(path: Path, names: list[str]) -> list[str]:
    """从文件 AST 里取指定顶层函数的签名；解析失败或没找到返回空列表。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    found: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
            found[node.name] = (
                f"{prefix} {node.name}({ast.unparse(node.args)}){returns}"
            )
        elif isinstance(node, ast.ClassDef):
            found[node.name] = f"class {node.name}"
    return [found[name] for name in names if name in found]


def package_version(name: str) -> str:
    """返回已安装包的版本；没装则返回「未安装」。"""
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "未安装"


def show_asset(entry: dict[str, object]) -> bool:
    """打印一条资产的存在性、作用、复用建议与函数签名；返回文件是否存在。"""
    path = REPO_ROOT / str(entry["path"])
    exists = path.exists()
    mark = "[有]" if exists else "[缺]"
    print(f"  {mark} {entry['label']}")
    print(f"        路径：{entry['path']}")
    print(f"        作用：{entry['role']}")
    print(f"        建议：{entry['reuse']}")
    names = entry.get("names") or []
    if exists and path.is_file() and names:
        signatures = extract_signatures(path, [str(name) for name in names])
        for signature in signatures:
            print(f"        签名：{signature}")
        missing = len(names) - len(signatures)
        if missing > 0:
            print(f"        （另有 {missing} 个名字没在顶层函数里找到，可能已改名）")
    return bool(exists)


def show_environment() -> None:
    """打印依赖、.env、embedding 缓存与语料，不打印任何密钥内容。"""
    print("\n" + "=" * 72)
    print("运行环境（只查存在性与版本，不打印密钥）")
    print("=" * 72)
    for name in PACKAGES:
        print(f"  {name:<20} {package_version(name)}")
    print(
        f"  {'仓库根 .env':<20} {'存在' if (REPO_ROOT / '.env').exists() else '缺失'}"
    )
    cache = REPO_ROOT / "weeks/week05_rag/demos/day38/outputs/embedding_model"
    print(
        f"  {'embedding 缓存':<20} {'存在' if cache.exists() else '缺失（需先跑 Week05 建库）'}"
    )
    print("\n语料 notes/（MCP server 与 RAG 项目共用）：")
    if not NOTES_DIR.is_dir():
        print("  [缺] notes/ 目录不存在")
        return
    files = sorted(NOTES_DIR.glob("*.md"))
    for path in files:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        print(f"  {path.name:<24} {lines:>4} 行")
    print(f"  合计 {len(files)} 份 Markdown")


def show_missing_work() -> None:
    """打印盘点里没有、必须自己新写的部分（按两个项目分组）。"""
    print("\n" + "=" * 72)
    print("盘点里没有、本周必须自己写的东西（别把复用当成不用写）")
    print("=" * 72)
    for index, item in enumerate(MUST_WRITE, start=1):
        print(f"  {index}. {item}")


def show_next_steps() -> None:
    """打印这份盘点该怎么用、下一步做什么。"""
    print("\n" + "=" * 72)
    print("这份盘点怎么用")
    print("=" * 72)
    print("  1. 它只说明「有什么」，不说明「该用哪个」；复用还是重写由你判断并写理由。")
    print(
        "  2. 把它当参考填 day71_定位与架构.md 的第四节（MVP）和第五节（复用决策），两个项目分别填。"
    )
    print(
        "  3. 签名来自源码 AST，是真实形状；但函数能否直接拼起来，要你自己读 docstring。"
    )
    print(
        "  4. D 组的 RAG 函数主要给独立 RAG 项目用；agent 只复用引用校验，不要把 RAG 塞回 agent。"
    )
    print("\n下一步（约 30 秒）：")
    print("  打开 weeks\\week10_portfolio\\demos\\day71\\day71_定位与架构.md，")
    print("  先回答第一节「一句话定位」的第 1 题：给谁用。")


def report(run_dir: Path) -> None:
    """盘点主流程：先交代本周目标，再逐组检查资产，最后指路。"""
    print(
        "Week10 的目标：交付两个项目——agent（工具调用、循环控制、MCP）与独立的 RAG 项目（切块、检索、评测）。"
    )
    print("今天只做第一步：盘清已有零件、想清两个项目的边界，不写业务代码。")
    print("本盘点只读，不导入业务模块、不联网、不调用模型。")
    total = 0
    present = 0
    for group_title, entries in ASSET_GROUPS:
        print("\n" + "=" * 72)
        print(group_title)
        print("=" * 72)
        for entry in entries:
            total += 1
            if show_asset(entry):
                present += 1
    show_environment()
    show_missing_work()
    print("\n" + "=" * 72)
    print(f"结果：{present}/{total} 份资产存在")
    print("=" * 72)
    show_next_steps()


def main() -> None:
    """解析（无参数）、跑盘点并留证；返回 None。"""
    run_logged(
        part="asset_inventory",
        action=report,
        config={
            "week": "Week10",
            "day": "Day71",
            "purpose": "只读盘点，供定位与架构文档使用",
            "model_calls": 0,
        },
        exercise_path=Path(__file__).resolve(),
        log_root=LOG_ROOT,
        origin_env="DAY71_RUN_ORIGIN",
    )


if __name__ == "__main__":
    main()
