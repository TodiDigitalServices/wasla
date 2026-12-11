# todiai-wasla (Python)

**Send push notifications to every device with one call.** Wasla routes each message to Firebase Cloud
Messaging, Huawei HMS Push Kit or Apple APNs, based on the device the app registered.

* Self-hosted: your credentials and your users' tokens stay on your server.
* Async-first (`asyncio`), with a blocking wrapper for sync code. Python 3.9+.
* Only two dependencies: `httpx` (HTTP/2 for APNs) and `cryptography` (JWT signing).
* Tells you which tokens are dead, so you can delete them.
* Same message format as the [Node.js SDK](../server-node/) and the [PHP SDK](../server-php/).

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
`SendResult` is a dataclass with `provider`, `token`, `ok`, `id`, `status`, `error`, `detail` and
`invalid_token`.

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

### Tests

Pass an `httpx` transport to any provider to run without the network:

```python
import httpx
fcm = FcmProvider(service_account=account, transport=httpx.MockTransport(handler))
```

## Tests

```bash
pip install -e ".[test]" && python -m pytest
```

License: Apache-2.0, see [NOTICE](NOTICE).
