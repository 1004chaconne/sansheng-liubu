import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.api.tools import (
    MCP_APP_RESOURCE_MAX_BYTES,
    _extract_app_resource,
    bind_mcp_server_tools,
    create_mcp_server,
    call_mcp_app_tool,
    delete_mcp_server,
    discover_mcp_tools,
    discover_mcp_tools_adhoc,
    get_mcp_app_resource,
    get_mcp_server,
    list_mcp_servers,
    list_tools,
    sync_mcp_tools,
    update_mcp_server,
)
from app.db.models import MCPServer, Tenant, Tool, User
from app.db.models import AgentProfile, AgentResourceBinding
from app.tools.tool_executor import ToolExecutor
from app.tools.mcp_client import (
    MCPClientError,
    discover_mcp_server,
    execute_mcp_tool_result,
    read_mcp_resource,
)
from app.tools.tool_schema import (
    MCPDiscoverRequest,
    MCPAppToolCallRequest,
    MCPServerConnection,
    MCPServerCreateRequest,
    MCPServerUpdateRequest,
    MCPSyncRequest,
    ToolCall,
)


def _admin_user() -> User:
    return User(id="user_admin", tenant_id="tenant_demo", username="ops", role="admin", password_hash="test")


def _member_user() -> User:
    return User(id="user_member", tenant_id="tenant_demo", username="member", role="member", password_hash="test")


def test_discover_builtin_mcp_server_lists_tools() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        response = discover_mcp_tools_adhoc(
            MCPDiscoverRequest(
                tenant_id="tenant_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _member_user(),
        )

        assert response.success is True
        names = {tool.name for tool in response.tools}
        assert {"echo", "sum", "product_lookup"} <= names
        echo = next(tool for tool in response.tools if tool.name == "echo")
        assert echo.input_schema["properties"]["text"]["type"] == "string"


def test_discover_stdio_mcp_server_lists_tools() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        response = discover_mcp_tools_adhoc(
            MCPDiscoverRequest(
                tenant_id="tenant_demo",
                connection=MCPServerConnection(
                    transport="stdio",
                    command=sys.executable,
                    args=[str(_mock_mcp_server_path())],
                ),
            ),
            db,
            _member_user(),
        )

        assert response.success is True
        names = {tool.name for tool in response.tools}
        assert {"echo", "sum", "product_lookup"} <= names


def test_mcp_apps_negotiation_preserves_metadata_and_resource() -> None:
    config = {
        "transport": "stdio",
        "command": sys.executable,
        "args": [str(_mock_mcp_apps_server_path())],
        "apps_mode": "auto",
    }

    discovery = discover_mcp_server(config)
    tool = discovery["tools"][0]
    assert "io.modelcontextprotocol/ui" in discovery["server_capabilities"]["extensions"]
    assert tool["app"] == {
        "resource_uri": "ui://staffdeck/demo-card",
        "visibility": ["model", "app"],
    }
    assert tool["annotations"]["readOnlyHint"] is True

    result = execute_mcp_tool_result(config, {"message": "hello"}, tool_name="render_card")
    assert result["data"] == {"message": "hello"}
    assert result["meta"] == {"ui": {"render": True}}

    resource = read_mcp_resource(config, "ui://staffdeck/demo-card")
    assert resource["contents"][0]["mimeType"] == "text/html;profile=mcp-app"


def test_mcp_apps_capability_is_not_advertised_when_disabled() -> None:
    discovery = discover_mcp_server(
        {
            "transport": "stdio",
            "command": sys.executable,
            "args": [str(_mock_mcp_apps_server_path())],
            "apps_mode": "disabled",
        }
    )

    assert discovery["server_capabilities"]["extensions"] == {}


def test_mcp_app_resource_limit_is_ten_mib() -> None:
    assert MCP_APP_RESOURCE_MAX_BYTES == 10 * 1024 * 1024
    accepted = "x" * (2 * 1024 * 1024 + 1)
    text, _meta = _extract_app_resource(
        {
            "contents": [
                {
                    "uri": "ui://staffdeck/large-card",
                    "mimeType": "text/html;profile=mcp-app",
                    "text": accepted,
                }
            ]
        },
        "ui://staffdeck/large-card",
    )
    assert text == accepted

    with pytest.raises(MCPClientError, match="10 MiB"):
        _extract_app_resource(
            {
                "contents": [
                    {
                        "uri": "ui://staffdeck/too-large",
                        "mimeType": "text/html;profile=mcp-app",
                        "text": "x" * (MCP_APP_RESOURCE_MAX_BYTES + 1),
                    }
                ]
            },
            "ui://staffdeck/too-large",
        )


def test_synced_mcp_app_renders_and_calls_read_only_tool() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(
                id="agent_overall",
                tenant_id="tenant_demo",
                name="整体智能体",
                is_overall=True,
            )
        )
        db.commit()
        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="apps_demo",
                connection=MCPServerConnection(
                    transport="stdio",
                    command=sys.executable,
                    args=[str(_mock_mcp_apps_server_path())],
                ),
                apps_mode="auto",
            ),
            db,
            _admin_user(),
        )
        discovery = discover_mcp_tools(
            server.id,
            MCPDiscoverRequest(tenant_id="tenant_demo"),
            db,
            _admin_user(),
        )
        assert discovery.success is True
        assert discovery.tools[0].app is not None
        sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["render_card"]),
            db,
            current_user=_admin_user(),
        )

        result = ToolExecutor(db).execute(
            "tenant_demo",
            ToolCall(name="apps_demo.render_card", arguments={"message": "hello"}),
            agent_id="agent_overall",
            session_id="session_demo",
        )
        assert result.success is True
        assert result.mcp_app is not None
        assert result.mcp_app.resource_uri == "ui://staffdeck/demo-card"
        assert result.mcp_metadata == {"ui": {"render": True}}

        resource = get_mcp_app_resource(
            server.id,
            "tenant_demo",
            "ui://staffdeck/demo-card",
            "agent_overall",
            db,
            _admin_user(),
        )
        assert "Demo App" in resource.text
        assert resource.meta["ui"]["permissions"] == ["clipboard-write"]

        app_call = call_mcp_app_tool(
            server.id,
            MCPAppToolCallRequest(
                tenant_id="tenant_demo",
                tool_name="render_card",
                arguments={"message": "from app"},
                agent_id="agent_overall",
            ),
            db,
            _admin_user(),
        )
        assert app_call.success is True
        assert app_call.result is not None
        assert app_call.result.data == {"message": "from app"}
        assert app_call.result.mcp_app is None


