import { test } from "node:test";
import assert from "node:assert/strict";
import { verify } from "node:crypto";
import { ApnsProvider, type ApnsTransport } from "../src/providers/apns.ts";
import { decodeJwt, ecPem } from "./helpers.ts";

const { privatePem, publicPem } = ecPem();
const base = { key: privatePem, keyId: "ABC123DEFG", teamId: "TEAM123456", bundleId: "com.todi.demo" };

function fakeTransport(status = 200, body = "", headers: Record<string, string> = { "apns-id": "apns-1" }) {
  const calls: Array<{ env: string; path: string; headers: Record<string, string>; body: string }> = [];
  const transport: ApnsTransport = async (env, path, h, b) => {
    calls.push({ env, path, headers: h, body: b });
    return { status, headers, body };
  };
  return { transport, calls };
}

test("sends an alert with a valid ES256 provider token", async () => {
  const { transport, calls } = fakeTransport();
  const apns = new ApnsProvider({ ...base, transport });
  const r = await apns.send(
    { provider: "apns", token: "a1b2c3" },
    { title: "Hi", body: "There", badge: 3, sound: "default", data: { orderId: "7" } },
  );

  assert.equal(r.ok, true);
  assert.equal(r.id, "apns-1");
  const call = calls[0]!;
  assert.equal(call.env, "production");
  assert.equal(call.path, "/3/device/a1b2c3");
  assert.equal(call.headers["apns-topic"], "com.todi.demo");
  assert.equal(call.headers["apns-push-type"], "alert");
  assert.equal(call.headers["apns-priority"], "10");
  assert.deepEqual(JSON.parse(call.body), {
    orderId: "7",
    aps: { alert: { title: "Hi", body: "There" }, sound: "default", badge: 3 },
  });

  const jwt = decodeJwt(call.headers.authorization!.replace("bearer ", ""));
  assert.equal(jwt.header.alg, "ES256");
  assert.equal(jwt.header.kid, "ABC123DEFG");
  assert.equal(jwt.payload.iss, "TEAM123456");
  assert.ok(
    verify("sha256", Buffer.from(jwt.signingInput), { key: publicPem, dsaEncoding: "ieee-p1363" }, jwt.signature),
    "signature verifies",
  );
});

test("reuses the provider token between sends", async () => {
  const { transport, calls } = fakeTransport();
  const apns = new ApnsProvider({ ...base, transport });
  await apns.send({ provider: "apns", token: "a" }, { title: "1" });
  await apns.send({ provider: "apns", token: "b" }, { title: "2" });
  assert.equal(calls[0]!.headers.authorization, calls[1]!.headers.authorization);
});

test("silent push uses background type and priority 5", () => {
  const apns = new ApnsProvider({ ...base, transport: fakeTransport().transport });
  const { headers, payload } = apns.buildRequest({ silent: true, data: { sync: "1" } });
  assert.equal(headers["apns-push-type"], "background");
  assert.equal(headers["apns-priority"], "5");
  assert.deepEqual(payload, { sync: "1", aps: { "content-available": 1 } });
});

test("device env picks the sandbox host", async () => {
  const { transport, calls } = fakeTransport();
  const apns = new ApnsProvider({ ...base, transport });
  await apns.send({ provider: "apns", token: "a", env: "sandbox" }, { title: "x" });
  assert.equal(calls[0]!.env, "sandbox");
});

test("410 Unregistered marks the token invalid", async () => {
  const { transport } = fakeTransport(410, JSON.stringify({ reason: "Unregistered", timestamp: 1 }));
  const r = await new ApnsProvider({ ...base, transport }).send({ provider: "apns", token: "dead" }, { title: "x" });
  assert.equal(r.ok, false);
  assert.equal(r.error, "Unregistered");
  assert.equal(r.invalidToken, true);
});

test("BadDeviceToken is reported but not treated as dead", async () => {
  const { transport } = fakeTransport(400, JSON.stringify({ reason: "BadDeviceToken" }));
  const r = await new ApnsProvider({ ...base, transport }).send({ provider: "apns", token: "t" }, { title: "x" });
  assert.equal(r.error, "BadDeviceToken");
  assert.equal(r.invalidToken, false);
  assert.match(r.detail!, /sandbox/);
});
