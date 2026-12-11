# Wasla · واصلة

**One API to deliver push notifications to every device.** Open source, self-hosted, no middleman.

> *Wasla* (واصلة) is Arabic for "it arrived." Your notification gets there, whatever the device.

Wasla picks the right push channel for each device at runtime:

| Device | Channel |
|---|---|
| Android with Google Play services | Firebase Cloud Messaging (FCM) |
| Huawei (no Google services) | Huawei HMS Push Kit |
| iPhone / iPad | Apple Push Notification service (APNs) |

One Android build works on both Google Play and Huawei AppGallery.

## Packages

| Package | Install | Folder |
|---|---|---|
| Flutter plugin | `flutter pub add wasla` | [`flutter/`](flutter/) |
| Node.js server SDK | `npm install wasla` | [`server-node/`](server-node/) |

## How it works

```dart
// In the app
final reg = await Wasla.init();          // { provider: "fcm" | "hms" | "apns", token: "..." }
await myApi.saveDevice(reg);             // store it on your server
Wasla.onMessage.listen((msg) { ... });
Wasla.onOpened.listen((msg) { ... });
```

```js
// On your server
import { Wasla } from "wasla";
const wasla = new Wasla({ fcm, hms, apns });   // your own credentials
await wasla.send(device, { title: "Your order arrived", body: "..." });
```

## Roadmap

- **v1:** Flutter (Android FCM + HMS, iOS APNs) and the Node.js server SDK
- **Next:** macOS, Web Push
- **Later:** React Native, HarmonyOS NEXT

## License

Apache-2.0 · Made by [Todi](https://github.com/TodiDigitalServices)
