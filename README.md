<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla</h1>

<p align="center">
  <b>One API to deliver push notifications to every device.</b><br>
  Firebase on Google devices, Push Kit on Huawei, APNs on Apple. Open source, self-hosted, no middleman.
</p>

<p align="center">
  <a href="https://wasla.todiai.com"><b>Website</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>Documentation</b></a> ·
  <a href="https://wasla.todiai.com/docs/faq/"><b>FAQ</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla/discussions"><b>Discussions</b></a>
</p>

<p align="center">
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/codeql.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/codeql.yml/badge.svg?branch=main" alt="CodeQL"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
  <br>
  <a href="https://pub.dev/packages/wasla"><img src="https://img.shields.io/pub/v/wasla?label=pub.dev" alt="pub.dev"></a>
  <a href="https://www.npmjs.com/package/@todiai/wasla"><img src="https://img.shields.io/npm/v/%40todiai%2Fwasla?label=npm" alt="npm"></a>
  <a href="https://packagist.org/packages/todiai/wasla"><img src="https://img.shields.io/packagist/v/todiai/wasla?label=packagist" alt="Packagist"></a>
  <a href="https://pypi.org/project/todiai-wasla/"><img src="https://img.shields.io/pypi/v/todiai-wasla?label=pypi" alt="PyPI"></a>
  <a href="https://jitpack.io/#TodiDigitalServices/wasla"><img src="https://jitpack.io/v/TodiDigitalServices/wasla.svg" alt="JitPack"></a>
  <a href="https://pkg.go.dev/github.com/TodiDigitalServices/wasla/server-go"><img src="https://pkg.go.dev/badge/github.com/TodiDigitalServices/wasla/server-go.svg" alt="Go reference"></a>
</p>

<p align="center">
  <a href="https://wasla.todiai.com"><img src="https://wasla.todiai.com/assets/og.png" alt="Wasla: one API for push notifications on every device" width="720"></a>
</p>

> *Wasla* is Arabic for "it arrived." Your notification gets there, whatever the device.

## The problem

An app that ships to Google Play, Huawei AppGallery and the App Store has to talk to three push systems.
That usually means three SDKs in the app, three send paths on the server, and two Android builds.

| Device | Push channel |
|---|---|
| Android with Google Play services | Firebase Cloud Messaging (FCM) |
| Huawei and Honor without Google services | Huawei Push Kit (HMS) |
| iPhone, iPad, Mac | Apple Push Notification service (APNs) |

## What Wasla does

```mermaid
flowchart LR
  App["Your app<br/>Wasla.init()"] -- "{ provider, token, env }" --> Server["Your server<br/>wasla.send(device, message)"]
  Server --> FCM["FCM"] --> A["Android"]
  Server --> HMS["Huawei Push Kit"] --> H["Huawei"]
  Server --> APNs["APNs"] --> I["iPhone · iPad · Mac"]
```

- **One Android build for both stores.** The library checks the device at runtime and uses FCM or Push Kit.
- **One registration shape.** Every client returns `{ provider, token, env? }`. Store it as-is.
- **One send call.** Every server SDK takes that registration and routes it to the right provider.
- **No middleman.** Your server talks to Google, Huawei and Apple directly with your own credentials.
  Nothing passes through Todi, and there is no account or subscription.
- **Dead tokens are flagged.** Each result has an `invalidToken` field, so you know which devices to delete.

## Packages

| | Package | Install | Docs |
|---|---|---|---|
| **App** | Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) · [`flutter/`](flutter/) |
| | Android (Kotlin, Java) | `implementation("com.github.TodiDigitalServices:wasla:v0.1.1")` | [Guide](https://wasla.todiai.com/docs/android/) · [`android/`](android/) |
| | iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) · [`apple/`](apple/) |
| **Server** | Node.js | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) · [`server-node/`](server-node/) |
| | PHP (Laravel, Symfony) | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) · [`server-php/`](server-php/) |
| | Python (FastAPI, Django) | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) · [`server-python/`](server-python/) |
| | Go | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) · [`server-go/`](server-go/) |

