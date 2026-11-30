from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import get_session
from app.db.models import User
from app.security.auth import get_current_user
from app.wechat_drafts import router as draft_router
from app.wechat_drafts import service
from app.wechat_drafts.client import WechatVibeClient, WechatVibeError
from app.wechat_drafts.router import router
from app.wechat_drafts.schemas import WechatMessagesResponse


def _settings(**overrides):
    values = {
        "wechatvibe_enabled": True,
        "wechatvibe_base_url": "http://127.0.0.1:18999",
        "wechatvibe_http_token": "a" * 64,
        "wechatvibe_connect_timeout_seconds": 1.0,
        "wechatvibe_read_timeout_seconds": 2.0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _user() -> User:
    return User(
        id="user_draft",
        tenant_id="tenant_draft",
        username="draft_user",
        role="admin",
        password_hash="x",
    )


def test_client_only_uses_read_only_endpoints() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/sessions":
            return httpx.Response(200, json={"sessions": [], "account": "wx"})
        return httpx.Response(200, json={"messages": [], "account": "wx", "user": "alice"})

    client = WechatVibeClient(_settings(), transport=httpx.MockTransport(handler))
    client.sessions()
    client.messages("alice", 20)

    assert [(item.method, item.url.path) for item in requests] == [
        ("GET", "/api/sessions"),
        ("GET", "/api/messages"),
    ]
    assert requests[0].headers["X-WechatVibe-Control-Token"] == "a" * 64
    assert requests[1].url.params["user"] == "alice"
    assert requests[1].url.params["limit"] == "20"


def test_disabled_client_fails_before_address_and_token_validation() -> None:
    with pytest.raises(WechatVibeError) as exc:
        WechatVibeClient(_settings(wechatvibe_enabled=False, wechatvibe_base_url="", wechatvibe_http_token=""))
    assert exc.value.status_code == 503
    assert exc.value.code == "WECHATVIBE_DISABLED"


def test_route_maps_client_configuration_errors_to_structured_503(monkeypatch) -> None:
    def unavailable():
        raise WechatVibeError("微信草稿工作台未启用", status_code=503, code="WECHATVIBE_DISABLED")

    monkeypatch.setattr(draft_router, "get_wechatvibe_client", unavailable)
    response = _client(monkeypatch).get("/api/wechat-drafts/sessions")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "WECHATVIBE_DISABLED"


@pytest.mark.parametrize(
    "base_url",
    ["https://example.com", "http://0.0.0.0:18999", "http://127.0.0.1.example.com:18999"],
)
def test_client_rejects_non_loopback_base_url(base_url: str) -> None:
    with pytest.raises(WechatVibeError) as exc:
        WechatVibeClient(_settings(wechatvibe_base_url=base_url))
    assert exc.value.status_code == 503


def test_client_does_not_follow_redirects() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://127.0.0.1:18999/api/wechat-send"})

    client = WechatVibeClient(_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(WechatVibeError) as exc:
        client.sessions()
    assert exc.value.status_code == 502


def _client(monkeypatch) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_session] = lambda: None
    monkeypatch.setattr(service, "_ensure_chat_agent_available", lambda *args, **kwargs: None)
    return TestClient(app)


def test_generate_draft_injects_server_side_context_and_never_sends(monkeypatch) -> None:
    messages = {
        "account": "wx",
        "messages": [
            {"id": "m1", "side": "other", "text": "请帮我报价", "kind": "text", "time": 1},
            {"id": "m2", "side": "self", "text": "请提供品名和重量", "kind": "text", "time": 2},
        ],
    }
    fake_client = SimpleNamespace(
        messages=lambda user, limit: WechatMessagesResponse.model_validate(messages)
    )
    captured: dict[str, object] = {}

    class FakeAgentLoop:
        def __init__(self, db):
            pass

        def handle_turn(self, request):
            captured["request"] = request
            return SimpleNamespace(reply="建议回复：请补充货物信息。", session_id="session_draft", runtime_error_code=None)

    monkeypatch.setattr(draft_router, "get_wechatvibe_client", lambda: fake_client)
    monkeypatch.setattr(service, "AgentLoop", FakeAgentLoop)
    client = _client(monkeypatch)

    response = client.post(
        "/api/wechat-drafts/generate",
        json={"account": "wx", "user": "alice", "agent_id": "agent_sales", "guidance": "语气简洁"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["draft"] == "建议回复：请补充货物信息。"
    assert response.json()["user"] == "alice"
    request = captured["request"]
    assert request.tenant_id == "tenant_draft"
    assert request.user_id == "user_draft"
    assert request.agent_id == "agent_sales"
    assert request.channel == "wechat_draft"
    assert request._read_only is True
    assert "请帮我报价" in request.context_injection
    assert "会话：alice" in request.context_injection
    assert "语气简洁" in request.message
    assert not hasattr(fake_client, "send")
