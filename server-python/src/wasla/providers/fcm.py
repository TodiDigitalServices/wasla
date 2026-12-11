"""Firebase Cloud Messaging, HTTP v1 API."""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional, Tuple, Union
from urllib.parse import urlencode

import httpx

from .. import _util
from ..types import SendResult

SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"
FCM_API = "https://fcm.googleapis.com"

ServiceAccountInput = Union[Mapping[str, Any], str, "os.PathLike[str]"]


def _load_service_account(value: ServiceAccountInput) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    text = value if isinstance(value, str) and value.strip().startswith("{") else _util.read_text(value)
    account = _util.parse_json(text)
    if not isinstance(account, dict):
        raise ValueError("wasla: FCM service account is not a JSON object")
    return account


class FcmProvider:
    """Firebase Cloud Messaging, HTTP v1 API. Works for Android tokens and for FCM tokens on iOS.

    :param service_account: the parsed service account JSON (dict), the JSON string, or a path to the file.
    :param transport: optional httpx transport (``httpx.MockTransport`` in tests, proxies).
    :param timeout: request timeout in seconds.
    """

    name = "fcm"

    def __init__(
        self,
        service_account: ServiceAccountInput,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 30.0,
    ) -> None:
        account = _load_service_account(service_account)
        if not account.get("project_id") or not account.get("client_email") or not account.get("private_key"):
            raise ValueError("wasla: FCM service account needs project_id, client_email and private_key")
        self._account = account
        self._key = _util.load_private_key(account["private_key"])
        self._http = _util.LoopBoundClient(lambda: httpx.AsyncClient(transport=transport, timeout=timeout))
        self._access_token: Optional[Tuple[str, int]] = None  # (value, expires_at)

    @property
    def project_id(self) -> str:
        return str(self._account["project_id"])

    def _cached_token(self) -> Optional[str]:
        if self._access_token and self._access_token[1] - 60 > _util.now_seconds():
            return self._access_token[0]
        return None

    async def _get_access_token(self) -> str:
        cached = self._cached_token()
        if cached:
            return cached
        async with self._http.lock:
            cached = self._cached_token()
            if cached:
                return cached
            token_uri = self._account.get("token_uri") or DEFAULT_TOKEN_URI
            iat = _util.now_seconds()
            assertion = _util.sign_jwt(
                {"alg": "RS256", "typ": "JWT"},
                {"iss": self._account["client_email"], "scope": SCOPE, "aud": token_uri, "iat": iat, "exp": iat + 3600},
                self._key,
            )
            res = await self._http.client.post(
                token_uri,
                headers={"content-type": "application/x-www-form-urlencoded"},
                content=urlencode(
                    {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}
                ),
            )
            if res.status_code != 200:
                raise RuntimeError(f"wasla: FCM OAuth failed ({res.status_code}): {res.text}")
            data = res.json()
            self._access_token = (data["access_token"], _util.now_seconds() + int(data["expires_in"]))
            return data["access_token"]

    def build_request(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> Dict[str, Any]:
        silent = bool(message.get("silent"))
        priority = message.get("priority") or ("normal" if silent else "high")
        collapse_key = _util.opt(message, "collapse_key", "collapseKey")
        channel_id = _util.opt(message, "channel_id", "channelId")
        ttl, badge = message.get("ttl"), message.get("badge")

        android_notification: Dict[str, Any] = {}
        if channel_id:
            android_notification["channel_id"] = channel_id
        if message.get("sound"):
            android_notification["sound"] = message["sound"]

        android: Dict[str, Any] = {"priority": "HIGH" if priority == "high" else "NORMAL"}
        if ttl is not None:
            android["ttl"] = f"{ttl}s"
        if collapse_key:
            android["collapse_key"] = collapse_key
        if not silent and android_notification:
            android["notification"] = android_notification

        aps: Dict[str, Any] = {}
        if silent:
            aps["content-available"] = 1
        else:
            if message.get("sound"):
                aps["sound"] = message["sound"]
            if message.get("image"):
                aps["mutable-content"] = 1
        if badge is not None:
            aps["badge"] = badge
        apns_headers: Dict[str, str] = {"apns-priority": "10" if priority == "high" and not silent else "5"}
        if silent:
            apns_headers["apns-push-type"] = "background"
        if collapse_key:
            apns_headers["apns-collapse-id"] = collapse_key

        body: Dict[str, Any] = {
            "token": device["token"],
            "android": android,
            "apns": {"headers": apns_headers, "payload": {"aps": aps}},
        }
        if not silent and (message.get("title") or message.get("body") or message.get("image")):
            body["notification"] = {k: message[k] for k in ("title", "body", "image") if message.get(k)}
        if message.get("data"):
            body["data"] = _util.string_data(message["data"])
        return {"message": {**body, **_util.overrides(message, "fcm")}}

    async def send(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult:
        token = device["token"]
        try:
            access_token = await self._get_access_token()
        except Exception as err:  # noqa: BLE001 - any auth problem becomes a result
            return SendResult(provider=self.name, token=token, ok=False, error="AUTH_FAILED", detail=str(err))
        res = await self._http.client.post(
            f"{FCM_API}/v1/projects/{self.project_id}/messages:send",
            headers={"authorization": f"Bearer {access_token}", "content-type": "application/json"},
            content=_util.dumps(self.build_request(device, message)).encode("utf-8"),
        )
        text = res.text
        if res.status_code == 200:
            data = _util.parse_json(text)
            msg_id = data.get("name") if isinstance(data, dict) else None
            return SendResult(provider=self.name, token=token, ok=True, id=msg_id, status=200)
        if res.status_code == 401:
            self._access_token = None
        error = f"HTTP_{res.status_code}"
        detail = text
        data = _util.parse_json(text)
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            err_obj = data["error"]
            code = next(
                (d["errorCode"] for d in err_obj.get("details") or [] if isinstance(d, dict) and d.get("errorCode")),
                None,
            )
            error = code or err_obj.get("status") or error
            detail = err_obj.get("message") or text
        return SendResult(
            provider=self.name,
            token=token,
            ok=False,
            status=res.status_code,
            error=error,
            detail=detail,
            invalid_token=error == "UNREGISTERED" or res.status_code == 404,
        )

    async def close(self) -> None:
        await self._http.aclose()
