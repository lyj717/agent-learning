# `chunk_heading` 骨架与分步验收（AI 提供的结构参考，不含实现）

按仓库分工，`chunk_heading` 的实现要你自己写；这份文件只给**结构、契约和期望输出**，
不提供可运行代码。目标是把 `chunking.py` 里混在一起的东西拆成三块，每块单独能验证。

## 1. 三段结构

把 `chunk_heading` 拆成三个小函数（名字可以改，职责不要混）：

```python
def _find_heading(line: str) -> tuple[int, str] | None:
    """只看这一行：是标题返回 (级别, 标题文字)，不是返回 None。

    不处理代码围栏——围栏是跨行状态，由 _scan 负责。
    """
    ...


def _scan(lines: list[str]) -> tuple[list[int | None], list[str]]:
    """扫一遍全文，返回 (levels, paths)。

    levels[i]：第 i+1 行是标题则存 1～6 的级别，否则 None；
    paths[i] ：第 i+1 行所属的完整标题路径（" > " 连接），无标题时为 ""。
    要求 len(levels) == len(paths) == len(lines)。
    """
    ...


def _build_chunks(
    lines: list[str],
    levels: list[int | None],
    paths: list[str],
    source: str,
    max_lines: int,
) -> list[Document]:
    """按 levels / paths 切块；每块四键 metadata，id 用起止行号拼。"""
    ...
```

`chunk_heading` 本身只做三件事：校验 `max_lines`、遍历 `documents`、
`paths = _scan(lines)` 后调 `_build_chunks`。

## 2. 每段怎么单独验证

### `_find_heading`

```text
"# A"          → (1, "A")
"## B"         → (2, "B")
"### C "       → (3, "C")
"#没空格"      → None
"####### 七个" → None
"#   "         → None
"正文"         → None
"  # 缩进"     → None   # 行首不是 #，检查器也不认
```

在 `chunking.py` 里临时 `if __name__ == "__main__":` 打印这组，确认完删掉。

### `_scan`

准备一份 12 行的小例子（就是题目说明里那条围栏例子）：

```text
 1  # A
 2  正文1
 3  ## B
 4  正文2
 5  ### C
 6  正文3
 7  ```python
 8  # 不是标题
 9  ```
10  ## D
11  正文4
12  正文5
```

期望：

| 行 | levels | paths |
|---|---|---|
| 1 | 1 | `A` |
| 2 | None | `A` |
| 3 | 2 | `A > B` |
| 4 | None | `A > B` |
| 5 | 3 | `A > B > C` |
| 6 | None | `A > B > C` |
| 7 | None | `A > B > C` |
| 8 | None | `A > B > C` |
| 9 | None | `A > B > C` |
| 10 | 2 | `A > D` |
| 11 | None | `A > D` |
| 12 | None | `A > D` |

验证点：`len(levels) == len(paths) == 12`；第 8 行是围栏内，`levels[7] is None`
但 `paths[7]` 仍是 `A > B > C`；第 10 行 `##` 把 `C` 和 `B` 都替换掉，路径变 `A > D`。

### `_scan` 的路径怎么处理（栈的逐行 trace）

`paths[i]` 的定义：**处理完第 i+1 行之后**，标题栈里各级标题用 `" > "` 连起来。
所以不是「这一行是不是标题」，而是「这一行读完后，我正在哪个小节里」。

维护三样东西：`in_fence`（布尔）、`stack`（`list[tuple[int, str]]`，元素是
`(级别, 标题)`）、以及每行一个 `levels` / `paths` 记录。

12 行例子的逐行动作：

