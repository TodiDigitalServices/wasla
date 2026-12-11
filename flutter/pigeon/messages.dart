import 'package:pigeon/pigeon.dart';

// The interface between Dart and the native (Kotlin / Swift) code.
// After editing, regenerate with:
//   dart run pigeon --input pigeon/messages.dart

@ConfigurePigeon(
  PigeonOptions(
    dartPackageName: 'wasla',
    dartOut: 'lib/src/messages.g.dart',
    kotlinOut: 'android/src/main/kotlin/com/todi/wasla/Messages.g.kt',
    kotlinOptions: KotlinOptions(package: 'com.todi.wasla'),
    swiftOut: [
      'ios/wasla/Sources/wasla/Messages.g.swift',
      'macos/wasla/Sources/wasla/Messages.g.swift',
    ],
  ),
)
/// The push channel used on this device.
enum PushProvider { fcm, hms, apns, none }

enum PermissionState { granted, denied, notDetermined, provisional }

class RegistrationData {
  RegistrationData({required this.provider, required this.token, this.env});
  PushProvider provider;
  String token;

  /// APNs only: "sandbox" or "production".
  String? env;
}

class MessageData {
  MessageData({required this.provider, required this.data});
  PushProvider provider;
  String? id;
  String? title;
  String? body;
  Map<String, String> data;
}

class InitOptions {
  InitOptions({required this.requestPermission, required this.showInForeground});
  bool requestPermission;

  /// iOS: show the banner while the app is open. Android always hands
  /// foreground messages to Dart and lets the app decide.
  bool showInForeground;
}

/// Calls from Dart to native.
@HostApi()
abstract class WaslaHostApi {
  /// Picks the provider for this device without registering.
  PushProvider detectProvider();

  /// Asks for permission (if requested), registers with the provider and
  /// returns the token. Returns null when no provider is available.
  @async
  RegistrationData? initialize(InitOptions options);

  @async
  PermissionState requestPermission();

  /// The notification the user tapped to launch the app, if any. Consumed once.
  MessageData? takeInitialMessage();

  @async
  void deleteToken();
}

/// Calls from native to Dart.
@FlutterApi()
abstract class WaslaFlutterApi {
  void onToken(RegistrationData registration);
  void onMessage(MessageData message);
  void onOpened(MessageData message);
}
