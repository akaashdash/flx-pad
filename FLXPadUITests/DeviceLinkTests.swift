import XCTest

/// The real thing, end to end: a tap on a real iPad reaches Mixxx on the Mac over the cable, and
/// Mixxx's answer lights the button. Only runs when asked (see tools/link_ipad.py), with
/// Mixxx open, the iPad enabled in Audio MIDI Setup and a track on deck 1.
final class DeviceLinkTests: XCTestCase {
    private let app = XCUIApplication()

    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_DEVICE_LINK"] != nil, "needs Mixxx on the cable")
        continueAfterFailure = false
        app.launch()
    }

    private func lights(_ id: String, for seconds: TimeInterval) -> [String] {
        let element = app.descendants(matching: .any)[id]
        var seen: [String] = []
        let end = Date().addingTimeInterval(seconds)
        while Date() < end {
            seen.append(element.value as? String ?? "?")
            Thread.sleep(forTimeInterval: 0.1)
        }
        return seen
    }

    func testPlayOnTheIPadPlaysInMixxxAndMixxxLightsTheButton() {
        let status = app.descendants(matching: .any)["status"]
        XCTAssertTrue(status.waitForExistence(timeout: 10))
        let wired = NSPredicate(format: "label CONTAINS[c] 'connected' OR label CONTAINS[c] 'Mac' OR label CONTAINS[c] 'USB'")
        _ = XCTWaiter().wait(for: [expectation(for: wired, evaluatedWith: status)], timeout: 8)
        let play = app.descendants(matching: .any)["d1.play"]
        XCTAssertTrue(play.exists, "status: \(status.label)")
        // Whatever deck 1 is doing now, PLAY changes it and Mixxx says so through the light.
        let before = Set(lights("d1.play", for: 1.5))
        play.tap()
        Thread.sleep(forTimeInterval: 0.7)
        let during = Set(lights("d1.play", for: 1.5))
        play.tap()
        Thread.sleep(forTimeInterval: 0.7)
        let after = Set(lights("d1.play", for: 1.5))
        XCTAssertNotEqual(before, during, "PLAY changed nothing Mixxx reported. status: \(status.label)")
        XCTAssertEqual(before, after, "a second PLAY puts it back. status: \(status.label)")
        XCTAssertTrue(before.union(during).contains("lit"), "Mixxx lit the button at some point")
    }
}
