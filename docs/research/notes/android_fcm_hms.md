# Android client side of Todi Push: FCM + HMS Push Kit in one build (as of Dec 2026)

Scope: Android only. Covers packaging, Google Play and AppGallery acceptance, runtime provider choice, HarmonyOS NEXT impact, and the status of HMS Push Kit and the Flutter plugins. Research date: 2026-12-11. Older information is marked with its date.

## 1. Can one APK/AAB include both firebase-messaging and com.huawei.hms:push? Build conflicts?

### Takeaway
Yes. Several commercial push SDKs (Pushwoosh, OneSignal, AppMetrica, Synerise) ship a single-artifact mode that bundles both SDKs and picks one at runtime. I found no hard build conflict between the two SDKs. The friction comes from the Huawei Gradle plugin (agcp) and the agconnect-services.json setup, plus the usual AGP 8/9 upgrade work.

### Cited Findings
- Pushwoosh documents an app with the pushwoosh-huawei module integrated, where the SDK still routes through FCM when GMS is available. Both providers live in one build. — [Pushwoosh help (search snippet; page returns 403 to fetchers)](https://help.pushwoosh.com/hc/en-us/articles/36024403609117-Huawei-HMS-vs-FCM-GMS-Co-existence-and-Prioritization)
- OneSignal, Yandex AppMetrica and Synerise each document running FCM and HMS side by side. OneSignal's rule is that a provider counts as available only if both the library and the device service APK are present. — [OneSignal docs (search snippet)](https://documentation.onesignal.com/docs/handling-multiple-push-providers); [AppMetrica](https://appmetrica.yandex.com/docs/en/sdk/android/push/android-other-push-services-settings.md); [Synerise Flutter Huawei integration](https://hub.synerise.com/developers/mobile-sdk/installation-and-configuration/huawei-integration/flutter)
- The official AGConnect Flutter setup adds the `com.huawei.agconnect:agcp` classpath (e.g. 1.4.2.301) from Huawei's Maven repository (developer.huawei.com/repo) and applies `com.huawei.agconnect`. An HMS Flutter issue shows agcp failing with "com.android.tools.build:gradle is no set in the build.gradle file", which happens when the AGP classpath isn't declared the legacy way. That breaks easily with the newer Flutter plugin DSL. — [HMS-Core/hms-flutter-plugin issue #398 mirror](https://github-users.yhajoa.workers.dev/HMS-Core/hms-flutter-plugin/issues/398)
- The agcp versions cited in Google-policy complaints were `agcp:1.4.2.301` and `agcp:1.5.2.300`. — [hms-flutter-plugin #175](https://github.com/HMS-Core/hms-flutter-plugin/issues/175)
- Flutter is moving Android builds to AGP 9 and the AGP public Variant API. That affects legacy Gradle plugins applied with `apply plugin:`. — [Flutter: migrate to AGP 9](https://docs.flutter.dev/release/breaking-changes/migrate-to-agp-9); [Flutter Gradle Plugin Variant API](https://docs.flutter.dev/release/breaking-changes/flutter-gradle-plugin-variant-api.md)
- huawei_push 6.14.0+300 (about Nov 2025) moved to AGP 8.3.1, Gradle 8.4.0 and targetSdk 34, added 16 KB page-size support and cleaned up the manifest. 6.15.0+300 (about Jun 2026) migrated to Android 16: exact-alarm permission with an inexact fallback, updated PendingIntent flags, and a non-exported receiver. — [huawei_push changelog](https://pub.dev/packages/huawei_push/changelog)
- A low-reliability 2026 blog says both Firebase and HMS declare auto-init ContentProviders and Services and suggests manifest merge rules. I did not verify it. — [coldfusion-example blog, Mar 2026](https://coldfusion-example.blogspot.com/2026/03/how-to-resolve-flutter-hms-core-plugin.html)
- In 6.14.0, the Huawei Push-FCM Proxy SDK was split out of the Push Kit Flutter plugin into its own plugin. — [huawei_push changelog via search](https://pub.dev/packages/huawei_push/changelog)

### Inferences
- A single AAB is technically feasible. The Firebase services and HMS `HmsMessageService` are separate components with different intent actions, so there are no class or manifest collisions under normal setups.
- The agcp Gradle plugin is optional at runtime. The HMS SDK can read app_id from agconnect-services.json, or from a `com.huawei.hms.client.appid` meta-data entry. For a library, a Todi Push Gradle snippet or a manifest placeholder is probably more robust than requiring the agcp plugin, given the AGP 9 migration. Confirm against current Huawei docs.
- `huawei_push` declares a dependency on `com.huawei.hms:push`, which pulls in `hms:base` and the HMS availability module transitively. That base module is what Google flagged in 2022 (section 2), so pin recent versions.

### Gaps
- I could not load Huawei's current Push Kit SDK version-history page (it renders client-side), so the latest native `com.huawei.hms:push` version and date are unconfirmed. The Flutter plugin 6.13.0+300 references SDK 6.13.0.300.
- I did not confirm huawei_push's minSdk (Push Kit historically required API 19+, and later versions may need 21). firebase_messaging's minSdk is not on the pub.dev page I fetched.
- I found no verified report of agcp working, or failing, under AGP 9.

## 2. Google Play policy: rejections/flags for apps containing the HMS SDK; recommended approach

### Takeaway
There is a real, documented episode from 2022-2023. Google sent Device and Network Abuse notices to apps that bundled HMS Core SDK versions able to prompt or download the HMS Core APK, then rejected updates after 120 days. Huawei fixed this by removing the install-prompt capability from the Kits in mid-2022, and it tells developers not to ship the HMS Core Installer SDK on Google Play. I found no 2025-2026 reports of rejections for plain, current HMS Push SDK use. Many apps and SDKs ship dual builds on Play. Huawei's own tutorials lean toward product flavors.

### Cited Findings
- Google's notice quoted the Device and Network Abuse policy. It says an app "may not modify, replace, or update itself using any method other than Google Play's update mechanism" and may not download executable code from outside Google Play. It gave a 120-day deadline. Opened Mar 17 2022, and the issue is still open. A Nov 2023 comment reports the same notice. — [hms-flutter-plugin #175](https://github.com/HMS-Core/hms-flutter-plugin/issues/175)
- Jul 7 2022: the Huawei maintainer said the Push, Account, Ads, IAP, Location, Map, Base (HMS Availability) and other plugins were updated to remove the capability to prompt users to install HMS Core. Developers were told to check all testing tracks, including paused ones, for old SDKs. — [#175](https://github.com/HMS-Core/hms-flutter-plugin/issues/175)
- Jun 2022 (#193): a "non-compliant version of Huawei Mobile Services SDK" rejection hit an app from Jordan/MENA (ArabiaWeather) that used huawei_push ^6.3.0+304 and others. Huawei said it was fixed in the latest kit versions. The reporter still saw an "install HMS Core" dialog on Google-only phones after updating. — [hms-flutter-plugin #193](https://github.com/HMS-Core/hms-flutter-plugin/issues/193)
- A separate Play warning about an implicit PendingIntent was fixed by Push SDK 6.3.0.302+. — [#175](https://github.com/HMS-Core/hms-flutter-plugin/issues/175)
- Huawei's own docs say: if you plan to release on Google Play, do not integrate the HMS Core Installer SDK, because the app may be rejected. — [Huawei: Integrating the HMS Core Installer SDK](https://developer.huawei.com/consumer/en/doc/hmscore-common-Guides/integrate-sdk-installer-0000001271165922)
- huawei_push 6.7.0+300 added HMS Core Installer integration. That is risky for a Play build, so check that it is not on by default. — [huawei_push changelog](https://pub.dev/packages/huawei_push/changelog)
- Other ecosystems were hit too: transistorsoft flutter_background_geolocation ("App rejected by Google Play because of Huawei HMS SDK") and the HMS Cordova plugin. A Huawei forum thread says updating hms.base and hms.ads fixed it. — [transistorsoft #999](https://github.com/transistorsoft/flutter_background_geolocation/issues/999); [hms-cordova-plugin #81](https://github.com/HMS-Core/hms-cordova-plugin/issues/81); [Huawei forum](https://forums.developer.huawei.com/forumPortal/en/topic/0201832414407420022)
- Flavors approach: Notificare uses a Google flavor with FCM and a Huawei flavor with HMS, so "HMS dependencies won't be loaded in the GMS APK". Huawei developer blogs show the same pattern for Push Kit. — [Notificare blog, Feb 2021](https://notificare.com/blog/2021/02/19/Managing-Google-and-Huawei-Differences-with-Flavours/); [Huawei Developers Medium: build variants](https://medium.com/huawei-developers/guide-to-implement-mobile-services-from-different-providers-in-single-codebase-build-variants-b3610fb77fec)

### Inferences
- Policy risk for a single AAB on Play is now low but not zero. The trigger was the HMS Core APK install/update prompt (self-update / out-of-store install), not push. Todi Push should (a) require current huawei_push (6.15.x) and the transitive hms:base, (b) never call HMS update-resolution APIs such as `HuaweiApiAvailability.resolveError` or the installer on Play builds, and (c) document this clearly.
- Recommended design for a library: support both. A single-artifact default with runtime selection is the easiest for Flutter users. Also offer an opt-out, such as a Gradle property or a separate Dart package `todi_push_hms`, so apps that want a Play build with zero HMS code can exclude it. This mirrors how OneSignal and Pushwoosh ship the Huawei module as optional.

### Gaps
- I found no concrete 2024-2026 Play rejection reports for current HMS Push SDKs. The absence of reports is weak evidence of no issue.
- I could not read Google's notice text from #193 (it is an image).

## 3. Huawei AppGallery review of apps that include GMS/Firebase

### Takeaway
I found no Huawei policy or credible report that AppGallery rejects apps for containing GMS or Firebase libraries. The practical requirement is that core functions work on devices without GMS. Firebase SDKs that need Play services (FCM, Play Integrity, Play Billing) fail silently or degrade there.

### Cited Findings
- A migration guide recommends scanning for `com.google.android.gms`, `com.google.firebase` and `billingclient`, and sorting them by whether they work without Play services. Play In-App Review, In-App Updates and Play Integrity do not work on Huawei devices without GMS. — [Capgo: publish Capacitor app on AppGallery](https://capgo.app/blog/publish-capacitor-app-on-huawei-appgallery/)
- Google publishes which Firebase SDKs require, recommend, or don't need Play services. — [Firebase: dependencies on Google Play services](https://firebase.google.com/docs/android/android-play-services)
- The standard approach in Huawei-oriented guides is a runtime check with GoogleApiAvailability, falling back to HMS Kits. — [Medium: Full Device Coverage with HMS](https://medium.com/huawei-developers/full-device-coverage-with-hms-2cc1dfb1d06e); [Medium: Top five points to support HMS](https://medium.com/atonomik/top-five-points-support-huawei-mobile-services-in-android-app-9396c3e7b1e5)

### Inferences
- A single AAB with both SDKs should pass AppGallery review, provided push and other core flows work on a GMS-less Huawei device. A reviewer would most likely flag broken features, a "Google Play services required" dialog, or Play-only payment, not the presence of FCM code.
- Firebase init (`Firebase.initializeApp`) itself does not need GMS. Only FCM token retrieval does, so Todi Push must not call `FirebaseMessaging.getToken()` on GMS-less devices to avoid errors or log noise.

### Gaps
- I did not obtain Huawei's current App Review Guidelines text. The developer.huawei.com/consumer/en/doc/app/50106 page appeared in search but was not fetched.

## 4. Runtime detection and priority logic

### Takeaway
Industry practice: prefer FCM whenever GMS reports SUCCESS. Use HMS only when GMS is unavailable, HMS Core is available, and the HMS Push classes are bundled. Some SDKs also require a Huawei or Honor manufacturer. Re-evaluate at each cold start, because users can install or remove GMS or HMS.

### Cited Findings
- Pushwoosh: if GoogleApiAvailability reports GMS available, it routes through FCM even if the Huawei module is integrated. It re-evaluates the gateway at each cold start and does not cache it. — [Pushwoosh co-existence article (search snippet)](https://help.pushwoosh.com/hc/en-us/articles/36024403609117-Huawei-HMS-vs-FCM-GMS-Co-existence-and-Prioritization)
- Pushwoosh's newer multi-level check requires: manufacturer or brand Huawei or Honor, HMS Core available, GMS unavailable, and HMS Push Kit classes present. They added it because Xiaomi, OnePlus and Pixel devices were misidentified as Huawei when the check was HMS-only (HMS Core can be installed on non-Huawei phones). — [Pushwoosh: devices incorrectly identified as Huawei (search snippet; 403 on fetch)](https://help.pushwoosh.com/hc/en-us/articles/29716226253853-Why-are-my-Android-devices-e-g-Xiaomi-OnePlus-Google-Pixel-being-incorrectly-identified-as-Huawei-devices)
- OneSignal: a provider is available only if both the library and the device service APK are present. — [OneSignal docs (search snippet)](https://documentation.onesignal.com/docs/handling-multiple-push-providers)
- Flutter helper packages exist: `google_huawei_availability` 1.4.0 and a Cordova plugin named "check-huawei-services-google-priority". — [pub.dev google_huawei_availability](https://pub.dev/packages/google_huawei_availability); [npm cordova-plugin-check-huawei-services-google-priority](https://npmjs.com/package/cordova-plugin-check-huawei-services-google-priority)
- Many Huawei models launched before the 2019 US ban have both GMS and HMS. — [Wikipedia: Huawei Mobile Services](https://www.wikipedia.org/wiki/Huawei_Mobile_Services)
- Honor: after the Nov 2020 sale, Honor regained GMS. The Honor 50 series (2021) was the first, with launches planned in Saudi Arabia, the UK and others. Honor did not commit to adding GMS to older Honor devices. — [GSMArena: Honor confirms GMS return](https://www.gsmarena.com/honor_confirms_its_coming_back_to_the_gms_family-news-49605.php); [The Register, May 2021](https://www.theregister.com/2021/05/24/honor_gms_tweet/)

### Inferences
Recommended Todi Push algorithm:
1. If `GoogleApiAvailability.isGooglePlayServicesAvailable(ctx) == SUCCESS`, use FCM. Also treat SERVICE_VERSION_UPDATE_REQUIRED as GMS present but outdated: prefer FCM, but don't show Google's resolution dialog automatically.
2. Otherwise, if the HMS Push classes are on the classpath and `HuaweiApiAvailability.getInstance().isHuaweiMobileServicesAvailable(ctx) == ConnectionResult.SUCCESS`, use HMS. Optionally gate on `Build.MANUFACTURER` being huawei or honor, which covers Honor phones from 2020-21 that have HMS and no GMS.
3. Otherwise report "none" and let the app fall back to polling or a WebSocket.
- Edge cases:
  - Pre-2019 Huawei phones with both services use FCM.
  - Honor devices after the split use FCM. Early Honor devices without GMS (2020-21, such as the Honor 30/V40 era) use HMS.
  - Non-Huawei phones with HMS Core sideloaded must not select HMS.
  - GMS installed later by the user via workarounds: GMS may report SUCCESS while FCM is broken because the device isn't certified. Consider a token-acquisition timeout, then fall back to HMS.
  - Tokens are provider-specific. The backend must store a (provider, token) pair and handle switches between providers.

### Gaps
- No official Huawei or Google doc prescribes this priority. It is industry convention, sourced from vendors.
- I found no data on how often uncertified "GMS installed" Huawei phones occur in Egypt or the Middle East.

## 5. HarmonyOS NEXT / HarmonyOS 5+ and reach to Huawei users

### Takeaway
HarmonyOS 5/6/7 (formerly NEXT) does not run Android APKs, so an Android Flutter app with Todi Push cannot reach those users. That needs a separate HarmonyOS (ArkTS/OpenHarmony-Flutter) build using HarmonyOS Push Kit (`@kit.PushKit`). For the Middle East and Egypt, this matters little today: Huawei's global phones, including the 2025 Pura 80 launched in Dubai, still ship Android-based EMUI 15 with HMS. HarmonyOS 5+ is essentially China-only on phones.

### Cited Findings
- Huawei says over 103 million devices ran HarmonyOS 5, 6 or 7 as of Dec 2 2026. It crossed 100 million in Nov 2026. The figure counts devices, not users or phones, and is Huawei's own claim. — [Ohsem.me, Dec 2026](https://ohsem.me/2026/12/harmonyos-hits-103-million-devices-12-million-developers-and-460-000-apps); [TechBarrista](https://www.techbarrista.com/harmonyos-103-million-devices/); [NetMag Global](https://www.netmagglobal.com/harmonyos-passes-103-million-devices-huawei-says/)
- A secondary report gives the trajectory: about 10M HarmonyOS 5 devices in late Jul 2025, 50M in spring 2026, 90M by late Sep 2026. More than 17,000 HarmonyOS apps are offered outside China. — [TechBarrista](https://www.techbarrista.com/harmonyos-103-million-devices/)
- HarmonyOS NEXT is found almost exclusively on Huawei devices, and HarmonyOS 5 is the Android-free line released since Oct 2024. — [Wikipedia: HarmonyOS 5](https://en.wikipedia.org/wiki/HarmonyOS_5); [Wikipedia: HarmonyOS](https://en.wikipedia.org/wiki/HarmonyOS)
- The global Pura 80 runs EMUI 15, not HarmonyOS, and relies on EMUI/Android for app requirements. As of Jul 13 2025, Huawei had "no roadmap" for its own OS on overseas phones. — [Huawei Central, Jul 2025](https://www.huaweicentral.com/global-huawei-pura-80-series-runs-emui-15-and-not-harmonyos-psa/)
- EMUI 15 is described as HarmonyOS 4.3-like on AOSP 12, and the Pura 80 global launch was in Dubai (Jul 2025). — [Baidu Baike: EMUI 15](https://baike.baidu.com/en/item/EMUI%2015/3393942)
- As of Oct 2026, EMUI 15.0.0.187 updates were still rolling to the Pura 80 Pro and Pura 70. Huawei intends to bring HarmonyOS to overseas phones, but reports say that is years away. HarmonyOS is already on overseas wearables and tablets. — [Huawei Central, Oct 2026](https://www.huaweicentral.com/huawei-pura-80-and-pura-70-get-october-2026-emui-update/)
- HarmonyOS Push Kit uses ArkTS `pushService.getToken()` from `@kit.PushKit`, with client_id configured in module.json5. Third-party push vendors (Alibaba Cloud EMAS, Tencent) register this token as a vendor channel. — [DEV: Push in HarmonyOS NEXT](https://dev.to/flfljh/integrating-push-notification-services-in-harmonyos-next-4meo); [Alibaba Cloud HarmonyOS SDK](https://help.aliyun.com/en/document_detail/2803620.html); [Alibaba vendor channels](https://help.aliyun.com/en/document_detail/2803626.html)
- Flutter on HarmonyOS uses the OpenHarmony Flutter fork with ArkTS plugins over MethodChannel. — [DEV: Use ArkTS to develop Flutter Harmony plugins](https://dev.to/shaohushuo/harmonyos-flutter-practice-06-use-arkts-to-develop-flutter-harmony-plugins-1fg8)

### Inferences
- For a MENA/Egypt-focused v1, Android HMS Push Kit covers essentially all Huawei phones sold there since 2019, including new 2025-2026 global flagships. A HarmonyOS 5+ (ohos) backend can be a later phase, and is needed only for Chinese-market users.
- HarmonyOS Push Kit is a different SDK and API from Android HMS Push. Its server API is related, since both run on AppGallery Connect/Push Kit server v3, but the client integration needs ArkTS code and a separate .app/HAP build.

### Gaps
- I found no independent (Counterpoint, Canalys, StatCounter) share of Huawei devices on Android-based EMUI/HarmonyOS 4 versus HarmonyOS 5+, globally or in Egypt/MENA.
- I did not confirm whether the Mate 80 or nova 14/15 global units ship EMUI. The nova 14 went international in 2025 per GSMArena, but I did not verify which OS.
- I did not verify whether HarmonyOS 5 Push Kit server APIs are wire-compatible with the HMS Push server v1/v2 endpoints.

## 6. HMS Push Kit status (2025-2026) and the huawei_push Flutter plugin

### Takeaway
HMS Push Kit is still maintained. The Flutter plugin `huawei_push` receives roughly one or two releases per year, the latest being 6.15.0+300 (about Jun 2026) with an Android 16 migration. Its SDK constraint is Dart >=2.12, so it is null-safe and should resolve under Dart 3, but releases are infrequent. Data-message delivery when the app is killed is the long-standing weak point. Notification messages are shown by the system, and data messages are unreliable after the process is killed.

### Cited Findings
- Release cadence: 6.15.0+300 about 6 months ago (around Jun 2026), 6.14.0+300 about 13 months ago (around Nov 2025), 6.13.0+300 about 17 months ago (around Jul 2025), 6.12.0+303 about 23 months ago, 6.11.0+300 about 3 years ago. All require minimum Dart SDK 2.12. — [pub.dev huawei_push versions](https://pub.dev/packages/huawei_push/versions)
- 6.15.0+300: Android 16 migration (exact alarm permission with inexact fallback, PendingIntent flags, non-exported receiver). 6.14.0+300: 16 KB pages, AGP 8.3.1, targetSdk 34. 6.13.0+300: Push SDK 6.13.0.300. — [huawei_push changelog](https://pub.dev/packages/huawei_push/changelog)
- 5.0.2+301 added `registerBackgroundMessageHandler` for data messages in the background or killed state. `Push.getToken()` emits the token via the Token Stream, not as a return value. — [huawei_push docs](https://pub.dev/documentation/huawei_push/latest/); [5.0.2+301 changelog](https://pub.dev/packages/huawei_push/versions/5.0.2+301/changelog)
- Known issue: the foreground `onMessageReceivedStream` works, but the background handler fails for some users. The workaround is pairing with a local-notification plugin. This was reported on 5.x; I found no 6.x status. — [Lightrun mirror of hms-flutter-plugin issue](https://lightrun.com/answers/hms-core-hms-flutter-plugin-backgroundmessagecallback-not-working-on-huawei-push-plugin); [SO: receive Huawei push in Flutter when killed](https://kiwix.lema.org/stackoverflow.com_en_all_2023-11/questions/67629477/how-to-receive-huawei-push-in-flutter-when-app-is-killed)
- Huawei: notification messages are displayed by the system and `onMessageReceived` is not called. Data messages go to `HmsMessageService.onMessageReceived`. — [Huawei: receiving messages](https://developer.huawei.com/consumer/en/doc/HMSCore-Guides/android-basic-receivemsg-0000001087370610); [HmsMessageService reference](https://developer.huawei.com/consumer/en/doc/HMS-References/push-HmsMessageService-cls)
- Community reports say data messages cannot reach the app after its process is killed, because Push Kit doesn't relaunch stopped apps to save power. Huawei notes data-message delivery depends on system restrictions and the app's background state. — [SO 64237657](https://kaweah.freedombox.rocks/kiwix/content/stackoverflow.com_en_all_2023-11/questions/64237657/hms-push-plugin-how-to-receive-data-message-when-the-app-is-in-killed-state); [SO 65857917](https://kaweah.freedombox.rocks/kiwix/content/stackoverflow.com_en_all_2023-11/questions/65857917/huawei-pushkit-notifications-doesn-t-appear-when-app-is-killed-or-in-backgroun); [Huawei Developers Medium (RN Push part 2)](https://medium.com/huawei-developers/sending-push-notifications-on-react-native-with-huawei-push-kit-plugin-part-2-846854ff73bb)
- GetStream's Android SDK still maintains a Huawei Push Kit provider for incoming calls, a sign of ongoing industry support. — [GetStream: Huawei push provider](https://getstream.io/video/docs/android/advanced/incoming-calls/push-providers/huawei.md)

### Inferences
- Todi Push should default to notification messages, or notification plus data, for user-visible alerts on HMS. Treat data-only messages as best-effort, especially when the app is killed. Document that HMS notification messages need a notification channel and classification category (Huawei's message classification/self-classification rights affect quotas), and verify the details against current Huawei docs.
- Wrapping `huawei_push` adds a dependency on Huawei's slow plugin cadence. An alternative is calling the native `com.huawei.hms:push` SDK directly from Todi Push's own Kotlin code. That gives control over the manifest, background handling, and the absence of installer prompts.

### Gaps
- I could not load Huawei's native Push Kit version change history or release notes (client-rendered page). The latest native SDK version and date (2025-2026) are unconfirmed.
- I did not review the current open-issue count or recent activity on the HMS-Core/hms-flutter-plugin GitHub repo.
- I found no official Huawei statement on high-priority data message rights or quotas in 2026.

## 7. FCM Android side: firebase_messaging status and background handler

### Takeaway
firebase_messaging is actively maintained. Version 17.1.0 was published about 24 days before 2026-12-11 (around mid-Nov 2026). It is the de facto Flutter FCM client, and the Android side is mature.

### Cited Findings
- Latest version 17.1.0, published about 24 days ago. Its pub.dev page adds an iOS UIScene note (`configureNotificationCenterDelegate`). — [pub.dev firebase_messaging](https://pub.dev/packages/firebase_messaging)
- FCM notification payloads do not trigger `onMessageReceived` while the app is in the background. The system tray displays them. — [Bird/Pusher Beams explainer](https://docs.bird.com/pusher/beams/beams/publishing/why-dont-fcm-notifications-trigger-onmessagereceived-when-in-the-background-state)

### Inferences
- Unverified in this session, from general FlutterFire knowledge: the Android background handler (`FirebaseMessaging.onBackgroundMessage`) must be a top-level or static function annotated `@pragma('vm:entry-point')`, and runs in a separate isolate. Data messages are not delivered to force-stopped apps. Both match HMS behavior, so Todi Push can expose one unified background-handler contract for both providers.
- Todi Push's FCM path should depend on firebase_messaging (^17) rather than reimplementing it. Its HMS path needs equal handler semantics: a top-level function plus a separate isolate.

### Gaps
- I did not retrieve firebase_messaging's minSdk, the Dart constraint of 17.x, or the official background-handler docs text. See https://firebase.google.com/docs/cloud-messaging/flutter/receive.
