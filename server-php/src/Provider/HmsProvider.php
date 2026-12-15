<?php

declare(strict_types=1);

namespace Todi\Wasla\Provider;

use InvalidArgumentException;
use Throwable;
use Todi\Wasla\Http\HttpClient;
use Todi\Wasla\Http\Transport;
use Todi\Wasla\SendResult;

/** Huawei HMS Push Kit, v1 server API (Android-based EMUI / HarmonyOS 2-4 devices). */
final class HmsProvider implements PushProvider
{
    private const DEFAULT_TOKEN_URL = 'https://oauth-login.cloud.huawei.com/oauth2/v3/token';
    private const DEFAULT_API_BASE = 'https://push-api.cloud.huawei.com';
    /** Codes that mean the token is permanently invalid. */
    private const INVALID_TOKEN_CODES = ['80300007'];
    /** Codes that mean our OAuth access token was rejected: refresh and retry once. */
    private const AUTH_CODES = ['80200001', '80200003'];
    /** Codes for a failure on Huawei's side: the same request can succeed later. */
    private const RETRYABLE_CODES = ['81000001'];

    private Transport $http;
    private ?string $accessToken = null;
    private int $accessTokenExpiresAt = 0;

    /**
     * @param ?float $timeout seconds one request may take. Default 10; 0 disables the limit. Not used with your own $http, which sets its own limit.
     */
    public function __construct(
        private readonly string $appId,
        private readonly string $appSecret,
        ?HttpClient $http = null,
        private readonly string $tokenUrl = self::DEFAULT_TOKEN_URL,
        private readonly string $apiBase = self::DEFAULT_API_BASE,
        ?float $timeout = null,
    ) {
        if ($appId === '' || $appSecret === '') {
            throw new InvalidArgumentException('wasla: HMS needs appId and appSecret');
        }
        $this->http = new Transport($http, $timeout);
    }

    public function name(): string
    {
        return 'hms';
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

    private function accessToken(bool $force): string
    {
        if (!$force && $this->accessToken !== null && $this->accessTokenExpiresAt - 60 > time()) {
            return $this->accessToken;
        }
        $res = $this->http->postForToken('HMS', $this->tokenUrl, [
            'grant_type' => 'client_credentials',
            'client_id' => $this->appId,
            'client_secret' => $this->appSecret,
        ]);
        $json = json_decode($res->body, true, 512, JSON_THROW_ON_ERROR);
        $this->accessToken = $json['access_token'];
        $this->accessTokenExpiresAt = time() + (int) $json['expires_in'];
        return $this->accessToken;
    }

    /** @return array<string, mixed> */
    public function buildRequest(array $device, array $message): array
    {
        $silent = !empty($message['silent']);
        $priority = $message['priority'] ?? ($silent ? 'normal' : 'high');
        $android = ['urgency' => $priority === 'high' ? 'HIGH' : 'NORMAL'];
        if (isset($message['ttl'])) {
            $android['ttl'] = $message['ttl'] . 's';
        }
        if (!$silent) {
            // HMS requires a click action on notification messages; type 3 opens the app.
            $notification = ['click_action' => ['type' => 3]];
            foreach (['title', 'body', 'image'] as $key) {
                if (!empty($message[$key])) {
                    $notification[$key] = $message[$key];
                }
            }
            if (!empty($message['channelId'])) {
                $notification['channel_id'] = $message['channelId'];
            }
            if (!empty($message['sound'])) {
                $notification['default_sound'] = $message['sound'] === 'default';
            }
            if (!empty($message['collapseKey'])) {
                $notification['tag'] = $message['collapseKey'];
            }
            $android['notification'] = $notification;
        }
        $body = ['token' => [$device['token']], 'android' => $android];
        if (!empty($message['data'])) {
            // HMS wants data as a JSON string.
            $body['data'] = json_encode(array_map('strval', $message['data']), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE);
        }
        if (!$silent && (!empty($message['title']) || !empty($message['body']))) {
            $notification = [];
            foreach (['title', 'body', 'image'] as $key) {
                if (!empty($message[$key])) {
                    $notification[$key] = $message[$key];
                }
            }
            $body['notification'] = $notification;
        }
        return ['validate_only' => false, 'message' => array_merge($body, $message['overrides']['hms'] ?? [])];
    }

    public function send(array $device, array $message, bool $retried = false): SendResult
    {
        try {
            $accessToken = $this->accessToken($retried);
        } catch (Throwable $e) {
            return Transport::authFailure('hms', $device['token'], $e);
        }
        $body = json_encode($this->buildRequest($device, $message), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        try {
            $res = $this->http->post(
                "{$this->apiBase}/v1/{$this->appId}/messages:send",
                ['authorization' => "Bearer {$accessToken}", 'content-type' => 'application/json;charset=utf-8'],
                $body,
            );
        } catch (Throwable $e) {
            return Transport::networkFailure('hms', $device['token'], $e);
        }
        $json = json_decode($res->body, true);
        $json = is_array($json) ? $json : [];
        $code = isset($json['code']) ? (string) $json['code'] : "HTTP_{$res->status}";
        if ($res->status === 200 && $code === '80000000') {
            return new SendResult(true, 'hms', $device['token'], $json['requestId'] ?? null, status: 200);
        }
        if (($res->status === 401 || in_array($code, self::AUTH_CODES, true)) && !$retried) {
            $this->accessToken = null;
            return $this->send($device, $message, true);
        }
        return SendResult::failure(
            'hms',
            $device['token'],
            $code,
            $json['msg'] ?? $res->body,
            $res->status,
            in_array($code, self::INVALID_TOKEN_CODES, true),
            Transport::retryableStatus($res->status) || in_array($code, self::RETRYABLE_CODES, true),
            Transport::retryAfter($res),
        );
    }
}
