<p align="center">
  <img src="https://avatars.githubusercontent.com/TodiDigitalServices?s=200" alt="Todi Digital Services" width="96">
</p>

<h1 align="center">Wasla for Python</h1>

<p align="center">
  <b>Send push notifications to every device with one call.</b>
</p>

<p align="center">
  <a href="https://wasla.todiai.com/docs/server/python/"><b>Guide</b></a> ·
  <a href="https://wasla.todiai.com/docs/"><b>All docs</b></a> ·
  <a href="https://github.com/TodiDigitalServices/wasla"><b>GitHub</b></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/todiai-wasla/"><img src="https://img.shields.io/pypi/v/todiai-wasla?label=pypi" alt="PyPI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml"><img src="https://github.com/TodiDigitalServices/wasla/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/TodiDigitalServices/wasla/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* Async-first (`asyncio`), with a blocking wrapper for sync code. Python 3.9+.
* Only two dependencies: `httpx` (HTTP/2 for APNs) and `cryptography` (JWT signing).
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](https://www.npmjs.com/package/@todiai/wasla) and the [PHP SDK](https://packagist.org/packages/todiai/wasla).

## Install

```bash
pip install todiai-wasla
```

## Usage

```python
import os
from wasla import Wasla, FcmProvider, HmsProvider, ApnsProvider, invalid_tokens

wasla = Wasla(
    # Firebase: Project settings > Service accounts > Generate new private key
    fcm=FcmProvider(service_account="/secure/firebase-service-account.json"),
    # Huawei: AppGallery Connect > Project settings > App information
    hms=HmsProvider(os.environ["HMS_APP_ID"], os.environ["HMS_APP_SECRET"]),
    # Apple: Certificates, Identifiers & Profiles > Keys (.p8)
    apns=ApnsProvider(
        key="/secure/AuthKey_ABC123DEFG.p8",
        key_id="ABC123DEFG",
        team_id="TEAMID1234",
        bundle_id="com.example.app",
    ),
)

# device is what the app sent you: {"provider": "fcm"|"hms"|"apns", "token": "...", "env": "sandbox"?}
result = await wasla.send(device, {
    "title": "طلبك وصل",
    "body": "Order #7 is at your door",
    "data": {"orderId": "7"},
})

if not result.ok and result.invalid_token:
    ...  # delete device from your database

results = await wasla.send_many(devices, {"body": "Sale starts now"})  # concurrent, order preserved
for token in invalid_tokens(results):
    ...  # delete
```

`send` never raises for delivery problems: check `result.ok`, `result.error` and `result.invalid_token`.
`SendResult` is a dataclass with `provider`, `token`, `ok`, `id`, `status`, `error`, `detail`,
`invalid_token`, `retryable` and `retry_after`.

From sync code (scripts, Django views, Celery tasks) use the blocking variants. They run on a private
background event loop owned by the `Wasla` instance, so connections and tokens are still reused:

```python
result = wasla.send_sync(device, {"title": "Hi"})
results = wasla.send_many_sync(devices, {"title": "Hi"})
```

Credentials can be given as files or as values: `FcmProvider(service_account=...)` takes a path, the JSON
string or a parsed `dict`; `ApnsProvider(key=...)` takes a path or the PEM contents of the `.p8` file.
`ApnsProvider(production=False)` sends to the APNs sandbox by default; a device's `"env": "sandbox"` always
picks the sandbox host.

### Timeouts and retries

Every request to FCM, HMS and APNs (OAuth token requests included) has a time limit of 10 seconds. A
request that takes longer fails with `error == "TIMEOUT"`; other connection problems are `"NETWORK_ERROR"`.

A temporary failure is marked `result.retryable`: no response, HTTP 429 or 5xx, or an expired access token.
`send` tries those again by itself, up to 2 more times, waiting about 0.5 s and then 1 s (or the time the
provider asked for in `Retry-After`, exposed as `result.retry_after`, in seconds). If the provider asks for
more than 30 seconds, `send` returns the result instead of waiting. A result that still says `retryable` is
worth queueing and sending again later.

```python
wasla = Wasla(
    fcm=FcmProvider(service_account="firebase.json"),
    apns=ApnsProvider(..., timeout=5),  # a provider's own timeout wins
    timeout=10,       # seconds per request; 0 disables the limit
    retries=2,        # extra attempts; 0 turns retries off
    retry_delay=0.5,  # seconds before the first retry; doubles each time
)
```

A request that times out may still have reached the push service, so a retried send can, in rare cases,
deliver the same notification twice. Set `retries=0` if that matters more to you than a lost message, or
give messages a `collapse_key` so a duplicate replaces the first one.

### Message fields

`title`, `body`, `data` (values are sent as strings), `image`, `sound`, `badge`, `silent` (data-only, best
effort), `priority` (`"high"`|`"normal"`), `ttl` (seconds), `collapse_key` (or `collapseKey`), `channel_id`
(or `channelId`, Android), and `overrides` (`fcm`, `hms`, `apns.headers`, `apns.payload`) for raw provider
fields.

### FastAPI and Django

Create one `Wasla` instance when the process starts and reuse it, so OAuth tokens, the APNs provider token
and the APNs HTTP/2 connection are reused across sends. Do not build a new instance per request.

```python
# FastAPI
from contextlib import asynccontextmanager
from fastapi import FastAPI

wasla = Wasla(fcm=FcmProvider(service_account="firebase.json"))

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await wasla.close()

app = FastAPI(lifespan=lifespan)

@app.post("/notify")
async def notify(device: dict):
    result = await wasla.send(device, {"title": "Hi"})
    return {"ok": result.ok}
```

In Django (sync views, Celery workers), put the instance in a module such as `myapp/push.py` and call
`wasla.send_sync(...)`; call `wasla.close_sync()` on shutdown if you need a clean exit. In async views,
`await wasla.send(...)`.

### Testing your own code

Pass an `httpx` transport to any provider to run without the network:

```python
import httpx
fcm = FcmProvider(service_account=account, transport=httpx.MockTransport(handler))
```

## Tests

```bash
pip install -e ".[test]" && python -m pytest
```

## The rest of Wasla

Every client returns the same registration, `{ provider, token, env? }`, and every server SDK accepts it.

| Package | Install | Docs |
|---|---|---|
| Flutter (Android, iOS, macOS) | `flutter pub add wasla` | [Guide](https://wasla.todiai.com/docs/flutter/) |
| Android (Kotlin, Java) | `com.github.TodiDigitalServices:wasla` on JitPack | [Guide](https://wasla.todiai.com/docs/android/) |
| iOS and macOS (Swift) | Swift Package: `https://github.com/TodiDigitalServices/wasla` | [Guide](https://wasla.todiai.com/docs/ios/) |
| Node.js server | `npm install @todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/node/) |
| PHP server | `composer require todiai/wasla` | [Guide](https://wasla.todiai.com/docs/server/php/) |
| Go server | `go get github.com/TodiDigitalServices/wasla/server-go` | [Guide](https://wasla.todiai.com/docs/server/go/) |

## Help

- Questions: [Discussions](https://github.com/TodiDigitalServices/wasla/discussions)
- Bugs: [open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose)
- Security problems: [report privately](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
- Changes in each version: [CHANGELOG](https://github.com/TodiDigitalServices/wasla/blob/main/server-python/CHANGELOG.md)

## License

Apache-2.0. If you ship Wasla, keep the credit from the [NOTICE](https://github.com/TodiDigitalServices/wasla/blob/main/server-python/NOTICE) file in your app's open-source licenses screen or documentation, as the license requires.

<p align="center">
  Built and maintained by <a href="https://todiai.com">Todi Digital Services</a>.
</p>