def test_mcp_app_side_effect_call_requires_confirmation() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(
                id="agent_overall",
                tenant_id="tenant_demo",
                name="整体智能体",
                is_overall=True,
            )
        )
        server = MCPServer(
            id="server_apps_write",
            tenant_id="tenant_demo",
            name="apps_write",
            transport="stdio",
            command=sys.executable,
            args_json=[str(_mock_mcp_apps_server_path())],
            apps_mode="auto",
            enabled=True,
        )
        db.add(server)
        tool = Tool(
            id="tool_apps_write",
            tenant_id="tenant_demo",
            name="apps_write.render_card",
            display_name="render_card",
            tool_type="mcp",
            method="POST",
            url="mcp://apps_write/render_card",
            mcp_server_id=server.id,
            config_json={
                "tool": "render_card",
                "mcp_apps": {
                    "resource_uri": "ui://staffdeck/demo-card",
                    "visibility": ["model", "app"],
                },
                "mcp_annotations": {},
            },
            enabled=True,
        )
        db.add(tool)
        db.add(
            AgentResourceBinding(
                tenant_id="tenant_demo",
                agent_id="agent_overall",
                resource_type="tool",
                resource_id=tool.id,
                status="active",
            )
        )
        db.commit()

        response = call_mcp_app_tool(
            server.id,
            MCPAppToolCallRequest(
                tenant_id="tenant_demo",
                tool_name="render_card",
                arguments={"message": "write"},
                agent_id="agent_overall",
            ),
            db,
            _admin_user(),
        )

        assert response.success is False
        assert response.requires_confirmation is True


