# Changelog

## 0.1.0

- First release: FCM HTTP v1, Huawei Push Kit v1 and APNs (HTTP/2, .p8 token auth) behind one `Wasla.send`.
- Async-first API (`send`, `send_many`) with blocking wrappers (`send_sync`, `send_many_sync`).
- `invalid_tokens`, `SendResult` dataclass, injectable `httpx` transport.
