# MindBridge · Day 3 学习笔记

## 01 一条请求如何找到 Python 函数

**今天的问题**　浏览器发出 `POST /api/chat` 后，为什么 Python 会调用 `chat()`？如果把函数名改成 `send_message`，前端还找得到它吗？

### 读懂装饰器和路由前缀

下面摘出 [main.py 的路由定义](../backend/main.py#L53) 和[聊天函数](../backend/main.py#L164)，省略异常处理与其他接口。模型 Chat 在项目中定义了请求体的形状。

```python
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_user)])

@api.post("/chat")
async def chat(data: Chat):
    return await harness.run(data.text, data.conversation_id)

app.include_router(api)
```

- `APIRouter` 把相关接口放在一起，设置路径前缀和公共登录检查。
- `@api.post("/chat")` 是装饰器。加载模块时，它登记请求方法、路径和处理函数之间的关系。
- [app.include_router(api)](../backend/main.py#L323) 把这组接口加入应用。请求到达后，FastAPI 根据方法和路径选择函数。

### 用资源理解接口设计

| 方法与地址 | 用户意图 |
|---|---|
| GET /api/conversations | 读取会话列表。 |
| GET /api/conversations/{cid} | 用具体会话编号替换 {cid}，查看一段对话的成功消息。 |
| POST /api/chat | 提交一轮对话，等待本轮处理结果。 |
| POST /api/jobs | 提交后台任务。202 表示已受理，后续按任务编号查询。 |
| DELETE /api/documents/{doc_id} | 按编号删除文档。这里只阅读路由，不执行删除。 |

> **答案**　只改 Python 函数名，保留装饰器、前缀和输入输出约定，现有前端仍可访问。浏览器只需要知道 HTTP 接口的调用约定。

## 02 从零写一个笔记预览接口

**目标**　提交一段学习笔记，指定课程编号和预览字数，得到标题与截取后的内容。[教学示例](examples/day03_api.py) 使用独立的 FastAPI 应用，未挂载到 MindBridge 正式服务。

### 先看客户端发送了什么

```http
POST /lessons/3/preview?limit=4
Content-Type: application/json

{"text": "  今天学习路由  "}
```

| 数据从哪里来 | FastAPI 如何接收 |
|---|---|
| 路径 path | 地址里的 3 对应 {day}。参数 day: int 将它解析成整数 3。 |
| 查询字符串 query | 问号后的 limit=4 控制预览长度。省略时默认 10，允许 1 到 50。 |
| 请求体 body | JSON 对象对应 note: Note。前后空格清除后，note.text 保存正文。 |

### 再看服务端怎样处理

以下是教学脚本的核心代码。完整文件还包含导入、示例课程表和五组测试。

```python
class Note(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)

@app.post("/lessons/{day}/preview")
def preview(day: int, note: Note, limit: int = Query(10, ge=1, le=50)):
    if day not in lessons:
        raise HTTPException(status_code=404, detail="课程不存在")
    return {"title": lessons[day], "preview": note.text[:limit]}
```

`ge=1` 表示大于或等于 1，`le=50` 表示小于或等于 50。切片 `[:limit]` 从开头取最多 limit 个字符。这个例子没有要等待的异步调用，用普通 def 就能完成。

> **实测结果**　状态码 200，标题为“FastAPI 与 Pydantic”，预览为“今天学习”。如果先截取再清理空格，将得不到完整的四个字。

## 03 看懂 Pydantic 的校验结果

**重点**　把校验分成两个问题。字段格式能否被接受？符合格式的数据在业务上是否有效？例如，32 位小写十六进制编号仍可能查不到会话。

### MindBridge 里的聊天数据模型

```python
class Prompt(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=2000)

class Chat(Prompt):
    conversation_id: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")
```

[Chat 继承 Prompt](../backend/main.py#L141)，复用了 text 的长度约束和首尾空白处理。类型里的 `| None` 允许传入 JSON 的 null。字段默认值 `default=None` 允许省略这个字段。两者各负责一件事。

### 收到 422 时，先找 loc

在浏览器“网络”中点开请求的“响应”。普通业务接口的校验错误通常能看到 `detail[0].loc` 和 `detail[0].type`。前者定位出错位置，后者说明违反的规则。

| 本次实测情况 | 怎么读错误 |
|---|---|
| 预览路径中 day 为 abc | path → day，int_parsing。路径段无法解析成整数。 |
| 预览长度 limit 为 0 | query → limit，greater_than_equal。低于最小值。 |
| 聊天正文只含空格 | body → text，string_too_short。去掉空格后长度为 0。 |
| 聊天正文有 2001 个字符 | body → text，string_too_long。超过上限 2000。 |
| 会话编号为 abc | body → conversation_id，string_pattern_mismatch。编号格式错误。 |

### 把同一方法用到知识检索

[搜索接口](../backend/main.py#L264) 从 JSON 读取 text，从查询参数读取 k 和 mode。用相同正文“睡眠”测试，k 为 1 返回 200，k 为 0 或 11 都返回 422，位置是 query → k。项目设定的范围为 1 到 10。

> **注意**　[认证接口](../backend/main.py#L123) 对校验异常做了特殊处理，返回通用提示，避免回显凭据。排错时只分享必要字段，别复制整份请求头或私人对话。

## 04 同一接口，四种失败位置

**实验设置**　用 TestClient 向项目真实的聊天路由发请求，使用临时 SQLite、隔离的 Chroma 和虚构账号。关闭模型和 Redis，仅统计每次请求新增的记录。实验没有使用个人聊天数据。

### 先看哪些请求进入了 Harness

| POST /api/chat | 状态与 Harness 调用 | 新增记录 |
|---|---|---|
| 缺少 X-MindBridge 头 | 403，未调用 | 无 |
| 有请求头，未登录 | 401，未调用 | 无 |
| 已登录，缺少 text | 422，未调用 | 无 |
| 仅有空格 | 422，未调用 | 无 |
| 正文长 2001 个字符 | 422，未调用 | 无 |
| 编号为 abc | 422，未调用 | 无 |
| 32 个 a，未找到会话 | 404，调用 1 次 | 无 |
| 新会话发送“你好” | 200，调用 1 次 | 1 追踪、2 任务、2 消息 |
| 同会话询问睡眠习惯 | 200，调用 1 次 | 1 追踪、3 任务、2 消息 |

### 每一层负责什么

- **中间件**　[protect](../backend/main.py#L83) 检查写请求来源、请求头和频率等条件。例如缺少 `X-MindBridge: 1` 时可以提前返回 403。请求头本身无法证明已登录。
- **依赖注入**　路由器声明 `Depends(auth.require_user)`。FastAPI 自动提供 Request 并执行[登录检查](../backend/auth.py#L69)，业务函数无需重复读取 Cookie。
- **字段校验**　请求体符合 Chat 模型约束后，聊天函数能按属性读取 `data.text`。若字段不合规，FastAPI 在调用聊天函数前返回 422。
- **业务检查**　[执行入口](../backend/runtime.py#L98) 先查旧会话。记录不存在就抛出 LookupError，由[异常处理器](../backend/main.py#L131) 转成 404。创建 Trace 的语句在这次查询之后。

### 什么时候会有执行追踪

请求进入 Harness 并不保证已创建 Trace。若已经创建追踪，后续执行阶段出现被捕获的普通异常，程序会记录 failed。聊天接口把 ExecutionError 转为 502 并返回追踪编号。

> **排错顺序**　看到 422，先用 loc 找参数。看到 404，检查路径和资源是否存在。看到带追踪编号的执行错误，再去追踪页找具体失败阶段。

## 05 面试前的五分钟自测

**复习方法**　遮住下半页。每道题先说出由哪一层处理，再给出判断依据。最后尝试用一分钟讲清聊天接口的执行过程。

### 六个问题

1. 前端写的是 api.post("/chat")，后端写的是 @api.post("/chat")，为什么浏览器里显示 /api/chat？
2. 在 POST /api/search?k=3 中，k 与正文中的 text 分别从哪里读取？
3. 为什么前端已经执行 trim()，后端还要使用 Pydantic？
4. 同样提交一个会话编号，什么时候会得到 422？什么时候会得到 404？
5. 为什么 chat() 没有显式调用 require_user()，未登录时也会被拦截？
6. 所有失败请求都会生成 Trace 吗？怎样用实验结果证明？

### 对照答案

| 题号 | 回答要点 |
|---|---|
| 01 | [Axios](../frontend/src/store.ts#L5) 把 baseURL 与相对地址拼接。后端独立地把路由器前缀与装饰器路径组合。两端指向同一地址。 |
| 02 | k 来自 URL 的查询字符串，text 来自 JSON 请求体。找参数错误时分别看 query 和 body。 |
| 03 | 其他客户端也能直接调用接口。后端独立检查类型、长度和格式，让业务函数获得可用的数据。 |
| 04 | 登录和请求头检查通过后，编号格式错误会得到 422。编号格式正确但会话不存在时，本项目的聊天接口返回 404。 |
| 05 | APIRouter 统一声明了登录依赖。依赖检查失败时抛出 HTTPException，后续聊天函数不会执行。 |
| 06 | 本次 403、401、422 都没有进入 Harness。旧会话不存在时虽然进了 Harness，也在创建 Trace 前返回了 404。 |

### 一分钟项目回答

我在 MindBridge 里用 FastAPI 路由器统一设置接口前缀和登录检查。前端提交 JSON 后，Pydantic 校验正文和会话编号。聊天函数只负责调用 Harness 和处理执行错误。

例如把会话编号写成 abc 会在参数校验时得到 422。换成格式正确但数据库里不存在的编号，程序会进入 Harness，查询会话后返回 404。把这两类失败分开，就能判断应当检查请求字段还是数据库记录。

> **下一课**　沿着会话查询继续读 SQLAlchemy。重点看 `Session.begin()` 何时提交、失败时如何回滚，以及会话、消息、追踪三张表如何关联。
