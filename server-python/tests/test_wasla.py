import asyncio
import threading

import pytest
from helpers import fake_http, rsa_pem

from wasla import FcmProvider, PushProvider, SendResult, Wasla, invalid_tokens


class Stub:
    def __init__(self, name, dead=(), fail=None, delay=0.0):
        self.name = name
        self.sent = []
        self.dead = set(dead)
        self.fail = fail
        self.delay = delay
        self.closed = False

    async def send(self, device, message):
        if self.fail:
            raise self.fail
        if self.delay:
            await asyncio.sleep(self.delay)
        self.sent.append(device["token"])
        is_dead = device["token"] in self.dead
        return SendResult(provider=self.name, token=device["token"], ok=not is_dead, invalid_token=is_dead)

    async def close(self):
        self.closed = True


def test_stub_satisfies_the_provider_protocol():
    assert isinstance(Stub("fcm"), PushProvider)


def test_routes_each_device_to_its_provider():
    fcm, hms, apns = Stub("fcm"), Stub("hms"), Stub("apns")
    wasla = Wasla(providers=[fcm, hms, apns])

    async def run():
        await wasla.send({"provider": "fcm", "token": "f"}, {"title": "x"})
        await wasla.send({"provider": "hms", "token": "h"}, {"title": "x"})
        await wasla.send({"provider": "apns", "token": "a"}, {"title": "x"})

    asyncio.run(run())
    assert [fcm.sent, hms.sent, apns.sent] == [["f"], ["h"], ["a"]]
    assert wasla.configured == ["fcm", "hms", "apns"]


def test_missing_provider_returns_an_error_instead_of_raising():
    wasla = Wasla(providers=[Stub("fcm")])
    r = asyncio.run(wasla.send({"provider": "hms", "token": "h"}, {"title": "x"}))
    assert r.ok is False
    assert r.provider == "hms"
    assert r.token == "h"
    assert r.error == "PROVIDER_NOT_CONFIGURED"
    assert r.invalid_token is False


def test_a_provider_that_raises_does_not_make_send_raise():
    wasla = Wasla(providers=[Stub("fcm", fail=RuntimeError("boom"))])
    r = asyncio.run(wasla.send({"provider": "fcm", "token": "f"}, {"title": "x"}))
    assert r.error == "UNEXPECTED_ERROR"
    assert r.detail == "boom"


def test_send_many_keeps_order_mixes_providers_and_collects_dead_tokens():
    wasla = Wasla(providers=[Stub("fcm", ["f2"], delay=0.02), Stub("hms"), Stub("apns", ["a1"], delay=0.01)])
    devices = [
        {"provider": "fcm", "token": "f1"},
        {"provider": "apns", "token": "a1"},
        {"provider": "hms", "token": "h1"},
        {"provider": "fcm", "token": "f2"},
    ]
    results = asyncio.run(wasla.send_many(devices, {"title": "x"}, concurrency=2))
    assert [r.token for r in results] == ["f1", "a1", "h1", "f2"]
    assert invalid_tokens(results) == ["a1", "f2"]


def test_send_many_runs_concurrently():
    wasla = Wasla(providers=[Stub("fcm", delay=0.2)])
    devices = [{"provider": "fcm", "token": str(i)} for i in range(10)]

    async def run():
        loop = asyncio.get_running_loop()
        start = loop.time()
        results = await wasla.send_many(devices, {"title": "x"})
        return results, loop.time() - start

    results, elapsed = asyncio.run(run())
    assert len(results) == 10
    assert elapsed < 1.0


def test_send_many_with_no_devices():
    assert asyncio.run(Wasla(providers=[Stub("fcm")]).send_many([], {"title": "x"})) == []


def test_needs_at_least_one_provider():
    with pytest.raises(ValueError, match="at least one"):
        Wasla()


def test_sync_wrapper_reuses_one_background_loop_and_closes():
    stub = Stub("fcm", ["dead"])
    wasla = Wasla(providers=[stub])
    r = wasla.send_sync({"provider": "fcm", "token": "f"}, {"title": "x"})
    assert r.ok is True
    results = wasla.send_many_sync(
        [{"provider": "fcm", "token": "dead"}, {"provider": "hms", "token": "h"}], {"title": "x"}
    )
    assert [r.error for r in results] == [None, "PROVIDER_NOT_CONFIGURED"]
    assert invalid_tokens(results) == ["dead"]
    loop_threads = [t for t in threading.enumerate() if t.name == "wasla-loop"]
    assert len(loop_threads) >= 1
    wasla.close_sync()
    assert stub.closed is True


def test_sync_wrapper_reuses_the_oauth_token_across_calls():
    account = {"project_id": "p", "client_email": "svc@p.iam.gserviceaccount.com", "private_key": rsa_pem()}
    http = fake_http(
        {
            "oauth2.googleapis.com": [(200, {"access_token": "t", "expires_in": 3600})],
            "fcm.googleapis.com": [(200, {"name": "m"})],
        }
    )
    with Wasla(fcm=FcmProvider(account, transport=http.transport)) as wasla:
        for _ in range(3):
            assert wasla.send_sync({"provider": "fcm", "token": "x"}, {"title": "x"}).ok
    assert len([c for c in http.calls if "oauth2" in c.url]) == 1


def test_async_context_manager_closes_providers():
    stub = Stub("apns")

    async def run():
        async with Wasla(providers=[stub]) as wasla:
            await wasla.send({"provider": "apns", "token": "a"}, {"title": "x"})

    asyncio.run(run())
    assert stub.closed is True


def test_send_result_is_a_dataclass_with_the_documented_fields():
    r = SendResult(provider="fcm", token="t", ok=True)
    assert (r.id, r.status, r.error, r.detail, r.invalid_token) == (None, None, None, None, False)
