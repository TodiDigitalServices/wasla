"""Huawei HMS Push Kit, v1 server API."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlencode

import httpx

from .. import _util
from ..types import SendResult

DEFAULT_TOKEN_URL = "https://oauth-login.cloud.huawei.com/oauth2/v3/token"
DEFAULT_API_BASE = "https://push-api.cloud.huawei.com"

#: HMS Push Kit codes that mean the token is permanently invalid.
INVALID_TOKEN_CODES = frozenset({"80300007"})
#: Codes that mean our OAuth access token was rejected: refresh and retry once.
AUTH_CODES = frozenset({"80200001", "80200003"})
#: Codes for a failure on Huawei's side: the same request can succeed later.
RETRYABLE_CODES = frozenset({"81000001"})


class HmsProvider(_util.TimeoutSetting):
    """Huawei HMS Push Kit, v1 server API (Android-based EMUI / HarmonyOS 2-4 devices).

    :param app_id: AppGallery Connect app id (also the OAuth client id).
    :param app_secret: AppGallery Connect app secret (OAuth client secret).
    :param token_url: override the OAuth token URL.
    :param api_base: override the push API base URL, e.g. for a regional endpoint.
    :param transport: optional httpx transport (``httpx.MockTransport`` in tests, proxies).
    :param timeout: seconds one request (push or OAuth) may take before it fails with ``TIMEOUT``.
        Default 10, or the ``timeout`` given to :class:`~wasla.Wasla`; 0 disables the limit.
    """

    name = "hms"

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        *,
        token_url: str = DEFAULT_TOKEN_URL,
        api_base: str = DEFAULT_API_BASE,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: Optional[float] = None,
    ) -> None:
        if not app_id or not app_secret:
            raise ValueError("wasla: HMS needs app_id and app_secret")
        self.app_id = str(app_id)
        self._app_secret = str(app_secret)
        self._token_url = token_url
        self._api_base = api_base.rstrip("/")
        self._timeout = timeout
        self._http = _util.LoopBoundClient(lambda: httpx.AsyncClient(transport=transport))
        self._access_token: Optional[Tuple[str, int]] = None  # (value, expires_at)

    def _cached_token(self, rejected: Optional[str]) -> Optional[str]:
        t = self._access_token
        if t and t[0] != rejected and t[1] - 60 > _util.now_seconds():
            return t[0]
        return None

    async def _get_access_token(self, rejected: Optional[str] = None) -> str:
        cached = self._cached_token(rejected)
        if cached:
            return cached
        async with self._http.lock:
            cached = self._cached_token(rejected)
            if cached:
                return cached
            res = await _util.post(
                self._http.client,
                self._token_url,
                headers={"content-type": "application/x-www-form-urlencoded"},
                content=urlencode(
                    {"grant_type": "client_credentials", "client_id": self.app_id, "client_secret": self._app_secret}
                ),
                timeout=self.timeout,
            )
            if res.status_code != 200:
                raise _util.OAuthError("HMS", res)
            data = res.json()
            self._access_token = (data["access_token"], _util.now_seconds() + int(data["expires_in"]))
            return data["access_token"]

    def build_request(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> Dict[str, Any]:
        silent = bool(message.get("silent"))
        priority = message.get("priority") or ("normal" if silent else "high")
        collapse_key = _util.opt(message, "collapse_key", "collapseKey")
        channel_id = _util.opt(message, "channel_id", "channelId")
        ttl = message.get("ttl")

        android: Dict[str, Any] = {"urgency": "HIGH" if priority == "high" else "NORMAL"}
        if ttl is not None:
            android["ttl"] = f"{ttl}s"
        if not silent:
            # HMS requires a click action on notification messages; type 3 opens the app.
            notification: Dict[str, Any] = {"click_action": {"type": 3}}
            for key in ("title", "body", "image"):
                if message.get(key):
                    notification[key] = message[key]
            if channel_id:
                notification["channel_id"] = channel_id
            if message.get("sound"):
                notification["default_sound"] = message["sound"] == "default"
            if collapse_key:
                notification["tag"] = collapse_key
            android["notification"] = notification

        body: Dict[str, Any] = {"token": [device["token"]], "android": android}
        if message.get("data"):
            # HMS wants data as a JSON string.
            body["data"] = _util.dumps(_util.string_data(message["data"]))
        if not silent and (message.get("title") or message.get("body")):
            body["notification"] = {k: message[k] for k in ("title", "body", "image") if message.get(k)}
        return {"validate_only": False, "message": {**body, **_util.overrides(message, "hms")}}

    async def send(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult:
        return await self._send(device, message, rejected=None, retried=False)

    async def _send(
        self, device: Mapping[str, Any], message: Mapping[str, Any], rejected: Optional[str], retried: bool
    ) -> SendResult:
        token = device["token"]
        try:
            access_token = await self._get_access_token(rejected)
        except Exception as err:  # noqa: BLE001 - any auth problem becomes a result
            return _util.auth_failure(self.name, token, err)
        content = _util.dumps(self.build_request(device, message)).encode("utf-8")
        try:
            res = await _util.post(
                self._http.client,
                f"{self._api_base}/v1/{self.app_id}/messages:send",
                headers={"authorization": f"Bearer {access_token}", "content-type": "application/json;charset=utf-8"},
                content=content,
                timeout=self.timeout,
            )
        except _util.RequestFailed as err:
            return _util.network_failure(self.name, token, err)
        text = res.text
        data = _util.parse_json(text)
        data = data if isinstance(data, dict) else {}
        code = str(data["code"]) if data.get("code") is not None else f"HTTP_{res.status_code}"
        if res.status_code == 200 and code == "80000000":
            return SendResult(provider=self.name, token=token, ok=True, id=data.get("requestId"), status=200)
        if (res.status_code == 401 or code in AUTH_CODES) and not retried:
            # The rejected token is skipped, so this fetches a new one (unless a parallel send already did).
            return await self._send(device, message, rejected=access_token, retried=True)
        return SendResult(
            provider=self.name,
            token=token,
            ok=False,
            status=res.status_code,
            error=code,
            detail=data.get("msg") or text,
            invalid_token=code in INVALID_TOKEN_CODES,
            retryable=res.status_code in _util.RETRYABLE_STATUSES or code in RETRYABLE_CODES,
            retry_after=_util.parse_retry_after(res.headers.get("retry-after")),
        )

    async def close(self) -> None:
        await self._http.aclose()
