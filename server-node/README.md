<p align="center">
<img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="120">
</p>

# wasla

**Send push notifications to every device with one call.** Wasla routes each message to Firebase Cloud Messaging,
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
{ ok: boolean; provider; token; id?; error?; detail?; status?; invalidToken: boolean }
```

`invalidToken` is `true` only when the provider says the token is gone for good
(FCM `UNREGISTERED`, APNs `410 Unregistered`, HMS `80300007`).
APNs `BadDeviceToken` usually means a sandbox token was sent to production (or the reverse), so it is reported but not
marked invalid: check that you stored `env` from the app.

## License

Apache-2.0 · Made by [Todi](https://github.com/TodiDigitalServices)
