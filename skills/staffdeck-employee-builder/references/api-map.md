# 平台接口速查（2026-11-30 版）

> 只列搭建员工会用到的。**以运行中的平台为准**：`GET /api/v1/openapi.json`（注意不是 `/openapi.json`）。

## 地址与认证

- 局域网地址：`http://<平台机IP>:5173`（启动脚本会打印；IP 随网络变化，别写死）
- 健康检查：`GET /api/health` → `{"status":"ok","app":"StaffDeck"}`
- 登录换 token：`POST /api/auth/login` body `{tenant_id, username, password}` → `{token, user}`
- 后续请求：`Authorization: Bearer <token>`

## 搭建相关的接口（企业控制台）

| 动作 | 接口 | 备注 |
|---|---|---|
| 员工列表 / 详情 | `GET /api/enterprise/agents?tenant_id=` | |
| 建员工 | 控制台「我的数字员工 → 新建」 | 字段：名称/岗位/管什么/不管什么/人格 |
| 知识库、技能、SOP | 控制台对应页 | 挂载走"资源绑定" |
| MCP 服务器列表 | `GET /api/enterprise/mcp-servers?tenant_id=` | 成员可见自己的 + 管理员建的 |
| 建 MCP 服务器 | `POST /api/enterprise/mcp-servers` | **普通账号只能建 http/sse 型**；stdio 需管理员 |
| 发现工具 | `POST /api/enterprise/mcp-servers/{id}/discover?tenant_id=` | 带 `agent_id` 时按员工范围标注 |
| 同步工具 | `POST /api/enterprise/mcp-servers/{id}/sync?tenant_id=&agent_id=` | **带 agent_id 才会建员工绑定** |
| 绑定整集到员工 | `POST /api/enterprise/mcp-servers/{id}/bind?tenant_id=&agent_id=` | 管理员或创建者；补齐"全局同步没绑定"的断链 |
| 员工可见工具 | `GET /api/enterprise/tools?tenant_id=&agent_id=` | 校验绑定是否生效 |

## 三个容易踩的语义

1. **`sync` 不带 `agent_id` = 只进广场池**，员工身上不会有绑定 → 调用 `NOT_ALLOWED`。
2. **列表看得见 ≠ 能调**：列表包含未启用项；执行期只认 active 绑定 + 工具与工具集都启用。
3. **stdio 型是管理员级**：它会在平台主机执行命令。普通用户自建工具请用 HTTP。

## 一条命令兜底

```bash
set STAFFDECK_PASSWORD=密码
python scripts/bind_mcp_tools.py --server <服务器名> --agent <员工名>
```
