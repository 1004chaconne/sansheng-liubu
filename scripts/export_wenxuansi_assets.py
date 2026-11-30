# -*- coding: utf-8 -*-
"""导出「文选司」数字员工资产包：员工 / SOP / 技能 / 知识库 / 工具定义。

默认脱敏（客户名/业务员名替换为占位符），供外发；
加 --raw 保留真实名称，仅供内部仓库同步使用。

用法：
    python scripts/export_wenxuansi_assets.py --raw          # 内部同步，输出 assets/wenxuansi/
    python scripts/export_wenxuansi_assets.py 输出目录        # 脱敏版，外发用
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

TENANT = "tenant_demo"

EMPLOYEES = ["单证员", "商务员", "财务员", "尚书令"]
SOP_IDS = ["sop-export-fullflow", "sop-collection-receivables", "sop-quote-inquiry"]
KB_NAMES = [
    "单证知识（货代）",
    "报价口径（商务航线）",
    "美国线滞期费拒付依据（FMC 541）",
    "其他单证",
    "报关与清关",
    "流程专题校验",
    "电放与提单",
    "舱单与申报",
]
TOOL_PREFIXES = ("wv-quote.", "xinmiao-rates.", "xinmiao-receivables.", "local-price-table.")
SERVER_NAMES = ("wv-quote", "xinmiao-rates", "xinmiao-receivables", "local-price-table")

SENSITIVE = {
    "报价口径（商务航线）": "🟡 含加价与报价分层规则，属商业口径",
    "sop-quote-inquiry": "🟡 含三路取价与组稿规则",
    "sop-collection-receivables": "🟡 含催收分层与话术策略",
}

SCRUB_NAMES = [
    "杭州鑫淼彗欣", "宁波驷通", "泉州马肯思", "宁波婕可", "漳州京碧", "安吉升隆",
    "宿州精英荟", "宁波外运", "宁波爱科特", "安吉飞星", "义乌志扬", "宁波思鸿",
    "安吉开诺", "漳州众鑫", "马文雅", "王玲玲", "王玲莉", "车何杰", "范磊", "吴豪",
]


def now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def rows(cur, sql, params=()):
    return [dict(zip([c[0] for c in cur.description], r)) for r in cur.execute(sql, params)]


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", str(name)).strip(" .") or "未命名"


def md_escape(text) -> str:
    return str(text or "").replace("\r\n", "\n").strip()


def scrub(value):
    """递归把客户名/业务员名换成占位符，导出件不留真实主体。"""
    if isinstance(value, str):
        for name in SCRUB_NAMES:
            value = value.replace(name, "某客户")
        return value
    if isinstance(value, list):
        return [scrub(x) for x in value]
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    return value


def render_sop(skill: dict) -> str:
    content = json.loads(skill["content_json"] or "{}")
    nodes = content.get("nodes") or []
    edges = content.get("edges") or []
    name_by_id = {n.get("node_id"): n.get("name") for n in nodes}
    out = [f"# {skill['name']}", ""]
    out.append(f"- 版本：{skill.get('version')}　业务域：{skill.get('business_domain')}")
    if content.get("goal"):
        out += ["", "**目标**：" + md_escape(content["goal"])]
    if content.get("trigger_intents"):
        out += ["", "**触发意图**：" + "、".join(map(str, content["trigger_intents"]))]
    if content.get("user_utterance_examples"):
        out += ["", "**真实问法**："]
        out += [f"- {md_escape(x)}" for x in content["user_utterance_examples"][:8]]
    out += ["", f"## 节点（{len(nodes)}）", ""]
    for n in nodes:
        out.append(f"### {n.get('name')}　`{n.get('type')}`")
        if n.get("instruction"):
            out += ["", md_escape(n["instruction"]), ""]
    out += ["", f"## 连线（{len(edges)}）", "", "| 从 | 到 | 条件 | 优先级 |", "|---|---|---|---|"]
    for e in sorted(edges, key=lambda x: -(x.get("priority") or 0)):
        out.append(
            "| {} | {} | {} | {} |".format(
                name_by_id.get(e.get("source_node_id"), e.get("source_node_id")),
                name_by_id.get(e.get("next_node_id"), e.get("next_node_id")),
                md_escape(e.get("condition") or e.get("label") or "").replace("|", "/"),
                e.get("priority"),
            )
        )
    return "\n".join(out)


def main() -> int:
    raw = "--raw" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--raw"]
    db = Path(os.environ["APPDATA"]) / "StaffDeck" / "skill_agent_loop.db"
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    cur = con.cursor()
    repo_root = Path(__file__).resolve().parent.parent
    out = Path(args[0]) if args else repo_root / "assets" / "wenxuansi"

    bundle: dict = {
        "schema": "staffdeck-asset-bundle/v1",
        "exported_at": now(),
        "scrubbed": not raw,
        "note": ("员工/SOP/技能/知识库/工具定义；不含数据库本体、密钥、外部接口地址与凭据")
                + ("" if raw else "；客户名/业务员名已替换为占位符"),
    }

    # 员工
    marks = ",".join("?" * len(EMPLOYEES))
    bundle["agent_profiles"] = rows(
        cur, f"select * from agent_profiles where tenant_id=? and name in ({marks})", (TENANT, *EMPLOYEES)
    )
    agent_ids = [a["id"] for a in bundle["agent_profiles"]]

    # SOP
    marks = ",".join("?" * len(SOP_IDS))
    bundle["skills"] = rows(
        cur, f"select * from skills where tenant_id=? and skill_id in ({marks})", (TENANT, *SOP_IDS)
    )
    skill_ids = [s["id"] for s in bundle["skills"]]
    marks = ",".join("?" * len(skill_ids))
    bundle["skill_versions"] = rows(
        cur, f"select * from skill_versions where tenant_id=? and skill_id in ({marks})", (TENANT, *skill_ids)
    ) if skill_ids else []

    # 技能广场
    bundle["general_skills"] = rows(cur, "select * from general_skills where tenant_id=?", (TENANT,))

    # 知识库
    marks = ",".join("?" * len(KB_NAMES))
    bundle["knowledge_bases"] = rows(
        cur, f"select * from knowledge_bases where tenant_id=? and status='active' and name in ({marks})",
        (TENANT, *KB_NAMES),
    )
    kb_ids = [k["id"] for k in bundle["knowledge_bases"]]
    if kb_ids:
        marks = ",".join("?" * len(kb_ids))
        for table in ("knowledge_base_versions", "knowledge_documents", "knowledge_buckets",
                      "knowledge_chunks", "knowledge_concepts"):
            bundle[table] = rows(
                cur, f"select * from {table} where tenant_id=? and knowledge_base_id in ({marks})",
                (TENANT, *kb_ids),
            )

    # 工具（去掉 auth/config/headers 与 server 环境变量值）
    like = " or ".join(["name like ?"] * len(TOOL_PREFIXES))
    bundle["tools"] = rows(
        cur, f"select * from tools where tenant_id=? and ({like})", (TENANT, *[p + "%" for p in TOOL_PREFIXES])
    )
    for t in bundle["tools"]:
        t["auth_json"] = "{}"
        t["headers_json"] = "{}"
        cfg = json.loads(t.get("config_json") or "{}")
        cfg.pop("api_key", None)
        cfg.pop("token", None)
        t["config_json"] = json.dumps(cfg, ensure_ascii=False)

    marks = ",".join("?" * len(SERVER_NAMES))
    servers = rows(cur, f"select * from mcp_servers where tenant_id=? and name in ({marks})", (TENANT, *SERVER_NAMES))
    for s in servers:
        env = json.loads(s.get("env_json") or "{}")
        s["env_json"] = json.dumps({k: "" for k in env}, ensure_ascii=False)
        s["url"] = None
        s["command"] = ""
        s["args_json"] = "[]"
        s["cwd"] = ""
        s["discovered_tools_json"] = "[]"
    bundle["mcp_servers"] = servers

    # 绑定关系（只保留这些员工 → 这些资产）
    if agent_ids:
        marks = ",".join("?" * len(agent_ids))
        bind = rows(
            cur,
            f"select * from agent_resource_bindings where tenant_id=? and agent_id in ({marks}) and status='active'",
            (TENANT, *agent_ids),
        )
        keep = set(kb_ids) | set(skill_ids) | {t["id"] for t in bundle["tools"]}
        keep |= {g["id"] for g in bundle["general_skills"]}
        bundle["agent_resource_bindings"] = [b for b in bind if b["resource_id"] in keep]

    if not raw:
        bundle = scrub(bundle)

    out.mkdir(parents=True, exist_ok=True)
    (out / "employees").mkdir(exist_ok=True)
    (out / "sop").mkdir(exist_ok=True)
    (out / "skills").mkdir(exist_ok=True)
    (out / "knowledge").mkdir(exist_ok=True)

    (out / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")

    # 员工卡
    res_by_agent: dict[str, dict[str, list[str]]] = {}
    kb_name = {k["id"]: k["name"] for k in bundle["knowledge_bases"]}
    sk_name = {s["id"]: s["name"] for s in bundle["skills"]}
    gs_name = {g["id"]: g["name"] for g in bundle["general_skills"]}
    tl_name = {t["id"]: t.get("display_name") or t["name"] for t in bundle["tools"]}
    for b in bundle.get("agent_resource_bindings", []):
        bucket = res_by_agent.setdefault(b["agent_id"], {})
        key = b["resource_type"]
        rid = b["resource_id"]
        label = kb_name.get(rid) or sk_name.get(rid) or gs_name.get(rid) or tl_name.get(rid)
        if label:
            bucket.setdefault(key, []).append(label)

    for i, a in enumerate(bundle["agent_profiles"], 1):
        res = res_by_agent.get(a["id"], {})
        lines = [
            f"# {a['name']}",
            "",
            f"> {md_escape(a.get('description'))}",
            "",
            "## 岗位人设（persona_prompt）",
            "",
            "```text",
            md_escape(a.get("persona_prompt")) or "（空）",
            "```",
            "",
            "## 挂了什么",
            "",
        ]
        for key, label in (("knowledge_base", "知识库"), ("skill", "SOP"), ("general_skill", "技能"), ("tool", "工具")):
            items = res.get(key) or []
            lines.append(f"- **{label}**（{len(items)}）：" + ("、".join(items) if items else "—"))
        (out / "employees" / f"{i:02d}_{safe_name(a['name'])}.md").write_text("\n".join(lines), encoding="utf-8")

    # SOP
    for i, s in enumerate(bundle["skills"], 1):
        body = render_sop(s)
        tag = SENSITIVE.get(s["skill_id"])
        if tag:
            body = f"> ⚠️ {tag}\n\n" + body
        (out / "sop" / f"{i:02d}_{safe_name(s['name'])}.md").write_text(body, encoding="utf-8")

    # 技能
    for i, g in enumerate(bundle["general_skills"], 1):
        (out / "skills" / f"{i:02d}_{safe_name(g['name'])}.md").write_text(
            f"# {g['name']}\n\n{g.get('description') or ''}\n\n---\n\n{g.get('skill_markdown') or ''}",
            encoding="utf-8",
        )

    # 知识库清单
    klines = ["# 知识库清单", "",
              "正文有两种存法：**概念页**（`knowledge_concepts.content_md`，新格式）与**分片**"
              "（`knowledge_chunks.content`，旧格式）。两者都在 `bundle.json` 里。", "",
              "| 知识库 | 文档 | 概念页 | 分片 | 桶 | 敏感度 |", "|---|---|---|---|---|---|"]
    for k in bundle["knowledge_bases"]:
        docs = sum(1 for d in bundle.get("knowledge_documents", []) if d["knowledge_base_id"] == k["id"])
        chs = sum(1 for c in bundle.get("knowledge_chunks", []) if c["knowledge_base_id"] == k["id"])
        bks = sum(1 for b in bundle.get("knowledge_buckets", []) if b["knowledge_base_id"] == k["id"])
        cps = sum(1 for c in bundle.get("knowledge_concepts", []) if c["knowledge_base_id"] == k["id"])
        klines.append(f"| {k['name']} | {docs} | {cps} | {chs} | {bks} | {SENSITIVE.get(k['name'], '🟢')} |")
    (out / "knowledge" / "清单.md").write_text("\n".join(klines) + "\n", encoding="utf-8")

    # 工具清单
    tlines = ["# 工具清单", "", "只保留定义（名称/说明/入参）。接口地址与凭据已清空，导入后需在界面上补填。", "",
              "| 工具 | 说明 | 桶 |", "|---|---|---|"]
    for t in bundle["tools"]:
        tlines.append(f"| `{t['name']}` | {(t.get('description') or '')[:40]} | {t.get('bucket')} |")
    (out / "tools").mkdir(exist_ok=True)
    (out / "tools" / "清单.md").write_text("\n".join(tlines) + "\n", encoding="utf-8")

    print("模式:", "内部未脱敏 (--raw)" if raw else "脱敏")
    print("输出目录:", out)
    print("员工", len(bundle["agent_profiles"]), "| SOP", len(bundle["skills"]),
          "| 技能", len(bundle["general_skills"]), "| 知识库", len(bundle["knowledge_bases"]),
          "| 概念页", len(bundle.get("knowledge_concepts", [])),
          "| 分片", len(bundle.get("knowledge_chunks", [])), "| 工具", len(bundle["tools"]))
    print("bundle.json 大小: %.1f KB" % ((out / "bundle.json").stat().st_size / 1024))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
