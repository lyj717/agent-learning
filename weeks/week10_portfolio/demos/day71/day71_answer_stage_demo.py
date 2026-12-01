"""Day71 演示：循环输出与「回答模式」怎么衔接——日常问题 vs 笔记问题。

疑问：模型调用完 RAG 后，要么直接给出答案（不再调工具），要么继续调用工具。
那宿主计划里的「检查 JSON status」什么时候发生？循环里的输出怎么检查？

答案是**两种回答模式**：
  - 日常/动作型问题（天气、账单、算术）：模型调行动工具或直接回答，最终就是自然语言；
    没有证据池、没有 JSON、没有引用校验。
  - 笔记知识型问题：知识工具结果进证据池；循环结束后宿主另起一次不带工具的调用，
    要求模型只输出 JSON（status/answer/cited_ids），校验通过后渲染成自然语言 + 引用。
  - 循环里不检查答案：tool_calls 没有答案；content 是停止信号。对日常回答它本身就是答案，
    对笔记回答它只是「可以进入回答阶段」的信号，正文不直接展示。

本演示用 MCP 知识工具 search_notes 作例子（2026-11-27 方案 B：agent 不再内置向量 RAG，
RAG 拆到 projects/notes_rag/ 独立项目）；回答阶段与校验逻辑与工具来源无关。

本演示用脚本化假模型把四种分支各跑一遍：
  A. 笔记问题：模型检索一次后直接给正文（草稿）→ 宿主另起回答调用 → 校验通过；
  B. 笔记问题：模型一直调工具，撞到 max_steps → 宿主照样用证据走回答调用；
  C. 笔记问题：回答调用引用伪造 → 宿主带错误重试一次 → 第二次通过；
  D. 日常问题：模型调天气工具后直接自然语言回答 → 不产生 JSON、不校验引用。

不联网、不调用真实模型；它只回答「什么时候有 JSON、宿主检查哪一次输出」。
用法（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day71\\day71_answer_stage_demo.py
"""

import json
import sys
from pathlib import Path

from langchain_core.documents import Document

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from weeks.week05_rag.demos.shared.rag_functions import check_grounded_reply

QUESTION = "流式块里哪个字段是增量文本？"
MAX_STEPS = 3

# 假证据：形状与 MCP 知识工具返回值一致（id、source、行号、正文）。
EVIDENCE = [
    Document(
        id="notes/流式块解剖.md#L26-L31",
        page_content="流式块里 delta.content 是增量文本，choices[0].delta 里还可能带 reasoning 内容。",
        metadata={
            "source": "notes/流式块解剖.md",
            "line_start": 26,
            "line_end": 31,
        },
    ),
    Document(
        id="notes/流式块解剖.md#L48-L52",
        page_content="流式结束后要检查 finish_reason；length 说明被截断，不是内容错误。",
        metadata={
            "source": "notes/流式块解剖.md",
            "line_start": 48,
            "line_end": 52,
        },
    ),
]

# 假天气：行动工具按自己的 dict schema 返回，和知识工具的证据列表形状不同。
FAKE_WEATHER = {"city": "上海", "temperature_c": 25, "condition": "晴"}


def say(text: str = "") -> None:
    """打印一行；不传参数时只输出一个空行。"""
    print(text)


