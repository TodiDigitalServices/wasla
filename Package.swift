// swift-tools-version: 5.9
// Wasla for native Apple apps (iOS and macOS). The Flutter plugin lives in flutter/.
import PackageDescription

let package = Package(
  name: "Wasla",
  platforms: [.iOS(.v13), .macOS(.v10_15)],
  products: [
    .library(name: "Wasla", targets: ["Wasla"])
  ],
  targets: [
    .target(name: "Wasla", path: "apple/Sources/Wasla"),
    .testTarget(name: "WaslaTests", dependencies: ["Wasla"], path: "apple/Tests/WaslaTests"),
  ]
)
