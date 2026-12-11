import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http2";
import type { AddressInfo } from "node:net";
import { ApnsProvider } from "../src/providers/apns.ts";
import { ecPem } from "./helpers.ts";

test("real HTTP/2 round trip through the connection pool", async () => {
  const seen: Array<{ path: string; topic: string; body: string }> = [];
  const server = createServer((req, res) => {
    let body = "";
    req.setEncoding("utf8");
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      seen.push({ path: String(req.headers[":path"]), topic: String(req.headers["apns-topic"]), body });
      if (String(req.headers[":path"]).endsWith("/dead")) {
        res.writeHead(410, { "apns-id": "id-dead" }).end(JSON.stringify({ reason: "Unregistered" }));
      } else {
        res.writeHead(200, { "apns-id": "id-ok" }).end();
      }
    });
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;

  const apns = new ApnsProvider({
    key: ecPem().privatePem,
    keyId: "ABC123DEFG",
    teamId: "TEAM123456",
    bundleId: "com.todi.demo",
    hosts: { production: url, sandbox: url },
  });
  const [ok, dead] = await Promise.all([
    apns.send({ provider: "apns", token: "live" }, { title: "Hi" }),
    apns.send({ provider: "apns", token: "dead" }, { title: "Hi" }),
  ]);
  apns.close();
  await new Promise((r) => server.close(r));

  assert.equal(ok.ok, true);
  assert.equal(ok.id, "id-ok");
  assert.equal(dead.invalidToken, true);
  assert.equal(seen.length, 2);
  assert.equal(seen[0]!.topic, "com.todi.demo");
});
