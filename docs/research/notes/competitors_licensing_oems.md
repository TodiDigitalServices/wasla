# Todi Push: Competitive Landscape, Licensing, and Extra OEM Push Channels

Research date: 2026-12-11. Items from older sources are marked with their date. Sources are search-result snippets or fetched pages. Several vendor pages could not be fetched directly; those spots are marked.

## 1. Existing commercial/hosted solutions and how they handle Huawei/no-GMS devices

### Takeaway
Most hosted "notification infrastructure" products (Novu, Courier, Knock, Expo) only send through FCM/APNs (and sometimes Expo, SNS or OneSignal) and have no first-class Huawei Push Kit support. The only ones that clearly reach Huawei/no-GMS devices are the engagement SaaS platforms (OneSignal, Braze, WonderPush, Pushwoosh, Bloomreach, Airship) and Pushy's own MQTT network. All of them are paid middlemen that hold your tokens and send traffic through their servers. AWS Pinpoint's console and engagement features shut down on 2026-10-30, but the raw push APIs continue as AWS End User Messaging.

### Cited Findings
- **OneSignal**: its current docs still list Huawei (HMS) as a supported platform next to APNs, FCM and ADM, and recommend `com.huawei.hms:push:6.3.0.304`. The Android SDK uses FCM when it is available and falls back to HMS on Huawei devices. No deprecation notice was found. — [OneSignal Huawei SDK setup](https://documentation.onesignal.com/docs/huawei-sdk-setup); [OneSignal blog: announcing HMS support](https://onesignal.com/blog/announcing-huawei-hms-support/)
- OneSignal has a Huawei Flutter setup guide. It says Firebase/Google setup is not required for builds released only to AppGallery, which points to a per-build channel split. — [OneSignal Huawei Flutter SDK setup](https://documentation.onesignal.com/docs/huawei-flutter-sdk-setup)
- Known OneSignal HMS bug (v5 SDK): after upgrading from 4.8.6 to 5.1.5, `INotificationClickListener` worked on GMS devices but not on HMS devices. This shows that HMS paths in multi-provider SDKs are less well tested. — [OneSignal-Android-SDK issue #2020](https://www.github.com/OneSignal/OneSignal-Android-SDK/issues/2020)
- **Pushy**: runs its own MQTT-based delivery network. It claims delivery on AOSP/non-GMS devices and in China (vendor marketing, not independently verified). Pricing: free trial for up to 100 devices; Pro is $0.005 per active device per month plus a $15/month base fee (for example, 10k devices = $65/month); Enterprise offers AWS-hosted or on-premises deployment at contact-sales pricing. The pricing page does not mention Huawei or China. — [Pushy pricing](https://pushy.me/pricing); [Pushy homepage](https://pushy.me/)
- A Zebra blog from 2016 (dated) describes Pushy as one of the few options for devices without GMS. — [Darryn Campbell / Zebra 2016 PDF](https://darryncampbell.github.io/website/assets/blogs/20160621_pushy.pdf)
- **Novu** (open-source notification infrastructure): current docs list FCM, Expo Push and APNs as push providers. Older docs add OneSignal, Pushpad, Push Webhook and Pusher Beams. Huawei is not mentioned. Device-token cleanup works only for FCM and Expo. — [Novu push integrations](https://docs.novu.co/platform/integrations/push); [Novu push overview](https://docs.novu.co/channels-and-providers/push/overview)
- **Courier**: push providers are APNs, FCM, Expo, OneSignal, Airship, Amazon SNS, Pusher Beams, Pusher, MagicBell, Pushbullet, Beamer and NowPush. Courier's mobile SDKs register tokens only for APNs and FCM. No native Huawei provider is listed, so Huawei can only be reached indirectly through OneSignal or Airship. — [Courier push providers](https://www.courier.com/docs/guides/providers/push/)
- **Knock**: an orchestration layer that delivers push through APNs, FCM, Expo, Amazon SNS or OneSignal. This list comes from a Knock blog post, not its docs. — [Knock blog](https://knock.app/blog/evaluating-the-best-push-notifications-providers)
- **Expo Notifications**: Expo's push service relies on FCM on Android. An Expo forum thread asks about HMS support, and no Expo-side fix was found. A separate forum thread notes that Chinese users need to send from their own server instead of Expo's. — [Expo forum: HMS push](https://forums.expo.dev/t/hms-push-notification/34935); [Expo forum: own server for China](https://forums.expo.dev/t/can-i-push-notification-from-my-own-server-instead-of-expo-server-it-is-nessary-in-china/2652)
- **Airship**: has an HMS provider for React Native (`urbanairship-hms-react-native`). Developers have to add the Huawei dependencies themselves. — [npm urbanairship-hms-react-native](https://www.npmjs.com/package/urbanairship-hms-react-native)
- **Other SaaS with HMS support**: WonderPush (uses Push Kit on devices without GMS and FCM elsewhere), Braze, Bloomreach, Pushwoosh ("Reach every Android device, Google Play or not"), and Acoustic. — [WonderPush HMS](https://docs.wonderpush.com/docs/huawei-mobile-services-hms-push-notification-support); [Braze Huawei](https://www.braze.com/resources/articles/braze-huawei-push-support); [Bloomreach HMS](https://documentation.bloomreach.com/engagement/docs/android-sdk-huawei); [Pushwoosh alt-store push](https://www.pushwoosh.com/products/alt-store-push/)
- **AWS Pinpoint**: no new customers since 2025-05-20. End of support is 2026-10-30, after which the console, endpoints, segments, campaigns, journeys and analytics are gone. The SMS, voice, mobile push, OTP and phone-validation APIs continue under AWS End User Messaging. Push campaigns and journeys are not available in the Amazon Connect replacement. — [AWS Pinpoint end of support](https://docs.aws.amazon.com/pinpoint/latest/userguide/migrate.html)
- **AWS SNS to Huawei**: there is a community/Huawei-developer serverless bridge for sending to Huawei devices from SNS. This suggests SNS has no native HMS support. — [Medium/Huawei Developers](https://medium.com/huawei-developers/serverless-application-send-push-notifications-to-huawei-devices-from-amazon-sns-38d3ec2c16a4); [GitHub serverless-sns-push-pushkit](https://www.github.com/tahaHichri/serverless-sns-push-pushkit)
- **Azure Notification Hubs**: supports FCM v1 (generally available; the legacy FCM API was retired mid-2024, and the legacy and v1 credentials are stored as separate platforms) and Baidu for Android in China. No source showed Huawei HMS support. — [ANH FCM migration](https://learn.microsoft.com/en-us/azure/notification-hubs/notification-hubs-gcm-to-fcm); [ANH Baidu](https://azure.microsoft.com/en-us/documentation/articles/notification-hubs-baidu-get-started/)
- **Firebase alone** cannot reach Huawei devices without GMS. Newer Huawei devices return an empty FCM token. — [PlayFab community](https://community.playfab.com/answers/49117/view.html); [WonderPush](https://docs.wonderpush.com/docs/huawei-mobile-services-hms-push-notification-support)

### Inferences
- There is a clear gap: every orchestration/infrastructure tool developers like (Novu, Courier, Knock, Expo) lacks native HMS, and the vendors that do support HMS are paid engagement SaaS that hold the device tokens. "Self-hosted, no middleman, FCM+HMS+APNs" is not covered by any tool listed here.
- The shutdown of Pinpoint's campaign and segment features creates migration demand from teams that only need raw sending. A self-hosted Node SDK is a natural landing spot for them.
- Novu is open source. A Todi Push Node provider for HMS could also be contributed to Novu as an HMS provider, which would be a distribution channel.

### Gaps
- OneSignal, Airship and Pusher Beams pricing pages were not fetched. Pusher Beams' current status (active or sunset) and Huawei support were not verified.
- Whether Pushy's MQTT delivery keeps a background connection alive under Huawei's aggressive battery management was not verified.
- Azure Notification Hubs' full 2026 platform list was not fetched, so the absence of HMS is based on search results, not confirmed.
- Pricing figures for OneSignal were not checked in this pass.

## 2. Open-source multi-provider packages (pub.dev, npm, Android)

### Takeaway
No maintained pub.dev or npm package was found that unifies FCM + HMS + APNs behind one API with runtime selection per device. Huawei publishes separate official plugins: `huawei_push` for Push Kit and `huawei_push_fcm` for the Push-FCM proxy. The only real "unified" open-source library is the Chinese Android-only MixPush, which targets China OEMs.

### Cited Findings
- **huawei_push** (official, verified publisher developer.huawei.com): latest version 6.15.0+300, published about 6 months before December 2026. 98 likes, 150 pub points, Apache-2.0, "300" downloads as shown on the page (likely a rounded or low figure; verify). Recent versions added support for the latest Flutter and for 16KB page sizes. — [pub.dev huawei_push](https://pub.dev/packages/huawei_push); [changelog](https://pub.dev/packages/huawei_push/changelog)
- **huawei_push_fcm** (official Huawei, version 6.3.0+304): the Push-FCM proxy SDK split out of Push Kit into its own Flutter plugin. It initializes FCM's push capability. — [pub.dev huawei_push_fcm](https://pub.dev/packages/huawei_push_fcm); [FlutterGems](https://fluttergems.dev/packages/huawei_push_fcm)
- The search found no single pub.dev package that unifies FCM and HMS. Community HMS-only packages exist (`hua_wei_push_plugin` 2.0.1, `huawei_push_plus` 1.0.0, `huawei_push_forked`, `fz_hms_push_kit` 0.0.2), and so do vendor-tied plugins (`infobip_mobilemessaging_huawei`, which still pulls in Firebase/GMS dependencies transitively and is "not certified" for Google-free use). — [pub.dev search results: hua_wei_push_plugin](https://pub.dev/packages/hua_wei_push_plugin/install); [huawei_push_plus](https://pub.dev/packages/huawei_push_plus/license); [fz_hms_push_kit](https://pub.dev/packages/fz_hms_push_kit/license); [infobip_mobilemessaging_huawei](https://pub.dev/packages/infobip_mobilemessaging_huawei)
- **firebase_messaging**: the latest version seen is 16.6.0, licensed BSD-3-Clause. — [pub.dev firebase_messaging](https://pub.dev/packages/firebase_messaging); [license](https://pub.dev/packages/firebase_messaging/license)
- **npm / React Native**: Huawei publishes `@hmscore/react-native-hms-push` (6.12–6.13.x; an ecosyste.ms index lists 6.13.0-300 as released about 9 months earlier) and a separate `@hmscore/react-native-hms-push-fcm` (6.3.0-304). There are matching Cordova and Ionic packages. No unified FCM+HMS React Native package was found. — [npm @hmscore/react-native-hms-push](https://npmjs.com/package/@hmscore/react-native-hms-push); [npm react-native-hms-push-fcm](https://www.npmjs.com/package/@hmscore/react-native-hms-push-fcm); [ecosyste.ms](https://packages.ecosyste.ms/registries/npmjs.org/packages/@hmscore%2Freact-native-hms-push-fcm)
- **MixPush** (github.com/taoweiji/MixPush): an Android hybrid push SDK with a core module plus per-vendor modules (mixpush-mi, -huawei, -oppo, -vivo, -meizu). It has a server-side `MixPushSender` and Maven artifacts under `io.github.mixpush` (version 2.4.0 seen in docs). Sources disagree on whether the extra channel is APNs or FCM. Its docs say OPPO, vivo and Meizu require a company entity to register. — [DeepWiki MixPush](https://deepwiki.com/taoweiji/MixPush); [vendor integrations](https://deepwiki.com/taoweiji/MixPush/3.2-vendor-integrations); [Maven Central mixpush-mi](https://central.sonatype.com/artifact/io.github.mixpush/mixpush-mi)
- LeanCloud has also published `mixpush-hms` and `avoscloud-mixpush` artifacts, which are tied to the LeanCloud backend. — [Maven cn.leancloud mixpush-hms](https://central.sonatype.com/artifact/cn.leancloud/mixpush-hms)
- Commercial China-OEM aggregators (Aliyun EMAS Push, Tencent Cloud TPNS/IM vendor channels, JPush/EngageLab, GeTui) bundle vendor channels but are hosted services, not self-hosted libraries. — [Aliyun vendor channel integration](https://help.aliyun.com/en/document_detail/434676.html); [Tencent Cloud vendor channel docs](https://intl.cloud.tencent.com/document/product/1047/73890); [EngageLab](https://www.engagelab.com/docs/app-push/client-sdk-reference/android-sdk/push-instructions-for-overseas-mobile-manufacturer-channels)
- Go (`withgame/go-app-push`) and PHP (`ysnows/unified_push`) server-side packages exist for multi-vendor sending, but they are small and their maintenance is unknown. — [pkg.go.dev go-app-push](https://pkg.go.dev/github.com/withgame/go-app-push); [Packagist unified_push](https://packagist.org/packages/ysnows/unified_push)

### Inferences
- The gap for Todi Push is a cross-platform (Flutter first) client plus a Node server SDK that: (a) detects GMS vs HMS at runtime, (b) wraps the official `firebase_messaging` and `huawei_push` as federated or optional dependencies, (c) normalizes token, message and click events into one stream, and (d) has a matching server router that sends to FCM v1 / HMS Push Kit / APNs by token type. None of the found packages does (a) through (d) together, and none is outside China and OEM-focused.
- MixPush shows the architecture works (core plus per-vendor modules plus a sender), but it is China-focused and Android-only. Todi Push could use a similar modular layout.
- Huawei's "Push-FCM proxy" (huawei_push_fcm) is a partial alternative, letting Huawei's server send to FCM devices. Todi Push should explain how it differs (no Huawei cloud in the path for GMS devices; APNs included).

### Gaps
- Exact pub.dev download counts and last-release dates for most community packages were not collected. The huawei_push "300 downloads" figure looks wrong and needs checking.
- The GitHub repos of JPush and GeTui Flutter plugins (`jpush_flutter`, `getuiflut`) were not checked in this pass. Both exist from general knowledge but are tied to hosted services.
- The last commit date and star count for MixPush were not retrieved.

## 3. UnifiedPush and ntfy

### Takeaway
UnifiedPush is a live, actively funded (NLnet grant), decentralized Android push protocol. As of January 2026 its spec requires Web Push encryption (RFC 8291) and VAPID (RFC 8292). It has several distributors (ntfy, NextPush, Sunup, Conversations, KUnifiedPush) and a Flutter library. Supporting it as an optional provider is practical. On the server it is effectively Web Push, so a Node SDK can reuse standard Web Push code. It serves a niche (FOSS, de-Googled phones), not mass-market MENA users.

### Cited Findings
- The January 2026 five-year retrospective reports more than 20 supporting apps (count from end of 2023), including Element, FluffyChat, Fedilab, Mastodon, IronFox/Fennec and Nextcloud (being merged). — [F-Droid: 5 years of UnifiedPush (2026-01-08)](https://f-droid.org/fr/2026/01/08/unifiedpush-5-years.html)
- Distributors: ntfy (the default recommendation since early 2022), NextPush, KUnifiedPush (Linux), Conversations, and Sunup (uses Mozilla autopush; a self-hostable backend is being merged). Gotify support was dropped. — [F-Droid 2026 retrospective](https://f-droid.org/fr/2026/01/08/unifiedpush-5-years.html)
- The spec was updated to require RFC 8291 encryption and RFC 8292 VAPID, aligning it with Web Push so that servers can treat UnifiedPush endpoints like web push. — [F-Droid 2026 retrospective](https://f-droid.org/fr/2026/01/08/unifiedpush-5-years.html)
- A Flutter library porting the core connector has existed since 2021. React Native is not mentioned. The maintainer has worked full-time since the end of 2024, funded by NLnet. — [F-Droid 2026 retrospective](https://f-droid.org/fr/2026/01/08/unifiedpush-5-years.html)
- NextPush 2.4.1 was added to F-Droid on 2026-05-06, after 2.4.0 (February 2026) and 2.3.5 (January 2026). — [F-Droid NextPush](https://f-droid.org/en/packages/org.unifiedpush.distributor.nextpush)
- Some distributors have compatibility issues: the FOSSWarn wiki (edited 2026-02-20) warns about Conversations as a distributor and suggests ntfy or Sunup instead. — [FOSSWarn wiki](https://github.com/nucleus-ffm/foss_warn/wiki/What-is-UnifiedPush-and-how-to-select-a-distributor)
- The general explainer is the 2022 F-Droid article (dated). — [F-Droid 2022](https://f-droid.org/en/2022/12/18/unifiedpush.html)

### Inferences
- Adding UnifiedPush as an optional third Android provider (after FCM and HMS) costs little on the server side (Web Push with VAPID) and matches the "self-hosted, no middleman" positioning. ntfy can be self-hosted by the app operator.
- It requires end users to install a distributor app, so it is a fallback for privacy users and de-Googled phones, not a primary MENA channel.

### Gaps
- No 2026 ntfy Android release notes were found. The current version and maintenance cadence of the UnifiedPush Flutter package (`unifiedpush` on pub.dev) were not verified.
- Whether UnifiedPush now ships an "embedded FCM distributor" fallback in its Android library was not confirmed in this pass.

## 4. Licensing and trademarks

### Takeaway
All the client-side wrappers Todi Push would depend on are under permissive licenses: firebase_messaging is BSD-3-Clause and Huawei's hms-flutter-plugin / huawei_push is Apache-2.0. An MIT or Apache-2.0 library can declare them as dependencies without problems. The catch is the proprietary native binaries underneath (the HMS Core SDK and Google Play services), which are governed by vendor terms of service that each app developer accepts. Todi Push should depend on them, not vendor or redistribute them. Using the names "Firebase" and "Huawei" descriptively ("works with Firebase Cloud Messaging and Huawei Push Kit") is normal nominative use. The names should not appear in the package's own brand name.

### Cited Findings
- `firebase_messaging` is BSD-3-Clause (Copyright 2017 The Chromium Authors header) and passes pub.dev's OSI-approved license check. — [pub.dev firebase_messaging license](https://pub.dev/packages/firebase_messaging/license); [score](https://pub.dev/packages/firebase_messaging/score)
- `huawei_push` is listed on pub.dev as Apache-2.0: "Huawei Push Kit Flutter Plugin is licensed under Apache 2.0 license". — [pub.dev huawei_push](https://pub.dev/packages/huawei_push)
- The HMS-Core/hms-flutter-plugin repo and its individual plugin READMEs state Apache-2.0. — [GitHub hms-flutter-plugin (availability README)](https://github.com/HMS-Core/hms-flutter-plugin/blob/master/flutter-hms-availability); [ecosyste.ms repo metadata](https://repos.ecosyste.ms/hosts/GitHub/repositories/HMS-Core/hms-flutter-plugin)
- The plugin license covers only the wrapper code. The proprietary HMS Core SDK binaries it pulls from Huawei's Maven repo are governed separately by Huawei developer terms. A search found that the "Licensing and Terms" sections exist but did not return their text. — [HMS Core Plugin overview](https://developer.huawei.com/consumer/en/doc/overview/HMS-Core-Plugin)
- Xiaomi's push technology terms specify contracting entities by region (for example, Xiaomi Singapore Pte. Ltd. for regions outside the EU, UK, India, Russia and the PRC). This shows that OEM SDK terms bind the app developer, not the library author. — [Xiaomi Technology Terms of Service](https://dev.mi.com/xiaomihyperos/documentation/detail?pId=1699)

### Inferences
- From general knowledge, not verified in this pass: firebase-android-sdk and firebase-ios-sdk are Apache-2.0 on GitHub. FCM on Android also depends on the proprietary Google Play services runtime on the device. Neither is a copyleft problem for an MIT/Apache library.
- Recommended pattern: list `firebase_messaging` and `huawei_push` as normal pub dependencies (or split into federated packages `todi_push_fcm` and `todi_push_hms`, so apps that ship only to Google Play don't pull the HMS Maven repo, and vice versa). Never copy HMS AARs into the repo. Document that the app developer must accept the Firebase and Huawei AppGallery Connect terms.
- Trademark: use descriptive phrasing ("for Firebase Cloud Messaging and Huawei Push Kit"). Avoid logos and any implied endorsement. Google publishes Firebase brand guidelines that permit referential use. Huawei's brand policy was not checked.

### Gaps
- The text of the HMS Core SDK terms of use (redistribution clauses, restrictions on use with competing services) was not retrieved. This needs to be read on developer.huawei.com before launch.
- Firebase and Huawei trademark guidelines were not fetched. The trademark guidance above is inference.
- The LICENSE files of firebase-android-sdk and firebase-ios-sdk were not directly verified.

## 5. Other OEM push services (Xiaomi, OPPO, vivo, Honor, Meizu) and China's unified push

### Takeaway
For a MENA/global audience, only Huawei HMS is clearly worth supporting beyond FCM and APNs. Honor (overseas push for enterprise accounts) and OPPO (overseas push except Western Europe and North America, app must be in the OPPO store) are possible later additions. Xiaomi global push appears to have been shut down outside mainland China in April 2024, although Xiaomi's docs still describe global regions, so the sources conflict. vivo and Meizu push are China-only. Global Xiaomi, OPPO and vivo phones ship with GMS, so FCM already reaches them. China's Unified Push working committee is moving slowly and is irrelevant outside China.

### Cited Findings
- **Overseas OEM channel matrix (EngageLab, page last updated about 3 years ago, so roughly 2023)**: Huawei is supported outside mainland China (enterprise account or real-name individual account; no store release needed). Honor is supported (Honor enterprise developer account, register on the overseas push platform, no store release needed). OPPO is supported except Western Europe and North America (enterprise account; the app must be released in the OPPO overseas store, which covers only certain regions). FCM has no regional limits and is recommended for Xiaomi global devices. Xiaomi, vivo and Meizu are mainland China only. — [EngageLab overseas OEM channels](https://www.engagelab.com/docs/app-push/client-sdk-reference/android-sdk/push-instructions-for-overseas-mobile-manufacturer-channels)
- **Xiaomi**: WebEngage states that Mi Push outside mainland China was shut down from 2024-04-02. The MIUI 13 security white paper says Mi Push accepts no new apps, only existing ones. — [WebEngage Xiaomi Push](https://docs.webengage.com/docs/xiaomi-push-integration); [MIUI 13 Security White Paper](https://trust.mi.com/docs/miui-security-white-paper-global/5/4). Contradicting this, Xiaomi's own docs (updated October–December 2024) still describe the non-China SDK (5.0.2 or later), data centers in Mumbai, Frankfurt, Moscow and Singapore, and region selection in the server sender. — [Xiaomi Push activation guide](https://dev.mi.com/xiaomihyperos/documentation/detail?pId=1691); [Query device region (2024-12)](https://dev.mi.com/xiaomihyperos/documentation/detail?pId=1705)
- **vivo**: the 2023 table lists vivo as China-only. Tencent Cloud changelogs from September and December 2025 mention vivo notification types and SDK upgrades but no overseas expansion. — [EngageLab](https://www.engagelab.com/docs/app-push/client-sdk-reference/android-sdk/push-instructions-for-overseas-mobile-manufacturer-channels); [Tencent Cloud changelog](https://intl.cloud.tencent.com/document/product/1047/60545)
- **Business entity**: MixPush docs state that OPPO, vivo and Meizu push registration requires a company entity. EngageLab lists enterprise accounts for OPPO and Honor overseas. — [DeepWiki MixPush vendor integrations](https://deepwiki.com/taoweiji/MixPush/3.2-vendor-integrations); [EngageLab](https://www.engagelab.com/docs/app-push/client-sdk-reference/android-sdk/push-instructions-for-overseas-mobile-manufacturer-channels)
- **China Unified Push Alliance**: became the "Unified Push Working Committee" (统一推送工作委员会) in April 2022. In May 2025 it published its first update in about 18 months: 17 brands (Huawei, Honor, OPPO, vivo, Xiaomi and others) support its standard for notification-bar messages, and it plans to start ID-interoperability standards in 2025. No implemented standard was found. A 2023 36Kr piece called its prospects bleak. — [IT之家 2025-05](https://www.ithome.com/0/852/629.htm); [36Kr 2023](https://www.36kr.com/p/2492486552278915); [ifanr](https://www.ifanr.com/1422728.md)

### Inferences
- MENA priorities: FCM covers Samsung, Xiaomi, OPPO, vivo, realme and other global-ROM devices. HMS covers post-2019 Huawei devices (significant in the Gulf, Egypt and elsewhere in the region). APNs covers iOS. Honor devices sold globally after 2020 ship with GMS, so Honor Push is low priority. OPPO Push requires an OPPO store listing and an enterprise account, which is a heavy burden for a niche gain.
- Design the provider interface so community plugins can add OEM channels later (a MixPush-style modular layout), but ship v1 with FCM + HMS + APNs (+ optional UnifiedPush).

### Gaps
- Honor's and vivo's own developer portals were not fetched. Honor overseas support is based on a roughly 2023 third-party source.
- The Xiaomi global shutdown conflict remains unresolved (third-party shutdown notice vs Xiaomi docs updated in 2024).
- No market-share figures for Huawei, HMS-only devices in MENA were collected in this pass.

## 6. Signals of demand

### Takeaway
The demand signals are indirect but consistent: FCM tokens fail on Huawei devices without GMS, Expo users ask for HMS, OneSignal's HMS path has had bugs, and every major engagement SaaS markets HMS support as a differentiator. No dedicated Reddit or Stack Overflow thread about Flutter FCM+HMS was surfaced in this pass.

### Cited Findings
- Newer Huawei devices lack Google services, so `FirebaseMessaging` returns an empty token (PlayFab forum). — [PlayFab community](https://community.playfab.com/answers/49117/view.html)
- Expo users ask whether Expo push works on HMS devices. — [Expo forum](https://forums.expo.dev/t/hms-push-notification/34935)
- Related FlutterFire `getToken` failures: "Firebase Installations Service is unavailable" and `SERVICE_NOT_AVAILABLE` issues. These are not exclusively Huawei problems. — [flutterfire #7072](https://github.com/firebase/flutterfire/issues/7072); [firebase-android-sdk #4053](https://github.com/firebase/firebase-android-sdk/issues/4053); [flutterfire #17729](https://github.com/firebase/flutterfire/issues/17729)
- OneSignal's HMS click listener bug (v5), and a related OneSignal Flutter issue. — [OneSignal-Android-SDK #2020](https://www.github.com/OneSignal/OneSignal-Android-SDK/issues/2020); [OneSignal-Flutter-SDK #724](https://github.com/OneSignal/OneSignal-Flutter-SDK/issues/724)
- A Home Assistant community feature request asks for Huawei push services. — [Home Assistant community](https://community.home-assistant.io/t/please-support-huawei-services-for-push-notifications/684128)
- Many community forks and duplicates of Huawei push plugins exist on pub.dev (`huawei_push_forked`, `huawei_push_plus`, `hua_wei_push_plugin`, `fz_hms_push_kit`), which shows developers repeatedly re-wrapping HMS push. — [pub.dev huawei_push_forked](https://pub.dev/packages/huawei_push_forked)

### Inferences
- Demand is real but specialized: teams that ship to AppGallery and Google Play from one Flutter codebase, mostly in MENA, China-adjacent regions and parts of Africa and Asia. The repeated re-wrapping of HMS on pub.dev suggests that a well-maintained unified package would get adoption.

### Gaps
- No Reddit (r/FlutterDev) threads or Stack Overflow question counts were collected. The search returned no direct matches, so a targeted manual search is still needed.
- The issue-tracker contents of HMS-Core/hms-flutter-plugin (open issue count, response times) were not checked.
