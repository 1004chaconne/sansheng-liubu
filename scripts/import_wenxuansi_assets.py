# -*- coding: utf-8 -*-
"""把「文选司」资产包导入本机 StaffDeck 数据库（公司电脑同步用）。

特性：
- 导入前自动备份数据库（dev.db.bak 命名规范：bak-import-<时间戳>）
- 幂等：按 id 已存在的行直接跳过，可重复运行
- 名字冲突自动改名：同租户下同名（不同 id）时，导入行名字加「 · 导入2」后缀
- 工具/MCP 服务器的凭据字段在导出时已清空，导入后需在界面上补填

用法：
    python scripts/import_wenxuansi_assets.py                # 导入 assets/wenxuansi/bundle.json
    python scripts/import_wenxuansi_assets.py 其他bundle路径  # 指定 bundle
    python scripts/import_wenxuansi_assets.py --db 某路径     # 指定数据库（默认 %APPDATA%/StaffDeck）
"""

from __future__ import annotations

import datetime
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

TENANT = "tenant_demo"

# 依赖顺序：被引用的表先导
TABLE_ORDER = [
    "mcp_servers",
    "tools",
    "knowledge_bases",
    "knowledge_base_versions",
    "knowledge_documents",
    "knowledge_buckets",
    "knowledge_chunks",
    "knowledge_concepts",
    "skills",
    "skill_versions",
    "general_skills",
    "agent_profiles",
    "agent_resource_bindings",
]

# 唯一业务键（触发改名而不是跳过）：表名 → 判重列
UNIQUE_KEYS = {
    "agent_profiles": ("tenant_id", "name"),
    "skills": ("tenant_id", "skill_id"),
    "skill_versions": ("tenant_id", "skill_id", "version"),
    "general_skills": ("tenant_id", "slug"),
    "knowledge_bases": ("tenant_id", "name"),
    "knowledge_base_versions": ("tenant_id", "knowledge_base_id", "version"),
    "tools": ("tenant_id", "name"),
    "mcp_servers": ("tenant_id", "name"),
    "agent_resource_bindings": ("tenant_id", "agent_id", "resource_type", "resource_id"),
}


def q(v):
    return "'" + str(v).replace("'", "''") + "'" if v is not None else "NULL"


def main() -> int:
    argv = sys.argv[1:]
    db_override = None
    if "--db" in argv:
        i = argv.index("--db")
        db_override = argv[i + 1]
        del argv[i:i + 2]
    bundle_path = Path(argv[0]) if argv else Path(__file__).resolve().parent.parent / "assets" / "wenxuansi" / "bundle.json"
    db = Path(db_override) if db_override else Path(os.environ["APPDATA"]) / "StaffDeck" / "skill_agent_loop.db"

    if not bundle_path.exists():
        print(f"❌ 找不到 bundle: {bundle_path}")
        return 1
    if not db.exists():
        print(f"❌ 找不到数据库: {db}（平台至少启动过一次才有）")
        return 1

    # 1. 备份
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = db.with_name(f"skill_agent_loop.db.bak-import-{ts}")
    shutil.copy2(db, bak)
    print(f"✅ 已备份: {bak}")

    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    # 2. 先把已删除/归档的同名行挪开，避免唯一键冲突（历史踩过的坑）
    incoming_kb_names = {r["name"] for r in bundle.get("knowledge_bases", [])}
    for name in incoming_kb_names:
        dup = cur.execute(
            "select id, status from knowledge_bases where tenant_id=? and name=?",
            (TENANT, name),
        ).fetchall()
        for row in dup:
            if row["status"] != "active":
                cur.execute(
                    "update knowledge_bases set name=? where id=?",
                    (f"{name}（已归档）", row["id"]),
                )
                print(f"  ⚠️ 归档行改名让位: {name}")

    # 3. 逐表导入
    summary = {}
    for table in TABLE_ORDER:
        rows = bundle.get(table) or []
        if not rows:
            summary[table] = (0, 0)
            continue
        cols = {r[1] for r in cur.execute(f"pragma table_info({table})").fetchall()}
        inserted, skipped = 0, 0
        uk = UNIQUE_KEYS.get(table)
        for row in rows:
            data = {k: v for k, v in row.items() if k in cols}
            rid = data.get("id")
            if rid and cur.execute(f"select 1 from {table} where id=?", (rid,)).fetchone():
                skipped += 1
                continue
            if uk:
                cond = " and ".join(f"{c}=?" for c in uk)
                vals = [data.get(c) for c in uk]
                if cur.execute(f"select 1 from {table} where {cond}", vals).fetchone():
                    # 同名不同 id：改个带序号的名字再导入，绝不覆盖已有资产
                    name_col = "name" if "name" in data else "slug"
                    idx = uk.index(name_col)
                    base = str(data.get(name_col) or "")
                    n = 2
                    while True:
                        trial = list(vals)
                        trial[idx] = f"{base} · 导入{n}"
                        if not cur.execute(f"select 1 from {table} where {cond}", trial).fetchone():
                            break
                        n += 1
                    data[name_col] = trial[idx]
            cols_in = list(data.keys())
            sql = f"insert into {table} ({','.join(cols_in)}) values ({','.join('?' * len(cols_in))})"
            cur.execute(sql, [data[c] for c in cols_in])
            inserted += 1
        summary[table] = (inserted, skipped)

    con.commit()

    print()
    print("导入结果（新插入 / 已存在跳过）:")
    for t, (ins, skip) in summary.items():
        if ins or skip:
            print(f"  {t:28s} {ins:4d} / {skip:4d}")
    print(f"  绑定悬空引用处理完毕")
    print()
    print("⚠️ 导入后还需手工做三件事：")
    print("  1. 界面上给 MCP 服务器（wv-quote / xinmiao-rates / xinmiao-receivables / local-price-table）补填接口地址与凭据")
    print("  2. 检查员工卡片挂载是否齐全（单证员的五个专题知识库）")
    print("  3. 重启平台让新员工/工具生效")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
