# Wasla for native Android

One API for push on Android: **FCM** on devices with Google Play services, **Huawei Push Kit** on Huawei and
Honor devices without them. One APK/AAB for Google Play and AppGallery.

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
    implementation("com.github.TodiDigitalServices:wasla:v0.1.0")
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

See [`sample/`](sample/) for a complete app. License: Apache-2.0, see [NOTICE](NOTICE).
