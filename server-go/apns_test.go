package wasla

import (
	"context"
	"crypto/ecdsa"
	"crypto/sha256"
	"io"
	"math/big"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

type apnsCall struct {
	Host    string
	Path    string
	Headers http.Header
	Body    string
}

// apnsTransport answers every request with one fixed response.
type apnsTransport struct {
	status  int
	body    string
	headers http.Header
	mu      sync.Mutex
	calls   []apnsCall
}

func (f *apnsTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	b, _ := io.ReadAll(req.Body)
	f.mu.Lock()
	f.calls = append(f.calls, apnsCall{Host: req.URL.Scheme + "://" + req.URL.Host, Path: req.URL.Path, Headers: req.Header.Clone(), Body: string(b)})
	f.mu.Unlock()
	h := f.headers
	if h == nil {
		h = http.Header{"Apns-Id": {"apns-1"}}
	}
	return &http.Response{StatusCode: f.status, Header: h, Body: io.NopCloser(strings.NewReader(f.body)), Request: req}, nil
}

func newTestAPNs(t *testing.T, status int, body string) (*APNsProvider, *apnsTransport, *ecdsa.PublicKey) {
	t.Helper()
	pemBytes, pub := ecPEM(t)
	p := NewAPNs(pemBytes, "ABC123DEFG", "TEAM123456", "com.todi.demo")
	if p.err != nil {
		t.Fatal(p.err)
	}
	fake := &apnsTransport{status: status, body: body}
	p.HTTPClient = &http.Client{Transport: fake}
	return p, fake, pub
}

func TestAPNsSendsAlertWithValidES256Token(t *testing.T) {
	apns, fake, pub := newTestAPNs(t, 200, "")
	r := apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "a1b2c3"}, Message{
		Title: "Hi", Body: "There", Badge: Int(3), Sound: "default", Data: map[string]string{"orderId": "7"},
	})

	eq(t, r.OK, true, "OK")
	eq(t, r.ID, "apns-1", "ID")
	c := fake.calls[0]
	eq(t, c.Host, "https://api.push.apple.com", "host (production)")
	eq(t, c.Path, "/3/device/a1b2c3", "path")
	eq(t, c.Headers.Get("apns-topic"), "com.todi.demo", "apns-topic")
	eq(t, c.Headers.Get("apns-push-type"), "alert", "apns-push-type")
	eq(t, c.Headers.Get("apns-priority"), "10", "apns-priority")
	eq(t, c.Headers.Get("content-type"), "application/json", "content-type")
	assertJSON(t, jsonOf(t, c.Body), map[string]any{
		"orderId": "7",
		"aps":     map[string]any{"alert": map[string]any{"title": "Hi", "body": "There"}, "sound": "default", "badge": 3},
	})

	auth := c.Headers.Get("authorization")
	if !strings.HasPrefix(auth, "bearer ") {
		t.Fatalf("authorization = %q", auth)
	}
	jwt := decodeJWT(t, strings.TrimPrefix(auth, "bearer "))
	eq(t, jwt.Header["alg"], any("ES256"), "alg")
	eq(t, jwt.Header["kid"], any("ABC123DEFG"), "kid")
	eq(t, jwt.Payload["iss"], any("TEAM123456"), "iss")
	if len(jwt.Signature) != 64 {
		t.Fatalf("signature is %d bytes, want raw r||s of 64", len(jwt.Signature))
	}
	digest := sha256.Sum256([]byte(jwt.SigningInput))
	rr, ss := new(big.Int).SetBytes(jwt.Signature[:32]), new(big.Int).SetBytes(jwt.Signature[32:])
	if !ecdsa.Verify(pub, digest[:], rr, ss) {
		t.Error("signature does not verify")
	}
}

func TestAPNsReusesProviderToken(t *testing.T) {
	apns, fake, _ := newTestAPNs(t, 200, "")
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "a"}, Message{Title: "1"})
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "b"}, Message{Title: "2"})
	eq(t, fake.calls[0].Headers.Get("authorization"), fake.calls[1].Headers.Get("authorization"), "authorization reused")
}

func TestAPNsSilentPush(t *testing.T) {
	apns, _, _ := newTestAPNs(t, 200, "")
	headers, payload := apns.buildRequest(Message{Silent: true, Data: map[string]string{"sync": "1"}})
	eq(t, headers["apns-push-type"], "background", "apns-push-type")
	eq(t, headers["apns-priority"], "5", "apns-priority")
	assertJSON(t, payload, map[string]any{"sync": "1", "aps": map[string]any{"content-available": 1}})
}

