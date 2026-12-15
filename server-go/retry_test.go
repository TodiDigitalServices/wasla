package wasla

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// scripted is a provider that answers with the queued results in order,
// repeating the last one.
type scripted struct {
	results  []Result
	attempts atomic.Int32
	// onSend, when set, runs at the start of every attempt.
	onSend func(attempt int)
}

func (s *scripted) Name() ProviderName { return ProviderFCM }

func (s *scripted) Send(_ context.Context, d Device, _ Message) Result {
	n := int(s.attempts.Add(1))
	if s.onSend != nil {
		s.onSend(n)
	}
	r := s.results[min(n, len(s.results))-1]
	r.Provider, r.Token = ProviderFCM, d.Token
	return r
}

func newScripted(t *testing.T, cfg Config, results ...Result) (*Wasla, *scripted) {
	t.Helper()
	s := &scripted{results: results}
	cfg.Providers = []PushProvider{s}
	w, err := New(cfg)
	if err != nil {
		t.Fatal(err)
	}
	return w, s
}

var (
	unavailable = Result{Error: "UNAVAILABLE", Retryable: true}
	fcmDevice   = Device{Provider: ProviderFCM, Token: "t"}
)

// roundTrip turns a function into an http.Client.
type roundTrip func(*http.Request) (*http.Response, error)

func (f roundTrip) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

func httpReply(req *http.Request, status int, body string, headers ...string) *http.Response {
	h := http.Header{}
	for i := 0; i+1 < len(headers); i += 2 {
		h.Set(headers[i], headers[i+1])
	}
	return &http.Response{StatusCode: status, Header: h, Body: io.NopCloser(strings.NewReader(body)), Request: req}
}

// retryAccount is one service account shared by the tests in this file:
// generating an RSA key for every provider would make them slow.
var retryAccount = sync.OnceValue(func() ServiceAccount {
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		panic(err)
	}
	der, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		panic(err)
	}
	return ServiceAccount{
		ProjectID:   "demo-project",
		ClientEmail: "svc@demo-project.iam.gserviceaccount.com",
		PrivateKey:  string(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: der})),
	}
})

// fcmWith returns an FCM provider that sends through client.
func fcmWith(client *http.Client) *FCMProvider {
	p := NewFCMFromServiceAccount(retryAccount())
	p.HTTPClient = client
	return p
}

// fcmFake returns an FCM provider answered by the queued replies.
func fcmFake(routes map[string][]reply) (*FCMProvider, *fakeTransport) {
	fake, client := newFake(routes)
	return fcmWith(client), fake
}

const oauthBody = `{"access_token":"token","expires_in":3600}`

// stalledServer answers OAuth token requests (paths ending in /token) and
// never answers anything else until the test ends. hits counts the requests
// that were left without an answer.
func stalledServer(t *testing.T) (srv *httptest.Server, hits *atomic.Int32) {
	t.Helper()
	hits = &atomic.Int32{}
	release := make(chan struct{})
	srv = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if strings.HasSuffix(r.URL.Path, "/token") {
			_, _ = w.Write([]byte(oauthBody))
			return
		}
		hits.Add(1)
		select {
		case <-release:
		case <-r.Context().Done():
		}
	}))
	t.Cleanup(func() {
		close(release)
		srv.Close()
	})
	return srv, hits
}

func TestRetryableFailureIsTriedAgainUntilItSucceeds(t *testing.T) {
	w, provider := newScripted(t, Config{RetryDelay: time.Millisecond}, unavailable, unavailable, Result{OK: true})
	r := w.Send(context.Background(), fcmDevice, Message{Title: "x"})
	eq(t, r.OK, true, "OK")
	eq(t, provider.attempts.Load(), 3, "attempts")
}

func TestGivesUpAfterRetriesAndKeepsTheRetryableFlag(t *testing.T) {
	w, provider := newScripted(t, Config{Retries: 1, RetryDelay: time.Millisecond}, unavailable)
	r := w.Send(context.Background(), fcmDevice, Message{Title: "x"})
	eq(t, r.OK, false, "OK")
	eq(t, r.Retryable, true, "Retryable")
	eq(t, provider.attempts.Load(), 2, "attempts")

	// The default is two extra attempts.
	w, provider = newScripted(t, Config{RetryDelay: time.Millisecond}, unavailable)
	w.Send(context.Background(), fcmDevice, Message{})
	eq(t, provider.attempts.Load(), 3, "default attempts")
}

