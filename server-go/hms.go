package wasla

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"sync"
	"time"
)

const (
	hmsDefaultTokenURL = "https://oauth-login.cloud.huawei.com/oauth2/v3/token"
	hmsDefaultAPIBase  = "https://push-api.cloud.huawei.com"
	hmsSuccess         = "80000000"
)

// hmsInvalidTokenCodes are HMS Push Kit codes that mean the token is permanently invalid.
var hmsInvalidTokenCodes = map[string]bool{"80300007": true}

// hmsAuthCodes mean our OAuth access token was rejected: refresh and retry once.
var hmsAuthCodes = map[string]bool{"80200001": true, "80200003": true}

// hmsRetryableCodes mean a failure on Huawei's side: the same request can succeed later.
var hmsRetryableCodes = map[string]bool{"81000001": true}

// HMSProvider sends through Huawei HMS Push Kit, v1 server API (Android-based
// EMUI / HarmonyOS 2-4 devices). Safe for concurrent use.
type HMSProvider struct {
	// HTTPClient sends the requests. Nil uses Config.HTTPClient, else http.DefaultClient.
	HTTPClient *http.Client
	// TokenURL overrides the OAuth token URL.
	TokenURL string
	// APIBase overrides the push API base URL, e.g. for a regional endpoint.
	APIBase string
	// Timeout is how long one request (the OAuth token request or the send) may
	// take. Zero uses Config.Timeout, else 10 seconds; negative means no limit.
	Timeout time.Duration

	appID     string
	appSecret string
	err       error

	mu          sync.Mutex
	accessToken *oauthToken
}

// NewHMS creates an HMS provider from the AppGallery Connect app id (also the
// OAuth client id) and app secret (Project settings > App information).
func NewHMS(appID, appSecret string) *HMSProvider {
	p := &HMSProvider{appID: appID, appSecret: appSecret}
	if appID == "" || appSecret == "" {
		p.err = errors.New("wasla: HMS needs appId and appSecret")
	}
	return p
}

// Name returns "hms".
func (p *HMSProvider) Name() ProviderName { return ProviderHMS }

func (p *HMSProvider) configError() error { return p.err }

func (p *HMSProvider) setDefaultClient(c *http.Client) {
	if p.HTTPClient == nil {
		p.HTTPClient = c
	}
}

func (p *HMSProvider) setDefaultTimeout(d time.Duration) {
	if p.Timeout == 0 {
		p.Timeout = d
	}
}

func (p *HMSProvider) client() *http.Client {
	if p.HTTPClient != nil {
		return p.HTTPClient
	}
	return http.DefaultClient
}

func (p *HMSProvider) token(ctx context.Context, force bool) (string, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if !force && p.accessToken.fresh() {
		return p.accessToken.value, nil
	}
	tokenURL := p.TokenURL
	if tokenURL == "" {
		tokenURL = hmsDefaultTokenURL
	}
	form := url.Values{
		"grant_type":    {"client_credentials"},
		"client_id":     {p.appID},
		"client_secret": {p.appSecret},
	}.Encode()
	tok, err := fetchOAuthToken(ctx, p.client(), requestTimeout(p.Timeout), tokenURL, form, "HMS")
	if err != nil {
		return "", err
	}
	p.accessToken = tok
	return tok.value, nil
}