func TestAPNsOptionalFieldsAndOverrides(t *testing.T) {
	apns, _, _ := newTestAPNs(t, 200, "")
	before := time.Now().Unix()
	headers, payload := apns.buildRequest(Message{
		Body: "b", Image: "https://img", Priority: PriorityNormal, TTL: time.Hour, CollapseKey: "k",
		Overrides: Overrides{APNs: APNsOverrides{
			Headers: map[string]string{"apns-priority": "1"},
			Payload: map[string]any{"extra": true},
		}},
	})
	eq(t, headers["apns-priority"], "1", "header override")
	eq(t, headers["apns-collapse-id"], "k", "apns-collapse-id")
	exp, _ := strconv.ParseInt(headers["apns-expiration"], 10, 64)
	if exp < before+3600 || exp > time.Now().Unix()+3600 {
		t.Errorf("apns-expiration = %d", exp)
	}
	assertJSON(t, payload, map[string]any{
		"aps":         map[string]any{"alert": map[string]any{"body": "b"}, "mutable-content": 1},
		"wasla_image": "https://img",
		"extra":       true,
	})
	headers, _ = apns.buildRequest(Message{Title: "x", Priority: PriorityNormal})
	eq(t, headers["apns-priority"], "5", "normal priority")
}

func TestAPNsDeviceEnvPicksSandboxHost(t *testing.T) {
	apns, fake, _ := newTestAPNs(t, 200, "")
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "a", Env: "sandbox"}, Message{Title: "x"})
	eq(t, fake.calls[0].Host, "https://api.sandbox.push.apple.com", "host")

	apns.Sandbox = true
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "a"}, Message{Title: "x"})
	eq(t, fake.calls[1].Host, "https://api.sandbox.push.apple.com", "default sandbox")
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "a", Env: "production"}, Message{Title: "x"})
	eq(t, fake.calls[2].Host, "https://api.push.apple.com", "explicit production")
}

func TestAPNs410UnregisteredMarksTokenInvalid(t *testing.T) {
	apns, _, _ := newTestAPNs(t, 410, `{"reason":"Unregistered","timestamp":1}`)
	r := apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "dead"}, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Error, "Unregistered", "Error")
	eq(t, r.Status, 410, "Status")
	eq(t, r.ID, "apns-1", "ID")
	eq(t, r.InvalidToken, true, "InvalidToken")
}

func TestAPNsBadDeviceTokenIsReportedButNotDead(t *testing.T) {
	apns, _, _ := newTestAPNs(t, 400, `{"reason":"BadDeviceToken"}`)
	r := apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "BadDeviceToken", "Error")
	eq(t, r.InvalidToken, false, "InvalidToken")
	if !strings.Contains(r.Detail, "sandbox") {
		t.Errorf("Detail = %q", r.Detail)
	}
}

func TestAPNsExpiredProviderTokenForcesNewJWT(t *testing.T) {
	apns, fake, _ := newTestAPNs(t, 403, `{"reason":"ExpiredProviderToken"}`)
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "t"}, Message{Title: "x"})
	if apns.jwt != "" {
		t.Error("JWT not dropped")
	}
	apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "t"}, Message{Title: "x"})
	eq(t, len(fake.calls), 2, "calls")
}

func TestAPNsNetworkError(t *testing.T) {
	pemBytes, _ := ecPEM(t)
	apns := NewAPNs(pemBytes, "ABC123DEFG", "TEAM123456", "com.todi.demo")
	srv := httptest.NewServer(http.NotFoundHandler())
	srv.Close() // nothing listens any more
	apns.ProductionHost = srv.URL
	r := apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "t"}, Message{Title: "x"})
	eq(t, r.Error, "NETWORK_ERROR", "Error")
	eq(t, r.OK, false, "OK")
}

func TestAPNsConfig(t *testing.T) {
	pemBytes, _ := ecPEM(t)
	path := filepath.Join(t.TempDir(), "AuthKey.p8")
	if err := os.WriteFile(path, pemBytes, 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := APNsFromFile(path, "ABC123DEFG", "TEAM123456", "com.todi.demo"); err != nil {
		t.Fatal(err)
	}
	if _, err := New(Config{APNs: NewAPNs(pemBytes, "", "TEAM123456", "com.todi.demo")}); err == nil {
		t.Error("missing key id accepted")
	}
	if _, err := New(Config{APNs: NewAPNs([]byte("not a key"), "K", "T", "B")}); err == nil {
		t.Error("bad key accepted")
	}
}
