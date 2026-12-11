<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use PHPUnit\Framework\TestCase;
use Todi\Wasla\Http\HttpResponse;
use Todi\Wasla\Provider\HmsProvider;

final class HmsProviderTest extends TestCase
{
    public function testSendsDataAsJsonStringWithClickAction(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"hms-at","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80000000","msg":"Success","requestId":"req-1"}'),
        ]);
        $r = (new HmsProvider('123456', 'secret', $http))->send(
            ['provider' => 'hms', 'token' => 'h1'],
            ['title' => 'طلبك وصل', 'body' => 'Order #7', 'data' => ['orderId' => '7'], 'collapseKey' => 'order-7'],
        );
        $this->assertTrue($r->ok);
        $this->assertSame('req-1', $r->id);

        $this->assertStringContainsString('client_id=123456', $http->requests[0]['body']);
        $this->assertSame('https://push-api.cloud.huawei.com/v1/123456/messages:send', $http->requests[1]['url']);
        $message = json_decode($http->requests[1]['body'], true)['message'];
        $this->assertSame(['h1'], $message['token']);
        $this->assertSame('{"orderId":"7"}', $message['data']);
        $this->assertSame(['type' => 3], $message['android']['notification']['click_action']);
        $this->assertSame('order-7', $message['android']['notification']['tag']);
    }

    public function testInvalidTokenCode(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"a","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80300007","msg":"All the tokens are invalid"}'),
        ]);
        $r = (new HmsProvider('1', 's', $http))->send(['provider' => 'hms', 'token' => 'dead'], ['body' => 'x']);
        $this->assertFalse($r->ok);
        $this->assertSame('80300007', $r->error);
        $this->assertTrue($r->invalidToken);
    }

    public function testRefreshesExpiredOAuthTokenOnce(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"old","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80200003","msg":"OAuth token expired"}'),
            new HttpResponse(200, '{"access_token":"new","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80000000","requestId":"r2"}'),
        ]);
        $r = (new HmsProvider('1', 's', $http))->send(['provider' => 'hms', 'token' => 't'], ['body' => 'x']);
        $this->assertTrue($r->ok);
        $this->assertSame('Bearer new', $http->requests[3]['headers']['authorization']);
    }

    public function testSilentMessageHasNoNotification(): void
    {
        $body = (new HmsProvider('1', 's', new FakeHttp([])))->buildRequest(['token' => 't'], ['title' => 'x', 'silent' => true])['message'];
        $this->assertArrayNotHasKey('notification', $body);
        $this->assertArrayNotHasKey('notification', $body['android']);
        $this->assertSame('NORMAL', $body['android']['urgency']);
    }
}
