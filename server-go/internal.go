package wasla

import (
	"bytes"
	"context"
	"crypto"
	"crypto/ecdsa"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math"
	"net"
	"net/http"
	"strconv"
	"strings"
	"time"
)

// maxBody caps how much of a provider response is read.
const maxBody = 1 << 20

// defaultTimeout is how long one request to a push service may take.
const defaultTimeout = 10 * time.Second

// requestTimeout turns a Timeout setting into the limit to apply: zero means
// the default, negative means no limit (returned as zero).
func requestTimeout(d time.Duration) time.Duration {
	if d == 0 {
		return defaultTimeout
	}
	if d < 0 {
		return 0
	}
	return d
}

// marshal encodes JSON the way the other Wasla SDKs do: Unicode and
// <, >, & are kept as-is instead of being \u-escaped.
func marshal(v any) ([]byte, error) {
	var buf bytes.Buffer
	enc := json.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		return nil, err
	}
	return bytes.TrimSuffix(buf.Bytes(), []byte("\n")), nil
}

func nowSeconds() int64 { return time.Now().Unix() }

func ttlSeconds(d time.Duration) int64 { return int64(d / time.Second) }

func b64url(b []byte) string { return base64.RawURLEncoding.EncodeToString(b) }

// signJWT signs a compact JWT with RS256 (Google) or ES256 (Apple, raw r||s signature).
func signJWT(header, payload any, key crypto.Signer) (string, error) {
	h, err := marshal(header)
	if err != nil {
		return "", err
	}
	p, err := marshal(payload)
	if err != nil {
		return "", err
	}
	input := b64url(h) + "." + b64url(p)
	digest := sha256.Sum256([]byte(input))
	var sig []byte
	switch k := key.(type) {
	case *rsa.PrivateKey:
		sig, err = rsa.SignPKCS1v15(rand.Reader, k, crypto.SHA256, digest[:])
		if err != nil {
			return "", err
		}
	case *ecdsa.PrivateKey:
		r, s, err := ecdsa.Sign(rand.Reader, k, digest[:])
		if err != nil {
			return "", err
		}
		size := (k.Curve.Params().BitSize + 7) / 8
		sig = make([]byte, 2*size)
		r.FillBytes(sig[:size])
		s.FillBytes(sig[size:])
	default:
		return "", fmt.Errorf("wasla: unsupported JWT key type %T", key)
	}
	return input + "." + b64url(sig), nil
}

// parsePrivateKey reads a PEM private key: PKCS#8 ("PRIVATE KEY", as in .p8
// files and Google service accounts), PKCS#1 RSA or SEC 1 EC.
func parsePrivateKey(pemBytes []byte) (crypto.Signer, error) {
	block, _ := pem.Decode(pemBytes)
	if block == nil {
		return nil, errors.New("no PEM block found")
	}
	if k, err := x509.ParsePKCS8PrivateKey(block.Bytes); err == nil {
		if s, ok := k.(crypto.Signer); ok {
			return s, nil
		}
		return nil, fmt.Errorf("unsupported key type %T", k)
	}
	if k, err := x509.ParsePKCS1PrivateKey(block.Bytes); err == nil {
		return k, nil
	}
	if k, err := x509.ParseECPrivateKey(block.Bytes); err == nil {
		return k, nil
	}
	return nil, errors.New("cannot parse private key")
}

// post sends a POST request and returns the status, headers and body. The
// timeout covers the whole request, including reading the body; zero means no
// limit. The caller's ctx still applies.
func post(ctx context.Context, client *http.Client, timeout time.Duration, url string, headers map[string]string, body []byte) (int, http.Header, []byte, error) {
	if timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, timeout)
		defer cancel()
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, url, bytes.NewReader(body))
	if err != nil {
		return 0, nil, nil, err
	}
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	res, err := client.Do(req)
	if err != nil {
		return 0, nil, nil, err
	}
	defer res.Body.Close()
	data, err := io.ReadAll(io.LimitReader(res.Body, maxBody))
	if err != nil {
		return res.StatusCode, res.Header, data, err
	}
	return res.StatusCode, res.Header, data, nil
}