def test_mcp_app_sop_specific_call_requires_active_sop() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(
                id="agent_overall",
                tenant_id="tenant_demo",
                name="整体智能体",
                is_overall=True,
            )
        )
        server = MCPServer(
            id="server_apps_sop",
            tenant_id="tenant_demo",
            name="apps_sop",
            transport="stdio",
            command=sys.executable,
            args_json=[str(_mock_mcp_apps_server_path())],
            apps_mode="auto",
            enabled=True,
        )
        db.add(server)
        tool = Tool(
            id="tool_apps_sop",
            tenant_id="tenant_demo",
            name="apps_sop.render_card",
            display_name="render_card",
            tool_type="mcp",
            method="POST",
            url="mcp://apps_sop/render_card",
            mcp_server_id=server.id,
            config_json={
                "tool": "render_card",
                "mcp_apps": {
                    "resource_uri": "ui://staffdeck/demo-card",
                    "visibility": ["model", "app"],
                },
                "mcp_annotations": {"readOnlyHint": True},
            },
            capability_scope="sop_specific",
            allowed_skills_json=["skill_allowed"],
            enabled=True,
        )
        db.add(tool)
        db.add(
            AgentResourceBinding(
                tenant_id="tenant_demo",
                agent_id="agent_overall",
                resource_type="tool",
                resource_id=tool.id,
                status="active",
            )
        )
        db.commit()

        with pytest.raises(HTTPException) as exc_info:
            call_mcp_app_tool(
                server.id,
                MCPAppToolCallRequest(
                    tenant_id="tenant_demo",
                    tool_name="render_card",
                    arguments={"message": "read"},
                    agent_id="agent_overall",
                ),
                db,
                _admin_user(),
            )

        assert exc_info.value.status_code == 403


def test_sync_mcp_tools_imports_tools_and_executes() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                display_name="内置 Demo MCP",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )

        sync = sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            current_user=_admin_user(),
        )

        assert sync.success is True
        assert sync.imported == ["echo"]

        tools = db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).all()
        assert len(tools) == 1
        imported = tools[0]
        assert imported.name == "builtin_demo.echo"
        assert imported.tool_type == "mcp"
        assert imported.config_json == {"tool": "echo"}
        assert imported.input_schema["properties"]["text"]["type"] == "string"
        # display_name 应为工具名（leaf），不能是描述文本（否则列表里名字/描述会叠加）。
        assert imported.display_name == "echo"
        assert imported.description and imported.description != imported.display_name
        # 同步的工具应建立 open gallery 绑定，才能在工具广场列表中可见。
        binding = db.exec(
            select(AgentResourceBinding).where(
                AgentResourceBinding.tenant_id == "tenant_demo",
                AgentResourceBinding.resource_type == "tool",
                AgentResourceBinding.resource_id == imported.id,
            )
        ).first()
        assert binding is not None
        # 端到端：工具广场列表应能查到这个同步进来的工具。
        listed = list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_overall", db=db)
        assert any(item.name == "builtin_demo.echo" for item in listed)

        result = ToolExecutor(db).execute(
            tenant_id="tenant_demo",
            tool_call=ToolCall(name="builtin_demo.echo", arguments={"text": "hi"}),
        )
        assert result.success is True
        assert result.data == {"text": "hi", "length": 2}


def test_disabled_mcp_server_blocks_imported_tool_execution() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        server = MCPServer(
            id="server_disabled",
            tenant_id="tenant_demo",
            name="disabled",
            transport="builtin",
            enabled=False,
        )
        db.add(server)
        db.add(
            Tool(
                id="tool_disabled_server",
                tenant_id="tenant_demo",
                name="disabled.echo",
                tool_type="mcp",
                method="POST",
                url="mcp://disabled/echo",
                mcp_server_id=server.id,
                config_json={"tool": "echo"},
                enabled=True,
            )
        )
        db.commit()

        result = ToolExecutor(db).execute(
            tenant_id="tenant_demo",
            tool_call=ToolCall(
                name="disabled.echo",
                arguments={"text": "must-not-run"},
            ),
        )

        assert result.success is False
        assert result.error is not None
        assert result.error.code == "SERVER_DISABLED"


