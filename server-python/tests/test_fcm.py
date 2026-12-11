import asyncio
import json
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from helpers import decode_jwt, fake_http, rsa_pem

from wasla import FcmProvider, _util

PEM = rsa_pem()
ACCOUNT = {
    "project_id": "demo-project",
    "client_email": "svc@demo-project.iam.gserviceaccount.com",
    "private_key": PEM,
}


def oauth():
    return [(200, {"access_token": "ya29.test", "expires_in": 3600})]


def test_sends_a_notification_with_an_oauth_token_and_reuses_it():
    http = fake_http(
        {
            "oauth2.googleapis.com": oauth(),
            "fcm.googleapis.com": [(200, {"name": "projects/demo-project/messages/1"})],
        }
    )
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    device = {"provider": "fcm", "token": "tok-1"}

    async def run():
        r1 = await fcm.send(device, {"title": "Hi", "body": "There", "data": {"orderId": "7"}, "channel_id": "orders"})
        r2 = await fcm.send(device, {"title": "Again"})
        return r1, r2

    r1, r2 = asyncio.run(run())
    assert r1.ok is True
    assert r1.id == "projects/demo-project/messages/1"
    assert r1.status == 200
    assert r2.ok is True
    assert len([c for c in http.calls if "oauth2" in c.url]) == 1, "token cached"

    form = parse_qs(http.calls[0].text)
    assert form["grant_type"] == ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
    jwt = decode_jwt(form["assertion"][0])
    assert jwt["header"] == {"alg": "RS256", "typ": "JWT"}
    assert jwt["payload"]["iss"] == ACCOUNT["client_email"]
    assert jwt["payload"]["scope"] == "https://www.googleapis.com/auth/firebase.messaging"
    assert jwt["payload"]["aud"] == "https://oauth2.googleapis.com/token"
    assert jwt["payload"]["exp"] - jwt["payload"]["iat"] == 3600
    public = load_pem_private_key(PEM.encode(), None).public_key()
    public.verify(jwt["signature"], jwt["signing_input"], padding.PKCS1v15(), hashes.SHA256())

    send = http.calls[1]
    assert send.url == "https://fcm.googleapis.com/v1/projects/demo-project/messages:send"
    assert send.headers["authorization"] == "Bearer ya29.test"
    body = send.json()["message"]
    assert body["token"] == "tok-1"
    assert body["notification"] == {"title": "Hi", "body": "There"}
    assert body["data"] == {"orderId": "7"}
    assert body["android"]["priority"] == "HIGH"
    assert body["android"]["notification"]["channel_id"] == "orders"
    assert body["apns"]["headers"]["apns-priority"] == "10"


def test_silent_message_has_no_notification_block_and_uses_background_push_on_ios():
    fcm = FcmProvider(service_account=ACCOUNT, transport=fake_http({}).transport)
    body = fcm.build_request({"provider": "fcm", "token": "t"}, {"silent": True, "data": {"a": "1"}})["message"]
    assert "notification" not in body
    assert "notification" not in body["android"]
    assert body["android"]["priority"] == "NORMAL"
    assert body["apns"]["headers"]["apns-push-type"] == "background"
    assert body["apns"]["headers"]["apns-priority"] == "5"
    assert body["apns"]["payload"]["aps"]["content-available"] == 1


def test_unregistered_marks_the_token_invalid():
    http = fake_http(
        {
            "oauth2.googleapis.com": oauth(),
            "fcm.googleapis.com": [
                (
                    404,
                    {
                        "error": {
                            "status": "NOT_FOUND",
                            "message": "Requested entity was not found.",
                            "details": [{"errorCode": "UNREGISTERED"}],
                        }
                    },
                )
            ],
        }
    )
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    r = asyncio.run(fcm.send({"provider": "fcm", "token": "dead"}, {"title": "x"}))
    assert r.ok is False
    assert r.status == 404
    assert r.error == "UNREGISTERED"
    assert r.detail == "Requested entity was not found."
    assert r.invalid_token is True


