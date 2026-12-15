# Changelog

## Unreleased

- Timeouts: every request to FCM, Huawei and APNs (OAuth token requests included) has a time limit of 10 seconds, connecting included. Change it with `new Wasla(..., timeout: 5)` or per provider with `new FcmProvider($account, timeout: 5)`; 0 disables the limit. The built-in curl client used 15 seconds before.
- Retries: `Wasla::send` and `sendMany` try a temporary failure again, 2 more times by default, with a growing wait (`retries` and `retryDelay` in milliseconds on the `Wasla` constructor, by name; `retries: 0` turns it off). A `Retry-After` header is honoured; a wait longer than 30 seconds is left to you.
- `SendResult` has two new fields: `retryable` (no response, 429, 5xx, an expired FCM or APNs credential, Huawei code 81000001, an OAuth outage) and `retryAfter` (seconds).
- Changed error codes: a request to FCM or Huawei that gets no response now returns `NETWORK_ERROR` instead of `UNEXPECTED_ERROR`, and a request to any provider that runs out of time returns `TIMEOUT` (APNs returned `NETWORK_ERROR` for this before). A failed OAuth token request is still `AUTH_FAILED`.
- Custom HTTP clients: throw `Todi\Wasla\Http\TimeoutException` on a timeout to get `TIMEOUT`; any other exception is `NETWORK_ERROR`.

## 0.1.2

- All Wasla packages now share one version number: every package is released together as 0.1.2.
- Same code as 0.1.0. New README with links to the guides.

## 0.1.0

- First release: FCM HTTP v1, Huawei Push Kit v1 and APNs (HTTP/2, .p8 token auth) behind one `Wasla::send`.
- `sendMany`, `Wasla::invalidTokens`, injectable HTTP client.