def test_sync_mcp_tools_preserves_execution_policy() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        server = MCPServer(
            id="server_builtin_policy",
            tenant_id="tenant_demo",
            name="builtin-policy",
            transport="builtin",
        )
        db.add(server)
        db.add(
            Tool(
                id="tool_policy",
                tenant_id="tenant_demo",
                name="mcp.builtin-policy.echo",
                tool_type="mcp",
                method="POST",
                url="mcp://builtin-policy/echo",
                mcp_server_id=server.id,
                config_json={"tool": "echo", "execution": {"timeout_seconds": 20}},
            )
        )
        db.commit()

        sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            current_user=_admin_user(),
        )

        tool = db.get(Tool, "tool_policy")
        assert tool is not None
        assert tool.config_json == {"tool": "echo", "execution": {"timeout_seconds": 20}}


def test_sync_mcp_tools_scoped_to_employee_binds_privately() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.add(AgentProfile(id="agent_employee", tenant_id="tenant_demo", name="数字员工", is_overall=False))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )

        sync = sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            agent_id="agent_employee",
            current_user=_admin_user(),
        )
        assert sync.success is True
        assert sync.imported == ["echo"]

        imported = db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).first()
        assert imported is not None

        # 员工范围内同步应建立私有绑定，工具只对该员工可见，不出现在工具广场。
        employee_tools = list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_employee", db=db)
        assert any(item.id == imported.id for item in employee_tools)

        plaza_tools = list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_overall", db=db)
        assert all(item.id != imported.id for item in plaza_tools)


def test_sync_is_idempotent_and_updates_schema() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )

        first = sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo"),
            db,
            current_user=_admin_user(),
        )
        assert first.success is True
        assert len(first.imported) == 3

        second = sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo"),
            db,
            current_user=_admin_user(),
        )
        assert second.success is True
        assert second.imported == []
        assert set(second.updated) == {"echo", "sum", "product_lookup"}

        tools = db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).all()
        assert len(tools) == 3


def test_discover_saved_server_marks_imported() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(
                id="agent_overall",
                tenant_id="tenant_demo",
                name="整体智能体",
                is_overall=True,
            )
        )
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )
        sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            current_user=_admin_user(),
        )

        response = discover_mcp_tools(
            server.id,
            MCPDiscoverRequest(tenant_id="tenant_demo"),
            db,
            _admin_user(),
        )

        assert response.success is True
        by_name = {tool.name: tool for tool in response.tools}
        assert by_name["echo"].imported is True
        assert by_name["echo"].tool_id is not None
        assert by_name["sum"].imported is False


def test_discover_saved_server_marks_imported_in_current_employee_scope() -> None:
    """全局存在不等于员工已导入；员工同步后才应出现在 SOP 能力目录。"""
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(
                id="agent_employee",
                tenant_id="tenant_demo",
                name="数字员工",
                is_overall=False,
            )
        )
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )
        sync_request = MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"])
        sync_mcp_tools(server.id, sync_request, db, current_user=_admin_user())

        before = discover_mcp_tools(
            server.id,
            MCPDiscoverRequest(tenant_id="tenant_demo"),
            db,
            _admin_user(),
            agent_id="agent_employee",
        )
        before_echo = {tool.name: tool for tool in before.tools}["echo"]
        assert before_echo.imported is False
        assert before_echo.tool_id is None
        assert list_tools(
            tenant_id="tenant_demo",
            bucket=None,
            agent_id="agent_employee",
            db=db,
        ) == []

        sync_mcp_tools(
            server.id,
            sync_request,
            db,
            agent_id="agent_employee",
            current_user=_admin_user(),
        )

        after = discover_mcp_tools(
            server.id,
            MCPDiscoverRequest(tenant_id="tenant_demo"),
            db,
            _admin_user(),
            agent_id="agent_employee",
        )
        after_echo = {tool.name: tool for tool in after.tools}["echo"]
        assert after_echo.imported is True
        assert after_echo.tool_id is not None
        visible = list_tools(
            tenant_id="tenant_demo",
            bucket=None,
            agent_id="agent_employee",
            db=db,
        )
        assert [tool.name for tool in visible] == ["builtin_demo.echo"]


