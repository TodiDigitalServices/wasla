/** The push channel a device token belongs to. The app reports it; never guess it from the token. */
export type Provider = "fcm" | "hms" | "apns";

/** A device as registered by the Wasla client: store this on your server. */
export interface Device {
  provider: Provider;
  token: string;
  /** APNs only: which APNs environment issued the token. Defaults to the client's `production` setting. */
  env?: "sandbox" | "production";
}

export interface Message {
  title?: string;
  body?: string;
  /** Custom key/value data delivered to the app. Values must be strings. */
  data?: Record<string, string>;
  /** Image URL shown in the notification where supported. */
  image?: string;
  /** Sound name; "default" plays the system sound. */
  sound?: string;
  /** iOS badge count. */
  badge?: number;
  /**
   * Data-only message with no visible notification.
   * Best effort on every platform: not delivered reliably when the user force-quit the app.
   */
  silent?: boolean;
  /** Delivery priority. Defaults to "high" for visible notifications and "normal" for silent ones. */
  priority?: "high" | "normal";
  /** Seconds the push service keeps the message if the device is offline. */
  ttl?: number;
  /** Messages with the same key replace each other. */
  collapseKey?: string;
  /** Android notification channel id (FCM and HMS). */
  channelId?: string;
  /** Raw fields merged into the provider request, for anything Wasla does not model. */
  overrides?: {
    fcm?: Record<string, unknown>;
    hms?: Record<string, unknown>;
    apns?: { headers?: Record<string, string>; payload?: Record<string, unknown> };
  };
}

export interface SendResult {
  ok: boolean;
  provider: Provider;
  token: string;
  /** The provider's message id, when it returns one. */
  id?: string;
  /** Provider error code or reason, when `ok` is false. */
  error?: string;
  /** Human readable error detail. */
  detail?: string;
  /**
   * True when the provider says the token is permanently dead (app uninstalled, token expired).
   * Delete these devices from your database.
   */
  invalidToken: boolean;
  /** HTTP status returned by the provider, when there was one. */
  status?: number;
  /**
   * True when the same send can succeed later: no response (network error, timeout),
   * rate limiting (429) or a provider outage (5xx). `Wasla.send` already retries these;
   * when you still see it, queue the message and try again later.
   */
  retryable?: boolean;
  /** Seconds the provider asked to wait before the next attempt (its Retry-After header). */
  retryAfter?: number;
}

/** Minimal fetch signature, so tests and custom HTTP stacks can be injected. */
export type FetchLike = (
  url: string,
  init: { method: string; headers: Record<string, string>; body: string; signal?: AbortSignal },
) => Promise<{ status: number; text(): Promise<string>; headers?: { get(name: string): string | null } }>;

export interface PushProvider {
  readonly name: Provider;
  send(device: Device, message: Message): Promise<SendResult>;
  close?(): Promise<void> | void;
}
