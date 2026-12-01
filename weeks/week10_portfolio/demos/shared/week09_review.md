# Week09 复验（Day72 开工前，10～15 分钟，闭卷）

闭卷：不翻演示、不翻记录。写完告诉 AI 即可，答案不用抄到聊天里。
这几题是本周 Day72 要用的前置：你要在自己的循环里当 MCP 的 client，所以先确认还讲得清。

### 1. host、client、server 分别是谁？模型决定调用工具之后，请求经过哪几方、每一方做什么？

答：

### 2. `tools/list` 返回的 `inputSchema` 是从哪来的？如果工具描述写得很含糊，会在哪两步出问题？

答：

### 3. 工具里 `raise ToolError("参数不对")` 之后，客户端拿到的是 Python 异常还是别的？它和资源未知 URI 的 `-32602` 这类 JSON-RPC 错误有什么区别？

答：

### 4. stdio 与 Streamable HTTP 各适合什么场景？为什么 stdio 模式下 server 不能往 stdout 打印？服务启动前和服务期间的打印有什么区别？

答：

### 5. 宿主为什么必须自己设轮数或停止上限？deepseek-flash 的 thinking 模式下多轮工具调用要回传什么？收尾兜底为什么换非 thinking 模型？

答：

### 6. `search_notes` 返回的每一项有哪些键？`read_note` 的 `name` 应该传什么？MCP 工具失败时结果里哪个字段标出错误、原因在哪里？

答：
