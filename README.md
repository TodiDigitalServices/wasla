<p align="center">
<img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="120">
</p>

# Wasla · 

**One API to deliver push notifications to every device.** Open source, self-hosted, no middleman.

> *Wasla* (واصلة) is Arabic for "it arrived." Your notification gets there, whatever the device.

Wasla picks the right push channel for each device at runtime:

| Device | Channel |
|---|---|
| Android with Google Play services | Firebase Cloud Messaging (FCM) |
| Huawei / Honor without Google services | Huawei HMS Push Kit |
| iPhone, iPad, Mac | Apple Push Notification service (APNs) |

One Android build works on both Google Play and Huawei AppGallery. Every client returns the same
registration, `{ "provider": "fcm" | "hms" | "apns", "token": "...", "env"?: "sandbox" | "production" }`,
and every server SDK accepts it as-is.

## Packages

### In the app

| Platform | Install | Folder |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [`flutter/`](flutter/) |
| Android native (Kotlin / Java) | `implementation("com.github.TodiDigitalServices:wasla:v0.1.1")` via JitPack | [`android/`](android/) |
| iOS / macOS native (Swift) | Swift Package Manager: `https://github.com/TodiDigitalServices/wasla` | [`apple/`](apple/) |

### On your server

| Language | Install | Folder |
|---|---|---|
| Node.js | `npm install @todiai/wasla` | [`server-node/`](server-node/) |
| PHP (Laravel, Symfony, plain PHP) | `composer require todiai/wasla` | [`server-php/`](server-php/) |
| Python (FastAPI, Django, scripts) | `pip install todiai-wasla` | [`server-python/`](server-python/) |
| Go | `go get github.com/TodiDigitalServices/wasla/server-go` | [`server-go/`](server-go/) |

## How it works

```dart
// In the app (Flutter)
final reg = await Wasla.init();          // { provider, token, env? }
await myApi.saveDevice(reg.toJson());    // store it on your server
Wasla.onMessage.listen((msg) { ... });
Wasla.onOpened.listen((msg) { ... });
```

```js
// On your server (Node.js)
import { Wasla } from "@todiai/wasla";
const wasla = new Wasla({ fcm, hms, apns });   // your own credentials
await wasla.send(device, { title: "Your order arrived", body: "..." });
```

```php
// On your server (PHP)
$wasla = new Wasla(fcm: new FcmProvider('service-account.json'), hms: new HmsProvider($appId, $secret));
$result = $wasla->send($device, ['title' => 'Your order arrived', 'body' => '...']);
```

## When you do not need Wasla

If your app does not target Huawei devices, Firebase alone already covers Android and iOS. Wasla earns its
place when you want Huawei users too, one Android build for both stores, or one server API for every provider.

## Roadmap

- **v0.1:** Flutter (Android FCM + HMS, iOS + macOS APNs), native Android, native Swift, Node.js, PHP, Python and Go servers
- **Next:** Web Push, background data handler in Dart
- **Later:** React Native, HarmonyOS NEXT

## License and attribution

Apache-2.0. Free for commercial and personal use. If you ship Wasla, keep the [NOTICE](NOTICE) file's credit
in your open-source licenses screen or documentation, as the license requires.

Website: [wasla.todiai.com](https://wasla.todiai.com) · Made by [Todi](https://github.com/TodiDigitalServices).
