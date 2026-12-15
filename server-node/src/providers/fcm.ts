import { readFileSync } from "node:fs";
import { DEFAULT_TIMEOUT, OAuthError, authFailure, networkFailure, request, retryableStatus, type HttpResponse } from "../http.ts";
import { nowSeconds, signJwt } from "../jwt.ts";
import type { Device, FetchLike, Message, PushProvider, SendResult } from "../types.ts";

export interface ServiceAccount {
  project_id: string;
  client_email: string;
  private_key: string;
  token_uri?: string;
}

export interface FcmOptions {
  /** The Firebase service account: the parsed JSON, the JSON string, or a path to the file. */
  serviceAccount: ServiceAccount | string;
  /** Milliseconds one request may take. Default 10000; 0 disables the limit. */
  timeout?: number;
  fetch?: FetchLike;
}

const SCOPE = "https://www.googleapis.com/auth/firebase.messaging";
const DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token";

function loadServiceAccount(input: ServiceAccount | string): ServiceAccount {
  if (typeof input !== "string") return input;
  const text = input.trim().startsWith("{") ? input : readFileSync(input, "utf8");
  return JSON.parse(text) as ServiceAccount;
}

/** Firebase Cloud Messaging, HTTP v1 API. Works for Android tokens and for FCM tokens on iOS. */
export class FcmProvider implements PushProvider {
  readonly name = "fcm" as const;
  private readonly account: ServiceAccount;
  private readonly fetch: FetchLike;
  private readonly timeout: number;
  private accessToken?: { value: string; expiresAt: number };

  constructor(options: FcmOptions) {
    this.timeout = options.timeout ?? DEFAULT_TIMEOUT;
    this.account = loadServiceAccount(options.serviceAccount);
    if (!this.account.project_id || !this.account.client_email || !this.account.private_key) {
      throw new Error("wasla: FCM service account needs project_id, client_email and private_key");
    }
    this.fetch = options.fetch ?? (globalThis.fetch as unknown as FetchLike);
  }

  private async getAccessToken(): Promise<string> {
    if (this.accessToken && this.accessToken.expiresAt - 60 > nowSeconds()) {
      return this.accessToken.value;
    }
    const tokenUri = this.account.token_uri ?? DEFAULT_TOKEN_URI;
    const iat = nowSeconds();
    const assertion = signJwt(
      { alg: "RS256", typ: "JWT" },
      { iss: this.account.client_email, scope: SCOPE, aud: tokenUri, iat, exp: iat + 3600 },
      this.account.private_key,
    );
    const res = await request(
      this.fetch,
      tokenUri,
      {
        method: "POST",
        headers: { "content-type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
          assertion,
        }).toString(),
      },
      this.timeout,
    );
    if (res.status !== 200) throw new OAuthError("FCM", res);
    const json = JSON.parse(res.text) as { access_token: string; expires_in: number };
    this.accessToken = { value: json.access_token, expiresAt: nowSeconds() + json.expires_in };
    return json.access_token;
  }

  buildRequest(device: Device, message: Message): Record<string, unknown> {
    const priority = message.priority ?? (message.silent ? "normal" : "high");
    const androidNotification: Record<string, unknown> = {};
    if (message.channelId) androidNotification.channel_id = message.channelId;
    if (message.sound) androidNotification.sound = message.sound;

    const android: Record<string, unknown> = { priority: priority === "high" ? "HIGH" : "NORMAL" };
    if (message.ttl !== undefined) android.ttl = `${message.ttl}s`;
    if (message.collapseKey) android.collapse_key = message.collapseKey;
    if (!message.silent && Object.keys(androidNotification).length) android.notification = androidNotification;

    const aps: Record<string, unknown> = {};
    if (message.silent) aps["content-available"] = 1;
    else {
      if (message.sound) aps.sound = message.sound;
      if (message.image) aps["mutable-content"] = 1;
    }
    if (message.badge !== undefined) aps.badge = message.badge;
    const apnsHeaders: Record<string, string> = {
      "apns-priority": priority === "high" && !message.silent ? "10" : "5",
    };
    if (message.silent) apnsHeaders["apns-push-type"] = "background";
    if (message.collapseKey) apnsHeaders["apns-collapse-id"] = message.collapseKey;

    const body: Record<string, unknown> = {
      token: device.token,
      android,
      apns: { headers: apnsHeaders, payload: { aps } },
    };
    if (!message.silent && (message.title || message.body || message.image)) {
      const notification: Record<string, unknown> = {};
      if (message.title) notification.title = message.title;
      if (message.body) notification.body = message.body;
      if (message.image) notification.image = message.image;
      body.notification = notification;
    }
    if (message.data) body.data = message.data;
    return { message: { ...body, ...message.overrides?.fcm } };
  }

  async send(device: Device, message: Message): Promise<SendResult> {
    const base = { provider: this.name, token: device.token };
    let accessToken: string;
    try {
      accessToken = await this.getAccessToken();
    } catch (err) {
      return { ...base, ...authFailure(err) };
    }
    let res: HttpResponse;
    try {
      res = await request(
        this.fetch,
        `https://fcm.googleapis.com/v1/projects/${this.account.project_id}/messages:send`,
        {
          method: "POST",
          headers: { authorization: `Bearer ${accessToken}`, "content-type": "application/json" },
          body: JSON.stringify(this.buildRequest(device, message)),
        },
        this.timeout,
      );
    } catch (err) {
      return { ...base, ...networkFailure(err) };
    }
    const text = res.text;
    if (res.status === 200) {
      const json = JSON.parse(text) as { name?: string };
      return { ...base, ok: true, invalidToken: false, id: json.name, status: 200 };
    }
    if (res.status === 401) this.accessToken = undefined;
    let error = `HTTP_${res.status}`;
    let detail = text;
    try {
      const json = JSON.parse(text) as {
        error?: { status?: string; message?: string; details?: { errorCode?: string }[] };
      };
      error = json.error?.details?.find((d) => d.errorCode)?.errorCode ?? json.error?.status ?? error;
      detail = json.error?.message ?? text;
    } catch {
      // keep raw text
    }
    return {
      ...base,
      ok: false,
      status: res.status,
      error,
      detail,
      invalidToken: error === "UNREGISTERED" || res.status === 404,
      // 401: the cached access token was dropped above, so the next attempt signs in again.
      retryable: res.status === 401 || retryableStatus(res.status),
      retryAfter: res.retryAfter,
    };
  }
}
