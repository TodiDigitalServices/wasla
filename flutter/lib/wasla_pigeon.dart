import 'dart:async';

import 'package:flutter/foundation.dart';

import 'src/messages.g.dart' as g;
import 'src/models.dart';
import 'wasla_platform_interface.dart';

/// The default [WaslaPlatform], talking to the Kotlin and Swift code through Pigeon.
class PigeonWasla extends WaslaPlatform {
  PigeonWasla({@visibleForTesting g.WaslaHostApi? api}) : _host = api ?? g.WaslaHostApi() {
    receiver = _Receiver(this);
    g.WaslaFlutterApi.setUp(receiver);
  }

  /// Handles calls from native code.
  @visibleForTesting
  late final g.WaslaFlutterApi receiver;

  final g.WaslaHostApi _host;
  final _tokens = StreamController<WaslaRegistration>.broadcast();
  final _messages = StreamController<WaslaMessage>.broadcast();
  final _opened = StreamController<WaslaMessage>.broadcast();

  @override
  Future<WaslaProvider> detectProvider() async => toProvider(await _host.detectProvider());

  @override
  Future<WaslaRegistration?> initialize({
    required bool requestPermission,
    required bool showInForeground,
  }) async {
    final reg = await _host.initialize(
      g.InitOptions(requestPermission: requestPermission, showInForeground: showInForeground),
    );
    return reg == null ? null : toRegistration(reg);
  }

  @override
  Future<WaslaPermission> requestPermission() async =>
      WaslaPermission.values.byName((await _host.requestPermission()).name);

  @override
  Future<WaslaMessage?> takeInitialMessage() async {
    final m = await _host.takeInitialMessage();
    return m == null ? null : toMessage(m);
  }

  @override
  Future<void> deleteToken() => _host.deleteToken();

  @override
  Stream<WaslaRegistration> get onToken => _tokens.stream;

  @override
  Stream<WaslaMessage> get onMessage => _messages.stream;

  @override
  Stream<WaslaMessage> get onOpened => _opened.stream;

  @visibleForTesting
  static WaslaProvider toProvider(g.PushProvider p) => WaslaProvider.values.byName(p.name);

  @visibleForTesting
  static WaslaRegistration toRegistration(g.RegistrationData r) =>
      WaslaRegistration(provider: toProvider(r.provider), token: r.token, env: r.env);

  @visibleForTesting
  static WaslaMessage toMessage(g.MessageData m) => WaslaMessage(
    provider: toProvider(m.provider),
    id: m.id,
    title: m.title,
    body: m.body,
    data: Map<String, String>.from(m.data),
  );
}

class _Receiver implements g.WaslaFlutterApi {
  _Receiver(this._p);
  final PigeonWasla _p;

  @override
  void onToken(g.RegistrationData registration) => _p._tokens.add(PigeonWasla.toRegistration(registration));

  @override
  void onMessage(g.MessageData message) => _p._messages.add(PigeonWasla.toMessage(message));

  @override
  void onOpened(g.MessageData message) => _p._opened.add(PigeonWasla.toMessage(message));
}