def test_delete_mcp_server_removes_tools() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )
        sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            current_user=_admin_user(),
        )

        result = delete_mcp_server(
            server.id,
            "tenant_demo",
            db,
            agent_id=None,
            remove_tools=True,
            current_user=_admin_user(),
        )

        assert result == {"status": "deleted"}
        assert db.get(MCPServer, server.id) is None
        assert len(db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).all()) == 0


def test_delete_mcp_server_in_employee_scope_only_unbinds() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.add(AgentProfile(id="agent_employee", tenant_id="tenant_demo", name="数字员工", is_overall=False))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )
        sync_mcp_tools(
            server.id,
            MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"]),
            db,
            agent_id="agent_employee",
            current_user=_admin_user(),
        )

        result = delete_mcp_server(
            server.id,
            "tenant_demo",
            db,
            agent_id="agent_employee",
            remove_tools=True,
            current_user=_admin_user(),
        )

        assert result == {"status": "hidden"}
        # 工具集与工具行都是租户级资产,员工范围内的"移除"不得删除它们
        assert db.get(MCPServer, server.id) is not None
        assert len(db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).all()) == 1
        assert list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_employee", db=db) == []


def test_resync_restores_tools_removed_from_employee() -> None:
    """移除是可逆的:再次同步必须把工具装回来,否则私有同步的工具会永久失联。"""
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.add(AgentProfile(id="agent_employee", tenant_id="tenant_demo", name="数字员工", is_overall=False))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )
        sync_request = MCPSyncRequest(tenant_id="tenant_demo", tool_names=["echo"])
        sync_mcp_tools(server.id, sync_request, db, agent_id="agent_employee", current_user=_admin_user())
        delete_mcp_server(
            server.id,
            "tenant_demo",
            db,
            agent_id="agent_employee",
            remove_tools=True,
            current_user=_admin_user(),
        )
        assert list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_employee", db=db) == []

        sync_mcp_tools(server.id, sync_request, db, agent_id="agent_employee", current_user=_admin_user())

        restored = list_tools(tenant_id="tenant_demo", bucket=None, agent_id="agent_employee", db=db)
        assert [item.name for item in restored] == ["builtin_demo.echo"]


def test_delete_mcp_server_in_employee_scope_without_tools_returns_404() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_employee", tenant_id="tenant_demo", name="数字员工", is_overall=False))
        db.commit()

        server = create_mcp_server(
            MCPServerCreateRequest(
                tenant_id="tenant_demo",
                name="builtin_demo",
                connection=MCPServerConnection(transport="builtin"),
            ),
            db,
            _admin_user(),
        )

        with pytest.raises(HTTPException) as exc:
            delete_mcp_server(
                server.id,
                "tenant_demo",
                db,
                agent_id="agent_employee",
                remove_tools=True,
                current_user=_admin_user(),
            )
        assert exc.value.status_code == 404


def _mock_mcp_server_path() -> Path:
    return Path(__file__).resolve().parents[1] / "mock_servers" / "mcp_stdio_server.py"


def _mock_mcp_apps_server_path() -> Path:
    return Path(__file__).resolve().parents[1] / "mock_servers" / "mcp_apps_stdio_server.py"


def _test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


# ---- 成员自助创建 MCP 服务器（2026-11-30 权限调整）----
# 规则：HTTP/SSE 型人人可建（归属创建者）；stdio 型仅管理员；
#      成员可见 = 自己的 + 管理员的；可改可删 = 仅自己的。


