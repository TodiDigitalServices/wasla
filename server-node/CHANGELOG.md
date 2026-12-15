## Unreleased

* Every request to FCM, Huawei and APNs now has a time limit: 10 seconds by default, set with `timeout`.
  Before, a connection that never answered could hang `send` and `sendMany` forever.
* Temporary failures are retried: no response, 429 and 5xx, up to `retries` times (default 2) with a growing wait.
  `Retry-After` is respected.
* New result fields `retryable` and `retryAfter`, so you know which failed sends to queue for later.
* FCM and Huawei network failures now report `NETWORK_ERROR` or `TIMEOUT` instead of `UNEXPECTED_ERROR`.
* APNs: a stalled HTTP/2 connection is dropped and reopened. A late close of an old connection no longer
  removes the connection that replaced it.

## 0.1.2

* All Wasla packages now share one version number: every package is released together as 0.1.2.
* Same code as 0.1.0. New README with links to the guides.

## 0.1.0

* First release: `Wasla.send` and `sendMany` routing to FCM HTTP v1, HMS Push Kit and APNs (HTTP/2, .p8).
* Zero runtime dependencies. Dead-token detection via `invalidToken`.
