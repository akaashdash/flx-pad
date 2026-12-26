import XCTest

/// End to end through tools/bridge.swift to Mixxx, with a track loaded on deck 1.
/// Buttons light only when Mixxx says so, which proves the round trip.
/// The channel fader is pulled down first, so nothing is heard.
final class BridgeTests: XCTestCase {
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_REAL_BRIDGE"] != nil,
                          "needs tools/bridge.swift and Mixxx running")
        continueAfterFailure = true
        XCUIDevice.shared.orientation = .landscapeLeft
        app = XCUIApplication()
        app.launch()
        let linked = NSPredicate(format: "label CONTAINS 'Simulator bridge'")
        wait(for: [expectation(for: linked, evaluatedWith: app.staticTexts["status"])], timeout: 20)
        Thread.sleep(forTimeInterval: 1) // let Mixxx's position query be answered before moving faders
        let fader = control("d1.volume")
        fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.1))
            .press(forDuration: 0.05, thenDragTo: fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1.2)))
    }

    private func control(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)[id].firstMatch
    }

    private func isLit(_ id: String) -> Bool { control(id).value as? String == "lit" }

    private func expect(_ id: String, lit: Bool, _ step: String, line: UInt = #line) {
        let predicate = NSPredicate(format: "value == %@", lit ? "lit" : "off")
        let expectation = XCTNSPredicateExpectation(predicate: predicate, object: control(id))
        let result = XCTWaiter().wait(for: [expectation], timeout: 5)
        XCTAssertEqual(result, .completed, "\(id) should be \(lit ? "lit" : "off") \(step)", line: line)
    }

    /// Taps a toggle twice: it must change, then change back.
    private func assertToggles(_ id: String, line: UInt = #line) {
        let before = isLit(id)
        control(id).tap()
        expect(id, lit: !before, "after one tap", line: line)
        control(id).tap()
        expect(id, lit: before, "after two taps", line: line)
    }

    func testPlay() { assertToggles("d1.play") }

    func testHeadphoneCue() { assertToggles("d1.headphones") }

    func testBeatLoopPad() {
        control("d1.mode.beatLoop").tap()
        assertToggles("d1.pad3")
        control("d1.mode.hotCue").tap()
    }

    /// Sets a hot cue on the last free pad, then clears it with SHIFT.
    func testHotCueSetAndClear() throws {
        control("d1.mode.hotCue").tap()
        Thread.sleep(forTimeInterval: 0.5)
        let pad = try XCTUnwrap((1...8).reversed().map { "d1.pad\($0)" }.first { !isLit($0) }, "no free pad")
        control(pad).tap()
        expect(pad, lit: true, "once set")
        control("d1.shift").tap()
        control(pad).tap()
        control("d1.shift").tap()
        expect(pad, lit: false, "once cleared")
    }
}
