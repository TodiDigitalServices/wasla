<?php

declare(strict_types=1);

namespace Todi\Wasla\Provider;

use InvalidArgumentException;
use Throwable;
use Todi\Wasla\Http\HttpClient;
use Todi\Wasla\Http\Transport;
use Todi\Wasla\Jwt;
use Todi\Wasla\SendResult;

/** Apple Push Notification service over HTTP/2 with token (.p8) authentication. */
final class ApnsProvider implements PushProvider
{
    public const HOSTS = [
        'production' => 'https://api.push.apple.com',
        'sandbox' => 'https://api.sandbox.push.apple.com',
    ];
    /** Reasons that mean the token is permanently dead. */
    private const INVALID_REASONS = ['Unregistered', 'ExpiredToken'];

    private string $key;
    private Transport $http;
    private ?string $jwt = null;
    private int $jwtIssuedAt = 0;
    /** @var array{production: string, sandbox: string} */
    private array $hosts;

    /**
     * @param string $key the .p8 key: its PEM contents or a path to the file
     * @param bool $production default environment for devices that do not say
     * @param array{production?: string, sandbox?: string} $hosts override the APNs hosts (tests, proxies)
     * @param ?float $timeout seconds one request may take. Default 10; 0 disables the limit. Not used with your own $http, which sets its own limit.
     */
    public function __construct(
        string $key,
        private readonly string $keyId,
        private readonly string $teamId,
        private readonly string $bundleId,
        private readonly bool $production = true,
        ?HttpClient $http = null,
        array $hosts = [],
        ?float $timeout = null,
    ) {
        if ($key === '' || $keyId === '' || $teamId === '' || $bundleId === '') {
            throw new InvalidArgumentException('wasla: APNs needs key, keyId, teamId and bundleId');
        }
        $this->key = str_contains($key, 'BEGIN PRIVATE KEY') ? $key : (string) file_get_contents($key);
        $this->http = new Transport($http, $timeout);
        $this->hosts = array_merge(self::HOSTS, $hosts);
    }

    public function name(): string
    {
        return 'apns';
    }

    /**
     * Sets the time limit used when this provider was not given its own. Called by Wasla.
     *
     * @internal
     */
    public function defaultTimeout(float $seconds): void
    {
        $this->http->defaultTimeout($seconds);
    }

    /** Apple wants the token reused for 20-60 minutes; refresh at 50. */
    private function providerToken(): string
    {
        $now = time();
        if ($this->jwt !== null && $now - $this->jwtIssuedAt < 50 * 60) {
            return $this->jwt;
        }
        $this->jwt = Jwt::sign(['alg' => 'ES256', 'kid' => $this->keyId], ['iss' => $this->teamId, 'iat' => $now], $this->key);
        $this->jwtIssuedAt = $now;
        return $this->jwt;
    }

    /** @return array{headers: array<string, string>, payload: array<string, mixed>} */
    public function buildRequest(array $message): array
    {
        $aps = [];
        $headers = ['apns-topic' => $this->bundleId];
        if (!empty($message['silent'])) {
            $aps['content-available'] = 1;
            $headers['apns-push-type'] = 'background';
            $headers['apns-priority'] = '5';
        } else {
            $alert = [];
            foreach (['title', 'body'] as $key) {
                if (!empty($message[$key])) {
                    $alert[$key] = $message[$key];
                }
            }
            $aps['alert'] = (object) $alert;
            if (!empty($message['sound'])) {
                $aps['sound'] = $message['sound'];
            }
            if (!empty($message['image'])) {
                $aps['mutable-content'] = 1;
            }
            $headers['apns-push-type'] = 'alert';
            $headers['apns-priority'] = ($message['priority'] ?? 'high') === 'normal' ? '5' : '10';
        }
        if (isset($message['badge'])) {
            $aps['badge'] = $message['badge'];
        }
        if (isset($message['ttl'])) {
            $headers['apns-expiration'] = (string) (time() + (int) $message['ttl']);
        }
        if (!empty($message['collapseKey'])) {
            $headers['apns-collapse-id'] = $message['collapseKey'];
        }
        $payload = array_map('strval', $message['data'] ?? []);
        $payload['aps'] = $aps;
        if (!empty($message['image'])) {
            $payload['wasla_image'] = $message['image'];
        }
        return [
            'headers' => array_merge($headers, $message['overrides']['apns']['headers'] ?? []),
            'payload' => array_merge($payload, $message['overrides']['apns']['payload'] ?? []),
        ];
    }

    public function send(array $device, array $message): SendResult
    {
        $env = $device['env'] ?? ($this->production ? 'production' : 'sandbox');
        $request = $this->buildRequest($message);
        $headers = ['authorization' => 'bearer ' . $this->providerToken(), 'content-type' => 'application/json'] + $request['headers'];
        $body = json_encode($request['payload'], JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        try {
            $res = $this->http->post($this->hosts[$env === 'sandbox' ? 'sandbox' : 'production'] . '/3/device/' . $device['token'], $headers, $body, true);
        } catch (Throwable $e) {
            return Transport::networkFailure('apns', $device['token'], $e);
        }
        $id = $res->headers['apns-id'] ?? null;
        if ($res->status === 200) {
            return new SendResult(true, 'apns', $device['token'], $id, status: 200);
        }
        $json = json_decode($res->body, true);
        $reason = is_array($json) && isset($json['reason']) ? (string) $json['reason'] : "HTTP_{$res->status}";
        if ($reason === 'ExpiredProviderToken') {
            $this->jwt = null;
        }
        return new SendResult(
            false,
            'apns',
            $device['token'],
            $id,
            $reason,
            $reason === 'BadDeviceToken' ? 'Token rejected. Often a sandbox token sent to production (or the reverse): check the device env.' : null,
            $res->status === 410 || in_array($reason, self::INVALID_REASONS, true),
            $res->status,
            // ExpiredProviderToken: the cached JWT was dropped above, so the next attempt signs a new one.
            $reason === 'ExpiredProviderToken' || Transport::retryableStatus($res->status),
            Transport::retryAfter($res),
        );
    }
}
