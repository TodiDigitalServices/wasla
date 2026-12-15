package wasla

import (
	"context"
	"crypto"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"sync"
	"time"
)

const (
	fcmScope           = "https://www.googleapis.com/auth/firebase.messaging"
	fcmDefaultTokenURI = "https://oauth2.googleapis.com/token"
	fcmDefaultBaseURL  = "https://fcm.googleapis.com"
)

// ServiceAccount holds the fields Wasla reads from a Firebase service account JSON file.
type ServiceAccount struct {
	ProjectID   string `json:"project_id"`
	ClientEmail string `json:"client_email"`
	PrivateKey  string `json:"private_key"`
	TokenURI    string `json:"token_uri,omitempty"`
}

// FCMProvider sends through Firebase Cloud Messaging, HTTP v1 API. It works
// for Android tokens and for FCM tokens on iOS. Safe for concurrent use.
type FCMProvider struct {
	// HTTPClient sends the requests. Nil uses Config.HTTPClient, else http.DefaultClient.
	HTTPClient *http.Client
	// BaseURL overrides https://fcm.googleapis.com (tests, proxies).
	BaseURL string
	// Timeout is how long one request (the OAuth token request or the send) may
	// take. Zero uses Config.Timeout, else 10 seconds; negative means no limit.
	Timeout time.Duration

	account ServiceAccount
	key     crypto.Signer
	err     error

	mu          sync.Mutex
	accessToken *oauthToken
}

// NewFCM creates an FCM provider from the contents of a Firebase service
// account JSON file (Project settings > Service accounts > Generate new
// private key). A parse error is reported by wasla.New.
func NewFCM(serviceAccountJSON []byte) *FCMProvider {
	var account ServiceAccount
	if err := json.Unmarshal(serviceAccountJSON, &account); err != nil {
		return &FCMProvider{err: fmt.Errorf("wasla: FCM service account is not valid JSON: %w", err)}
	}
	return NewFCMFromServiceAccount(account)
}

// NewFCMFromServiceAccount creates an FCM provider from already parsed credentials.
func NewFCMFromServiceAccount(account ServiceAccount) *FCMProvider {
	p := &FCMProvider{account: account}
	if account.ProjectID == "" || account.ClientEmail == "" || account.PrivateKey == "" {
		p.err = errors.New("wasla: FCM service account needs project_id, client_email and private_key")
		return p
	}
	key, err := parsePrivateKey([]byte(account.PrivateKey))
	if err != nil {
		p.err = fmt.Errorf("wasla: FCM private_key: %w", err)
		return p
	}
	p.key = key
	return p
}

// FCMFromFile reads a Firebase service account JSON file.
func FCMFromFile(path string) (*FCMProvider, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("wasla: reading FCM service account: %w", err)
	}
	p := NewFCM(data)
	if p.err != nil {
		return nil, p.err
	}
	return p, nil
}

// Name returns "fcm".
func (p *FCMProvider) Name() ProviderName { return ProviderFCM }

func (p *FCMProvider) configError() error { return p.err }

func (p *FCMProvider) setDefaultClient(c *http.Client) {
	if p.HTTPClient == nil {
		p.HTTPClient = c
	}
}

func (p *FCMProvider) setDefaultTimeout(d time.Duration) {
	if p.Timeout == 0 {
		p.Timeout = d
	}
}

func (p *FCMProvider) client() *http.Client {
	if p.HTTPClient != nil {
		return p.HTTPClient
	}
	return http.DefaultClient
}

func (p *FCMProvider) token(ctx context.Context) (string, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.accessToken.fresh() {
		return p.accessToken.value, nil
	}
	tokenURI := p.account.TokenURI
	if tokenURI == "" {
		tokenURI = fcmDefaultTokenURI
	}
	iat := nowSeconds()
	assertion, err := signJWT(
		struct {
			Alg string `json:"alg"`
			Typ string `json:"typ"`
		}{"RS256", "JWT"},
		struct {
			Iss   string `json:"iss"`
			Scope string `json:"scope"`
			Aud   string `json:"aud"`
			Iat   int64  `json:"iat"`
			Exp   int64  `json:"exp"`
		}{p.account.ClientEmail, fcmScope, tokenURI, iat, iat + 3600},
		p.key,
	)
	if err != nil {
		return "", err
	}
	form := url.Values{
		"grant_type": {"urn:ietf:params:oauth:grant-type:jwt-bearer"},
		"assertion":  {assertion},
	}.Encode()
	tok, err := fetchOAuthToken(ctx, p.client(), requestTimeout(p.Timeout), tokenURI, form, "FCM")
	if err != nil {
		return "", err
	}
	p.accessToken = tok
	return tok.value, nil
}

func (p *FCMProvider) resetToken() {
	p.mu.Lock()
	p.accessToken = nil
	p.mu.Unlock()
}

