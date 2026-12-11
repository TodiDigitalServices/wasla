# Contributing to Wasla

Thank you for helping. Bug reports, fixes, documentation and new platforms are all welcome.

- **Found a bug?** [Open an issue](https://github.com/TodiDigitalServices/wasla/issues/new/choose) with the package, its version and the steps to reproduce it.
- **Have a question or an idea?** Start a [discussion](https://github.com/TodiDigitalServices/wasla/discussions).
- **Found a security problem?** Do not open a public issue. Follow [SECURITY.md](SECURITY.md).

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## How the repository is laid out

Wasla is one repository with seven packages. They share one version number; each has its own changelog and tests.

| Folder | Package | Published to |
|---|---|---|
| [`flutter/`](flutter/) | Flutter plugin (Android, iOS, macOS) | pub.dev: `wasla` |
| [`android/`](android/) | Native Android library | JitPack: `com.github.TodiDigitalServices:wasla` |
| [`apple/`](apple/) | Native Swift package (root `Package.swift`) | Swift Package Manager |
| [`server-node/`](server-node/) | Node.js server SDK | npm: `@todiai/wasla` |
| [`server-php/`](server-php/) | PHP server SDK | Packagist: `todiai/wasla` |
| [`server-python/`](server-python/) | Python server SDK | PyPI: `todiai-wasla` |
| [`server-go/`](server-go/) | Go server SDK | Go modules |
| [`site/`](site/) | The website and documentation, in English and Arabic | [wasla.todiai.com](https://wasla.todiai.com) |

## Making a change

1. Fork the repository and create a branch from `main`.
2. Make your change, with tests.
3. Run the tests for every package you touched (commands below).
4. Open a pull request into `main` and fill in the template.

Nobody pushes to `main` directly, maintainers included. A pull request merges when:

- all seven CI jobs pass (Node.js, PHP, Python, Go, Flutter, Android, Swift),
- CodeQL finds no new high-severity alert,
- a code owner has approved it and every review thread is resolved.

Pull requests are squash-merged, so the pull request title becomes the commit message. Write it as a short
sentence that says what changed, for example "APNs: retry once on an expired provider token".

## Rules that keep the packages consistent

- **Same behaviour on every server.** The Node.js, PHP, Python and Go SDKs send the same requests to FCM,
  Huawei and APNs and report the same error codes. If you change one, change the others in the same pull
  request, or open an issue that lists what is left.
- **Same registration on every client.** Clients return `{ provider, token, env? }` and nothing else.
  A new field needs an issue first, because all seven packages and the documentation have to agree.
- **No new runtime dependencies** without discussing it first. The Node.js and Go SDKs have none, and PHP
  needs only curl and openssl.
- **Tests do not touch the network.** Use the injectable HTTP client or transport that each SDK provides.
- **Update the changelog** of each package you changed (`<package>/CHANGELOG.md`), and the documentation in
  `site/content/` when behaviour changes. Documentation changes need both the English and the Arabic text.

## Running the tests

These are the same commands CI runs.

| Package | Needs | Command (from the package folder) |
|---|---|---|
| `server-node/` | Node.js 20+ | `npm install && npm run typecheck && npm test` |
| `server-php/` | PHP 8.1+ with curl and openssl | `composer install && composer test` |
| `server-python/` | Python 3.9+ | `pip install pytest "httpx[http2]" cryptography && python -m pytest` |
| `server-go/` | Go 1.22+ | `gofmt -l . && go vet ./... && go test -race ./...` |
| `flutter/` | Flutter stable | `flutter pub get && flutter analyze --no-fatal-infos && flutter test` |
| `android/` | JDK 17 | `./gradlew :wasla:testDebugUnitTest :wasla:assembleRelease` |
| Swift (repository root) | Xcode 15+ on macOS | `swift test` |

To preview the website, run `python3 site/build.py` and open `site/index.html`.

## Credentials and test devices

Never commit real credentials. These files are in `.gitignore`, and GitHub push protection rejects known key
formats: `*.p8`, service account JSON, `google-services.json`, `agconnect-services.json`,
`GoogleService-Info.plist` and `.env`.

To try a change on a real device, use the sample apps in [`flutter/example/`](flutter/example/),
[`android/sample/`](android/sample/) and [`apple/Sample/`](apple/Sample/) with your own Firebase, Huawei or
Apple project.

## Releases

Maintainers publish releases. **All seven packages share one version number** and are released together, so
`0.1.2` of the Flutter plugin works with `0.1.2` of every server SDK. Versions follow
[semantic versioning](https://semver.org); while Wasla is at 0.x, a minor version may contain breaking
changes, and the changelog says so.

A release sets the same version in every package manifest, adds an entry to every `CHANGELOG.md`, and then:

| Package | How it is published |
|---|---|
| Android, Swift, PHP | the tag `vX.Y.Z` (JitPack, Swift Package Manager and Packagist read it) |
| Go | the tag `server-go/vX.Y.Z` |
| Python | the tag `server-python/vX.Y.Z` (CI publishes to PyPI) |
| Node.js, Flutter | a maintainer runs `npm publish` and `flutter pub publish` |

Release tags cannot be moved or deleted.

## License

Wasla is licensed under [Apache-2.0](LICENSE). As section 5 of the license says, anything you contribute is
under the same license, with no extra terms. Make sure you have the right to contribute the code you send.

Questions about contributing: [contact@todiai.com](mailto:contact@todiai.com).
