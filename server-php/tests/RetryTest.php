<?php

declare(strict_types=1);

namespace Todi\Wasla\Tests;

use InvalidArgumentException;
use PHPUnit\Framework\TestCase;
use RuntimeException;
use Todi\Wasla\Http\CurlHttpClient;
use Todi\Wasla\Http\HttpResponse;
use Todi\Wasla\Http\TimeoutException;
use Todi\Wasla\Provider\ApnsProvider;
use Todi\Wasla\Provider\FcmProvider;
use Todi\Wasla\Provider\HmsProvider;
use Todi\Wasla\Provider\PushProvider;
use Todi\Wasla\SendResult;
use Todi\Wasla\Wasla;

final class RetryTest extends TestCase
{
    private const DEVICE = ['provider' => 'fcm', 'token' => 't'];

    /**
     * A provider that answers with the queued results in order, repeating the last one.
     *
     * @param list<array<string, mixed>> $results named arguments of SendResult, on top of a plain failure
     */
    private function scripted(array $results): PushProvider
    {
        return new class($results) implements PushProvider {
            public int $attempts = 0;

            public function __construct(private readonly array $results)
            {
            }

            public function name(): string
            {
                return 'fcm';
            }

            public function send(array $device, array $message): SendResult
            {
                $next = $this->results[min($this->attempts++, count($this->results) - 1)];
                return new SendResult(...array_merge(['ok' => false, 'provider' => 'fcm', 'token' => $device['token']], $next));
            }
        };
    }

    private function oauth(): HttpResponse
    {
        return new HttpResponse(200, '{"access_token":"token","expires_in":3600}');
    }

    /** @param list<HttpResponse|\Throwable> $responses */
    private function fcm(array $responses): FcmProvider
    {
        $account = ['project_id' => 'demo', 'client_email' => 'sa@demo.iam.gserviceaccount.com', 'private_key' => Keys::rsa()];
        return new FcmProvider($account, new FakeHttp($responses));
    }

    /** @param list<HttpResponse|\Throwable> $responses */
    private function hms(array $responses): HmsProvider
    {
        return new HmsProvider('123456', 'secret', new FakeHttp($responses));
    }

    /** @param list<HttpResponse|\Throwable> $responses */
    private function apns(array $responses): ApnsProvider
    {
        return new ApnsProvider(Keys::ec(), 'KEYID12345', 'TEAMID1234', 'com.todi.app', true, new FakeHttp($responses));
    }

    public function testResultIsNotRetryableByDefault(): void
    {
        $r = SendResult::failure('fcm', 't', 'INVALID_ARGUMENT');
        $this->assertFalse($r->retryable);
        $this->assertNull($r->retryAfter);
    }

    public function testRetryableFailureIsTriedAgainUntilItSucceeds(): void
    {
        $provider = $this->scripted([
            ['error' => 'UNAVAILABLE', 'retryable' => true],
            ['error' => 'UNAVAILABLE', 'retryable' => true],
            ['ok' => true],
        ]);
        $r = (new Wasla(null, null, null, $provider, retryDelay: 1))->send(self::DEVICE, ['title' => 'x']);
        $this->assertTrue($r->ok);
        $this->assertSame(3, $provider->attempts);
    }

    public function testGivesUpAfterRetriesAndKeepsTheRetryableFlag(): void
    {
        $provider = $this->scripted([['error' => 'UNAVAILABLE', 'retryable' => true]]);
        $r = (new Wasla(null, null, null, $provider, retries: 1, retryDelay: 1))->send(self::DEVICE, ['title' => 'x']);
        $this->assertFalse($r->ok);
        $this->assertTrue($r->retryable);
        $this->assertSame(2, $provider->attempts);
    }

    public function testDefaultIsTwoRetries(): void
    {
        $provider = $this->scripted([['error' => 'UNAVAILABLE', 'retryable' => true]]);
        (new Wasla(null, null, null, $provider, retryDelay: 1))->send(self::DEVICE, []);
        $this->assertSame(3, $provider->attempts);
    }

    public function testPermanentFailuresAndZeroRetriesAreNotRetried(): void
    {
        $permanent = $this->scripted([['error' => 'INVALID_ARGUMENT']]);
        (new Wasla(null, null, null, $permanent, retryDelay: 1))->send(self::DEVICE, []);
        $this->assertSame(1, $permanent->attempts);

        $off = $this->scripted([['error' => 'UNAVAILABLE', 'retryable' => true]]);
        (new Wasla(null, null, null, $off, retries: 0))->send(self::DEVICE, []);
        $this->assertSame(1, $off->attempts);
    }

