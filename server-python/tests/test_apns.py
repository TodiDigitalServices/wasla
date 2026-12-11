import asyncio
import json

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from helpers import decode_jwt, ec_pem, fake_http

from wasla import ApnsProvider, _util

PEM, PUBLIC = ec_pem()
BASE = {"key": PEM, "key_id": "ABC123DEFG", "team_id": "TEAM123456", "bundle_id": "com.todi.demo"}
PROD = "api.push.apple.com"
SANDBOX = "api.sandbox.push.apple.com"


def ok_reply():
    return [(200, "", {"apns-id": "apns-1"})]


def test_sends_an_alert_with_a_valid_es256_provider_token():
    http = fake_http({PROD: ok_reply()})
    apns = ApnsProvider(**BASE, transport=http.transport)
    r = asyncio.run(
        apns.send(
            {"provider": "apns", "token": "a1b2c3"},
            {"title": "Hi", "body": "There", "badge": 3, "sound": "default", "data": {"orderId": "7"}},
        )
    )

    assert r.ok is True
    assert r.id == "apns-1"
    assert r.status == 200
    call = http.calls[0]
    assert call.url == "https://api.push.apple.com/3/device/a1b2c3"
    assert call.headers["apns-topic"] == "com.todi.demo"
    assert call.headers["apns-push-type"] == "alert"
    assert call.headers["apns-priority"] == "10"
    assert call.headers["content-type"] == "application/json"
    assert call.json() == {
        "orderId": "7",
        "aps": {"alert": {"title": "Hi", "body": "There"}, "sound": "default", "badge": 3},
    }

    assert call.headers["authorization"].startswith("bearer ")
    jwt = decode_jwt(call.headers["authorization"][len("bearer ") :])
    assert jwt["header"] == {"alg": "ES256", "kid": "ABC123DEFG"}
    assert jwt["payload"]["iss"] == "TEAM123456"
    assert isinstance(jwt["payload"]["iat"], int)
    assert len(jwt["signature"]) == 64, "raw r||s, not DER"
    sig = jwt["signature"]
    der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
    PUBLIC.verify(der, jwt["signing_input"], ec.ECDSA(hashes.SHA256()))  # raises if invalid


def test_reuses_the_provider_token_between_sends():
    http = fake_http({PROD: ok_reply()})
    apns = ApnsProvider(**BASE, transport=http.transport)

    async def run():
        await apns.send({"provider": "apns", "token": "a"}, {"title": "1"})
        await apns.send({"provider": "apns", "token": "b"}, {"title": "2"})

    asyncio.run(run())
    assert http.calls[0].headers["authorization"] == http.calls[1].headers["authorization"]


def test_refreshes_the_provider_token_after_50_minutes(monkeypatch):
    http = fake_http({PROD: ok_reply()})
    apns = ApnsProvider(**BASE, transport=http.transport)
    clock = [2_000_000]
    monkeypatch.setattr(_util, "now_seconds", lambda: clock[0])

    async def run():
        await apns.send({"provider": "apns", "token": "a"}, {"title": "1"})
        clock[0] += 49 * 60
        await apns.send({"provider": "apns", "token": "a"}, {"title": "2"})
        clock[0] += 2 * 60
        await apns.send({"provider": "apns", "token": "a"}, {"title": "3"})

    asyncio.run(run())
    auth = [c.headers["authorization"] for c in http.calls]
    assert auth[0] == auth[1]
    assert auth[2] != auth[1]
    assert decode_jwt(auth[2][7:])["payload"]["iat"] == 2_000_000 + 51 * 60


def test_silent_push_uses_background_type_and_priority_5():
    apns = ApnsProvider(**BASE)
    req = apns.build_request({"silent": True, "data": {"sync": "1"}})
    assert req["headers"]["apns-push-type"] == "background"
    assert req["headers"]["apns-priority"] == "5"
    assert req["payload"] == {"sync": "1", "aps": {"content-available": 1}}


def test_device_env_picks_the_sandbox_host():
    http = fake_http({SANDBOX: ok_reply(), PROD: ok_reply()})
    apns = ApnsProvider(**BASE, transport=http.transport)
    asyncio.run(apns.send({"provider": "apns", "token": "a", "env": "sandbox"}, {"title": "x"}))
    assert http.calls[0].url.startswith("https://api.sandbox.push.apple.com/3/device/")


