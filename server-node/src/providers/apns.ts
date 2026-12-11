import { readFileSync } from "node:fs";
import { connect, type ClientHttp2Session } from "node:http2";
import { createPrivateKey, type KeyObject } from "node:crypto";
import { nowSeconds, signJwt } from "../jwt.ts";
import type { Device, Message, PushProvider, SendResult } from "../types.ts";

export interface ApnsOptions {
  /** The .p8 key: its PEM contents or a path to the file. */
  key: string;
  /** The 10-character Key ID shown next to the key in the Apple Developer portal. */
  keyId: string;
  /** Your 10-character Apple Developer Team ID. */
  teamId: string;
  /** The app's bundle id; sent as apns-topic. */
  bundleId: string;
  /** Default environment for devices that do not say. Defaults to true (production). */
  production?: boolean;
  /** Inject a transport (tests, proxies). Defaults to a pooled HTTP/2 connection per environment. */
  transport?: ApnsTransport;
  /** Override the APNs hosts (e.g. a local mock server). */
  hosts?: { production?: string; sandbox?: string };
}

export interface ApnsResponse {
  status: number;
  headers: Record<string, string | string[] | undefined>;
  body: string;
}

export type ApnsTransport = (
  env: "sandbox" | "production",
  path: string,
  headers: Record<string, string>,
  body: string,
) => Promise<ApnsResponse>;

const HOSTS = {
  production: "https://api.push.apple.com",
  sandbox: "https://api.sandbox.push.apple.com",
} as const;

/** Reasons that mean the token is permanently dead. */
const INVALID_REASONS = new Set(["Unregistered", "ExpiredToken"]);

class Http2Pool {
  private sessions = new Map<string, ClientHttp2Session>();
  private readonly hosts: { production: string; sandbox: string };

  constructor(hosts: { production?: string; sandbox?: string } = {}) {
    this.hosts = { ...HOSTS, ...hosts };
  }

  private session(env: "sandbox" | "production"): ClientHttp2Session {
    const existing = this.sessions.get(env);
    if (existing && !existing.closed && !existing.destroyed) return existing;
    const session = connect(this.hosts[env]);
    session.on("error", () => this.sessions.delete(env));
    session.on("goaway", () => this.sessions.delete(env));
    session.on("close", () => this.sessions.delete(env));
    session.unref();
    this.sessions.set(env, session);
    return session;
  }

  request: ApnsTransport = (env, path, headers, body) =>
    new Promise((resolve, reject) => {
      const session = this.session(env);
      session.ref();
      const req = session.request({ ":method": "POST", ":path": path, ...headers });
      let data = "";
      let responseHeaders: Record<string, string | string[] | undefined> = {};
      req.setEncoding("utf8");
      req.on("response", (h) => (responseHeaders = h as typeof responseHeaders));
      req.on("data", (chunk: string) => (data += chunk));
      req.on("end", () => {
        session.unref();
        resolve({ status: Number(responseHeaders[":status"]), headers: responseHeaders, body: data });
      });
      req.on("error", (err) => {
        session.unref();
        reject(err);
      });
      req.end(body);
    });

  close(): void {
    for (const s of this.sessions.values()) s.close();
    this.sessions.clear();
  }
}

/** Apple Push Notification service over HTTP/2 with token (.p8) authentication. */
export class ApnsProvider implements PushProvider {
  readonly name = "apns" as const;
  private readonly options: ApnsOptions;
  private readonly key: KeyObject;
  private readonly pool?: Http2Pool;
  private readonly transport: ApnsTransport;
  private jwt?: { value: string; issuedAt: number };

  constructor(options: ApnsOptions) {
    if (!options.key || !options.keyId || !options.teamId || !options.bundleId) {
      throw new Error("wasla: APNs needs key, keyId, teamId and bundleId");
    }
    this.options = options;
    const pem = options.key.includes("BEGIN PRIVATE KEY") ? options.key : readFileSync(options.key, "utf8");
    this.key = createPrivateKey(pem);
    if (options.transport) {
      this.transport = options.transport;
    } else {
      this.pool = new Http2Pool(options.hosts);
      this.transport = this.pool.request;
    }
  }

  /** Apple wants the token reused for 20-60 minutes; refresh at 50. */
  private providerToken(): string {
    const now = nowSeconds();
    if (this.jwt && now - this.jwt.issuedAt < 50 * 60) return this.jwt.value;
    const value = signJwt(
      { alg: "ES256", kid: this.options.keyId },
      { iss: this.options.teamId, iat: now },
      this.key,
    );
    this.jwt = { value, issuedAt: now };
    return value;
  }

  buildRequest(message: Message): { headers: Record<string, string>; payload: Record<string, unknown> } {
    const aps: Record<string, unknown> = {};
    const headers: Record<string, string> = { "apns-topic": this.options.bundleId };
    if (message.silent) {
      aps["content-available"] = 1;
      headers["apns-push-type"] = "background";
      headers["apns-priority"] = "5";
    } else {
      const alert: Record<string, string> = {};
      if (message.title) alert.title = message.title;
      if (message.body) alert.body = message.body;
      aps.alert = alert;
      if (message.sound) aps.sound = message.sound;
      if (message.image) aps["mutable-content"] = 1;
      headers["apns-push-type"] = "alert";
      headers["apns-priority"] = message.priority === "normal" ? "5" : "10";
    }
    if (message.badge !== undefined) aps.badge = message.badge;
    if (message.ttl !== undefined) headers["apns-expiration"] = String(nowSeconds() + message.ttl);
    if (message.collapseKey) headers["apns-collapse-id"] = message.collapseKey;

    const payload: Record<string, unknown> = { ...message.data, aps };
    if (message.image) payload.wasla_image = message.image;
    return {
      headers: { ...headers, ...message.overrides?.apns?.headers },
      payload: { ...payload, ...message.overrides?.apns?.payload },
    };
  }

  async send(device: Device, message: Message): Promise<SendResult> {
    const base = { provider: this.name, token: device.token };
    const env = device.env ?? (this.options.production === false ? "sandbox" : "production");
    const { headers, payload } = this.buildRequest(message);
    let res: ApnsResponse;
    try {
      res = await this.transport(
        env,
        `/3/device/${device.token}`,
        { authorization: `bearer ${this.providerToken()}`, "content-type": "application/json", ...headers },
        JSON.stringify(payload),
      );
    } catch (err) {
      return { ...base, ok: false, invalidToken: false, error: "NETWORK_ERROR", detail: String(err) };
    }
    const apnsId = res.headers["apns-id"];
    const id = Array.isArray(apnsId) ? apnsId[0] : apnsId;
    if (res.status === 200) return { ...base, ok: true, invalidToken: false, id, status: 200 };

    let reason = `HTTP_${res.status}`;
    try {
      reason = (JSON.parse(res.body) as { reason?: string }).reason ?? reason;
    } catch {
      // empty body
    }
    if (reason === "ExpiredProviderToken") this.jwt = undefined;
    return {
      ...base,
      ok: false,
      status: res.status,
      error: reason,
      detail:
        reason === "BadDeviceToken"
          ? "Token rejected. Often a sandbox token sent to production (or the reverse): check device.env."
          : undefined,
      id,
      invalidToken: res.status === 410 || INVALID_REASONS.has(reason),
    };
  }

  close(): void {
    this.pool?.close();
  }
}
