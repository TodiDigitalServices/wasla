package wasla

import (
	"context"
	"encoding/json"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func testAccount(t *testing.T) ServiceAccount {
	return ServiceAccount{
		ProjectID:   "demo-project",
		ClientEmail: "svc@demo-project.iam.gserviceaccount.com",
		PrivateKey:  rsaPEM(t),
	}
}

func oauthOK(token string) reply {
	return reply{200, map[string]any{"access_token": token, "expires_in": 3600}}
}

func newTestFCM(t *testing.T, routes map[string][]reply) (*FCMProvider, *fakeTransport) {
	t.Helper()
	fake, client := newFake(routes)
	p := NewFCMFromServiceAccount(testAccount(t))
	if p.err != nil {
		t.Fatal(p.err)
	}
	p.HTTPClient = client
	return p, fake
}

func TestFCMSendsNotificationAndReusesOAuthToken(t *testing.T) {
	fcm, fake := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("ya29.test")},
		"fcm.googleapis.com":    {{200, map[string]any{"name": "projects/demo-project/messages/1"}}},
	})
	device := Device{Provider: ProviderFCM, Token: "tok-1"}
	ctx := context.Background()

	r1 := fcm.Send(ctx, device, Message{Title: "Hi", Body: "There", Data: map[string]string{"orderId": "7"}, ChannelID: "orders"})
	r2 := fcm.Send(ctx, device, Message{Title: "Again"})

	eq(t, r1.OK, true, "r1.OK")
	eq(t, r1.ID, "projects/demo-project/messages/1", "r1.ID")
	eq(t, r1.Status, 200, "r1.Status")
	eq(t, r2.OK, true, "r2.OK")
	eq(t, len(fake.matching("oauth2")), 1, "token requests (cached)")

	oauth := fake.calls[0]
	eq(t, oauth.Headers.Get("content-type"), "application/x-www-form-urlencoded", "oauth content-type")
	form, err := url.ParseQuery(oauth.Body)
	if err != nil {
		t.Fatal(err)
	}
	eq(t, form.Get("grant_type"), "urn:ietf:params:oauth:grant-type:jwt-bearer", "grant_type")
	jwt := decodeJWT(t, form.Get("assertion"))
	eq(t, jwt.Header["alg"], any("RS256"), "alg")
	eq(t, jwt.Payload["iss"], any("svc@demo-project.iam.gserviceaccount.com"), "iss")
	eq(t, jwt.Payload["scope"], any("https://www.googleapis.com/auth/firebase.messaging"), "scope")
	eq(t, jwt.Payload["aud"], any("https://oauth2.googleapis.com/token"), "aud")

	send := fake.calls[1]
	eq(t, send.URL, "https://fcm.googleapis.com/v1/projects/demo-project/messages:send", "send URL")
	eq(t, send.Headers.Get("authorization"), "Bearer ya29.test", "authorization")
	eq(t, send.Headers.Get("content-type"), "application/json", "content-type")
	body := jsonOf(t, send.Body)["message"].(map[string]any)
	eq(t, body["token"], any("tok-1"), "token")
	assertJSON(t, body["notification"], map[string]any{"title": "Hi", "body": "There"})
	assertJSON(t, body["data"], map[string]any{"orderId": "7"})
	android := body["android"].(map[string]any)
	eq(t, android["priority"], any("HIGH"), "android.priority")
	eq(t, android["notification"].(map[string]any)["channel_id"], any("orders"), "channel_id")
	headers := body["apns"].(map[string]any)["headers"].(map[string]any)
	eq(t, headers["apns-priority"], any("10"), "apns-priority")
}

func TestFCMSilentMessage(t *testing.T) {
	fcm, _ := newTestFCM(t, nil)
	body := fcm.buildRequest(Device{Provider: ProviderFCM, Token: "t"}, Message{Silent: true, Data: map[string]string{"a": "1"}})["message"].(map[string]any)
	if _, ok := body["notification"]; ok {
		t.Error("silent message has a notification block")
	}
	android := body["android"].(map[string]any)
	eq(t, android["priority"], any("NORMAL"), "android.priority")
	if _, ok := android["notification"]; ok {
		t.Error("silent message has android.notification")
	}
	apns := body["apns"].(map[string]any)
	eq(t, apns["headers"].(map[string]string)["apns-push-type"], "background", "apns-push-type")
	eq(t, apns["headers"].(map[string]string)["apns-priority"], "5", "apns-priority")
	eq(t, apns["payload"].(map[string]any)["aps"].(map[string]any)["content-available"], any(1), "content-available")
}

func TestFCMOptionalFieldsAndOverrides(t *testing.T) {
	fcm, _ := newTestFCM(t, nil)
	body := fcm.buildRequest(Device{Provider: ProviderFCM, Token: "t"}, Message{
		Title: "x", Image: "https://img", Sound: "default", Badge: Int(0), TTL: 600e9, CollapseKey: "k",
		Overrides: Overrides{FCM: map[string]any{"fcm_options": map[string]any{"analytics_label": "l"}, "token": "other"}},
	})["message"].(map[string]any)
	assertJSON(t, body["android"], map[string]any{
		"priority": "HIGH", "ttl": "600s", "collapse_key": "k", "notification": map[string]any{"sound": "default"},
	})
	assertJSON(t, body["apns"], map[string]any{
		"headers": map[string]any{"apns-priority": "10", "apns-collapse-id": "k"},
		"payload": map[string]any{"aps": map[string]any{"sound": "default", "mutable-content": 1, "badge": 0}},
	})
	assertJSON(t, body["notification"], map[string]any{"title": "x", "image": "https://img"})
	eq(t, body["token"], any("other"), "override replaces token")
	if _, ok := body["fcm_options"]; !ok {
		t.Error("override field missing")
	}
}

