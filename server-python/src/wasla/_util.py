"""Internal helpers shared by the providers. Not public API."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from typing import Any, Callable, Dict, Mapping, Optional, Union

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

PathOrStr = Union[str, "os.PathLike[str]"]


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
        if self._client is None or self._loop is not loop or self._client.is_closed:
            self._client = self._factory()
            self._loop = loop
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
