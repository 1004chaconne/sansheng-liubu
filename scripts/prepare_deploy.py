"""公司电脑部署前的一次性准备：结构迁移 + 数据修复。

解决三件事，全部幂等（可重复执行）：
  1. 建派工单相关的两张新表，并给 api_clients 补 owner_user_id 列
     （SQLModel.create_all 只会建新表，不会给已有表加列，所以 ALTER 必须手工做）
  2. 清理僵尸工具绑定：指向已删除工具、或绑定已禁用工具
  3. 修正 MCP 服务里过期的 node 路径（按本机实际安装的版本自动探测）

用法（在工程根目录执行）：
    python scripts/prepare_deploy.py --dry-run
    python scripts/prepare_deploy.py --apply

数据目录默认取 <工程根>/../.data，也可用 --data-dir 指定。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def find_data_dir(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    env = os.environ.get("ULTRARAG_DATA_DIR")
    if env:
        return Path(env).resolve()
    for candidate in (REPO_ROOT.parent / ".data", REPO_ROOT / ".data"):
        if (candidate / "skill_agent_loop.db").exists():
            return candidate
    return REPO_ROOT.parent / ".data"


def detect_node_version() -> str | None:
    """从 WorkBuddy 的 versions/current 文件读出当前 node 版本号。"""
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    versions = home / ".workbuddy" / "binaries" / "node" / "versions"
    marker = versions / "current"
    if marker.is_file():
        try:
            value = marker.read_text(encoding="utf-8").strip()
            if (versions / value / "node.exe").exists():
                return value
        except OSError:
            pass
    if versions.is_dir():
        for d in sorted(versions.iterdir(), reverse=True):
            if (d / "node.exe").exists():
                return d.name
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if not (args.dry_run or args.apply):
        ap.error("必须指定 --dry-run 或 --apply")

    data_dir = find_data_dir(args.data_dir)
    db_path = data_dir / "skill_agent_loop.db"
    print(f"工程根目录: {REPO_ROOT}")
    print(f"数据目录  : {data_dir}")
    if not db_path.exists():
        print(f"[ERROR] 找不到数据库 {db_path}")
        return 1

    sys.path.insert(0, str(REPO_ROOT / "backend" / "src"))
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    os.environ.setdefault("ULTRARAG_DATA_DIR", str(data_dir))

    from sqlalchemy import create_engine, inspect, text
    from sqlmodel import SQLModel, Session, select

    import app.db.models as M  # noqa: F401 — 注册全部模型

    engine = create_engine(f"sqlite:///{db_path}")

    print("\n=== 1. 结构迁移 ===")
    before = set(inspect(engine).get_table_names())
    required = {"work_tasks", "work_task_events"}
    missing = sorted(required - before)
    if args.apply:
        SQLModel.metadata.create_all(engine)
        after = set(inspect(engine).get_table_names())
        new_tables = sorted(after - before)
        print(f"  新建表: {new_tables or '（无）'}")
    else:
        print(f"  缺失待建: {missing or '（无，已存在）'}")

    with engine.connect() as conn:
        cols = [r[1] for r in conn.exec_driver_sql("pragma table_info(api_clients)").fetchall()]
        has_owner = "owner_user_id" in cols
        print(f"  api_clients.owner_user_id: {'已有' if has_owner else '缺失'}")
        if not has_owner:
            if args.apply:
                conn.exec_driver_sql("ALTER TABLE api_clients ADD COLUMN owner_user_id VARCHAR")
                conn.commit()
                print("  已添加 owner_user_id")
            else:
                print("  [DRY-RUN] 将执行 ALTER TABLE api_clients ADD COLUMN owner_user_id")
        if args.apply:
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_api_clients_owner_user_id ON api_clients (owner_user_id)")
            conn.commit()

    from app.db.models import AgentResourceBinding, MCPServer, Tool

    print("\n=== 2. 僵尸工具绑定 ===")
    with Session(engine) as db:
        tools = {t.id: t for t in db.exec(select(Tool)).all()}
        zombies = []
        for b in db.exec(select(AgentResourceBinding)).all():
            if b.resource_type != "tool":
                continue
            tool = tools.get(b.resource_id)
            if tool is None:
                zombies.append((b, "工具已删除"))
            elif not tool.enabled:
                zombies.append((b, "工具已禁用"))
        print(f"  待清理: {len(zombies)} 条")
        for b, reason in zombies[:10]:
            print(f"    [{reason}] {b.agent_id} <- {b.resource_id}")
        if len(zombies) > 10:
            print(f"    ... 其余 {len(zombies) - 10} 条")
        if args.apply and zombies:
            for b, _ in zombies:
                db.delete(b)
            db.commit()
            print(f"  已删除 {len(zombies)} 条")

    print("\n=== 3. MCP 服务的 node 路径 ===")
    current = detect_node_version()
    print(f"  本机 node 版本: {current or '未探测到'}")
    if not current:
        print("  [SKIP] 探测不到 WorkBuddy 的 node，跳过")
    else:
        pattern = re.compile(r"(\d+\.\d+\.\d+)(-\d+)?")
        with Session(engine) as db:
            fixed = 0
            for row in db.exec(select(MCPServer)).all():
                cmd = str(row.command or "")
                if not cmd.endswith("node.exe"):
                    continue
                m = pattern.search(cmd)
                if not m:
                    continue
                old = m.group(0)
                if old == current:
                    continue
                new_cmd = cmd.replace(old, current)
                print(f"  {row.name}: {old} -> {current}")
                if args.apply:
                    row.command = new_cmd
                    env = row.env_json if isinstance(row.env_json, dict) else json.loads(row.env_json or "{}")
                    changed = False
                    for key, value in list(env.items()):
                        if isinstance(value, str) and old in value:
                            env[key] = value.replace(old, current)
                            changed = True
                    if changed:
                        row.env_json = env
                        print(f"    env 同步更新")
                    db.add(row)
                    fixed += 1
            if args.apply:
                db.commit()
                print(f"  已修正 {fixed} 个服务")
            elif fixed == 0:
                print("  （无需修正）")

    print("\n" + ("[APPLY] 完成" if args.apply else "[DRY-RUN] 未写入任何改动"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
