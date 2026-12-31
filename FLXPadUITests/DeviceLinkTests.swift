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

    /// From a finger landing on the iPad to Mixxx's answer arriving back on it: through the app,
    /// the cable, Mixxx and the mapping, and the same way back. One way is less than this.
    func testHowLongMixxxTakesToAnswerAPress() {
        app.terminate()
        app.launchEnvironment["FLXPAD_TOUCH_TIMING"] = "1"
        app.launch()
        let status = app.descendants(matching: .any)["status"]
        let linked = NSPredicate(format: "label CONTAINS 'Mixxx connected'")
        wait(for: [expectation(for: linked, evaluatedWith: status)], timeout: 20)
        let fader = app.descendants(matching: .any)["d1.volume"]  // nothing is heard
        fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.1))
            .press(forDuration: 0.05, thenDragTo: fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1.2)))
        let play = app.descendants(matching: .any)["d1.play"]
        for _ in 1...30 {
            play.tap()
            Thread.sleep(forTimeInterval: 0.35)
        }
        let text = status.label.components(separatedBy: "answers ").last ?? ""
        let answers = text.split(separator: " ").compactMap { Double($0) }.sorted()
        XCTAssertGreaterThanOrEqual(answers.count, 25, "an answer for nearly every press: \(status.label)")
        guard let worst = answers.last else { return }
        let median = answers[answers.count / 2]
        print(String(format: "ROUNDTRIP PLAY: %d answers, median %.1f ms, fastest %.1f ms, worst %.1f ms", answers.count, median,
                     answers[0], worst))
        XCTAssertLessThan(median, 60, "median time to Mixxx and back")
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

    /// The status line opens iPadOS's Bluetooth MIDI screen; its switch makes the iPad a Bluetooth
    /// MIDI device a computer can connect to. Leaves it on, for the link to be tried afterwards.
    func testTheStatusLineOpensBluetoothAndItsSwitchTurnsOn() throws {
        app.staticTexts["status"].tap()
        let toggle = app.switches.firstMatch
        if !toggle.waitForExistence(timeout: 5) {  // the first time iPadOS asks whether the app may use Bluetooth
            let alerts = XCUIApplication(bundleIdentifier: "com.apple.springboard").alerts
            if alerts.firstMatch.waitForExistence(timeout: 3) { alerts.buttons["Allow"].tap() }
        }
        XCTAssertTrue(toggle.waitForExistence(timeout: 10), "the Advertise MIDI Service switch")
        print("BLUETOOTH texts: \(app.staticTexts.allElementsBoundByIndex.map(\.label).filter { !$0.isEmpty }.prefix(12))")
        if toggle.value as? String != "1" { toggle.switches.firstMatch.exists ? toggle.switches.firstMatch.tap() : toggle.tap() }
        Thread.sleep(forTimeInterval: 2)
        XCTAssertEqual(toggle.value as? String, "1", "advertising")
        print("BLUETOOTH after: \(app.staticTexts.allElementsBoundByIndex.map(\.label).filter { !$0.isEmpty }.prefix(12))")
    }
}
