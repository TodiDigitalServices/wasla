import SwiftUI
import Wasla

struct ContentView: View {
  @State private var registration = "Getting token…"
  @State private var log: [String] = []

  var body: some View {
    List {
      Section("Registration (send this to your server)") {
        Text(registration)
          .font(.system(.footnote, design: .monospaced))
          .textSelection(.enabled)
      }
      Section("Events") {
        ForEach(Array(log.enumerated()), id: \.offset) { _, line in
          Text(line).font(.footnote)
        }
      }
    }
    .navigationTitle("Wasla · واصلة")
    .task { await setUp() }
  }

  private func setUp() async {
    let wasla = Wasla.shared
    wasla.onMessage = { log.append("message: \($0.title ?? "") \($0.data)") }
    wasla.onOpened = { log.append("opened: \($0.data)") }
    wasla.onToken = { registration = $0.toJSON() }
    if let first = wasla.takeInitialMessage() {
      log.append("launched from: \(first.data)")
    }
    do {
      let result = try await wasla.register()
      registration = result.toJSON()
      print("[WaslaSample] registration: \(registration)")
    } catch {
      registration = "error: \(error.localizedDescription)"
      print("[WaslaSample] \(registration)")
    }
  }
}
