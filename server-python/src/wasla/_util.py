"""Internal helpers shared by the providers. Not public API."""

from __future__ import annotations

import asyncio
import base64
import json
import math
import os
import time
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, Mapping, Optional, Union

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from .types import SendResult

PathOrStr = Union[str, "os.PathLike[str]"]

#: Default time one request to a push service may take, in seconds.
DEFAULT_TIMEOUT = 10.0

#: HTTP statuses where the same request can succeed later.
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})


def now_seconds() -> int:
    return int(time.time())


def dumps(value: Any) -> str:
    """Compact JSON that keeps Arabic and other non-ASCII text unescaped."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def base64url(data: Union[bytes, str]) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def load_private_key(pem: Union[str, bytes]) -> Any:
    raw = pem.encode("utf-8") if isinstance(pem, str) else pem
    return serialization.load_pem_private_key(raw, password=None)


def sign_jwt(header: Mapping[str, Any], payload: Mapping[str, Any], key: Any) -> str:
    """Sign a compact JWT with RS256 (Google) or ES256 (Apple)."""
    if isinstance(key, (str, bytes)):
        key = load_private_key(key)
    signing_input = f"{base64url(dumps(header))}.{base64url(dumps(payload))}"
    data = signing_input.encode("ascii")
    alg = header.get("alg")
    if alg == "RS256":
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("wasla: RS256 needs an RSA private key")
        signature = key.sign(data, padding.PKCS1v15(), hashes.SHA256())
    elif alg == "ES256":
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ValueError("wasla: ES256 needs an EC P-256 private key")
        # cryptography returns a DER signature; JWT wants raw r || s, 32 bytes each.
        r, s = decode_dss_signature(key.sign(data, ec.ECDSA(hashes.SHA256())))
        signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    else:
        raise ValueError(f"wasla: unsupported JWT alg: {alg!r}")
    return f"{signing_input}.{base64url(signature)}"


def opt(message: Mapping[str, Any], snake: str, camel: str) -> Any:
    """Read a message field given in snake_case or camelCase."""
    value = message.get(snake)
    return value if value is not None else message.get(camel)


def stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return dumps(value)
    return str(value)


def string_data(data: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    """Push services only carry string values: convert everything else."""
    return {str(k): stringify(v) for k, v in (data or {}).items()}


def overrides(message: Mapping[str, Any], *path: str) -> Dict[str, Any]:
    node: Any = message.get("overrides") or {}
    for key in path:
        node = node.get(key) if isinstance(node, Mapping) else None
        if node is None:
            return {}
    return dict(node) if isinstance(node, Mapping) else {}


def parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


class LoopBoundClient:
    """One reused ``httpx.AsyncClient`` per event loop.

    httpx connections belong to the loop that opened them. Inside one long-lived loop (FastAPI,
    an async worker, the sync wrapper's background loop) the client and its connections are reused;
    if the caller switches loops (for example repeated ``asyncio.run``) a fresh client is created.
    """

    def __init__(self, factory: Callable[[], httpx.AsyncClient]) -> None:
        self._factory = factory
        self._client: Optional[httpx.AsyncClient] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._lock: Optional[asyncio.Lock] = None

    def _ensure(self) -> None:
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._client = None
            self._loop = loop
            self._lock = asyncio.Lock()
        if self._client is None or self._client.is_closed:
            self._client = self._factory()
        if self._lock is None:
            self._lock = asyncio.Lock()

    @property
    def client(self) -> httpx.AsyncClient:
        self._ensure()
        assert self._client is not None
        return self._client

    @property
    def lock(self) -> asyncio.Lock:
        """A lock for this loop, used to avoid parallel OAuth refreshes."""
        self._ensure()
        assert self._lock is not None
        return self._lock

    async def discard(self, client: httpx.AsyncClient) -> None:
        """Drop ``client`` so the next request opens new connections.

        Does nothing to a client that has already been replaced, so a late timeout on an old
        client cannot drop the one that took its place.
        """
        if self._client is client:
            self._client = None
        if client.is_closed:
            return
        try:
            # Closing a dead connection can itself stall: do not wait long for it.
            await asyncio.wait_for(client.aclose(), 1.0)
        except Exception:  # noqa: BLE001 - the client is dropped either way
            pass

    async def aclose(self) -> None:
        client, loop = self._client, self._loop
        self._client = self._loop = self._lock = None
        if client is None or client.is_closed:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:  # pragma: no cover
            running = None
        if loop is running:
            await client.aclose()


def read_text(path: PathOrStr) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class RequestFailed(Exception):
    """A request that got no response: connection problem or time limit."""


class RequestTimeout(RequestFailed):
    """A request that got no (complete) response within the time limit."""


class OAuthError(Exception):
    """An OAuth token request that the provider answered with an error status."""

    def __init__(self, label: str, res: httpx.Response) -> None:
        super().__init__(f"wasla: {label} OAuth failed ({res.status_code}): {res.text}")
        self.retryable = res.status_code in RETRYABLE_STATUSES
        self.retry_after = parse_retry_after(res.headers.get("retry-after"))


class TimeoutSetting:
    """The ``timeout`` of a built-in provider: its own value, else the one from Wasla, else the default."""

    _timeout: Optional[float] = None
    _inherited_timeout: Optional[float] = None

    @property
    def timeout(self) -> float:
        """Seconds one request may take. Zero or less means no limit."""
        if self._timeout is not None:
            return self._timeout
        if self._inherited_timeout is not None:
            return self._inherited_timeout
        return DEFAULT_TIMEOUT

    def _inherit_timeout(self, timeout: float) -> None:
        """Called by ``Wasla(timeout=...)``. A timeout given to the provider itself wins."""
        self._inherited_timeout = timeout


async def post(
    client: httpx.AsyncClient, url: str, *, headers: Mapping[str, str], content: Union[str, bytes], timeout: float
) -> httpx.Response:
    """POST with a time limit (seconds) that covers connecting, the response and reading its body.

    Zero or less disables the limit. Raises :class:`RequestTimeout` or :class:`RequestFailed`.
    """
    limit = timeout if timeout > 0 else None
    try:
        return await asyncio.wait_for(client.post(url, headers=dict(headers), content=content, timeout=limit), limit)
    except (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException) as err:
        raise RequestTimeout(f"wasla: no response after {timeout:g} s") from err
    except Exception as err:  # noqa: BLE001 - any transport problem means "no response"
        raise RequestFailed(str(err) or repr(err)) from err


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Retry-After as seconds: accepts a number of seconds or an HTTP date."""
    text = (value or "").strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        pass
    else:
        return max(0.0, seconds) if math.isfinite(seconds) else None
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        return None
    return float(max(0, math.ceil(when.timestamp() - time.time())))


def network_failure(provider: str, token: str, err: BaseException) -> SendResult:
    """The result for a request that got no response. Always worth retrying."""
    return SendResult(
        provider=provider,
        token=token,
        ok=False,
        error="TIMEOUT" if isinstance(err, RequestTimeout) else "NETWORK_ERROR",
        detail=str(err) or repr(err),
        retryable=True,
    )


def auth_failure(provider: str, token: str, err: BaseException) -> SendResult:
    """The result for a failed OAuth token request. No response and 429/5xx are retryable."""
    oauth = err if isinstance(err, OAuthError) else None
    return SendResult(
        provider=provider,
        token=token,
        ok=False,
        error="AUTH_FAILED",
        detail=str(err) or repr(err),
        retryable=oauth.retryable if oauth else isinstance(err, RequestFailed),
        retry_after=oauth.retry_after if oauth else None,
    )
