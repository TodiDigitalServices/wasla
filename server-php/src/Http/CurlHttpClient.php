<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

use RuntimeException;

/**
 * curl-based client. Keeps one handle per host so connections (and the APNs
 * HTTP/2 connection) are reused across sends.
 *
 * Throws TimeoutException when a request takes longer than the time limit and
 * a RuntimeException for every other transport failure.
 */
final class CurlHttpClient implements HttpClient
{
    /** @var array<string, \CurlHandle> */
    private array $handles = [];

    /** Default time one request may take, in seconds. */
    public const DEFAULT_TIMEOUT = 10.0;

    /**
     * @param int|float $timeoutSeconds time one request may take, connecting included. Zero or less disables the limit.
     */
    public function __construct(private readonly int|float $timeoutSeconds = self::DEFAULT_TIMEOUT)
    {
    }

    public function post(string $url, array $headers, string $body, bool $http2 = false): HttpResponse
    {
        $host = (string) parse_url($url, PHP_URL_HOST);
        $handle = $this->handles[$host] ??= curl_init();
        $responseHeaders = [];
        $timeoutMs = $this->timeoutSeconds > 0 ? max(1, (int) round($this->timeoutSeconds * 1000)) : 0;
        $lines = [];
        foreach ($headers as $name => $value) {
            $lines[] = $name . ': ' . $value;
        }
        curl_setopt_array($handle, [
            CURLOPT_URL => $url,
            CURLOPT_POST => true,
            CURLOPT_POSTFIELDS => $body,
            CURLOPT_HTTPHEADER => $lines,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT_MS => $timeoutMs,
            CURLOPT_CONNECTTIMEOUT_MS => $timeoutMs,
            // Without this, curl cannot time out a slow DNS lookup in less than a second.
            CURLOPT_NOSIGNAL => true,
            CURLOPT_HTTP_VERSION => $http2 ? CURL_HTTP_VERSION_2_0 : CURL_HTTP_VERSION_1_1,
            CURLOPT_HEADERFUNCTION => static function ($ch, string $line) use (&$responseHeaders): int {
                $parts = explode(':', $line, 2);
                if (count($parts) === 2) {
                    $responseHeaders[strtolower(trim($parts[0]))] = trim($parts[1]);
                }
                return strlen($line);
            },
        ]);
        $result = curl_exec($handle);
        if ($result === false) {
            $error = curl_error($handle);
            $timedOut = curl_errno($handle) === CURLE_OPERATION_TIMEDOUT;
            // Drop the handle: after a failure (a stalled APNs connection above all) the next request must reconnect.
            curl_close($handle);
            unset($this->handles[$host]);
            if ($timedOut) {
                throw new TimeoutException("wasla: no response after {$timeoutMs} ms: {$error}");
            }
            throw new RuntimeException('wasla: HTTP request failed: ' . $error);
        }
        return new HttpResponse((int) curl_getinfo($handle, CURLINFO_RESPONSE_CODE), (string) $result, $responseHeaders);
    }

    public function close(): void
    {
        foreach ($this->handles as $handle) {
            curl_close($handle);
        }
        $this->handles = [];
    }
}
