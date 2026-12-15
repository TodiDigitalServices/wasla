import { ApnsProvider, type ApnsOptions } from "./providers/apns.ts";
import { FcmProvider, type FcmOptions } from "./providers/fcm.ts";
import { HmsProvider, type HmsOptions } from "./providers/hms.ts";
import type { Device, Message, Provider, PushProvider, SendResult } from "./types.ts";

export interface WaslaOptions {
  fcm?: FcmOptions;
  hms?: HmsOptions;
  apns?: ApnsOptions;
  /** Bring your own provider implementation (or a test double). */
  providers?: PushProvider[];
  /**
   * Milliseconds one request to a push service may take before it fails with `TIMEOUT`.
   * Default 10000; 0 disables the limit. A provider's own `timeout` option wins.
   */
  timeout?: number;
  /**
   * How many times a failed send is tried again when the failure is temporary
   * (`retryable`: no response, 429 or 5xx). Default 2; 0 turns retries off.
   */
  retries?: number;
  /** Base wait before the first retry, in milliseconds; it doubles on each retry. Default 500. */
  retryDelay?: number;
}

/** A longer wait than this (from a Retry-After header) is left to the caller instead of sleeping. */
const MAX_RETRY_WAIT = 30_000;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

export interface SendManyOptions {
  /** How many requests run at once. Default 50. */
  concurrency?: number;
}

/**
 * Routes each message to the right push service based on the device's provider.
 * Never throws for delivery failures: every call resolves to a SendResult.
 */
export class Wasla {
  private readonly providers = new Map<Provider, PushProvider>();
  private readonly retries: number;
  private readonly retryDelay: number;

  constructor(options: WaslaOptions) {
    const { timeout } = options;
    this.retries = Math.max(0, options.retries ?? 2);
    this.retryDelay = Math.max(0, options.retryDelay ?? 500);
    if (options.fcm) this.register(new FcmProvider({ timeout, ...options.fcm }));
    if (options.hms) this.register(new HmsProvider({ timeout, ...options.hms }));
    if (options.apns) this.register(new ApnsProvider({ timeout, ...options.apns }));
    for (const p of options.providers ?? []) this.register(p);
    if (this.providers.size === 0) {
      throw new Error("wasla: configure at least one of fcm, hms or apns");
    }
  }

  private register(provider: PushProvider): void {
    this.providers.set(provider.name, provider);
  }

  /** Which providers this instance can send to. */
  get configured(): Provider[] {
    return [...this.providers.keys()];
  }

  async send(device: Device, message: Message): Promise<SendResult> {
    const provider = this.providers.get(device.provider);
    if (!provider) {
      return {
        ok: false,
        provider: device.provider,
        token: device.token,
        invalidToken: false,
        error: "PROVIDER_NOT_CONFIGURED",
        detail: `No credentials for "${device.provider}". Pass them to new Wasla({ ${device.provider}: ... }).`,
      };
    }
    for (let attempt = 0; ; attempt++) {
      let result: SendResult;
      try {
        result = await provider.send(device, message);
      } catch (err) {
        return {
          ok: false,
          provider: device.provider,
          token: device.token,
          invalidToken: false,
          error: "UNEXPECTED_ERROR",
          detail: String(err),
        };
      }
      if (result.ok || !result.retryable || attempt >= this.retries) return result;
      const wait =
        result.retryAfter !== undefined
          ? result.retryAfter * 1000
          : this.retryDelay * 2 ** attempt * (0.5 + Math.random() / 2);
      if (wait > MAX_RETRY_WAIT) return result;
      await sleep(wait);
    }
  }

  /** Send the same message to many devices, keeping results in the same order as `devices`. */
  async sendMany(devices: Device[], message: Message, options: SendManyOptions = {}): Promise<SendResult[]> {
    const concurrency = Math.max(1, options.concurrency ?? 50);
    const results: SendResult[] = new Array(devices.length);
    let next = 0;
    const worker = async () => {
      while (next < devices.length) {
        const i = next++;
        results[i] = await this.send(devices[i]!, message);
      }
    };
    await Promise.all(Array.from({ length: Math.min(concurrency, devices.length) }, worker));
    return results;
  }

  /** Close open connections (APNs HTTP/2) so the process can exit. */
  async close(): Promise<void> {
    for (const p of this.providers.values()) await p.close?.();
  }
}

/** Tokens from a batch that should be deleted from your database. */
export function invalidTokens(results: SendResult[]): string[] {
  return results.filter((r) => r.invalidToken).map((r) => r.token);
}