func TestPermanentFailuresAndNegativeRetriesAreNotRetried(t *testing.T) {
	w, permanent := newScripted(t, Config{RetryDelay: time.Millisecond}, Result{Error: "INVALID_ARGUMENT"})
	w.Send(context.Background(), fcmDevice, Message{})
	eq(t, permanent.attempts.Load(), 1, "permanent attempts")

	w, off := newScripted(t, Config{Retries: -1}, unavailable)
	r := w.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.Retryable, true, "Retryable")
	eq(t, off.attempts.Load(), 1, "attempts with retries off")

	// A device with no provider, and a provider that panics, fail at once.
	r = w.Send(context.Background(), Device{Provider: ProviderHMS, Token: "t"}, Message{})
	eq(t, r.Error, "PROVIDER_NOT_CONFIGURED", "Error")
	eq(t, r.Retryable, false, "Retryable")

	w, panics := newScripted(t, Config{RetryDelay: time.Millisecond}, unavailable)
	panics.onSend = func(int) { panic("boom") }
	r = w.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.Error, "UNEXPECTED_ERROR", "Error")
	eq(t, panics.attempts.Load(), 1, "attempts of a panicking provider")
}

func TestWaitsForRetryAfterAndLeavesALongOneToTheCaller(t *testing.T) {
	// The base delay is far too long for this test, so finishing proves
	// that Retry-After replaced it.
	w, short := newScripted(t, Config{RetryDelay: 20 * time.Second},
		Result{Error: "QUOTA_EXCEEDED", Retryable: true, RetryAfter: 50 * time.Millisecond}, Result{OK: true})
	started := time.Now()
	r := w.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.OK, true, "OK")
	eq(t, short.attempts.Load(), 2, "attempts")
	if waited := time.Since(started); waited < 45*time.Millisecond {
		t.Errorf("slept %v, want the Retry-After time", waited)
	}

	w, long := newScripted(t, Config{RetryDelay: time.Millisecond},
		Result{Error: "QUOTA_EXCEEDED", Retryable: true, RetryAfter: time.Hour}, Result{OK: true})
	r = w.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.OK, false, "OK")
	eq(t, r.RetryAfter, time.Hour, "RetryAfter")
	eq(t, long.attempts.Load(), 1, "attempts")
}

