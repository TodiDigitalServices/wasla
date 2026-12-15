// Package wasla sends one push message to Firebase Cloud Messaging (HTTP v1),
// Huawei HMS Push Kit (v1) or Apple APNs (HTTP/2, .p8 token auth), depending on
// the device the app registered.
//
//	w, err := wasla.New(wasla.Config{
//		FCM:  wasla.NewFCM(serviceAccountJSON),
//		HMS:  wasla.NewHMS(appID, appSecret),
//		APNs: wasla.NewAPNs(p8PEM, keyID, teamID, bundleID),
//	})
//	r := w.Send(ctx, wasla.Device{Provider: "hms", Token: token}, wasla.Message{Title: "Hi"})
//	if r.InvalidToken {
//		// delete the device from your database
//	}
//
// Send never returns a Go error for delivery problems: check Result.OK,
// Result.Error and Result.InvalidToken.
//
// Every request to a push service has a time limit (Config.Timeout, 10 seconds
// by default) and temporary failures are tried again (Config.Retries,
// Config.RetryDelay). A failure that is still temporary after the retries has
// Result.Retryable set.
package wasla

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"math/rand"
	"net/http"
	"sync"
	"time"
)

// ProviderName is the push channel a device token belongs to. The app reports
// it; never guess it from the token.
type ProviderName string

// The push channels Wasla can send to.
const (
	ProviderFCM  ProviderName = "fcm"
	ProviderHMS  ProviderName = "hms"
	ProviderAPNs ProviderName = "apns"
)

// APNs environments for Device.Env.
const (
	EnvSandbox    = "sandbox"
	EnvProduction = "production"
)

// Device is a device as registered by the Wasla client: store this on your server.
type Device struct {
	Provider ProviderName `json:"provider"`
	Token    string       `json:"token"`
	// Env is APNs only: which APNs environment issued the token, "sandbox" or
	// "production". Empty uses the APNs provider's default (production unless
	// APNsProvider.Sandbox is set).
	Env string `json:"env,omitempty"`
}

// Priority is the delivery priority of a message.
type Priority string

// Delivery priorities.
const (
	PriorityHigh   Priority = "high"
	PriorityNormal Priority = "normal"
)

// Message is one push message. The zero value of every field means "not set".
type Message struct {
	Title string
	Body  string
	// Data is custom key/value data delivered to the app.
	Data map[string]string
	// Image is an image URL shown in the notification where supported.
	Image string
	// Sound is a sound name; "default" plays the system sound.
	Sound string
	// Badge is the iOS badge count. Use wasla.Int(0) to clear the badge.
	Badge *int
	// Silent sends a data-only message with no visible notification.
	// Best effort on every platform: not delivered reliably when the user force-quit the app.
	Silent bool
	// Priority defaults to "high" for visible notifications and "normal" for silent ones.
	Priority Priority
	// TTL is how long the push service keeps the message while the device is
	// offline, in whole seconds. Zero leaves the provider's default.
	TTL time.Duration
	// CollapseKey: messages with the same key replace each other.
	CollapseKey string
	// ChannelID is the Android notification channel id (FCM and HMS).
	ChannelID string
	// Overrides are raw fields merged into the provider request, for anything Wasla does not model.
	Overrides Overrides
}

// Overrides are raw fields merged (shallowly, overriding Wasla's own) into each provider's request.
type Overrides struct {
	// FCM fields are merged into the FCM "message" object.
	FCM map[string]any
	// HMS fields are merged into the HMS "message" object.
	HMS map[string]any
	// APNs headers and payload fields are merged into the APNs request.
	APNs APNsOverrides
}

// APNsOverrides are raw APNs request headers and top-level payload fields.
type APNsOverrides struct {
	Headers map[string]string
	Payload map[string]any
}

// Result is the outcome of one send.
type Result struct {
	Provider ProviderName `json:"provider"`
	Token    string       `json:"token"`
	OK       bool         `json:"ok"`
	// ID is the provider's message id, when it returns one.
	ID string `json:"id,omitempty"`
	// Status is the HTTP status returned by the provider, when there was one.
	Status int `json:"status,omitempty"`
	// Error is the provider error code or reason, when OK is false.
	Error string `json:"error,omitempty"`
	// Detail is a human readable error detail.
	Detail string `json:"detail,omitempty"`
	// InvalidToken is true when the provider says the token is permanently dead
	// (app uninstalled, token expired). Delete these devices from your database.
	InvalidToken bool `json:"invalidToken"`
	// Retryable is true when the same send can succeed later: no response
	// (network error, timeout), rate limiting (429) or a provider outage (5xx).
	// Wasla.Send already retries these; when you still see it, queue the
	// message and try again later.
	Retryable bool `json:"retryable,omitempty"`
	// RetryAfter is how long the provider asked to wait before the next attempt
	// (its Retry-After header). Zero when it did not say. In JSON it is a number
	// of seconds, like in the other Wasla SDKs.
	RetryAfter time.Duration `json:"retryAfter,omitempty"`
}

