"""Shared test helpers: fake HTTP routes, throwaway keys, JWT decoding."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple, Union

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

Reply = Union[Tuple[int, Any], Tuple[int, Any, Dict[str, str]]]


@dataclass
class Call:
    url: str
    method: str
    headers: Dict[str, str]
    body: bytes

    @property
    def text(self) -> str:
        return self.body.decode("utf-8")

    def json(self) -> Any:
        return json.loads(self.body)


@dataclass
class FakeHttp:
    """Answers each URL (matched by substring) with queued replies, in order; the last one repeats."""

    routes: Dict[str, List[Reply]]
    calls: List[Call] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(Call(str(request.url), request.method, dict(request.headers), request.content))
        key = next((k for k in self.routes if k in str(request.url)), None)
        queue = self.routes.get(key) if key else None
        if not queue:
            raise httpx.ConnectError(f"unexpected request to {request.url}")
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        status, body = reply[0], reply[1]
        headers = reply[2] if len(reply) > 2 else {}  # type: ignore[misc]
        content = body if isinstance(body, (str, bytes)) else json.dumps(body)
        return httpx.Response(status, content=content, headers=headers)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def fake_http(routes: Dict[str, List[Reply]]) -> FakeHttp:
    return FakeHttp({k: list(v) for k, v in routes.items()})


def rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def ec_pem() -> Tuple[str, Any]:
    """A P-256 key as a .p8-style PEM string, plus its public key."""
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return pem, key.public_key()


def _b64decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def decode_jwt(token: str) -> Dict[str, Any]:
    h, p, s = token.split(".")
    return {
        "header": json.loads(_b64decode(h)),
        "payload": json.loads(_b64decode(p)),
        "signing_input": f"{h}.{p}".encode("ascii"),
        "signature": _b64decode(s),
    }
