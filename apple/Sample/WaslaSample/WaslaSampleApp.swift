import SwiftUI
import Wasla

#if canImport(UIKit)
  import UIKit

  final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
      _ application: UIApplication,
      didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
      Wasla.shared.start(launchOptions: launchOptions)
      return true
    }

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
      Wasla.shared.didRegister(deviceToken: deviceToken)
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
      Wasla.shared.didFailToRegister(error: error)
    }

    func application(
      _ application: UIApplication,
      didReceiveRemoteNotification userInfo: [AnyHashable: Any],
      fetchCompletionHandler completionHandler: @escaping (UIBackgroundFetchResult) -> Void
    ) {
      Wasla.shared.didReceiveRemoteNotification(userInfo)
      completionHandler(.newData)
    }
  }
#else
  import AppKit

  final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
      Wasla.shared.start()
    }

    func application(_ application: NSApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
      Wasla.shared.didRegister(deviceToken: deviceToken)
    }

    func application(_ application: NSApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
      Wasla.shared.didFailToRegister(error: error)
    }

    func application(_ application: NSApplication, didReceiveRemoteNotification userInfo: [String: Any]) {
      Wasla.shared.didReceiveRemoteNotification(userInfo)
    }
  }
#endif

@main
struct WaslaSampleApp: App {
  #if canImport(UIKit)
    @UIApplicationDelegateAdaptor(AppDelegate.self) var delegate
  #else
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
  #endif

  var body: some Scene {
    WindowGroup {
      ContentView()
    }
  }
}
