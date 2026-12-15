import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http2";
import type { AddressInfo } from "node:net";
import { Wasla, type FetchLike, type PushProvider, type SendResult } from "../src/index.ts";
import { ApnsProvider, type ApnsTransport } from "../src/providers/apns.ts";
import { FcmProvider } from "../src/providers/fcm.ts";
import { HmsProvider } from "../src/providers/hms.ts";
import { ecPem, fakeFetch, rsaPem } from "./helpers.ts";

const fcmAccount = { project_id: "demo", client_email: "sa@demo.iam.gserviceaccount.com", private_key: rsaPem() };
const oauth = (): Array<[number, unknown]> => [[200, { access_token: "token", expires_in: 3600 }]];
const apnsBase = { key: ecPem().privatePem, keyId: "ABC123DEFG", teamId: "TEAM123456", bundleId: "com.todi.demo" };

/** A provider that answers with the queued results in order, repeating the last one. */
function scripted(results: Array<Partial<SendResult>>): PushProvider & { attempts: number } {
  const provider = {
    name: "fcm" as const,
    attempts: 0,
    async send(device: { token: string }): Promise<SendResult> {
      const next = results[Math.min(provider.attempts++, results.length - 1)]!;
      return { ok: false, provider: "fcm", token: device.token, invalidToken: false, ...next };
    },
  };
  return provider;
}

/** A fetch that never answers, but honours the abort signal like the real one. */
const hangingFetch: FetchLike = (_url, init) =>
  new Promise((_, reject) => init.signal?.addEventListener("abort", () => reject(new Error("aborted"))));

test("a retryable failure is tried again until it succeeds", async () => {
  const provider = scripted([{ error: "UNAVAILABLE", retryable: true }, { error: "UNAVAILABLE", retryable: true }, { ok: true }]);
  const wasla = new Wasla({ providers: [provider], retryDelay: 1 });
  const r = await wasla.send({ provider: "fcm", token: "t" }, { title: "x" });
  assert.equal(r.ok, true);
  assert.equal(provider.attempts, 3);
});

test("gives up after `retries` extra attempts and keeps the retryable flag", async () => {
  const provider = scripted([{ error: "UNAVAILABLE", retryable: true }]);
  const wasla = new Wasla({ providers: [provider], retries: 1, retryDelay: 1 });
  const r = await wasla.send({ provider: "fcm", token: "t" }, { title: "x" });
  assert.equal(r.ok, false);
  assert.equal(r.retryable, true);
  assert.equal(provider.attempts, 2);
});

