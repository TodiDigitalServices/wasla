import type { FetchLike, SendResult } from "./types.ts";

/** Default time one request to a push service may take, in milliseconds. */
export const DEFAULT_TIMEOUT = 10_000;

export class TimeoutError extends Error {
  constructor(ms: number) {
    super(`wasla: no response after ${ms} ms`);
    this.name = "TimeoutError";
  }
}

/** Rejects with a TimeoutError when `work` takes longer than `ms`. Zero or less disables the limit. */
export function withTimeout<T>(work: Promise<T>, ms: number, onTimeout?: () => void): Promise<T> {
  if (!(ms > 0)) return work;
  let timer: ReturnType<typeof setTimeout>;
  const limit = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      onTimeout?.();
      reject(new TimeoutError(ms));
    }, ms);
  });
  return Promise.race([work, limit]).finally(() => clearTimeout(timer));
}

export interface HttpResponse {
  status: number;
  text: string;
  /** Seconds the server asked us to wait, from the Retry-After header. */
  retryAfter?: number;
}

/** POSTs with a time limit that covers both the response and reading its body. */
export function request(
  fetch: FetchLike,
  url: string,
  init: { method: string; headers: Record<string, string>; body: string },
  timeoutMs: number,
): Promise<HttpResponse> {
  const controller = new AbortController();
  const work = (async () => {
    const res = await fetch(url, { ...init, signal: controller.signal });
    const text = await res.text();
    return { status: res.status, text, retryAfter: parseRetryAfter(res.headers?.get("retry-after")) };
  })();
  return withTimeout(work, timeoutMs, () => controller.abort());
}

/** Retry-After as seconds: accepts a number of seconds or an HTTP date. */
export function parseRetryAfter(value: string | string[] | null | undefined): number | undefined {
  const text = Array.isArray(value) ? value[0] : value;
  if (!text) return undefined;
  const seconds = Number(text);
  if (Number.isFinite(seconds)) return Math.max(0, seconds);
  const date = Date.parse(text);
  if (Number.isNaN(date)) return undefined;
  return Math.max(0, Math.ceil((date - Date.now()) / 1000));
}

/** HTTP statuses where the same request can succeed later. */
export function retryableStatus(status: number): boolean {
  return status === 429 || status === 500 || status === 502 || status === 503 || status === 504;
}

/** The result fields for a request that got no response. Always worth retrying. */
export function networkFailure(err: unknown): Pick<SendResult, "ok" | "invalidToken" | "error" | "detail" | "retryable"> {
  return {
    ok: false,
    invalidToken: false,
    retryable: true,
    error: err instanceof TimeoutError ? "TIMEOUT" : "NETWORK_ERROR",
    detail: String(err),
  };
}

/** An OAuth token request that the provider answered with an error status. */
export class OAuthError extends Error {
  readonly retryable: boolean;
  readonly retryAfter?: number;
  constructor(label: string, res: HttpResponse) {
    super(`wasla: ${label} OAuth failed (${res.status}): ${res.text}`);
    this.name = "OAuthError";
    this.retryable = retryableStatus(res.status);
    this.retryAfter = res.retryAfter;
  }
}

/** The result fields for a failed OAuth token request. Network failures and 429/5xx are retryable. */
export function authFailure(err: unknown): Pick<SendResult, "ok" | "invalidToken" | "error" | "detail" | "retryable" | "retryAfter"> {
  const oauth = err instanceof OAuthError ? err : undefined;
  return {
    ok: false,
    invalidToken: false,
    error: "AUTH_FAILED",
    detail: String(err),
    retryable: oauth ? oauth.retryable : true,
    retryAfter: oauth?.retryAfter,
  };
}