| 行 | 内容 | 这一行做什么 | 栈（级别,标题） | 当前路径 |
|---|---|---|---|---|
| 1 | `# A` | 标题 (1, A)：栈空，直接压入 | `[(1,A)]` | `A` |
| 2 | 正文1 | 非标题，不动栈 | `[(1,A)]` | `A` |
| 3 | `## B` | 标题 (2, B)：弹掉 `>=2` 的（无），压入 | `[(1,A),(2,B)]` | `A > B` |
| 4 | 正文2 | 非标题 | `[(1,A),(2,B)]` | `A > B` |
| 5 | `### C` | 标题 (3, C)：弹掉 `>=3` 的（无），压入 | `[(1,A),(2,B),(3,C)]` | `A > B > C` |
| 6 | 正文3 | 非标题 | 同上 | `A > B > C` |
| 7 | ` ```python ` | 围栏行：翻转 `in_fence=True`；不是标题 | 同上 | `A > B > C` |
| 8 | `# 不是标题` | 在围栏内：**不认标题**，不动栈 | 同上 | `A > B > C` |
| 9 | ` ``` ` | 围栏行：翻转 `in_fence=False`；不是标题 | 同上 | `A > B > C` |
| 10 | `## D` | 标题 (2, D)：弹掉 `>=2` 的 C、B，压入 D | `[(1,A),(2,D)]` | `A > D` |
| 11 | 正文4 | 非标题 | `[(1,A),(2,D)]` | `A > D` |
| 12 | 正文5 | 非标题 | `[(1,A),(2,D)]` | `A > D` |

四条分支，每行只走一条、只 append 一次：

1. **围栏行**（行首是 ```）：只翻转 `in_fence`，`levels.append(None)`，
   `paths.append(当前路径)`。注意围栏行本身不是标题，路径要沿用，不能 append `None`。
2. **围栏内的普通行**：即使以 `#` 开头也不当标题，`levels.append(None)`，
   `paths.append(当前路径)`。
3. **围栏外的标题行**：先 `while stack and stack[-1][0] >= level: stack.pop()`，
   再 `stack.append((level, title))`；`levels.append(level)`，
   `paths.append(" > ".join(title for _, title in stack))`。
4. **其他行**：`levels.append(None)`，`paths.append(当前路径)`。

三个容易错的地方：

- **同级标题替换、不是追加**：`## B` 后面来 `## D`，B 要弹掉，路径是 `A > D`，
  不是 `A > B > D`。所以弹栈条件是 `>= level`，不是 `> level`。
- **不补齐缺失级别**：`# A` 后直接来 `### C`，栈是 `[(1,A),(3,C)]`，路径
  `A > C`，不要凭空造一个 B。
- **围栏里的 `#` 是正文**：第 8 行如果认成标题，栈和路径都会错。

先拿 5 行小例子验证（不含围栏）：

```text
1  # A
2  text
3  ## B
4  more
5  正文
```

期望 `levels == [1, None, 2, None, None]`，
`paths == ["A", "A", "A > B", "A > B", "A > B"]`。

写 `_scan` 时可以先只处理「标题 + 普通行」两条分支，跑通 5 行例子；确认
`len(levels) == len(paths) == len(lines)` 后，再补围栏两条分支，跑 12 行例子。

### `_build_chunks`

用上面的 12 行 + `max_lines=40`，期望 4 块：

| 块 | 行 | heading |
|---|---|---|
| 1 | 1-2 | `A` |
| 2 | 3-4 | `A > B` |
| 3 | 5-9 | `A > B > C` |
| 4 | 10-12 | `A > D` |

再用 7 行、只有一个标题、`max_lines=3` 的例子验证截断：

```text
1 # 只有一节
2 a
3 b
4 c
5 d
6 e
7 f
```

期望 3 块：1-3、4-6、7-7，heading 都是 `只有一节`。

验证点：第 i 行是标题 → 上一块到 i-1 结束、新块从 i 开始；块长不超过 `max_lines`；
最后一块到文末；`page_content` 等于原行用 `\n` 连接。

## 3. 最后再跑整体检查

```powershell
.venv\Scripts\python.exe -B -X utf8 -m projects.notes_rag.check_day74
```

只看第 3 段，它会逐块报行号、标题路径、id 的问题。`chunking.py` 能 import 之后
再来跑；现在文件里还有语法没补完，检查器会报 `IndentationError`，属正常。

## 4. 建议顺序

1. 先只实现 `_find_heading`，用第 2 节第一组样例验证；
2. 再实现 `_scan`，用 12 行例子对比上表（先打印前 12 项）；
3. 最后实现 `_build_chunks`，先跑 4 块的小例子，再跑截断例子；
4. 三段都对后，再跑 `check_day74` 第 3 段。

哪一段卡住，把那一小段和打印输出发来，只对那一段。
