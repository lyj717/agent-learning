"""Day73 复习演示：RAG 的六步链路，以及它到底在哪一步影响模型的回答。

Week10 要把 RAG 包成 agent 的一个工具。包之前先回忆清楚一件事：
**模型没有变，变的是它看到的输入。** RAG 不是让模型自己去查资料；是宿主先检索，
把「相关片段 + 出处」拼进模型的上下文，模型只能在这批资料上回答，最后再校验引用。

本演示用真实资料（notes/python-notes.md）和本机缓存里的 bge-small-zh 模型，
把 Week05/06 的链路拆成六步，每步打印前后结果：

1. 加载全文；
2. 按行切块（每块保留 source、行号范围、id）；
3. 向量化并写入本地 Qdrant（内存库，关闭即消失）；
4. 用一个问题检索 top-k，看分数、行号与正文；
5. 用 build_grounded_messages 组出模型消息，看「模型实际看到什么」；
6. 用 check_grounded_reply 校验两条脚本化回答：一条正常、一条引用伪造。

回答用脚本化假模型，不请求服务商；**0 次真实模型调用、不联网**。
本演示只回答「RAG 在哪里起作用」；真实向量库与四阶段问答见 Week05/06 的公共函数和入口。

用法（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\shared\\rag_flow_review_demo.py
"""

import json
import sys
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

# 直接运行脚本时只把仓库根目录补入导入路径，业务导入仍用完整包路径。
REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weeks.week05_rag.demos.day38.day38_embedding_support import (
    VECTOR_SIZE,
    create_embedding_model,
)
from weeks.week05_rag.demos.shared.rag_functions import (
    build_grounded_messages,
    check_grounded_reply,
    chunk_documents,
    load_sources,
    retrieve_chunks,
    store_chunks,
    vectorize_chunks,
    vectorize_question,
)

SOURCE = "notes/python-notes.md"
QUESTION = "不确定一个函数有哪些参数、怎么使用时，可以怎样查看说明？"
IRRELEVANT_QUESTION = "今天上海天气怎么样？"
COLLECTION = "notes_review"
CHUNK_LINES = 8
OVERLAP_LINES = 2
TOP_K = 3


def say(text: str = "") -> None:
    """打印一行；不传参数时只输出一个空行。"""
    print(text)


def cut(text: str, limit: int = 80) -> str:
    """把长文本压成一行并截断，方便打印对照；返回字符串。"""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[:limit] + "…"


def step1_load() -> list:
    """第 1 步：读全文，返回全文 Document 列表；不切块、不编码。"""
    say("\n一、加载全文")
    originals = load_sources(REPO_ROOT, [SOURCE])
    for document in originals:
        say(f"  来源：{document.metadata['source']}")
        say(f"  行数：{document.metadata['line_count']}")
        say(f"  字符数：{len(document.page_content)}")
    say("  说明：这一步只有原文，模型还看不到任何东西。")
    return originals


def step2_chunk(originals: list) -> list:
    """第 2 步：按 8 行、重叠 2 行切块，返回片段列表；不编码。"""
    say("\n二、按行切块（保留出处）")
    chunks = chunk_documents(
        originals, chunk_lines=CHUNK_LINES, overlap_lines=OVERLAP_LINES
    )
    say(f"  窗口：每块 {CHUNK_LINES} 行，相邻重叠 {OVERLAP_LINES} 行")
    say(f"  片段数：{len(chunks)}")
    for chunk in chunks[:2]:
        say(f"  示例 id：{chunk.id}")
        say(
            f"    来源={chunk.metadata['source']} 行={chunk.metadata['line_start']}-"
            f"{chunk.metadata['line_end']} 正文={cut(chunk.page_content, 48)}"
        )
    say("  说明：行号范围留在 metadata、id 里，后面引用才能回查。")
    return chunks


def step3_index(chunks: list, model) -> QdrantClient:
    """第 3 步：向量化并写入内存库，返回已建好集合的 Qdrant 客户端。"""
    say("\n三、向量化并入库")
    embedded = vectorize_chunks(chunks, model)
    client = QdrantClient(":memory:")
    client.create_collection(
        COLLECTION,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )
    stored = store_chunks(client, COLLECTION, embedded)
    say(
        f"  片段 {len(chunks)} 条，写出向量 {stored} 条，维度 {VECTOR_SIZE}，距离 COSINE"
    )
    say("  说明：内存库关闭即消失；真实 Week05 用本地磁盘路径保存。")
    return client


