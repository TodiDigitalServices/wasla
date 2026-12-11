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
}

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

  constructor(options: WaslaOptions) {
    if (options.fcm) this.register(new FcmProvider(options.fcm));
    if (options.hms) this.register(new HmsProvider(options.hms));
    if (options.apns) this.register(new ApnsProvider(options.apns));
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
    try {
      return await provider.send(device, message);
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
