<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

final class Keys
{
    private static ?string $rsa = null;
    private static ?string $ec = null;

    public static function rsa(): string
    {
        if (self::$rsa === null) {
            openssl_pkey_export(openssl_pkey_new(['private_key_type' => OPENSSL_KEYTYPE_RSA, 'private_key_bits' => 2048]), self::$rsa);
        }
        return self::$rsa;
    }

    public static function ec(): string
    {
        if (self::$ec === null) {
            openssl_pkey_export(openssl_pkey_new(['private_key_type' => OPENSSL_KEYTYPE_EC, 'curve_name' => 'prime256v1']), self::$ec);
        }
        return self::$ec;
    }

    public static function publicPem(string $privatePem): string
    {
        return openssl_pkey_get_details(openssl_pkey_get_private($privatePem))['key'];
    }

    /** @return array{0: array<string, mixed>, 1: array<string, mixed>, 2: string, 3: string} header, claims, signing input, raw signature */
    public static function decode(string $jwt): array
    {
        [$h, $c, $s] = explode('.', $jwt);
        $dec = static fn (string $v) => base64_decode(strtr($v, '-_', '+/') . str_repeat('=', (4 - strlen($v) % 4) % 4));
        return [json_decode($dec($h), true), json_decode($dec($c), true), "$h.$c", $dec($s)];
    }

    /** Raw r||s to DER, to check ES256 signatures with openssl_verify. */
    public static function rawToDer(string $raw): string
    {
        $int = static function (string $v): string {
            $v = ltrim($v, "\x00");
            if ($v === '' || ord($v[0]) & 0x80) {
                $v = "\x00" . $v;
            }
            return "\x02" . chr(strlen($v)) . $v;
        };
        $seq = $int(substr($raw, 0, 32)) . $int(substr($raw, 32));
        return "\x30" . chr(strlen($seq)) . $seq;
    }
}
