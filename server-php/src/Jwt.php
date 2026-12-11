<?php

declare(strict_types=1);

namespace Todi\Wasla;

use RuntimeException;

/** @internal */
final class Jwt
{
    /**
     * @param array<string, mixed> $header
     * @param array<string, mixed> $claims
     */
    public static function sign(array $header, array $claims, string $privateKeyPem): string
    {
        $input = self::b64(json_encode($header, JSON_THROW_ON_ERROR)) . '.' . self::b64(json_encode($claims, JSON_THROW_ON_ERROR));
        $key = openssl_pkey_get_private($privateKeyPem);
        if ($key === false) {
            throw new RuntimeException('wasla: invalid private key');
        }
        if (!openssl_sign($input, $signature, $key, OPENSSL_ALGO_SHA256)) {
            throw new RuntimeException('wasla: signing failed');
        }
        if (($header['alg'] ?? '') === 'ES256') {
            $signature = self::derToRaw($signature, 32);
        }
        return $input . '.' . self::b64($signature);
    }

    public static function b64(string $data): string
    {
        return rtrim(strtr(base64_encode($data), '+/', '-_'), '=');
    }

    /** OpenSSL returns ECDSA signatures as DER; JWT wants r||s, each padded to $size bytes. */
    public static function derToRaw(string $der, int $size): string
    {
        $offset = 2;
        if (ord($der[1]) & 0x80) {
            $offset += ord($der[1]) & 0x7f;
        }
        $parts = [];
        for ($i = 0; $i < 2; $i++) {
            if (ord($der[$offset]) !== 0x02) {
                throw new RuntimeException('wasla: bad ECDSA signature');
            }
            $length = ord($der[$offset + 1]);
            $value = ltrim(substr($der, $offset + 2, $length), "\x00");
            $parts[] = str_pad($value, $size, "\x00", STR_PAD_LEFT);
            $offset += 2 + $length;
        }
        return $parts[0] . $parts[1];
    }
}
