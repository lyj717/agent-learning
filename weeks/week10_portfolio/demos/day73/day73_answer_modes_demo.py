"""Day73 演示：证据池、接地回答（内部 JSON）与日常回答（plain）怎么分工。

这份演示 0 次模型调用，只把机制拆开看：
1. 一次 search_notes 的返回文本，怎么变成 ev_1 / ev_2 证据；
2. 回答阶段模型必须交的 JSON 长什么样，宿主按什么规则拒收；
3. 通过校验后，用户看到的是「自然语言 + 依据：文件:行号」，不是 JSON；
4. 什么时候走 grounded，什么时候走 plain。

演示里的校验只列三条最小规则，完整规则（重复编号、status 与 cited_ids 的
组合、answer 非空等）在 `day73_题目说明.md`；本文件不是 answer.py 的答案。
"""

import json

SEARCH_RESULT = (
    '{\n  "source": "python-notes.md",\n  "line": 113,\n'
    '  "text": "### 1. 可变默认参数"\n}\n'
    '{\n  "source": "python-notes.md",\n  "line": 118,\n'
    '  "text": "def f(items=[]):  # 默认值只算一次"\n}'
)
"""模拟一次 search_notes 成功返回：两段命中 JSON 拼在一起。"""


def parse_hits(result_text: str) -> list[dict]:
    """把命中文本里的 JSON 对象逐个取出；坏片段跳过。"""
    hits: list[dict] = []
    decoder = json.JSONDecoder()
    index = 0
    while True:
        start = result_text.find("{", index)
        if start == -1:
            return hits
        try:
            value, end = decoder.raw_decode(result_text, start)
        except json.JSONDecodeError:
            index = start + 1
            continue
        if isinstance(value, dict):
            hits.append(value)
        index = end


def build_evidence(hits: list[dict]) -> list[dict]:
    """按顺序编号，并去掉重复的 (source, line, text)。"""
    evidence: list[dict] = []
    seen: set[tuple] = set()
    for hit in hits:
        key = (hit.get("source"), hit.get("line"), hit.get("text"))
        if key in seen:
            continue
        seen.add(key)
        evidence.append(
            {
                "id": f"ev_{len(evidence) + 1}",
                "source": hit["source"],
                "line": hit["line"],
                "text": hit["text"],
            }
        )
    return evidence


def classify(reply_text: str, evidence: list[dict]) -> str:
    """演示用的最小校验：返回「通过」或拒绝原因。"""
    try:
        payload = json.loads(reply_text)
    except json.JSONDecodeError:
        return "拒收：不是合法 JSON"
    if not isinstance(payload, dict):
        return "拒收：最外层不是 JSON 对象"
    status = payload.get("status")
    cited = payload.get("cited_ids")
    answer = payload.get("answer")
    if status not in ("answered", "insufficient"):
        return "拒收：status 不合法"
    if not isinstance(answer, str) or not answer.strip():
        return "拒收：answer 为空"
    if not isinstance(cited, list):
        return "拒收：cited_ids 不是列表"
    known = {item["id"] for item in evidence}
    unknown = [item for item in cited if item not in known]
    if unknown:
        return f"拒收：引用了证据池里没有的编号 {unknown}"
    if status == "answered" and not cited:
        return "拒收：answered 至少要引用一条"
    if status == "insufficient" and cited:
        return "拒收：insufficient 不能带引用"
    return f"通过：status={status}"


def render(payload: dict, evidence: list[dict]) -> str:
    """把通过的 payload 渲染成用户看到的文本。"""
    by_id = {item["id"]: item for item in evidence}
    if payload["status"] == "insufficient":
        return payload["answer"]
    lines = [
        f"- {by_id[item]['source']}:{by_id[item]['line']}"
        for item in payload["cited_ids"]
    ]
    return payload["answer"] + "\n\n依据：\n" + "\n".join(lines)


def main() -> None:
    """按「证据 → 校验 → 渲染 → 模式判定」顺序打印。"""
    print("Day73 演示：两种回答模式怎么分工（0 次模型调用）")
    print("目标：知识问题走 grounded（内部 JSON + 引用校验），日常/行动问题走 plain。")
    print()

    print("== 1. 工具返回文本 → 证据池 ==")
    hits = parse_hits(SEARCH_RESULT)
    evidence = build_evidence(hits)
    for item in evidence:
        print(f"{item['id']}: {item['source']}:{item['line']}｜{item['text']}")
    print()

    print("== 2. 回答阶段：模型交 JSON，宿主按规则拒收 ==")
    samples = [
        '{"status": "answered", "answer": "默认参数不要用可变对象。", "cited_ids": ["ev_1"]}',
        '{"status": "answered", "answer": "默认参数随便写。", "cited_ids": ["ev_9"]}',
        '{"status": "insufficient", "answer": "资料不足。", "cited_ids": ["ev_1"]}',
        "默认参数不要用可变对象（这是普通句子，不是 JSON）",
    ]
    for sample in samples:
        print(f"模型返回：{sample}")
        print(f"宿主判定：{classify(sample, evidence)}")
        print()

    print("== 3. 通过校验后：用户看到自然语言 + 依据 ==")
    good = {
        "status": "answered",
        "answer": "可变对象不要直接当默认参数，应该在函数里创建。",
        "cited_ids": ["ev_1", "ev_2"],
    }
    print(render(good, evidence))
    print()

    print("== 4. 什么时候用哪种模式 ==")
    rows = [
        (
            "笔记问题，知识工具用过且证据非空",
            "grounded：另起无工具 JSON 调用→校验→渲染",
        ),
        ("日常/天气/订单/计算，证据为空", "plain：直接把循环里的自然语言给用户"),
        ("知识工具调用失败/零命中", "plain：按证据为空处理，不编引用"),
        ("两次校验都失败", "grounded 但 status=failed：展示兜底文案，不展示坏回答"),
    ]
    for case, mode in rows:
        print(f"- {case} → {mode}")
    print()

    print("== 5. 最终 trace 里要能解释「为什么这么答」 ==")
    print(
        "grounded_ok final: answer_mode=grounded status=answered "
        "cited_ids=['ev_1'] evidence_count=2 attempts=1"
    )
    print(
        "plain_weather final: answer_mode=plain status=not_applicable "
        "cited_ids=[] evidence_count=0 attempts=0"
    )
    print()
    print(
        "下一步：跑这个演示 → 读 day73_题目说明.md → 写 answer.py 四函数，再改 host.py。"
    )


if __name__ == "__main__":
    main()