// retryableStatus reports HTTP statuses where the same request can succeed later.
func retryableStatus(status int) bool {
	switch status {
	case http.StatusTooManyRequests, http.StatusInternalServerError, http.StatusBadGateway,
		http.StatusServiceUnavailable, http.StatusGatewayTimeout:
		return true
	}
	return false
}

// parseRetryAfter reads a Retry-After header: a number of seconds or an HTTP
// date. It returns zero when the header is missing or cannot be parsed.
func parseRetryAfter(value string) time.Duration {
	value = strings.TrimSpace(value)
	if value == "" {
		return 0
	}
	if seconds, err := strconv.ParseFloat(value, 64); err == nil {
		if math.IsNaN(seconds) || seconds <= 0 {
			return 0
		}
		if seconds > maxRetryAfter.Seconds() {
			return maxRetryAfter
		}
		return time.Duration(seconds * float64(time.Second))
	}
	date, err := http.ParseTime(value)
	if err != nil {
		return 0
	}
	if wait := time.Until(date); wait > 0 {
		return min(wait, maxRetryAfter)
	}
	return 0
}

// maxRetryAfter caps a parsed Retry-After so a huge value cannot overflow.
const maxRetryAfter = 365 * 24 * time.Hour

// isTimeout reports whether a request failed because it ran out of time.
func isTimeout(err error) bool {
	if errors.Is(err, context.DeadlineExceeded) {
		return true
	}
	var ne net.Error
	return errors.As(err, &ne) && ne.Timeout()
}

// networkFailure fills in the result for a request that got no response.
// Always worth retrying.
func networkFailure(base Result, err error) Result {
	base.Error = "NETWORK_ERROR"
	if isTimeout(err) {
		base.Error = "TIMEOUT"
	}
	base.Detail, base.Retryable = err.Error(), true
	return base
}

// oauthError is an OAuth token request that the provider answered with an error status.
type oauthError struct {
	label      string
	status     int
	body       []byte
	retryAfter time.Duration
}

func (e *oauthError) Error() string {
	return fmt.Sprintf("wasla: %s OAuth failed (%d): %s", e.label, e.status, e.body)
}

// authFailure fills in the result for a failed OAuth token request. Network
// failures and 429/5xx are retryable; any other answer from the provider is not.
func authFailure(base Result, err error) Result {
	base.Error, base.Detail, base.Retryable = "AUTH_FAILED", err.Error(), true
	var oauth *oauthError
	if errors.As(err, &oauth) {
		base.Retryable, base.RetryAfter = retryableStatus(oauth.status), oauth.retryAfter
	}
	return base
}

// oauthToken is a cached OAuth access token.
type oauthToken struct {
	value     string
	expiresAt int64
}

func (t *oauthToken) fresh() bool {
	return t != nil && t.expiresAt-60 > nowSeconds()
}

// fetchOAuthToken posts a form to an OAuth token endpoint.
func fetchOAuthToken(ctx context.Context, client *http.Client, timeout time.Duration, url, form, label string) (*oauthToken, error) {
	status, header, body, err := post(ctx, client, timeout, url,
		map[string]string{"content-type": "application/x-www-form-urlencoded"}, []byte(form))
	if err != nil {
		return nil, err
	}
	if status != http.StatusOK {
		return nil, &oauthError{label: label, status: status, body: body, retryAfter: parseRetryAfter(header.Get("Retry-After"))}
	}
	var tok struct {
		AccessToken string `json:"access_token"`
		ExpiresIn   int64  `json:"expires_in"`
	}
	if err := json.Unmarshal(body, &tok); err != nil {
		return nil, fmt.Errorf("wasla: %s OAuth returned invalid JSON: %w", label, err)
	}
	return &oauthToken{value: tok.AccessToken, expiresAt: nowSeconds() + tok.ExpiresIn}, nil
}

// merge copies extra over base (a shallow merge, like JavaScript's spread).
func merge(base, extra map[string]any) map[string]any {
	for k, v := range extra {
		base[k] = v
	}
	return base
}