func TestCancelledContextStopsRetries(t *testing.T) {
	// Cancelled while waiting for the next attempt: the last result comes back at once.
	ctx, cancel := context.WithCancel(context.Background())
	w, provider := newScripted(t, Config{RetryDelay: 20 * time.Second}, unavailable)
	provider.onSend = func(int) { time.AfterFunc(20*time.Millisecond, cancel) }
	started := time.Now()
	r := w.Send(ctx, fcmDevice, Message{})
	eq(t, r.Error, "UNAVAILABLE", "Error")
	eq(t, provider.attempts.Load(), 1, "attempts")
	if waited := time.Since(started); waited > 5*time.Second {
		t.Errorf("Send took %v after the context was cancelled", waited)
	}

	// Cancelled during the request: no second attempt.
	ctx, cancel = context.WithCancel(context.Background())
	var pushes atomic.Int32
	client := &http.Client{Transport: roundTrip(func(req *http.Request) (*http.Response, error) {
		if strings.Contains(req.URL.Host, "oauth2") {
			return httpReply(req, 200, oauthBody), nil
		}
		pushes.Add(1)
		cancel()
		<-req.Context().Done()
		return nil, req.Context().Err()
	})}
	w, err := New(Config{FCM: NewFCMFromServiceAccount(retryAccount()), HTTPClient: client, RetryDelay: time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	r = w.Send(ctx, fcmDevice, Message{})
	eq(t, r.Error, "NETWORK_ERROR", "Error")
	eq(t, pushes.Load(), 1, "pushes")
}

func TestCallerDeadlineStillApplies(t *testing.T) {
	srv, hits := stalledServer(t)
	account := retryAccount()
	account.TokenURI = srv.URL + "/token"
	fcm := NewFCMFromServiceAccount(account)
	fcm.BaseURL = srv.URL
	w, err := New(Config{FCM: fcm, RetryDelay: time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	started := time.Now()
	r := w.Send(ctx, fcmDevice, Message{})
	eq(t, r.Error, "TIMEOUT", "Error")
	eq(t, hits.Load(), 1, "pushes")
	if waited := time.Since(started); waited > 5*time.Second {
		t.Errorf("Send took %v, the caller's deadline was ignored", waited)
	}
}

func TestFCMRetryableClassification(t *testing.T) {
	client := &http.Client{Transport: roundTrip(func(req *http.Request) (*http.Response, error) {
		if strings.Contains(req.URL.Host, "oauth2") {
			return httpReply(req, 200, oauthBody), nil
		}
		return httpReply(req, 503, `{"error":{"status":"UNAVAILABLE","message":"try later"}}`, "Retry-After", "7"), nil
	})}
	fcm := fcmWith(client)
	busy := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, busy.Error, "UNAVAILABLE", "Error")
	eq(t, busy.Retryable, true, "Retryable")
	eq(t, busy.RetryAfter, 7*time.Second, "RetryAfter")

	fcm, _ = fcmFake(map[string][]reply{
		"oauth2.googleapis.com": {oauthOK("token")},
		"fcm.googleapis.com":    {{400, map[string]any{"error": map[string]any{"status": "INVALID_ARGUMENT", "message": "bad"}}}},
	})
	bad := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, bad.Error, "INVALID_ARGUMENT", "Error")
	eq(t, bad.Retryable, false, "Retryable")

	// 401: the access token is dropped, so retrying signs in again and succeeds.
	unauthorized := func() (*FCMProvider, *fakeTransport) {
		return fcmFake(map[string][]reply{
			"oauth2.googleapis.com": {oauthOK("old"), oauthOK("new")},
			"fcm.googleapis.com": {
				{401, map[string]any{"error": map[string]any{"status": "UNAUTHENTICATED"}}},
				{200, map[string]any{"name": "projects/demo-project/messages/1"}},
			},
		})
	}
	fcm, _ = unauthorized()
	eq(t, fcm.Send(context.Background(), fcmDevice, Message{}).Retryable, true, "401 Retryable")
	fcm, fake := unauthorized()
	w, err := New(Config{FCM: fcm, RetryDelay: time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	r := w.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.OK, true, "OK after 401")
	eq(t, len(fake.matching("oauth2")), 2, "OAuth requests")
	eq(t, fake.matching("fcm.googleapis.com")[1].Headers.Get("authorization"), "Bearer new", "authorization")
}

func TestFCMRequestWithNoAnswerFailsWithTimeout(t *testing.T) {
	srv, hits := stalledServer(t)
	account := retryAccount()
	account.TokenURI = srv.URL + "/token"
	fcm := NewFCMFromServiceAccount(account)
	fcm.BaseURL, fcm.Timeout = srv.URL, 30*time.Millisecond
	r := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, r.Error, "TIMEOUT", "Error")
	eq(t, r.Retryable, true, "Retryable")
	eq(t, r.Status, 0, "Status")
	eq(t, hits.Load(), 1, "pushes")
}

func TestFCMNetworkErrorAndOAuthFailures(t *testing.T) {
	down := &http.Client{Transport: roundTrip(func(req *http.Request) (*http.Response, error) {
		if strings.Contains(req.URL.Host, "oauth2") {
			return httpReply(req, 200, oauthBody), nil
		}
		return nil, errors.New("connection reset by peer")
	})}
	fcm := fcmWith(down)
	network := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, network.Error, "NETWORK_ERROR", "Error")
	eq(t, network.Retryable, true, "Retryable")

	outage := &http.Client{Transport: roundTrip(func(req *http.Request) (*http.Response, error) {
		return httpReply(req, 503, "down", "Retry-After", "3"), nil
	})}
	fcm = fcmWith(outage)
	auth := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, auth.Error, "AUTH_FAILED", "Error")
	eq(t, auth.Retryable, true, "Retryable")
	eq(t, auth.RetryAfter, 3*time.Second, "RetryAfter")

	fcm, _ = fcmFake(map[string][]reply{"oauth2.googleapis.com": {{400, map[string]any{"error": "invalid_grant"}}}})
	denied := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, denied.Error, "AUTH_FAILED", "Error")
	eq(t, denied.Retryable, false, "Retryable")

	// An OAuth server that never answers: still AUTH_FAILED, and worth retrying.
	srv, _ := stalledServer(t)
	account := retryAccount()
	account.TokenURI = srv.URL + "/stalled"
	fcm = NewFCMFromServiceAccount(account)
	fcm.Timeout = 30 * time.Millisecond
	stalled := fcm.Send(context.Background(), fcmDevice, Message{})
	eq(t, stalled.Error, "AUTH_FAILED", "Error")
	eq(t, stalled.Retryable, true, "Retryable")
}

