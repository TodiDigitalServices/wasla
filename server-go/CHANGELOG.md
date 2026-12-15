# Changelog

## Unreleased

- Every request to FCM, HMS and APNs now has a time limit (`Config.Timeout`, 10 seconds by default), so one stalled connection cannot hang `Send` or `SendMany`.
- `Result` has two new fields: `Retryable` (no response, 429, 5xx or a rejected access token) and `RetryAfter` (the provider's Retry-After header).
- `Send` tries temporary failures again: `Config.Retries` (default 2, negative turns it off) and `Config.RetryDelay` (default 500 ms, doubled on each retry). It waits for Retry-After when the provider sent one, and stops when `ctx` is done.
- Changed: when FCM or HMS cannot be reached, `Result.Error` is now `NETWORK_ERROR`, or `TIMEOUT` when the time limit ran out, instead of `UNEXPECTED_ERROR`. APNs reports `TIMEOUT` for a request that ran out of time.
- After an APNs request times out, the next one opens a new connection instead of reusing the stalled one.

## 0.1.2

- All Wasla packages now share one version number: every package is released together as 0.1.2.
- Same code as 0.1.0. New README with links to the guides.

## 0.1.0

- First release: FCM HTTP v1, Huawei Push Kit v1 and APNs (HTTP/2, .p8 token auth) behind one `Wasla.Send`.
- `SendMany` (concurrent, order preserved), `InvalidTokens`, injectable `*http.Client`.