    public function testExceptionsAndMissingProvidersAreNotRetried(): void
    {
        $boom = new class implements PushProvider {
            public int $attempts = 0;

            public function name(): string
            {
                return 'fcm';
            }

            public function send(array $device, array $message): SendResult
            {
                $this->attempts++;
                throw new RuntimeException('bug');
            }
        };
        $wasla = new Wasla(null, null, null, $boom, retryDelay: 1);
        $r = $wasla->send(self::DEVICE, []);
        $this->assertSame('UNEXPECTED_ERROR', $r->error);
        $this->assertFalse($r->retryable);
        $this->assertSame(1, $boom->attempts);
        $this->assertFalse($wasla->send(['provider' => 'apns', 'token' => 'a'], [])->retryable);
    }

    public function testWaitsForRetryAfterAndLeavesALongOneToTheCaller(): void
    {
        $short = $this->scripted([['error' => 'QUOTA_EXCEEDED', 'retryable' => true, 'retryAfter' => 0.05], ['ok' => true]]);
        $started = microtime(true);
        $ok = (new Wasla(null, null, null, $short, retryDelay: 1))->send(self::DEVICE, []);
        $this->assertTrue($ok->ok);
        $this->assertGreaterThanOrEqual(0.045, microtime(true) - $started, 'slept for the Retry-After time');

        $long = $this->scripted([['error' => 'QUOTA_EXCEEDED', 'retryable' => true, 'retryAfter' => 3600.0], ['ok' => true]]);
        $r = (new Wasla(null, null, null, $long, retryDelay: 1))->send(self::DEVICE, []);
        $this->assertFalse($r->ok);
        $this->assertSame(3600.0, $r->retryAfter);
        $this->assertSame(1, $long->attempts);
    }

    public function testSendManyRetriesEachDevice(): void
    {
        $provider = $this->scripted([['error' => 'UNAVAILABLE', 'retryable' => true], ['ok' => true], ['ok' => true]]);
        $results = (new Wasla(null, null, null, $provider, retryDelay: 1))->sendMany([self::DEVICE, ['provider' => 'fcm', 'token' => 'u']], []);
        $this->assertTrue($results[0]->ok);
        $this->assertTrue($results[1]->ok);
        $this->assertSame(3, $provider->attempts);
    }

    public function testUnknownOptionIsRejected(): void
    {
        $this->expectException(InvalidArgumentException::class);
        new Wasla(null, null, null, $this->scripted([['ok' => true]]), retry: 3);
    }

    public function testFcm503IsRetryableWithRetryAfterAnd400IsNot(): void
    {
        $busy = $this->fcm([
            $this->oauth(),
            new HttpResponse(503, '{"error":{"status":"UNAVAILABLE","message":"try later"}}', ['retry-after' => '7']),
        ])->send(self::DEVICE, []);
        $this->assertSame('UNAVAILABLE', $busy->error);
        $this->assertTrue($busy->retryable);
        $this->assertSame(7.0, $busy->retryAfter);

        $bad = $this->fcm([
            $this->oauth(),
            new HttpResponse(400, '{"error":{"status":"INVALID_ARGUMENT","message":"bad"}}'),
        ])->send(self::DEVICE, []);
        $this->assertFalse($bad->retryable);
        $this->assertNull($bad->retryAfter);
    }

    public function testRetryAfterAcceptsAnHttpDate(): void
    {
        $r = $this->fcm([
            $this->oauth(),
            new HttpResponse(429, '{"error":{"status":"RESOURCE_EXHAUSTED"}}', ['retry-after' => gmdate('D, d M Y H:i:s', time() + 120) . ' GMT']),
        ])->send(self::DEVICE, []);
        $this->assertTrue($r->retryable);
        $this->assertEqualsWithDelta(120.0, $r->retryAfter, 2.0);

        $junk = $this->fcm([$this->oauth(), new HttpResponse(429, '{}', ['retry-after' => 'soon'])])->send(self::DEVICE, []);
        $this->assertNull($junk->retryAfter);
    }

    public function testFcm401DropsTheAccessTokenAndIsRetried(): void
    {
        $http = new FakeHttp([
            new HttpResponse(200, '{"access_token":"old","expires_in":3600}'),
            new HttpResponse(401, '{"error":{"status":"UNAUTHENTICATED","message":"expired"}}'),
            new HttpResponse(200, '{"access_token":"new","expires_in":3600}'),
            new HttpResponse(200, '{"name":"projects/demo/messages/1"}'),
        ]);
        $account = ['project_id' => 'demo', 'client_email' => 'sa@demo.iam.gserviceaccount.com', 'private_key' => Keys::rsa()];
        $fcm = new FcmProvider($account, $http);

        $r = (new Wasla(fcm: $fcm, retryDelay: 1))->send(self::DEVICE, ['title' => 'x']);
        $this->assertTrue($r->ok);
        $this->assertCount(4, $http->requests);
        $this->assertSame('Bearer new', $http->requests[3]['headers']['authorization']);
    }

