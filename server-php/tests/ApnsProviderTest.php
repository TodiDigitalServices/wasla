<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use PHPUnit\Framework\TestCase;
use Todi\Wasla\Http\HttpResponse;
use Todi\Wasla\Provider\ApnsProvider;

final class ApnsProviderTest extends TestCase
{
    private function apns(FakeHttp $http, bool $production = true): ApnsProvider
    {
        return new ApnsProvider(Keys::ec(), 'KEYID12345', 'TEAMID1234', 'com.todi.app', $production, $http);
    }

    public function testSendsOverHttp2WithValidEs256Token(): void
    {
        $http = new FakeHttp([new HttpResponse(200, '', ['apns-id' => 'uuid-1'])]);
        $r = $this->apns($http)->send(
            ['provider' => 'apns', 'token' => 'abc123'],
            ['title' => 'طلبك وصل', 'body' => 'Order #7', 'data' => ['screen' => 'order'], 'badge' => 2],
        );
        $this->assertTrue($r->ok);
        $this->assertSame('uuid-1', $r->id);

        $req = $http->requests[0];
        $this->assertTrue($req['http2']);
        $this->assertSame('https://api.push.apple.com/3/device/abc123', $req['url']);
        $this->assertSame('com.todi.app', $req['headers']['apns-topic']);
        $this->assertSame('alert', $req['headers']['apns-push-type']);
        $this->assertSame('10', $req['headers']['apns-priority']);

        [$header, $claims, $input, $raw] = Keys::decode(substr($req['headers']['authorization'], 7));
        $this->assertSame(['alg' => 'ES256', 'kid' => 'KEYID12345'], $header);
        $this->assertSame('TEAMID1234', $claims['iss']);
        $this->assertSame(64, strlen($raw));
        $this->assertSame(1, openssl_verify($input, Keys::rawToDer($raw), Keys::publicPem(Keys::ec()), OPENSSL_ALGO_SHA256));

        $payload = json_decode($req['body'], true);
        $this->assertSame(['title' => 'طلبك وصل', 'body' => 'Order #7'], $payload['aps']['alert']);
        $this->assertSame(2, $payload['aps']['badge']);
        $this->assertSame('order', $payload['screen']);
    }

    public function testSandboxDevicesGoToSandboxHost(): void
    {
        $http = new FakeHttp([new HttpResponse(200, '')]);
        $this->apns($http)->send(['provider' => 'apns', 'token' => 't', 'env' => 'sandbox'], ['body' => 'x']);
        $this->assertStringStartsWith('https://api.sandbox.push.apple.com/', $http->requests[0]['url']);
    }

    public function testUnregisteredIsInvalidAndBadDeviceTokenExplained(): void
    {
        $http = new FakeHttp([
            new HttpResponse(410, '{"reason":"Unregistered","timestamp":1}'),
            new HttpResponse(400, '{"reason":"BadDeviceToken"}'),
        ]);
        $apns = $this->apns($http);
        $gone = $apns->send(['provider' => 'apns', 'token' => 'gone'], ['body' => 'x']);
        $this->assertTrue($gone->invalidToken);
        $this->assertSame('Unregistered', $gone->error);

        $bad = $apns->send(['provider' => 'apns', 'token' => 'bad'], ['body' => 'x']);
        $this->assertFalse($bad->invalidToken);
        $this->assertStringContainsString('sandbox', (string) $bad->detail);
    }

    public function testSilentPush(): void
    {
        $req = $this->apns(new FakeHttp([]))->buildRequest(['silent' => true, 'data' => ['k' => 'v']]);
        $this->assertSame('background', $req['headers']['apns-push-type']);
        $this->assertSame('5', $req['headers']['apns-priority']);
        $this->assertSame(['content-available' => 1], $req['payload']['aps']);
    }
}
