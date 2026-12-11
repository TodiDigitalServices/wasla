import 'package:plugin_platform_interface/plugin_platform_interface.dart';

import 'src/models.dart';
import 'wasla_pigeon.dart';

/// The contract each platform implementation fulfils. App code uses [Wasla] instead.
abstract class WaslaPlatform extends PlatformInterface {
  WaslaPlatform() : super(token: _token);

  static final Object _token = Object();

  static WaslaPlatform _instance = PigeonWasla();

  static WaslaPlatform get instance => _instance;

  static set instance(WaslaPlatform instance) {
    PlatformInterface.verifyToken(instance, _token);
    _instance = instance;
  }

  Future<WaslaProvider> detectProvider();

  Future<WaslaRegistration?> initialize({required bool requestPermission, required bool showInForeground});

  Future<WaslaPermission> requestPermission();

  Future<WaslaMessage?> takeInitialMessage();

  Future<void> deleteToken();

  Stream<WaslaRegistration> get onToken;

  Stream<WaslaMessage> get onMessage;

  Stream<WaslaMessage> get onOpened;
}
