"""把微信图片交给视觉模型，转成一段可注入草稿上下文的文字线索。

复刻自 WechatVibe 的 ``bridge/image_hint.py``（同一套实测结论），要点：

* 模型串是**常量**，不走配置：``deepseek-v4-flash-vision-exp``。官方 DeepSeek 的
  ``GET /models`` 列不出它，但 ``POST /chat/completions`` 调用是通的 —— 不能靠列表
  判断可用性。
* 只对 ``api.deepseek.com`` 开启。其他 base_url 直接返回空，降级成 ``[图片]``。
* ``max_tokens`` 必须给足：模型会先"想"约 800 tokens，给小了会
  ``finish_reason=length`` 且正文为空（实测 7 张图挂 3 张）。常态 2000，截断重试 6000。
* 失败一律降级，任何异常都不许冒到草稿生成上。
"""

from __future__ import annotations

import base64
import threading
from collections import OrderedDict
from urllib.parse import urlsplit

import httpx

VISION_MODEL = "deepseek-v4-flash-vision-exp"
CHAT_PATH = "/chat/completions"
MAX_TOKENS = 2000
RETRY_MAX_TOKENS = 6000
DEFAULT_TIMEOUT = 15.0
MAX_PER_REQUEST = 5
MAX_HINT_CHARS = 520
SUPPORTED_MIMES = ("image/jpeg", "image/png", "image/gif", "image/webp")
CACHE_SIZE = 256

PROMPT = (
    "这是一张外贸/货代业务聊天里出现的图片。请用 2-4 句简体中文客观描述，按顺序说：\n"
    "(1) 它是什么：提单/装箱单/报价截图/聊天截图/表格/实物照片等，先一句话定性；\n"
    "(2) 如果是实物或货物照片：说清货物品名与品类（例：木质桌子、办公椅、金属货架、"
    "纸箱装的日用百货）、材质（木/金属/塑料/玻璃/布艺等）、可见的数量或包装方式"
    "（散装/纸箱/托盘/木架/缠绕膜）；认不出确切品名就描述可见形态与材质"
    "（例：\"长方形桌面配四条桌腿，表面是木纹\"），不要硬套一个品名；\n"
    "(3) 如果是单据或截图：说清能看到的关键信息（单号、港口、箱型、船名、日期、公司名、金额等）；\n"
    "(4) 画面是否清晰。\n"
    "要求：看不清或图上没有的信息就直说看不到，绝对不要猜测、补全或推算任何数字；"
    "只描述你真实看到的内容，不要给建议、不要推测对方意图。"
)

_cache: "OrderedDict[str, str]" = OrderedDict()
_lock = threading.Lock()


def vision_model_for(base_url: str | None) -> str:
    """只有官方 DeepSeek 才开视觉；其他网关一律返回空，让调用方降级。"""
    try:
        if urlsplit(str(base_url or "")).hostname != "api.deepseek.com":
            return ""
    except ValueError:
        return ""
    return VISION_MODEL


def cached(message_id: str) -> str | None:
    with _lock:
        if message_id in _cache:
            _cache.move_to_end(message_id)
            return _cache[message_id]
    return None


def remember(message_id: str, hint: str) -> None:
    if not message_id or not hint:
        return
    with _lock:
        _cache[message_id] = hint[:MAX_HINT_CHARS]
        _cache.move_to_end(message_id)
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)


def _post(url: str, headers: dict[str, str], payload: dict, timeout: float) -> dict | None:
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _content_of(body: dict) -> str:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):  # 少数实现返回分段结构
        parts = [p.get("text") for p in content if isinstance(p, dict) and isinstance(p.get("text"), str)]
        return "".join(parts).strip()
    return ""


def _truncated(body: dict) -> bool:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return False
    return isinstance(choices[0], dict) and choices[0].get("finish_reason") == "length"


def describe(*, base_url: str, api_key: str, data: bytes, mime: str) -> str:
    """返回图片描述；任何失败都返回空串，由调用方降级成 ``[图片]``。"""
    model = vision_model_for(base_url)
    if not model or not api_key or not data or mime not in SUPPORTED_MIMES:
        return ""
    try:
        encoded = base64.b64encode(data).decode("ascii")
    except (TypeError, ValueError):
        return ""
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
            ],
        }
    ]
    url = str(base_url).rstrip("/") + CHAT_PATH
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    body = _post(
        url,
        headers,
        {"model": model, "max_tokens": MAX_TOKENS, "messages": messages},
        DEFAULT_TIMEOUT,
    )
    hint = _content_of(body) if body else ""
    if body and (_truncated(body) or not hint):
        # 被思考吃光或返回空：给足额度再试一次，与副驾的处理保持一致。
        retry = _post(
            url,
            headers,
            {"model": model, "max_tokens": RETRY_MAX_TOKENS, "messages": messages},
            DEFAULT_TIMEOUT,
        )
        hint = _content_of(retry) if retry else hint
    return hint.strip()[:MAX_HINT_CHARS]