func TestHMSRetryableClassification(t *testing.T) {
	device := Device{Provider: ProviderHMS, Token: "t"}
	send := func(push reply) Result {
		hms, _ := newTestHMS(map[string][]reply{
			"oauth-login.cloud.huawei.com": {oauthOK("token")},
			"push-api.cloud.huawei.com":    {push},
		})
		return hms.Send(context.Background(), device, Message{Title: "x"})
	}
	eq(t, send(reply{503, "busy"}).Retryable, true, "503 Retryable")
	eq(t, send(reply{200, map[string]any{"code": "81000001", "msg": "System inner error"}}).Retryable, true, "81000001 Retryable")
	dead := send(reply{200, map[string]any{"code": "80300007", "msg": "illegal token"}})
	eq(t, dead.Retryable, false, "bad token Retryable")
	eq(t, dead.InvalidToken, true, "InvalidToken")

	srv, _ := stalledServer(t)
	hms := NewHMS("123456", "secret")
	hms.TokenURL, hms.APIBase, hms.Timeout = srv.URL+"/token", srv.URL, 30*time.Millisecond
	r := hms.Send(context.Background(), device, Message{})
	eq(t, r.Error, "TIMEOUT", "Error")
	eq(t, r.Retryable, true, "Retryable")

	hms = NewHMS("123456", "secret")
	hms.TokenURL, hms.Timeout = srv.URL+"/stalled", 30*time.Millisecond
	r = hms.Send(context.Background(), device, Message{})
	eq(t, r.Error, "AUTH_FAILED", "Error")
	eq(t, r.Retryable, true, "Retryable")

	hms, _ = newTestHMS(map[string][]reply{"oauth-login.cloud.huawei.com": {{400, "bad client"}}})
	r = hms.Send(context.Background(), device, Message{})
	eq(t, r.Error, "AUTH_FAILED", "Error")
	eq(t, r.Retryable, false, "Retryable")
}

func TestAPNsRetryableClassification(t *testing.T) {
	pemBytes, _ := ecPEM(t)
	send := func(status int, reason string, headers http.Header) Result {
		apns := NewAPNs(pemBytes, "ABC123DEFG", "TEAM123456", "com.todi.demo")
		apns.HTTPClient = &http.Client{Transport: &apnsTransport{status: status, body: `{"reason":"` + reason + `"}`, headers: headers}}
		return apns.Send(context.Background(), Device{Provider: ProviderAPNs, Token: "t"}, Message{Title: "x"})
	}
	busy := send(429, "TooManyRequests", http.Header{"Retry-After": {"5"}})
	eq(t, busy.Retryable, true, "429 Retryable")
	eq(t, busy.RetryAfter, 5*time.Second, "RetryAfter")
	eq(t, send(503, "ServiceUnavailable", nil).Retryable, true, "503 Retryable")
	eq(t, send(403, "ExpiredProviderToken", nil).Retryable, true, "ExpiredProviderToken Retryable")
	eq(t, send(400, "BadDeviceToken", nil).Retryable, false, "BadDeviceToken Retryable")
	eq(t, send(410, "Unregistered", nil).Retryable, false, "Unregistered Retryable")
}

