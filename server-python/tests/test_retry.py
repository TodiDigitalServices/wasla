"""Timeouts, the retryable flag and automatic retries (the same cases as server-node/test/retry.test.ts)."""

import asyncio
import time

import httpx
from helpers import ec_pem, fake_http, rsa_pem

from wasla import ApnsProvider, FcmProvider, HmsProvider, SendResult, Wasla, _util

FCM_ACCOUNT = {"project_id": "demo", "client_email": "sa@demo.iam.gserviceaccount.com", "private_key": rsa_pem()}
APNS = dict(key=ec_pem()[0], key_id="ABC123DEFG", team_id="TEAM123456", bundle_id="com.todi.demo")
TOKEN_OK = (200, {"access_token": "token", "expires_in": 3600})
FCM_DEVICE = {"provider": "fcm", "token": "t"}


def oauth():
    return [TOKEN_OK]


class Scripted:
    """A provider that answers with the queued results in order, repeating the last one."""

    name = "fcm"

    def __init__(self, *results):
        self.results = results
        self.attempts = 0

    async def send(self, device, message):
        fields = self.results[min(self.attempts, len(self.results) - 1)]
        self.attempts += 1
        return SendResult(**{"provider": "fcm", "token": device["token"], "ok": False, **fields})


def hanging_transport(hang_on, replies):
    """Never answers URLs containing ``hang_on`` (the first ``times`` times); other URLs get ``replies``."""
    state = {"hung": 0, "cancelled": 0}

    async def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if hang_on in url and state["hung"] < replies.get("hang_times", 10**9):
            state["hung"] += 1
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                state["cancelled"] += 1
                raise
        key = next(k for k in replies if k in url)
        return httpx.Response(replies[key][0], json=replies[key][1])

    return httpx.MockTransport(handler), state


UNAVAILABLE = {"error": "UNAVAILABLE", "retryable": True}


def test_a_retryable_failure_is_tried_again_until_it_succeeds():
    provider = Scripted(UNAVAILABLE, UNAVAILABLE, {"ok": True})
    wasla = Wasla(providers=[provider], retry_delay=0.001)
    r = asyncio.run(wasla.send(FCM_DEVICE, {"title": "x"}))
    assert r.ok is True
    assert provider.attempts == 3


def test_gives_up_after_retries_extra_attempts_and_keeps_the_retryable_flag():
    provider = Scripted(UNAVAILABLE)
    wasla = Wasla(providers=[provider], retries=1, retry_delay=0.001)
    r = asyncio.run(wasla.send(FCM_DEVICE, {"title": "x"}))
    assert r.ok is False
    assert r.retryable is True
    assert provider.attempts == 2


def test_permanent_failures_and_retries_0_are_not_retried():
    permanent = Scripted({"error": "INVALID_ARGUMENT"})
    asyncio.run(Wasla(providers=[permanent], retry_delay=0.001).send(FCM_DEVICE, {}))
    assert permanent.attempts == 1

    off = Scripted(UNAVAILABLE)
    asyncio.run(Wasla(providers=[off], retries=0).send(FCM_DEVICE, {}))
    assert off.attempts == 1


def test_a_provider_that_raises_is_not_retried():
    class Broken(Scripted):
        async def send(self, device, message):
            self.attempts += 1
            raise RuntimeError("boom")

    broken = Broken()
    r = asyncio.run(Wasla(providers=[broken], retry_delay=0.001).send(FCM_DEVICE, {}))
    assert r.error == "UNEXPECTED_ERROR"
    assert r.retryable is False
    assert broken.attempts == 1


def test_waits_for_retry_after_and_leaves_a_long_one_to_the_caller():
    short = Scripted({"error": "QUOTA_EXCEEDED", "retryable": True, "retry_after": 0.05}, {"ok": True})
    started = time.monotonic()
    ok = asyncio.run(Wasla(providers=[short], retry_delay=0.001).send(FCM_DEVICE, {}))
    assert ok.ok is True
    assert time.monotonic() - started >= 0.045, "slept for the Retry-After time"

    long = Scripted({"error": "QUOTA_EXCEEDED", "retryable": True, "retry_after": 3600}, {"ok": True})
    r = asyncio.run(Wasla(providers=[long], retry_delay=0.001).send(FCM_DEVICE, {}))
    assert r.ok is False
    assert r.retry_after == 3600
    assert long.attempts == 1