// MarshalJSON writes RetryAfter as seconds, the format the other Wasla SDKs use.
func (r Result) MarshalJSON() ([]byte, error) {
	type plain Result
	return json.Marshal(struct {
		plain
		RetryAfter float64 `json:"retryAfter,omitempty"`
	}{plain(r), r.RetryAfter.Seconds()})
}

// UnmarshalJSON reads RetryAfter as seconds.
func (r *Result) UnmarshalJSON(data []byte) error {
	type plain Result
	aux := struct {
		*plain
		RetryAfter float64 `json:"retryAfter"`
	}{plain: (*plain)(r)}
	if err := json.Unmarshal(data, &aux); err != nil {
		return err
	}
	r.RetryAfter = time.Duration(aux.RetryAfter * float64(time.Second))
	return nil
}

// PushProvider sends to one push service. FCMProvider, HMSProvider and
// APNsProvider implement it; pass your own (or a test double) in Config.Providers.
type PushProvider interface {
	Name() ProviderName
	// Send delivers one message. Delivery problems are reported in the Result.
	Send(ctx context.Context, device Device, msg Message) Result
}

// Config configures a Wasla instance. Configure only the providers you use.
type Config struct {
	FCM  *FCMProvider
	HMS  *HMSProvider
	APNs *APNsProvider
	// Providers adds custom provider implementations (or test doubles). A
	// provider here replaces a built-in one with the same name.
	Providers []PushProvider
	// HTTPClient is used by every built-in provider that has no HTTPClient of
	// its own. APNs needs HTTP/2, which net/http negotiates over TLS.
	HTTPClient *http.Client
	// Concurrency is how many requests SendMany runs at once. Default 50.
	Concurrency int
	// Timeout is how long one request to a push service may take before it
	// fails with "TIMEOUT". Zero means 10 seconds; negative means no limit. A
	// provider's own Timeout field wins. The ctx passed to Send still applies.
	Timeout time.Duration
	// Retries is how many times a failed send is tried again when the failure
	// is temporary (Result.Retryable: no response, 429 or 5xx). Zero means 2;
	// negative turns retries off.
	Retries int
	// RetryDelay is the base wait before the first retry; it doubles on each
	// retry. Zero means 500 milliseconds; negative means no wait.
	RetryDelay time.Duration
}

// Defaults for Config.Retries and Config.RetryDelay.
const (
	defaultRetries    = 2
	defaultRetryDelay = 500 * time.Millisecond
)

// maxRetryWait is the longest Send sleeps before a retry. A longer wait (from
// a Retry-After header) is left to the caller.
const maxRetryWait = 30 * time.Second

// Wasla routes each message to the right push service based on the device's
// provider. It is safe for concurrent use; create one and reuse it so OAuth
// tokens and connections are reused.
type Wasla struct {
	providers   map[ProviderName]PushProvider
	concurrency int
	retries     int
	retryDelay  time.Duration
}

type configurable interface {
	configError() error
	setDefaultClient(*http.Client)
	setDefaultTimeout(time.Duration)
}

// New creates a Wasla instance. It returns an error when no provider is
// configured or a provider's credentials cannot be parsed.
func New(cfg Config) (*Wasla, error) {
	w := &Wasla{providers: map[ProviderName]PushProvider{}, concurrency: cfg.Concurrency}
	if w.concurrency <= 0 {
		w.concurrency = 50
	}
	switch {
	case cfg.Retries == 0:
		w.retries = defaultRetries
	case cfg.Retries > 0:
		w.retries = cfg.Retries
	}
	switch {
	case cfg.RetryDelay == 0:
		w.retryDelay = defaultRetryDelay
	case cfg.RetryDelay > 0:
		w.retryDelay = cfg.RetryDelay
	}
	register := func(p PushProvider, c configurable) error {
		if err := c.configError(); err != nil {
			return err
		}
		if cfg.HTTPClient != nil {
			c.setDefaultClient(cfg.HTTPClient)
		}
		c.setDefaultTimeout(cfg.Timeout)
		w.providers[p.Name()] = p
		return nil
	}
	if cfg.FCM != nil {
		if err := register(cfg.FCM, cfg.FCM); err != nil {
			return nil, err
		}
	}
	if cfg.HMS != nil {
		if err := register(cfg.HMS, cfg.HMS); err != nil {
			return nil, err
		}
	}
	if cfg.APNs != nil {
		if err := register(cfg.APNs, cfg.APNs); err != nil {
			return nil, err
		}
	}
	for _, p := range cfg.Providers {
		if p != nil {
			w.providers[p.Name()] = p
		}
	}
	if len(w.providers) == 0 {
		return nil, errors.New("wasla: configure at least one of fcm, hms or apns")
	}
	return w, nil
}

