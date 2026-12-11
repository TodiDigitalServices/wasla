# Security policy

## Reporting a vulnerability

Please do not open a public issue, discussion or pull request for a security problem.

Report it privately in one of two ways:

1. **GitHub (preferred):** [Report a vulnerability](https://github.com/TodiDigitalServices/wasla/security/advisories/new)
   on the Security tab. Only the maintainers can see the report.
2. **Email:** [contact@todiai.com](mailto:contact@todiai.com) with the subject "Wasla security".

Include what you can of the following:

- the package and version (for example `@todiai/wasla` 0.1.2),
- what an attacker could do,
- steps or a small example that reproduces the problem,
- any fix you have in mind.

## What happens next

| Step | When |
|---|---|
| We confirm we received your report | within 3 working days |
| We tell you whether we can reproduce it and how serious we think it is | within 7 working days |
| We release a fix for a confirmed high or critical problem | as soon as it is ready, and we aim for 30 days |
| We publish a security advisory and credit you, if you want credit | with the fix |

Please give us the chance to release a fix before you publish details. We do not run a paid bug bounty.

## Supported versions

Every package is at 0.x. Security fixes go into the latest release of each package, so stay on the latest.

| Package | Supported |
|---|---|
| Flutter `wasla` | latest 0.x |
| Android `com.github.TodiDigitalServices:wasla` | latest 0.x |
| Swift package | latest 0.x |
| Node.js `@todiai/wasla` | latest 0.x |
| PHP `todiai/wasla` | latest 0.x |
| Python `todiai-wasla` | latest 0.x |
| Go `server-go` | latest 0.x |

## What is in scope

- The code in this repository: the seven packages, their build and release workflows, and the website source.
- Examples: a way to make a server SDK send a request to a host other than Google, Huawei or Apple; a
  credential or token written to a log; a crafted push payload that crashes or misleads a client library.

Out of scope: problems in Firebase, Huawei Push Kit or APNs themselves (report those to Google, Huawei or
Apple), and problems that need a device or server the attacker already controls.

## How Wasla handles your credentials

- Wasla is a library, not a service. There is no Wasla server, and nothing passes through Todi.
- The server SDKs send your Firebase service account, Huawei app secret and Apple `.p8` key only to Google,
  Huawei and Apple, over TLS, to get access tokens and send messages.
- The client libraries collect nothing. They return the device's push token to your app, and your app decides
  where to send it.

## Keeping your own setup safe

- Never commit `*.p8`, service account JSON, `google-services.json`, `agconnect-services.json` or `.env`
  files. Load server credentials from a secrets manager or from environment variables.
- Keep provider credentials on your server only. Never ship a service account, an app secret or a `.p8` key
  inside an app.
- Authenticate the endpoint where your app registers its device token, so one user cannot register a token
  under another user's account.
- Delete tokens that come back with `invalidToken`, and rotate any credential you think has leaked.

## How this repository is protected

- `main` accepts changes only through reviewed pull requests with passing tests; release tags cannot be
  moved or deleted.
- CodeQL scans every pull request and every push for all six languages in the repository.
- Secret scanning and push protection are on, and Dependabot watches every dependency.
- Third-party GitHub Actions are pinned to commit hashes, and the Python package is published from CI with
  PyPI trusted publishing and signed attestations, with no stored token.
