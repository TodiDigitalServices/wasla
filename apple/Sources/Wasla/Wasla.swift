import Foundation
import UserNotifications

#if canImport(UIKit)
  import UIKit
#elseif canImport(AppKit)
  import AppKit
#endif

/// Wasla for native iOS and macOS apps: APNs with the same registration shape and
/// server API as Android (FCM / Huawei) and Flutter.
///
/// ```swift
/// // App delegate
/// func application(_ app: UIApplication, didFinishLaunchingWithOptions options: ...) -> Bool {
///   Wasla.shared.start(launchOptions: options)
///   return true
/// }
/// func application(_ app: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken token: Data) {
///   Wasla.shared.didRegister(deviceToken: token)
/// }
/// func application(_ app: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
///   Wasla.shared.didFailToRegister(error: error)
/// }
///
/// // Anywhere
/// let registration = try await Wasla.shared.register()   // send registration.toJSON() to your server
/// ```
@MainActor
public final class Wasla: NSObject {
  public static let shared = Wasla()

  /// The token changed after the first registration. Send it to your server.
  public var onToken: ((WaslaRegistration) -> Void)?
  /// A message arrived while the app was in the foreground, or a silent push arrived.
  public var onMessage: ((WaslaMessage) -> Void)?
  /// The user tapped a notification while the app was running.
  public var onOpened: ((WaslaMessage) -> Void)? {
    didSet { flushOpened() }
  }
  /// Show banners for messages that arrive while the app is in the foreground.
  public var showInForeground = true

  private var lastToken: String?
  private var tokenWaiters: [CheckedContinuation<String, Error>] = []
  private var initial: WaslaMessage?
  private var pendingOpened: [WaslaMessage] = []

  override private init() {
    super.init()
  }

  /// Call once at launch, before the first scene appears. Becomes the notification
  /// center delegate and picks up a notification that launched the app.
  public func start(launchOptions: [AnyHashable: Any]? = nil) {
    UNUserNotificationCenter.current().delegate = self
    #if canImport(UIKit)
      if let remote = launchOptions?[UIApplication.LaunchOptionsKey.remoteNotification] as? [AnyHashable: Any] {
        initial = WaslaMessage(userInfo: remote)
      }
    #endif
  }

  /// Asks the user to allow notifications. Returns true when allowed.
  @discardableResult
  public func requestPermission() async throws -> Bool {
    try await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .badge, .sound])
  }

  /// Registers with APNs and returns what to store on your server.
  public func register(requestPermission ask: Bool = true) async throws -> WaslaRegistration {
    if ask { _ = try await requestPermission() }
    let token = try await tokenFromApns()
    return WaslaRegistration(token: token, env: ApnsEnvironment.current())
  }

  /// The notification the user tapped to launch the app, once.
  public func takeInitialMessage() -> WaslaMessage? {
    defer { initial = nil }
    return initial
  }

  /// Stops this device receiving pushes, for example on sign-out.
  public func deleteToken() {
    #if canImport(UIKit)
      UIApplication.shared.unregisterForRemoteNotifications()
    #elseif canImport(AppKit)
      NSApplication.shared.unregisterForRemoteNotifications()
    #endif
    lastToken = nil
  }

  // MARK: - Forward these from your app delegate

  public func didRegister(deviceToken: Data) {
    let token = ApnsEnvironment.hexToken(deviceToken)
    let changed = lastToken != nil && lastToken != token
    lastToken = token
    finish(.success(token))
    if changed { onToken?(WaslaRegistration(token: token, env: ApnsEnvironment.current())) }
  }

  public func didFailToRegister(error: Error) {
    finish(.failure(WaslaError.registrationFailed(error.localizedDescription)))
  }

  /// Silent (content-available) pushes. Forward from
  /// `application(_:didReceiveRemoteNotification:fetchCompletionHandler:)`.
  public func didReceiveRemoteNotification(_ userInfo: [AnyHashable: Any]) {
    onMessage?(WaslaMessage(userInfo: userInfo))
  }

  // MARK: - Internals

  private func tokenFromApns() async throws -> String {
    if let token = lastToken { return token }
    return try await withCheckedThrowingContinuation { continuation in
      tokenWaiters.append(continuation)
      #if canImport(UIKit)
        UIApplication.shared.registerForRemoteNotifications()
      #elseif canImport(AppKit)
        NSApplication.shared.registerForRemoteNotifications()
      #endif
      DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in
        self?.finish(.failure(WaslaError.timeout))
      }
    }
  }

  private func finish(_ result: Result<String, Error>) {
    let waiters = tokenWaiters
    tokenWaiters.removeAll()
    waiters.forEach { $0.resume(with: result) }
  }

  fileprivate func handleTap(_ message: WaslaMessage) {
    if let onOpened {
      onOpened(message)
    } else if initial == nil {
      initial = message
    } else {
      pendingOpened.append(message)
    }
  }

  private func flushOpened() {
    guard let onOpened, !pendingOpened.isEmpty else { return }
    let queued = pendingOpened
    pendingOpened.removeAll()
    queued.forEach(onOpened)
  }
}

extension Wasla: UNUserNotificationCenterDelegate {
  nonisolated public func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    willPresent notification: UNNotification,
    withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
  ) {
    let userInfo = notification.request.content.userInfo
    let message = WaslaMessage(userInfo: userInfo)
    Task { @MainActor in
      self.onMessage?(message)
      if self.showInForeground {
        if #available(iOS 14.0, macOS 11.0, *) {
          completionHandler([.banner, .list, .sound, .badge])
        } else {
          completionHandler([.alert, .sound, .badge])
        }
      } else {
        completionHandler([])
      }
    }
  }

  nonisolated public func userNotificationCenter(
    _ center: UNUserNotificationCenter,
    didReceive response: UNNotificationResponse,
    withCompletionHandler completionHandler: @escaping () -> Void
  ) {
    let message = WaslaMessage(userInfo: response.notification.request.content.userInfo)
    Task { @MainActor in
      self.handleTap(message)
      completionHandler()
    }
  }
}
