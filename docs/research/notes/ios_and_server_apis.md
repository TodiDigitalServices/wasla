# iOS delivery path and server sending APIs (APNs, FCM HTTP v1, HMS Push Kit) for Todi Push

Research date: 2026-12-11. Apple's developer pages render with JavaScript, so Apple facts were read from their JSON doc endpoints (`developer.apple.com/tutorials/data/documentation/...json`), which hold the same text as the HTML pages. npm and pub.dev figures come from live registry API queries on 2026-12-11. Huawei's documentation site does not render for automated fetches, so the HMS section leans more on secondary sources and is marked as such.

## 1. APNs direct: auth, HTTP/2 API, limits, killed-app behavior, 2025-2026 changes

### Takeaway
Calling APNs directly is well documented, stable, and fully doable from Node. You need an HTTP/2 client, an ES256 JWT that you refresh every 20-60 minutes, about 4 KB of payload, and handling for `410 Unregistered`. The things that changed recently are about keys and transport, not the protocol: environment-scoped and topic-scoped keys, the USERTrust root CA (2025), broadcast channels (iOS 18), and the UIScene lifecycle requirement once apps build with the iOS 27 SDK (Apple's "next major release after iOS 26"). The platform rule a Todi Push user is most likely to hit is that background/silent pushes are throttled and are dropped if the user force-quits the app.

### Cited Findings
**Token-based (.p8) auth**
- JWT header `{alg: "ES256", kid: <10-char Key ID>}`, claims `{iss: <10-char Team ID>, iat: <epoch s>}`. APNs supports only ES256. It is sent as `authorization: bearer <jwt>`. — [Apple: Establishing a token-based connection](https://developer.apple.com/documentation/usernotifications/establishing-a-token-based-connection-to-apns)
- Refresh rule, quoted: "Refresh your token no more than once every 20 minutes and no less than once every 60 minutes." Tokens with an `iat` older than 1 hour are rejected with `403 ExpiredProviderToken`. Switching to a new token more than once per 20 minutes on the same connection is an error (`429 TooManyProviderTokenUpdates`). — [Apple token auth](https://developer.apple.com/documentation/usernotifications/establishing-a-token-based-connection-to-apns); [Apple: Handling responses](https://developer.apple.com/documentation/usernotifications/handling-notification-responses-from-apns)
- New key model:
  - Team-scoped keys work for every topic in the team but are limited to either Sandbox or Production, with at most 2 keys per environment.
  - Topic-specific keys allow up to 200 per environment and up to 400 topics per key.
  - Older keys that work in both environments are "still supported", but Apple recommends environment-specific keys.
  - The same token can be used from many servers and for many apps of one team.
  - A single connection cannot mix developer accounts. You need one connection pool per team. A wrong-environment key returns `403 BadEnvironmentKeyIdInToken`, and an unrelated key on an existing connection returns `403 UnrelatedKeyIdInToken`.
  - Source: [Apple token auth](https://developer.apple.com/documentation/usernotifications/establishing-a-token-based-connection-to-apns); [Apple responses](https://developer.apple.com/documentation/usernotifications/handling-notification-responses-from-apns)

**HTTP/2 API**
- Hosts are `api.push.apple.com:443` (production) and `api.sandbox.push.apple.com:443`. Port 2197 is an alternative. HTTP/2 and TLS 1.2+ are required. Requests go to `POST /3/device/<token>`. — [Apple: Sending notification requests](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns)
- Connection guidance:
  - Reuse connections for hours to days, and send an HTTP/2 PING after about 1 hour idle.
  - Spread load over several connections.
  - The number of concurrent streams is not fixed. With token auth, only 1 stream is allowed until the first valid token is accepted.
  - Do an uncached DNS lookup before each connect.
  - Source: [Apple: Sending requests](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns)
- `apns-push-type` values: alert, background, voip, liveactivity, complication, fileprovider, location, mdm, pushtotalk, widgets, controls, accessory. Apple says to send it with every push. `background` must use priority 5, and priority 10 is an error. — [Apple: Sending requests](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns)
- `apns-priority`: 10 = immediate (the default), 5 = power-considerate, 1 = prioritizes power and does not wake the device. — same source
- `apns-expiration`:
  - `0` = try once and do not store.
  - Omitted = APNs storage policy, which keeps notifications for 30 days or less.
  - APNs stores only one notification per bundle ID per device.
  - Delivery order is not guaranteed.
  - `apns-collapse-id` is at most 64 bytes.
  - Source: same source
- Payload limits: 4096 bytes in general and 5120 bytes for VoIP. The payload must be uncompressed JSON. — same source
- Error handling:
  - `410` comes with reason `Unregistered` or `ExpiredToken`, plus a `timestamp` (ms since epoch) for when the token stopped being valid.
  - Do not retry: BadDeviceToken, DeviceTokenNotForTopic, Forbidden, ExpiredToken, Unregistered, PayloadTooLarge.
  - Retry 5xx with backoff. `TooManyRequests` means too many pushes to the same device token.
  - APNs disconnects connections that pile up errors, and BadDeviceToken causes a faster disconnect.
  - `apns-unique-id` is returned in sandbox only, for the Push Notifications Console delivery log.
  - Source: [Apple: Handling responses](https://developer.apple.com/documentation/usernotifications/handling-notification-responses-from-apns)

**Killed/terminated app and background pushes**
- A background push is `{"aps":{"content-available":1}}` with no alert keys, `apns-push-type: background`, and `apns-priority: 5`. It also needs the "Remote notifications" background mode. — [Apple: Pushing background updates](https://developer.apple.com/documentation/usernotifications/pushing-background-updates-to-your-app)
- Throttling, quoted: "don't try to send more than two or three per hour". The system treats them as low priority with no delivery guarantee. It holds only the newest one. Quoted: "If something force quits or kills the app, the system discards the held notification." The app gets 30 seconds of runtime. — same source
- Flutter `push` package docs: "Force-quit apps don't receive pushes on Android or iOS". Alert notifications with a title and body are still displayed by the OS when the app is in the background or terminated. — [pub.dev push](https://pub.dev/packages/push)

**2025-2026 changes**
- APNs server certificate change: the TLS chain moved to the "USERTrust RSA Certification Authority" (SHA-2) root. Sandbox switched on about 2025-01-20/21 and production on 2025-02-24. Servers need that root in their trust store. Provider certificates and .p8 keys did not change. — [Apple developer news](https://developer.apple.com/news/?id=09za8wzy); [Apple forum thread](https://developer.apple.com/forums/thread/774396); [OneSignal](https://documentation.onesignal.com/docs/apple-apns-server-certificate-update) (older info, 2025)
- Broadcast push (iOS/iPadOS 18+, Live Activities only):
  - The server creates a channel through a separate channel-management API, and devices subscribe to it.
  - Pushes go to the channel ID with no per-device tokens. Delivery is best effort, governed by the channel's storage policy.
  - `@parse/node-apn` has a `manageChannels` method.
  - Source: [Apple: Sending broadcast push](https://developer.apple.com/documentation/usernotifications/sending-broadcast-push-notification-requests-to-apns); [WWDC24 10069](https://developer.apple.com/wwdc24/10069); [@parse/node-apn README](https://cdn.jsdelivr.net/npm/@parse/node-apn@8.2.0/README.md)
- UIScene lifecycle requirement, quoted from Apple: "In the next major release following iOS 26, UIScene lifecycle will be required when building with the latest SDK; otherwise, your app won't launch." Courier (third party) reads this as the iOS 27 SDK: if `didFinishLaunching` never runs, the app never registers for remote notifications and gets no token. Courier also says Flutter 3.41+ handles UIScene automatically. — [Apple TN3187](https://developer.apple.com/documentation/technotes/tn3187-migrating-to-the-uikit-scene-based-life-cycle); [Courier blog](https://www.courier.com/blog/ios-27-uiscenedelegate-push-notification-deadline-what-breaks-and-how-to) (secondary)
- Developer-reported 2026 issues that Apple has not confirmed:
  - 410 Unregistered rates rose 5-10x on 2026-07-10 to 07-24, with no Apple reply. — [forum 844014](https://developer.apple.com/forums/thread/844014)
  - Device token not invalidated after uninstall on the iOS 26.4 beta. — [forum 818187](https://developer.apple.com/forums/thread/818187)
  - APNs delivery delays on iOS 26.4. — [forum 823102](https://developer.apple.com/forums/thread/823102)
  - Sandbox HTTP/2 rejection changes. — [forum 840509](https://developer.apple.com/forums/thread/840509)
- APNs device tokens are no longer a fixed 32 bytes. node-pushnotifications classifies APNs tokens as "64 or 160 hexadecimal characters". — [node-pushnotifications README](https://github.com/appfeel/node-pushnotifications)

### Inferences
- Todi Push should not validate APNs tokens with a fixed-length check. Accept variable-length hex.
- The SDK needs per-team connection pools, environment selection (sandbox vs production) stored per token, and a JWT cache refreshed about every 40-50 minutes that keeps the same token on a given connection for at least 20 minutes.
- Documentation should say plainly that "silent push to a killed app" is unreliable on iOS. The reliable patterns are a user-visible alert, a notification service extension for content changes, or VoIP via PushKit for calls only.

### Gaps
- I found no official Apple announcement of APNs protocol changes in 2026. The new key model's announcement date was not confirmed; it is documented now.
- I could not retrieve Apple's broadcast payload-size limits or the channel-management host and port from Apple. The ports 2195/2196 appear only in a third-party package.
- I found no iOS 26-specific changes to notification service extensions.

## 2. FCM delivering to iOS (Firebase as APNs proxy)

### Takeaway
FCM-for-iOS works but adds a dependency. You upload a .p8 key to Firebase, firebase_messaging needs method swizzling and an APNs token before FCM calls succeed, and the payload is still capped at 4096 bytes. The big 2026 change is that FCM registration tokens are deprecated in favor of Firebase Installation IDs (FIDs), on both the client and server sides. Todi Push's stored "token" model has to accept FIDs.

### Cited Findings
- Setup: in the Firebase console, go to Settings > Cloud Messaging and upload the APNs auth key (dev and/or prod) along with its Key ID. — [Firebase iOS client](https://firebase.google.com/docs/cloud-messaging/ios/client)
- The SDK swizzles methods to map the APNs token to the FID or registration token. You can opt out with `FirebaseAppDelegateProxyEnabled=NO`, and then you must set `Messaging.messaging().apnsToken` yourself. — same source
- For the FlutterFire plugin, the docs say swizzling is required on Apple platforms or registration "won't function properly". The APNs token "is not guaranteed to have been received before making FCM plugin API requests", so the sample calls `getAPNSToken()` and only proceeds when it returns non-null. — [Firebase Flutter client](https://firebase.google.com/docs/cloud-messaging/flutter/client)
- Apple clients receive notification and data payloads up to 4096 bytes through FCM's APNs interface. A notification service extension is needed only for images. — [Firebase iOS client](https://firebase.google.com/docs/cloud-messaging/ios/client)
- FID migration (2026):
  - The registration token is deprecated in favor of FIDs, and `onRegistered` emits the FID.
  - On iOS, FIDs are enabled with `FirebaseMessagingInstallationIdEnabled=true`. The docs advise against mixing the FID APIs with the deprecated token APIs.
  - On the server, the HTTP v1 / Admin `fid` field replaces `token`. Quoted: "the `token` field is deprecated and will be removed". During the migration, `token` also accepts FIDs.
  - Source: [Firebase Flutter client](https://firebase.google.com/docs/cloud-messaging/flutter/client); [Admin SDK send](https://firebase.google.com/docs/cloud-messaging/send/admin-sdk)
  - Android firebase-messaging 25.1.0 (June 2026) deprecated getToken, deleteToken and onNewToken. No end date for token support has been announced. — [MoEngage](https://www.moengage.com/docs/user-guide/campaigns-and-channels/mobile-push/notification-features-and-behavior/firebase-installation-id-migration); [Customer.io FID migration](https://docs.customer.io/integrations/sdk/flutter/whats-new/fid-migration.md) (secondary)
- Instance ID support "may shut down as early as September 29, 2027". — [Firebase iOS client](https://firebase.google.com/docs/cloud-messaging/ios/client)
- FCM-specific iOS errors:
  - `THIRD_PARTY_AUTH_ERROR` (401) means the APNs certificate or key is invalid or missing.
  - Invalid APNs tokens show up as `UNREGISTERED` (404).
  - Source: [FCM ErrorCode](https://firebase.google.com/docs/reference/fcm/rest/v1/ErrorCode)
- FCM relies on APNs for iOS token expiry, and APNs has no 270-day expiry. Apple SDKs refresh the registration at startup if it is more than 7 days old. Developers must detect stale iOS registrations themselves. — [Firebase manage tokens](https://firebase.google.com/docs/cloud-messaging/manage-tokens)
- firebase_messaging 17.1.0 was published 2026-11-16, with 4.8M downloads in 30 days and 160 pub points. — [pub.dev API](https://pub.dev/packages/firebase_messaging)

### Inferences
- Limitations of FCM compared with direct APNs:
  - No access to newer APNs push types (liveactivity broadcast channels, widgets, controls, pushtotalk). FCM's `apns` override block passes headers and payload through, but broadcast channels are not exposed.
  - An extra hop and an extra quota (600k/min).
  - The 410 timestamp is lost: FCM collapses it to UNREGISTERED.
  - The app has to ship Firebase SDK and swizzling on iOS.
- The advantages of FCM are a single token type, topics, and one credential on the server.
- For Todi Push, "FCM on iOS" is the low-effort default. "Direct APNs" makes sense as an option for apps that can't or won't ship Firebase on iOS, or that need Live Activities broadcast.

### Gaps
- I did not find an official list of which APNs headers FCM forwards or blocks in `apns.headers`. I did not verify whether Firebase supports environment-scoped Apple keys.

## 3. Raw APNs from Flutter without Firebase

### Takeaway
Yes. A Flutter plugin can register with APNs natively and hand the hex device token back to Dart; this is standard iOS code. The existing packages are thin or aging, which leaves room for Todi Push to own the iOS side.

### Cited Findings
- `push` (pub.dev), by verified publisher orth.uk:
  - iOS and macOS use APNs directly. Android still needs FCM (`google-services.json`).
  - Supports foreground, background and terminated states. Handlers run in a separate isolate.
  - Latest version 3.3.3 was published 2025-01-14 (about 23 months old). 141 likes, about 33.5k downloads in 30 days.
  - Source: [pub.dev push](https://pub.dev/packages/push); registry query 2026-12-11
- `flutter_apns` 1.6.0 (APNs on iOS, firebase_messaging on Android) and `flutter_apns_only` 1.6.0 were both last published 2022-08-08 and are both tagged discontinued, though flutter_apns_only still sees about 21k downloads a month. `apns_flutter` 0.0.2 dates from 2020. — [pub.dev API](https://pub.dev/packages/flutter_apns_only) (registry query 2026-12-11)
- `huawei_push` 6.15.0+300 was published 2026-06-01 and is Android-only. — [pub.dev huawei_push](https://pub.dev/packages/huawei_push)
- `flutter_local_notifications` 23.0.4 was published 2026-11-23, with about 4.5M downloads a month. It is commonly paired with data pushes to show notifications in the foreground. — [pub.dev](https://pub.dev/packages/flutter_local_notifications)

### Inferences
- A Todi Push plugin would need native Swift code for these steps: `registerForRemoteNotifications`, capturing the token, `UNUserNotificationCenterDelegate`, launch-from-notification handling, background `didReceiveRemoteNotification`, and possibly a shared notification service extension template. Unlike firebase_messaging, it would also have to work under UIScene (see section 1).
- The plugin should report the APNs environment (debug or TestFlight/App Store), or let the developer configure it, so the server picks the right host and key.

### Gaps
- I did not check open issues on GitHub (ben-xD/push), or whether it already supports UIScene or iOS 26.

## 4. FCM HTTP v1 API (server side)

### Takeaway
HTTP v1 is the only FCM send API. The legacy APIs were deprecated on 2023-06-20 and shut down from 2024-07-22 (older info). It uses OAuth2 with a service account, a 600k-requests-per-minute token bucket per project, and has no true batch endpoint: the Admin SDK fans out to up to 500 targets per call. Prune tokens on 404 UNREGISTERED. The 2026 change is the `fid` target field.

### Cited Findings
- Quoted: legacy HTTP/XMPP sending "was deprecated on June 20, 2023" and "shutdown begins on July 22, 2024". Expo and Azure posts give conflicting dates (2024-06-20, 2024-07-20). — [Firebase migrate-v1](https://firebase.google.com/docs/cloud-messaging/migrate-v1); [Expo blog](https://expo.dev/blog/fcm-v1-migration-deadline-changed-to-july-20th.md)
- Auth uses an OAuth2 access token from a service account, with scope `https://www.googleapis.com/auth/firebase.messaging`. The endpoint has the project ID in its path (`/v1/projects/{id}/messages:send`). — [Firebase migrate-v1](https://firebase.google.com/docs/cloud-messaging/migrate-v1)
- Quota and retries:
  - "600K Quota Tokens for each 1-minute Token Bucket", one token per request.
  - On 429, honor `retry-after`, or wait 60 seconds if it is absent.
  - Abort on 400/401/403/404. Retry 500 with exponential backoff and jitter, waiting at least 10 seconds and giving up after about 60 minutes. Use timeouts of at least 10 seconds.
  - Ramp up over 60 seconds or more, and avoid the :00, :15, :30 and :45 minute marks.
  - Large sustained sends need Firebase Support involvement (above 100k RPS globally or 30k RPS continentally).
  - Source: [Firebase scale FCM](https://firebase.google.com/docs/cloud-messaging/scale-fcm)
- Multicast: `sendEachForMulticast` takes up to 500 FIDs and/or tokens, processing tokens first and then FIDs, with responses in input order. `sendEach` takes up to 500 messages, each with its own target (topic, FID or token). — [Admin SDK send](https://firebase.google.com/docs/cloud-messaging/send/admin-sdk)
- Error codes:
  - `INVALID_ARGUMENT` 400: payload limit is 4096 bytes, or 2048 for topics. TTL range is 0 to 2,419,200 seconds.
  - `UNREGISTERED` 404.
  - `SENDER_ID_MISMATCH` 403.
  - `QUOTA_EXCEEDED` 429: covers overall, per-device and per-topic limits, with a minimum 1-minute backoff for the overall and topic limits.
  - `UNAVAILABLE` 503 and `INTERNAL` 500.
  - `THIRD_PARTY_AUTH_ERROR` 401: bad APNs or web push credentials.
  - Source: [FCM ErrorCode](https://firebase.google.com/docs/reference/fcm/rest/v1/ErrorCode)
- Android server requests should migrate to `AndroidConfigV2` for timely delivery of user-visible notifications. — [Firebase scale FCM](https://firebase.google.com/docs/cloud-messaging/scale-fcm)
- Device groups are reported as deprecated, with removal in 2027. — [Courier](https://www.courier.com/blog/fcm-device-groups-deprecated-2027) (secondary, unverified)

### Inferences
- Todi Push should build on `firebase-admin` (see section 6) rather than hand-rolling OAuth, unless bundle size matters. In that case, `google-auth-library` plus `fetch` against v1 is enough.
- Topic support across providers is uneven: FCM and HMS have topics, APNs does not. A unified SDK should either fan out topics itself or expose topics only as a capability of specific providers.

### Gaps
- I could not confirm from an official page whether the legacy shutdown is fully complete as of late 2026. It is assumed complete given the elapsed time.
- I did not retrieve the current per-device and per-topic numeric rate limits.
- I did not confirm the minimum firebase-admin version that supports `fid`.

## 5. HMS Push Kit server API

### Takeaway
HMS has two auth styles: OAuth2 client credentials (App ID and App Secret, from the older v1 docs) and a service-account JWT signed with PS256 (newer). It also has three endpoint generations: v1 `/{appId}/messages:send`, and v2 and v3 `/{projectId}/messages:send`, where Huawei recommends v3 for HarmonyOS NEXT/5+. Rate limits are per app and tied to MAU. There is no maintained Node library, so Todi Push would have to write its own HMS client. The protocol is small: one POST.

### Cited Findings
- The older v1 endpoint is `https://push-api.cloud.huawei.com/v1/[appid]/messages:send`. — [Huawei push-sendapi](https://developer.huawei.com/consumer/en/doc/HMS-References/push-sendapi). The page body did not render, so this comes from the search snippet. An OAuth token URL `https://oauth-login.cloud.huawei.com/oauth2/v2/token` with v1 push appears in the `hcm-node` README. — [npm hcm-node](https://www.npmjs.com/package/hcm-node) (secondary, 2021)
- Service-account JWT:
  - Header is `{kid: key_id, typ: "JWT", alg: "PS256"}`.
  - Payload is `{iss: sub_account, aud: "https://oauth-login.cloud.huawei.com/oauth2/v3/token", iat, exp: iat+3600}`, so the token lives 1 hour at most.
  - It is sent as `Authorization: Bearer <jwt>`.
  - The v3 URL is `https://push-api.cloud.huawei.com/v3/{projectId}/messages:send`, which Huawei recommends and which targets HarmonyOS NEXT/5.x+. The v2 URL (`/v2/{projectId}/messages:send`) targets HarmonyOS 3.x/4.x for scenario messages.
  - The example request includes a `push-type: 0` header.
  - Source: [Huawei HarmonyOS push-jwt-token (mirror)](https://harmonyos-docs.pages.dev/push-kit-guide/push-server/push-jwt-token); [Huawei CN original](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/push-jwt-token)
- The official HMS Core server demos (Java, Node.js) use App ID, App Secret and OAuth 2.0, with a configurable AuthUrl and PushUrl. They support Android data and notification messages, topic, condition, quick app, WebPush agent, APNs agent and test (validate-only) messages. The Node.js demo repo was last pushed 2023-10-23 and has 30 stars. — [HMS-Core java demo](https://github.com/HMS-Core/hms-push-serverdemo-java); [HMS-Core nodejs demo](https://github.com/HMS-Core/hms-push-serverdemo-nodejs); GitHub API query 2026-12-11
- Message model: Android supports both data messages and notification messages (an `android` block), and the same API can proxy to APNs and WebPush. — [HMS-Core demos](https://github.com/HMS-Core/hms-push-serverdemo-java). Pekko's connector models `PushKitNotification` with `AndroidConfig`/`AndroidNotification`, `Tokens`, and topic `Condition`s, and returns `{code, msg, requestId}`. — [Apache Pekko Huawei Push Kit](https://pekko.apache.org/docs/pekko-connectors/1.1/huawei-push-kit.html)
- Rate limits: QPS is set per app, and changes are requested by emailing Huawei. A third-party guide gives the formula QPS ≈ MAU in the Huawei channel × category weight × 0.00072. — [Tencent Cloud vendor channel limits](https://intl.cloud.tencent.com/document/product/1024/35829) (secondary); [Alibaba Huawei control regulations](https://help.aliyun.com/en/document_detail/2539603.html) (secondary)
- Error codes, all from secondary sources:
  - `80300007` = all tokens are invalid (illegal tokens, or package name / app ID mismatch).
  - `80300008` = message body too large.
  - `80300010` = more than 1,000 tokens per push.
  - Pushwoosh maps errors to AllTokensAreInvalid (the only one that should unsubscribe a token), BodyLargerThanDefaultValue (more than 4096 bytes), UnableToGetAuthToken, and NoPermissionToSend.
  - Source: [Alibaba status codes](https://help.aliyun.com/en/document_detail/398576.html); [Pushwoosh Huawei errors](https://docs.pushwoosh.com/product/troubleshooting/sending-errors/huawei-errors/)

### Inferences
- The success code `80000000`, the partial-success code `80100000` with an `illegal_tokens` list in `msg`, and an auth-expired code in the `802000xx` range match common usage, but I could not verify them from a primary source this session. Verify before coding the token-pruning logic.
- For Android HMS devices, the v1 OAuth client-credentials flow is the most widely implemented path. The JWT with v2/v3 is the forward path, especially for HarmonyOS NEXT, which has its own push tokens and is a separate target from HMS on Android. Todi Push should store `provider=hms` alongside the HMS app ID or project ID and keep HarmonyOS NEXT as a possible fourth provider.

### Gaps
- The Huawei English developer docs (send API, result codes, OAuth guide, data centers) do not render for automated fetch, so these are unconfirmed:
  - The exact OAuth endpoint version (v2 or v3 token).
  - The list of regional push-api hosts. Huawei historically had push-api.cloud.huawei.com plus DRCN, DRRU and DRE variants.
  - The official numeric error-code table.
  - The access-token TTL for client credentials, believed to be 3600 seconds.
  - The maximum token count. 1000 comes from a secondary source.

## 6. Node libraries and unified packages (status as of 2026-12)

### Takeaway
The building blocks are healthy: `firebase-admin`, `@parse/node-apn` and `apns2` are all actively released in late 2026. Unified packages exist, but none covers HMS. `node-pushnotifications` 8.0.0 covers FCM, APNs, Web Push, WNS and ADM, but not Huawei. The HMS-on-Node gap is the clearest open-source opportunity for Todi Push.

### Cited Findings
(npm registry and downloads API, plus GitHub API, queried 2026-12-11. Weekly downloads are for 2026-12-03 to 12-09.)

| Package | Latest | Published | Weekly downloads | Notes |
|---|---|---|---|---|
| [firebase-admin](https://www.npmjs.com/package/firebase-admin) | 14.6.0 | 2026-12-08 | 16.3M | Repo pushed 2026-12-10, 240 open issues; deps include google-auth-library |
| [@parse/node-apn](https://www.npmjs.com/package/@parse/node-apn) | 8.2.0 | 2026-11-01 | 680k | Repo pushed 2026-12-09, 19 issues; token + cert auth; `manageChannels` for broadcast ([README](https://cdn.jsdelivr.net/npm/@parse/node-apn@8.2.0/README.md)) |
| [apns2](https://www.npmjs.com/package/apns2) | 14.0.0 | 2026-11-17 | 194k | Depends on undici + fast-jwt; repo pushed 2026-11-17, 2 issues |
| [apn](https://www.npmjs.com/package/apn) | 2.2.0 | 2017-12-20 | 110k | Unmaintained original node-apn; depends on the old `http2` npm shim |
| [node-apn](https://www.npmjs.com/package/node-apn) | 3.0.0 | 2020-11-09 | 17k | Stale |
| [node-pushnotifications](https://github.com/appfeel/node-pushnotifications) | 8.0.0 | 2026-11-29 | 62k | Built on firebase-admin + @parse/node-apn + web-push; FCM/APNs/WebPush/WNS/ADM; **no HMS**; a whole-service failure rejects the promise and loses the other results |
| [@parse/push-adapter](https://www.npmjs.com/package/@parse/push-adapter) | 8.6.3 | 2026-12-05 | 44k | Parse Server's adapter: firebase-admin + @parse/node-apn + web-push + expo |
| [@novu/providers](https://www.npmjs.com/package/@novu/providers) | 2.6.6 | 2025-02-25 | 91 | The standalone package is effectively unused now |
| [@pusher/push-notifications-server](https://www.npmjs.com/package/@pusher/push-notifications-server) | 1.2.7 | 2024-12-20 | 22k | Hosted service client, not a direct sender |
| HMS: [hcm-node](https://www.npmjs.com/package/hcm-node) | 0.0.3 | 2021-05-07 | 294 | v1 + OAuth v2; stale |
| HMS: [hms-push-nodejs](https://www.npmjs.com/package/hms-push-nodejs) | 0.0.3 | 2023-05-10 | 6 | Stale |
| HMS: [huawei-push](https://www.npmjs.com/package/huawei-push) | 0.0.6-0 | 2016-09-07 | 34 | Old pre-Push-Kit API |
| [push-apis](https://www.npmjs.com/package/push-apis) | 0.9.9 | 2023-04-21 | 54 | FCM + Huawei + Apple; stale |
| [@lynxship/notifications](https://www.npmjs.com/package/@lynxship/notifications) | 0.1.0 | 2026-08-28 | 11 | New FCM/APNs/Huawei providers; very early |

- The original node-apn/node-apn GitHub repo was last pushed 2025-10-14, has 92 open issues and 4.4k stars. Its npm releases are years old. — GitHub API query

### Inferences
- Recommended stack for the Todi Push server SDK:
  - `firebase-admin` for FCM.
  - `@parse/node-apn` (cert + token auth, broadcast) or `apns2` (lean, undici-based) for APNs, behind an adapter interface.
  - A small custom HMS client: OAuth token cache plus `fetch` POST and response-code mapping, roughly 200-400 lines.
  - Native `node:http2` is a viable zero-dependency APNs option, at the cost of reimplementing connection pooling, PING and GOAWAY handling.
- node-pushnotifications is the closest prior art. Contributing HMS to it is an alternative to a new library, but its design (provider guessed from token shape, a rejected promise on a provider failure) conflicts with Todi Push's "stored provider + token" routing.

### Gaps
- Download counts for apn and @parse/node-apn are inflated by transitive use (Parse Server and similar), so they say little about direct adoption.
- Not checked: npm/pub security advisories, or license details beyond the main packages.

## 7. Token lifecycle and invalidation detection per provider

### Takeaway
Each provider signals a dead token differently. APNs returns 410 with a timestamp, FCM returns 404 UNREGISTERED (and 400 only if the payload is known-good), and HMS returns 80300007 or an illegal-tokens list. None of them reliably signals an uninstall right away. Todi Push needs both reactive pruning (on error) and proactive pruning (a last-seen timestamp plus a staleness window).

### Cited Findings
- APNs:
  - `410 Unregistered` means stop sending "unless your app re-registers the same token". `410 ExpiredToken` also exists.
  - The `timestamp` is when APNs confirmed the token invalid. Compare it with your own last-registration time, because a token may have been re-registered later.
  - `400 BadDeviceToken` often means a sandbox/production mismatch.
  - Source: [Apple: Handling responses](https://developer.apple.com/documentation/usernotifications/handling-notification-responses-from-apns)
  - 2026 forum reports show 410 volumes moving without explanation, and tokens not invalidated after uninstall on the iOS 26.4 beta. — [forum 844014](https://developer.apple.com/forums/thread/844014); [forum 818187](https://developer.apple.com/forums/thread/818187)
- FCM:
  - Delete on `UNREGISTERED` (404). Treat `INVALID_ARGUMENT` (400) as an invalid token only if the payload is valid.
  - A registration is stale after 1 month without connecting. Android registrations expire after 270 days of inactivity. iOS registrations do not expire, because APNs has no such rule.
  - Store a timestamp with each FID or token and update it on every upload. Re-upload legacy tokens about monthly.
  - The FID can change, and a deleted FID loses its topic subscriptions.
  - Source: [Firebase manage tokens](https://firebase.google.com/docs/cloud-messaging/manage-tokens); [FCM ErrorCode](https://firebase.google.com/docs/reference/fcm/rest/v1/ErrorCode)
- HMS: `80300007` (all tokens invalid) is the main unsubscribe signal. — [Pushwoosh](https://docs.pushwoosh.com/product/troubleshooting/sending-errors/huawei-errors/); [Alibaba](https://help.aliyun.com/en/document_detail/398576.html) (secondary)

### Inferences
- Suggested Todi Push token record: `{provider: fcm|apns|hms, kind: fcm_token|fid|apns_device_token|hms_token, token, appId/bundleId/projectId, apnsEnv: sandbox|production, lastSeenAt, invalidatedAt, invalidReason}`.
- The client SDK should re-upload the token on every app start, or at least weekly, and on provider token-refresh callbacks (`onRegistered`/`onTokenRefresh`, HMS `onNewToken`, APNs `didRegister...`).
- The server should mark a token invalid on the hard errors above, and delete tokens whose `lastSeenAt` is older than a configurable window (for example 30-60 days).

### Gaps
- I found no primary documentation of HMS token expiry or a staleness rule, and no official HMS partial-failure response format.
- I found no official statement of how many sends after an uninstall it takes APNs to return 410.
