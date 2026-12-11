# Todi Push: feasibility beyond Android/iOS (Windows, macOS, Web, Linux, HarmonyOS NEXT)

Research date: 2026-12-11. Where a source is older or third-party, it is marked as such.

## Windows: WNS and the Windows App SDK push API

### Takeaway
Feasible with limits. WNS works for non-Store desktop apps in 2026 through the Windows App SDK push API with a Microsoft Entra ID (Azure AD) identity. Unpackaged apps (a plain `flutter build windows`) get pushes only while running. For the OS to wake a closed app, it must be MSIX-packaged (or packaged with external location), and its Package Family Name must be mapped to the Azure AppId by emailing Microsoft (processed weekly). FCM does not support Windows. One new Flutter plugin (awesome_notifications_wns 1.0.0, Dec 2026) wraps WNS.

### Cited Findings
- Windows App SDK push uses WNS "to send rich notifications to Windows apps using Azure App Registration identities". It supports raw notifications (consumed by the app, can wake a terminated process) and cloud toasts (`X-WNS-Type: wns/toast`, `Content-Type: text/xml`, toast XML payload). Page updated 2026-07-14. — [MS Learn: Push notifications overview](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/)
- Limitations: may not be supported for *self-contained* deployments or apps running elevated (admin). Apps must check `PushNotificationManager::IsSupported()` and fall back to a custom socket. "Microsoft reserves the right to disable or revoke apps from using push notifications." — [MS Learn overview](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/)
- Packaging matrix (quickstart updated 2026-11-20): MSIX-packaged and packaged-with-external-location apps need a COM activator in `Package.appxmanifest` and a PFN mapping. "Truly unpackaged" apps need neither but have "limited functionality". "Package identity is required for background delivery and COM activation." — [MS Learn: Push quickstart](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)
- PFN-to-AppId mapping requests go by email to Win_App_SDK_Push@microsoft.com and "are processed on a weekly basis". — [MS Learn quickstart](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)
- Identity setup: create an Entra ID App Registration, which must be **multi-tenant**. You need the Application (client) ID (Azure AppId), the Directory (tenant) ID, the Object ID of the service principal (passed to `CreateChannelAsync`), and a client secret. "We do NOT support using Windows App SDK push notifications with Microsoft Partner Center" (that is, this is not the old Store/UWP WNS credential path). — [MS Learn quickstart](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)
- Channel URIs "expire after 30 days. Request a fresh channel URI on every app launch." `CreateChannelAsync` retries for up to 15 minutes. The channel exposes `ExpirationTime`. — [MS Learn quickstart](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)
- Server send flow:
  1. Get a token with `POST https://login.microsoftonline.com/{tenantID}/oauth2/v2.0/token`, `grant_type=client_credentials`, `scope=https://wns.windows.com/.default`. The token's `expires_in` is about 86399 seconds (24 h).
  2. `POST` to the channel URI (for example `https://wns2-by3p.notify.windows.com/?token=...`) with `Authorization: Bearer`, `X-WNS-Type: wns/raw` (`Content-Type: application/octet-stream`) or `wns/toast` (`text/xml`).
  — [MS Learn quickstart](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)