func TestFCMUnregisteredMarksTokenInvalid(t *testing.T) {
	fcm, _ := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("ya29.test")},
		"fcm.googleapis.com": {{404, map[string]any{"error": map[string]any{
			"status":  "NOT_FOUND",
			"message": "Requested entity was not found.",
			"details": []any{map[string]any{"errorCode": "UNREGISTERED"}},
		}}}},
	})
	r := fcm.Send(context.Background(), Device{Provider: ProviderFCM, Token: "dead"}, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Error, "UNREGISTERED", "Error")
	eq(t, r.Detail, "Requested entity was not found.", "Detail")
	eq(t, r.Status, 404, "Status")
	eq(t, r.InvalidToken, true, "InvalidToken")
}

func TestFCMInvalidArgumentIsNotADeadToken(t *testing.T) {
	fcm, _ := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("ya29.test")},
		"fcm.googleapis.com":    {{400, map[string]any{"error": map[string]any{"status": "INVALID_ARGUMENT", "message": "bad"}}}},
	})
	r := fcm.Send(context.Background(), Device{Provider: ProviderFCM, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "INVALID_ARGUMENT", "Error")
	eq(t, r.InvalidToken, false, "InvalidToken")
}

func TestFCMNonJSONErrorKeepsRawText(t *testing.T) {
	fcm, _ := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("ya29.test")},
		"fcm.googleapis.com":    {{503, "<html>down</html>"}},
	})
	r := fcm.Send(context.Background(), Device{Provider: ProviderFCM, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "HTTP_503", "Error")
	eq(t, r.Detail, "<html>down</html>", "Detail")
	eq(t, r.InvalidToken, false, "InvalidToken")
}

func TestFCM401DropsCachedToken(t *testing.T) {
	fcm, fake := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("one"), oauthOK("two")},
		"fcm.googleapis.com": {
			{401, map[string]any{"error": map[string]any{"status": "UNAUTHENTICATED", "message": "expired"}}},
			{200, map[string]any{"name": "m"}},
		},
	})
	d := Device{Provider: ProviderFCM, Token: "t"}
	r1 := fcm.Send(context.Background(), d, Message{Title: "x"})
	eq(t, r1.Error, "UNAUTHENTICATED", "first send")
	r2 := fcm.Send(context.Background(), d, Message{Title: "x"})
	eq(t, r2.OK, true, "second send")
	sends := fake.matching("fcm.googleapis.com")
	eq(t, sends[1].Headers.Get("authorization"), "Bearer two", "fresh token after 401")
}

func TestFCMOAuthFailure(t *testing.T) {
	fcm, _ := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {{400, map[string]any{"error": "invalid_grant"}}},
	})
	r := fcm.Send(context.Background(), Device{Provider: ProviderFCM, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "AUTH_FAILED", "Error")
	if !strings.Contains(r.Detail, "FCM OAuth failed (400)") {
		t.Errorf("Detail = %q", r.Detail)
	}
}

func TestFCMKeepsUnicodeAndHTMLUnescaped(t *testing.T) {
	fcm, fake := newTestFCM(t, map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("ya29.test")},
		"fcm.googleapis.com":    {{200, map[string]any{"name": "m"}}},
	})
	fcm.Send(context.Background(), Device{Provider: ProviderFCM, Token: "t"}, Message{Title: "طلبك وصل", Body: "a & <b>"})
	body := fake.matching("fcm.googleapis.com")[0].Body
	if !strings.Contains(body, "طلبك وصل") || !strings.Contains(body, "a & <b>") {
		t.Errorf("body escaped: %s", body)
	}
}

func TestFCMFromJSONAndFile(t *testing.T) {
	raw, _ := json.Marshal(testAccount(t))
	if _, err := New(Config{FCM: NewFCM(raw)}); err != nil {
		t.Fatalf("JSON bytes: %v", err)
	}
	path := filepath.Join(t.TempDir(), "sa.json")
	if err := os.WriteFile(path, raw, 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := FCMFromFile(path); err != nil {
		t.Fatalf("file: %v", err)
	}
	if _, err := FCMFromFile(filepath.Join(t.TempDir(), "missing.json")); err == nil {
		t.Error("missing file accepted")
	}
	if _, err := New(Config{FCM: NewFCM([]byte(`{"project_id":"p"}`))}); err == nil || !strings.Contains(err.Error(), "project_id, client_email and private_key") {
		t.Errorf("incomplete account: %v", err)
	}
	if _, err := New(Config{FCM: NewFCM([]byte(`not json`))}); err == nil {
		t.Error("invalid JSON accepted")
	}
}
