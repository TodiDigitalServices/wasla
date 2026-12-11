# Wasla for native iOS and macOS

APNs with the same registration shape and server API as Wasla on Android and Flutter. No Firebase needed.

## Install

Xcode: **File > Add Package Dependencies**, enter `https://github.com/TodiDigitalServices/wasla`, add the
`Wasla` library. Or in `Package.swift`:

```swift
.package(url: "https://github.com/TodiDigitalServices/wasla", from: "0.1.0")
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

See [`Sample/`](Sample/) for an app that runs on both iPhone and Mac. License: Apache-2.0.
