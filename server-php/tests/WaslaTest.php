<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use PHPUnit\Framework\TestCase;
use RuntimeException;
use Todi\Wasla\Http\HttpResponse;
use Todi\Wasla\Provider\HmsProvider;
use Todi\Wasla\Provider\PushProvider;
use Todi\Wasla\SendResult;
use Todi\Wasla\Wasla;

final class WaslaTest extends TestCase
{
    public function testRoutesByProviderAndReportsMissingCredentials(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"a","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80000000","requestId":"r"}'),
        ]);
        $wasla = new Wasla(hms: new HmsProvider('1', 's', $http));
        $this->assertSame(['hms'], $wasla->configured());

        $results = $wasla->sendMany([
            ['provider' => 'hms', 'token' => 'h'],
            ['provider' => 'apns', 'token' => 'a'],
        ], ['body' => 'x']);

        $this->assertTrue($results[0]->ok);
        $this->assertSame('hms', $results[0]->provider);
        $this->assertFalse($results[1]->ok);
        $this->assertSame('PROVIDER_NOT_CONFIGURED', $results[1]->error);
    }

    public function testNeverThrowsAndCollectsInvalidTokens(): void
    {
        $boom = new class implements PushProvider {
            public function name(): string
            {
                return 'fcm';
            }

            public function send(array $device, array $message): SendResult
            {
                if ($device['token'] === 'dead') {
                    return SendResult::failure('fcm', 'dead', 'UNREGISTERED', null, 404, true);
                }
                throw new RuntimeException('network down');
            }
        };
        $wasla = new Wasla(null, null, null, $boom);
        $results = $wasla->sendMany([['provider' => 'fcm', 'token' => 'x'], ['provider' => 'fcm', 'token' => 'dead']], ['body' => 'x']);
        $this->assertSame('UNEXPECTED_ERROR', $results[0]->error);
        $this->assertSame(['dead'], Wasla::invalidTokens($results));
    }

    public function testNeedsAtLeastOneProvider(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new Wasla();
    }
}