    public function testFcmTransportFailuresAreNetworkErrorOrTimeout(): void
    {
        $net = $this->fcm([$this->oauth(), new RuntimeException('connection reset')])->send(self::DEVICE, []);
        $this->assertSame('NETWORK_ERROR', $net->error);
        $this->assertTrue($net->retryable);
        $this->assertNull($net->status);

        $slow = $this->fcm([$this->oauth(), new TimeoutException('no response')])->send(self::DEVICE, []);
        $this->assertSame('TIMEOUT', $slow->error);
        $this->assertTrue($slow->retryable);
    }

    public function testOAuthOutageIsARetryableAuthFailure(): void
    {
        $outage = $this->fcm([new HttpResponse(503, 'down', ['retry-after' => '3'])])->send(self::DEVICE, []);
        $this->assertSame('AUTH_FAILED', $outage->error);
        $this->assertTrue($outage->retryable);
        $this->assertSame(3.0, $outage->retryAfter);

        $limited = $this->hms([new HttpResponse(429, 'slow down')])->send(['provider' => 'hms', 'token' => 't'], []);
        $this->assertSame('AUTH_FAILED', $limited->error);
        $this->assertTrue($limited->retryable);

        foreach ([new RuntimeException('connection reset'), new TimeoutException('no response')] as $failure) {
            $fcm = $this->fcm([$failure])->send(self::DEVICE, []);
            $this->assertSame('AUTH_FAILED', $fcm->error);
            $this->assertTrue($fcm->retryable);
            $hms = $this->hms([$failure])->send(['provider' => 'hms', 'token' => 't'], []);
            $this->assertSame('AUTH_FAILED', $hms->error);
            $this->assertTrue($hms->retryable);
        }

        $denied = $this->fcm([new HttpResponse(400, '{"error":"invalid_grant"}')])->send(self::DEVICE, []);
        $this->assertSame('AUTH_FAILED', $denied->error);
        $this->assertFalse($denied->retryable);
    }

    public function testOAuthOutageIsRetriedBySend(): void
    {
        $http = new FakeHttp([
            new HttpResponse(503, 'down'),
            new HttpResponse(200, '{"access_token":"a","expires_in":3600}'),
            new HttpResponse(200, '{"code":"80000000","requestId":"r"}'),
        ]);
        $r = (new Wasla(hms: new HmsProvider('1', 's', $http), retryDelay: 1))->send(['provider' => 'hms', 'token' => 't'], ['body' => 'x']);
        $this->assertTrue($r->ok);
        $this->assertCount(3, $http->requests);
    }

    public function testHmsOutagesAreRetryableAndABadTokenIsNot(): void
    {
        $device = ['provider' => 'hms', 'token' => 't'];
        $this->assertTrue($this->hms([$this->oauth(), new HttpResponse(503, 'busy')])->send($device, ['title' => 'x'])->retryable);
        $inner = $this->hms([$this->oauth(), new HttpResponse(200, '{"code":"81000001","msg":"System inner error"}')])->send($device, ['title' => 'x']);
        $this->assertSame('81000001', $inner->error);
        $this->assertTrue($inner->retryable);

        $dead = $this->hms([$this->oauth(), new HttpResponse(200, '{"code":"80300007","msg":"illegal token"}')])->send($device, ['title' => 'x']);
        $this->assertFalse($dead->retryable);
        $this->assertTrue($dead->invalidToken);

        $slow = $this->hms([$this->oauth(), new TimeoutException('no response')])->send($device, []);
        $this->assertSame('TIMEOUT', $slow->error);
        $this->assertTrue($slow->retryable);
        $net = $this->hms([$this->oauth(), new RuntimeException('connection reset')])->send($device, []);
        $this->assertSame('NETWORK_ERROR', $net->error);
        $this->assertTrue($net->retryable);
    }

