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
 */
final class Wasla
{
    /** @var array<string, PushProvider> */
    private array $providers = [];

    public function __construct(
        ?FcmProvider $fcm = null,
        ?HmsProvider $hms = null,
        ?ApnsProvider $apns = null,
        PushProvider ...$custom,
    ) {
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
        try {
            return $provider->send($device, $message);
        } catch (Throwable $e) {
            return SendResult::failure($name, $token, 'UNEXPECTED_ERROR', $e->getMessage());
        }
    }

    /**
     * Send the same message to many devices. Results keep the order of $devices.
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
