<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for Android</h1>

<p align="center">
  <b>One build for Google Play and Huawei AppGallery: FCM or Huawei Push Kit, picked at runtime.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/android/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://jitpack.io/#TodiDigitalServices/wasla"><img src="https://jitpack.io/v/TodiDigitalServices/wasla.svg" alt="JitPack"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

One API for push on Android: **FCM** on devices with Google Play services, **Huawei Push Kit** on Huawei and
Honor devices without them. One APK/AAB for Google Play and AppGallery.

Needs Android 7 (API 24) or newer. Works in apps built with Kotlin 2.1 and newer.

## Install (JitPack)

```kotlin
// settings.gradle.kts
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
        maven { url = uri("https://jitpack.io") }
        maven { url = uri("https://developer.huawei.com/repo/") } // only if you enable Huawei
    }
}

// app/build.gradle.kts
dependencies {
    implementation("com.github.TodiDigitalServices:wasla:v0.1.2")
    implementation("com.huawei.hms:push:6.13.0.302") // optional: enables Huawei Push Kit
}
```

Add `google-services.json` (Firebase) as usual. For Huawei, apply the AppGallery Connect plugin or add
`<meta-data android:name="com.huawei.hms.client.appid" android:value="appid=YOUR_APP_ID"/>`.

## Use

```kotlin
class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Wasla.setListener(object : WaslaListener {
            override fun onToken(registration: WaslaRegistration) = api.saveDevice(registration.toJson())
            override fun onMessage(message: WaslaMessage) { /* app in foreground */ }
            override fun onOpened(message: WaslaMessage) { /* user tapped a notification */ }
        })
        Wasla.initialMessage(this)?.let { openScreen(it.data) }   // launched by a tap
        Wasla.requestPermission(this)                              // Android 13+

        lifecycleScope.launch {
            val registration = Wasla.init(this@MainActivity)       // null: no push channel on this device
            registration?.let { api.saveDevice(it.toJson()) }     // {"provider":"fcm"|"hms","token":"..."}
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        Wasla.handleNewIntent(intent)
    }
}
```

Java and callback code can use `Wasla.init(context, (registration, error) -> { ... })`.

## How the provider is chosen

1. Google Play services usable and Firebase configured: **FCM**.
2. Otherwise a Huawei or Honor device with HMS Core, and `com.huawei.hms:push` in the app: **HMS**.
3. Otherwise: none (`init` returns null).

The library never asks the user to install HMS Core.

See [`sample/`](https://github.com/TodiDigitalServices/wasla/tree/main/android/sample) for a complete app.

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/android/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/android/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
