import Foundation

/// What to store on your server for this device. The Wasla server SDKs (Node, PHP)
/// accept exactly this JSON shape.
public struct WaslaRegistration: Codable, Equatable, Sendable {
  /// Always "apns" on Apple platforms.
  public let provider: String
  public let token: String
  /// "sandbox" for development-signed builds, "production" for App Store / TestFlight / Developer ID.
  public let env: String

  public init(token: String, env: String) {
    self.provider = "apns"
    self.token = token
    self.env = env
  }

  public func toJSON() -> String {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
    return (try? String(data: encoder.encode(self), encoding: .utf8)) ?? "{}"
  }
}

/// A received push message, or one the user tapped.
public struct WaslaMessage: Equatable, Sendable {
  public let id: String?
  public let title: String?
  public let body: String?
  /// Your custom keys from the payload, as strings.
  public let data: [String: String]

  public init(id: String? = nil, title: String? = nil, body: String? = nil, data: [String: String] = [:]) {
    self.id = id
    self.title = title
    self.body = body
    self.data = data
  }

  /// Reads an APNs payload (`userInfo`).
  public init(userInfo: [AnyHashable: Any]) {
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
    self.init(id: data["gcm.message_id"] ?? data["apns-id"], title: title, body: body, data: data)
  }
}

public enum WaslaError: Error, LocalizedError, Equatable {
  case registrationFailed(String)
  case timeout

  public var errorDescription: String? {
    switch self {
    case .registrationFailed(let reason):
      return "APNs registration failed: \(reason)"
    case .timeout:
      return "APNs did not return a token in 30s. Check the Push Notifications capability, signing and network."
    }
  }
}

enum ApnsEnvironment {
  static func hexToken(_ deviceToken: Data) -> String {
    deviceToken.map { String(format: "%02x", $0) }.joined()
  }

  /// Development-signed builds get sandbox tokens; App Store, TestFlight and
  /// Developer ID builds use production.
  static func current(bundle: Bundle = .main) -> String {
    #if targetEnvironment(simulator)
      return "sandbox"
    #else
      #if os(macOS)
        let profile = bundle.bundleURL.appendingPathComponent("Contents/embedded.provisionprofile")
        let key = "com.apple.developer.aps-environment"
      #else
        let profile = bundle.bundleURL.appendingPathComponent("embedded.mobileprovision")
        let key = "aps-environment"
      #endif
      guard let raw = try? Data(contentsOf: profile) else { return "production" }
      return fromProfile(String(decoding: raw, as: UTF8.self), key: key)
    #endif
  }

  static func fromProfile(_ text: String, key: String) -> String {
    let pattern = "<key>\(NSRegularExpression.escapedPattern(for: key))</key>\\s*<string>development</string>"
    return text.range(of: pattern, options: .regularExpression) != nil ? "sandbox" : "production"
  }
}
