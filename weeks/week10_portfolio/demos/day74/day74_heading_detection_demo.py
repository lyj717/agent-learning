"""Day74 小演示：怎么判断一行是不是标题行，heading 里填什么（0 次模型调用）。

用途：在写 chunk_heading 之前，把两件事看清楚：
1. 标题行的判定：行首 1～6 个 #、紧跟空白和标题文字，且在代码围栏外；
2. heading 不是当前标题本身，而是「从顶层到当前标题」的完整路径（用 " > " 连接）。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day74\\day74_heading_detection_demo.py
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
NOTES = REPO_ROOT / "notes/python-notes.md"
HEADING = re.compile(r"^(#{1,6})[ \t]+([^ \t].*?)[ \t]*$")


def scan(lines: list[str]) -> tuple[list[bool], list[bool], list[str]]:
    """逐行判断「是否在围栏内」「是否标题行」，并算每行所属的标题路径。

    返回 (in_fence, is_heading, heading_path)，三个列表长度都等于 lines。
    """
    in_fence: list[bool] = []
    is_heading: list[bool] = []
    paths: list[str] = []
    stack: list[tuple[int, str]] = []
    fence = False
    for line in lines:
        if line.lstrip().startswith("```"):
            fence = not fence
            in_fence.append(False)
            is_heading.append(False)
            paths.append(" > ".join(title for _level, title in stack))
            continue
        in_fence.append(fence)
        match = None if fence else HEADING.match(line)
        if match:
            level = len(match.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, match.group(2)))
        is_heading.append(bool(match))
        paths.append(" > ".join(title for _level, title in stack))
    return in_fence, is_heading, paths


def part_one_manual() -> None:
    """用一组手写行演示判定，尤其是围栏和「像标题但不是」的反例。"""
    print("=" * 72)
    print("第 1 节：手写样本，逐行看判定")
    print("=" * 72)
    lines = [
        "# 顶层标题",
        "正文，不是标题。",
        "## 二级标题",
        "### 三级标题",
        "```python",
        "# 这不是标题：在围栏里",
        "```",
        "## 围栏后的标题",
        "#没空格，不是标题",
        "####### 七个 #，不是标题",
        "#",
        "# 前后有空格也能认",
    ]
    in_fence, is_heading, paths = scan(lines)
    for index, line in enumerate(lines, start=1):
        print(
            f"{index:>2}. {line!r:<32} "
            f"围栏内={in_fence[index - 1]!s:<5} "
            f"标题={is_heading[index - 1]!s:<5} "
            f"路径={paths[index - 1]!r}"
        )
    print("\n要点：```` ```python`` 只切换围栏状态；围栏里的 # 注释不算标题；")
    print("      `#没空格`、`#######`（7 个）、只有 `#` 都不是标题。\n")


def part_two_real_file() -> None:
    """在真实笔记里列出所有标题行、行号与完整路径。"""
    print("=" * 72)
    print("第 2 节：真实笔记 notes/python-notes.md 的标题行")
    print("=" * 72)
    lines = NOTES.read_text(encoding="utf-8").splitlines()
    _in_fence, is_heading, paths = scan(lines)
    for index, line in enumerate(lines, start=1):
        if is_heading[index - 1]:
            print(f"第 {index:>3} 行  {line:<28} → heading 路径: {paths[index - 1]!r}")
    print()


def part_three_blocks() -> None:
    """模拟几个块起点，说明 heading 该填「起点所在路径」而不是「当前标题」。"""
    print("=" * 72)
    print("第 3 节：如果块从这些行开始，heading 填什么")
    print("=" * 72)
    lines = NOTES.read_text(encoding="utf-8").splitlines()
    _in_fence, _is_heading, paths = scan(lines)
    for line_no in (1, 10, 15, 20, 24, 45, 67, 113):
        print(f"块起点第 {line_no:>3} 行  heading 应填 {paths[line_no - 1]!r}")
    print("\n说明：第 1 行本身就是标题，所以第一块 heading 是 'Python 学习笔记'；")
    print(
        "      第 15 行在 '### 字符串与输出' 前，它的路径是上一节 '我要干什么 → 用什么'，"
    )
    print("      注意路径包含顶层标题，且用 ' > ' 连接。\n")


def part_four_stack_trace() -> None:
    """逐行打印栈的变化：谁被弹出、压入了什么、这一行的路径是什么。"""
    print("=" * 72)
    print("第 4 节：栈是怎么变的（每一行的 level / 弹出 / 栈 / 路径）")
    print("=" * 72)
    lines = [
        "# 顶层",
        "正文",
        "## 二级 A",
        "### 三级",
        "正文",
        "## 二级 B",
        "# 另一个顶层",
    ]
    stack: list[tuple[int, str]] = []
    fence = False
    for index, line in enumerate(lines, start=1):
        match = None if fence else HEADING.match(line)
        popped: list[str] = []
        level: int | None = None
        if match:
            level = len(match.group(1))
            while stack and stack[-1][0] >= level:
                popped.append(stack.pop()[1])
            stack.append((level, match.group(2)))
        path = " > ".join(title for _level, title in stack)
        print(
            f"{index:>2}. {line!r:<12} level={level!s:<4} "
            f"弹出={popped!s:<16} 栈={[title for _level, title in stack]!s:<34} "
            f"路径={path!r}"
        )
    print("\n规律：遇到同级或更高级的标题，先把旧的弹出，再压入自己；")
    print("      所以路径永远只剩「当前标题 + 它的祖先」。\n")


def main() -> int:
    """依次打印五节内容，帮助写 chunk_heading 前对齐判定口径。"""
    print("这个演示回答两个问题：什么算标题行？heading 里填什么？")
    print("它不写 chunk_heading，也不调用模型。\n")
    part_one_manual()
    part_two_real_file()
    part_three_blocks()
    part_four_stack_trace()
    print("看完后：打开 projects/notes_rag/chunking.py，按 docstring 的 7 条规则实现。")
    return 0


if __name__ == "__main__":
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    raise SystemExit(main())