def build_grounded_messages(
    question: str, evidence: list[Document]
) -> list[dict[str, str]]:
    """组装回答阶段的 messages：system 要求只输出 JSON，user 给问题与证据。"""
    system = (
        "只能依据本批证据回答；缺少所问事实时输出资料不足，不凭常识补。"
        "只输出 JSON，恰有 status、answer、cited_ids 三键；"
        "status 为 answered 或 insufficient；answered 至少引用一个本批证据 id；"
        "insufficient 的 cited_ids 为 []。"
    )
    payload = {
        "question": question,
        "evidence": [
            {
                "id": chunk.id,
                "source": chunk.metadata["source"],
                "line_start": chunk.metadata["line_start"],
                "line_end": chunk.metadata["line_end"],
                "text": chunk.page_content,
            }
            for chunk in evidence
        ],
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def run_loop(branch: str) -> dict[str, object]:
    """跑工具循环；返回证据池、停止原因与循环里最后一次正文（日常回答时它就是答案）。"""
    evidence: list[Document] = []
    messages: list[dict[str, object]] = [
        {
            "role": "system",
            "content": "日常问题直接回答或调用行动工具；笔记问题先调用知识工具。",
        },
        {"role": "user", "content": QUESTION},
    ]
    say(
        "  模型可见工具：search_notes（MCP 知识工具，结果进证据池）、"
        "get_weather（行动工具，只回填观察）"
    )
    last_content = None
    stop_reason = "max_steps"
    for step in range(1, MAX_STEPS + 1):
        # 脚本化假模型：D 分支查天气后直接回答；A 分支检索后给草稿；B 分支每轮都点单。
        has_tool = any(item["role"] == "tool" for item in messages)
        if branch == "d":
            if not has_tool:
                call = {
                    "id": f"call_{step}",
                    "name": "get_weather",
                    "arguments": {"city": "上海"},
                }
                messages.append(
                    {"role": "assistant", "content": None, "tool_calls": [call]}
                )
                say(f"  第 {step} 轮：模型输出 tool_calls（日常问题：查天气）")
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(FAKE_WEATHER, ensure_ascii=False),
                    }
                )
                say(
                    "       宿主执行行动工具，回填 "
                    f"{json.dumps(FAKE_WEATHER, ensure_ascii=False)}"
                )
                say("       行动工具结果不进证据池；它按自己的 dict schema 返回")
                continue
            last_content = "上海今天 25℃，晴。（依据天气工具结果，不是笔记）"
            messages.append({"role": "assistant", "content": last_content})
            stop_reason = "model_stop"
            say(f"  第 {step} 轮：模型输出 content（最终自然语言回答）：{last_content}")
            break
        if branch == "b" or not has_tool:
            call = {
                "id": f"call_{step}",
                "name": "search_notes",
                "arguments": {"query": QUESTION},
            }
            messages.append(
                {"role": "assistant", "content": None, "tool_calls": [call]}
            )
            say(f"  第 {step} 轮：模型输出 tool_calls（知识工具：查笔记）")
            evidence.extend(EVIDENCE)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(
                        [
                            {
                                "id": chunk.id,
                                "source": chunk.metadata["source"],
                                "line_start": chunk.metadata["line_start"],
                                "line_end": chunk.metadata["line_end"],
                                "text": chunk.page_content,
                            }
                            for chunk in EVIDENCE
                        ],
                        ensure_ascii=False,
                    ),
                }
            )
            say(
                f"       宿主执行知识工具并回填 {len(EVIDENCE)} 条证据；"
                f"证据池去重后 {len(dedupe(evidence))} 条"
            )
            continue
        last_content = "我查到了，delta.content 是增量文本。（循环里的草稿）"
        messages.append({"role": "assistant", "content": last_content})
        stop_reason = "model_stop"
        say(f"  第 {step} 轮：模型输出 content（停止点单）：{last_content}")
        break
    return {
        "evidence": dedupe(evidence),
        "stop_reason": stop_reason,
        "last_content": last_content,
    }


def dedupe(evidence: list[Document]) -> list[Document]:
    """按 id 去重，保留第一次出现的片段；返回新列表。"""
    seen: set[str] = set()
    result: list[Document] = []
    for chunk in evidence:
        if chunk.id not in seen:
            seen.add(chunk.id)
            result.append(chunk)
    return result