- Flutter plugin **awesome_notifications_wns 1.0.0** (verified publisher carda.me, published about 3 days before 2026-12-11, Apache-2.0, Windows only):
  - Unpackaged apps "receive pushes while they run".
  - Push-to-start and delivery while closed are "packaged apps (MSIX) only", still in preview.
  - The app gets an Entra client ID. Tenant ID and secret stay on the server.
  - The `onChannel` callback returns a `WnsChannel` with its uri and expiration.
  — [pub.dev awesome_notifications_wns](https://pub.dev/packages/awesome_notifications_wns)
- Flutter plugin **wns_flutter 0.0.1** is very low adoption (about 98 downloads). Its channel URI feature is "Coming Soon". It requires package identity and fails with 0x80070490 under `flutter run`. — [pub.dev wns_flutter](https://pub.dev/packages/wns_flutter) (via search summary)
- `windows_notification` and `flutter_local_notifications_windows` are local-notification-only and do not provide push. — [pub.dev windows_notification](https://pub.dev/packages/windows_notification); [flutter_local_notifications_windows](https://pub.dev/packages/flutter_local_notifications_windows/changelog)
- FCM is not an option on Windows: firebase_messaging 17.1.0 lists Android, iOS, macOS and web only. — [pub.dev firebase_messaging](https://pub.dev/packages/firebase_messaging)

### Inferences
- Todi Push Windows provider:
  - Provider name: `wns`.
  - Token: the full channel URI (an HTTPS URL), plus its expiry timestamp.
  - Server credentials: tenantId, clientId, clientSecret. Cache the OAuth token for about 24 h.
  - Endpoint: the channel URI itself.
  - Payload: map to `wns/toast` XML for visible notifications, or `wns/raw` for data.
  - Re-register the token on every launch.
- The "self-hosted, no middleman" goal holds technically. However, each app developer must own an Entra app registration, and for background wake-up they must also go through Microsoft's weekly manual PFN mapping and ship MSIX. The docs should be explicit about this.
- A fallback for unsupported contexts (elevated, self-contained) is a Todi-run WebSocket/SSE channel or Web Push via UnifiedPush-style transport. Both work only while the app runs.

### Gaps
- No info found on WNS rate limits or per-channel quota for Windows App SDK apps in 2026.
- No independent confirmation of awesome_notifications_wns real-world stability. It is days old.

## macOS: APNs

### Takeaway
Fully feasible. macOS uses the same APNs service and the same HTTP/2 provider API (token-based .p8 auth) as iOS. FlutterFire `firebase_messaging` lists macOS as supported. Apps distributed outside the Mac App Store (Developer ID + notarized) can use push, but they need an explicit App ID with Push enabled, a Developer ID provisioning profile embedded, and the macOS-specific entitlement key `com.apple.developer.aps-environment` set to `production`. Developer ID support is reported by developers; I could not read the official capability matrix cell.

### Cited Findings
- firebase_messaging 17.1.0 (published about 24 days before 2026-12-11) supports Android, iOS, **macOS**, and web. — [pub.dev firebase_messaging](https://pub.dev/packages/firebase_messaging)
- Firebase's Flutter client setup for Apple ("iOS+"): enable push notifications and background modes in Xcode, upload an APNs auth key (.p8) with the key ID and team ID, and keep method swizzling on. — [Firebase: FCM Flutter client](https://firebase.google.com/docs/cloud-messaging/flutter/client)
- The macOS entitlement key is `com.apple.developer.aps-environment` (iOS: `aps-environment`). — [Apple Entitlement Key Reference (older archive doc)](https://developer.apple.com/library/content/documentation/Miscellaneous/Reference/EntitlementKeyReference/Chapters/EnablingLocalAndPushNotifications.html); [Apple: aps-environment](https://developer.apple.com/tutorials/data/documentation/bundleresources/entitlements/aps-environment.md)
- Xcode takes the entitlement from the provisioning profile. You must rebuild after installing a profile that has push. — [Apple TN2265 (legacy tech note)](https://developer.apple.com/library/mac/technotes/tn2265/_index.html)
- A developer reports a working release config: a Developer ID-signed Mac app with `aps-environment = production` and an embedded Developer ID provisioning profile with Push enabled. A build with `development` was rejected as "Invalid Code Signing Entitlements". — [Apple Developer Forums thread](https://developer.apple.com/forums/thread/786946); [forum thread 742531](https://developer.apple.com/forums/thread/742531)
- Apple publishes a macOS capability matrix by distribution type (ADP / Developer ID). The page lists "Push notifications", but the Developer ID column could not be extracted. — [Apple: Supported capabilities (macOS)](https://developer.apple.com/help/account/reference/supported-capabilities-macos)

### Inferences
- Todi Push can reuse its iOS APNs provider for macOS:
  - Provider `apns`, device token as hex.
  - Same `api.push.apple.com` endpoint.
  - Same `apns-topic` (the bundle ID).
  - The token must carry a platform tag only for analytics.
- No Flutter-side blocker. Either reuse `firebase_messaging` (FCM relays to APNs, which conflicts with the "no middleman" goal) or write a thin native macOS plugin that calls `NSApplication.registerForRemoteNotifications` and returns the raw APNs token. The latter fits the self-hosted model better.
- Push delivery to a non-running macOS app shows the notification via Notification Center. Silent/background data handling requires the app to be running (general Apple behaviour, not verified in sources here).

### Gaps
- Could not read the Developer ID cell for Push in Apple's capability table. Forum evidence says it works.
- App Sandbox interaction: no source found stating any extra sandbox entitlement beyond aps-environment.

## Web: Web Push (RFC 8030/8291/8292 + VAPID)

### Takeaway
Fully feasible on desktop browsers and Android. Feasible with limits on iOS/iPadOS: since 16.4, Safari supports push only for Home Screen web apps, with permission requested from a user gesture. Apple added "Declarative Web Push" (iOS/iPadOS 18.4, macOS 15.5), which needs no service worker and uses a JSON payload format. Web Push is a standard protocol, so a self-hosted Node server can send to every browser without FCM. Flutter web can use firebase_messaging (FCM web) or a small JS interop to `PushManager`.

### Cited Findings
- Push is supported in all modern browsers. Safari on iOS/iPadOS 16.4+ supports it only for Home Screen web apps. — [web.dev: Push notifications in all modern browsers](https://web.dev/blog/push-notifications-in-all-modern-browsers.md.txt); [Apple: Sending web push notifications in web apps and browsers](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers.md)
- On iOS, permission must be requested in response to a direct user gesture inside the installed web app. — [WebKit: Web Push for Web Apps on iOS and iPadOS (2023)](https://webkit.org/?p=13878)
- Third-party iOS browsers do not support push. Safari tabs do not get push. The iOS Simulator does not support web push. — [Baseweb docs](https://baseweb.readthedocs.io/en/latest/push-notifications.html) (third-party)
- iOS 16.4–18 requires the manifest `display: "standalone"`. From iOS 26, sites added to the Home Screen open as web apps by default. A "Don't Allow" answer is not re-promptable. — [OneSignal: Web push for iOS](https://documentation.onesignal.com/docs/en/web-push-for-ios) (vendor doc)
- Declarative Web Push (WebKit blog, 2025-03-27):
  - Testable on iOS 18.4, iPadOS 18.4 and the macOS 15.5 beta.
  - Subscriptions are possible via `window.pushManager` without a service worker.
  - Payload: JSON with top-level `"web_push": 8030` and a `notification` object (required `title` and `navigate` URL, optional `app_badge`).
  - Sending works "exactly as before". It is backwards compatible with service-worker handlers.
  - There is no silent-push revocation penalty.
  — [WebKit: Meet Declarative Web Push](https://webkit.org/?p=16535)
- Server-side standards: RFC 8030 (HTTP push), RFC 8291 (message encryption), RFC 8292 (VAPID). — [pub.dev unifiedpush docs](https://pub.dev/packages/unifiedpush)
- Node library `web-push` (web-push-libs) is the reference implementation. A 4.0.0 README exists on unpkg, and 3.6.7 added a CLI. The npm page could not be fetched (403), so the exact latest version and date are unverified. A TypeScript fork `web-push-neo` exists. — [GitHub web-push-libs/web-push](https://github.com/web-push-libs/web-push); [unpkg web-push@4.0.0 README](https://unpkg.com/web-push@4.0.0/README.md); [web-push-neo](https://github.com/ryoppippi/web-push-neo)
- firebase_messaging lists web as a supported Flutter platform (FCM web, which uses a VAPID key under the hood). — [pub.dev firebase_messaging](https://pub.dev/packages/firebase_messaging)

### Inferences
- Todi Push web provider:
  - Provider `webpush`.
  - Token: the PushSubscription JSON (`endpoint` URL + `keys.p256dh` + `keys.auth`).
  - Server: VAPID key pair (public key shipped to client) plus subject.
  - Endpoint: the subscription's `endpoint` (FCM, Mozilla autopush, Apple `web.push.apple.com`, etc.). The server never needs to know which browser vendor.
- Emit Declarative Web Push-compatible JSON by default (`web_push: 8030`) and ship a service worker that handles the same JSON. This covers Safari and others with one payload.
- The same Web Push sender code also serves UnifiedPush (Linux/Android-deGoogled), which is a big reuse win.
- iOS caveat for docs: web push on iPhone only works as an installed PWA. It is not a substitute for native APNs.

### Gaps
- Exact latest `web-push` npm version and last-release date (npm blocked the fetch).
- Firefox/Chrome payload-size limits were not researched here (about 4 KB is commonly cited, but not verified in this session).

## Linux: no native push

### Takeaway
Feasible with limits. Linux has no OS-vendor push service. The most standards-aligned option is UnifiedPush: a D-Bus distributor (e.g. KUnifiedPush) connected to a push server such as ntfy or NextPush, and the server sends standard Web Push. A Flutter plugin exists (`unifiedpush` 6.2.1 with Linux support, plus `unifiedpush_linux` 1.0.0). It requires the user to install a distributor. Without one, the only option is an in-app persistent WebSocket/SSE/MQTT connection, which works only while the app runs.

### Cited Findings
- `unifiedpush` 6.2.1 (about 15 days before 2026-12-11) supports Android and Linux.
  - Linux uses D-Bus via `LinuxOptions` (D-Bus name, storage, background flag).
  - The app can be started in the background with `--unifiedpush-bg` and skip `runApp`.
  - Users "need a separate distributor app installed".
  — [pub.dev unifiedpush](https://pub.dev/packages/unifiedpush)
- The server sends with any Web Push library (RFC 8030/8291/8292). VAPID is optional on most distributors but required by some. The app receives `pubKeySet` for encryption and decrypts automatically. — [pub.dev unifiedpush](https://pub.dev/packages/unifiedpush)
- `unifiedpush_linux` 1.0.0 is the Linux implementation and must not be used directly. — [pub.dev unifiedpush_linux](https://pub.dev/packages/unifiedpush_linux/score)
- The F-Droid "5 years of UnifiedPush" post (2026-01-08) names ntfy as the default recommended distributor, and KUnifiedPush as a Linux distributor compatible with ntfy or NextPush. — [F-Droid blog](https://f-droid.org/is/2026/01/08/unifiedpush-5-years.html)
- An older GNOME Discourse thread notes the lack of Linux distributors and supporting apps. It is dated and may be stale. — [GNOME Discourse](https://discourse.gnome.org/t/push-notifications-for-linux/16074)

### Inferences
- Todi Push Linux provider:
  - Provider `unifiedpush`.
  - Token: endpoint URL + p256dh/auth keys, the same shape as the Web Push subscription.
  - Server: reuses the `webpush` sender.
  - Self-host option: Todi docs can recommend running ntfy alongside the Todi server.
- Fallback provider `socket` (WebSocket/SSE to the Todi server) for users without a distributor. This is foreground-only, so mark it as such in the API capability flags.
- Real-world reach is limited: desktop Linux users rarely have a distributor installed.

### Gaps
- No 2026 source verifying end-to-end Flutter Linux + KUnifiedPush + ntfy in production.
- GNOME-side distributor availability in 2026 is unknown.

## HarmonyOS NEXT / HarmonyOS 5+ (no APK support)

### Takeaway
Feasible with limits.
- Server side: easy. HarmonyOS NEXT/5+ uses Push Kit with a **v3** REST endpoint (`https://push-api.cloud.huawei.com/v3/{projectId}/messages:send`) authenticated by a self-signed service-account JWT (PS256). This differs from HMS Push for Android (v1/v2, OAuth access token, appId in the path).
- Client side: the hard part. Apps must be ArkTS/HAP, and Flutter only runs via the community Flutter-OH port (CPF-Flutter org; 3.44.9+ohos-1.0.0 formal release on 2026-11-13). I found no maintained open-source Flutter-OH plugin wrapping Huawei Push Kit directly, only vendor SDK plugins (Tencent `tim_push`, MobPush). Todi would need to write its own OHOS plugin (an ArkTS `pushService.getToken()` bridge).
- Market relevance: China-centric. About 22% of China phone sales in Q3 2026, about 5% globally. Huawei claims over 100M HarmonyOS 5/6/7 phones, tablets and PCs (Nov 2026).

### Cited Findings
- Server API (official Huawei CN doc, via search summary):
  - A service account is created in the API Console. Its private key signs a JWT (SHA256withRSA/PSS, i.e. PS256), sent in the `Authorization` header.
  - Endpoint example: `https://push-api.cloud.huawei.com/v3/[projectId]/messages:send`.
  - The doc states v3 targets HarmonyOS NEXT / 5.x+, while v2 is for HarmonyOS 3.x/4.x.
  — [Huawei: push-jwt-token (CN)](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/push-jwt-token). Note: direct page fetch returned an empty JS shell. Content is from the search-engine extract and should be re-verified.
- A third-party write-up shows the same v3 URL with a PS256 JWT and a device token. — [DEV Community](https://dev.to/flfljh/huawei-account-one-click-login-1ae)
- Legacy HMS Push for Android uses `https://push-api.cloud.huawei.com/v1/[appid]/messages:send` with an OAuth access token. — [Huawei HMS push-sendapi](https://developer.huawei.com/consumer/en/doc/HMS-References/push-sendapi); [HMS Android server dev](https://developer.huawei.com/consumer/en/doc/HMSCore-Guides/android-server-dev-0000001050040110)
- A `push-type` header for v3 was not confirmed in any source found.
- Client: ArkTS `pushService.getToken()` from `@kit.PushKit`, called in UIAbility `onCreate()`, and the token is reported to the app server. — [DEV Community: Integrating push in HarmonyOS NEXT](https://dev.to/flfljh/integrating-push-notification-services-in-harmonyos-next-4meo); [Alibaba Cloud EMAS HarmonyOS SDK](https://help.aliyun.com/en/document_detail/2803620.html) (third-party)
- Flutter-OH status (Chinese community reporting, not verified against repos):
  - OpenHarmony Flutter SIG formed in January 2026, and repos moved to the "CPF-Flutter" org.
  - 3.35-ohos shipped about March 2026 (a 7-month lag behind upstream).
  - 3.44.9+ohos-1.0.0 is a formal release dated 2026-11-13.
  - A 3.50.0+ohos batch (Nov 2026) adds HarmonyOS PC support.
  - The 2026 goal is quarterly releases with about a 4-month lag.
  — [woshipm: 3.44.9+ohos-1.0.0](https://www.woshipm.com/operate/6499895.html); [woshipm: 2026 roadmap](https://www.woshipm.com/share/6357335.html); [woshipm: repo migration to CPF-Flutter](https://www.woshipm.com/share/6406181.html); [woshipm: 3.50 OH](https://www.woshipm.com/share/6496367.html); [juejin 2026 roadmap](https://juejin.cn/post/7617667131379613738). A 3.47.x article has dates that conflict with the others. — [woshipm 3.47.5](https://www.woshipm.com/ai/6469842.html)
- Push plugins for Flutter on OHOS:
  - `tim_push` (Tencent Cloud TIMPush) supports Android, iOS and OHOS, but is tied to Tencent Cloud. — [pub.dev tim_push](https://pub.dev/packages/tim_push)
  - `mobpush_plugin_ohos` 1.4.2 (MobTech): about 18 weekly downloads, license unknown. — [pub.dev mobpush_plugin_ohos](https://pub.dev/packages/mobpush_plugin_ohos/install)
  - `huawei_push` (official HMS Flutter plugin) lists Android only. It is not a HarmonyOS NEXT plugin. — [pub.dev huawei_push](https://pub.dev/packages/huawei_push)
  - The OpenHarmony SIG Gitee `flutter_packages` repo has ported shared_preferences, url_launcher, etc. No push plugin was seen. — [Gitee flutter_packages](https://gitee.com/keminLuo/flutter_packages)
- React Native for HarmonyOS (RNOH):
  - Software Mansion (Jan 2026) supports RN 0.72/0.77, with 0.82 in progress. — [Software Mansion blog](https://swmansion.com/blog/huawei-x-software-mansion-bringing-react-native-support-to-harmonyos-next-82e02bd75549)
  - A community roadmap targets 0.82/0.84/0.86 through 2026. — [RNOH community roadmap (GitCode)](https://gitcode.com/fangyygw/ohrn_fangL/blob/main/docs/en/06-community/roadmap.md)
  - No official RNOH push module was found. There is a community port `@ohmi/push-notification-ios`, and a field report of a custom Push Kit bridge hitting token-verification failures. — [pkgstats @ohmi/push-notification-ios](https://www.pkgstats.com/pkg:@ohmi/push-notification-ios); [GitCode CSDN write-up](https://gitcode.csdn.net/6affb62f40858c2d881cc422.html)
- Market (Counterpoint, via press):
  - China phone sales: HarmonyOS 22% in Q3 2026 (17% a year earlier), 24% in Q2 2026, 19% in Q1 2026.
  - About 5% of global sales in Q2 2026.
  — [Huawei Central Q3 2026](https://www.huaweicentral.com/harmonyos-sales-share-grew-while-android-continued-to-dip-in-q3-2026/amp/); [GSMArena](https://www.gsmarena.com/newsdetail.php3?c=10001&idNews=74356); [Huawei Central Q2 2026](https://www.huaweicentral.com/android-sales-share-dips-globally-in-2q26-as-harmonyos-intensifies-competition/)
- Installed base: Huawei announced on 2026-11-24 that over 100M smartphones, tablets and PCs run HarmonyOS 5/6/7. It did not give a phone-only breakdown. — [CGTN](https://news.cgtn.com/news/2026-11-24/Huawei-s-homegrown-HarmonyOS-tops-100-million-devices-1SkIEPiaEda/share_amp.html); [TechNode](https://technode.com/2026/11/16/huaweis-native-harmonyos-tops-100-million-installations-third-party-tracker-estimates/); [tech-ish](https://tech-ish.com/2026/11/24/huaweis-android-free-harmonyos-is-now-on-more-than-100-million-devices/)

### Inferences
- Todi Push should model two Huawei providers:
  - `hms`: Android/HMS devices. v1 endpoint, OAuth client-credentials token, appId in the path.
  - `harmony`: HarmonyOS NEXT/5+. v3 endpoint, projectId in the path, service-account JWT signed PS256 locally. There is no token endpoint round-trip, which suits self-hosting well.
  - The token format is the Push Kit token string from `pushService.getToken()`.
- Building the Flutter-OH plugin is a real cost:
  - It needs an ArkTS native side, testing on Flutter-OH 3.44.9+ohos, and AppGallery Connect project setup.
  - The toolchain lags upstream Flutter by about 4–7 months, so the main Todi Flutter plugin must keep an SDK constraint compatible with the OHOS fork.
- Priority: high if the target users are in China, low elsewhere.

### Gaps
- The official Huawei HarmonyOS Push Kit server docs could not be fetched (JS-rendered). Exact v3 request body fields, required headers (e.g. `push-type`), JWT claim names and token lifetime are unverified.
- Message classification / quota rules for HarmonyOS (self-classification, daily limits) were not researched.
- No authoritative count of HarmonyOS NEXT phones specifically.

## Summary matrix: verdicts and what Todi Push must abstract

### Takeaway
All five targets can be covered with only four transport families: APNs (iOS + macOS), WNS (Windows), Web Push/VAPID (web browsers, Linux via UnifiedPush, and also deGoogled Android), and Huawei Push Kit (HMS v1 and HarmonyOS v3), plus FCM for Android. A foreground-only socket fallback covers the gaps.

### Cited Findings
| Platform | Push service | Flutter client route | Server send | Verdict |
|---|---|---|---|---|
| Windows | WNS via Windows App SDK ([MS Learn](https://learn.microsoft.com/en-us/windows/apps/develop/notifications/push-notifications/push-quickstart)) | awesome_notifications_wns 1.0.0 or a custom plugin ([pub.dev](https://pub.dev/packages/awesome_notifications_wns)) | Entra OAuth client-credentials (scope `wns.windows.com/.default`) → POST to channel URI | Feasible with limits: unpackaged apps only receive while running; MSIX + weekly PFN mapping needed for background; channel expires after 30 days |
| macOS | APNs | firebase_messaging (macOS supported) or a native plugin ([pub.dev](https://pub.dev/packages/firebase_messaging)) | Same APNs HTTP/2 as iOS | Fully feasible (Developer ID needs provisioning profile + production entitlement) |
| Web | Web Push RFC 8030/8291/8292 | Service worker + PushManager; firebase_messaging web | `web-push` (Node) with VAPID | Fully feasible; iOS limited to Home Screen PWAs, 16.4+ ([web.dev](https://web.dev/blog/push-notifications-in-all-modern-browsers.md.txt)) |
| Linux | None native; UnifiedPush + ntfy | `unifiedpush` 6.2.1 Linux ([pub.dev](https://pub.dev/packages/unifiedpush)) | Same Web Push sender | Feasible with limits (user must install a distributor; otherwise a foreground socket) |
| HarmonyOS NEXT/5+ | Huawei Push Kit (v3) | Flutter-OH fork + custom ArkTS plugin (none open-source found) | JWT PS256 → push-api v3 ([Huawei CN](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/push-jwt-token)) | Feasible with limits (client effort high; China-centric) |

### Inferences
- Proposed unified device registration record: `{provider: 'fcm'|'apns'|'hms'|'harmony'|'wns'|'webpush'|'unifiedpush'|'socket', token: string | {endpoint, keys}, expiresAt?, platform, appId/bundle/topic, environment?}`.
- Server provider credential bundles:
  - apns: .p8 key, keyId, teamId, topic.
  - wns: tenantId, clientId, secret.
  - webpush/unifiedpush: VAPID public/private keys and subject.
  - hms: appId and secret.
  - harmony: projectId and service-account key.
  - fcm: service account.
- The API should expose capability flags per provider (background delivery, silent/data push, expiry), because Windows-unpackaged, Linux-socket and iOS-web differ sharply.
- `webpush` and `unifiedpush` can share one sender implementation.

### Gaps
- Nothing in this research covered rate limits or payload-size limits across these providers. Those need a separate check.