func TestAPNsStalledConnectionTimesOutThenANewOneIsOpened(t *testing.T) {
	var stall atomic.Bool
	stall.Store(true)
	release := make(chan struct{})
	var mu sync.Mutex
	conns := map[string]bool{}
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		conns[r.RemoteAddr] = true
		mu.Unlock()
		if stall.Load() {
			select { // never answer
			case <-release:
			case <-r.Context().Done():
			}
			return
		}
		w.Header().Set("apns-id", "id-ok")
	}))
	srv.EnableHTTP2 = true
	srv.StartTLS()
	defer srv.Close()
	defer close(release)

	pemBytes, _ := ecPEM(t)
	apns := NewAPNs(pemBytes, "ABC123DEFG", "TEAM123456", "com.todi.demo")
	apns.ProductionHost, apns.Timeout = srv.URL, 100*time.Millisecond
	// Like the provider's own client, but trusting the test server's certificate.
	transport := srv.Client().Transport.(*http.Transport).Clone()
	transport.ForceAttemptHTTP2 = true
	apns.ownClient = &http.Client{Transport: transport}
	defer apns.closeIdle()
	device := Device{Provider: ProviderAPNs, Token: "t"}

	first := apns.Send(context.Background(), device, Message{Title: "Hi"})
	eq(t, first.Error, "TIMEOUT", "first.Error")
	eq(t, first.Retryable, true, "first.Retryable")

	stall.Store(false)
	second := apns.Send(context.Background(), device, Message{Title: "Hi"})
	eq(t, second.OK, true, "second.OK")
	mu.Lock()
	eq(t, len(conns), 2, "connections: the stalled one was dropped")
	mu.Unlock()
}

func TestWaslaPassesItsTimeoutToTheProvidersAndRetriesATimeout(t *testing.T) {
	var pushes atomic.Int32
	client := &http.Client{Transport: roundTrip(func(req *http.Request) (*http.Response, error) {
		if strings.Contains(req.URL.Host, "oauth2") {
			return httpReply(req, 200, oauthBody), nil
		}
		if pushes.Add(1) == 1 {
			<-req.Context().Done() // never answer
			return nil, req.Context().Err()
		}
		return httpReply(req, 200, `{"name":"projects/demo-project/messages/1"}`), nil
	})}
	fcm := NewFCMFromServiceAccount(retryAccount())
	w, err := New(Config{FCM: fcm, HTTPClient: client, Timeout: 30 * time.Millisecond, RetryDelay: time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	r := w.Send(context.Background(), fcmDevice, Message{Title: "x"})
	eq(t, r.OK, true, "OK")
	eq(t, pushes.Load(), 2, "pushes")

	// A provider's own Timeout wins over Config.Timeout.
	hms := NewHMS("123456", "secret")
	hms.Timeout = time.Minute
	if _, err := New(Config{HMS: hms, Timeout: time.Second}); err != nil {
		t.Fatal(err)
	}
	eq(t, hms.Timeout, time.Minute, "provider Timeout")
}

func TestTimeoutSettings(t *testing.T) {
	eq(t, requestTimeout(0), 10*time.Second, "default")
	eq(t, requestTimeout(-1), 0, "negative means no limit")
	eq(t, requestTimeout(3*time.Second), 3*time.Second, "explicit")

	// A dial that times out below net/http is a timeout too.
	var dial net.Error = &net.DNSError{IsTimeout: true}
	eq(t, isTimeout(dial), true, "net timeout")
	eq(t, isTimeout(errors.New("connection refused")), false, "other error")
}

func TestParseRetryAfter(t *testing.T) {
	eq(t, parseRetryAfter(""), 0, "missing")
	eq(t, parseRetryAfter("7"), 7*time.Second, "seconds")
	eq(t, parseRetryAfter(" 1.5 "), 1500*time.Millisecond, "fraction")
	eq(t, parseRetryAfter("-3"), 0, "negative")
	eq(t, parseRetryAfter("soon"), 0, "garbage")
	eq(t, parseRetryAfter("1e300"), maxRetryAfter, "huge")
	eq(t, parseRetryAfter(time.Now().Add(-time.Hour).UTC().Format(http.TimeFormat)), 0, "date in the past")
	wait := parseRetryAfter(time.Now().Add(90 * time.Second).UTC().Format(http.TimeFormat))
	if wait < 80*time.Second || wait > 91*time.Second {
		t.Errorf("HTTP date: got %v, want about 90s", wait)
	}
}

func TestResultJSONRetryFields(t *testing.T) {
	r := Result{Provider: ProviderFCM, Token: "t", Status: 503, Error: "UNAVAILABLE", Retryable: true, RetryAfter: 7 * time.Second}
	assertJSON(t, r, map[string]any{
		"provider": "fcm", "token": "t", "ok": false, "status": 503, "error": "UNAVAILABLE",
		"invalidToken": false, "retryable": true, "retryAfter": 7,
	})
	data, err := json.Marshal(r)
	if err != nil {
		t.Fatal(err)
	}
	var back Result
	if err := json.Unmarshal(data, &back); err != nil {
		t.Fatal(err)
	}
	eq(t, back, r, "round trip")
}
