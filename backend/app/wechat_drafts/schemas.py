from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WechatSelf(BaseModel):
    model_config = ConfigDict(extra="ignore")
    username: str = ""
    name: str = ""


class WechatSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    username: str
    name: str = ""
    preview: str = ""
    time: int | float | None = None
    unreadCount: int = 0
    lastSender: str = ""
    isGroup: bool = False
    isOfficial: bool = False
    pinned: bool | None = None


class WechatSessionsResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    account: str = ""
    self: WechatSelf | None = None
    sessions: list[WechatSession] = Field(default_factory=list)
    messagesReady: bool = True


class WechatMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    side: Literal["self", "other"] = "other"
    text: str = ""
    kind: str = "other"
    time: int | float | None = None
    type: str = ""
    senderId: str = ""
    senderName: str = ""
    attaches: list[dict[str, Any]] = Field(default_factory=list)


class WechatMessagesResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    account: str = ""
    user: str = ""
    messages: list[WechatMessage] = Field(default_factory=list)
    total: int | None = None
    hasMoreBefore: bool | None = None


class WechatDraftGenerateRequest(BaseModel):
    account: str = Field(min_length=1, max_length=200)
    user: str = Field(min_length=1, max_length=200)
    agent_id: str = Field(min_length=1, max_length=200)
    sop_id: str | None = Field(default=None, max_length=200)
    guidance: str = Field(default="", max_length=2000)
    message_limit: int = Field(default=30, ge=1, le=100)


class WechatDraftResponse(BaseModel):
    draft: str
    session_id: str
    agent_id: str
    account: str
    user: str
    source_message_ids: list[str]
    read_only: bool = True
