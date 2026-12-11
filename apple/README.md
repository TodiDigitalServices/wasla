<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for iOS and macOS</h1>

<p align="center">
  <b>APNs registration in Swift, with the same device shape as every other Wasla client.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/ios/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://github.com/TodiDigitalServices/wasla/releases"><img src="https://img.shields.io/badge/SwiftPM-compatible-orange" alt="Swift Package Manager"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

APNs with the same registration shape and server API as Wasla on Android and Flutter. No Firebase needed.

Needs iOS 13 or macOS 10.15, and newer.

## Install

Xcode: **File > Add Package Dependencies**, enter `https://github.com/TodiDigitalServices/wasla`, add the
`Wasla` library. Or in `Package.swift`:

```swift
.package(url: "https://github.com/TodiDigitalServices/wasla", from: "0.1.2")
```

Turn on the **Push Notifications** capability for your target.

## Use

```swift
import Wasla

final class AppDelegate: NSObject, UIApplicationDelegate {
  func application(_ app: UIApplication,
                   didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
    Wasla.shared.start(launchOptions: options)
    return true
  }
  func application(_ app: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken token: Data) {
    Wasla.shared.didRegister(deviceToken: token)
  }
  func application(_ app: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
    Wasla.shared.didFailToRegister(error: error)
  }
}

// Anywhere on the main actor
Wasla.shared.onMessage = { message in /* app in foreground */ }
Wasla.shared.onOpened = { message in /* user tapped a notification */ }
let registration = try await Wasla.shared.register()   // asks permission, returns {provider, token, env}
try await api.saveDevice(registration.toJSON())
```

On macOS use `NSApplicationDelegate` and the same three calls. `env` is `sandbox` for development-signed
builds and `production` for App Store, TestFlight and Developer ID builds; pass it to the server as-is.

See [`Sample/`](https://github.com/TodiDigitalServices/wasla/tree/main/apple/Sample) for an app that runs on both iPhone and Mac.

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/apple/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/apple/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
