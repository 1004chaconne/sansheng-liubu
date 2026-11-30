# 排查手册（工具调不通 / 页面不对）

按现象查，每条给：含义 → 处理 → 证据在哪。

## 1. `NOT_ALLOWED 该工具尚未绑定到当前员工`

**含义**：员工级绑定缺失。执行期只认 `AgentResourceBinding(status=active)`；提示词里能看到工具是另一套数据源（列表用了 include_inactive）。

**最常见来源**：管理员在"全局池"里同步了工具集 —— 只写广场绑定，员工身上没有。

**处理**：
```bash
set STAFFDECK_PASSWORD=密码
python scripts/bind_mcp_tools.py --server <服务器名> --agent <员工名>
```
回读校验数量 = 绑定数才算成功。

## 2. `SERVER_DISABLED 工具集已停用`

**含义**：MCP 服务器 `enabled=false`，其下所有工具在运行期不可用（页面仍可能显示"已导入"）。
**处理**：工具页打开该工具集的"启用"。新版在同步成功时会自动启用。

## 3. 「管理工具」页恒 `0/0`

**含义**：该页跟随**当前员工作用域**查询。员工没绑定这套工具 → 空。
**处理**：先完成绑定，再进这页。若绑定了仍为 0，检查工具行 `enabled` 与服务器 `enabled`。

## 4. 保存 MCP 服务器报"需要管理员"

**含义**：你提交的是 `stdio` 型（会在平台主机执行命令），普通账号被拒。
**处理**：改 `Streamable HTTP` + URL。自己的工具要能在 HTTP 上跑：
```python
# 关键两点，缺一就"点了没反应"
mcp = FastMCP("inquiry-wkstn", host="0.0.0.0")   # 关掉 Host 头校验（默认只认 localhost）
app = mcp.streamable_http_app()
from starlette.middleware.cors import CORSMiddleware
app = CORSMiddleware(app, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
```
启动：`python server.py http 0.0.0.0 8815`，自检：
```bash
curl -X OPTIONS http://<工具机IP>:8815/mcp -H "Origin: http://<平台IP>:5173" -H "Access-Control-Request-Method: POST"
# 返回 200 才算通
```

## 5. 点"发现工具"毫无反应，服务端日志零请求

**含义**：请求根本没发出（跨域预检被拦）或 URL 写错。
**处理**：先 curl 上一条自检；再确认 URL 以 `/mcp` 结尾、协议是 `http://`、IP 从平台机器能访问到。
架构上更稳的做法是让平台后端直连 MCP（浏览器直连受 CORS 与 Host 头双重限制）。

## 6. 员工说"找不到报价表文件"，甚至去执行 `ls`

**含义**：工具调用失败，模型在错误引导下去文件系统找数据。
**处理**：
- 修好绑定（第 1 条），并把知识库写清"取价只能通过 `search_price`，不要用命令行找文件"
- 新版本已让错误文案直接写"不要用命令行或沙箱找数据，换工具或转人工"

## 7. 知识库"挂上了但答不出来"

**含义**：条目写法或挂载范围问题。
**处理**：
- 条目必须是"一问一答 + 适用条件"，文件目录式写法检索不到
- 用一条只有该库能答的问题实测；答不出就是没挂上或没建索引
- 注意"单证知识（货代）"是空父库，真正内容在五个专题库

## 8. SOP 跑完没有输出，只显示"已提交人工"

**含义**：交付节点挂了 handoff 出边，平台把产出吞了。
**处理**：删掉交付节点的 handoff 出边；门用"通过/不通过/转人工"三条边。
