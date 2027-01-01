import XCTest

/// The mapping profiles, and the link with Mixxx: its position query, keep-alive and meters.
final class LinkTests: AppTestCase {
    override var endsQuiet: Bool { false } // the app may still be answering a query

    /// The profile changes dimming and labels, never the messages.
    func testSwitchingProfileChangesTheLooksButNotTheMessages() {
        // Without the launch argument, which would win over what the picker stores.
        app.terminate()
        app.launchArguments = []
        launch()
        let ids = ["smartCFX", "d1.mode.padFX1", "d2.mode.padFX1", "d1.mode.hotCue", "d2.mode.hotCue",
                   "masterLevel", "headLevel"]
        var looks: [String: [String: Data]] = [:]
        for title in ["Built-in", "Extended", "rekordbox", "Built-in"] {
            app.segmentedControls["profile"].buttons[title].tap()
            Thread.sleep(forTimeInterval: 0.8)
            _ = bridge.drain()
            let now = Dictionary(uniqueKeysWithValues: ids.map { ($0, picture($0)) })
            if let before = looks[title] { XCTAssertEqual(now, before, "\(title) again") }
            looks[title] = now
            assertTap("d1.mode.hotCue", "90", "1B")
            assertTap("d1.pad1", "97", "00")
            assertTap("smartCFX", "96", "00")
            assertTap("d2.mode.padFX1", "91", "1E")
            assertTap("d2.mode.hotCue", "91", "1B") // the same lights for the next pictures
        }
        guard let builtIn = looks["Built-in"], let extended = looks["Extended"], let rekordbox = looks["rekordbox"]
        else { return XCTFail("missing pictures") }
        // Dimmed in Built-in only.
        for id in ["smartCFX", "d1.mode.padFX1"] {
            XCTAssertNotEqual(builtIn[id], extended[id], id)
            XCTAssertEqual(extended[id], rekordbox[id], id)
        }
        // Dimmed except in rekordbox; the Keyboard mode is only called that in rekordbox.
        for id in ["masterLevel", "headLevel", "d1.mode.hotCue"] {
            XCTAssertEqual(builtIn[id], extended[id], id)
            XCTAssertNotEqual(builtIn[id], rekordbox[id], id)
        }
    }

    private let positionQuery: [UInt32] = [0x3016_0040, 0x0500_0004, 0x3034_0500, 0x5002_0000]

    func testAnswersRepeatedQueryOnceUntilItPauses() {
        for _ in 1...10 {
            bridge.send(words: positionQuery)
            Thread.sleep(forTimeInterval: 0.2)
        }
        XCTAssertEqual(bridge.drain().filter { $0.hasPrefix("B0 00 ") }.count, 1, "one reply to a keep-alive")
        Thread.sleep(forTimeInterval: 2.5)
        bridge.send(words: positionQuery)
        XCTAssertEqual(bridge.drain().filter { $0.hasPrefix("B0 00 ") }.count, 1, "replies again after a pause")
    }

    /// Every knob and fader reports where it is, and so does the FX CH SELECT switch (the app's
    /// choice: the documents do not say what the board answers). Nothing else is sent.
    func testAnswersMixxxPositionQueryWithEveryKnobAndFader() {
        bridge.send(words: positionQuery)
        var expected: [String] = []
        func add(_ status: String, _ cc: UInt8, _ value: Int) {
            expected.append(String(format: "%@ %02X %02X", status, cc, value >> 7))
            expected.append(String(format: "%@ %02X %02X", status, cc + 0x20, value & 0x7F))
        }
        for status in ["B0", "B1"] {
            add(status, 0x00, 0x2000) // tempo centred
            add(status, 0x13, 0x3FFF) // channel fader up
            for cc: UInt8 in [0x04, 0x07, 0x0B, 0x0F] { add(status, cc, 0x2000) }
        }
        for cc: UInt8 in [0x17, 0x18, 0x1F, 0x0C, 0x08, 0x0D] { add("B6", cc, 0x2000) }
        add("B4", 0x02, 0)
        expected += ["94 10 7F", "94 11 00", "95 10 00", "95 11 00"]
        XCTAssertEqual(bridge.drain().sorted(), expected.sorted())
    }

    /// A playing deck streams level-meter updates; the app must stay usable.
    func testStaysResponsiveWhileMetersStream() {
        var level: UInt32 = 0
        let meters = DispatchSource.makeTimerSource(queue: .global())
        meters.schedule(deadline: .now(), repeating: 0.01)
        meters.setEventHandler { [bridge] in
            level = (level + 7) % 128
            bridge?.send(words: [0x20B0_0200 | level, 0x20B1_0200 | (127 - level)])
        }
        meters.resume()
        defer { meters.cancel() }
        let start = Date()
        // Through XCUITest's own tap, which also has to find the button in the changing screen.
        control("d1.play").tap()
        XCTAssertEqual(bridge.drain(2), ["90 0B 7F", "90 0B 00"], "d1.play")
        XCTAssertLessThan(Date().timeIntervalSince(start), 15, "a tap while meters move")
    }

    func testStatusFollowsMixxxAndLightsClearWhenItGoes() {
        let status = app.staticTexts["status"]
        func wait(for text: String) {
            let deadline = Date().addingTimeInterval(8)
            while !status.label.contains(text), Date() < deadline { Thread.sleep(forTimeInterval: 0.2) }
            XCTAssertTrue(status.label.contains(text), status.label)
        }
        wait(for: "No Mixxx")
        let alive = DispatchSource.makeTimerSource(queue: .global())
        alive.schedule(deadline: .now(), repeating: 0.2)
        alive.setEventHandler { [bridge, positionQuery] in bridge?.send(words: positionQuery) }
        alive.resume()
        wait(for: "Mixxx connected")
        bridge.send(words: [0x2090_0B7F, 0x2097_007F, 0x20B0_027F])
        let ids = ["d1.play", "d1.pad1", "d1.meter"]
        expectLights(ids, ["d1.play": "lit", "d1.pad1": "lit", "d1.meter": "5"], "while Mixxx is there")
        alive.cancel()
        wait(for: "No Mixxx")
        expectLights(ids, [:], "Mixxx gone")
    }
}
