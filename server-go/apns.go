package wasla

import (
	"context"
	"crypto"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"os"
	"strconv"
	"sync"
	"time"
)

const (
	apnsProductionHost = "https://api.push.apple.com"
	apnsSandboxHost    = "https://api.sandbox.push.apple.com"
	// Apple wants the provider token reused for 20-60 minutes; refresh at 50.
	apnsTokenLifetime = 50 * 60
)

// apnsInvalidReasons are reasons that mean the token is permanently dead.
var apnsInvalidReasons = map[string]bool{"Unregistered": true, "ExpiredToken": true}

// APNsProvider sends through Apple Push Notification service over HTTP/2 with
// token (.p8) authentication. Safe for concurrent use.
type APNsProvider struct {
	// HTTPClient sends the requests and must speak HTTP/2 (net/http does over
	// TLS). Nil uses Config.HTTPClient, else a dedicated pooled client.
	HTTPClient *http.Client
	// Sandbox makes the sandbox host the default for devices with no Env.
	Sandbox bool
	// ProductionHost and SandboxHost override the APNs hosts (tests, proxies).
	ProductionHost string
	SandboxHost    string
	// Timeout is how long one request may take. Zero uses Config.Timeout, else
	// 10 seconds; negative means no limit.
	Timeout time.Duration

	key      crypto.Signer
	keyID    string
	teamID   string
	bundleID string
	err      error

	mu        sync.Mutex
	jwt       string
	jwtIssued int64
	ownClient *http.Client
}

// NewAPNs creates an APNs provider from the contents of a .p8 key (PEM), its
// 10-character Key ID, your 10-character Team ID and the app's bundle id (sent
// as apns-topic). A key parse error is reported by wasla.New.
func NewAPNs(p8PEM []byte, keyID, teamID, bundleID string) *APNsProvider {
	t := http.DefaultTransport.(*http.Transport).Clone()
	t.ForceAttemptHTTP2 = true
	p := &APNsProvider{keyID: keyID, teamID: teamID, bundleID: bundleID, ownClient: &http.Client{Transport: t}}
	if len(p8PEM) == 0 || keyID == "" || teamID == "" || bundleID == "" {
		p.err = errors.New("wasla: APNs needs key, keyId, teamId and bundleId")
		return p
	}
	key, err := parsePrivateKey(p8PEM)
	if err != nil {
		p.err = fmt.Errorf("wasla: APNs key: %w", err)
		return p
	}
	p.key = key
	return p
}

// APNsFromFile reads a .p8 key file and creates an APNs provider.
func APNsFromFile(p8Path, keyID, teamID, bundleID string) (*APNsProvider, error) {
	data, err := os.ReadFile(p8Path)
	if err != nil {
		return nil, fmt.Errorf("wasla: reading APNs key: %w", err)
	}
	p := NewAPNs(data, keyID, teamID, bundleID)
	if p.err != nil {
		return nil, p.err
	}
	return p, nil
}

// Name returns "apns".
func (p *APNsProvider) Name() ProviderName { return ProviderAPNs }

func (p *APNsProvider) configError() error { return p.err }

func (p *APNsProvider) setDefaultClient(c *http.Client) {
	if p.HTTPClient == nil {
		p.HTTPClient = c
	}
}

func (p *APNsProvider) setDefaultTimeout(d time.Duration) {
	if p.Timeout == 0 {
		p.Timeout = d
	}
}

