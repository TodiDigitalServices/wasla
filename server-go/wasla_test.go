package wasla

import (
	"context"
	"errors"
	"net/http"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

type stubProvider struct {
	name  ProviderName
	dead  map[string]bool
	panic any
	delay time.Duration

	mu       sync.Mutex
	sent     []string
	inFlight atomic.Int32
	maxSeen  atomic.Int32
}

func stub(name ProviderName, dead ...string) *stubProvider {
	s := &stubProvider{name: name, dead: map[string]bool{}}
	for _, d := range dead {
		s.dead[d] = true
	}
	return s
}

func (s *stubProvider) Name() ProviderName { return s.name }

func (s *stubProvider) Send(_ context.Context, d Device, _ Message) Result {
	if s.panic != nil {
		panic(s.panic)
	}
	n := s.inFlight.Add(1)
	defer s.inFlight.Add(-1)
	for {
		m := s.maxSeen.Load()
		if n <= m || s.maxSeen.CompareAndSwap(m, n) {
			break
		}
	}
	time.Sleep(s.delay)
	s.mu.Lock()
	s.sent = append(s.sent, d.Token)
	s.mu.Unlock()
	isDead := s.dead[d.Token]
	return Result{OK: !isDead, Provider: s.name, Token: d.Token, InvalidToken: isDead}
}

func TestRoutesEachDeviceToItsProvider(t *testing.T) {
	fcm, hms, apns := stub(ProviderFCM), stub(ProviderHMS), stub(ProviderAPNs)
	w, err := New(Config{Providers: []PushProvider{fcm, hms, apns}})
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	w.Send(ctx, Device{Provider: "fcm", Token: "f"}, Message{Title: "x"})
	w.Send(ctx, Device{Provider: "hms", Token: "h"}, Message{Title: "x"})
	w.Send(ctx, Device{Provider: "apns", Token: "a"}, Message{Title: "x"})
	assertJSON(t, [][]string{fcm.sent, hms.sent, apns.sent}, [][]string{{"f"}, {"h"}, {"a"}})
	assertJSON(t, w.Configured(), []string{"fcm", "hms", "apns"})
}

func TestMissingProviderReturnsAnErrorResult(t *testing.T) {
	w, _ := New(Config{Providers: []PushProvider{stub(ProviderFCM)}})
	r := w.Send(context.Background(), Device{Provider: ProviderHMS, Token: "h"}, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Error, "PROVIDER_NOT_CONFIGURED", "Error")
	eq(t, r.Token, "h", "Token")
	eq(t, r.Provider, ProviderHMS, "Provider")
}

func TestPanickingProviderDoesNotEscapeSend(t *testing.T) {
	p := stub(ProviderFCM)
	p.panic = errors.New("boom")
	w, _ := New(Config{Providers: []PushProvider{p}})
	r := w.Send(context.Background(), Device{Provider: ProviderFCM, Token: "f"}, Message{Title: "x"})
	eq(t, r.Error, "UNEXPECTED_ERROR", "Error")
	eq(t, r.Detail, "boom", "Detail")
}

func TestSendManyKeepsOrderMixesProvidersAndCollectsDeadTokens(t *testing.T) {
	fcm := stub(ProviderFCM, "f2")
	fcm.delay = 5 * time.Millisecond
	w, _ := New(Config{Providers: []PushProvider{fcm, stub(ProviderHMS), stub(ProviderAPNs, "a1")}, Concurrency: 2})
	devices := []Device{
		{Provider: ProviderFCM, Token: "f1"},
		{Provider: ProviderAPNs, Token: "a1"},
		{Provider: ProviderHMS, Token: "h1"},
		{Provider: ProviderFCM, Token: "f2"},
	}
	results := w.SendMany(context.Background(), devices, Message{Title: "x"})
	var tokens []string
	for _, r := range results {
		tokens = append(tokens, r.Token)
	}
	assertJSON(t, tokens, []string{"f1", "a1", "h1", "f2"})
	assertJSON(t, InvalidTokens(results), []string{"a1", "f2"})
	assertJSON(t, w.SendMany(context.Background(), nil, Message{}), []Result{})
}

func TestSendManyRespectsConcurrency(t *testing.T) {
	p := stub(ProviderFCM)
	p.delay = 10 * time.Millisecond
	w, _ := New(Config{Providers: []PushProvider{p}, Concurrency: 3})
	devices := make([]Device, 12)
	for i := range devices {
		devices[i] = Device{Provider: ProviderFCM, Token: string(rune('a' + i))}
	}
	w.SendMany(context.Background(), devices, Message{})
	if got := p.maxSeen.Load(); got > 3 || got < 2 {
		t.Errorf("max concurrent sends = %d, want 2..3", got)
	}
}

func TestNeedsAtLeastOneProvider(t *testing.T) {
	_, err := New(Config{})
	if err == nil || !strings.Contains(err.Error(), "at least one") {
		t.Errorf("err = %v", err)
	}
}

func TestConfigHTTPClientReachesBuiltInProviders(t *testing.T) {
	fake, client := newFake(map[string][]reply{
		"oauth-login.cloud.huawei.com": {{200, map[string]any{"access_token": "tok", "expires_in": 3600}}},
		"push-api.cloud.huawei.com":    {{200, map[string]any{"code": "80000000", "requestId": "r"}}},
	})
	w, err := New(Config{HMS: NewHMS("1", "s"), HTTPClient: client})
	if err != nil {
		t.Fatal(err)
	}
	r := w.Send(context.Background(), Device{Provider: ProviderHMS, Token: "t"}, Message{Title: "x"})
	eq(t, r.OK, true, "OK")
	eq(t, len(fake.calls), 2, "calls through injected client")

	own := &http.Client{}
	hms := NewHMS("1", "s")
	hms.HTTPClient = own
	if _, err := New(Config{HMS: hms, HTTPClient: client}); err != nil {
		t.Fatal(err)
	}
	if hms.HTTPClient != own {
		t.Error("Config.HTTPClient replaced the provider's own client")
	}
}

func TestResultJSONShape(t *testing.T) {
	assertJSON(t, Result{Provider: ProviderFCM, Token: "t", OK: true, ID: "m", Status: 200},
		map[string]any{"provider": "fcm", "token": "t", "ok": true, "id": "m", "status": 200, "invalidToken": false})
}
