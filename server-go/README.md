<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for Go</h1>

<p align="center">
  <b>Send push notifications to every device with one call.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/server/go/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://pkg.go.dev/github.com/TodiDigitalServices/wasla/server-go"><img src="https://pkg.go.dev/badge/github.com/TodiDigitalServices/wasla/server-go.svg" alt="Go reference"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* Standard library only (Go 1.22+). `net/http` speaks HTTP/2 to APNs.
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](https://www.npmjs.com/package/@todiai/wasla) and the [PHP SDK](https://packagist.org/packages/todiai/wasla).

## Install

```bash
go get github.com/TodiDigitalServices/wasla/server-go
```

The Go module lives in the `server-go/` folder of the monorepo, so its versions are tagged
`server-go/vX.Y.Z` (for example `server-go/v0.1.2`). `go get ...@v0.1.2` resolves those tags.

## Usage

```go
import wasla "github.com/TodiDigitalServices/wasla/server-go"

// Firebase: Project settings > Service accounts > Generate new private key
fcm, err := wasla.FCMFromFile("/secure/firebase-service-account.json")
// Apple: Certificates, Identifiers & Profiles > Keys (.p8)
apns, err := wasla.APNsFromFile("/secure/AuthKey_ABC123DEFG.p8", "ABC123DEFG", "TEAMID1234", "com.example.app")

w, err := wasla.New(wasla.Config{
    FCM: fcm, // or wasla.NewFCM(serviceAccountJSONBytes)
    // Huawei: AppGallery Connect > Project settings > App information
    HMS:  wasla.NewHMS(os.Getenv("HMS_APP_ID"), os.Getenv("HMS_APP_SECRET")),
    APNs: apns, // or wasla.NewAPNs(p8PEMBytes, keyID, teamID, bundleID)
})
if err != nil {
    log.Fatal(err) // no provider configured, or credentials that do not parse
}
defer w.Close()

// device is what the app sent you: {provider: "fcm"|"hms"|"apns", token, env?: "sandbox"}
r := w.Send(ctx, wasla.Device{Provider: "hms", Token: token}, wasla.Message{
    Title: "طلبك وصل",
    Body:  "Order #7 is at your door",
    Data:  map[string]string{"orderId": "7"},
})
if !r.OK && r.InvalidToken {
    // delete the device from your database
}

results := w.SendMany(ctx, devices, wasla.Message{Body: "Sale starts now"})
for _, token := range wasla.InvalidTokens(results) { /* delete */ }
```

`Send` never returns a Go error for delivery problems: check `r.OK`, `r.Error` and `r.InvalidToken`.
A device whose provider is not configured gets `Error: "PROVIDER_NOT_CONFIGURED"`. `SendMany` runs
`Config.Concurrency` sends at once (default 50) and keeps the order of `devices`.

Create one `*wasla.Wasla` and reuse it: it is safe for concurrent use, and OAuth tokens, the APNs
provider token and the APNs HTTP/2 connection are cached across sends.

### Message fields

`Title`, `Body`, `Data` (`map[string]string`), `Image`, `Sound`, `Badge` (`*int`, use `wasla.Int(0)` to
clear), `Silent` (data-only, best effort), `Priority` (`wasla.PriorityHigh`|`wasla.PriorityNormal`),
`TTL` (`time.Duration`, whole seconds; zero keeps the provider default), `CollapseKey`, `ChannelID`
(Android), and `Overrides` (`FCM`, `HMS`, `APNs.Headers`, `APNs.Payload`) for raw provider fields.

### Result

```go
type Result struct {
    Provider     ProviderName  // "fcm", "hms" or "apns"
    Token        string
    OK           bool
    ID           string        // provider message id
    Status       int           // HTTP status, when there was one
    Error        string        // provider error code or reason
    Detail       string
    InvalidToken bool          // delete this device
    Retryable    bool          // temporary failure: the same send can succeed later
    RetryAfter   time.Duration // how long the provider asked to wait, when it said
}
```

In JSON, `RetryAfter` is `retryAfter` in seconds, like in the other Wasla SDKs.

### Timeouts and retries

Every request to FCM, HMS and APNs (their OAuth token requests too) has a time limit, so a stalled
connection cannot hang `Send` or `SendMany`. A request with no answer in time fails with
`Error: "TIMEOUT"`; any other connection problem is `"NETWORK_ERROR"`.

Temporary failures have `Retryable: true`: no response, HTTP 429 and 5xx, and a rejected access
token. `Send` tries these again by itself, waiting for the provider's `Retry-After` when it sent one
and for a growing delay otherwise. It returns the last result when the tries run out, when `ctx` is
done, or when the provider asks to wait longer than 30 seconds. If you still see `Retryable`, queue
the message and send it later.

```go
w, err := wasla.New(wasla.Config{
    FCM:        fcm,
    Timeout:    5 * time.Second,        // default 10s; negative means no limit
    Retries:    3,                      // default 2 extra tries; negative turns retries off
    RetryDelay: 200 * time.Millisecond, // default 500ms, doubled on each retry
})
```

A provider's own `Timeout` field wins over `Config.Timeout`. The `ctx` you pass to `Send` still
applies on top.

After a timeout Wasla cannot know whether the push service received the message. In rare cases a
retried send is delivered twice; set `Retries: -1` if that is worse for you than a lost message.

### APNs environment

Tokens from a debug build are sandbox tokens. The Wasla client reports `env: "sandbox"` for them;
store it and pass it as `Device.Env`. Devices with no `Env` go to production, or to the sandbox when
`APNsProvider.Sandbox` is true.

### Custom HTTP client

Set `Config.HTTPClient` (used by every built-in provider) or a provider's own `HTTPClient` field for
proxies, timeouts or tests. `HMSProvider.TokenURL` / `APIBase`, `FCMProvider.BaseURL` and
`APNsProvider.ProductionHost` / `SandboxHost` point the providers at other endpoints. Custom
`PushProvider` implementations go in `Config.Providers`.

## Tests

```bash
go test ./...
```

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/server-go/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/server-go/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
