<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

use RuntimeException;

/**
 * curl-based client. Keeps one handle per host so connections (and the APNs
 * HTTP/2 connection) are reused across sends.
 */
final class CurlHttpClient implements HttpClient
{
    /** @var array<string, \CurlHandle> */
    private array $handles = [];

    public function __construct(private readonly int $timeoutSeconds = 15)
    {
    }

    public function post(string $url, array $headers, string $body, bool $http2 = false): HttpResponse
    {
        $host = (string) parse_url($url, PHP_URL_HOST);
        $handle = $this->handles[$host] ??= curl_init();
        $responseHeaders = [];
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
            CURLOPT_TIMEOUT => $this->timeoutSeconds,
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
            curl_close($handle);
            unset($this->handles[$host]);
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
