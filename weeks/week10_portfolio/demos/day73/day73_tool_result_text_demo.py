"""Day73 辅助演示：看一眼 search_notes 的 result 到底长什么样，以及怎么拆。

运行（仓库根目录，0 次模型调用、不起子进程）：

    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day73\\day73_tool_result_text_demo.py

这个演示只做三件事，都是只读的：
1. 调一次 search_notes，打印 result 的字段（is_error、content 块数）；
2. 打印每一块 TextContent 的 text（缩进 JSON）；
3. 打印宿主看到的拼接文本（tool_result_text 的结果），并用
   JSONDecoder.raw_decode 逐个扫出对象，演示「多个 JSON 拼在一段文本里」怎么拆。

它不是 answer.py 的答案：收不收进证据池、去重、编号，仍按题目说明自己实现。
"""

import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from mcp import Client

from projects.mcp_server.server import mcp
from projects.personal_agent.tools import tool_result_text

KEYWORD = "函数"
LIMIT = 3


async def main() -> None:
    """调工具、打印 result 形状、扫描拼接文本里的 JSON 对象。"""
    async with Client(mcp) as session:
        result = await session.call_tool(
            "search_notes", {"keyword": KEYWORD, "limit": LIMIT}
        )

    print("=" * 72)
    print(f"keyword={KEYWORD!r} limit={LIMIT}")
    print(f"result.is_error = {result.is_error}")
    print(f"type(result.content) = {type(result.content).__name__}")
    print(f"len(result.content) = {len(result.content)}  （几个命中就有几块）")
    print()
    for index, block in enumerate(result.content):
        print(
            f"--- content[{index}]：{type(block).__name__}，text 长度 {len(block.text)} ---"
        )
        print(block.text)
        print()

    joined = tool_result_text(result)
    print("=" * 72)
    print("宿主把各块 text 用换行拼成一个字符串，交给 collect_evidence。")
    print(f"拼接后长度：{len(joined)} 字符")
    print("前 200 个字符的 repr（\\n 会显示成换行符）：")
    print(repr(joined[:200]))
    print()

    print("=" * 72)
    print("扫描拼接文本：每遇到一个 {，就从这个位置解析一个 JSON 对象")
    decoder = json.JSONDecoder()
    index = 0
    count = 0
    while True:
        start = joined.find("{", index)
        if start == -1:
            break
        try:
            obj, end = decoder.raw_decode(joined, start)
        except json.JSONDecodeError as error:
            print(f"  跳过坏片段（{error}），从下一个字符继续")
            index = start + 1
            continue
        count += 1
        print(
            f"  第 {count} 个对象：source={obj['source']!r} "
            f"line={obj['line']} text={obj['text'][:40]!r}…"
        )
        index = end

    print(f"共解析出 {count} 个对象。")
    print()

    print("=" * 72)
    print("把过程放慢：两个对象拼在一起，逐步看 index / start / end")
    sample = (
        '{"source":"a.md","line":1,"text":"甲"}{"source":"b.md","line":2,"text":"乙"}'
    )
    print(f"样例文本（{len(sample)} 字符，没有换行）：")
    print(sample)
    try:
        json.loads(sample)
    except json.JSONDecodeError as error:
        print(f"json.loads(整段) 失败：{error}")
    print()

    decoder = json.JSONDecoder()
    index = 0
    step = 0
    while True:
        step += 1
        start = sample.find("{", index)
        print(f"第 {step} 轮：index={index}，find('{{', {index}) -> start={start}")
        if start == -1:
            print("  找不到 {，循环结束")
            break
        obj, end = decoder.raw_decode(sample, start)
        print(f"  raw_decode(sample, {start}) -> 对象={obj}，end={end}")
        print(f"  下一个 index = end = {end}，从第 {end} 个字符继续")
        index = end
    print()

    print("这就是 collect_evidence 的输入：一段文本、若干对象，不是现成的列表。")


if __name__ == "__main__":
    asyncio.run(main())
