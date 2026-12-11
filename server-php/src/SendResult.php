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
    ) {
    }

    public static function failure(string $provider, string $token, string $error, ?string $detail = null, ?int $status = null, bool $invalidToken = false): self
    {
        return new self(false, $provider, $token, null, $error, $detail, $invalidToken, $status);
    }
}