def test_production_false_defaults_to_sandbox_but_device_env_wins():
    http = fake_http({SANDBOX: ok_reply(), PROD: ok_reply()})
    apns = ApnsProvider(**BASE, production=False, transport=http.transport)

    async def run():
        await apns.send({"provider": "apns", "token": "a"}, {"title": "x"})
        await apns.send({"provider": "apns", "token": "b", "env": "production"}, {"title": "x"})

    asyncio.run(run())
    assert SANDBOX in http.calls[0].url
    assert http.calls[1].url.startswith("https://api.push.apple.com/")


def test_410_unregistered_marks_the_token_invalid():
    http = fake_http({PROD: [(410, json.dumps({"reason": "Unregistered", "timestamp": 1}), {"apns-id": "x-1"})]})
    r = asyncio.run(ApnsProvider(**BASE, transport=http.transport).send({"provider": "apns", "token": "dead"}, {"title": "x"}))
    assert r.ok is False
    assert r.status == 410
    assert r.id == "x-1"
    assert r.error == "Unregistered"
    assert r.invalid_token is True


def test_bad_device_token_is_reported_but_not_treated_as_dead():
    http = fake_http({PROD: [(400, {"reason": "BadDeviceToken"})]})
    r = asyncio.run(ApnsProvider(**BASE, transport=http.transport).send({"provider": "apns", "token": "t"}, {"title": "x"}))
    assert r.error == "BadDeviceToken"
    assert r.invalid_token is False
    assert "sandbox" in r.detail


def test_expired_provider_token_forces_a_new_jwt():
    http = fake_http({PROD: [(403, {"reason": "ExpiredProviderToken"}), (200, "")]})
    apns = ApnsProvider(**BASE, transport=http.transport)
    clock = [3_000_000]

    async def run():
        first = await apns.send({"provider": "apns", "token": "t"}, {"title": "x"})
        clock[0] += 1
        await apns.send({"provider": "apns", "token": "t"}, {"title": "x"})
        return first

    mp = pytest.MonkeyPatch()
    mp.setattr(_util, "now_seconds", lambda: clock[0])
    try:
        first = asyncio.run(run())
    finally:
        mp.undo()
    assert first.error == "ExpiredProviderToken"
    assert first.invalid_token is False
    assert http.calls[0].headers["authorization"] != http.calls[1].headers["authorization"]


def test_network_errors_become_a_result():
    http = fake_http({})  # every request raises httpx.ConnectError
    r = asyncio.run(ApnsProvider(**BASE, transport=http.transport).send({"provider": "apns", "token": "t"}, {"title": "x"}))
    assert r.ok is False
    assert r.error == "NETWORK_ERROR"
    assert "unexpected request" in r.detail


def test_image_ttl_collapse_key_unicode_and_overrides(monkeypatch):
    monkeypatch.setattr(_util, "now_seconds", lambda: 100)
    apns = ApnsProvider(**BASE)
    req = apns.build_request(
        {
            "title": "طلبك وصل",
            "image": "https://example.com/a.png",
            "priority": "normal",
            "ttl": 60,
            "collapse_key": "order-7",
            "data": {"n": 7},
            "overrides": {"apns": {"headers": {"apns-priority": "1"}, "payload": {"extra": True}}},
        }
    )
    assert req["headers"]["apns-expiration"] == "160"
    assert req["headers"]["apns-collapse-id"] == "order-7"
    assert req["headers"]["apns-priority"] == "1"
    assert req["payload"]["aps"] == {"alert": {"title": "طلبك وصل"}, "mutable-content": 1}
    assert req["payload"]["wasla_image"] == "https://example.com/a.png"
    assert req["payload"]["n"] == "7"
    assert req["payload"]["extra"] is True
    assert "طلبك وصل" in _util.dumps(req["payload"])


def test_accepts_a_key_file_path(tmp_path):
    path = tmp_path / "AuthKey_ABC123DEFG.p8"
    path.write_text(PEM)
    assert ApnsProvider(str(path), "ABC123DEFG", "TEAM123456", "com.todi.demo").production is True
    assert ApnsProvider(path, "ABC123DEFG", "TEAM123456", "com.todi.demo", production=False).production is False


def test_needs_every_field():
    with pytest.raises(ValueError, match="bundle_id"):
        ApnsProvider(PEM, "ABC123DEFG", "TEAM123456", "")
