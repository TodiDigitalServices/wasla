/// One API for push notifications on every device: FCM, Huawei HMS Push Kit and APNs.
library;

import 'src/models.dart';
import 'wasla_platform_interface.dart';

export 'src/models.dart';

/// Push notifications that work on Google, Huawei and Apple devices with one API.
///
/// ```dart
/// final reg = await Wasla.init();
/// if (reg != null) await api.saveDevice(reg.toJson());
/// Wasla.onTokenRefresh.listen((reg) => api.saveDevice(reg.toJson()));
/// Wasla.onMessage.listen((msg) => print(msg.title));
/// Wasla.onOpened.listen((msg) => router.open(msg.data['screen']));
/// ```
abstract final class Wasla {
  static WaslaPlatform get _platform => WaslaPlatform.instance;

  /// Picks the provider for this device, asks for notification permission
  /// (when [requestPermission] is true) and returns the registration to store
  /// on your server. Returns null when the device has no push channel.
  ///
  /// [showInForeground]: on iOS, show the system banner while the app is open.
  static Future<WaslaRegistration?> init({bool requestPermission = true, bool showInForeground = true}) =>
      _platform.initialize(requestPermission: requestPermission, showInForeground: showInForeground);

  /// Which provider this device would use, without registering.
  static Future<WaslaProvider> detectProvider() => _platform.detectProvider();

  static Future<WaslaPermission> requestPermission() => _platform.requestPermission();

  /// The notification the user tapped to open the app from a cold start.
  /// Returns it once; later calls return null.
  static Future<WaslaMessage?> getInitialMessage() => _platform.takeInitialMessage();

  /// Unregisters this device (for example on logout).
  static Future<void> deleteToken() => _platform.deleteToken();

  /// Fires when the provider issues a new token. Save it on your server.
  static Stream<WaslaRegistration> get onTokenRefresh => _platform.onToken;

  /// Messages that arrive while the app is running.
  static Stream<WaslaMessage> get onMessage => _platform.onMessage;

  /// Fires when the user taps a notification while the app is running or in the background.
  static Stream<WaslaMessage> get onOpened => _platform.onOpened;
}
