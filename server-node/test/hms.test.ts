import { test } from "node:test";
import assert from "node:assert/strict";
import { HmsProvider } from "../src/providers/hms.ts";
import { fakeFetch } from "./helpers.ts";

const opts = { appId: "123456", appSecret: "secret" };
const oauth = (): Array<[number, unknown]> => [[200, { access_token: "hms-token", expires_in: 3600 }]];

test("sends with client credentials and the HMS message shape", async () => {
  const { fetch, calls } = fakeFetch({
    "oauth-login.cloud.huawei.com": oauth(),
    "push-api.cloud.huawei.com": [[200, { code: "80000000", msg: "Success", requestId: "req-1" }]],
  });
  const hms = new HmsProvider({ ...opts, fetch });
  const r = await hms.send(
    { provider: "hms", token: "hms-tok" },
    { title: "طلبك وصل", body: "Order 7", data: { orderId: "7" }, ttl: 600, channelId: "orders" },
  );

  assert.equal(r.ok, true);
  assert.equal(r.id, "req-1");
  const oauthBody = new URLSearchParams(calls[0]!.body);
  assert.equal(oauthBody.get("grant_type"), "client_credentials");
  assert.equal(oauthBody.get("client_id"), "123456");

  assert.equal(calls[1]!.url, "https://push-api.cloud.huawei.com/v1/123456/messages:send");
  const msg = JSON.parse(calls[1]!.body).message;
  assert.deepEqual(msg.token, ["hms-tok"]);
  assert.equal(msg.data, JSON.stringify({ orderId: "7" }), "HMS data is a JSON string");
  assert.equal(msg.android.urgency, "HIGH");
  assert.equal(msg.android.ttl, "600s");
  assert.deepEqual(msg.android.notification.click_action, { type: 3 });
  assert.equal(msg.android.notification.title, "طلبك وصل");
  assert.equal(msg.android.notification.channel_id, "orders");
});

test("silent message sends data only", () => {
  const hms = new HmsProvider({ ...opts, fetch: fakeFetch({}).fetch });
  const req = hms.buildRequest({ provider: "hms", token: "t" }, { silent: true, data: { a: "1" } }) as any;
  assert.equal(req.message.notification, undefined);
  assert.equal(req.message.android.notification, undefined);
  assert.equal(req.message.android.urgency, "NORMAL");
});

test("80300007 marks the token invalid", async () => {
  const { fetch } = fakeFetch({
    "oauth-login.cloud.huawei.com": oauth(),
    "push-api.cloud.huawei.com": [[200, { code: "80300007", msg: "All the tokens are invalid" }]],
  });
  const r = await new HmsProvider({ ...opts, fetch }).send({ provider: "hms", token: "dead" }, { title: "x" });
  assert.equal(r.ok, false);
  assert.equal(r.error, "80300007");
  assert.equal(r.invalidToken, true);
});

test("refreshes the access token once when it is rejected", async () => {
  const { fetch, calls } = fakeFetch({
    "oauth-login.cloud.huawei.com": [
      [200, { access_token: "old", expires_in: 3600 }],
      [200, { access_token: "new", expires_in: 3600 }],
    ],
    "push-api.cloud.huawei.com": [
      [401, { code: "80200003", msg: "OAuth token expired" }],
      [200, { code: "80000000", msg: "Success", requestId: "req-2" }],
    ],
  });
  const r = await new HmsProvider({ ...opts, fetch }).send({ provider: "hms", token: "t" }, { title: "x" });
  assert.equal(r.ok, true);
  const sends = calls.filter((c) => c.url.includes("push-api"));
  assert.equal(sends[0]!.headers.authorization, "Bearer old");
  assert.equal(sends[1]!.headers.authorization, "Bearer new");
});