def test_the_sync_wrapper_retries_too():
    provider = Scripted(UNAVAILABLE, {"ok": True})
    with Wasla(providers=[provider], retry_delay=0.001) as wasla:
        assert wasla.send_sync(FCM_DEVICE, {}).ok is True
        results = wasla.send_many_sync([FCM_DEVICE, FCM_DEVICE], {})
    assert [r.ok for r in results] == [True, True]
    assert provider.attempts == 4


def test_retry_after_header_is_seconds_or_an_http_date():
    assert _util.parse_retry_after("7") == 7
    assert _util.parse_retry_after("1.5") == 1.5
    assert _util.parse_retry_after("-3") == 0
    assert _util.parse_retry_after(None) is None
    assert _util.parse_retry_after("") is None
    assert _util.parse_retry_after("soon") is None
    assert _util.parse_retry_after("nan") is None
    future = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() + 60))
    assert 58 <= _util.parse_retry_after(future) <= 61
    assert _util.parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT") == 0


def test_fcm_503_is_retryable_with_retry_after_400_and_404_are_not_401_is():
    def send(*push):
        http = fake_http({"oauth2.googleapis.com": oauth(), "fcm.googleapis.com": list(push)})
        fcm = FcmProvider(FCM_ACCOUNT, transport=http.transport)
        return asyncio.run(fcm.send(FCM_DEVICE, {})), http

    busy, _ = send((503, {"error": {"status": "UNAVAILABLE", "message": "try later"}}, {"retry-after": "7"}))
    assert busy.error == "UNAVAILABLE"
    assert busy.retryable is True
    assert busy.retry_after == 7

    assert send((429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))[0].retryable is True
    bad, _ = send((400, {"error": {"status": "INVALID_ARGUMENT", "message": "bad"}}))
    assert bad.retryable is False
    assert bad.retry_after is None
    gone, _ = send((404, {"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}))
    assert (gone.retryable, gone.invalid_token) == (False, True)


def test_fcm_401_is_retryable_and_the_next_attempt_signs_in_again():
    http = fake_http(
        {
            "oauth2.googleapis.com": oauth(),
            "fcm.googleapis.com": [(401, {"error": {"status": "UNAUTHENTICATED"}}), (200, {"name": "m"})],
        }
    )
    fcm = FcmProvider(FCM_ACCOUNT, transport=http.transport)
    first = asyncio.run(fcm.send(FCM_DEVICE, {}))
    assert (first.status, first.retryable) == (401, True)

    r = asyncio.run(Wasla(fcm=FcmProvider(FCM_ACCOUNT, transport=http.transport), retry_delay=0.001).send(FCM_DEVICE, {}))
    assert r.ok is True


def test_fcm_a_request_with_no_answer_fails_with_timeout_and_is_cancelled():
    transport, state = hanging_transport("fcm.googleapis.com", {"oauth2": TOKEN_OK})
    fcm = FcmProvider(FCM_ACCOUNT, transport=transport, timeout=0.03)
    started = time.monotonic()
    r = asyncio.run(fcm.send(FCM_DEVICE, {}))
    assert r.error == "TIMEOUT"
    assert r.retryable is True
    assert r.status is None
    assert state["cancelled"] == 1
    assert time.monotonic() - started < 2


def test_fcm_network_error_is_network_error_and_an_oauth_outage_is_a_retryable_auth_failed():
    def send(routes):
        http = fake_http(routes)
        return asyncio.run(FcmProvider(FCM_ACCOUNT, transport=http.transport).send(FCM_DEVICE, {}))

    net = send({"oauth2.googleapis.com": oauth()})  # the push request raises httpx.ConnectError
    assert net.error == "NETWORK_ERROR"
    assert net.retryable is True

    outage = send({"oauth2.googleapis.com": [(503, "down", {"retry-after": "3"})]})
    assert outage.error == "AUTH_FAILED"
    assert outage.retryable is True
    assert outage.retry_after == 3

    unreachable = send({})  # the OAuth request raises httpx.ConnectError
    assert unreachable.error == "AUTH_FAILED"
    assert unreachable.retryable is True

    denied = send({"oauth2.googleapis.com": [(400, {"error": "invalid_grant"})]})
    assert denied.error == "AUTH_FAILED"
    assert denied.retryable is False


def test_fcm_an_oauth_request_with_no_answer_is_a_retryable_auth_failed():
    transport, _ = hanging_transport("oauth2", {})
    r = asyncio.run(FcmProvider(FCM_ACCOUNT, transport=transport, timeout=0.03).send(FCM_DEVICE, {}))
    assert r.error == "AUTH_FAILED"
    assert r.retryable is True
    assert "no response" in r.detail


def test_hms_5xx_the_internal_error_code_and_timeouts_are_retryable_a_bad_token_is_not():
    device = {"provider": "hms", "token": "t"}

    def send(*push):
        http = fake_http({"oauth-login.cloud.huawei.com": oauth(), "push-api.cloud.huawei.com": list(push)})
        return asyncio.run(HmsProvider("123456", "secret", transport=http.transport).send(device, {"title": "x"}))

    assert send((503, "busy")).retryable is True
    assert send((200, {"code": "81000001", "msg": "System inner error"})).retryable is True
    dead = send((200, {"code": "80300007", "msg": "illegal token"}))
    assert dead.retryable is False
    assert dead.invalid_token is True

    transport, _ = hanging_transport("push-api", {"oauth-login": TOKEN_OK})
    r = asyncio.run(HmsProvider("123456", "secret", transport=transport, timeout=0.03).send(device, {}))
    assert r.error == "TIMEOUT"
    assert r.retryable is True

    http = fake_http({"oauth-login.cloud.huawei.com": oauth()})
    net = asyncio.run(HmsProvider("123456", "secret", transport=http.transport).send(device, {}))
    assert (net.error, net.retryable) == ("NETWORK_ERROR", True)

    http = fake_http({"oauth-login.cloud.huawei.com": [(502, "bad gateway")]})
    outage = asyncio.run(HmsProvider("123456", "secret", transport=http.transport).send(device, {}))
    assert (outage.error, outage.retryable) == ("AUTH_FAILED", True)
    http = fake_http({"oauth-login.cloud.huawei.com": [(401, {"error": "invalid_client"})]})
    denied = asyncio.run(HmsProvider("123456", "secret", transport=http.transport).send(device, {}))
    assert (denied.error, denied.retryable) == ("AUTH_FAILED", False)


def test_apns_429_503_and_an_expired_provider_token_are_retryable_a_bad_token_is_not():
    def send(status, reason, headers=None):
        http = fake_http({"api.push.apple.com": [(status, {"reason": reason}, headers or {})]})
        apns = ApnsProvider(**APNS, transport=http.transport)
        return asyncio.run(apns.send({"provider": "apns", "token": "t"}, {"title": "x"}))

    limited = send(429, "TooManyRequests", {"retry-after": "2"})
    assert limited.retryable is True
    assert limited.retry_after == 2
    assert send(503, "ServiceUnavailable").retryable is True
    assert send(403, "ExpiredProviderToken").retryable is True
    assert send(400, "BadDeviceToken").retryable is False
    assert send(410, "Unregistered").retryable is False


def test_apns_a_transport_that_never_answers_times_out():
    transport, _ = hanging_transport("api.push.apple.com", {})
    apns = ApnsProvider(**APNS, transport=transport, timeout=0.03)
    r = asyncio.run(apns.send({"provider": "apns", "token": "t"}, {}))
    assert r.error == "TIMEOUT"
    assert r.retryable is True


def test_wasla_passes_its_timeout_to_the_built_in_providers_and_retries_a_timeout():
    transport, state = hanging_transport(
        "fcm.googleapis.com", {"oauth2": TOKEN_OK, "fcm.googleapis.com": (200, {"name": "m"}), "hang_times": 1}
    )
    fcm = FcmProvider(FCM_ACCOUNT, transport=transport)
    assert fcm.timeout == 10
    wasla = Wasla(fcm=fcm, timeout=0.03, retry_delay=0.001)
    assert fcm.timeout == 0.03
    r = asyncio.run(wasla.send(FCM_DEVICE, {"title": "x"}))
    assert r.ok is True
    assert state["hung"] == 1


def test_a_providers_own_timeout_wins_and_zero_disables_the_limit():
    http = fake_http({"oauth-login": oauth(), "push-api": [(200, {"code": "80000000", "requestId": "r"})]})
    hms = HmsProvider("123456", "secret", transport=http.transport, timeout=0)
    apns = ApnsProvider(**APNS, timeout=3)
    Wasla(hms=hms, apns=apns, timeout=20)
    assert (hms.timeout, apns.timeout) == (0, 3)
    assert asyncio.run(hms.send({"provider": "hms", "token": "t"}, {})).ok is True


def test_send_result_defaults_to_not_retryable():
    r = SendResult(provider="fcm", token="t", ok=True)
    assert (r.retryable, r.retry_after) == (False, None)
