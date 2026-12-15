# Changelog

## Unreleased

- Every request to FCM, HMS and APNs, including OAuth token requests, now has a time limit of 10 seconds for the whole request. Change it with `Wasla(timeout=...)` or a provider's own `timeout` (seconds; 0 disables it). The providers' `timeout` used to default to 30 seconds and was applied to each network step separately.
- `SendResult` has two new fields: `retryable` (the same send can succeed later: no response, 429, 5xx or an expired access token) and `retry_after` (seconds, from the provider's `Retry-After` header).
- `Wasla.send` retries temporary failures by itself: `retries` (default 2, 0 turns it off) and `retry_delay` (default 0.5 seconds, doubles each time). It waits for `Retry-After` when the provider sends one, and returns the result instead when that wait is longer than 30 seconds. A retried send after a timeout can, in rare cases, deliver twice.
- Changed error codes: a request that times out now fails with `TIMEOUT` on every provider (APNs used to report `NETWORK_ERROR`). A connection failure on FCM or HMS is now `NETWORK_ERROR`; it used to surface as `UNEXPECTED_ERROR` from `Wasla.send` and as a raised `httpx` exception from `FcmProvider.send` / `HmsProvider.send`.
- An OAuth token request that fails because of a network problem, 429 or 5xx is still `AUTH_FAILED`, now with `retryable` set.
- APNs: a connection that stops answering is dropped after a timeout, so the next request opens a new one.

## 0.1.2

- All Wasla packages now share one version number: every package is released together as 0.1.2.
- Same code as 0.1.0. New README with links to the guides.

## 0.1.0

- First release: FCM HTTP v1, Huawei Push Kit v1 and APNs (HTTP/2, .p8 token auth) behind one `Wasla.send`.
- Async-first API (`send`, `send_many`) with blocking wrappers (`send_sync`, `send_many_sync`).
- `invalid_tokens`, `SendResult` dataclass, injectable `httpx` transport.
