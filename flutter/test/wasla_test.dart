import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:wasla/src/messages.g.dart' as g;
import 'package:wasla/wasla.dart';
import 'package:wasla/wasla_pigeon.dart';
import 'package:wasla/wasla_platform_interface.dart';

class FakePlatform extends WaslaPlatform with MockPlatformInterfaceMixin {
  final tokens = StreamController<WaslaRegistration>.broadcast();
  final messages = StreamController<WaslaMessage>.broadcast();
  final opened = StreamController<WaslaMessage>.broadcast();
  bool? askedPermission;
  WaslaMessage? initial;

  @override
  Future<WaslaProvider> detectProvider() async => WaslaProvider.hms;

  @override
  Future<WaslaRegistration?> initialize({
    required bool requestPermission,
    required bool showInForeground,
  }) async {
    askedPermission = requestPermission;
    return const WaslaRegistration(provider: WaslaProvider.hms, token: 'hms-token');
  }

  @override
  Future<WaslaPermission> requestPermission() async => WaslaPermission.granted;

  @override
  Future<WaslaMessage?> takeInitialMessage() async {
    final m = initial;
    initial = null;
    return m;
  }

  @override
  Future<void> deleteToken() async {}

  @override
  Stream<WaslaRegistration> get onToken => tokens.stream;

  @override
  Stream<WaslaMessage> get onMessage => messages.stream;

  @override
  Stream<WaslaMessage> get onOpened => opened.stream;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('default platform is the Pigeon implementation', () {
    expect(WaslaPlatform.instance, isA<PigeonWasla>());
  });

  group('with a fake platform', () {
    late FakePlatform fake;
    setUp(() => WaslaPlatform.instance = fake = FakePlatform());

    test('init returns the registration and passes options', () async {
      final reg = await Wasla.init(requestPermission: false);
      expect(reg, const WaslaRegistration(provider: WaslaProvider.hms, token: 'hms-token'));
      expect(fake.askedPermission, isFalse);
    });

    test('getInitialMessage is consumed once', () async {
      fake.initial = const WaslaMessage(provider: WaslaProvider.fcm, id: '1');
      expect((await Wasla.getInitialMessage())?.id, '1');
      expect(await Wasla.getInitialMessage(), isNull);
    });

    test('streams forward platform events', () async {
      final got = Wasla.onMessage.first;
      fake.messages.add(const WaslaMessage(provider: WaslaProvider.apns, title: 'Hi'));
      expect((await got).title, 'Hi');
    });
  });

  test('registration JSON matches what the server SDK expects', () {
    expect(const WaslaRegistration(provider: WaslaProvider.apns, token: 'abc', env: 'sandbox').toJson(), {
      'provider': 'apns',
      'token': 'abc',
      'env': 'sandbox',
    });
    expect(const WaslaRegistration(provider: WaslaProvider.fcm, token: 'f').toJson(), {
      'provider': 'fcm',
      'token': 'f',
    });
  });

  test('Pigeon data maps to public models', () {
    final m = PigeonWasla.toMessage(
      g.MessageData(provider: g.PushProvider.hms, id: 'x', title: 'T', body: 'B', data: {'k': 'v'}),
    );
    expect(m.provider, WaslaProvider.hms);
    expect(m.data, {'k': 'v'});
    final r = PigeonWasla.toRegistration(
      g.RegistrationData(provider: g.PushProvider.apns, token: 't', env: 'production'),
    );
    expect(r.env, 'production');
  });

  test('native events reach the Dart streams', () async {
    final p = PigeonWasla();
    final opened = p.onOpened.first;
    p.receiver.onOpened(g.MessageData(provider: g.PushProvider.fcm, id: 'o', data: {}));
    expect((await opened).id, 'o');
  });
}