def test_invalid_argument_is_not_treated_as_a_dead_token():
    http = fake_http(
        {
            "oauth2.googleapis.com": oauth(),
            "fcm.googleapis.com": [(400, {"error": {"status": "INVALID_ARGUMENT", "message": "bad"}})],
        }
    )
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    r = asyncio.run(fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"}))
    assert r.error == "INVALID_ARGUMENT"
    assert r.detail == "bad"
    assert r.invalid_token is False


def test_non_json_error_keeps_the_raw_body():
    http = fake_http({"oauth2.googleapis.com": oauth(), "fcm.googleapis.com": [(503, "Service Unavailable")]})
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    r = asyncio.run(fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"}))
    assert r.error == "HTTP_503"
    assert r.detail == "Service Unavailable"
    assert r.invalid_token is False


def test_accepts_the_service_account_as_a_json_string_or_a_path(tmp_path):
    FcmProvider(service_account=json.dumps(ACCOUNT))
    path = tmp_path / "firebase.json"
    path.write_text(json.dumps(ACCOUNT))
    assert FcmProvider(service_account=str(path)).project_id == "demo-project"
    assert FcmProvider(service_account=path).project_id == "demo-project"


def test_rejects_an_incomplete_service_account():
    with pytest.raises(ValueError, match="project_id"):
        FcmProvider(service_account={"project_id": "x"})


def test_oauth_failure_is_a_result_not_an_exception():
    http = fake_http({"oauth2.googleapis.com": [(400, {"error": "invalid_grant"})]})
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    r = asyncio.run(fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"}))
    assert r.ok is False
    assert r.error == "AUTH_FAILED"
    assert "invalid_grant" in r.detail


def test_401_drops_the_cached_access_token():
    http = fake_http(
        {
            "oauth2.googleapis.com": [
                (200, {"access_token": "old", "expires_in": 3600}),
                (200, {"access_token": "new", "expires_in": 3600}),
            ],
            "fcm.googleapis.com": [(401, {"error": {"status": "UNAUTHENTICATED"}}), (200, {"name": "m"})],
        }
    )
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)

    async def run():
        first = await fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"})
        second = await fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"})
        return first, second

    first, second = asyncio.run(run())
    assert first.error == "UNAUTHENTICATED"
    assert second.ok is True
    sends = [c for c in http.calls if urlparse(c.url).hostname == "fcm.googleapis.com"]
    assert [c.headers["authorization"] for c in sends] == ["Bearer old", "Bearer new"]


def test_refreshes_the_access_token_before_it_expires(monkeypatch):
    http = fake_http(
        {
            "oauth2.googleapis.com": [
                (200, {"access_token": "one", "expires_in": 3600}),
                (200, {"access_token": "two", "expires_in": 3600}),
            ],
            "fcm.googleapis.com": [(200, {"name": "m"})],
        }
    )
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    clock = [1_000_000]
    monkeypatch.setattr(_util, "now_seconds", lambda: clock[0])

    async def run():
        await fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"})
        clock[0] += 3600 - 30  # inside the 60 s safety margin
        await fcm.send({"provider": "fcm", "token": "t"}, {"title": "x"})

    asyncio.run(run())
    sends = [c for c in http.calls if urlparse(c.url).hostname == "fcm.googleapis.com"]
    assert [c.headers["authorization"] for c in sends] == ["Bearer one", "Bearer two"]


def test_parallel_sends_share_one_oauth_request():
    http = fake_http({"oauth2.googleapis.com": oauth(), "fcm.googleapis.com": [(200, {"name": "m"})]})
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)

    async def run():
        return await asyncio.gather(*(fcm.send({"provider": "fcm", "token": str(i)}, {"title": "x"}) for i in range(5)))

    assert all(r.ok for r in asyncio.run(run()))
    assert len([c for c in http.calls if "oauth2" in c.url]) == 1


def test_arabic_stays_unescaped_and_data_values_become_strings():
    http = fake_http({"oauth2.googleapis.com": oauth(), "fcm.googleapis.com": [(200, {"name": "m"})]})
    fcm = FcmProvider(service_account=ACCOUNT, transport=http.transport)
    asyncio.run(
        fcm.send(
            {"provider": "fcm", "token": "t"},
            {"title": "طلبك وصل", "data": {"orderId": 7, "paid": True, "meta": {"a": 1}}},
        )
    )
    raw = http.calls[1].body
    assert "طلبك وصل".encode("utf-8") in raw
    assert b"\\u" not in raw
    assert json.loads(raw)["message"]["data"] == {"orderId": "7", "paid": "true", "meta": '{"a":1}'}


def test_collapse_key_ttl_badge_image_and_overrides():
    fcm = FcmProvider(service_account=ACCOUNT)
    body = fcm.build_request(
        {"provider": "fcm", "token": "t"},
        {
            "title": "Hi",
            "image": "https://example.com/a.png",
            "sound": "default",
            "badge": 0,
            "ttl": 600,
            "collapseKey": "order-7",
            "overrides": {"fcm": {"fcm_options": {"analytics_label": "orders"}}},
        },
    )["message"]
    assert body["android"]["ttl"] == "600s"
    assert body["android"]["collapse_key"] == "order-7"
    assert body["android"]["notification"] == {"sound": "default"}
    assert body["apns"]["headers"]["apns-collapse-id"] == "order-7"
    assert body["apns"]["payload"]["aps"] == {"sound": "default", "mutable-content": 1, "badge": 0}
    assert body["notification"] == {"title": "Hi", "image": "https://example.com/a.png"}
    assert body["fcm_options"] == {"analytics_label": "orders"}