func (p *FCMProvider) buildRequest(device Device, msg Message) map[string]any {
	priority := msg.Priority
	if priority == "" {
		priority = PriorityHigh
		if msg.Silent {
			priority = PriorityNormal
		}
	}

	androidNotification := map[string]any{}
	if msg.ChannelID != "" {
		androidNotification["channel_id"] = msg.ChannelID
	}
	if msg.Sound != "" {
		androidNotification["sound"] = msg.Sound
	}
	android := map[string]any{"priority": "NORMAL"}
	if priority == PriorityHigh {
		android["priority"] = "HIGH"
	}
	if msg.TTL != 0 {
		android["ttl"] = fmt.Sprintf("%ds", ttlSeconds(msg.TTL))
	}
	if msg.CollapseKey != "" {
		android["collapse_key"] = msg.CollapseKey
	}
	if !msg.Silent && len(androidNotification) > 0 {
		android["notification"] = androidNotification
	}

	aps := map[string]any{}
	if msg.Silent {
		aps["content-available"] = 1
	} else {
		if msg.Sound != "" {
			aps["sound"] = msg.Sound
		}
		if msg.Image != "" {
			aps["mutable-content"] = 1
		}
	}
	if msg.Badge != nil {
		aps["badge"] = *msg.Badge
	}
	apnsHeaders := map[string]string{"apns-priority": "5"}
	if priority == PriorityHigh && !msg.Silent {
		apnsHeaders["apns-priority"] = "10"
	}
	if msg.Silent {
		apnsHeaders["apns-push-type"] = "background"
	}
	if msg.CollapseKey != "" {
		apnsHeaders["apns-collapse-id"] = msg.CollapseKey
	}

	body := map[string]any{
		"token":   device.Token,
		"android": android,
		"apns":    map[string]any{"headers": apnsHeaders, "payload": map[string]any{"aps": aps}},
	}
	if !msg.Silent && (msg.Title != "" || msg.Body != "" || msg.Image != "") {
		notification := map[string]any{}
		if msg.Title != "" {
			notification["title"] = msg.Title
		}
		if msg.Body != "" {
			notification["body"] = msg.Body
		}
		if msg.Image != "" {
			notification["image"] = msg.Image
		}
		body["notification"] = notification
	}
	if msg.Data != nil {
		body["data"] = msg.Data
	}
	return map[string]any{"message": merge(body, msg.Overrides.FCM)}
}

// Send delivers one message through FCM.
func (p *FCMProvider) Send(ctx context.Context, device Device, msg Message) Result {
	base := Result{Provider: ProviderFCM, Token: device.Token}
	if p.err != nil {
		base.Error, base.Detail = "INVALID_CONFIG", p.err.Error()
		return base
	}
	accessToken, err := p.token(ctx)
	if err != nil {
		return authFailure(base, err)
	}
	payload, err := marshal(p.buildRequest(device, msg))
	if err != nil {
		base.Error, base.Detail = "UNEXPECTED_ERROR", err.Error()
		return base
	}
	baseURL := p.BaseURL
	if baseURL == "" {
		baseURL = fcmDefaultBaseURL
	}
	status, header, text, err := post(ctx, p.client(), requestTimeout(p.Timeout),
		baseURL+"/v1/projects/"+p.account.ProjectID+"/messages:send",
		map[string]string{"authorization": "Bearer " + accessToken, "content-type": "application/json"},
		payload)
	if err != nil {
		return networkFailure(base, err)
	}
	base.Status = status
	if status == http.StatusOK {
		var ok struct {
			Name string `json:"name"`
		}
		_ = json.Unmarshal(text, &ok)
		base.OK, base.ID = true, ok.Name
		return base
	}
	if status == http.StatusUnauthorized {
		p.resetToken()
	}
	base.Error = fmt.Sprintf("HTTP_%d", status)
	base.Detail = string(text)
	var e struct {
		Error *struct {
			Status  string `json:"status"`
			Message string `json:"message"`
			Details []struct {
				ErrorCode string `json:"errorCode"`
			} `json:"details"`
		} `json:"error"`
	}
	if json.Unmarshal(text, &e) == nil && e.Error != nil {
		code := ""
		for _, d := range e.Error.Details {
			if d.ErrorCode != "" {
				code = d.ErrorCode
				break
			}
		}
		if code == "" {
			code = e.Error.Status
		}
		if code != "" {
			base.Error = code
		}
		if e.Error.Message != "" {
			base.Detail = e.Error.Message
		}
	}
	base.InvalidToken = base.Error == "UNREGISTERED" || status == http.StatusNotFound
	// 401: the cached access token was dropped above, so the next attempt signs in again.
	base.Retryable = status == http.StatusUnauthorized || retryableStatus(status)
	base.RetryAfter = parseRetryAfter(header.Get("Retry-After"))
	return base
}