def step4_retrieve(client: QdrantClient, model, question: str) -> list:
    """第 4 步：把问题向量化并检索 top-k，返回证据 Document 列表。"""
    say(f"\n四、检索：{question}")
    query_vector = vectorize_question(question, model)
    hits = retrieve_chunks(client, COLLECTION, query_vector, limit=TOP_K)
    evidence = [document for document, _score in hits]
    for rank, (document, score) in enumerate(hits, start=1):
        say(f"  第 {rank} 名 分数={score:.3f} 出处={document.id}")
        say(f"    {cut(document.page_content)}")
    if not hits:
        say("  没有命中（真实系统此时要么换检索方式，要么判资料不足）。")
    say("  说明：检索只负责「挑出可能相关的片段」，不判断片段是否真的回答了问题。")
    return evidence


def step5_messages(question: str, evidence: list) -> list[dict[str, str]]:
    """第 5 步：把问题与证据组装成模型消息，返回 messages；不调用模型。"""
    say("\n五、组装模型消息（RAG 真正发生作用的地方）")
    messages = build_grounded_messages(question, evidence)
    say(f"  messages 条数：{len(messages)}（system + user）")
    for index, message in enumerate(messages, start=1):
        say(f"  {index}. role={message['role']} content 前 120 字：")
        say(f"     {cut(message['content'], 120)}")
    evidence_payload = json.loads(messages[1]["content"])["evidence"]
    say(
        f"  模型看到的 evidence 条数：{len(evidence_payload)}；每项键："
        f"{sorted(evidence_payload[0])}"
    )
    say(
        "  说明：模型没有拿到全文，只拿到这一小批带出处的片段；这是 RAG 省 token 的原因，"
    )
    say("        也是「检索错了回答就会错」的原因。")
    return messages


def step6_validate(evidence: list) -> None:
    """第 6 步：用校验器检查三种回答：支持结论的、伪造引用的、编号合法但语义不支持的。"""
    say("\n六、校验回答里的引用：三种情况")
    supporting = next(
        (document for document in evidence if "help(" in document.page_content),
        evidence[0],
    )
    unsupported = next(
        (document for document in evidence if document.id != supporting.id), supporting
    )
    good_answer = {
        "status": "answered",
        "answer": "可以 print(f.__doc__) 或 help(f) 查参数与说明。",
        "cited_ids": [supporting.id],
    }
    spoofed_answer = {
        "status": "answered",
        "answer": "可以看 README。",
        "cited_ids": ["notes/python-notes.md#L999-L1000"],
    }
    legal_but_wrong = {
        "status": "answered",
        "answer": "可以 print(f.__doc__) 或 help(f) 查参数与说明。",
        "cited_ids": [unsupported.id],
    }

    good_text = json.dumps(good_answer, ensure_ascii=False)
    say(f"  A 引用命中答案所在的片段：{good_text}")
    say(f"    校验：{check_grounded_reply(good_text, evidence)}")

    spoofed_text = json.dumps(spoofed_answer, ensure_ascii=False)
    say(f"  B 引用一个不存在的片段：{spoofed_text}")
    try:
        check_grounded_reply(spoofed_text, evidence)
    except ValueError as error:
        say(f"    校验：ValueError（{error}）")

    legal_text = json.dumps(legal_but_wrong, ensure_ascii=False)
    say(f"  C 引用编号合法、但原文不支持结论：{legal_text}")
    say(f"    校验：{check_grounded_reply(legal_text, evidence)}  ← 它照样通过！")
    say("    说明：校验器只查「编号在不在本批证据内」，不查语义支持；")
    say("          C 这类问题要靠人工核对或模型裁判发现（Week06 Day58 的边界）。")


def show_no_retrieval(question: str) -> None:
    """对照：不检索时模型看到什么、会怎么答（脚本化，不请求服务商）。"""
    say("\n七、对照：如果完全不检索，模型看到什么")
    messages = [
        {"role": "system", "content": "你只能依据资料回答；没有资料就说资料不足。"},
        {"role": "user", "content": question},
    ]
    say(f"  messages 条数：{len(messages)}（只有问题，没有任何笔记）")
    say("  脚本化假模型：status=insufficient，answer=资料不足。")
    say("  说明：模型参数是冻结的；不检索，它就不知道你笔记里写了什么。")
    say("        RAG 的作用不是让模型学会查，而是把查到的资料放进它这次的输入。")