def answer_stage(
    evidence: list[Document],
    *,
    spoof_first: bool = False,
) -> dict[str, object]:
    """回答阶段：另起一次不带工具的调用，校验 JSON；失败重试一次。"""
    if not evidence:
        say("  证据池为空：不发回答请求，直接返回资料不足（0 次调用）")
        return {"status": "refused", "reason": "no_evidence"}
    messages = build_grounded_messages(QUESTION, evidence)
    say("  宿主另起回答调用：messages 里只有问题与证据，没有 tools")
    say(f"  user 消息前 80 字：{messages[1]['content'][:80]}…")
    for attempt in (1, 2):
        # 脚本化假模型：第一次故意给伪造引用，第二次按证据给正确引用。
        if spoof_first and attempt == 1:
            raw = json.dumps(
                {
                    "status": "answered",
                    "answer": "可以看 README。",
                    "cited_ids": ["notes/流式块解剖.md#L999-L1000"],
                },
                ensure_ascii=False,
            )
        else:
            raw = json.dumps(
                {
                    "status": "answered",
                    "answer": "delta.content 是增量文本。",
                    "cited_ids": [evidence[0].id],
                },
                ensure_ascii=False,
            )
        say(f"  第 {attempt} 次回答输出：{raw}")
        try:
            checked = check_grounded_reply(raw, evidence)
        except ValueError as error:
            say(f"  宿主校验失败：ValueError（{error}）")
            if attempt == 1:
                say("  宿主带错误重试一次（把失败原因告诉模型，要求只依据证据重答）")
                continue
            say("  两次都失败：记录失败 trace，不把未校验回答展示给用户")
            return {"status": "failed", "reason": "validation"}
        say(f"  宿主校验通过：{checked}")
        citations = [
            f"{chunk.metadata['source']}:{chunk.metadata['line_start']}-{chunk.metadata['line_end']}"
            for chunk in evidence
            if chunk.id in checked["cited_ids"]
        ]
        say("  上面这行 JSON 只在宿主内部；用户看到的是下面这一行：")
        say(f"  展示给用户：{checked['answer']}（依据：{'、'.join(citations)}）")
        return {"status": "shown", "checked": checked, "citations": citations}
    return {"status": "failed", "reason": "unreachable"}


def run_case(
    title: str, branch: str, *, spoof_first: bool = False, mode: str = "grounded"
) -> None:
    """跑一个分支：循环 → 按回答模式决定是否做接地校验，并打印检查对象。"""
    say("\n" + "=" * 72)
    say(title)
    say("=" * 72)
    loop_result = run_loop(branch)
    say(
        f"  循环结束：stop_reason={loop_result['stop_reason']}，"
        f"证据池 {len(loop_result['evidence'])} 条，"
        f"最后一次正文={loop_result['last_content']!r}"
    )
    if mode == "plain":
        say("  证据池为空 → 不进入笔记回答阶段、不产生 JSON；")
        say("  直接展示模型最终自然语言（trace 里 answer_mode=plain）：")
        say(f"  展示给用户：{loop_result['last_content']}")
        return
    say("  → 证据池非空，进入笔记回答阶段")
    outcome = answer_stage(loop_result["evidence"], spoof_first=spoof_first)
    say(f"  本分支结果：{outcome['status']}")


def main() -> None:
    """先讲清两种回答模式，再跑四个分支，最后总结。"""
    say("疑问：模型调用完知识工具，要么直接给答案，要么继续调工具；")
    say("宿主计划里的「检查 JSON status」到底检查哪一次输出？")
    say("答案：日常问题直接自然语言回答，没有 JSON；")
    say("      笔记问题才在循环结束后另起一次回答调用，校验引用再渲染。")
    say("注意：演示里打印的 JSON 是笔记回答的内部协议，不是用户看到的最终答案；")
    say("      用户看到的是宿主渲染后的自然语言 + 文件:行号。")
    say("本演示 0 次真实模型调用，四种分支各跑一遍。")

    run_case("分支 A：笔记问题——模型检索一次后直接给正文（草稿）", "a")
    say("\n  注意：上面那行「草稿」没有展示给用户。宿主用它只判断「模型想停了」。")

    run_case("分支 B：笔记问题——模型一直调工具，撞到 max_steps", "b")

    run_case("分支 C：笔记回答引用伪造，宿主重试一次", "a", spoof_first=True)

    run_case("分支 D：日常问题（天气）——直接自然语言回答", "d", mode="plain")

    say("\n" + "=" * 72)
    say("结论")
    say("=" * 72)
    say(
        "  1. 循环里模型只有两种输出：tool_calls（没有答案）或 content（停止信号 + 正文）。"
    )
    say("  2. 日常问题：行动工具结果按自己的 dict schema 回填，不进证据池；")
    say("     模型最后那段正文就是最终回答，不产生 JSON、不校验引用。")
    say("  3. 笔记问题：知识工具结果进证据池；模型停止点单后，宿主另起一次")
    say("     不带 tools、只输出 JSON 的调用，校验引用后再渲染成自然语言。")
    say("  4. 所以不存在「所有回答都变 JSON」：只有笔记回答走校验；")
    say("     日常回答就是普通自然语言，工具返回结构也各随各的工具。")
    say(
        "  5. 步数上限/重复停止时：证据池非空仍走笔记回答阶段；空则直接展示已有回答或说资料不足。"
    )


if __name__ == "__main__":
    main()
