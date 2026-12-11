/// The push channel this device uses.
enum WaslaProvider {
  /// Firebase Cloud Messaging (Android with Google Play services).
  fcm,

  /// Huawei HMS Push Kit (Huawei devices without Google services).
  hms,

  /// Apple Push Notification service (iPhone, iPad).
  apns,

  /// No push channel is available on this device.
  none,
}

enum WaslaPermission { granted, denied, notDetermined, provisional }

/// What your server needs to reach this device. Send [toJson] to your backend
/// and pass it unchanged to the Wasla server SDK.
class WaslaRegistration {
  const WaslaRegistration({required this.provider, required this.token, this.env});

  final WaslaProvider provider;
  final String token;

  /// APNs only: `sandbox` for development builds, `production` otherwise.
  final String? env;

  Map<String, Object?> toJson() => {'provider': provider.name, 'token': token, if (env != null) 'env': env};

  @override
  bool operator ==(Object other) =>
      other is WaslaRegistration && other.provider == provider && other.token == token && other.env == env;

  @override
  int get hashCode => Object.hash(provider, token, env);

  @override
  String toString() =>
      'WaslaRegistration(${provider.name}, ${token.length > 12 ? '${token.substring(0, 12)}…' : token})';
}

/// A push message, the same shape whichever provider delivered it.
class WaslaMessage {
  const WaslaMessage({required this.provider, this.id, this.title, this.body, this.data = const {}});

  final WaslaProvider provider;
  final String? id;
  final String? title;
  final String? body;
  final Map<String, String> data;

  @override
  String toString() => 'WaslaMessage(${provider.name}, id: $id, title: $title, data: $data)';
}