def show_cost_compare(originals: list, evidence: list) -> None:
    """打一次「全文 vs 本次证据」的字符数对照，提醒上下文成本。"""
    say("\n八、成本对照：这次到底喂了多少字")
    full_chars = sum(len(document.page_content) for document in originals)
    evidence_chars = sum(len(document.page_content) for document in evidence)
    say(f"  全文：{full_chars} 字符")
    say(f"  本次证据：{len(evidence)} 段、共 {evidence_chars} 字符")
    say("  说明：字符数只是代理指标，不是 token；真实计费要按服务商返回的 usage 算。")
    say("        top-k 越大、切块越大，上下文越长；检索质量差时，多塞不等于更好。")


def show_takeaways() -> None:
    """打印本次复习的结论与本周 Day73 的衔接。"""
    say("\n" + "=" * 72)
    print("记住这五句")
    say("=" * 72)
    say("  1. 模型参数是冻结的；RAG 改变的是「这次请求的上下文」，不是模型本身。")
    say(
        "  2. 链路是：加载 → 切块（带行号）→ 向量化 → 检索 top-k → 拼证据 → 回答 → 校验引用。"
    )
    say("  3. 检索是「按相关度挑候选」，不判断候选是否包含答案；相似度高 ≠ 能回答。")
    say("  4. 证据不足时正确行为是 insufficient + 空引用，不是拿常识补。")
    say("  5. 引用校验只查编号在不在本批证据里；语义支持仍要人工或裁判核对。")
    say("\n与本周 Day73 的衔接：")
    say("  Week05/06 的 RAG 是「宿主先检索、再回答」的流水线（本演示就是它）。")
    say("  Day73 要把「检索」变成工具表里的 search_passages，让模型按需调用；")
    say("  但每次调用返回的仍是带出处的证据，最终回答仍要走过本演示第六步的接地校验。")
    say("\n真实链路入口：")
    say("  weeks/week05_rag/demos/shared/rag_functions.py（本次用的九个函数）")
    say("  weeks/week07_production/demos/shared/rag_functions.py（四阶段 + 阶段事件）")
    say(
        "  weeks/week05_rag/exercises/day41_rag_exercises.py --part ask --live（真实回答，需 .env）"
    )


def main() -> None:
    """按六步跑完 RAG 链路，再补两个对照；返回 None。"""
    say("Week10 要把 RAG 包成 agent 的工具。包之前先复习：RAG 是怎么起作用的？")
    say("答案一句话：模型没变，宿主把检索到的证据拼进了这次请求的上下文。")
    say("本演示用真实资料与本地缓存模型，回答用脚本化假模型；0 次真实调用、不联网。")

    originals = step1_load()
    chunks = step2_chunk(originals)

    say("\n加载本地 embedding 模型（bge-small-zh-v1.5，512 维，只读缓存）……")
    try:
        model = create_embedding_model()
    except Exception as error:  # noqa: BLE001 - 演示入口要把环境原因原样告诉学员。
        say(f"  加载失败：{type(error).__name__}: {error}")
        say("  先按 Week05 Day38 的入口生成/确认本地缓存，再回来跑本演示。")
        return

    client = step3_index(chunks, model)
    try:
        evidence = step4_retrieve(client, model, QUESTION)
        step5_messages(QUESTION, evidence)
        step6_validate(evidence)

        say("\n换一个与笔记无关的问题，看看检索与拒答的边界：")
        irrelevant = step4_retrieve(client, model, IRRELEVANT_QUESTION)
        say(f"  无关问题也返回了 {len(irrelevant)} 条候选；但证据里没有天气内容。")
        say("  脚本化假模型：status=insufficient，answer=资料不足。")
        say("  说明：检索总会给出「最相关」的几条，不代表它们包含答案。")

        show_no_retrieval(QUESTION)
        show_cost_compare(originals, evidence)
        show_takeaways()
    finally:
        client.close()


if __name__ == "__main__":
    main()
