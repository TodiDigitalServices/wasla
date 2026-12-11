import AppKit
import FlutterMacOS
import ObjectiveC
import UserNotifications

/// macOS: APNs, same service and server API as iOS.
public class WaslaPlugin: NSObject, FlutterPlugin, WaslaHostApi, UNUserNotificationCenterDelegate {
  static weak var shared: WaslaPlugin?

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
    shared = instance
    instance.flutterApi = WaslaFlutterApi(binaryMessenger: registrar.messenger)
    WaslaHostApiSetup.setUp(binaryMessenger: registrar.messenger, api: instance)
    UNUserNotificationCenter.current().delegate = instance
    installAppDelegateHooks()
  }

  // MARK: - App delegate hooks

  /// Flutter on macOS does not forward the APNs callbacks to plugins, so add them
  /// to the app delegate's class when it does not implement them. Apps that do
  /// implement them can call `WaslaPlugin.didRegister(deviceToken:)` and
  /// `WaslaPlugin.didFailToRegister(error:)` themselves.
  private static func installAppDelegateHooks() {
    guard let delegate = NSApplication.shared.delegate, let cls = object_getClass(delegate) else { return }

    let registerSel = #selector(NSApplicationDelegate.application(_:didRegisterForRemoteNotificationsWithDeviceToken:))
    let registerBlock: @convention(block) (AnyObject, NSApplication, Data) -> Void = { _, _, token in
      WaslaPlugin.didRegister(deviceToken: token)
    }
    class_addMethod(cls, registerSel, imp_implementationWithBlock(registerBlock), "v@:@@")

    let failSel = #selector(NSApplicationDelegate.application(_:didFailToRegisterForRemoteNotificationsWithError:))
    let failBlock: @convention(block) (AnyObject, NSApplication, Error) -> Void = { _, _, error in
      WaslaPlugin.didFailToRegister(error: error)
    }
    class_addMethod(cls, failSel, imp_implementationWithBlock(failBlock), "v@:@@")

    let receiveSel = #selector(NSApplicationDelegate.application(_:didReceiveRemoteNotification:))
    let receiveBlock: @convention(block) (AnyObject, NSApplication, [String: Any]) -> Void = { _, _, userInfo in
      WaslaPlugin.didReceiveRemoteNotification(userInfo)
    }
    class_addMethod(cls, receiveSel, imp_implementationWithBlock(receiveBlock), "v@:@@")
  }

  public static func didRegister(deviceToken: Data) {
    shared?.handleToken(deviceToken)
  }

  public static func didFailToRegister(error: Error) {
    shared?.finishTokenWaiters(.failure(PigeonError(
      code: "apns-register-failed", message: error.localizedDescription, details: nil)))
  }

  public static func didReceiveRemoteNotification(_ userInfo: [String: Any]) {
    guard let plugin = shared else { return }
    plugin.emitMessage(WaslaPlugin.parse(userInfo))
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
    case .authorized: return .granted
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
    await MainActor.run { NSApplication.shared.unregisterForRemoteNotifications() }
    lastToken = nil
  }

  @MainActor
  private func registerForToken() async throws -> String {
    if let token = lastToken { return token }
    return try await withCheckedThrowingContinuation { continuation in
      tokenWaiters.append(continuation)
      NSApplication.shared.registerForRemoteNotifications()
      DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in
        self?.finishTokenWaiters(.failure(PigeonError(
          code: "apns-timeout",
          message: "APNs did not return a token in 30s. Check the Push Notifications capability, signing and network.",
          details: nil)))
      }
    }
  }

  private func handleToken(_ deviceToken: Data) {
    let token = deviceToken.map { String(format: "%02x", $0) }.joined()
    let changed = lastToken != nil && lastToken != token
    lastToken = token
    finishTokenWaiters(.success(token))
    if changed {
      let registration = RegistrationData(provider: .apns, token: token, env: WaslaPlugin.apnsEnvironment())
      emit { api in Task { @MainActor in try? await api.onToken(registration: registration) } }
    }
  }

  private func finishTokenWaiters(_ result: Result<String, Error>) {
    let waiters = tokenWaiters
    tokenWaiters.removeAll()
    waiters.forEach { $0.resume(with: result) }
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
    return MessageData(provider: .apns, id: data["gcm.message_id"], title: title, body: body, data: data)
  }

  /// Development-signed builds get sandbox tokens; Developer ID and App Store builds use production.
  static func apnsEnvironment() -> String {
    guard
      let url = Bundle.main.url(forResource: "embedded", withExtension: "provisionprofile"),
      let raw = try? Data(contentsOf: url),
      let text = String(data: raw, encoding: .isoLatin1)
    else { return "production" }
    let pattern = "<key>com.apple.developer.aps-environment</key>\\s*<string>development</string>"
    return text.range(of: pattern, options: .regularExpression) != nil ? "sandbox" : "production"
  }
}