def _http_create_request(name: str) -> MCPServerCreateRequest:
    return MCPServerCreateRequest(
        tenant_id="tenant_demo",
        name=name,
        connection=MCPServerConnection(transport="streamable_http", url="https://example.com/mcp"),
    )


def _stdio_create_request(name: str) -> MCPServerCreateRequest:
    return MCPServerCreateRequest(
        tenant_id="tenant_demo",
        name=name,
        connection=MCPServerConnection(
            transport="stdio",
            command=sys.executable,
            args=[str(_mock_mcp_server_path())],
        ),
    )


def test_member_can_create_http_mcp_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        row = create_mcp_server(_http_create_request("member-http"), db, _member_user())

        assert row.created_by == "user_member"
        stored = db.get(MCPServer, row.id)
        assert stored is not None and stored.created_by == "user_member"


def test_member_cannot_create_stdio_mcp_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        with pytest.raises(HTTPException) as exc:
            create_mcp_server(_stdio_create_request("member-stdio"), db, _member_user())
        assert exc.value.status_code == 403


def test_admin_can_create_stdio_mcp_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()

        row = create_mcp_server(_stdio_create_request("admin-stdio"), db, _admin_user())
        assert row.created_by == "user_admin"


def test_member_list_sees_own_and_admin_servers_only() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(_admin_user())
        db.add(_member_user())
        db.commit()
        other = User(id="user_other", tenant_id="tenant_demo", username="other", role="member", password_hash="test")
        db.add(other)
        db.commit()
        mine = create_mcp_server(_http_create_request("mine"), db, _member_user())
        admin_shared = create_mcp_server(_http_create_request("admin-shared"), db, _admin_user())
        theirs = create_mcp_server(_http_create_request("theirs"), db, other)

        listed = list_mcp_servers(tenant_id="tenant_demo", db=db, current_user=_member_user())
        listed_ids = {row.id for row in listed}
        assert mine.id in listed_ids
        assert admin_shared.id in listed_ids
        assert theirs.id not in listed_ids

        as_admin = list_mcp_servers(tenant_id="tenant_demo", db=db, current_user=_admin_user())
        assert {row.id for row in as_admin} == {mine.id, admin_shared.id, theirs.id}


def test_member_cannot_see_others_private_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        other = User(id="user_other", tenant_id="tenant_demo", username="other", role="member", password_hash="test")
        theirs = create_mcp_server(_http_create_request("hidden"), db, other)

        with pytest.raises(HTTPException) as exc:
            get_mcp_server(server_id=theirs.id, tenant_id="tenant_demo", db=db, current_user=_member_user())
        assert exc.value.status_code == 404


def test_member_can_update_and_delete_own_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        mine = create_mcp_server(_http_create_request("mine"), db, _member_user())

        update = MCPServerUpdateRequest(
            tenant_id="tenant_demo",
            name="mine",
            display_name="改名了",
            connection=MCPServerConnection(transport="streamable_http", url="https://example.com/v2"),
        )
        updated = update_mcp_server(server_id=mine.id, request=update, db=db, current_user=_member_user())
        assert updated.display_name == "改名了"

        result = delete_mcp_server(
            server_id=mine.id,
            tenant_id="tenant_demo",
            db=db,
            agent_id=None,
            remove_tools=True,
            current_user=_member_user(),
        )
        assert result["status"] == "deleted"
        assert db.get(MCPServer, mine.id) is None


def test_member_cannot_modify_admin_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        shared = create_mcp_server(_http_create_request("admin-shared"), db, _admin_user())

        with pytest.raises(HTTPException) as exc:
            update_mcp_server(
                server_id=shared.id,
                request=MCPServerUpdateRequest(
                    tenant_id="tenant_demo",
                    name="admin-shared",
                    connection=MCPServerConnection(transport="streamable_http", url="https://evil.example"),
                ),
                db=db,
                current_user=_member_user(),
            )
        assert exc.value.status_code == 403

        with pytest.raises(HTTPException):
            delete_mcp_server(
                server_id=shared.id,
                tenant_id="tenant_demo",
                db=db,
                agent_id=None,
                remove_tools=True,
                current_user=_member_user(),
            )


