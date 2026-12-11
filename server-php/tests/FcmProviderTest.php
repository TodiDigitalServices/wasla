<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use PHPUnit\Framework\TestCase;
use Todi\Wasla\Http\HttpResponse;
use Todi\Wasla\Provider\FcmProvider;

final class FcmProviderTest extends TestCase
{
    private function account(): array
    {
        return ['project_id' => 'demo', 'client_email' => 'sa@demo.iam.gserviceaccount.com', 'private_key' => Keys::rsa()];
    }

    public function testSendsWithOAuthTokenAndCachesIt(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"ya29.x","expires_in":3600}'),
            new HttpResponse(200, '{"name":"projects/demo/messages/1"}'),
            new HttpResponse(200, '{"name":"projects/demo/messages/2"}'),
        ]);
        $fcm = new FcmProvider($this->account(), $http);
        $r1 = $fcm->send(['provider' => 'fcm', 'token' => 't1'], ['title' => 'طلبك وصل', 'body' => 'Order #7', 'data' => ['orderId' => 7]]);
        $r2 = $fcm->send(['provider' => 'fcm', 'token' => 't2'], ['body' => 'again']);

        $this->assertTrue($r1->ok);
        $this->assertSame('projects/demo/messages/1', $r1->id);
        $this->assertTrue($r2->ok);
        $this->assertCount(3, $http->requests, 'OAuth token is reused');

        [$header, $claims, $input, $sig] = Keys::decode(explode('assertion=', urldecode($http->requests[0]['body']))[1]);
        $this->assertSame('RS256', $header['alg']);
        $this->assertSame('https://www.googleapis.com/auth/firebase.messaging', $claims['scope']);
        $this->assertSame(1, openssl_verify($input, $sig, Keys::publicPem(Keys::rsa()), OPENSSL_ALGO_SHA256));

        $send = $http->requests[1];
        $this->assertSame('https://fcm.googleapis.com/v1/projects/demo/messages:send', $send['url']);
        $this->assertSame('Bearer ya29.x', $send['headers']['authorization']);
        $this->assertStringContainsString('طلبك وصل', $send['body'], 'Arabic is not escaped');
        $body = json_decode($send['body'], true)['message'];
        $this->assertSame('t1', $body['token']);
        $this->assertSame(['orderId' => '7'], $body['data'], 'data values become strings');
        $this->assertSame('HIGH', $body['android']['priority']);
    }

    public function testUnregisteredMarksTokenInvalid(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"a","expires_in":3600}'),
            new HttpResponse(404, '{"error":{"code":404,"status":"NOT_FOUND","message":"Requested entity was not found.","details":[{"@type":"type.googleapis.com/google.firebase.fcm.v1.FcmError","errorCode":"UNREGISTERED"}]}}'),
        ]);
        $r = (new FcmProvider($this->account(), $http))->send(['provider' => 'fcm', 'token' => 'dead'], ['body' => 'x']);
        $this->assertFalse($r->ok);
        $this->assertSame('UNREGISTERED', $r->error);
        $this->assertTrue($r->invalidToken);
        $this->assertSame(404, $r->status);
    }

    public function testSilentMessageHasNoNotification(): void
    {
        $fcm = new FcmProvider(json_encode($this->account()), new FakeHttp([]));
        $body = $fcm->buildRequest(['provider' => 'fcm', 'token' => 't'], ['title' => 'x', 'silent' => true, 'data' => ['a' => 'b']])['message'];
        $this->assertArrayNotHasKey('notification', $body);
        $this->assertSame('NORMAL', $body['android']['priority']);
        $this->assertSame('background', $body['apns']['headers']['apns-push-type']);
    }

    public function testAuthFailureIsAResultNotAnException(): void
    {
        $http = new FakeHttp([new HttpResponse(400, '{"error":"invalid_grant"}')]);
        $r = (new FcmProvider($this->account(), $http))->send(['provider' => 'fcm', 'token' => 't'], ['body' => 'x']);
        $this->assertFalse($r->ok);
        $this->assertSame('AUTH_FAILED', $r->error);
        $this->assertFalse($r->invalidToken);
    }
}