func (p *HMSProvider) buildRequest(device Device, msg Message) (map[string]any, error) {
	priority := msg.Priority
	if priority == "" {
		priority = PriorityHigh
		if msg.Silent {
			priority = PriorityNormal
		}
	}
	android := map[string]any{"urgency": "NORMAL"}
	if priority == PriorityHigh {
		android["urgency"] = "HIGH"
	}
	if msg.TTL != 0 {
		android["ttl"] = fmt.Sprintf("%ds", ttlSeconds(msg.TTL))
	}
	if !msg.Silent {
		notification := map[string]any{
			// HMS requires a click action on notification messages; type 3 opens the app.
			"click_action": map[string]any{"type": 3},
		}
		if msg.Title != "" {
			notification["title"] = msg.Title
		}
		if msg.Body != "" {
			notification["body"] = msg.Body
		}
		if msg.Image != "" {
			notification["image"] = msg.Image
		}
		if msg.ChannelID != "" {
			notification["channel_id"] = msg.ChannelID
		}
		if msg.Sound != "" {
			notification["default_sound"] = msg.Sound == "default"
		}
		if msg.CollapseKey != "" {
			notification["tag"] = msg.CollapseKey
		}
		android["notification"] = notification
	}
	body := map[string]any{"token": []string{device.Token}, "android": android}
	if msg.Data != nil {
		// HMS wants data as a JSON string.
		data, err := marshal(msg.Data)
		if err != nil {
			return nil, err
		}
		body["data"] = string(data)
	}
	if !msg.Silent && (msg.Title != "" || msg.Body != "") {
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
	return map[string]any{"validate_only": false, "message": merge(body, msg.Overrides.HMS)}, nil
}

// Send delivers one message through HMS Push Kit. When HMS rejects the
// cached OAuth token it fetches a new one and retries once.
func (p *HMSProvider) Send(ctx context.Context, device Device, msg Message) Result {
	return p.send(ctx, device, msg, false)
}

func (p *HMSProvider) send(ctx context.Context, device Device, msg Message, retried bool) Result {
	base := Result{Provider: ProviderHMS, Token: device.Token}
	if p.err != nil {
		base.Error, base.Detail = "INVALID_CONFIG", p.err.Error()
		return base
	}
	accessToken, err := p.token(ctx, retried)
	if err != nil {
		return authFailure(base, err)
	}
	req, err := p.buildRequest(device, msg)
	if err != nil {
		base.Error, base.Detail = "UNEXPECTED_ERROR", err.Error()
		return base
	}
	payload, err := marshal(req)
	if err != nil {
		base.Error, base.Detail = "UNEXPECTED_ERROR", err.Error()
		return base
	}
	apiBase := p.APIBase
	if apiBase == "" {
		apiBase = hmsDefaultAPIBase
	}
	status, header, text, err := post(ctx, p.client(), requestTimeout(p.Timeout), apiBase+"/v1/"+p.appID+"/messages:send",
		map[string]string{"authorization": "Bearer " + accessToken, "content-type": "application/json;charset=utf-8"},
		payload)
	if err != nil {
		return networkFailure(base, err)
	}
	return p.result(ctx, device, msg, retried, base, status, header, text)
}

func (p *HMSProvider) result(ctx context.Context, device Device, msg Message, retried bool, base Result, status int, header http.Header, text []byte) Result {
	var res struct {
		Code      json.RawMessage `json:"code"`
		Msg       *string         `json:"msg"`
		RequestID string          `json:"requestId"`
	}
	_ = json.Unmarshal(text, &res)
	code := fmt.Sprintf("HTTP_%d", status)
	if c := bytes.TrimSpace(res.Code); len(c) > 0 && string(c) != "null" {
		var s string
		if json.Unmarshal(c, &s) == nil {
			code = s
		} else {
			code = string(c)
		}
	}
	if status == http.StatusOK && code == hmsSuccess {
		base.OK, base.ID, base.Status = true, res.RequestID, status
		return base
	}
	if (status == http.StatusUnauthorized || hmsAuthCodes[code]) && !retried {
		p.mu.Lock()
		p.accessToken = nil
		p.mu.Unlock()
		return p.send(ctx, device, msg, true)
	}
	base.Status, base.Error = status, code
	if res.Msg != nil {
		base.Detail = *res.Msg
	} else {
		base.Detail = string(text)
	}
	base.InvalidToken = hmsInvalidTokenCodes[code]
	base.Retryable = retryableStatus(status) || hmsRetryableCodes[code]
	base.RetryAfter = parseRetryAfter(header.Get("Retry-After"))
	return base
}
