<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for Flutter</h1>

<p align="center">
  <b>One API for push notifications on Android, Huawei, iOS and macOS.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/flutter/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://pub.dev/packages/wasla"><img src="https://img.shields.io/pub/v/wasla?label=pub.dev" alt="pub.dev"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

Wasla picks the right channel at runtime:

| Device | Channel |
|---|---|
| Android with Google Play services | Firebase Cloud Messaging (FCM) |
| Huawei / Honor without Google services | Huawei HMS Push Kit |
| iPhone / iPad / Mac | APNs, directly (no Firebase needed) |

One Android build works on **Google Play and Huawei AppGallery**. Send from your own server with the
[Node.js](https://www.npmjs.com/package/@todiai/wasla), [PHP](https://packagist.org/packages/todiai/wasla),
[Python](https://pypi.org/project/todiai-wasla/) or [Go](https://pkg.go.dev/github.com/TodiDigitalServices/wasla/server-go) SDK:
no third-party service sits between you and your users.

## Install

```bash
flutter pub add wasla
```

Needs Android 7 (API 24), iOS 15 or macOS 12, and newer.

## Usage

```dart
import 'package:wasla/wasla.dart';

Future<void> setUpPush() async {
  // Picks FCM, HMS or APNs, asks for permission and returns the token.
  final reg = await Wasla.init();
  if (reg != null) await myApi.saveDevice(reg.toJson()); // {provider, token, env?}

  Wasla.onTokenRefresh.listen((reg) => myApi.saveDevice(reg.toJson()));
  Wasla.onMessage.listen((msg) => print('${msg.title}: ${msg.data}'));    // app in foreground
  Wasla.onOpened.listen((msg) => openScreen(msg.data));                   // user tapped a notification

  final initial = await Wasla.getInitialMessage();                         // app launched by a tap
  if (initial != null) openScreen(initial.data);
}
```

Store `reg.toJson()` on your server as-is and pass it to `wasla.send(device, message)` in any Wasla server SDK.

## Setup

### Android: Google devices (FCM)

1. Create a Firebase project and add your Android app.
2. Put `google-services.json` in `android/app/`.
3. Apply the Google services Gradle plugin in `android/app/build.gradle.kts`:
   ```kotlin
   plugins {
       id("com.google.gms.google-services")
   }
   ```
   and declare it in `android/settings.gradle.kts`:
   ```kotlin
   id("com.google.gms.google-services") version "4.6.0" apply false
   ```

### Android: Huawei devices (HMS), optional

Skip this section for a Google Play-only app: Wasla then ships no Huawei code at all.

1. Create the app in [AppGallery Connect](https://developer.huawei.com/consumer/en/service/josp/agc/index.html) and enable Push Kit.
2. Add the Huawei repository in `android/build.gradle.kts`:
   ```kotlin
   allprojects {
       repositories {
           google()
           mavenCentral()
           maven { url = uri("https://developer.huawei.com/repo/") }
       }
   }
   ```
3. Add Push Kit in `android/app/build.gradle.kts`:
   ```kotlin
   dependencies {
       implementation("com.huawei.hms:push:6.13.0.302")
   }
   ```
4. Give Wasla your AppGallery app id in `android/app/src/main/AndroidManifest.xml`, inside `<application>`:
   ```xml
   <meta-data
       android:name="com.huawei.hms.client.appid"
       android:value="appid=YOUR_APP_ID" />
   ```
   (Or apply the `com.huawei.agconnect` Gradle plugin with `agconnect-services.json`, which writes the same value.)
5. Add your app's SHA-256 signing fingerprint in AppGallery Connect, or Huawei will not issue tokens.

**How the choice is made:** FCM when Google Play services and Firebase are available. Otherwise HMS, but only on
Huawei/Honor devices with HMS Core and Push Kit linked. Otherwise `null` from `init()`.
Wasla never triggers the HMS Core install prompt, which Google Play has flagged in the past.

### iOS (APNs)

1. In Xcode, open `ios/Runner.xcworkspace`, select the Runner target, **Signing & Capabilities**:
   * add **Push Notifications**
   * add **Background Modes** and tick **Remote notifications** (needed for silent pushes)
2. Create an APNs key (.p8) at [developer.apple.com](https://developer.apple.com/account/resources/authkeys/list) for your server.

`reg.env` is `sandbox` for development builds and `production` for TestFlight / App Store builds; the server uses it
to pick the APNs host.

Wasla sets itself as the `UNUserNotificationCenter` delegate. If another plugin also does, only one of them receives
taps.

### macOS (APNs)

1. In Xcode, open `macos/Runner.xcworkspace`, select your team and add the **Push Notifications** capability.
2. That is all: Wasla handles the APNs callbacks itself. If your `AppDelegate` already implements
   `application(_:didRegisterForRemoteNotificationsWithDeviceToken:)`, call
   `WaslaPlugin.didRegister(deviceToken:)` from it.

Without a team and the capability, `Wasla.init()` returns an error saying the app has no push entitlement.

## What to expect

* **Visible notifications are reliable** on every platform, even when the app is closed.
* **Data-only (silent) messages are best effort.** iOS throttles them and drops them after a force-quit; Huawei does
  not wake a killed app for them. Use a visible notification for anything the user must see.
* `onMessage` fires while your app's process is running. A Dart handler for messages that arrive while the app is
  killed is planned for a later version.

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/flutter/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/flutter/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
