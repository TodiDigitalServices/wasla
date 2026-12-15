<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

use Throwable;
use Todi\Wasla\SendResult;

/**
 * What the built-in providers share: the HTTP client with its time limit, and
 * how a failed request becomes a SendResult.
 *
 * @internal
 */
final class Transport
{
    private ?HttpClient $client;
    private float $defaultTimeout = CurlHttpClient::DEFAULT_TIMEOUT;

    /**
     * @param ?HttpClient $injected the caller's client, which keeps its own time limit
     * @param ?float $timeout seconds for the built-in curl client; null means the default
     */
    public function __construct(private readonly ?HttpClient $injected, private readonly ?float $timeout)
    {
        $this->client = $injected;
    }

    /** The time limit used when the provider was not given its own. */
    public function defaultTimeout(float $seconds): void
    {
        $this->defaultTimeout = $seconds;
        if ($this->injected === null) {
            $this->client = null;
        }
    }

    /** @param array<string, string> $headers */
    public function post(string $url, array $headers, string $body, bool $http2 = false): HttpResponse
    {
        $this->client ??= new CurlHttpClient($this->timeout ?? $this->defaultTimeout);
        return $this->client->post($url, $headers, $body, $http2);
    }

    /**
     * POST for an OAuth access token. Every failure is an OAuthException: no
     * response and 429/5xx are retryable, any other status is not.
     *
     * @param array<string, string> $fields
     */
    public function postForToken(string $label, string $url, array $fields): HttpResponse
    {
        try {
            $res = $this->post($url, ['content-type' => 'application/x-www-form-urlencoded'], http_build_query($fields));
        } catch (Throwable $e) {
            throw new OAuthException("wasla: {$label} OAuth failed: {$e->getMessage()}", true);
        }
        if ($res->status !== 200) {
            throw new OAuthException(
                "wasla: {$label} OAuth failed ({$res->status}): {$res->body}",
                self::retryableStatus($res->status),
                self::retryAfter($res),
            );
        }
        return $res;
    }

    /** HTTP statuses where the same request can succeed later. */
    public static function retryableStatus(int $status): bool
    {
        return in_array($status, [429, 500, 502, 503, 504], true);
    }

    /** The Retry-After header as seconds: accepts a number of seconds or an HTTP date. */
    public static function retryAfter(HttpResponse $res): ?float
    {
        $value = null;
        foreach ($res->headers as $name => $header) {
            if (strtolower((string) $name) === 'retry-after') {
                $value = trim((string) $header);
            }
        }
        if ($value === null || $value === '') {
            return null;
        }
        if (is_numeric($value)) {
            return max(0.0, (float) $value);
        }
        $date = strtotime($value);
        return $date === false ? null : (float) max(0, $date - time());
    }

    /** A request that got no response. Always worth retrying. */
    public static function networkFailure(string $provider, string $token, Throwable $e): SendResult
    {
        return SendResult::failure(
            $provider,
            $token,
            $e instanceof TimeoutException ? 'TIMEOUT' : 'NETWORK_ERROR',
            $e->getMessage(),
            retryable: true,
        );
    }

    /** No access token. Retryable only when the OAuth request got no response or a 429/5xx. */
    public static function authFailure(string $provider, string $token, Throwable $e): SendResult
    {
        return SendResult::failure(
            $provider,
            $token,
            'AUTH_FAILED',
            $e->getMessage(),
            retryable: $e instanceof OAuthException && $e->retryable,
            retryAfter: $e instanceof OAuthException ? $e->retryAfter : null,
        );
    }
}