def test_member_cannot_switch_own_server_to_stdio() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        mine = create_mcp_server(_http_create_request("mine"), db, _member_user())

        with pytest.raises(HTTPException) as exc:
            update_mcp_server(
                server_id=mine.id,
                request=MCPServerUpdateRequest(
                    tenant_id="tenant_demo",
                    name="mine",
                    connection=MCPServerConnection(
                        transport="stdio",
                        command=sys.executable,
                        args=[str(_mock_mcp_server_path())],
                    ),
                ),
                db=db,
                current_user=_member_user(),
            )
        assert exc.value.status_code == 403


# ---- 员工级绑定补齐（2026-11-30：解决「看得见、调不了」）----


def _stdio_server_for_sync(db, name: str = "wkstn", *, enabled: bool = True):
    return create_mcp_server(
        MCPServerCreateRequest(
            tenant_id="tenant_demo",
            name=name,
            connection=MCPServerConnection(
                transport="stdio",
                command=sys.executable,
                args=[str(_mock_mcp_server_path())],
            ),
            enabled=enabled,
        ),
        db,
        _admin_user(),
    )


def _seed_agent(db, agent_id: str = "agent_xianbei", name: str = "先贝") -> None:
    db.add(
        AgentProfile(
            id=agent_id,
            tenant_id="tenant_demo",
            name=name,
            is_overall=False,
        )
    )
    db.commit()


def test_sync_with_agent_scope_makes_tools_callable() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        _seed_agent(db)
        server = _stdio_server_for_sync(db)

        sync_mcp_tools(
            server_id=server.id,
            request=MCPSyncRequest(tenant_id="tenant_demo"),
            db=db,
            agent_id="agent_xianbei",
            current_user=_admin_user(),
        )

        from app.agents.branching import visible_tool_rows

        callable_ids = {
            row.id
            for row in visible_tool_rows(db, "tenant_demo", "agent_xianbei", include_inactive=False)
        }
        bound = db.exec(
            select(AgentResourceBinding).where(
                AgentResourceBinding.agent_id == "agent_xianbei",
                AgentResourceBinding.resource_type == "tool",
                AgentResourceBinding.status == "active",
            )
        ).all()
        assert bound, "同步后应产生员工级绑定"
        assert {b.resource_id for b in bound} == callable_ids


def test_bind_endpoint_binds_globally_synced_tools() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        _seed_agent(db)
        server = _stdio_server_for_sync(db)

        # 先按"全局池"同步：只进广场，不产生员工绑定（先贝踩的坑）
        sync_mcp_tools(
            server_id=server.id,
            request=MCPSyncRequest(tenant_id="tenant_demo"),
            db=db,
            agent_id=None,
            current_user=_admin_user(),
        )
        from app.agents.branching import visible_tool_rows

        assert not visible_tool_rows(db, "tenant_demo", "agent_xianbei", include_inactive=False)

        result = bind_mcp_server_tools(
            server_id=server.id,
            tenant_id="tenant_demo",
            agent_id="agent_xianbei",
            db=db,
            current_user=_admin_user(),
        )
        assert result.success is True
        assert result.bound >= 3
        assert "wkstn.echo" in result.tool_names

        callable_rows = visible_tool_rows(db, "tenant_demo", "agent_xianbei", include_inactive=False)
        assert {row.name for row in callable_rows} >= {"wkstn.echo", "wkstn.sum"}


def test_bind_endpoint_requires_creator_or_admin() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        _seed_agent(db)
        other = User(id="user_other", tenant_id="tenant_demo", username="other", role="member", password_hash="test")
        db.add(other)
        db.commit()
        # 成员自建 HTTP server（避免 stdio 限制），无工具也可测权限
        mine = create_mcp_server(_http_create_request("mine-bind"), db, _member_user())

        with pytest.raises(HTTPException) as exc:
            bind_mcp_server_tools(
                server_id=mine.id,
                tenant_id="tenant_demo",
                agent_id="agent_xianbei",
                db=db,
                current_user=other,
            )
        assert exc.value.status_code == 403


