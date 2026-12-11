package wasla

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

func TestAPNsRealHTTP2RoundTrip(t *testing.T) {
	type seen struct{ proto, path, topic, body string }
	var mu sync.Mutex
	var requests []seen
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		mu.Lock()
		requests = append(requests, seen{r.Proto, r.URL.Path, r.Header.Get("apns-topic"), string(body)})
		mu.Unlock()
		if strings.HasSuffix(r.URL.Path, "/dead") {
			w.Header().Set("apns-id", "id-dead")
			w.WriteHeader(http.StatusGone)
			_, _ = w.Write([]byte(`{"reason":"Unregistered"}`))
			return
		}
		w.Header().Set("apns-id", "id-ok")
	}))
	srv.EnableHTTP2 = true
	srv.StartTLS()
	defer srv.Close()

	pemBytes, _ := ecPEM(t)
	apns := NewAPNs(pemBytes, "ABC123DEFG", "TEAM123456", "com.todi.demo")
	apns.ProductionHost, apns.SandboxHost = srv.URL, srv.URL
	w, err := New(Config{APNs: apns, HTTPClient: srv.Client()})
	if err != nil {
		t.Fatal(err)
	}
	defer w.Close()

	results := w.SendMany(context.Background(), []Device{
		{Provider: ProviderAPNs, Token: "live"},
		{Provider: ProviderAPNs, Token: "dead", Env: EnvSandbox},
	}, Message{Title: "مرحبا"})

	ok, dead := results[0], results[1]
	eq(t, ok.OK, true, "ok.OK")
	eq(t, ok.ID, "id-ok", "ok.ID")
	eq(t, dead.OK, false, "dead.OK")
	eq(t, dead.ID, "id-dead", "dead.ID")
	eq(t, dead.InvalidToken, true, "dead.InvalidToken")
	eq(t, len(requests), 2, "requests")
	for _, r := range requests {
		eq(t, r.proto, "HTTP/2.0", "protocol")
		eq(t, r.topic, "com.todi.demo", "apns-topic")
		if !strings.Contains(r.body, "مرحبا") {
			t.Errorf("Unicode escaped in body %s", r.body)
		}
	}
}
