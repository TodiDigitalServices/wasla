<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for PHP</h1>

<p align="center">
  <b>Send push notifications to every device with one call.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/server/php/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://packagist.org/packages/todiai/wasla"><img src="https://img.shields.io/packagist/v/todiai/wasla?label=packagist" alt="Packagist"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* No dependencies beyond PHP 8.1 with curl and openssl.
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](https://www.npmjs.com/package/@todiai/wasla).

## Install

```bash
composer require todiai/wasla
```

## Usage

```php
use Todi\Wasla\Wasla;
use Todi\Wasla\Provider\{FcmProvider, HmsProvider, ApnsProvider};

$wasla = new Wasla(
    // Firebase: Project settings > Service accounts > Generate new private key
    fcm: new FcmProvider('/secure/firebase-service-account.json'),
    // Huawei: AppGallery Connect > Project settings > App information
    hms: new HmsProvider(getenv('HMS_APP_ID'), getenv('HMS_APP_SECRET')),
    // Apple: Certificates, Identifiers & Profiles > Keys (.p8)
    apns: new ApnsProvider('/secure/AuthKey_ABC123.p8', 'ABC123DEFG', 'TEAMID1234', 'com.example.app'),
);

// $device is what the app sent you: ['provider' => 'fcm'|'hms'|'apns', 'token' => '...', 'env' => 'sandbox'?]
$result = $wasla->send($device, [
    'title' => 'طلبك وصل',
    'body'  => 'Order #7 is at your door',
    'data'  => ['orderId' => '7'],
]);

if (!$result->ok && $result->invalidToken) {
    // delete $device from your database
}

$results = $wasla->sendMany($devices, ['body' => 'Sale starts now']);
foreach (Wasla::invalidTokens($results) as $token) { /* delete */ }
```

`send` never throws for delivery problems: check `$result->ok`, `$result->error` and `$result->invalidToken`.

### Timeouts and retries

Every request to FCM, Huawei and APNs has a time limit of 10 seconds. A send that fails for a temporary
reason (no response, a timeout, HTTP 429 or 5xx) is tried again up to 2 more times: the wait starts at
about 500 ms and doubles, and a `Retry-After` header from the provider is used instead when there is one.
Change any of this by name, after the providers:

```php
$wasla = new Wasla(
    fcm: new FcmProvider('/secure/firebase-service-account.json'),
    timeout: 5,       // seconds per request; 0 = no limit
    retries: 0,       // extra attempts; 0 = never retry
    retryDelay: 250,  // milliseconds before the first retry
);
```

A provider can have its own limit, `new FcmProvider($account, timeout: 3)`, which wins. If you pass your
own HTTP client to a provider, that client sets the limit.

When a send still fails, `$result->retryable` says whether trying later can work, and `$result->retryAfter`
is the number of seconds the provider asked for (Wasla does not sleep longer than 30 seconds itself: it
returns the result). `$result->error` is `TIMEOUT` when there was no answer in time and `NETWORK_ERROR`
for other connection failures.

A request that timed out may still have reached the provider, so in rare cases a retried send is
delivered twice. Set a `collapseKey` so the second copy replaces the first, or use `retries: 0`.

`sendMany` sends one device after the other, so waits add up: in a queue worker this is fine, in a web
request keep batches small or lower `timeout` and `retries`.

### Message fields

`title`, `body`, `data` (string values), `image`, `sound`, `badge`, `silent` (data-only, best effort),
`priority` (`high`|`normal`), `ttl` (seconds), `collapseKey`, `channelId` (Android), and `overrides`
(`fcm`, `hms`, `apns.headers`, `apns.payload`) for raw provider fields.

### Laravel

Bind one instance as a singleton (in `AppServiceProvider::register`) so OAuth tokens and the APNs HTTP/2
connection are reused across sends in a queue worker:

```php
$this->app->singleton(Wasla::class, fn () => new Wasla(fcm: new FcmProvider(storage_path('app/firebase.json'))));
```

## Tests

```bash
composer install && composer test
```

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| Python server | `pip install todiai-wasla` | [Guide](https://wasla.todiai.com/docs/server/python/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/server-php/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/server-php/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
