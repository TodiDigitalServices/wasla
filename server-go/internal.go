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
	"net/http"
	"time"
)

// maxBody caps how much of a provider response is read.
const maxBody = 1 << 20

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

// post sends a POST request and returns the status, headers and body.
func post(ctx context.Context, client *http.Client, url string, headers map[string]string, body []byte) (int, http.Header, []byte, error) {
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

// oauthToken is a cached OAuth access token.
type oauthToken struct {
	value     string
	expiresAt int64
}

func (t *oauthToken) fresh() bool {
	return t != nil && t.expiresAt-60 > nowSeconds()
}

// fetchOAuthToken posts a form to an OAuth token endpoint.
func fetchOAuthToken(ctx context.Context, client *http.Client, url, form, label string) (*oauthToken, error) {
	status, _, body, err := post(ctx, client, url,
		map[string]string{"content-type": "application/x-www-form-urlencoded"}, []byte(form))
	if err != nil {
		return nil, err
	}
	if status != http.StatusOK {
		return nil, fmt.Errorf("wasla: %s OAuth failed (%d): %s", label, status, body)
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
