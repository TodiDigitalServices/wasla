<?php

declare(strict_types=1);

namespace Todi\Wasla;

use InvalidArgumentException;
use Throwable;
use Todi\Wasla\Provider\ApnsProvider;
use Todi\Wasla\Provider\FcmProvider;
use Todi\Wasla\Provider\HmsProvider;
use Todi\Wasla\Provider\PushProvider;

/**
 * Routes each message to the right push service based on the device's provider.
 * Never throws for delivery failures: every call returns a SendResult.
 *
 *     $wasla = new Wasla(fcm: new FcmProvider('/path/service-account.json'), hms: ..., apns: ...);
 *     $result = $wasla->send(['provider' => 'hms', 'token' => '...'], ['title' => 'Hi', 'body' => '...']);
 *
 * Temporary failures are retried: see the options of the constructor.
 */
final class Wasla
{
    /** A longer wait than this (from a Retry-After header) is left to the caller instead of sleeping. */
    private const MAX_RETRY_WAIT_MS = 30_000;

    /** @var array<string, PushProvider> */
    private array $providers = [];
    private int $retries = 2;
    private float $retryDelay = 500;

    /**
     * After the three built-in providers, pass your own providers and any of
     * these options, by name:
     *
     *     new Wasla(fcm: $fcm, apns: $apns, timeout: 5, retries: 3, retryDelay: 250);
     *
     * - timeout: seconds one request to a push service may take before it fails
     *   with TIMEOUT. Default 10; 0 disables the limit. A provider's own
     *   $timeout wins, and a provider with your own HTTP client keeps that
     *   client's limit.
     * - retries: how many times a failed send is tried again when the failure
     *   is temporary (SendResult::$retryable: no response, 429 or 5xx).
     *   Default 2; 0 turns retries off.
     * - retryDelay: base wait before the first retry, in milliseconds; it
     *   doubles on each retry. Default 500.
     *
     * @param PushProvider|int|float ...$more your own providers, and the options above by name
     */
    public function __construct(
        ?FcmProvider $fcm = null,
        ?HmsProvider $hms = null,
        ?ApnsProvider $apns = null,
        PushProvider|int|float ...$more,
    ) {
        $custom = [];
        $timeout = null;
        foreach ($more as $key => $value) {
            if ($value instanceof PushProvider) {
                $custom[] = $value;
            } elseif ($key === 'timeout') {
                $timeout = (float) $value;
            } elseif ($key === 'retries') {
                $this->retries = max(0, (int) $value);
            } elseif ($key === 'retryDelay') {
                $this->retryDelay = max(0.0, (float) $value);
            } else {
                throw new InvalidArgumentException("wasla: unknown option \"{$key}\": use timeout, retries or retryDelay, by name");
            }
        }
        foreach ([$fcm, $hms, $apns] as $provider) {
            if ($provider !== null && $timeout !== null) {
                $provider->defaultTimeout($timeout);
            }
        }
        foreach ([$fcm, $hms, $apns, ...$custom] as $provider) {
            if ($provider !== null) {
                $this->providers[$provider->name()] = $provider;
            }
        }
        if (!$this->providers) {
            throw new InvalidArgumentException('wasla: configure at least one of fcm, hms or apns');
        }
    }

    /** @return list<string> which providers this instance can send to */
    public function configured(): array
    {
        return array_keys($this->providers);
    }

    /**
     * @param array{provider: string, token: string, env?: string} $device as registered by the Wasla client
     * @param array<string, mixed> $message title, body, data, image, sound, badge, silent, priority, ttl, collapseKey, channelId, overrides
     */
    public function send(array $device, array $message): SendResult
    {
        $name = (string) ($device['provider'] ?? '');
        $token = (string) ($device['token'] ?? '');
        $provider = $this->providers[$name] ?? null;
        if ($provider === null) {
            return SendResult::failure($name, $token, 'PROVIDER_NOT_CONFIGURED', "No credentials for \"{$name}\".");
        }
        for ($attempt = 0; ; $attempt++) {
            try {
                $result = $provider->send($device, $message);
            } catch (Throwable $e) {
                return SendResult::failure($name, $token, 'UNEXPECTED_ERROR', $e->getMessage());
            }
            if ($result->ok || !$result->retryable || $attempt >= $this->retries) {
                return $result;
            }
            $waitMs = $result->retryAfter !== null
                ? $result->retryAfter * 1000
                : $this->retryDelay * 2 ** $attempt * (0.5 + mt_rand() / mt_getrandmax() / 2);
            if ($waitMs > self::MAX_RETRY_WAIT_MS) {
                return $result;
            }
            usleep((int) round($waitMs * 1000));
        }
    }

    /**
     * Send the same message to many devices, one after the other. Results keep
     * the order of $devices. Each device is retried like a single send.
     *
     * @param list<array{provider: string, token: string, env?: string}> $devices
     * @return list<SendResult>
     */
    public function sendMany(array $devices, array $message): array
    {
        return array_map(fn (array $device) => $this->send($device, $message), array_values($devices));
    }

    /**
     * Tokens from a batch that should be deleted from your database.
     *
     * @param list<SendResult> $results
     * @return list<string>
     */
    public static function invalidTokens(array $results): array
    {
        return array_values(array_map(
            static fn (SendResult $r) => $r->token,
            array_filter($results, static fn (SendResult $r) => $r->invalidToken),
        ));
    }
}