    public function testApnsOutagesAndAnExpiredProviderTokenAreRetryableAndABadTokenIsNot(): void
    {
        $device = ['provider' => 'apns', 'token' => 't'];
        $limited = $this->apns([new HttpResponse(429, '{"reason":"TooManyRequests"}', ['retry-after' => '2'])])->send($device, ['title' => 'x']);
        $this->assertTrue($limited->retryable);
        $this->assertSame(2.0, $limited->retryAfter);
        $this->assertTrue($this->apns([new HttpResponse(503, '{"reason":"ServiceUnavailable"}')])->send($device, [])->retryable);

        $bad = $this->apns([new HttpResponse(400, '{"reason":"BadDeviceToken"}')])->send($device, []);
        $this->assertFalse($bad->retryable);
        $gone = $this->apns([new HttpResponse(410, '{"reason":"Unregistered"}')])->send($device, []);
        $this->assertFalse($gone->retryable);
        $this->assertTrue($gone->invalidToken);

        $slow = $this->apns([new TimeoutException('no response')])->send($device, []);
        $this->assertSame('TIMEOUT', $slow->error);
        $this->assertTrue($slow->retryable);
        $net = $this->apns([new RuntimeException('connection reset')])->send($device, []);
        $this->assertSame('NETWORK_ERROR', $net->error);
        $this->assertTrue($net->retryable);
    }

    public function testApnsExpiredProviderTokenIsRetriedWithANewToken(): void
    {
        $http = new FakeHttp([
            new HttpResponse(403, '{"reason":"ExpiredProviderToken"}'),
            new HttpResponse(200, '', ['apns-id' => 'id-ok']),
        ]);
        $apns = new ApnsProvider(Keys::ec(), 'KEYID12345', 'TEAMID1234', 'com.todi.app', true, $http);
        $expired = $apns->send(['provider' => 'apns', 'token' => 't'], []);
        $this->assertSame('ExpiredProviderToken', $expired->error);
        $this->assertTrue($expired->retryable);

        $ok = $apns->send(['provider' => 'apns', 'token' => 't'], []);
        $this->assertTrue($ok->ok);
        // ECDSA signatures are random, so a token signed again is never the same string.
        $this->assertNotSame($http->requests[0]['headers']['authorization'], $http->requests[1]['headers']['authorization']);
    }

    /** A local port that accepts connections and never answers. */
    private function silentServer(): mixed
    {
        $server = stream_socket_server('tcp://127.0.0.1:0', $errno, $error);
        $this->assertNotFalse($server, (string) $error);
        return $server;
    }

    private function url(mixed $server): string
    {
        return 'http://' . stream_socket_get_name($server, false);
    }

    public function testCurlClientTimesOutAndReportsOtherFailures(): void
    {
        $server = $this->silentServer();
        $started = microtime(true);
        try {
            (new CurlHttpClient(0.2))->post($this->url($server), [], 'x');
            $this->fail('expected a timeout');
        } catch (TimeoutException $e) {
            $this->assertLessThan(3.0, microtime(true) - $started);
        }

        $closed = $this->url($server);
        fclose($server);
        try {
            (new CurlHttpClient(2))->post($closed, [], 'x');
            $this->fail('expected a connection failure');
        } catch (RuntimeException $e) {
            $this->assertNotInstanceOf(TimeoutException::class, $e);
        }
    }

    public function testProviderTimeoutOverTheRealClient(): void
    {
        $server = $this->silentServer();
        $url = $this->url($server);
        $apns = new ApnsProvider(Keys::ec(), 'KEYID12345', 'TEAMID1234', 'com.todi.app', hosts: ['production' => $url], timeout: 0.2);
        $slow = $apns->send(['provider' => 'apns', 'token' => 't'], ['title' => 'Hi']);
        $this->assertSame('TIMEOUT', $slow->error);
        $this->assertTrue($slow->retryable);

        $hms = new HmsProvider('1', 's', tokenUrl: "{$url}/token", apiBase: $url, timeout: 0.2);
        $auth = $hms->send(['provider' => 'hms', 'token' => 't'], []);
        $this->assertSame('AUTH_FAILED', $auth->error);
        $this->assertTrue($auth->retryable);

        fclose($server);
        $down = $apns->send(['provider' => 'apns', 'token' => 't'], ['title' => 'Hi']);
        $this->assertSame('NETWORK_ERROR', $down->error);
        $this->assertTrue($down->retryable);
    }

    public function testWaslaPassesItsTimeoutToTheBuiltInProvidersAndRetriesATimeout(): void
    {
        $server = $this->silentServer();
        $apns = new ApnsProvider(Keys::ec(), 'KEYID12345', 'TEAMID1234', 'com.todi.app', hosts: ['production' => $this->url($server)]);
        $wasla = new Wasla(apns: $apns, timeout: 0.1, retries: 1, retryDelay: 1);

        $started = microtime(true);
        $r = $wasla->send(['provider' => 'apns', 'token' => 't'], ['title' => 'x']);
        $elapsed = microtime(true) - $started;
        $this->assertSame('TIMEOUT', $r->error);
        $this->assertTrue($r->retryable);
        $this->assertGreaterThanOrEqual(0.19, $elapsed, 'two attempts of 0.1 s each');
        $this->assertLessThan(3.0, $elapsed, 'not the default 10 s');
        fclose($server);
    }
}
