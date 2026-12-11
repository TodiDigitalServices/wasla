<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

final class HttpResponse
{
    /** @param array<string, string> $headers lower-cased header names */
    public function __construct(
        public readonly int $status,
        public readonly string $body,
        public readonly array $headers = [],
    ) {
    }
}
