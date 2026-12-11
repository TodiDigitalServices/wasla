# todiai/wasla (PHP)

**Send push notifications to every device with one call.** Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* No dependencies beyond PHP 8.1 with curl and openssl.
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](../server-node/).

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

License: Apache-2.0, see [NOTICE](NOTICE).
