<?php

declare(strict_types=1);

namespace Todi\Wasla\Http;

use RuntimeException;

/** A request got no response within its time limit. Reported as the error "TIMEOUT". */
final class TimeoutException extends RuntimeException
{
}
