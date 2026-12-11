# Changelog

## 0.1.2

- All Wasla packages now share one version number: every package is released together as 0.1.2.
- Same code as 0.1.0. New README with links to the guides.

## 0.1.0

- First release: FCM HTTP v1, Huawei Push Kit v1 and APNs (HTTP/2, .p8 token auth) behind one `Wasla.send`.
- Async-first API (`send`, `send_many`) with blocking wrappers (`send_sync`, `send_many_sync`).
- `invalid_tokens`, `SendResult` dataclass, injectable `httpx` transport.
