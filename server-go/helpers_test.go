package wasla

import (
	"bytes"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"net/http"
	"strings"
	"sync"
	"testing"
)

type call struct {
	URL     string
	Method  string
	Headers http.Header
	Body    string
}

type reply struct {
	status int
	body   any
}

// fakeTransport answers each request whose URL contains a route key with the
// queued replies, in order; the last reply repeats.
type fakeTransport struct {
	mu     sync.Mutex
	routes map[string][]reply
	calls  []call
}

func newFake(routes map[string][]reply) (*fakeTransport, *http.Client) {
	f := &fakeTransport{routes: routes}
	return f, &http.Client{Transport: f}
}

func (f *fakeTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	body, _ := io.ReadAll(req.Body)
	f.mu.Lock()
	defer f.mu.Unlock()
	f.calls = append(f.calls, call{URL: req.URL.String(), Method: req.Method, Headers: req.Header.Clone(), Body: string(body)})
	for key, queue := range f.routes {
		if !strings.Contains(req.URL.String(), key) || len(queue) == 0 {
			continue
		}
		next := queue[0]
		if len(queue) > 1 {
			f.routes[key] = queue[1:]
		}
		text, ok := next.body.(string)
		if !ok {
			b, _ := json.Marshal(next.body)
			text = string(b)
		}
		return &http.Response{
			StatusCode: next.status,
			Header:     http.Header{"Content-Type": {"application/json"}},
			Body:       io.NopCloser(strings.NewReader(text)),
			Request:    req,
		}, nil
	}
	return nil, fmt.Errorf("unexpected request to %s", req.URL)
}

func (f *fakeTransport) matching(substr string) []call {
	f.mu.Lock()
	defer f.mu.Unlock()
	var out []call
	for _, c := range f.calls {
		if strings.Contains(c.URL, substr) {
			out = append(out, c)
		}
	}
	return out
}

func rsaPEM(t *testing.T) string {
	t.Helper()
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		t.Fatal(err)
	}
	der, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		t.Fatal(err)
	}
	return string(pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: der}))
}

func ecPEM(t *testing.T) ([]byte, *ecdsa.PublicKey) {
	t.Helper()
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	der, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		t.Fatal(err)
	}
	return pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: der}), &key.PublicKey
}

type decodedJWT struct {
	Header       map[string]any
	Payload      map[string]any
	SigningInput string
	Signature    []byte
}

func decodeJWT(t *testing.T, jwt string) decodedJWT {
	t.Helper()
	parts := strings.Split(jwt, ".")
	if len(parts) != 3 {
		t.Fatalf("not a JWT: %q", jwt)
	}
	var d decodedJWT
	for i, dst := range []*map[string]any{&d.Header, &d.Payload} {
		raw, err := base64.RawURLEncoding.DecodeString(parts[i])
		if err != nil {
			t.Fatal(err)
		}
		if err := json.Unmarshal(raw, dst); err != nil {
			t.Fatal(err)
		}
	}
	sig, err := base64.RawURLEncoding.DecodeString(parts[2])
	if err != nil {
		t.Fatal(err)
	}
	d.SigningInput, d.Signature = parts[0]+"."+parts[1], sig
	return d
}

// jsonOf decodes a JSON request body into a generic map.
func jsonOf(t *testing.T, body string) map[string]any {
	t.Helper()
	var m map[string]any
	dec := json.NewDecoder(bytes.NewReader([]byte(body)))
	if err := dec.Decode(&m); err != nil {
		t.Fatalf("invalid JSON %q: %v", body, err)
	}
	return m
}

// canon re-encodes a value so structurally equal JSON compares equal.
func canon(t *testing.T, v any) string {
	t.Helper()
	b, err := json.Marshal(v)
	if err != nil {
		t.Fatal(err)
	}
	var x any
	_ = json.Unmarshal(b, &x)
	b, _ = json.Marshal(x)
	return string(b)
}

func assertJSON(t *testing.T, got, want any) {
	t.Helper()
	if g, w := canon(t, got), canon(t, want); g != w {
		t.Errorf("JSON mismatch\n got: %s\nwant: %s", g, w)
	}
}

func eq[T comparable](t *testing.T, got, want T, what string) {
	t.Helper()
	if got != want {
		t.Errorf("%s: got %v, want %v", what, got, want)
	}
}
