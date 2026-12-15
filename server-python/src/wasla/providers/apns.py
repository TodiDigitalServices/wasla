"""Apple Push Notification service over HTTP/2 with token (.p8) authentication."""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional, Tuple, Union

import httpx
from cryptography.hazmat.primitives.asymmetric import ec

from .. import _util
from ..types import SendResult

HOSTS = {
    "production": "https://api.push.apple.com",
    "sandbox": "https://api.sandbox.push.apple.com",
}

#: Reasons that mean the token is permanently dead.
INVALID_REASONS = frozenset({"Unregistered", "ExpiredToken"})

#: Apple wants the provider token reused for 20-60 minutes; Wasla refreshes it at 50.
TOKEN_LIFETIME = 50 * 60

BAD_DEVICE_TOKEN_DETAIL = (
    "Token rejected. Often a sandbox token sent to production (or the reverse): check device env."
)


class ApnsProvider(_util.TimeoutSetting):
    """Apple Push Notification service over HTTP/2 with token (.p8) authentication.

    :param key: the .p8 key: its PEM contents or a path to the file.
    :param key_id: the 10-character Key ID shown next to the key in the Apple Developer portal.
    :param team_id: your 10-character Apple Developer Team ID.
    :param bundle_id: the app's bundle id; sent as ``apns-topic``.
    :param production: default environment for devices that do not say. ``None`` or ``True`` means
        production, ``False`` means sandbox.
    :param hosts: override the APNs hosts, e.g. ``{"production": "http://127.0.0.1:8443"}``.
    :param transport: optional httpx transport (``httpx.MockTransport`` in tests, proxies).
    :param timeout: seconds one request may take before it fails with ``TIMEOUT``.
        Default 10, or the ``timeout`` given to :class:`~wasla.Wasla`; 0 disables the limit.
    """

    name = "apns"

    def __init__(
        self,
        key: Union[str, "os.PathLike[str]"],
        key_id: str,
        team_id: str,
        bundle_id: str,
        production: Optional[bool] = None,
        *,
        hosts: Optional[Mapping[str, str]] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: Optional[float] = None,
    ) -> None:
        if not key or not key_id or not team_id or not bundle_id:
            raise ValueError("wasla: APNs needs key, key_id, team_id and bundle_id")
        pem = key if isinstance(key, str) and "BEGIN PRIVATE KEY" in key else _util.read_text(key)
        self._key = _util.load_private_key(pem)
        if not isinstance(self._key, ec.EllipticCurvePrivateKey):
            raise ValueError("wasla: the APNs key must be an EC (P-256) .p8 key")
        self.key_id = key_id
        self.team_id = team_id
        self.bundle_id = bundle_id
        self.production = production is not False
        self._hosts = {**HOSTS, **(hosts or {})}
        # APNs only speaks HTTP/2: http1=False forces h2 (ALPN on https, prior knowledge on http).
        self._timeout = timeout
        self._http = _util.LoopBoundClient(lambda: httpx.AsyncClient(http1=False, http2=True, transport=transport))
        self._jwt: Optional[Tuple[str, int]] = None  # (value, issued_at)

    def _provider_token(self) -> str:
        now = _util.now_seconds()
        if self._jwt and now - self._jwt[1] < TOKEN_LIFETIME:
            return self._jwt[0]
        value = _util.sign_jwt({"alg": "ES256", "kid": self.key_id}, {"iss": self.team_id, "iat": now}, self._key)
        self._jwt = (value, now)
        return value

    def build_request(self, message: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Returns ``{"headers": {...}, "payload": {...}}`` for one APNs request."""
        aps: Dict[str, Any] = {}
        headers: Dict[str, str] = {"apns-topic": self.bundle_id}
        if message.get("silent"):
            aps["content-available"] = 1
            headers["apns-push-type"] = "background"
            headers["apns-priority"] = "5"
        else:
            aps["alert"] = {k: message[k] for k in ("title", "body") if message.get(k)}
            if message.get("sound"):
                aps["sound"] = message["sound"]
            if message.get("image"):
                aps["mutable-content"] = 1
            headers["apns-push-type"] = "alert"
            headers["apns-priority"] = "5" if message.get("priority") == "normal" else "10"
        if message.get("badge") is not None:
            aps["badge"] = message["badge"]
        if message.get("ttl") is not None:
            headers["apns-expiration"] = str(_util.now_seconds() + int(message["ttl"]))
        collapse_key = _util.opt(message, "collapse_key", "collapseKey")
        if collapse_key:
            headers["apns-collapse-id"] = collapse_key

        payload: Dict[str, Any] = {**_util.string_data(message.get("data")), "aps": aps}
        if message.get("image"):
            payload["wasla_image"] = message["image"]
        return {
            "headers": {**headers, **_util.overrides(message, "apns", "headers")},
            "payload": {**payload, **_util.overrides(message, "apns", "payload")},
        }

    async def send(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult:
        token = device["token"]
        env = device.get("env") or ("production" if self.production else "sandbox")
        host = self._hosts["sandbox" if env == "sandbox" else "production"]
        request = self.build_request(message)
        headers = {
            "authorization": f"bearer {self._provider_token()}",
            "content-type": "application/json",
            **request["headers"],
        }
        content = _util.dumps(request["payload"]).encode("utf-8")
        client = self._http.client
        try:
            res = await _util.post(client, f"{host}/3/device/{token}", headers=headers, content=content, timeout=self.timeout)
        except _util.RequestFailed as err:
            if isinstance(err, _util.RequestTimeout):
                # No answer in time usually means the connection is dead (APNs never replies on a
                # half-open socket). Drop it so the next request opens a new connection.
                await self._http.discard(client)
            return _util.network_failure(self.name, token, err)
        apns_id = res.headers.get("apns-id")
        if res.status_code == 200:
            return SendResult(provider=self.name, token=token, ok=True, id=apns_id, status=200)
        data = _util.parse_json(res.text)
        reason = f"HTTP_{res.status_code}"
        if isinstance(data, dict) and data.get("reason"):
            reason = str(data["reason"])
        if reason == "ExpiredProviderToken":
            self._jwt = None
        return SendResult(
            provider=self.name,
            token=token,
            ok=False,
            id=apns_id,
            status=res.status_code,
            error=reason,
            detail=BAD_DEVICE_TOKEN_DETAIL if reason == "BadDeviceToken" else None,
            invalid_token=res.status_code == 410 or reason in INVALID_REASONS,
            # ExpiredProviderToken: the cached JWT was dropped above, so the next attempt signs a new one.
            retryable=reason == "ExpiredProviderToken" or res.status_code in _util.RETRYABLE_STATUSES,
            retry_after=_util.parse_retry_after(res.headers.get("retry-after")),
        )

    async def close(self) -> None:
        await self._http.aclose()
