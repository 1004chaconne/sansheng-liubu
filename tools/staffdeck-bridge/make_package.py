"""给某个同事生成专属安装包（含他自己的 API key）。

用法:
    python make_package.py --user jinzanzan --base http://192.168.1.224:5173

产物: dist/staffdeck-bridge-<user>/  和同名 .zip
把这个 zip 发给该同事，解压后双击 install.cmd 即可。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
DIST_DIR = TOOLS_DIR / "dist"


def http(method: str, url: str, token: str | None = None, body: dict | None = None) -> dict:
    req = urllib.request.Request(url, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(req, data=data, timeout=30) as r:
        return json.loads(r.read().decode())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True, help="同事的登录用户名")
    ap.add_argument("--base", required=True, help="主电脑局域网地址，如 http://192.168.1.224:5173")
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-pass", default="admin")
    ap.add_argument("--tenant", default="tenant_demo")
    args = ap.parse_args()

    base = args.base.rstrip("/")

    print(f"[1/4] 登录 {base}")
    try:
        tok = http("POST", f"{base}/api/auth/login", body={
            "tenant_id": args.tenant, "username": args.admin_user, "password": args.admin_pass,
        })["token"]
    except urllib.error.HTTPError as e:
        print(f"  登录失败 HTTP {e.code}: {e.read().decode()[:200]}")
        return 1

    print(f"[2/4] 找到或创建 {args.user} 的 API client")
    clients = http("GET", f"{base}/api/v1/api-clients", tok)
    client_name = f"{args.user}-workbuddy"
    client = next((c for c in clients if c.get("name") == client_name), None)
    if client is None:
        client = http("POST", f"{base}/api/v1/api-clients", tok, {
            "name": client_name,
            "description": f"{args.user} 电脑上的 WorkBuddy",
            "scopes": ["tasks:read", "tasks:write"],
            "owner_username": args.user,
        })
        print(f"  已创建 {client['id']}")
    else:
        print(f"  已存在 {client['id']}")

    print("[3/4] 签发新密钥")
    cred = http("POST", f"{base}/api/v1/api-clients/{client['id']}/credentials", tok, {
        "name": f"{args.user}-pc",
        "scopes": ["tasks:read", "tasks:write"],
    })
    key = cred["api_key"]
    print(f"  密钥: {key[:12]}...（完整值已写入包内，只显示一次）")

    print("[4/4] 生成安装包")
    out = DIST_DIR / f"staffdeck-bridge-{args.user}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    for f in ("install.cmd", "server.js", "merge-mcp.js"):
        shutil.copy2(TOOLS_DIR / f, out / f)

    (out / "bridge.config").write_text(
        "# StaffDeck Bridge 配置（已由管理员填好，请勿修改）\n"
        f"BASE_URL={base}\n"
        f"API_KEY={key}\n"
        "MACHINE=\n",
        encoding="utf-8",
    )

    zip_path = DIST_DIR / f"staffdeck-bridge-{args.user}"
    archive = shutil.make_archive(str(zip_path), "zip", root_dir=out.parent, base_dir=out.name)

    print()
    print(f"完成: {archive}")
    print(f"发给 {args.user}，解压到任意位置，双击 install.cmd")
    return 0


if __name__ == "__main__":
    sys.exit(main())
