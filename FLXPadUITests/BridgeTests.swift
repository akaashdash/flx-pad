import XCTest

/// End to end through tools/bridge.swift to Mixxx, with a track loaded on deck 1.
/// Buttons light only when Mixxx says so, which proves the round trip.
/// The channel fader is pulled down first, so nothing is heard.
/// FLXPAD_REAL_BRIDGE names the mapping Mixxx is running: "rekordbox", "extended", or anything else
/// for the built-in one.
final class BridgeTests: XCTestCase {
    private var app: XCUIApplication!
    private var profile = "builtIn"

    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_REAL_BRIDGE"] != nil,
                          "needs tools/bridge.swift and Mixxx running")
        continueAfterFailure = true
        let mapping = ProcessInfo.processInfo.environment["FLXPAD_REAL_BRIDGE"] ?? ""
        profile = ["rekordbox", "extended"].contains(mapping) ? mapping : "builtIn"
        XCUIDevice.shared.orientation = .landscapeLeft
        app = XCUIApplication()
        app.launchArguments = ["-profile", profile]
        app.launchEnvironment["FLXPAD_LATCH_SHIFT"] = "1" // these tests tap SHIFT on and off; an iPad holds it
        app.launch()
        // "Mixxx connected" needs Mixxx's answer, through the bridge in the simulator or the cable on an iPad.
        let linked = NSPredicate(format: "label CONTAINS 'Mixxx connected'")
        wait(for: [expectation(for: linked, evaluatedWith: app.staticTexts["status"])], timeout: 20)
        Thread.sleep(forTimeInterval: 1) // let Mixxx's position query be answered before moving faders
        let fader = control("d1.volume")
        fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.1))
            .press(forDuration: 0.05, thenDragTo: fader.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1.2)))
        // A track left at its end ignores play and loops, so go back to the start (SHIFT + CUE).
        control("d1.shift").tap()
        control("d1.cue").tap()
        control("d1.shift").tap()
        Thread.sleep(forTimeInterval: 0.5)
    }

    /// Leaves deck 1 stopped and SHIFT released, even after a failed test.
    override func tearDown() {
        guard let app, app.state == .runningForeground else { return }
        if isLit("d1.shift") { control("d1.shift").tap() }
        if isLit("d1.play") { control("d1.play").tap() }
    }

    /// Through BEAT JUMP, because on ElHanko's mappings HOT CUE pressed again changes the cue bank,
    /// and Mixxx remembers the mode from one app launch to the next.
    private func selectHotCue() {
        control("d1.mode.beatJump").tap()
        control("d1.mode.hotCue").tap()
    }

    private func control(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)[id].firstMatch
    }

    private func isLit(_ id: String) -> Bool { control(id).value as? String == "lit" }

    /// Polls, because XCTest's predicate expectations hang here when the condition never comes true.
    private func expect(_ id: String, lit: Bool, _ step: String, line: UInt = #line) {
        let deadline = Date().addingTimeInterval(5)
        while isLit(id) != lit, Date() < deadline { Thread.sleep(forTimeInterval: 0.2) }
        XCTAssertEqual(isLit(id), lit, "\(id) \(step)", line: line)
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

    /// Holding BEAT SYNC locks sync on; a short press releases it.
    func testSyncLock() {
        if isLit("d1.sync") { control("d1.sync").tap() }
        expect("d1.sync", lit: false, "at the start")
        control("d1.sync").press(forDuration: 1.6)
        expect("d1.sync", lit: true, "after holding")
        control("d1.sync").tap()
        expect("d1.sync", lit: false, "after a short press")
    }

    /// True if the light goes both on and off within a few seconds.
    private func blinks(_ id: String) -> Bool {
        var seen: Set<Bool> = []
        for _ in 1...15 where seen.count < 2 {
            seen.insert(isLit(id))
            Thread.sleep(forTimeInterval: 0.15)
        }
        return seen.count == 2
    }

    /// The one-beat loop pad. Mixxx's mapping lights the pad while it loops; ElHanko's lights all eight
    /// pads in this mode and blinks IN while the loop runs (4 BEAT/EXIT has no light on the board).
    func testBeatLoopPad() {
        control("d1.shift").tap() // BEAT LOOP is SHIFT + BEAT JUMP
        control("d1.mode.beatJump").tap()
        control("d1.shift").tap()
        if profile == "builtIn" {
            assertToggles("d1.pad3")
        } else {
            for pad in 1...8 { expect("d1.pad\(pad)", lit: true, "in BEAT LOOP mode") }
            XCTAssertFalse(blinks("d1.loopIn"), "steady before the loop")
            control("d1.pad3").tap()
            XCTAssertTrue(blinks("d1.loopIn"), "blinks while looping")
            control("d1.pad3").tap()
            expect("d1.loopIn", lit: true, "after the loop")
            XCTAssertFalse(blinks("d1.loopIn"), "steady after the loop")
        }
        control("d1.mode.hotCue").tap()
    }

    /// rekordbox's BEAT SYNC: a short press switches sync on, the next one off.
    func testSyncToggle() throws {
        try XCTSkipUnless(profile == "rekordbox", "the other mappings sync once on a short press")
        assertToggles("d1.sync")
    }

    /// SMART CFX switches both filters. They start on, but Mixxx only reports changes to a newly
    /// launched app, so it is pressed until the light shows, and left on.
    func testSmartCFX() throws {
        try XCTSkipUnless(profile != "builtIn", "Mixxx's own mapping has no Smart CFX")
        control("smartCFX").tap()
        Thread.sleep(forTimeInterval: 1)
        if !isLit("smartCFX") { control("smartCFX").tap() }
        expect("smartCFX", lit: true, "once on")
        control("smartCFX").tap()
        expect("smartCFX", lit: false, "once off")
        control("smartCFX").tap()
        expect("smartCFX", lit: true, "on again")
    }

    /// Sets a hot cue on the last free pad, then clears it with SHIFT.
    func testHotCueSetAndClear() throws {
        selectHotCue()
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
