<?php

declare(strict_types=1);

namespace Todi\Wasla\Provider;

use InvalidArgumentException;
use RuntimeException;
use Throwable;
use Todi\Wasla\Http\CurlHttpClient;
use Todi\Wasla\Http\HttpClient;
use Todi\Wasla\Jwt;
use Todi\Wasla\SendResult;

/** Firebase Cloud Messaging, HTTP v1 API. Works for Android tokens and for FCM tokens on iOS. */
final class FcmProvider implements PushProvider
{
    private const SCOPE = 'https://www.googleapis.com/auth/firebase.messaging';
    private const DEFAULT_TOKEN_URI = 'https://oauth2.googleapis.com/token';

    /** @var array{project_id: string, client_email: string, private_key: string, token_uri?: string} */
    private array $account;
    private HttpClient $http;
    private ?string $accessToken = null;
    private int $accessTokenExpiresAt = 0;

    /**
     * @param array<string, string>|string $serviceAccount the parsed JSON, the JSON string, or a path to the file
     */
    public function __construct(array|string $serviceAccount, ?HttpClient $http = null)
    {
        if (is_string($serviceAccount)) {
            $json = str_starts_with(ltrim($serviceAccount), '{') ? $serviceAccount : (string) file_get_contents($serviceAccount);
            $serviceAccount = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        }
        if (empty($serviceAccount['project_id']) || empty($serviceAccount['client_email']) || empty($serviceAccount['private_key'])) {
            throw new InvalidArgumentException('wasla: FCM service account needs project_id, client_email and private_key');
        }
        $this->account = $serviceAccount;
        $this->http = $http ?? new CurlHttpClient();
    }

    public function name(): string
    {
        return 'fcm';
    }

    private function accessToken(): string
    {
        if ($this->accessToken !== null && $this->accessTokenExpiresAt - 60 > time()) {
            return $this->accessToken;
        }
        $tokenUri = $this->account['token_uri'] ?? self::DEFAULT_TOKEN_URI;
        $iat = time();
        $assertion = Jwt::sign(
            ['alg' => 'RS256', 'typ' => 'JWT'],
            ['iss' => $this->account['client_email'], 'scope' => self::SCOPE, 'aud' => $tokenUri, 'iat' => $iat, 'exp' => $iat + 3600],
            $this->account['private_key'],
        );
        $res = $this->http->post($tokenUri, ['content-type' => 'application/x-www-form-urlencoded'], http_build_query([
            'grant_type' => 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'assertion' => $assertion,
        ]));
        if ($res->status !== 200) {
            throw new RuntimeException("wasla: FCM OAuth failed ({$res->status}): {$res->body}");
        }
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

        $android = ['priority' => $priority === 'high' ? 'HIGH' : 'NORMAL'];
        if (isset($message['ttl'])) {
            $android['ttl'] = $message['ttl'] . 's';
        }
        if (!empty($message['collapseKey'])) {
            $android['collapse_key'] = $message['collapseKey'];
        }
        $androidNotification = [];
        if (!empty($message['channelId'])) {
            $androidNotification['channel_id'] = $message['channelId'];
        }
        if (!empty($message['sound'])) {
            $androidNotification['sound'] = $message['sound'];
        }
        if (!$silent && $androidNotification) {
            $android['notification'] = $androidNotification;
        }

        $aps = [];
        if ($silent) {
            $aps['content-available'] = 1;
        } else {
            if (!empty($message['sound'])) {
                $aps['sound'] = $message['sound'];
            }
            if (!empty($message['image'])) {
                $aps['mutable-content'] = 1;
            }
        }
        if (isset($message['badge'])) {
            $aps['badge'] = $message['badge'];
        }
        $apnsHeaders = ['apns-priority' => $priority === 'high' && !$silent ? '10' : '5'];
        if ($silent) {
            $apnsHeaders['apns-push-type'] = 'background';
        }
        if (!empty($message['collapseKey'])) {
            $apnsHeaders['apns-collapse-id'] = $message['collapseKey'];
        }

        $body = [
            'token' => $device['token'],
            'android' => $android,
            'apns' => ['headers' => $apnsHeaders, 'payload' => ['aps' => (object) $aps]],
        ];
        if (!$silent && (!empty($message['title']) || !empty($message['body']) || !empty($message['image']))) {
            $notification = [];
            foreach (['title', 'body', 'image'] as $key) {
                if (!empty($message[$key])) {
                    $notification[$key] = $message[$key];
                }
            }
            $body['notification'] = $notification;
        }
        if (!empty($message['data'])) {
            $body['data'] = array_map('strval', $message['data']);
        }
        return ['message' => array_merge($body, $message['overrides']['fcm'] ?? [])];
    }

    public function send(array $device, array $message): SendResult
    {
        try {
            $accessToken = $this->accessToken();
        } catch (Throwable $e) {
            return SendResult::failure('fcm', $device['token'], 'AUTH_FAILED', $e->getMessage());
        }
        $res = $this->http->post(
            "https://fcm.googleapis.com/v1/projects/{$this->account['project_id']}/messages:send",
            ['authorization' => "Bearer {$accessToken}", 'content-type' => 'application/json'],
            json_encode($this->buildRequest($device, $message), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES),
        );
        if ($res->status === 200) {
            $json = json_decode($res->body, true);
            return new SendResult(true, 'fcm', $device['token'], $json['name'] ?? null, status: 200);
        }
        if ($res->status === 401) {
            $this->accessToken = null;
        }
        $error = "HTTP_{$res->status}";
        $detail = $res->body;
        $json = json_decode($res->body, true);
        if (is_array($json) && isset($json['error'])) {
            foreach ($json['error']['details'] ?? [] as $d) {
                if (!empty($d['errorCode'])) {
                    $error = $d['errorCode'];
                    break;
                }
            }
            if ($error === "HTTP_{$res->status}" && !empty($json['error']['status'])) {
                $error = $json['error']['status'];
            }
            $detail = $json['error']['message'] ?? $detail;
        }
        return SendResult::failure('fcm', $device['token'], $error, $detail, $res->status, $error === 'UNREGISTERED' || $res->status === 404);
    }
}