// Configured lists the providers this instance can send to.
func (w *Wasla) Configured() []ProviderName {
	var out []ProviderName
	for _, name := range []ProviderName{ProviderFCM, ProviderHMS, ProviderAPNs} {
		if _, ok := w.providers[name]; ok {
			out = append(out, name)
		}
	}
	for name := range w.providers {
		if name != ProviderFCM && name != ProviderHMS && name != ProviderAPNs {
			out = append(out, name)
		}
	}
	return out
}

// Send delivers msg to one device. It never returns a Go error: delivery
// problems, a provider that is not configured and even a panicking custom
// provider are reported in the Result.
//
// A temporary failure (Result.Retryable) is tried again up to Config.Retries
// times, waiting for the provider's Retry-After when it sent one and for a
// growing delay otherwise. Send gives up early, returning the last result,
// when ctx is done or the provider asks to wait longer than 30 seconds.
func (w *Wasla) Send(ctx context.Context, device Device, msg Message) (result Result) {
	provider, ok := w.providers[device.Provider]
	if !ok {
		return failure(device, "PROVIDER_NOT_CONFIGURED",
			fmt.Sprintf("No credentials for %q. Set it in the wasla.Config passed to wasla.New.", string(device.Provider)))
	}
	defer func() {
		if p := recover(); p != nil {
			result = failure(device, "UNEXPECTED_ERROR", fmt.Sprint(p))
		}
	}()
	if ctx == nil {
		ctx = context.Background()
	}
	for attempt := 0; ; attempt++ {
		result = provider.Send(ctx, device, msg)
		if result.OK || !result.Retryable || attempt >= w.retries || ctx.Err() != nil {
			return result
		}
		wait := result.RetryAfter
		if wait <= 0 {
			wait = w.backoff(attempt)
		}
		if wait > maxRetryWait {
			return result
		}
		timer := time.NewTimer(wait)
		select {
		case <-timer.C:
		case <-ctx.Done():
			timer.Stop()
			return result
		}
	}
}

// backoff is the wait before retry number attempt (from zero): the base delay,
// doubled on each retry, times a random factor between 0.5 and 1 so that many
// failed sends do not all come back at the same moment.
func (w *Wasla) backoff(attempt int) time.Duration {
	wait := float64(w.retryDelay) * math.Pow(2, float64(attempt)) * (0.5 + rand.Float64()/2)
	if wait > float64(maxRetryWait) {
		return maxRetryWait + 1
	}
	return time.Duration(wait)
}

// SendMany sends the same message to many devices concurrently (Config.Concurrency
// at a time). Results keep the order of devices.
func (w *Wasla) SendMany(ctx context.Context, devices []Device, msg Message) []Result {
	results := make([]Result, len(devices))
	workers := w.concurrency
	if workers > len(devices) {
		workers = len(devices)
	}
	next := make(chan int)
	var wg sync.WaitGroup
	for i := 0; i < workers; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range next {
				results[i] = w.Send(ctx, devices[i], msg)
			}
		}()
	}
	for i := range devices {
		next <- i
	}
	close(next)
	wg.Wait()
	return results
}

// Close closes idle connections held by the built-in providers (the APNs
// HTTP/2 connection in particular). Wasla stays usable afterwards.
func (w *Wasla) Close() {
	for _, p := range w.providers {
		if c, ok := p.(interface{ closeIdle() }); ok {
			c.closeIdle()
		}
	}
}

// InvalidTokens returns the tokens from a batch that should be deleted from your database.
func InvalidTokens(results []Result) []string {
	out := []string{}
	for _, r := range results {
		if r.InvalidToken {
			out = append(out, r.Token)
		}
	}
	return out
}

// Int returns a pointer to v, for Message.Badge.
func Int(v int) *int { return &v }

func failure(device Device, code, detail string) Result {
	return Result{Provider: device.Provider, Token: device.Token, Error: code, Detail: detail}
}
