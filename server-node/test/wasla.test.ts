import { test } from "node:test";
import assert from "node:assert/strict";
import { Wasla, invalidTokens, type PushProvider, type Provider } from "../src/index.ts";

function stub(name: Provider, dead: string[] = [], fail?: Error): PushProvider & { sent: string[] } {
  const sent: string[] = [];
  return {
    name,
    sent,
    async send(device) {
      if (fail) throw fail;
      sent.push(device.token);
      const isDead = dead.includes(device.token);
      return { ok: !isDead, provider: name, token: device.token, invalidToken: isDead };
    },
  };
}

test("routes each device to its provider", async () => {
  const fcm = stub("fcm");
  const hms = stub("hms");
  const apns = stub("apns");
  const wasla = new Wasla({ providers: [fcm, hms, apns] });
  await wasla.send({ provider: "fcm", token: "f" }, { title: "x" });
  await wasla.send({ provider: "hms", token: "h" }, { title: "x" });
  await wasla.send({ provider: "apns", token: "a" }, { title: "x" });
  assert.deepEqual([fcm.sent, hms.sent, apns.sent], [["f"], ["h"], ["a"]]);
});

test("missing provider resolves with an error instead of throwing", async () => {
  const wasla = new Wasla({ providers: [stub("fcm")] });
  const r = await wasla.send({ provider: "hms", token: "h" }, { title: "x" });
  assert.equal(r.ok, false);
  assert.equal(r.error, "PROVIDER_NOT_CONFIGURED");
});

test("a provider that throws does not reject send", async () => {
  const wasla = new Wasla({ providers: [stub("fcm", [], new Error("boom"))] });
  const r = await wasla.send({ provider: "fcm", token: "f" }, { title: "x" });
  assert.equal(r.error, "UNEXPECTED_ERROR");
});

test("sendMany keeps order, mixes providers and collects dead tokens", async () => {
  const wasla = new Wasla({ providers: [stub("fcm", ["f2"]), stub("hms"), stub("apns", ["a1"])] });
  const devices = [
    { provider: "fcm" as const, token: "f1" },
    { provider: "apns" as const, token: "a1" },
    { provider: "hms" as const, token: "h1" },
    { provider: "fcm" as const, token: "f2" },
  ];
  const results = await wasla.sendMany(devices, { title: "x" }, { concurrency: 2 });
  assert.deepEqual(
    results.map((r) => r.token),
    ["f1", "a1", "h1", "f2"],
  );
  assert.deepEqual(invalidTokens(results), ["a1", "f2"]);
});

test("needs at least one provider", () => {
  assert.throws(() => new Wasla({}), /at least one/);
});
