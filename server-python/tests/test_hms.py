import asyncio
import json
from urllib.parse import parse_qs

from helpers import fake_http

from wasla import HmsProvider

OPTS = {"app_id": "123456", "app_secret": "secret"}


def oauth():
    return [(200, {"access_token": "hms-token", "expires_in": 3600})]


def test_sends_with_client_credentials_and_the_hms_message_shape():
    http = fake_http(
        {
            "oauth-login.cloud.huawei.com": oauth(),
            "push-api.cloud.huawei.com": [(200, {"code": "80000000", "msg": "Success", "requestId": "req-1"})],
        }
    )
    hms = HmsProvider(**OPTS, transport=http.transport)
    r = asyncio.run(
        hms.send(
            {"provider": "hms", "token": "hms-tok"},
            {"title": "طلبك وصل", "body": "Order 7", "data": {"orderId": "7"}, "ttl": 600, "channelId": "orders"},
        )
    )

    assert r.ok is True
    assert r.id == "req-1"
    form = parse_qs(http.calls[0].text)
    assert form["grant_type"] == ["client_credentials"]
    assert form["client_id"] == ["123456"]
    assert form["client_secret"] == ["secret"]

    send = http.calls[1]
    assert send.url == "https://push-api.cloud.huawei.com/v1/123456/messages:send"
    assert send.headers["authorization"] == "Bearer hms-token"
    assert send.headers["content-type"] == "application/json;charset=utf-8"
    req = send.json()
    assert req["validate_only"] is False
    msg = req["message"]
    assert msg["token"] == ["hms-tok"]
    assert msg["data"] == json.dumps({"orderId": "7"}, separators=(",", ":")), "HMS data is a JSON string"
    assert msg["android"]["urgency"] == "HIGH"
    assert msg["android"]["ttl"] == "600s"
    assert msg["android"]["notification"]["click_action"] == {"type": 3}
    assert msg["android"]["notification"]["title"] == "طلبك وصل"
    assert msg["android"]["notification"]["channel_id"] == "orders"
    assert msg["notification"] == {"title": "طلبك وصل", "body": "Order 7"}
    assert "طلبك وصل".encode("utf-8") in send.body
    assert b"\\u" not in send.body


def test_silent_message_sends_data_only():
    hms = HmsProvider(**OPTS, transport=fake_http({}).transport)
    req = hms.build_request({"provider": "hms", "token": "t"}, {"silent": True, "data": {"a": "1"}})
    assert "notification" not in req["message"]
    assert "notification" not in req["message"]["android"]
    assert req["message"]["android"]["urgency"] == "NORMAL"
    assert req["message"]["data"] == '{"a":"1"}'


def test_80300007_marks_the_token_invalid():
    http = fake_http(
        {
            "oauth-login.cloud.huawei.com": oauth(),
            "push-api.cloud.huawei.com": [(200, {"code": "80300007", "msg": "All the tokens are invalid"})],
        }
    )
    r = asyncio.run(HmsProvider(**OPTS, transport=http.transport).send({"provider": "hms", "token": "dead"}, {"title": "x"}))
    assert r.ok is False
    assert r.status == 200
    assert r.error == "80300007"
    assert r.detail == "All the tokens are invalid"
    assert r.invalid_token is True


def test_other_errors_are_not_dead_tokens():
    http = fake_http(
        {
            "oauth-login.cloud.huawei.com": oauth(),
            "push-api.cloud.huawei.com": [(400, {"code": "80100003", "msg": "Illegal payload"})],
        }
    )
    r = asyncio.run(HmsProvider(**OPTS, transport=http.transport).send({"provider": "hms", "token": "t"}, {"title": "x"}))
    assert r.error == "80100003"
    assert r.status == 400
    assert r.invalid_token is False


def test_refreshes_the_access_token_once_when_it_is_rejected():
    http = fake_http(
        {
            "oauth-login.cloud.huawei.com": [
                (200, {"access_token": "old", "expires_in": 3600}),
                (200, {"access_token": "new", "expires_in": 3600}),
            ],
            "push-api.cloud.huawei.com": [
                (401, {"code": "80200003", "msg": "OAuth token expired"}),
                (200, {"code": "80000000", "msg": "Success", "requestId": "req-2"}),
            ],
        }
    )
    r = asyncio.run(HmsProvider(**OPTS, transport=http.transport).send({"provider": "hms", "token": "t"}, {"title": "x"}))
    assert r.ok is True
    assert r.id == "req-2"
    sends = [c for c in http.calls if "push-api" in c.url]
    assert sends[0].headers["authorization"] == "Bearer old"
    assert sends[1].headers["authorization"] == "Bearer new"


def test_gives_up_after_one_retry():
    http = fake_http(
        {
            "oauth-login.cloud.huawei.com": oauth(),
            "push-api.cloud.huawei.com": [(200, {"code": "80200001", "msg": "Oauth authentication error"})],
        }
    )
    r = asyncio.run(HmsProvider(**OPTS, transport=http.transport).send({"provider": "hms", "token": "t"}, {"title": "x"}))
    assert r.ok is False
    assert r.error == "80200001"
    assert len([c for c in http.calls if "push-api" in c.url]) == 2


def test_oauth_failure_is_a_result():
    http = fake_http({"oauth-login.cloud.huawei.com": [(400, {"error": 1101})]})
    r = asyncio.run(HmsProvider(**OPTS, transport=http.transport).send({"provider": "hms", "token": "t"}, {"title": "x"}))
    assert r.error == "AUTH_FAILED"
    assert "HMS OAuth failed (400)" in r.detail


def test_sound_and_collapse_key_and_overrides():
    hms = HmsProvider(**OPTS, api_base="https://push-api.cloud.huawei.asia")
    msg = hms.build_request(
        {"provider": "hms", "token": "t"},
        {"body": "x", "sound": "default", "collapse_key": "c1", "overrides": {"hms": {"apns": {"x": 1}}}},
    )["message"]
    assert msg["android"]["notification"]["default_sound"] is True
    assert msg["android"]["notification"]["tag"] == "c1"
    assert msg["apns"] == {"x": 1}
