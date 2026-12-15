"""Public types: devices, messages and send results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Literal, Mapping, Optional, Protocol, TypedDict, runtime_checkable

Provider = Literal["fcm", "hms", "apns"]
"""The push channel a device token belongs to. The app reports it; never guess it from the token."""


class _DeviceRequired(TypedDict):
    provider: str
    token: str


class Device(_DeviceRequired, total=False):
    """A device as registered by the Wasla client: store this on your server."""

    env: str
    """APNs only: "sandbox" or "production". Defaults to the provider's ``production`` setting."""


class ApnsOverrides(TypedDict, total=False):
    headers: Dict[str, str]
    payload: Dict[str, Any]


class Overrides(TypedDict, total=False):
    """Raw fields merged into the provider request, for anything Wasla does not model."""

    fcm: Dict[str, Any]
    hms: Dict[str, Any]
    apns: ApnsOverrides


class Message(TypedDict, total=False):
    """A push message. Every field is optional.

    ``collapse_key``/``collapseKey`` and ``channel_id``/``channelId`` are both accepted.
    """

    title: str
    body: str
    data: Dict[str, Any]
    """Custom key/value data delivered to the app. Values are sent as strings."""
    image: str
    sound: str
    """Sound name; "default" plays the system sound."""
    badge: int
    silent: bool
    """Data-only message with no visible notification. Best effort on every platform."""
    priority: Literal["high", "normal"]
    ttl: int
    """Seconds the push service keeps the message if the device is offline."""
    collapse_key: str
    collapseKey: str
    channel_id: str
    """Android notification channel id (FCM and HMS)."""
    channelId: str
    overrides: Overrides


@dataclass(frozen=True)
class SendResult:
    """The outcome of one send. ``Wasla.send`` never raises for delivery problems: check ``ok``."""

    provider: str
    token: str
    ok: bool
    id: Optional[str] = None
    """The provider's message id, when it returns one."""
    status: Optional[int] = None
    """HTTP status returned by the provider, when there was one."""
    error: Optional[str] = None
    """Provider error code or reason, when ``ok`` is False."""
    detail: Optional[str] = None
    """Human readable error detail."""
    invalid_token: bool = False
    """True when the provider says the token is permanently dead. Delete these devices."""
    retryable: bool = False
    """True when the same send can succeed later: no response (network error, timeout), rate
    limiting (429) or a provider outage (5xx). ``Wasla.send`` already retries these; when you
    still see it, queue the message and try again later."""
    retry_after: Optional[float] = None
    """Seconds the provider asked to wait before the next attempt (its Retry-After header)."""


@runtime_checkable
class PushProvider(Protocol):
    """Implement this to plug in your own provider (or a test double)."""

    name: str

    async def send(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult: ...
