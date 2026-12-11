# wasla (Go)

**Send push notifications to every device with one call.** Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* Standard library only (Go 1.22+). `net/http` speaks HTTP/2 to APNs.
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](../server-node/) and the [PHP SDK](../server-php/).

## Install

```bash
go get github.com/TodiDigitalServices/wasla/server-go
```

The Go module lives in the `server-go/` folder of the monorepo, so its versions are tagged
`server-go/vX.Y.Z` (for example `server-go/v0.1.0`). `go get ...@v0.1.0` resolves those tags.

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
    Provider     ProviderName // "fcm", "hms" or "apns"
    Token        string
    OK           bool
    ID           string // provider message id
    Status       int    // HTTP status, when there was one
    Error        string // provider error code or reason
    Detail       string
    InvalidToken bool   // delete this device
}
```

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

License: Apache-2.0, see [NOTICE](NOTICE).
