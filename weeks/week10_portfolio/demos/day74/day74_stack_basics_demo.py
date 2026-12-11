"""Day74 前置演示：栈和「标题路径」的关系（0 次模型调用）。

如果没接触过栈，先跑这份。它讲三件事：
1. 栈就是列表，只从末尾加（append）、从末尾取（pop）、看末尾（[-1]）；
2. 用它保存「当前标题 + 它的祖先」，遇到新标题时弹掉同级/更深的旧标题；
3. 不想用栈也可以：用「级别 → 标题」的字典，删掉更深的键，效果一样。

运行（仓库根目录）：
    .venv\\Scripts\\python.exe -B -X utf8 weeks\\week10_portfolio\\demos\\day74\\day74_stack_basics_demo.py
"""

import re

HEADING = re.compile(r"^(#{1,6})[ \t]+([^ \t].*?)[ \t]*$")


def part_one_stack_basics() -> None:
    """用「撤销操作」演示 append / [-1] / pop，都是列表自带的。"""
    print("=" * 72)
    print("第 1 节：栈就是列表，只用三个动作")
    print("=" * 72)
    stack: list[str] = []
    print("初始：", stack)
    for task in ["打开文件", "写第一段", "写第二段"]:
        stack.append(task)
        print(f"append({task!r}) 后：{stack}  （栈顶 = {stack[-1]!r}）")
    removed = stack.pop()
    print(f"pop() 拿走 {removed!r}，剩下：{stack}")
    removed = stack.pop()
    print(f"pop() 拿走 {removed!r}，剩下：{stack}")
    print("\nappend = 压入；pop = 弹出并返回末尾；stack[-1] = 只看末尾不弹出。")


def part_two_heading_stack() -> None:
    """用标题行演示：什么时候弹、弹完路径是什么。"""
    print("\n" + "=" * 72)
    print("第 2 节：标题路径就是「当前标题 + 祖先」")
    print("=" * 72)
    lines = ["# 顶层", "正文", "## 二级 A", "### 三级", "## 二级 B"]
    stack: list[tuple[int, str]] = []
    for line in lines:
        match = HEADING.match(line)
        popped: list[str] = []
        if match:
            level = len(match.group(1))
            title = match.group(2)
            while stack and stack[-1][0] >= level:
                popped.append(stack.pop()[1])
            stack.append((level, title))
        path = " > ".join(title for _level, title in stack)
        print(
            f"行={line!r:<10} 弹出={popped!s:<14} "
            f"栈={[title for _level, title in stack]!s:<24} 路径={path!r}"
        )
    print("\n为什么弹：同级是兄弟（替换），更深的是上一节的子节（不属于新节）。")


def part_three_dict_alternative() -> None:
    """不用栈：字典记「级别 → 标题」，新标题来时删更深级别的键。"""
    print("\n" + "=" * 72)
    print("第 3 节：不用栈，用字典（结果相同）")
    print("=" * 72)
    lines = ["# 顶层", "正文", "## 二级 A", "### 三级", "## 二级 B"]
    current: dict[int, str] = {}
    for line in lines:
        match = HEADING.match(line)
        if match:
            level = len(match.group(1))
            title = match.group(2)
            current[level] = title
            for deeper in [key for key in current if key > level]:
                del current[deeper]
        path = " > ".join(current[key] for key in sorted(current))
        print(f"行={line!r:<10} 字典={current!s:<30} 路径={path!r}")
    print("\n字典里留下的也正好是「当前标题 + 祖先」；两种写法挑一种能讲清的。")


def main() -> int:
    """依次打印三节，补齐「栈」这个前置。"""
    print("这个演示只讲栈/字典，不写 chunk_heading。\n")
    part_one_stack_basics()
    part_two_heading_stack()
    part_three_dict_alternative()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