test("permanent failures and retries: 0 are not retried", async () => {
  const permanent = scripted([{ error: "INVALID_ARGUMENT" }]);
  await new Wasla({ providers: [permanent], retryDelay: 1 }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(permanent.attempts, 1);

  const off = scripted([{ error: "UNAVAILABLE", retryable: true }]);
  await new Wasla({ providers: [off], retries: 0 }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(off.attempts, 1);
});

test("waits for Retry-After, and leaves a long one to the caller", async () => {
  const short = scripted([{ error: "QUOTA_EXCEEDED", retryable: true, retryAfter: 0.05 }, { ok: true }]);
  const started = Date.now();
  const ok = await new Wasla({ providers: [short], retryDelay: 1 }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(ok.ok, true);
  assert.ok(Date.now() - started >= 45, "slept for the Retry-After time");

  const long = scripted([{ error: "QUOTA_EXCEEDED", retryable: true, retryAfter: 3600 }, { ok: true }]);
  const r = await new Wasla({ providers: [long], retryDelay: 1 }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(r.ok, false);
  assert.equal(r.retryAfter, 3600);
  assert.equal(long.attempts, 1);
});

test("FCM: 503 is retryable with Retry-After, 400 is not", async () => {
  const fetch: FetchLike = async (url) => {
    if (url.includes("oauth2")) return { status: 200, text: async () => JSON.stringify({ access_token: "t", expires_in: 3600 }) };
    return {
      status: 503,
      text: async () => JSON.stringify({ error: { status: "UNAVAILABLE", message: "try later" } }),
      headers: { get: (name) => (name === "retry-after" ? "7" : null) },
    };
  };
  const busy = await new FcmProvider({ serviceAccount: fcmAccount, fetch }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(busy.error, "UNAVAILABLE");
  assert.equal(busy.retryable, true);
  assert.equal(busy.retryAfter, 7);

  const bad = fakeFetch({
    "oauth2.googleapis.com": oauth(),
    "fcm.googleapis.com": [[400, { error: { status: "INVALID_ARGUMENT", message: "bad" } }]],
  });
  const r = await new FcmProvider({ serviceAccount: fcmAccount, fetch: bad.fetch }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(r.retryable, false);
});

test("FCM: a request with no answer fails with TIMEOUT and aborts the request", async () => {
  let aborted = false;
  const fetch: FetchLike = (url, init) => {
    if (url.includes("oauth2")) return Promise.resolve({ status: 200, text: async () => JSON.stringify({ access_token: "t", expires_in: 3600 }) });
    init.signal?.addEventListener("abort", () => (aborted = true));
    return hangingFetch(url, init);
  };
  const r = await new FcmProvider({ serviceAccount: fcmAccount, fetch, timeout: 30 }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(r.error, "TIMEOUT");
  assert.equal(r.retryable, true);
  assert.equal(aborted, true);
});

test("FCM: a network error is NETWORK_ERROR, and an OAuth outage is a retryable AUTH_FAILED", async () => {
  const down: FetchLike = async (url) => {
    if (url.includes("oauth2")) return { status: 200, text: async () => JSON.stringify({ access_token: "t", expires_in: 3600 }) };
    throw new Error("ECONNRESET");
  };
  const net = await new FcmProvider({ serviceAccount: fcmAccount, fetch: down }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(net.error, "NETWORK_ERROR");
  assert.equal(net.retryable, true);

  const outage = fakeFetch({ "oauth2.googleapis.com": [[503, "down"]] });
  const auth = await new FcmProvider({ serviceAccount: fcmAccount, fetch: outage.fetch }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(auth.error, "AUTH_FAILED");
  assert.equal(auth.retryable, true);

  const denied = fakeFetch({ "oauth2.googleapis.com": [[400, { error: "invalid_grant" }]] });
  const bad = await new FcmProvider({ serviceAccount: fcmAccount, fetch: denied.fetch }).send({ provider: "fcm", token: "t" }, {});
  assert.equal(bad.error, "AUTH_FAILED");
  assert.equal(bad.retryable, false);
});

test("HMS: 5xx, the internal error code and timeouts are retryable; a bad token is not", async () => {
  const hmsOpts = { appId: "123456", appSecret: "secret" };
  const send = async (routes: Array<[number, unknown]>) => {
    const { fetch } = fakeFetch({ "oauth-login.cloud.huawei.com": oauth(), "push-api.cloud.huawei.com": routes });
    return new HmsProvider({ ...hmsOpts, fetch }).send({ provider: "hms", token: "t" }, { title: "x" });
  };
  assert.equal((await send([[503, "busy"]])).retryable, true);
  assert.equal((await send([[200, { code: "81000001", msg: "System inner error" }]])).retryable, true);
  const dead = await send([[200, { code: "80300007", msg: "illegal token" }]]);
  assert.equal(dead.retryable, false);
  assert.equal(dead.invalidToken, true);

  const hang: FetchLike = (url, init) =>
    url.includes("oauth-login")
      ? Promise.resolve({ status: 200, text: async () => JSON.stringify({ access_token: "t", expires_in: 3600 }) })
      : hangingFetch(url, init);
  const r = await new HmsProvider({ ...hmsOpts, fetch: hang, timeout: 30 }).send({ provider: "hms", token: "t" }, {});
  assert.equal(r.error, "TIMEOUT");
  assert.equal(r.retryable, true);
});

test("APNs: 429/503 and an expired provider token are retryable; a bad token is not", async () => {
  const send = async (status: number, reason: string) => {
    const transport: ApnsTransport = async () => ({ status, headers: {}, body: JSON.stringify({ reason }) });
    return new ApnsProvider({ ...apnsBase, transport }).send({ provider: "apns", token: "t" }, { title: "x" });
  };
  assert.equal((await send(429, "TooManyRequests")).retryable, true);
  assert.equal((await send(503, "ServiceUnavailable")).retryable, true);
  assert.equal((await send(403, "ExpiredProviderToken")).retryable, true);
  assert.equal((await send(400, "BadDeviceToken")).retryable, false);
  assert.equal((await send(410, "Unregistered")).retryable, false);
});

test("APNs: a custom transport that never answers times out", async () => {
  const transport: ApnsTransport = () => new Promise(() => {});
  const r = await new ApnsProvider({ ...apnsBase, transport, timeout: 30 }).send({ provider: "apns", token: "t" }, {});
  assert.equal(r.error, "TIMEOUT");
  assert.equal(r.retryable, true);
});

test("APNs over HTTP/2: a stalled connection times out, then a new one is opened", async () => {
  let stall = true;
  const sessions = new Set<unknown>();
  const server = createServer((req, res) => {
    sessions.add(req.stream.session);
    if (stall) return; // never answer
    res.writeHead(200, { "apns-id": "id-ok" }).end();
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
  const apns = new ApnsProvider({ ...apnsBase, hosts: { production: url, sandbox: url }, timeout: 100 });

  const first = await apns.send({ provider: "apns", token: "t" }, { title: "Hi" });
  assert.equal(first.error, "TIMEOUT");
  assert.equal(first.retryable, true);

  stall = false;
  const second = await apns.send({ provider: "apns", token: "t" }, { title: "Hi" });
  apns.close();
  await new Promise((r) => server.close(r));
  assert.equal(second.ok, true);
  assert.equal(sessions.size, 2, "the stalled session was dropped");
});

test("Wasla passes its timeout to the built-in providers and retries a timeout", async () => {
  let pushes = 0;
  const fetch: FetchLike = (url, init) => {
    if (url.includes("oauth2")) return Promise.resolve({ status: 200, text: async () => JSON.stringify({ access_token: "t", expires_in: 3600 }) });
    return ++pushes === 1
      ? hangingFetch(url, init)
      : Promise.resolve({ status: 200, text: async () => JSON.stringify({ name: "projects/demo/messages/1" }) });
  };
  const wasla = new Wasla({ fcm: { serviceAccount: fcmAccount, fetch }, timeout: 30, retryDelay: 1 });
  const r = await wasla.send({ provider: "fcm", token: "t" }, { title: "x" });
  assert.equal(r.ok, true);
  assert.equal(pushes, 2);
});
