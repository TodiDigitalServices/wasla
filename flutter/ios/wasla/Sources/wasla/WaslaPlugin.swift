import Flutter
import UIKit
import UserNotifications

public class WaslaPlugin: NSObject, FlutterPlugin, WaslaHostApi, UNUserNotificationCenterDelegate {
  private var flutterApi: WaslaFlutterApi?
  private var dartReady = false
  private var pending: [(WaslaFlutterApi) -> Void] = []

  private var tokenWaiters: [CheckedContinuation<String, Error>] = []
  private var lastToken: String?
  private var showInForeground = true
  private var initialMessage: MessageData?
  private var initialTaken = false

  public static func register(with registrar: FlutterPluginRegistrar) {
    let instance = WaslaPlugin()
    instance.flutterApi = WaslaFlutterApi(binaryMessenger: registrar.messenger())
    WaslaHostApiSetup.setUp(binaryMessenger: registrar.messenger(), api: instance)
    registrar.addApplicationDelegate(instance)
    UNUserNotificationCenter.current().delegate = instance
  }

  // MARK: - Events to Dart

  private func markDartReady() {
    guard !dartReady else { return }
    dartReady = true
    let queued = pending
    pending.removeAll()
    if let api = flutterApi { queued.forEach { $0(api) } }
  }

  private func emit(_ event: @escaping (WaslaFlutterApi) -> Void) {
    DispatchQueue.main.async {
      if self.dartReady, let api = self.flutterApi {
        event(api)
      } else if self.pending.count < 50 {
        self.pending.append(event)
      }
    }
  }

  private func emitMessage(_ message: MessageData) {
    emit { api in Task { @MainActor in try? await api.onMessage(message: message) } }
  }

  private func emitOpened(_ message: MessageData) {
    emit { api in Task { @MainActor in try? await api.onOpened(message: message) } }
  }

  // MARK: - WaslaHostApi

  func detectProvider() throws -> PushProvider {
    markDartReady()
    return .apns
  }

  func initialize(options: InitOptions) async throws -> RegistrationData? {
    markDartReady()
    showInForeground = options.showInForeground
    if options.requestPermission {
      _ = try await requestPermission()
    }
    let token = try await registerForToken()
    return RegistrationData(provider: .apns, token: token, env: WaslaPlugin.apnsEnvironment())
  }

  func requestPermission() async throws -> PermissionState {
    let center = UNUserNotificationCenter.current()
    _ = try await center.requestAuthorization(options: [.alert, .badge, .sound])
    let settings = await center.notificationSettings()
    switch settings.authorizationStatus {
    case .authorized, .ephemeral: return .granted
    case .provisional: return .provisional
    case .denied: return .denied
    default: return .notDetermined
    }
  }

  func takeInitialMessage() throws -> MessageData? {
    markDartReady()
    initialTaken = true
    defer { initialMessage = nil }
    return initialMessage
  }

  func deleteToken() async throws {
    await MainActor.run { UIApplication.shared.unregisterForRemoteNotifications() }
    lastToken = nil
  }

  @MainActor
  private func registerForToken() async throws -> String {
    if let token = lastToken { return token }
    return try await withCheckedThrowingContinuation { continuation in
      tokenWaiters.append(continuation)
      UIApplication.shared.registerForRemoteNotifications()
      DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in
        self?.finishTokenWaiters(.failure(PigeonError(
          code: "apns-timeout",
          message: "APNs did not return a token in 30s. Check the Push Notifications capability and network.",
          details: nil)))
      }
    }
  }

  private func finishTokenWaiters(_ result: Result<String, Error>) {
    let waiters = tokenWaiters
    tokenWaiters.removeAll()
    waiters.forEach { $0.resume(with: result) }
  }

  // MARK: - UIApplicationDelegate (forwarded by Flutter)

  public func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [AnyHashable: Any] = [:]
  ) -> Bool {
    if let remote = launchOptions[UIApplication.LaunchOptionsKey.remoteNotification] as? [AnyHashable: Any] {
      initialMessage = WaslaPlugin.parse(remote)
    }
    return true
  }

  public func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
    let token = deviceToken.map { String(format: "%02x", $0) }.joined()
    let changed = lastToken != nil && lastToken != token
    lastToken = token
    finishTokenWaiters(.success(token))
    if changed {
      let registration = RegistrationData(provider: .apns, token: token, env: WaslaPlugin.apnsEnvironment())
      emit { api in Task { @MainActor in try? await api.onToken(registration: registration) } }
    }
  }

  public func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
    finishTokenWaiters(.failure(PigeonError(code: "apns-register-failed", message: error.localizedDescription, details: nil)))
  }

  /// Silent (content-available) pushes while the app is running or in the background.
  public func application(
    _ application: UIApplication,
    didReceiveRemoteNotification userInfo: [AnyHashable: Any],
    fetchCompletionHandler completionHandler: @escaping (UIBackgroundFetchResult) -> Void
  ) -> Bool {
    emitMessage(WaslaPlugin.parse(userInfo))
    completionHandler(.newData)
    return true
  }

  // MARK: - UNUserNotificationCenterDelegate

  public func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    willPresent notification: UNNotification,
    withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
  ) {
    emitMessage(WaslaPlugin.parse(notification.request.content.userInfo))
    completionHandler(showInForeground ? [.banner, .list, .sound, .badge] : [])
  }

  public func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    didReceive response: UNNotificationResponse,
    withCompletionHandler completionHandler: @escaping () -> Void
  ) {
    let message = WaslaPlugin.parse(response.notification.request.content.userInfo)
    if !initialTaken && initialMessage == nil {
      // Cold start: Dart has not asked yet, keep it for getInitialMessage().
      initialMessage = message
    } else {
      emitOpened(message)
    }
    completionHandler()
  }

  // MARK: - Helpers

  static func parse(_ userInfo: [AnyHashable: Any]) -> MessageData {
    var title: String?
    var body: String?
    if let aps = userInfo["aps"] as? [String: Any] {
      if let alert = aps["alert"] as? [String: Any] {
        title = alert["title"] as? String
        body = alert["body"] as? String
      } else if let alert = aps["alert"] as? String {
        body = alert
      }
    }
    var data: [String: String] = [:]
    for (key, value) in userInfo {
      guard let key = key as? String, key != "aps" else { continue }
      data[key] = value as? String ?? "\(value)"
    }
    let id = data["gcm.message_id"]
    return MessageData(provider: .apns, id: id, title: title, body: body, data: data)
  }

  /// Development builds get sandbox tokens. App Store and TestFlight builds have no
  /// embedded provisioning profile and use production.
  static func apnsEnvironment() -> String {
    #if targetEnvironment(simulator)
      return "sandbox"
    #else
      guard
        let url = Bundle.main.url(forResource: "embedded", withExtension: "mobileprovision"),
        let raw = try? Data(contentsOf: url),
        let text = String(data: raw, encoding: .isoLatin1)
      else { return "production" }
      let pattern = "<key>aps-environment</key>\\s*<string>development</string>"
      return text.range(of: pattern, options: .regularExpression) != nil ? "sandbox" : "production"
    #endif
  }
}
