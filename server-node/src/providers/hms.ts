import { DEFAULT_TIMEOUT, OAuthError, authFailure, networkFailure, request, retryableStatus, type HttpResponse } from "../http.ts";
import { nowSeconds } from "../jwt.ts";
import type { Device, FetchLike, Message, PushProvider, SendResult } from "../types.ts";

export interface HmsOptions {
  /** AppGallery Connect app id (also the OAuth client id). */
  appId: string;
  /** AppGallery Connect app secret (OAuth client secret). */
  appSecret: string;
  /** Override the OAuth token URL. */
  tokenUrl?: string;
  /** Override the push API base URL, e.g. for a regional endpoint. */
  apiBase?: string;
  /** Milliseconds one request may take. Default 10000; 0 disables the limit. */
  timeout?: number;
  fetch?: FetchLike;
}

const DEFAULT_TOKEN_URL = "https://oauth-login.cloud.huawei.com/oauth2/v3/token";
const DEFAULT_API_BASE = "https://push-api.cloud.huawei.com";

/** HMS Push Kit codes that mean the token is permanently invalid. */
const INVALID_TOKEN_CODES = new Set(["80300007"]);
/** Codes that mean our OAuth access token was rejected: refresh and retry once. */
const AUTH_CODES = new Set(["80200001", "80200003"]);
/** Codes for a failure on Huawei's side: the same request can succeed later. */
const RETRYABLE_CODES = new Set(["81000001"]);

/** Huawei HMS Push Kit, v1 server API (Android-based EMUI / HarmonyOS 2-4 devices). */
export class HmsProvider implements PushProvider {
  readonly name = "hms" as const;
  private readonly options: HmsOptions;
  private readonly fetch: FetchLike;
  private readonly timeout: number;
  private accessToken?: { value: string; expiresAt: number };

  constructor(options: HmsOptions) {
    if (!options.appId || !options.appSecret) {
      throw new Error("wasla: HMS needs appId and appSecret");
    }
    this.options = options;
    this.timeout = options.timeout ?? DEFAULT_TIMEOUT;
    this.fetch = options.fetch ?? (globalThis.fetch as unknown as FetchLike);
  }

  private async getAccessToken(force = false): Promise<string> {
    if (!force && this.accessToken && this.accessToken.expiresAt - 60 > nowSeconds()) {
      return this.accessToken.value;
    }
    const res = await request(
      this.fetch,
      this.options.tokenUrl ?? DEFAULT_TOKEN_URL,
      {
        method: "POST",
        headers: { "content-type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          grant_type: "client_credentials",
          client_id: this.options.appId,
          client_secret: this.options.appSecret,
        }).toString(),
      },
      this.timeout,
    );
    if (res.status !== 200) throw new OAuthError("HMS", res);
    const json = JSON.parse(res.text) as { access_token: string; expires_in: number };
    this.accessToken = { value: json.access_token, expiresAt: nowSeconds() + json.expires_in };
    return json.access_token;
  }

  buildRequest(device: Device, message: Message): Record<string, unknown> {
    const priority = message.priority ?? (message.silent ? "normal" : "high");
    const android: Record<string, unknown> = { urgency: priority === "high" ? "HIGH" : "NORMAL" };
    if (message.ttl !== undefined) android.ttl = `${message.ttl}s`;
    if (!message.silent) {
      const notification: Record<string, unknown> = {
        // HMS requires a click action on notification messages; type 3 opens the app.
        click_action: { type: 3 },
      };
      if (message.title) notification.title = message.title;
      if (message.body) notification.body = message.body;
      if (message.image) notification.image = message.image;
      if (message.channelId) notification.channel_id = message.channelId;
      if (message.sound) notification.default_sound = message.sound === "default";
      if (message.collapseKey) notification.tag = message.collapseKey;
      android.notification = notification;
    }
    const body: Record<string, unknown> = { token: [device.token], android };
    if (message.data) body.data = JSON.stringify(message.data);
    if (!message.silent && (message.title || message.body)) {
      const notification: Record<string, unknown> = {};
      if (message.title) notification.title = message.title;
      if (message.body) notification.body = message.body;
      if (message.image) notification.image = message.image;
      body.notification = notification;
    }
    return { validate_only: false, message: { ...body, ...message.overrides?.hms } };
  }

  async send(device: Device, message: Message, retried = false): Promise<SendResult> {
    const base = { provider: this.name, token: device.token };
    let accessToken: string;
    try {
      accessToken = await this.getAccessToken(retried);
    } catch (err) {
      return { ...base, ...authFailure(err) };
    }
    const apiBase = this.options.apiBase ?? DEFAULT_API_BASE;
    let res: HttpResponse;
    try {
      res = await request(
        this.fetch,
        `${apiBase}/v1/${this.options.appId}/messages:send`,
        {
          method: "POST",
          headers: {
            authorization: `Bearer ${accessToken}`,
            "content-type": "application/json;charset=utf-8",
          },
          body: JSON.stringify(this.buildRequest(device, message)),
        },
        this.timeout,
      );
    } catch (err) {
      return { ...base, ...networkFailure(err) };
    }
    const text = res.text;
    let json: { code?: string; msg?: string; requestId?: string } = {};
    try {
      json = JSON.parse(text);
    } catch {
      // non-JSON error page
    }
    const code = json.code ?? `HTTP_${res.status}`;
    if (res.status === 200 && code === "80000000") {
      return { ...base, ok: true, invalidToken: false, id: json.requestId, status: 200 };
    }
    if ((res.status === 401 || AUTH_CODES.has(code)) && !retried) {
      this.accessToken = undefined;
      return this.send(device, message, true);
    }
    return {
      ...base,
      ok: false,
      status: res.status,
      error: code,
      detail: json.msg ?? text,
      invalidToken: INVALID_TOKEN_CODES.has(code),
      retryable: retryableStatus(res.status) || RETRYABLE_CODES.has(code),
      retryAfter: res.retryAfter,
    };
  }
}
