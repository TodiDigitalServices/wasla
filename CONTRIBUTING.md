# Contributing to Wasla

Thanks for helping. Bug reports, fixes and new platforms are all welcome.

## Ground rules

- Every change goes through a pull request into `main`; CI must pass before it merges.
- Keep the same behaviour across packages: the Node, PHP, Python and Go SDKs send the same requests and report the
  same errors. If you change one, change the others or open an issue for them.
- Add or update tests with your change.

## Running the tests

| Package | Command |
|---|---|
| `server-node/` | `npm install && npm test` |
| `server-php/` | `composer install && composer test` |
| `server-python/` | `pip install pytest "httpx[http2]" cryptography && python -m pytest` |
| `server-go/` | `go test ./...` |
| `flutter/` | `flutter test` |
| `android/` | `./gradlew :wasla:testDebugUnitTest` |
| Swift (repo root) | `swift test` |

## Questions

Open a [discussion or issue](https://github.com/TodiDigitalServices/wasla/issues), or email contact@todiai.com.
