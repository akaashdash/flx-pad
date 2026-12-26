import XCTest

/// End to end through tools/bridge.swift to whatever listens there, normally Mixxx.
/// Buttons light only when the other side says so, which proves the round trip.
final class BridgeTests: XCTestCase {
    func testPlayLightsUpFromTheOtherSide() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_REAL_BRIDGE"] != nil,
                          "needs tools/bridge.swift and Mixxx running")
        XCUIDevice.shared.orientation = .landscapeLeft
        let app = XCUIApplication()
        app.launch()
        let linked = NSPredicate(format: "label CONTAINS 'Simulator bridge'")
        wait(for: [expectation(for: linked, evaluatedWith: app.staticTexts["status"])], timeout: 20)

        let play = app.descendants(matching: .any)["d1.play"].firstMatch
        let wasLit = play.value as? String == "lit"
        play.tap()
        let toggled = NSPredicate(format: "value == %@", wasLit ? "off" : "lit")
        wait(for: [expectation(for: toggled, evaluatedWith: play)], timeout: 10)
        play.tap() // leave the deck as it was
    }
}
