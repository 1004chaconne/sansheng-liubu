# -*- coding: utf-8 -*-
"""把一个 MCP 工具集绑定到某个员工（解决「看得见、调不了」）。

背景：管理员在全局池同步工具集时只写"广场"绑定，员工提示词里能看到这些工具，
但 runtime 只认员工级 AgentResourceBinding → 每次调用 NOT_ALLOWED。
本脚本走平台真实登录与 API，不碰数据库。

用法（在公司那台跑，先 git pull 并重启服务）：

    set STAFFDECK_PASSWORD=你的密码
    python scripts/bind_mcp_tools.py --server inquiry_wkstn --agent 先贝

可选：--base http://127.0.0.1:5173 --username admin --tenant tenant_demo
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode


def call(base: str, path: str, *, token: str | None = None, payload: dict | None = None):
    url = base.rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"❌ {path} -> HTTP {exc.code}: {detail}") from None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:5173")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password", default=os.environ.get("STAFFDECK_PASSWORD", ""))
    ap.add_argument("--tenant", default="tenant_demo")
    ap.add_argument("--server", required=True, help="MCP 服务器名称，如 inquiry_wkstn")
    ap.add_argument("--agent", required=True, help="员工名称或 id，如 先贝")
    args = ap.parse_args()

    if not args.password:
        print("❌ 缺少密码：设置环境变量 STAFFDECK_PASSWORD 或传 --password")
        return 1

    login = call(
        args.base,
        "/api/auth/login",
        payload={"tenant_id": args.tenant, "username": args.username, "password": args.password},
    )
    token = (login or {}).get("token")
    if not token:
        print("❌ 登录失败：", login)
        return 1
    user = (login or {}).get("user") or {}
    print(f"✅ 登录成功：{user.get('username')}（{user.get('role')}）")

    qs = urlencode({"tenant_id": args.tenant})
    servers = call(args.base, f"/api/enterprise/mcp-servers?{qs}", token=token) or []
    server = next((s for s in servers if s.get("name") == args.server or s.get("id") == args.server), None)
    if not server:
        names = ", ".join(sorted(s.get("name", "?") for s in servers)) or "（空）"
        print(f"❌ 找不到 MCP 服务器 {args.server}。当前可见：{names}")
        return 1
    print(f"✅ 工具集：{server.get('name')} / {server.get('display_name') or '-'} / 工具 {server.get('tool_count')} 个")

    agents = call(args.base, f"/api/enterprise/agents?{qs}", token=token) or []
    agent = next((a for a in agents if a.get("name") == args.agent or a.get("id") == args.agent), None)
    if not agent:
        names = ", ".join(sorted(a.get("name", "?") for a in agents))
        print(f"❌ 找不到员工 {args.agent}。当前可见：{names}")
        return 1
    print(f"✅ 员工：{agent.get('name')}（{agent.get('id')}）")

    result = call(
        args.base,
        f"/api/enterprise/mcp-servers/{server['id']}/bind?{urlencode({'tenant_id': args.tenant, 'agent_id': agent['id']})}",
        token=token,
        payload={},
    )
    print(f"✅ 绑定完成：{result.get('bound')} 个工具 → {agent.get('name')}")
    print("   " + "、".join(result.get("tool_names") or []))

    tools = call(
        args.base,
        f"/api/enterprise/tools?{urlencode({'tenant_id': args.tenant, 'agent_id': agent['id']})}",
        token=token,
    ) or []
    mine = [t for t in tools if t.get("mcp_server_id") == server["id"]]
    print(f"✅ 回读校验：该员工可见此工具集下 {len(mine)} 个工具")
    if len(mine) < (result.get("bound") or 0):
        print("⚠️ 回读数量少于绑定数：检查工具是否被停用（enabled）或工具集是否停用")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
