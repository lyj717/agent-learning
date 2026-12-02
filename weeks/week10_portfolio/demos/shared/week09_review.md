# Week09 复验（Day72 开工前，10～15 分钟，闭卷）

闭卷：不翻演示、不翻记录。写完告诉 AI 即可，答案不用抄到聊天里。
这几题是本周 Day72 要用的前置：你要在自己的循环里当 MCP 的 client，所以先确认还讲得清。

### 1. host、client、server 分别是谁？模型决定调用工具之后，请求经过哪几方、每一方做什么？

答：host是宿主，一般是智能体应用程序；client是客户端，负责发送接受请求，server是服务端，负责
模型决定调用工具 -> 宿主给出具体工具调用格式 -> client发送请求给server -> server收到请求，执行工具，给出结果 -> client收到结果，发给宿主 -> 宿主收到结果，将结果交给模型 

### 2. `tools/list` 返回的 `inputSchema` 是从哪来的？如果工具描述写得很含糊，会在哪两步出问题？

答：通过读取工具的类型注解和默认值，如果工具描述写得很含糊，会导致模型调用工具时选错工具或者填错工具参数

### 3. 工具里 `raise ToolError("参数不对")` 之后，客户端拿到的是 Python 异常还是别的？它和资源未知 URI 的 `-32602` 这类 JSON-RPC 错误有什么区别？

答：拿到的是mcp的result，其中的is_error为true
资源未知 URI 的 `-32602` 这类 JSON-RPC 错误属于MCPError，那个执行工具时的问题属于result
MCPError属于还没有执行工具，那个 result 属于执行工具时的问题

### 4. stdio 与 Streamable HTTP 各适合什么场景？为什么 stdio 模式下 server 不能往 stdout 打印？服务启动前和服务期间的打印有什么区别？

答：stdio适合单机本地服务，Streamable HTTP适合异地多线程服务
stdout 是协议通道，不能当日志打印
服务前写会破坏握手，服务期间写了会污染协议通道。

### 5. 宿主为什么必须自己设轮数或停止上限？deepseek-flash 的 thinking 模式下多轮工具调用要回传什么？收尾兜底为什么换非 thinking 模型？

答：如果没有限制，模型可能会一直调用工具
结构大致是：assistant 消息 = content=None + tool_calls=[...] + reasoning_content="模型的思考内容"
因为deepseek-chat 不要求回传 reasoning_content、也不会再点工具，能稳定收尾。

### 6. `search_notes` 返回的每一项有哪些键？`read_note` 的 `name` 应该传什么？MCP 工具失败时结果里哪个字段标出错误、原因在哪里？

答：source，line和text
name传要读的相对路径
is_error标出错误，原因在结果的 content[0].text 里
