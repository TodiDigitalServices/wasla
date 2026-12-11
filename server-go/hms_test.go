package wasla

import (
	"context"
	"net/url"
	"testing"
	"time"
)

func newTestHMS(routes map[string][]reply) (*HMSProvider, *fakeTransport) {
	fake, client := newFake(routes)
	p := NewHMS("123456", "secret")
	p.HTTPClient = client
	return p, fake
}

func TestHMSSendsWithClientCredentialsAndHMSShape(t *testing.T) {
	hms, fake := newTestHMS(map[string][]reply{
		"oauth-login.cloud.huawei.com": {{200, map[string]any{"access_token": "hms-token", "expires_in": 3600}}},
		"push-api.cloud.huawei.com":    {{200, map[string]any{"code": "80000000", "msg": "Success", "requestId": "req-1"}}},
	})
	r := hms.Send(context.Background(), Device{Provider: ProviderHMS, Token: "hms-tok"}, Message{
		Title: "طلبك وصل", Body: "Order 7", Data: map[string]string{"orderId": "7"}, TTL: 600 * time.Second, ChannelID: "orders",
	})

	eq(t, r.OK, true, "OK")
	eq(t, r.ID, "req-1", "ID")
	form, err := url.ParseQuery(fake.calls[0].Body)
	if err != nil {
		t.Fatal(err)
	}
	eq(t, form.Get("grant_type"), "client_credentials", "grant_type")
	eq(t, form.Get("client_id"), "123456", "client_id")
	eq(t, form.Get("client_secret"), "secret", "client_secret")

	send := fake.calls[1]
	eq(t, send.URL, "https://push-api.cloud.huawei.com/v1/123456/messages:send", "URL")
	eq(t, send.Headers.Get("authorization"), "Bearer hms-token", "authorization")
	eq(t, send.Headers.Get("content-type"), "application/json;charset=utf-8", "content-type")
	req := jsonOf(t, send.Body)
	eq(t, req["validate_only"], any(false), "validate_only")
	msg := req["message"].(map[string]any)
	assertJSON(t, msg["token"], []string{"hms-tok"})
	eq(t, msg["data"], any(`{"orderId":"7"}`), "HMS data is a JSON string")
	android := msg["android"].(map[string]any)
	eq(t, android["urgency"], any("HIGH"), "urgency")
	eq(t, android["ttl"], any("600s"), "ttl")
	n := android["notification"].(map[string]any)
	assertJSON(t, n["click_action"], map[string]any{"type": 3})
	eq(t, n["title"], any("طلبك وصل"), "title")
	eq(t, n["channel_id"], any("orders"), "channel_id")
	assertJSON(t, msg["notification"], map[string]any{"title": "طلبك وصل", "body": "Order 7"})
}

func TestHMSSilentSendsDataOnly(t *testing.T) {
	hms, _ := newTestHMS(nil)
	req, err := hms.buildRequest(Device{Provider: ProviderHMS, Token: "t"}, Message{Silent: true, Data: map[string]string{"a": "1"}})
	if err != nil {
		t.Fatal(err)
	}
	msg := req["message"].(map[string]any)
	if _, ok := msg["notification"]; ok {
		t.Error("silent message has a notification")
	}
	android := msg["android"].(map[string]any)
	if _, ok := android["notification"]; ok {
		t.Error("silent message has android.notification")
	}
	eq(t, android["urgency"], any("NORMAL"), "urgency")
}

func TestHMSSoundCollapseKeyAndOverrides(t *testing.T) {
	hms, _ := newTestHMS(nil)
	req, err := hms.buildRequest(Device{Provider: ProviderHMS, Token: "t"}, Message{
		Body: "b", Sound: "chime", CollapseKey: "k", Priority: PriorityNormal,
		Overrides: Overrides{HMS: map[string]any{"token": []string{"x", "y"}}},
	})
	if err != nil {
		t.Fatal(err)
	}
	msg := req["message"].(map[string]any)
	android := msg["android"].(map[string]any)
	eq(t, android["urgency"], any("NORMAL"), "urgency")
	n := android["notification"].(map[string]any)
	eq(t, n["default_sound"], any(false), "default_sound")
	eq(t, n["tag"], any("k"), "tag")
	assertJSON(t, msg["token"], []string{"x", "y"})
}

func TestHMS80300007MarksTokenInvalid(t *testing.T) {
	hms, _ := newTestHMS(map[string][]reply{
		"oauth-login.cloud.huawei.com": {{200, map[string]any{"access_token": "hms-token", "expires_in": 3600}}},
		"push-api.cloud.huawei.com":    {{200, map[string]any{"code": "80300007", "msg": "All the tokens are invalid"}}},
	})
	r := hms.Send(context.Background(), Device{Provider: ProviderHMS, Token: "dead"}, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Error, "80300007", "Error")
	eq(t, r.Detail, "All the tokens are invalid", "Detail")
	eq(t, r.InvalidToken, true, "InvalidToken")
}

func TestHMSRefreshesAccessTokenOnceWhenRejected(t *testing.T) {
	hms, fake := newTestHMS(map[string][]reply{
		"oauth-login.cloud.huawei.com": {
			{200, map[string]any{"access_token": "old", "expires_in": 3600}},
			{200, map[string]any{"access_token": "new", "expires_in": 3600}},
		},
		"push-api.cloud.huawei.com": {
			{401, map[string]any{"code": "80200003", "msg": "OAuth token expired"}},
			{200, map[string]any{"code": "80000000", "msg": "Success", "requestId": "req-2"}},
		},
	})
	r := hms.Send(context.Background(), Device{Provider: ProviderHMS, Token: "t"}, Message{Title: "x"})
	eq(t, r.OK, true, "OK")
	eq(t, r.ID, "req-2", "ID")
	sends := fake.matching("push-api")
	eq(t, sends[0].Headers.Get("authorization"), "Bearer old", "first auth")
	eq(t, sends[1].Headers.Get("authorization"), "Bearer new", "retry auth")
}

func TestHMSRetriesOnAuthCodeWith200AndOnlyOnce(t *testing.T) {
	hms, fake := newTestHMS(map[string][]reply{
		"oauth-login.cloud.huawei.com": {{200, map[string]any{"access_token": "tok", "expires_in": 3600}}},
		"push-api.cloud.huawei.com":    {{200, map[string]any{"code": "80200001", "msg": "OAuth authentication error"}}},
	})
	r := hms.Send(context.Background(), Device{Provider: ProviderHMS, Token: "t"}, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Error, "80200001", "Error")
	eq(t, r.InvalidToken, false, "InvalidToken")
	eq(t, len(fake.matching("push-api")), 2, "send attempts")
	eq(t, len(fake.matching("oauth-login")), 2, "token fetches")
}

func TestHMSNonJSONError(t *testing.T) {
	hms, _ := newTestHMS(map[string][]reply{
		"oauth-login.cloud.huawei.com": {{200, map[string]any{"access_token": "tok", "expires_in": 3600}}},
		"push-api.cloud.huawei.com":    {{502, "Bad Gateway"}},
	})
	r := hms.Send(context.Background(), Device{Provider: ProviderHMS, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "HTTP_502", "Error")
	eq(t, r.Detail, "Bad Gateway", "Detail")
	eq(t, r.Status, 502, "Status")
}

func TestHMSNeedsCredentials(t *testing.T) {
	if _, err := New(Config{HMS: NewHMS("", "secret")}); err == nil {
		t.Error("empty app id accepted")
	}
}
