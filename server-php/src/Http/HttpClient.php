<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

/** Minimal HTTP client, so tests and custom stacks can be injected. */
interface HttpClient
{
    /**
     * Implementations set their own time limit. Throw TimeoutException when it
     * runs out and any other exception when there is no response for another
     * reason: the result is then TIMEOUT or NETWORK_ERROR, and is retried.
     *
     * @param array<string, string> $headers
     * @param bool $http2 APNs only accepts HTTP/2.
     */
    public function post(string $url, array $headers, string $body, bool $http2 = false): HttpResponse;
}
