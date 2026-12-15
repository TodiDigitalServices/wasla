"""The Wasla router: one ``send`` for FCM, HMS and APNs devices."""

from __future__ import annotations

import asyncio
import random
import threading
from typing import Any, Awaitable, Dict, Iterable, List, Mapping, Optional, Sequence, TypeVar

from .providers.apns import ApnsProvider
from .providers.fcm import FcmProvider
from .providers.hms import HmsProvider
from .types import PushProvider, SendResult

T = TypeVar("T")

#: A longer wait than this (from a Retry-After header), in seconds, is left to the caller instead of sleeping.
MAX_RETRY_WAIT = 30.0


class _BackgroundLoop:
    """A private event loop on a daemon thread, so sync callers reuse connections and tokens."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, name="wasla-loop", daemon=True)
        self._thread.start()

    def run(self, coro: Awaitable[T]) -> T:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result()  # type: ignore[arg-type]

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5)
        self.loop.close()


class Wasla:
    """Routes each message to the right push service based on the device's provider.

    Never raises for delivery failures: every send returns a :class:`SendResult`.
    Create one instance at startup and reuse it, so OAuth tokens, the APNs provider token and the
    APNs HTTP/2 connection are reused across sends.

    :param fcm: a :class:`FcmProvider`.
    :param hms: a :class:`HmsProvider`.
    :param apns: a :class:`ApnsProvider`.
    :param providers: extra or custom provider implementations (anything with ``name`` and
        ``async send(device, message)``), e.g. test doubles.
    :param timeout: seconds one request to a push service may take before it fails with
        ``TIMEOUT``. Default 10; 0 disables the limit. A provider's own ``timeout`` wins.
    :param retries: how many times a failed send is tried again when the failure is temporary
        (``retryable``: no response, 429 or 5xx). Default 2; 0 turns retries off.
    :param retry_delay: base wait before the first retry, in seconds; it doubles on each retry.
        Default 0.5.
    """

    def __init__(
        self,
        fcm: Optional[FcmProvider] = None,
        hms: Optional[HmsProvider] = None,
        apns: Optional[ApnsProvider] = None,
        *,
        providers: Optional[Iterable[PushProvider]] = None,
        timeout: Optional[float] = None,
        retries: int = 2,
        retry_delay: float = 0.5,
    ) -> None:
        self._retries = max(0, int(retries))
        self._retry_delay = max(0.0, float(retry_delay))
        self._providers: Dict[str, Any] = {}
        for provider in (fcm, hms, apns, *(providers or ())):
            if provider is not None:
                self._providers[provider.name] = provider
                inherit = getattr(provider, "_inherit_timeout", None)
                if timeout is not None and inherit is not None:
                    inherit(timeout)
        if not self._providers:
            raise ValueError("wasla: configure at least one of fcm, hms or apns")
        self._background: Optional[_BackgroundLoop] = None
        self._background_lock = threading.Lock()

    @property
    def configured(self) -> List[str]:
        """Which providers this instance can send to."""
        return list(self._providers)

    async def send(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult:
        """Send one message to one device: ``{"provider": "fcm"|"hms"|"apns", "token": "...", "env"?: ...}``.

        A temporary failure (``retryable``) is tried again up to ``retries`` times, see :class:`Wasla`.
        """
        name = str(device.get("provider") or "")
        token = str(device.get("token") or "")
        provider = self._providers.get(name)
        if provider is None:
            return SendResult(
                provider=name,
                token=token,
                ok=False,
                error="PROVIDER_NOT_CONFIGURED",
                detail=f'No credentials for "{name}". Pass them to Wasla({name}=...).',
            )
        attempt = 0
        while True:
            try:
                result: SendResult = await provider.send(device, message)
            except Exception as err:  # noqa: BLE001 - send never raises for delivery problems
                return SendResult(
                    provider=name, token=token, ok=False, error="UNEXPECTED_ERROR", detail=str(err) or repr(err)
                )
            # getattr: a custom provider may return its own result type without the newer fields.
            if result.ok or not getattr(result, "retryable", False) or attempt >= self._retries:
                return result
            retry_after = getattr(result, "retry_after", None)
            wait = (
                float(retry_after)
                if retry_after is not None
                else self._retry_delay * 2**attempt * random.uniform(0.5, 1.0)
            )
            if wait > MAX_RETRY_WAIT:
                return result
            await asyncio.sleep(max(0.0, wait))
            attempt += 1

    async def send_many(
        self, devices: Sequence[Mapping[str, Any]], message: Mapping[str, Any], *, concurrency: int = 50
    ) -> List[SendResult]:
        """Send the same message to many devices concurrently. Results keep the order of ``devices``."""
        devices = list(devices)
        results: List[Optional[SendResult]] = [None] * len(devices)
        next_index = 0

        async def worker() -> None:
            nonlocal next_index
            while next_index < len(devices):
                i = next_index
                next_index += 1
                results[i] = await self.send(devices[i], message)

        workers = min(max(1, concurrency), len(devices))
        await asyncio.gather(*(worker() for _ in range(workers)))
        return results  # type: ignore[return-value]

    async def close(self) -> None:
        """Close open HTTP connections (APNs HTTP/2, OAuth) opened in the current event loop."""
        for provider in self._providers.values():
            close = getattr(provider, "close", None)
            if close is not None:
                result = close()
                if asyncio.iscoroutine(result):
                    await result

    async def __aenter__(self) -> "Wasla":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    # -- sync wrapper ---------------------------------------------------------------------------

    def _loop(self) -> _BackgroundLoop:
        with self._background_lock:
            if self._background is None:
                self._background = _BackgroundLoop()
            return self._background

    def send_sync(self, device: Mapping[str, Any], message: Mapping[str, Any]) -> SendResult:
        """Blocking :meth:`send` for sync code (Django views, Celery tasks, scripts).

        Runs on a private background event loop that this instance keeps, so connections and tokens
        are reused between calls. Do not call it from inside a running event loop: await
        :meth:`send` there instead.
        """
        return self._loop().run(self.send(device, message))

    def send_many_sync(
        self, devices: Sequence[Mapping[str, Any]], message: Mapping[str, Any], *, concurrency: int = 50
    ) -> List[SendResult]:
        """Blocking :meth:`send_many`."""
        return self._loop().run(self.send_many(devices, message, concurrency=concurrency))

    def close_sync(self) -> None:
        """Close connections opened by the sync methods and stop their background loop."""
        with self._background_lock:
            background, self._background = self._background, None
        if background is not None:
            try:
                background.run(self.close())
            finally:
                background.stop()

    def __enter__(self) -> "Wasla":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close_sync()


def invalid_tokens(results: Iterable[SendResult]) -> List[str]:
    """Tokens from a batch that should be deleted from your database."""
    return [r.token for r in results if r.invalid_token]
