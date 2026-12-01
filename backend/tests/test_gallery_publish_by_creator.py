"""开放广场：创建者自助上架 SOP / 知识库 / 工具 / 技能。

产品既有范式见 ``general_skills.publish_general_skill_to_gallery``：
admin 或员工 owner 可把该员工下的私有资源提升到广场，非 owner 一律 403。
本文件把同一范式钉在 SOP、知识库、工具三类上。
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.agents.branching import (
    ensure_knowledge_base_version,
    ensure_private_resource_binding,
    is_open_gallery_resource,
)
from app.api import agents as agents_api
from app.api import general_skills as general_skills_api
from app.api import knowledge_bases as knowledge_bases_api
from app.api import skills as skills_api
from app.api import tools as tools_api
from app.db import get_session
from app.db.models import (
    AgentKnowledgeBranch,
    AgentProfile,
    AgentResourceBinding,
    GeneralSkill,
    KnowledgeBase,
    Skill,
    Tenant,
    Tool,
    User,
)
from app.security.auth import get_current_user

TENANT = "tenant_demo"


def _user(user_id: str, username: str, role: str = "member") -> User:
    return User(id=user_id, tenant_id=TENANT, username=username, role=role, password_hash="x")


def _seed(db: Session) -> dict[str, User]:
    owner = _user("user_owner", "jinzanzan")
    other = _user("user_other", "tongshi")
    admin = _user("user_admin", "admin", "admin")
    db.add(Tenant(id=TENANT, name="Demo"))
    db.add_all([owner, other, admin])
    db.add(AgentProfile(id="agent_overall", tenant_id=TENANT, name="开放广场", is_overall=True))
    db.add(
        AgentProfile(
            id="agent_mine",
            tenant_id=TENANT,
            name="先贝",
            is_overall=False,
            metadata_json={"owner_user_id": owner.id, "owner_username": owner.username},
        )
    )
    db.add(
        AgentProfile(
            id="agent_theirs",
            tenant_id=TENANT,
            name="别人的员工",
            is_overall=False,
            metadata_json={"owner_user_id": other.id, "owner_username": other.username},
        )
    )
    db.commit()
    return {"owner": owner, "other": other, "admin": admin}


def _sop(db: Session, agent_id: str = "agent_mine") -> Skill:
    graph = {
        "skill_id": "sop_xianbei",
        "name": "先贝SOP",
        "nodes": [
            {
                "node_id": "start",
                "type": "response",
                "name": "回复",
                "instruction": "回复用户",
                "allowed_actions": ["answer_user"],
            }
        ],
        "start_node_id": "start",
        "terminal_node_ids": ["start"],
    }
    skill = Skill(
        id="skill_row_xianbei",
        tenant_id=TENANT,
        skill_id="sop_xianbei",
        version="1.0.0",
        name="先贝SOP",
        content_json=graph,
        status="published",
    )
    db.add(skill)
    db.flush()
    branch = agents_api.ensure_agent_skill_branch(db, TENANT, agent_id, skill)
    branch.status = "active"
    ensure_private_resource_binding(db, TENANT, agent_id, "skill", skill.id, "active")
    db.commit()
    return skill


def _tool(db: Session, agent_id: str = "agent_mine") -> Tool:
    tool = Tool(
        id="tool_xianbei",
        tenant_id=TENANT,
        name="xianbei.lookup",
        display_name="先贝查询",
        method="POST",
        url="https://example.com/api/lookup",
        enabled=True,
    )
    db.add(tool)
    db.flush()
    ensure_private_resource_binding(db, TENANT, agent_id, "tool", tool.id, "active")
    db.commit()
    return tool


def _knowledge_base(db: Session, agent_id: str = "agent_mine") -> KnowledgeBase:
    kb = KnowledgeBase(id="kb_xianbei", tenant_id=TENANT, name="先贝知识库")
    db.add(kb)
    db.flush()
    ensure_knowledge_base_version(db, kb)
    db.add(
        AgentKnowledgeBranch(
            tenant_id=TENANT,
            agent_id=agent_id,
            knowledge_base_id=kb.id,
            status="active",
        )
    )
    db.commit()
    return kb


def _general_skill(db: Session, agent_id: str = "agent_mine") -> GeneralSkill:
    skill = GeneralSkill(
        id="genskill_xianbei",
        tenant_id=TENANT,
        slug="xianbei-skill",
        name="先贝技能",
        skill_markdown="# 先贝技能",
        status="published",
    )
    db.add(skill)
    db.flush()
    binding = general_skills_api._ensure_general_skill_binding(
        db, TENANT, agent_id, skill.id, metadata_json=skill.metadata_json or {}
    )
    binding.status = "active"
    db.commit()
    return skill


def _client(db: Session, user: User) -> TestClient:
    app = FastAPI()
    app.include_router(agents_api.enterprise_router)
    app.include_router(skills_api.router)
    app.include_router(tools_api.router)
    app.include_router(knowledge_bases_api.router)
    app.include_router(general_skills_api.router)
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _overall_binding(db: Session, resource_type: str, resource_id: str) -> AgentResourceBinding | None:
    return db.exec(
        select(AgentResourceBinding).where(
            AgentResourceBinding.tenant_id == TENANT,
            AgentResourceBinding.agent_id == "agent_overall",
            AgentResourceBinding.resource_type == resource_type,
            AgentResourceBinding.resource_id == resource_id,
        )
    ).first()


def _session() -> Session:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_member_owner_publishes_own_sop_to_gallery() -> None:
    with _session() as db:
        users = _seed(db)
        skill = _sop(db)
        client = _client(db, users["owner"])

        response = client.post(
            "/api/enterprise/agents/agent_mine/skills/sop_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "skill", db.get(Skill, skill.id)) is True
        assert _overall_binding(db, "skill", skill.id) is not None


def test_member_owner_publishes_own_knowledge_base_to_gallery() -> None:
    with _session() as db:
        users = _seed(db)
        kb = _knowledge_base(db)
        client = _client(db, users["owner"])

        response = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "knowledge_base", db.get(KnowledgeBase, kb.id)) is True


def test_member_owner_publishes_own_tool_to_gallery() -> None:
    with _session() as db:
        users = _seed(db)
        tool = _tool(db)
        client = _client(db, users["owner"])

        response = client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "tool", db.get(Tool, tool.id)) is True
        assert _overall_binding(db, "tool", tool.id) is not None


def test_member_owner_publishes_own_general_skill_to_gallery() -> None:
    """技能侧已有正确范式，作为回归基线钉住。"""
    with _session() as db:
        users = _seed(db)
        skill = _general_skill(db)
        client = _client(db, users["owner"])

        response = client.post(
            "/api/enterprise/general-skills/xianbei-skill/publish-to-gallery",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(
            db, TENANT, "general_skill", db.get(GeneralSkill, skill.id)
        ) is True


def test_member_cannot_publish_another_members_sop() -> None:
    with _session() as db:
        users = _seed(db)
        _sop(db, agent_id="agent_mine")
        client = _client(db, users["other"])

        response = client.post(
            "/api/enterprise/agents/agent_mine/skills/sop_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 403, response.text


def test_member_cannot_publish_another_members_tool() -> None:
    with _session() as db:
        users = _seed(db)
        _tool(db, agent_id="agent_mine")
        client = _client(db, users["other"])

        response = client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 403, response.text


def test_member_cannot_publish_another_members_knowledge_base() -> None:
    with _session() as db:
        users = _seed(db)
        kb = _knowledge_base(db, agent_id="agent_mine")
        client = _client(db, users["other"])

        response = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )

        assert response.status_code == 403, response.text


def test_publishing_is_idempotent_for_tool() -> None:
    with _session() as db:
        users = _seed(db)
        _tool(db)
        client = _client(db, users["owner"])
        url = "/api/enterprise/agents/agent_mine/tools/tool_xianbei/promote-to-overall"

        first = client.post(url, params={"tenant_id": TENANT})
        second = client.post(url, params={"tenant_id": TENANT})

        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        bindings = db.exec(
            select(AgentResourceBinding).where(
                AgentResourceBinding.tenant_id == TENANT,
                AgentResourceBinding.agent_id == "agent_overall",
                AgentResourceBinding.resource_type == "tool",
                AgentResourceBinding.resource_id == "tool_xianbei",
            )
        ).all()
        assert len(bindings) == 1


def test_admin_can_still_publish_member_resource() -> None:
    with _session() as db:
        users = _seed(db)
        skill = _sop(db)
        client = _client(db, users["admin"])

        response = client.post(
            "/api/enterprise/agents/agent_mine/skills/sop_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "skill", db.get(Skill, skill.id)) is True


# ---------------------------------------------------------------------------
# 下架：发布者可以撤回自己上传的广场资源，但不能动别人的
# ---------------------------------------------------------------------------


def _publish_sop(db: Session, client: TestClient) -> Skill:
    response = client.post(
        "/api/enterprise/agents/agent_mine/skills/sop_xianbei/promote-to-overall",
        params={"tenant_id": TENANT},
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    return db.get(Skill, "skill_row_xianbei")


def test_publisher_can_archive_own_gallery_sop() -> None:
    with _session() as db:
        users = _seed(db)
        _sop(db)
        client = _client(db, users["owner"])
        _publish_sop(db, client)

        response = client.post(
            "/api/enterprise/skills/sop_xianbei/archive", params={"tenant_id": TENANT}
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert db.get(Skill, "skill_row_xianbei").status == "archived"


def test_publisher_cannot_archive_others_gallery_sop() -> None:
    with _session() as db:
        users = _seed(db)
        _sop(db)
        owner_client = _client(db, users["owner"])
        _publish_sop(db, owner_client)

        other_client = _client(db, users["other"])
        response = other_client.post(
            "/api/enterprise/skills/sop_xianbei/archive", params={"tenant_id": TENANT}
        )

        assert response.status_code == 403, response.text
        db.expire_all()
        assert db.get(Skill, "skill_row_xianbei").status == "published"


def test_admin_can_archive_any_gallery_sop() -> None:
    with _session() as db:
        users = _seed(db)
        _sop(db)
        owner_client = _client(db, users["owner"])
        _publish_sop(db, owner_client)

        admin_client = _client(db, users["admin"])
        response = admin_client.post(
            "/api/enterprise/skills/sop_xianbei/archive", params={"tenant_id": TENANT}
        )

        assert response.status_code == 200, response.text


def test_publisher_can_archive_own_gallery_general_skill() -> None:
    with _session() as db:
        users = _seed(db)
        _general_skill(db)
        client = _client(db, users["owner"])
        published = client.post(
            "/api/enterprise/general-skills/xianbei-skill/publish-to-gallery",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )
        assert published.status_code == 200, published.text

        response = client.post(
            "/api/enterprise/general-skills/xianbei-skill/archive", params={"tenant_id": TENANT}
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert db.get(GeneralSkill, "genskill_xianbei").status == "archived"


def test_publisher_can_archive_own_gallery_knowledge_base() -> None:
    with _session() as db:
        users = _seed(db)
        kb = _knowledge_base(db)
        client = _client(db, users["owner"])
        published = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )
        assert published.status_code == 200, published.text

        response = client.put(
            f"/api/enterprise/knowledge-bases/{kb.id}",
            json={"tenant_id": TENANT, "status": "archived"},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert db.get(KnowledgeBase, kb.id).status == "archived"


def test_publisher_cannot_edit_gallery_knowledge_base_name() -> None:
    """下架可以，改内容仍仅管理员。"""
    with _session() as db:
        users = _seed(db)
        kb = _knowledge_base(db)
        client = _client(db, users["owner"])
        community = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )
        assert community.status_code == 200, community.text

        response = client.put(
            f"/api/enterprise/knowledge-bases/{kb.id}",
            json={"tenant_id": TENANT, "name": "改名试试"},
        )

        assert response.status_code == 403, response.text


def test_publisher_can_demote_own_gallery_tool() -> None:
    with _session() as db:
        users = _seed(db)
        _tool(db)
        client = _client(db, users["owner"])
        published = client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )
        assert published.status_code == 200, published.text

        response = client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/demote-from-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 200, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "tool", db.get(Tool, "tool_xianbei")) is False


def test_publisher_cannot_demote_others_gallery_tool() -> None:
    with _session() as db:
        users = _seed(db)
        _tool(db)
        owner_client = _client(db, users["owner"])
        published = owner_client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/promote-to-overall",
            params={"tenant_id": TENANT},
        )
        assert published.status_code == 200, published.text

        other_client = _client(db, users["other"])
        response = other_client.post(
            "/api/enterprise/agents/agent_mine/tools/tool_xianbei/demote-from-overall",
            params={"tenant_id": TENANT},
        )

        assert response.status_code == 403, response.text
        db.expire_all()
        assert is_open_gallery_resource(db, TENANT, "tool", db.get(Tool, "tool_xianbei")) is True


def test_archived_knowledge_base_can_be_published_again() -> None:
    """下架只是撤回，发布者可以重新上架。"""
    with _session() as db:
        users = _seed(db)
        kb = _knowledge_base(db)
        client = _client(db, users["owner"])
        published = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )
        assert published.status_code == 200, published.text
        archived = client.put(
            f"/api/enterprise/knowledge-bases/{kb.id}",
            json={"tenant_id": TENANT, "status": "archived"},
        )
        assert archived.status_code == 200, archived.text
        db.expire_all()
        assert db.get(KnowledgeBase, kb.id).status == "archived"

        again = client.post(
            f"/api/enterprise/knowledge-bases/{kb.id}/promote-to-overall",
            params={"tenant_id": TENANT, "agent_id": "agent_mine"},
        )

        assert again.status_code == 200, again.text
        db.expire_all()
        assert db.get(KnowledgeBase, kb.id).status == "active"