func (p *APNsProvider) client() *http.Client {
	if p.HTTPClient != nil {
		return p.HTTPClient
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.ownClient != nil {
		return p.ownClient
	}
	return http.DefaultClient
}

func (p *APNsProvider) closeIdle() {
	p.mu.Lock()
	own := p.ownClient
	p.mu.Unlock()
	if own != nil {
		own.CloseIdleConnections()
	}
}

// dropConnection runs after a request on used got no answer in time. That
// usually means the connection is dead (APNs never replies on a half-open
// socket), so the next request must open a new one. The provider's own client
// is replaced, unless another request already did that; a client supplied by
// the caller can only be asked to close its idle connections.
func (p *APNsProvider) dropConnection(used *http.Client) {
	p.mu.Lock()
	if used == p.ownClient {
		if t, ok := used.Transport.(*http.Transport); ok {
			p.ownClient = &http.Client{Transport: t.Clone()}
		}
	}
	p.mu.Unlock()
	used.CloseIdleConnections()
}

func (p *APNsProvider) providerToken() (string, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	now := nowSeconds()
	if p.jwt != "" && now-p.jwtIssued < apnsTokenLifetime {
		return p.jwt, nil
	}
	jwt, err := signJWT(
		struct {
			Alg string `json:"alg"`
			Kid string `json:"kid"`
		}{"ES256", p.keyID},
		struct {
			Iss string `json:"iss"`
			Iat int64  `json:"iat"`
		}{p.teamID, now},
		p.key,
	)
	if err != nil {
		return "", err
	}
	p.jwt, p.jwtIssued = jwt, now
	return jwt, nil
}

func (p *APNsProvider) buildRequest(msg Message) (map[string]string, map[string]any) {
	aps := map[string]any{}
	headers := map[string]string{"apns-topic": p.bundleID}
	if msg.Silent {
		aps["content-available"] = 1
		headers["apns-push-type"] = "background"
		headers["apns-priority"] = "5"
	} else {
		alert := map[string]string{}
		if msg.Title != "" {
			alert["title"] = msg.Title
		}
		if msg.Body != "" {
			alert["body"] = msg.Body
		}
		aps["alert"] = alert
		if msg.Sound != "" {
			aps["sound"] = msg.Sound
		}
		if msg.Image != "" {
			aps["mutable-content"] = 1
		}
		headers["apns-push-type"] = "alert"
		headers["apns-priority"] = "10"
		if msg.Priority == PriorityNormal {
			headers["apns-priority"] = "5"
		}
	}
	if msg.Badge != nil {
		aps["badge"] = *msg.Badge
	}
	if msg.TTL != 0 {
		headers["apns-expiration"] = strconv.FormatInt(nowSeconds()+ttlSeconds(msg.TTL), 10)
	}
	if msg.CollapseKey != "" {
		headers["apns-collapse-id"] = msg.CollapseKey
	}

	payload := map[string]any{}
	for k, v := range msg.Data {
		payload[k] = v
	}
	payload["aps"] = aps
	if msg.Image != "" {
		payload["wasla_image"] = msg.Image
	}
	for k, v := range msg.Overrides.APNs.Headers {
		headers[k] = v
	}
	return headers, merge(payload, msg.Overrides.APNs.Payload)
}

// Send delivers one message through APNs. Device.Env "sandbox" picks the sandbox host.
func (p *APNsProvider) Send(ctx context.Context, device Device, msg Message) Result {
	base := Result{Provider: ProviderAPNs, Token: device.Token}
	if p.err != nil {
		base.Error, base.Detail = "INVALID_CONFIG", p.err.Error()
		return base
	}
	env := device.Env
	if env == "" {
		env = EnvProduction
		if p.Sandbox {
			env = EnvSandbox
		}
	}
	host := p.ProductionHost
	if host == "" {
		host = apnsProductionHost
	}
	if env == EnvSandbox {
		host = p.SandboxHost
		if host == "" {
			host = apnsSandboxHost
		}
	}

	extra, payload := p.buildRequest(msg)
	body, err := marshal(payload)
	if err != nil {
		base.Error, base.Detail = "UNEXPECTED_ERROR", err.Error()
		return base
	}
	jwt, err := p.providerToken()
	if err != nil {
		base.Error, base.Detail = "UNEXPECTED_ERROR", err.Error()
		return base
	}
	headers := map[string]string{"authorization": "bearer " + jwt, "content-type": "application/json"}
	for k, v := range extra {
		headers[k] = v
	}
	client := p.client()
	status, resHeaders, text, err := post(ctx, client, requestTimeout(p.Timeout), host+"/3/device/"+device.Token, headers, body)
	if err != nil {
		// Only our own time limit says the connection is stalled: a caller
		// that gave up early says nothing about it.
		if isTimeout(err) && ctx.Err() == nil {
			p.dropConnection(client)
		}
		return networkFailure(base, err)
	}
	base.ID = resHeaders.Get("apns-id")
	base.Status = status
	if status == http.StatusOK {
		base.OK = true
		return base
	}
	reason := fmt.Sprintf("HTTP_%d", status)
	var e struct {
		Reason string `json:"reason"`
	}
	if json.Unmarshal(text, &e) == nil && e.Reason != "" {
		reason = e.Reason
	}
	if reason == "ExpiredProviderToken" {
		p.mu.Lock()
		p.jwt = ""
		p.mu.Unlock()
	}
	base.Error = reason
	if reason == "BadDeviceToken" {
		base.Detail = "Token rejected. Often a sandbox token sent to production (or the reverse): check Device.Env."
	}
	base.InvalidToken = status == http.StatusGone || apnsInvalidReasons[reason]
	// ExpiredProviderToken: the cached JWT was dropped above, so the next attempt signs a new one.
	base.Retryable = reason == "ExpiredProviderToken" || retryableStatus(status)
	base.RetryAfter = parseRetryAfter(resHeaders.Get("Retry-After"))
	return base
}
