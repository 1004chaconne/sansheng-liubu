from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.wechat_drafts.schemas import WechatMessagesResponse, WechatSessionsResponse


class WechatVibeError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 502, code: str = "WECHATVIBE_ERROR"):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class WechatVibeClient:
    def __init__(self, settings: Settings | None = None, *, transport: httpx.BaseTransport | None = None):
        self.settings = settings or get_settings()
        if not self.settings.wechatvibe_enabled:
            raise WechatVibeError("微信草稿工作台未启用", status_code=503, code="WECHATVIBE_DISABLED")
        self.base_url = self._validate_base_url(self.settings.wechatvibe_base_url)
        self.token = self._validate_token(self.settings.wechatvibe_http_token)
        timeout = httpx.Timeout(
            self.settings.wechatvibe_read_timeout_seconds,
            connect=self.settings.wechatvibe_connect_timeout_seconds,
        )
        self._client = httpx.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            trust_env=False,
        )

    @staticmethod
    def _validate_base_url(value: str) -> str:
        try:
            parsed = urlsplit(value.strip())
            port = parsed.port
        except ValueError as exc:
            raise WechatVibeError("微信副驾地址格式不正确", status_code=503, code="WECHATVIBE_CONFIG") from exc
        if (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise WechatVibeError(
                "微信副驾只能配置为本机 IPv4 回环地址",
                status_code=503,
                code="WECHATVIBE_CONFIG",
            )
        return f"http://127.0.0.1:{port}"

    @staticmethod
    def _validate_token(value: str) -> str:
        token = (value or "").strip()
        if re.fullmatch(r"[0-9a-f]{64}", token) is None:
            raise WechatVibeError(
                "微信副驾控制令牌未配置或格式不正确",
                status_code=503,
                code="WECHATVIBE_CONFIG",
            )
        return token

    def _get(self, path: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.settings.wechatvibe_enabled:
            raise WechatVibeError("微信草稿工作台未启用", status_code=503, code="WECHATVIBE_DISABLED")
        try:
            response = self._client.get(
                f"{self.base_url}{path}",
                params=params,
                headers={"X-WechatVibe-Control-Token": self.token},
            )
        except httpx.TimeoutException as exc:
            raise WechatVibeError("微信副驾响应超时", status_code=504, code="WECHATVIBE_TIMEOUT") from exc
        except httpx.HTTPError as exc:
            raise WechatVibeError("无法连接微信副驾", status_code=502, code="WECHATVIBE_UNAVAILABLE") from exc
        if response.status_code in (401, 403):
            raise WechatVibeError("微信副驾拒绝了访问", status_code=502, code="WECHATVIBE_AUTH")
        if not 200 <= response.status_code < 300:
            raise WechatVibeError("微信副驾返回异常", status_code=502, code="WECHATVIBE_UPSTREAM")
        try:
            payload = response.json()
        except ValueError as exc:
            raise WechatVibeError("微信副驾返回了无效数据", status_code=502, code="WECHATVIBE_INVALID") from exc
        if not isinstance(payload, dict):
            raise WechatVibeError("微信副驾返回了无效数据", status_code=502, code="WECHATVIBE_INVALID")
        return payload

    def sessions(self) -> WechatSessionsResponse:
        try:
            return WechatSessionsResponse.model_validate(self._get("/api/sessions"))
        except ValidationError as exc:
            raise WechatVibeError("微信会话数据格式不正确", status_code=502, code="WECHATVIBE_INVALID") from exc

    def messages(self, user: str, limit: int) -> WechatMessagesResponse:
        if not user or len(user) > 200:
            raise WechatVibeError("会话标识不正确", status_code=400, code="WECHATVIBE_INVALID")
        if not 1 <= limit <= 100:
            raise WechatVibeError("消息数量必须在 1 到 100 之间", status_code=400, code="WECHATVIBE_INVALID")
        try:
            return WechatMessagesResponse.model_validate(
                self._get("/api/messages", params={"user": user, "limit": limit})
            )
        except ValidationError as exc:
            raise WechatVibeError("微信消息数据格式不正确", status_code=502, code="WECHATVIBE_INVALID") from exc

    def media(self, user: str, message_id: str) -> tuple[bytes, str] | None:
        """取一条图片消息的原图。失败一律返回 None —— 图片只是线索，不能阻塞草稿。"""
        if not self.settings.wechatvibe_enabled or not user or not message_id:
            return None
        try:
            response = self._client.get(
                f"{self.base_url}/api/media",
                params={"user": user, "id": message_id},
                headers={"X-WechatVibe-Control-Token": self.token},
            )
        except httpx.HTTPError:
            return None
        if response.status_code != 200:
            return None
        content_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
        if not content_type.startswith("image/") or not response.content:
            return None
        return response.content, content_type

    def close(self) -> None:
        self._client.close()


def get_wechatvibe_client() -> WechatVibeClient:
    return WechatVibeClient()