The Android library comes from [JitPack](https://jitpack.io/#TodiDigitalServices/wasla): add
`maven { url = uri("https://jitpack.io") }` to your repositories.

## Quick start

### 1. Register the device in your app

<details open>
<summary><b>Flutter</b></summary>

```dart
import 'package:wasla/wasla.dart';

final reg = await Wasla.init();               // FCM, HMS or APNs, picked at runtime
if (reg != null) await api.saveDevice(reg.toJson());   // { provider, token, env? }

Wasla.onMessage.listen((msg) => print(msg.title));     // app in foreground
Wasla.onOpened.listen((msg) => openScreen(msg.data));  // user tapped a notification
```
</details>

<details>
<summary><b>Android (Kotlin)</b></summary>

```kotlin
Wasla.setListener(object : WaslaListener {
    override fun onToken(registration: WaslaRegistration) = api.saveDevice(registration.toJson())
    override fun onMessage(message: WaslaMessage) { /* app in foreground */ }
    override fun onOpened(message: WaslaMessage) { /* user tapped a notification */ }
})
Wasla.requestPermission(this)                           // Android 13+

lifecycleScope.launch {
    val registration = Wasla.init(this@MainActivity)    // null: no push channel on this device
    registration?.let { api.saveDevice(it.toJson()) }
}
```
</details>

<details>
<summary><b>iOS and macOS (Swift)</b></summary>

```swift
import Wasla

// In your app delegate
Wasla.shared.start(launchOptions: options)
Wasla.shared.didRegister(deviceToken: token)            // from didRegisterForRemoteNotifications…

// Anywhere on the main actor
Wasla.shared.onMessage = { message in /* app in foreground */ }
Wasla.shared.onOpened = { message in /* user tapped a notification */ }
let registration = try await Wasla.shared.register()    // asks permission
try await api.saveDevice(registration.toJSON())
```
</details>

### 2. Send from your server

<details open>
<summary><b>Node.js</b></summary>

```js
import { Wasla, invalidTokens } from "@todiai/wasla";

const wasla = new Wasla({
  fcm: { serviceAccount: "./firebase-service-account.json" },
  hms: { appId: process.env.HMS_APP_ID, appSecret: process.env.HMS_APP_SECRET },
  apns: { key: "./AuthKey_ABC123DEFG.p8", keyId: "ABC123DEFG", teamId: "TEAM123456", bundleId: "com.example.app" },
});

const result = await wasla.send(device, { title: "Your order arrived", body: "Tap to rate the delivery" });
if (result.invalidToken) await db.devices.delete(device.token);

const results = await wasla.sendMany(devices, { title: "Flash sale", body: "50% off today" });
await db.devices.deleteMany(invalidTokens(results));
```
</details>

<details>
<summary><b>PHP</b></summary>

```php
use Todi\Wasla\Wasla;
use Todi\Wasla\Provider\{FcmProvider, HmsProvider, ApnsProvider};

$wasla = new Wasla(
    fcm: new FcmProvider('/secure/firebase-service-account.json'),
    hms: new HmsProvider(getenv('HMS_APP_ID'), getenv('HMS_APP_SECRET')),
    apns: new ApnsProvider('/secure/AuthKey_ABC123.p8', 'ABC123DEFG', 'TEAMID1234', 'com.example.app'),
);

$result = $wasla->send($device, ['title' => 'Your order arrived', 'body' => 'Tap to rate the delivery']);
if (!$result->ok && $result->invalidToken) { /* delete the device */ }
```
</details>

<details>
<summary><b>Python</b></summary>

```python
from wasla import Wasla, FcmProvider, HmsProvider, ApnsProvider

wasla = Wasla(
    fcm=FcmProvider(service_account="/secure/firebase-service-account.json"),
    hms=HmsProvider(os.environ["HMS_APP_ID"], os.environ["HMS_APP_SECRET"]),
    apns=ApnsProvider(key="/secure/AuthKey_ABC123DEFG.p8", key_id="ABC123DEFG",
                      team_id="TEAMID1234", bundle_id="com.example.app"),
)

result = await wasla.send(device, {"title": "Your order arrived", "body": "Tap to rate the delivery"})
if not result.ok and result.invalid_token:
    ...  # delete the device

result = wasla.send_sync(device, {"title": "Hi"})   # from Django views, Celery tasks and scripts
```
</details>

<details>
<summary><b>Go</b></summary>

```go
import wasla "github.com/TodiDigitalServices/wasla/server-go"

fcm, err := wasla.FCMFromFile("/secure/firebase-service-account.json")
w, err := wasla.New(wasla.Config{
    FCM: fcm,
    HMS: wasla.NewHMS(os.Getenv("HMS_APP_ID"), os.Getenv("HMS_APP_SECRET")),
})
defer w.Close()

r := w.Send(ctx, device, wasla.Message{Title: "Your order arrived", Body: "Tap to rate the delivery"})
if !r.OK && r.InvalidToken { /* delete the device */ }
```
</details>

Configure only the providers you use. `send` never throws for delivery problems: check the result.

### 3. Get your provider credentials

| Provider | What you need | Guide |
|---|---|---|
| Firebase (FCM) | `google-services.json` in the app, a service account JSON on the server | [Firebase setup](https://wasla.todiai.com/docs/setup/firebase/) |
| Huawei Push Kit | `agconnect-services.json` or the app ID in the app, app ID and secret on the server | [Huawei setup](https://wasla.todiai.com/docs/setup/huawei/) |
| Apple (APNs) | Push Notifications capability in the app, a `.p8` key with its Key ID and Team ID on the server | [Apple setup](https://wasla.todiai.com/docs/setup/apple/) |

Keep these files out of git. Never commit `*.p8`, service account JSON, `google-services.json` or
`agconnect-services.json`.

## The message

The same fields work in every server SDK (Python and Go use their own naming style):

| Field | Meaning |
|---|---|
| `title`, `body` | The visible notification |
| `data` | String key/values delivered to the app |
| `image` | Image URL (FCM and HMS; iOS needs a notification service extension) |
| `sound`, `badge` | Sound name, iOS badge count |
| `silent` | Data-only, no visible notification. Best effort on every platform |
| `priority`, `ttl` | `high` or `normal`; seconds to keep the message while the device is offline |
| `collapseKey` | Newer messages with the same key replace older ones |
| `channelId` | Android notification channel |
| `overrides` | Raw provider fields: `{ fcm, hms, apns: { headers, payload } }` |

Full reference: [message](https://wasla.todiai.com/docs/reference/message/) ·
[results and errors](https://wasla.todiai.com/docs/reference/results/) ·
[device registration](https://wasla.todiai.com/docs/reference/device/).

## Platform support

| Package | FCM | Huawei | APNs | Minimum |
|---|:-:|:-:|:-:|---|
| Flutter | ✓ | ✓ | ✓ | Android 7 (API 24), iOS 15, macOS 12 |
| Android native | ✓ | ✓ | – | Android 7 (API 24) |
| iOS and macOS native | – | – | ✓ | iOS 13, macOS 10.15 |
| Node.js, PHP, Python, Go | ✓ | ✓ | ✓ | Node 20, PHP 8.1, Python 3.9, Go 1.22 |

## Guides

- [How Wasla works](https://wasla.todiai.com/docs/)
- [One build for Google Play and AppGallery](https://wasla.todiai.com/docs/guides/one-build-two-stores/)
- [Silent and data messages](https://wasla.todiai.com/docs/guides/silent-and-data/)
- [Deep links and notification taps](https://wasla.todiai.com/docs/guides/deep-links/)
- [Cleaning dead tokens](https://wasla.todiai.com/docs/guides/cleaning-tokens/)
- [Testing pushes](https://wasla.todiai.com/docs/guides/testing/)

The documentation is available in English and Arabic.

## When you do not need Wasla

If your app does not target Huawei devices, Firebase alone already covers Android and iOS. Wasla earns its
place when you want Huawei users too, one Android build for both stores, or one server API for every provider.

## Roadmap

- **Now (0.1):** Flutter, native Android, native Swift, and Node.js, PHP, Python and Go servers
- **Next:** Web Push, a background data handler in Dart
- **Later:** React Native, HarmonyOS NEXT

## Contributing and support

- Questions and ideas: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new), see [SECURITY.md](SECURITY.md)
- Code: read [CONTRIBUTING.md](CONTRIBUTING.md). Every change goes through a pull request, and CI tests all seven packages.
- Community: [Code of Conduct](CODE_OF_CONDUCT.md)
- Email: [contact@todiai.com](mailto:contact@todiai.com)

## License

Apache-2.0, free for personal and commercial use. If you ship Wasla, keep the credit from the
[NOTICE](NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
