import { test } from "node:test";
import assert from "node:assert/strict";
import { FcmProvider } from "../src/providers/fcm.ts";
import { decodeJwt, fakeFetch, rsaPem } from "./helpers.ts";

const account = {
  project_id: "demo-project",
  client_email: "svc@demo-project.iam.gserviceaccount.com",
  private_key: rsaPem(),
};
const TOKEN = ["oauth2.googleapis.com", [[200, { access_token: "ya29.test", expires_in: 3600 }]]] as const;

test("sends a notification with an OAuth token and reuses it", async () => {
  const { fetch, calls } = fakeFetch({
    [TOKEN[0]]: [...TOKEN[1]] as Array<[number, unknown]>,
    "fcm.googleapis.com": [[200, { name: "projects/demo-project/messages/1" }]],
  });
  const fcm = new FcmProvider({ serviceAccount: account, fetch });
  const device = { provider: "fcm" as const, token: "tok-1" };

  const r1 = await fcm.send(device, { title: "Hi", body: "There", data: { orderId: "7" }, channelId: "orders" });
  const r2 = await fcm.send(device, { title: "Again" });

  assert.equal(r1.ok, true);
  assert.equal(r1.id, "projects/demo-project/messages/1");
  assert.equal(r2.ok, true);
  assert.equal(calls.filter((c) => c.url.includes("oauth2")).length, 1, "token cached");

  const assertion = new URLSearchParams(calls[0]!.body).get("assertion")!;
  const jwt = decodeJwt(assertion);
  assert.equal(jwt.header.alg, "RS256");
  assert.equal(jwt.payload.iss, account.client_email);
  assert.equal(jwt.payload.scope, "https://www.googleapis.com/auth/firebase.messaging");

  const send = calls[1]!;
  assert.equal(send.url, "https://fcm.googleapis.com/v1/projects/demo-project/messages:send");
  assert.equal(send.headers.authorization, "Bearer ya29.test");
  const body = JSON.parse(send.body).message;
  assert.deepEqual(body.notification, { title: "Hi", body: "There" });
  assert.deepEqual(body.data, { orderId: "7" });
  assert.equal(body.android.priority, "HIGH");
  assert.equal(body.android.notification.channel_id, "orders");
  assert.equal(body.apns.headers["apns-priority"], "10");
});

test("silent message has no notification block and uses background push on iOS", () => {
  const fcm = new FcmProvider({ serviceAccount: account, fetch: fakeFetch({}).fetch });
  const body = fcm.buildRequest({ provider: "fcm", token: "t" }, { silent: true, data: { a: "1" } }).message as any;
  assert.equal(body.notification, undefined);
  assert.equal(body.android.priority, "NORMAL");
  assert.equal(body.apns.headers["apns-push-type"], "background");
  assert.equal(body.apns.payload.aps["content-available"], 1);
});

test("UNREGISTERED marks the token invalid", async () => {
  const { fetch } = fakeFetch({
    [TOKEN[0]]: [...TOKEN[1]] as Array<[number, unknown]>,
    "fcm.googleapis.com": [
      [
        404,
        {
          error: {
            status: "NOT_FOUND",
            message: "Requested entity was not found.",
            details: [{ errorCode: "UNREGISTERED" }],
          },
        },
      ],
    ],
  });
  const fcm = new FcmProvider({ serviceAccount: account, fetch });
  const r = await fcm.send({ provider: "fcm", token: "dead" }, { title: "x" });
  assert.equal(r.ok, false);
  assert.equal(r.error, "UNREGISTERED");
  assert.equal(r.invalidToken, true);
});

test("INVALID_ARGUMENT is not treated as a dead token", async () => {
  const { fetch } = fakeFetch({
    [TOKEN[0]]: [...TOKEN[1]] as Array<[number, unknown]>,
    "fcm.googleapis.com": [[400, { error: { status: "INVALID_ARGUMENT", message: "bad" } }]],
  });
  const fcm = new FcmProvider({ serviceAccount: account, fetch });
  const r = await fcm.send({ provider: "fcm", token: "t" }, { title: "x" });
  assert.equal(r.error, "INVALID_ARGUMENT");
  assert.equal(r.invalidToken, false);
});

test("accepts the service account as a JSON string", () => {
  assert.doesNotThrow(() => new FcmProvider({ serviceAccount: JSON.stringify(account), fetch: fakeFetch({}).fetch }));
});
