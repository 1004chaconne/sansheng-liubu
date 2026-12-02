# ruff: noqa: B008
from __future__ import annotations

from collections.abc import Generator

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.db import get_session
from app.db.models import User
from app.security.auth import get_current_user
from app.wechat_drafts.client import WechatVibeClient, WechatVibeError, get_wechatvibe_client
from app.wechat_drafts.schemas import (
    WechatDraftGenerateRequest,
    WechatDraftResponse,
    WechatMessagesResponse,
    WechatSessionsResponse,
)
from app.wechat_drafts.service import generate_draft

router = APIRouter(prefix="/api/wechat-drafts", tags=["wechat-drafts"])


def _client_dependency() -> Generator[WechatVibeClient, None, None]:
    try:
        client = get_wechatvibe_client()
    except WechatVibeError as exc:
        _raise_client_error(exc)
    try:
        yield client
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


def _raise_client_error(exc: WechatVibeError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": str(exc)},
    ) from exc


@router.get("/sessions", response_model=WechatSessionsResponse)
def list_sessions(
    current_user: User = Depends(get_current_user),
    client: WechatVibeClient = Depends(_client_dependency),
) -> WechatSessionsResponse:
    try:
        return client.sessions()
    except WechatVibeError as exc:
        _raise_client_error(exc)


@router.get("/messages", response_model=WechatMessagesResponse)
def list_messages(
    user: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    client: WechatVibeClient = Depends(_client_dependency),
) -> WechatMessagesResponse:
    try:
        return client.messages(user, limit)
    except WechatVibeError as exc:
        _raise_client_error(exc)


@router.post("/generate", response_model=WechatDraftResponse)
def create_draft(
    payload: WechatDraftGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_session),
    client: WechatVibeClient = Depends(_client_dependency),
) -> WechatDraftResponse:
    try:
        window = client.messages(payload.user, payload.message_limit)
    except WechatVibeError as exc:
        _raise_client_error(exc)
    if payload.account and window.account and payload.account != window.account:
        raise HTTPException(status_code=409, detail="微信账号已切换，请刷新会话列表")
    return generate_draft(db, current_user, payload, window, client)
