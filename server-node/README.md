<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for Node.js</h1>

<p align="center">
  <b>Send push notifications to every device with one call.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/server/node/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://www.npmjs.com/package/@todiai/wasla"><img src="https://img.shields.io/npm/v/%40todiai%2Fwasla?label=npm" alt="npm"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

Wasla routes each message to Firebase Cloud Messaging,
Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* Zero runtime dependencies (Node.js 20+).
* Tells you which tokens are dead, so you can delete them.

Pairs with the [`wasla` Flutter plugin](https://pub.dev/packages/wasla), which returns `{ provider, token, env }`
for each device.

## Install

```bash
npm install @todiai/wasla
```

## Usage

```js
import { Wasla, invalidTokens } from "@todiai/wasla";

const wasla = new Wasla({
  // Firebase: Project settings > Service accounts > Generate new private key
  fcm: { serviceAccount: "./firebase-service-account.json" },

  // Huawei: AppGallery Connect > Project settings > App information
  hms: { appId: process.env.HMS_APP_ID, appSecret: process.env.HMS_APP_SECRET },

  // Apple: developer.apple.com > Keys > a key with APNs enabled
  apns: {
    key: "./AuthKey_ABC123DEFG.p8",
    keyId: "ABC123DEFG",
    teamId: "TEAM123456",
    bundleId: "com.example.app",
  },
});

// `device` is exactly what the app sent you: { provider: "fcm" | "hms" | "apns", token, env? }
const result = await wasla.send(device, {
  title: "Your order arrived",
  body: "Tap to rate the delivery",
  data: { orderId: "1234", screen: "order" },
});

if (result.invalidToken) await db.devices.delete(device.token);

// Many devices at once, mixed providers:
const results = await wasla.sendMany(devices, { title: "Flash sale", body: "50% off today" });
await db.devices.deleteMany(invalidTokens(results));

await wasla.close(); // closes the APNs HTTP/2 connection when your process shuts down
```

Configure only the providers you use. A device whose provider is not configured gets
`{ ok: false, error: "PROVIDER_NOT_CONFIGURED" }`.

## Message options

| Field | Meaning |
|---|---|
| `title`, `body` | The visible notification |
| `data` | String key/values delivered to the app |
| `image` | Image URL (FCM and HMS; iOS needs a notification service extension) |
| `sound` | `"default"` or a bundled sound name |
| `badge` | iOS badge count |
| `silent` | Data-only, no visible notification. Best effort on every platform |
| `priority` | `"high"` (default for visible) or `"normal"` |
| `ttl` | Seconds to keep the message while the device is offline |
| `collapseKey` | Newer messages with the same key replace older ones |
| `channelId` | Android notification channel |
| `overrides` | Raw fields per provider, merged into the request: `{ fcm, hms, apns: { headers, payload } }` |

## Results

`send` never throws for delivery problems. It resolves to:

```ts
{ ok: boolean; provider; token; id?; error?; detail?; status?; invalidToken: boolean; retryable?: boolean; retryAfter?: number }
```

`invalidToken` is `true` only when the provider says the token is gone for good
(FCM `UNREGISTERED`, APNs `410 Unregistered`, HMS `80300007`).
APNs `BadDeviceToken` usually means a sandbox token was sent to production (or the reverse), so it is reported but not
marked invalid: check that you stored `env` from the app.

## Timeouts and retries

Every request to a push service has a time limit, so one stalled connection cannot hang `send` or `sendMany`.
A send that fails for a temporary reason is tried again before you get the result.

```js
const wasla = new Wasla({
  fcm: { serviceAccount: "./firebase-service-account.json" },
  timeout: 10_000,   // ms per request. Default 10000; 0 turns the limit off
  retries: 2,        // extra attempts for temporary failures. Default 2; 0 turns retries off
  retryDelay: 500,   // ms before the first retry, doubled on each one. Default 500
});
```

A result is `retryable` when there was no response (`TIMEOUT`, `NETWORK_ERROR`), the provider is rate limiting (429)
or it is down (5xx). When the provider sends a `Retry-After` header, Wasla waits that long, and `retryAfter` holds it
in seconds. A wait longer than 30 seconds is left to you: the result comes back with `retryable: true`.

If a result is still `retryable` after the retries, the message was not accepted: put it on your queue and send it
again later. Do not delete the device.

A request that timed out may have reached the provider, so in rare cases a retry delivers the same notification
twice. Set `collapseKey` if that matters, or `retries: 0` to send at most once.

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/server-node/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/server-node/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
