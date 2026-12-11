"""Day74 前置演示：正则表达式入门（0 次模型调用）。

如果没接触过正则，先跑这份。它只讲三件事：
1. `re.match(模式, 文本)` 是什么、返回什么；
2. 怎么用括号把「# 的个数」和「标题文字」分别取出来；
3. 不用正则也能判断标题行（两种写法结果一致）。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day74\\day74_regex_basics_demo.py
"""

import re

# 这个模式就是「标题行」的规则：
# ^          从头开始
# (#{1,6})   1～6 个 #，括号把它捕获成第 1 组
# [ \t]+     至少一个空格或制表符
# ([^ \t].*?) 标题文字：第一个字符不能是空白，括号捕获成第 2 组
# [ \t]*$    允许结尾有空格，然后到行尾
HEADING = re.compile(r"^(#{1,6})[ \t]+([^ \t].*?)[ \t]*$")


def heading_no_regex(line: str) -> tuple[int, str] | None:
    """只看这一行本身：是标题返回 (级别, 标题文字)，否则返回 None。

    注意：它不知道「这一行在不在代码围栏里」——围栏是跨行的状态，
    由扫描循环的 in_fence 变量负责，见第 3 节的 scan_no_regex。
    """
    text = line.lstrip()
    if not text.startswith("#"):
        return None
    level = len(text) - len(text.lstrip("#"))
    if not 1 <= level <= 6:
        return None
    rest = text[level:]
    if not rest or rest[0] not in " \t":
        return None
    title = rest.strip()
    if not title:
        return None
    return level, title


def part_one_match_basics() -> None:
    """先看 match 对象和 group：匹配失败是 None，成功才有 group。"""
    print("=" * 72)
    print("第 1 节：re.match 返回什么")
    print("=" * 72)
    print("模式：", HEADING.pattern)
    samples = ["# Python 学习笔记", "## 我要干什么", "### 字符串与输出"]
    for line in samples:
        match = HEADING.match(line)
        print(f"\n文本：{line!r}")
        print("  match 是 None 吗？", match is None)
        print("  match.group(0) 整个匹配：", match.group(0))
        print("  match.group(1) 第 1 组（# 的个数）：", match.group(1))
        print("  match.group(2) 第 2 组（标题文字）：", match.group(2))
        print("  len(match.group(1)) = 级别：", len(match.group(1)))
    print("\n匹配失败时：")
    bad = "#没空格"
    print(f"  文本：{bad!r}  match：{HEADING.match(bad)!r}（None 表示不是标题）")


def part_two_bad_examples() -> None:
    """把「像标题但不是」的几种情况跑一遍，确认返回 None。"""
    print("\n" + "=" * 72)
    print("第 2 节：这些都不是标题")
    print("=" * 72)
    samples = [
        "#没空格",
        "####### 七个 #",
        "#",
        "#   ",
        "正文里的 # 不是行首",
    ]
    for line in samples:
        print(f"{line!r:<28} → {HEADING.match(line)!r}")


def scan_no_regex(lines: list[str]) -> list[tuple[str, tuple[int, str] | None]]:
    """带围栏状态的扫描：围栏内的行一律返回 None，不交给 heading_no_regex。

    这演示了「单行判定」和「跨行围栏」要分开：函数只判断一行，
    围栏状态由扫描循环维护。
    """
    results: list[tuple[str, tuple[int, str] | None]] = []
    in_fence = False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            results.append((line, None))
            continue
        results.append((line, None if in_fence else heading_no_regex(line)))
    return results


def part_three_without_regex() -> None:
    """不用正则的等价写法：只用字符串方法，效果一样。"""
    print("\n" + "=" * 72)
    print("第 3 节：不用正则也能写（两种结果对照）")
    print("=" * 72)
    samples = [
        "# Python 学习笔记",
        "## 我要干什么",
        "### 字符串与输出",
        "#没空格",
        "####### 七个 #",
        "# ",
        "正文",
    ]
    for line in samples:
        with_regex = HEADING.match(line)
        regex_result = None
        if with_regex:
            regex_result = (len(with_regex.group(1)), with_regex.group(2))
        print(
            f"{line!r:<28} 正则={regex_result!s:<16} "
            f"字符串方法={heading_no_regex(line)!s}"
        )
    print("\n结论：正则不是必须的；哪种看得懂就用哪种，只要判定规则一致。")
    print("     围栏内不标题这件事不在正则里，是扫描时用 fence 变量控制的。\n")
    print("带围栏状态的扫描示例（围栏内的 # 不交给单行判定）：")
    demo_lines = ["## 正常标题", "```python", "# 围栏里的注释", "```", "### 围栏后"]
    for line, result in scan_no_regex(demo_lines):
        print(f"  {line!r:<20} → {result}")


def main() -> int:
    """依次打印三节，补齐「正则」这个前置。"""
    print("这个演示只讲正则和 match，不写 chunk_heading。\n")
    part_one_match_basics()
    part_two_bad_examples()
    part_three_without_regex()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
