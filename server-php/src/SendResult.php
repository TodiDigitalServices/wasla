<?php

declare(strict_types=1);

namespace Todi\Wasla;

final class SendResult
{
    public function __construct(
        public readonly bool $ok,
        public readonly string $provider,
        public readonly string $token,
        /** The provider's message id, when it returns one. */
        public readonly ?string $id = null,
        /** Provider error code or reason, when ok is false. */
        public readonly ?string $error = null,
        public readonly ?string $detail = null,
        /**
         * True when the provider says the token is permanently dead (app
         * uninstalled, token expired). Delete these devices from your database.
         */
        public readonly bool $invalidToken = false,
        public readonly ?int $status = null,
        /**
         * True when the same send can succeed later: no response (network error,
         * timeout), rate limiting (429) or a provider outage (5xx). Wasla::send
         * already retries these; when you still see it, queue the message and
         * try again later.
         */
        public readonly bool $retryable = false,
        /** Seconds the provider asked to wait before the next attempt (its Retry-After header). */
        public readonly ?float $retryAfter = null,
    ) {
    }

    public static function failure(
        string $provider,
        string $token,
        string $error,
        ?string $detail = null,
        ?int $status = null,
        bool $invalidToken = false,
        bool $retryable = false,
        ?float $retryAfter = null,
    ): self {
        return new self(false, $provider, $token, null, $error, $detail, $invalidToken, $status, $retryable, $retryAfter);
    }
}