def test_sync_auto_enables_disabled_server() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(
            AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True)
        )
        db.commit()
        server = _stdio_server_for_sync(db, name="off_by_default", enabled=False)
        assert db.get(MCPServer, server.id).enabled is False

        sync_mcp_tools(
            server_id=server.id,
            request=MCPSyncRequest(tenant_id="tenant_demo"),
            db=db,
            agent_id=None,
            current_user=_admin_user(),
        )

        assert db.get(MCPServer, server.id).enabled is True


def test_scope_error_explains_unbound_tool() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.commit()
        _seed_agent(db)
        server = _stdio_server_for_sync(db)
        sync_mcp_tools(
            server_id=server.id,
            request=MCPSyncRequest(tenant_id="tenant_demo"),
            db=db,
            agent_id=None,
            current_user=_admin_user(),
        )
        tool = db.exec(select(Tool).where(Tool.mcp_server_id == server.id)).first()
        assert tool is not None

        from app.tools.tool_executor import ToolExecutor

        executor = ToolExecutor(db)
        error = executor.scope_error(tool, agent_id="agent_xianbei")
        assert error is not None
        assert error.error.code == "NOT_ALLOWED"
        assert "转人工" in error.error.message


# ---- 三套口径统一 + 广场复制补自建工具（2026-11-30）----


def test_list_tools_marks_server_disabled_tool_not_executable() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.commit()
        server = _stdio_server_for_sync(db, name="toggleme")
        sync_mcp_tools(
            server_id=server.id,
            request=MCPSyncRequest(tenant_id="tenant_demo"),
            db=db,
            agent_id=None,
            current_user=_admin_user(),
        )
        rows = list_tools(tenant_id="tenant_demo", bucket=None, agent_id=None, db=db, current_user=_admin_user())
        assert all(row.executable for row in rows), "启用状态下应全部可调用"

        # 停用工具集：仍列出（便于重新启用），但标为不可调用
        db.get(MCPServer, server.id).enabled = False
        db.commit()
        rows = list_tools(tenant_id="tenant_demo", bucket=None, agent_id=None, db=db, current_user=_admin_user())
        toggle = [row for row in rows if row.mcp_server_id == server.id]
        assert toggle and all(not row.executable for row in toggle)


def test_list_tools_include_mine_adds_self_built_server_tools() -> None:
    with _test_session() as db:
        db.add(Tenant(id="tenant_demo", name="Demo"))
        db.add(AgentProfile(id="agent_overall", tenant_id="tenant_demo", name="整体智能体", is_overall=True))
        db.add(_member_user())
        db.commit()
        server = create_mcp_server(_http_create_request("mine-tools"), db, _member_user())
        db.add(
            Tool(
                id="tool_mine_1",
                tenant_id="tenant_demo",
                name="mine-tools.hello",
                tool_type="mcp",
                method="POST",
                url="mcp://mine/hello",
                mcp_server_id=server.id,
                config_json={"tool": "hello"},
                enabled=True,
            )
        )
        db.commit()

        # 未进广场：普通列表看不到
        plain = list_tools(
            tenant_id="tenant_demo", bucket=None, agent_id=None, db=db, current_user=_member_user()
        )
        assert all(row.id != "tool_mine_1" for row in plain)

        # include_mine=1：当前用户自建工具集下的工具补进来（广场复制要用）
        with_mine = list_tools(
            tenant_id="tenant_demo", bucket=None, agent_id=None, db=db,
            include_mine=True, current_user=_member_user(),
        )
        assert any(row.id == "tool_mine_1" for row in with_mine)

        # 别人看不到
        other = User(id="user_other2", tenant_id="tenant_demo", username="other2", role="member", password_hash="test")
        db.add(other)
        db.commit()
        others = list_tools(
            tenant_id="tenant_demo", bucket=None, agent_id=None, db=db,
            include_mine=True, current_user=other,
        )
        assert all(row.id != "tool_mine_1" for row in others)
