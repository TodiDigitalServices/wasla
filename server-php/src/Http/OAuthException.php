<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

use RuntimeException;

/**
 * An OAuth token request that failed: no response, or an error status.
 *
 * @internal
 */
final class OAuthException extends RuntimeException
{
    public function __construct(string $message, public readonly bool $retryable, public readonly ?float $retryAfter = null)
    {
        parent::__construct($message);
    }
}
