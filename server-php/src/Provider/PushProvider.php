<?php

declare(strict_types=1);

namespace Todi\Wasla\Provider;

use Todi\Wasla\SendResult;

interface PushProvider
{
    /** "fcm", "hms" or "apns". */
    public function name(): string;

    /**
     * @param array{provider: string, token: string, env?: string} $device
     * @param array<string, mixed> $message
     */
    public function send(array $device, array $message): SendResult;
}
