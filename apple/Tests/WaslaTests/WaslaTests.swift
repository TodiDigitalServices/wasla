import XCTest
@testable import Wasla

final class WaslaTests: XCTestCase {
  func testRegistrationJsonMatchesServerShape() {
    let json = WaslaRegistration(token: "ab12", env: "sandbox").toJSON()
    XCTAssertEqual(json, #"{"env":"sandbox","provider":"apns","token":"ab12"}"#)
  }

  func testHexToken() {
    XCTAssertEqual(ApnsEnvironment.hexToken(Data([0x00, 0xab, 0xff, 0x10])), "00abff10")
  }

  func testParsesAlertAndCustomData() {
    let message = WaslaMessage(userInfo: [
      "aps": ["alert": ["title": "طلبك وصل", "body": "Order #7"], "badge": 1],
      "orderId": 7,
      "screen": "order",
    ])
    XCTAssertEqual(message.title, "طلبك وصل")
    XCTAssertEqual(message.body, "Order #7")
    XCTAssertEqual(message.data, ["orderId": "7", "screen": "order"])
  }

  func testParsesStringAlert() {
    let message = WaslaMessage(userInfo: ["aps": ["alert": "hello"]])
    XCTAssertNil(message.title)
    XCTAssertEqual(message.body, "hello")
    XCTAssertEqual(message.data, [:])
  }

  func testEnvironmentFromProfile() {
    let dev = "<dict><key>aps-environment</key>\n\t<string>development</string></dict>"
    let prod = "<dict><key>aps-environment</key><string>production</string></dict>"
    XCTAssertEqual(ApnsEnvironment.fromProfile(dev, key: "aps-environment"), "sandbox")
    XCTAssertEqual(ApnsEnvironment.fromProfile(prod, key: "aps-environment"), "production")
    let mac = "<key>com.apple.developer.aps-environment</key><string>development</string>"
    XCTAssertEqual(ApnsEnvironment.fromProfile(mac, key: "com.apple.developer.aps-environment"), "sandbox")
  }
}
