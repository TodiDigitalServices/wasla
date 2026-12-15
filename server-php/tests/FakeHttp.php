<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use Todi\Wasla\Http\HttpClient;
use Todi\Wasla\Http\HttpResponse;

final class FakeHttp implements HttpClient
{
    /** @var list<array{url: string, headers: array<string, string>, body: string, http2: bool}> */
    public array $requests = [];

    /** @param list<HttpResponse|\Throwable> $responses answered in order; a Throwable is thrown, like a failed request */
    public function __construct(private array $responses)
    {
    }

    public function post(string $url, array $headers, string $body, bool $http2 = false): HttpResponse
    {
        $this->requests[] = compact('url', 'headers', 'body', 'http2');
        $next = array_shift($this->responses) ?? new HttpResponse(500, 'no response queued');
        if ($next instanceof \Throwable) {
            throw $next;
        }
        return $next;
    }
}
