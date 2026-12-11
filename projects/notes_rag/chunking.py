"""Day74 语义切块：按 Markdown 标题/小节切块（学员实现）。

为什么需要它：旧切块按固定 8 行、重叠 2 行切，切点可能落在小节中间；Week05 的
top1 命中了错误片段、答案在 top2，说明切块边界和行号还有收益空间。按标题切块
还能让每个片段带「标题路径」，引用与按标题过滤都更方便。

实现拆成三步，先逐段验证，最后再跑 check_day74 第 3 段：
    _find_heading → _scan → _build_chunks → chunk_heading
结构、样例输出和验证顺序见
weeks/week10_portfolio/demos/day74/day74_chunk_heading_骨架.md。

规则（验收按这些规则检查）：
1. 标题行：行首是 1～6 个 `#`，紧跟一个空格和标题文字；代码围栏（```）内部
   的行不算标题。代码围栏按行首是否以 ``` 开头判断，进入/退出围栏。
2. 每个块的起始行：
   - 全文第一块从第 1 行开始（即使前面是没有标题的前言）；
   - 之后每遇到一个标题行，开始一个新块。
3. 一段从块起点到下一个标题行之前（或文末）结束；若这段超过 max_lines 行，
   在 max_lines 处截断，下一块从上一块末行的下一行继续，直到该段结束。
4. 块与块不重叠，所有行都要被覆盖；块号按全文顺序。
5. metadata 恰有 source、line_start、line_end、heading 四个键：
   - source：全文的 metadata["source"]，如 "notes/python-notes.md"；
   - line_start / line_end：1 起、闭区间、真实原文行号；
   - heading：块起点所属标题路径，用 " > " 连接各级标题，如
     "函数 > 默认参数"；块起点在第一行且第一行不是标题时，heading 为 ""。
6. id 为 f"{source}#L{line_start}-L{line_end}"，与旧切块格式一致。
7. page_content 是这些原行用 "\n" 连接，不额外加行号。

边界：
- 空输入返回 []；max_lines 必须是正整数，否则抛 ValueError。
- 不修改传入的全文；不按内容去重；不做长度之外的语义合并。
"""

from langchain_core.documents import Document


def _find_heading(line: str) -> tuple[int, str] | None:
    """判断一行是不是 Markdown 标题。

    参数 line（str）：原文的一行，不含换行符。
    返回（tuple[int, str] | None）：是标题返回 (级别, 标题文字)；
        不是标题返回 None。
    规则：行首恰好 1～6 个 #，紧跟一个空格，后面还有非空文字；
        行首有缩进、7 个 #、# 后无空格都算不是标题。
    注意：代码围栏是跨行状态，这个函数只负责单行，不处理围栏。
    """

    if not line.startswith("#"):
        return None
    level = len(line) - len(line.lstrip("#"))
    if not 1 <= level <= 6:
        return None
    rest = line[level:]
    if not rest or rest[0] not in " \t":
        return None
    title = rest.strip()
    if not title:
        return None
    return level, title


def _scan(lines: list[str]) -> tuple[list[int | None], list[str]]:
    """扫一遍全文，得到每行的标题级别和所属标题路径。

    参数 lines（list[str]）：全文 splitlines() 的结果。
    返回（tuple[list[int | None], list[str]]）：(levels, paths)，
        两者长度都等于 len(lines)。
        levels[i]：第 i+1 行是标题时存 1～6，否则 None；
        paths[i] ：第 i+1 行所属的完整标题路径，用 " > " 连接各级标题；
            没有标题时为空字符串（块起点在第一行且第一行不是标题时
            heading 为 ""）。
    注意：
        - 围栏内的行不参与标题判定，但 paths 沿用围栏前的当前路径；
        - 遇到新标题级别 <= 当前级别时，要先弹出更深的标题，再压入新标题；
        - 每行都只 append 一次，避免 levels 与 lines 错位。
    """
    stack: list[tuple[int, str]] = []
    levels: list[int | None] = []
    paths: list[str] = []
    in_fence = False
    for line in lines:
        if line.startswith("```"):
            in_fence = not in_fence
            levels.append(None)
            paths.append(" > ".join(title for _level, title in stack))
            continue
        if in_fence:
            levels.append(None)
            paths.append(" > ".join(title for _level, title in stack))
            continue
        result = _find_heading(line)
        if result is not None:
            level = result[0]
            levels.append(level)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append(result)
        else:
            levels.append(None)
        paths.append(" > ".join(title for _level, title in stack))
    return levels, paths


def _build_chunks(
    lines: list[str],
    levels: list[int | None],
    paths: list[str],
    source: str,
    max_lines: int,
) -> list[Document]:
    """按标题边界和 max_lines 把行切成 Document 列表。

    参数 lines（list[str]）：全文 splitlines() 的结果。
    参数 levels（list[int | None]）：_scan 返回的每行标题级别。
    参数 paths（list[str]）：_scan 返回的每行标题路径。
    参数 source（str）：全文的 metadata["source"]。
    参数 max_lines（int）：单个块最多包含的行数，>= 1。
    返回（list[Document]）：按行号顺序排列，块不重叠、覆盖全文；
        每项 metadata 恰有 source、line_start、line_end、heading，
        id 为 f"{source}#L{start}-L{end}"，page_content 为原行用 "\\n" 连接。
    注意：标题行本身是新块的起点；超长段在 max_lines 行处先切一刀，
        下一块从上一块末行的下一行继续。
    """
    chunks: list[Document] = []
    start = 1
    for i in range(1, len(lines) + 1):
        if i > start and (levels[i - 1] is not None or i - start + 1 > max_lines):
            chunk = Document(
                page_content="\n".join(lines[start - 1 : i - 1]),
                metadata={
                    "source": source,
                    "line_start": start,
                    "line_end": i - 1,
                    "heading": paths[start - 1],
                },
                id=f"{source}#L{start}-L{i - 1}",
            )
            chunks.append(chunk)
            start = i
    if start <= len(lines):
        chunk = Document(
            page_content="\n".join(lines[start - 1 : len(lines)]),
            metadata={
                "source": source,
                "line_start": start,
                "line_end": len(lines),
                "heading": paths[start - 1],
            },
            id=f"{source}#L{start}-L{len(lines)}",
        )
        chunks.append(chunk)
    return chunks


def chunk_heading(documents: list[Document], max_lines: int = 40) -> list[Document]:
    """按 Markdown 标题/小节切块，返回带标题路径与真实行号的片段。

    参数 documents（list[Document]）：全文列表，每项 metadata 须有 source；
        page_content 是完整 Markdown 文本。
    参数 max_lines（int，默认 40）：单个块最多包含的行数，必须 >= 1；
        超长小节按这个上限继续切。
    返回（list[Document]）：按全文与行号顺序排列；空输入返回 []；
        每项 metadata 恰有 source、line_start、line_end、heading；
        id 为 "{source}#L{start}-L{end}"；page_content 为对应原行连接。
        块之间不重叠，覆盖全文所有行。
    异常：max_lines 非正整数时抛 ValueError；本函数不调用模型、不改全文。
    """
    chunks = []
    if type(max_lines) is not int or max_lines <= 0:
        raise ValueError("max_lines不是正整数")
    for document in documents:
        text = document.page_content
        lines = text.splitlines()
        source = document.metadata["source"]
        levels, paths = _scan(lines)
        chunks.extend(_build_chunks(lines, levels, paths, source, max_lines))
    return chunks
