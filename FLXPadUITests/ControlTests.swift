import XCTest

/// Taps and drags most controls and checks the MIDI bytes.
/// Expected values come from Mixxx's Pioneer-DDJ-FLX4.midi.xml, not from the app's own tables.
final class ControlTests: XCTestCase {
    private var bridge: FakeBridge!
    private var app: XCUIApplication!

    override func setUpWithError() throws {
        continueAfterFailure = true
        XCUIDevice.shared.orientation = .landscapeLeft
        bridge = try FakeBridge()
        app = XCUIApplication()
        app.launchEnvironment["FLXPAD_BRIDGE_PORT"] = String(bridge.port)
        app.launchArguments = ["-profile", "builtIn"]
        app.launch()
        let status = app.staticTexts["status"]
        let linked = NSPredicate(format: "label CONTAINS 'Simulator bridge'")
        wait(for: [expectation(for: linked, evaluatedWith: status)], timeout: 10)
        _ = bridge.drain()
    }

    override func tearDown() {
        app.terminate()
        bridge.stop()
    }

    private func control(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)[id].firstMatch
    }

    /// Taps a button and expects its press (7F) and release (00).
    private func assertTap(_ id: String, _ status: String, _ note: String, file: StaticString = #filePath, line: UInt = #line) {
        control(id).tap()
        XCTAssertEqual(bridge.drain(), ["\(status) \(note) 7F", "\(status) \(note) 00"], id, file: file, line: line)
    }

    private func drag(_ id: String, from: CGVector, to: CGVector) {
        let element = control(id)
        element.coordinate(withNormalizedOffset: from)
            .press(forDuration: 0.05, thenDragTo: element.coordinate(withNormalizedOffset: to))
    }

    /// The last 14-bit value sent for a control: MSB on `cc`, LSB on `cc + 0x20`.
    private func value14(_ messages: [String], _ status: String, _ cc: UInt8) -> Int? {
        func last(_ n: UInt8) -> Int? {
            messages.last { $0.hasPrefix("\(status) \(String(format: "%02X", n)) ") }
                .flatMap { Int($0.suffix(2), radix: 16) }
        }
        guard let msb = last(cc), let lsb = last(cc + 0x20) else { return nil }
        return msb << 7 | lsb
    }

    func testShiftOnDeckTwo() {
        control("d2.shift").tap()
        XCTAssertEqual(bridge.drain(), ["91 3F 7F"])
        for (name, note) in [("play", "0E"), ("cue", "48"), ("sync", "60"), ("loopIn", "4C"), ("loopOut", "4E"),
                             ("reloop", "50"), ("callLeft", "3E"), ("callRight", "3D"), ("headphones", "68")] {
            assertTap("d2.\(name)", "91", note)
        }
        assertTap("d2.pad3", "9A", "02")
        control("d2.shift").tap()
        XCTAssertEqual(bridge.drain(), ["91 3F 00"])
    }

    func testRemainingKnobsOnBothDecks() {
        for (id, status, cc) in [("d1.eqLow", "B0", 0x0F), ("d2.trim", "B1", 0x04), ("d2.eqHi", "B1", 0x07),
                                 ("d2.eqMid", "B1", 0x0B)] as [(String, String, UInt8)] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
            XCTAssertGreaterThan(value14(bridge.drain(), status, cc) ?? 0, 0x2000, id)
        }
    }

    func testShiftBrowseScrollAndShiftJog() {
        control("d1.shift").tap()
        _ = bridge.drain()
        drag("browse", from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.95))
        let scroll = bridge.drain()
        XCTAssertTrue(!scroll.isEmpty && scroll.allSatisfy { $0.hasPrefix("B6 64 ") }, "\(scroll.prefix(3))")
        drag("d1.jog", from: CGVector(dx: 0.5, dy: 0.25), to: CGVector(dx: 0.75, dy: 0.5))
        let platter = bridge.drain()
        XCTAssertEqual(platter.first, "90 67 7F")
        XCTAssertEqual(platter.last, "90 67 00")
        XCTAssertTrue(platter.dropFirst().dropLast().allSatisfy { $0.hasPrefix("B0 29 ") }, "\(platter.prefix(3))")
    }

    func testEffectChannelSwitchesOffAgain() {
        for (id, status, note) in [("fx.ch1", "94", "10"), ("fx.ch2", "95", "11")] {
            control(id).tap()
            XCTAssertEqual(bridge.drain(), ["\(status) \(note) 7F"])
            control(id).tap()
            XCTAssertEqual(bridge.drain(), ["\(status) \(note) 00"])
        }
    }

    func testPadLightsFollowTheModeAndMeterFollowsMixxx() {
        bridge.send(words: [0x2097_007F, 0x20B0_0264]) // hot cue pad 1 lit, deck 1 level
        Thread.sleep(forTimeInterval: 0.5)
        XCTAssertEqual(control("d1.pad1").value as? String, "lit")
        XCTAssertEqual(control("d2.pad1").value as? String, "off")
        XCTAssertEqual(control("d1.meter").value as? String, "lit")
        control("d1.mode.beatJump").tap()
        XCTAssertEqual(control("d1.pad1").value as? String, "off", "the hot cue light belongs to the other mode")
    }

    /// Takes pictures over more than one blink: a Shift mode must change, a normal mode must not.
    func testModeLightReallyBlinksOnScreen() {
        func looks(_ id: String) -> Int {
            var seen = Set<Data>()
            for _ in 1...8 {
                seen.insert(control(id).screenshot().pngRepresentation)
                Thread.sleep(forTimeInterval: 0.13)
            }
            return seen.count
        }
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "steady")
        selectMode("d1", "beatJump", true, "90", "6D")
        XCTAssertGreaterThan(looks("d1.mode.beatJump"), 1, "blinking")
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "the others stay still")
    }

    func testDeckButtonsOnBothDecks() {
        for (deck, status) in [("d1", "90"), ("d2", "91")] {
            for (name, note) in [("play", "0B"), ("cue", "0C"), ("sync", "58"), ("loopIn", "10"), ("loopOut", "11"),
                                 ("reloop", "4D"), ("callLeft", "51"), ("callRight", "53"), ("headphones", "54")] {
                assertTap("\(deck).\(name)", status, note)
            }
        }
    }

    func testShiftChangesWhatDeckButtonsSend() {
        control("d1.shift").tap()
        XCTAssertEqual(bridge.drain(), ["90 3F 7F"])
        for (name, note) in [("play", "0E"), ("cue", "48"), ("sync", "60"), ("loopIn", "4C"), ("loopOut", "4E"),
                             ("reloop", "50"), ("callLeft", "3E"), ("callRight", "3D"), ("headphones", "68")] {
            assertTap("d1.\(name)", "90", note)
        }
        control("d1.shift").tap()
        XCTAssertEqual(bridge.drain(), ["90 3F 00"])
        assertTap("d1.play", "90", "0B")
    }

    func testHoldingSyncSendsLongPress() {
        control("d1.sync").press(forDuration: 1.5)
        XCTAssertEqual(bridge.drain(), ["90 58 7F", "90 5C 7F", "90 5C 00", "90 58 00"])
    }

    func testBrowserAndEffectButtons() {
        assertTap("load1", "96", "46")
        assertTap("load2", "96", "47")
        assertTap("browse", "96", "41")
        assertTap("fx.select", "94", "63")
        assertTap("fx.left", "94", "4A")
        assertTap("fx.right", "94", "4B")
        assertTap("fx.on", "94", "47")
        control("fx.ch1").tap()
        XCTAssertEqual(bridge.drain(), ["94 10 7F"])
        control("fx.ch2").tap()
        XCTAssertEqual(bridge.drain(), ["95 11 7F"])
    }

    /// Expected bytes below come from AlphaTheta's FLX4 MIDI message list.
    func testShiftedMixerButtons() {
        control("d1.shift").tap()
        _ = bridge.drain()
        assertTap("load1", "96", "68")
        assertTap("load2", "96", "7A")
        assertTap("fx.left", "94", "66")
        assertTap("fx.right", "94", "6B")
        assertTap("smartCFX", "96", "08")
        assertTap("fx.on", "94", "43")
        assertTap("fx.select", "94", "64")
        assertTap("browse", "96", "42")
    }

    func testSmartCFXAndOutputLevels() {
        assertTap("smartCFX", "96", "00")
        for (id, cc) in [("masterLevel", UInt8(0x08)), ("headLevel", 0x0D)] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
            XCTAssertGreaterThan(value14(bridge.drain(), "B6", cc) ?? 0, 0x2000, id)
        }
    }

    func testBrowseScrollAndEffectLevel() {
        drag("browse", from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.95))
        let scroll = bridge.drain()
        XCTAssertFalse(scroll.isEmpty)
        XCTAssertTrue(scroll.allSatisfy { $0 == "B6 40 01" || $0 == "B6 40 7F" }, "\(scroll.prefix(3))")
        drag("fx.level", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
        XCTAssertTrue(bridge.drain().contains { $0.hasPrefix("B4 02 ") })
    }

    func testSecondDeckFadersAndJog() {
        drag("d2.volume", from: CGVector(dx: 0.5, dy: 0.1), to: CGVector(dx: 0.5, dy: 0.7))
        XCTAssertLessThan(value14(bridge.drain(), "B1", 0x13) ?? 0x3FFF, 0x3000)
        drag("d2.tempo", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.85))
        XCTAssertGreaterThan(value14(bridge.drain(), "B1", 0x00) ?? 0, 0x2000)
        drag("d2.jog", from: CGVector(dx: 0.5, dy: 0.05), to: CGVector(dx: 0.93, dy: 0.5))
        let ticks = bridge.drain()
        XCTAssertTrue(!ticks.isEmpty && ticks.allSatisfy { $0.hasPrefix("B1 21 ") }, "\(ticks.prefix(3))")
    }

    func testSwitchingProfileKeepsTheSameMessages() {
        for title in ["Extended", "rekordbox", "Built-in"] {
            app.segmentedControls["profile"].buttons[title].tap()
            _ = bridge.drain()
            selectMode("d1", "hotCue", true, "90", "69")
            assertTap("d1.pad1", "97", "40")
            assertTap("smartCFX", "96", "00")
        }
    }

    /// Selects a pad mode as on the board: the shifted ones need SHIFT held on that deck.
    private func selectMode(_ deck: String, _ button: String, _ shifted: Bool, _ status: String, _ note: String) {
        if shifted { control("\(deck).shift").tap() }
        _ = bridge.drain()
        assertTap("\(deck).mode.\(button)", status, note)
        if shifted { control("\(deck).shift").tap() }
        _ = bridge.drain()
    }

    /// The board's mode light stays on for the button's own mode and blinks for its SHIFT mode.
    func testModeLightBlinksForShiftModes() {
        let button = control("d1.mode.beatJump")
        selectMode("d1", "beatJump", false, "90", "20")
        XCTAssertEqual(button.value as? String, "lit")
        selectMode("d1", "beatJump", true, "90", "6D")
        XCTAssertEqual(button.value as? String, "blinking")
        XCTAssertEqual(control("d1.mode.hotCue").value as? String, "off")
    }

    func testEveryPadModeOnBothDecks() {
        let modes: [(String, Bool, String, Int)] = [
            ("hotCue", false, "1B", 0x00), ("padFX1", false, "1E", 0x10), ("beatJump", false, "20", 0x20),
            ("sampler", false, "22", 0x30), ("hotCue", true, "69", 0x40), ("padFX1", true, "6B", 0x50),
            ("beatJump", true, "6D", 0x60), ("sampler", true, "6F", 0x70),
        ]
        for (deck, button, pads) in [("d1", "90", "97"), ("d2", "91", "99")] {
            for (mode, shifted, note, first) in modes {
                selectMode(deck, mode, shifted, button, note)
                for pad in 1...8 {
                    assertTap("\(deck).pad\(pad)", pads, String(format: "%02X", first + pad - 1))
                }
            }
        }
    }

    func testShiftedPadUsesTheShiftChannel() {
        control("d1.shift").tap()
        _ = bridge.drain()
        assertTap("d1.pad3", "98", "02")
    }

    func testTempoDownIsFaster() {
        drag("d1.tempo", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.85))
        let down = value14(bridge.drain(), "B0", 0x00)
        XCTAssertGreaterThan(down ?? 0, 0x2000, "dragging towards + must send more than centre")
        drag("d1.tempo", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.05))
        let up = value14(bridge.drain(), "B0", 0x00)
        XCTAssertLessThan(up ?? 0x3FFF, down ?? 0)
    }

    func testFadersAndKnobs() {
        drag("d1.volume", from: CGVector(dx: 0.5, dy: 0.1), to: CGVector(dx: 0.5, dy: 0.7))
        XCTAssertLessThan(value14(bridge.drain(), "B0", 0x13) ?? 0x3FFF, 0x3000)
        drag("crossfader", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.9, dy: 0.5))
        XCTAssertGreaterThan(value14(bridge.drain(), "B6", 0x1F) ?? 0, 0x2000)
        for (id, status, cc) in [("d1.trim", "B0", 0x04), ("d1.eqHi", "B0", 0x07), ("d1.eqMid", "B0", 0x0B),
                                 ("d2.eqLow", "B1", 0x0F), ("d1.cfx", "B6", 0x17), ("d2.cfx", "B6", 0x18),
                                 ("headMix", "B6", 0x0C)] as [(String, String, UInt8)] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
            XCTAssertGreaterThan(value14(bridge.drain(), status, cc) ?? 0, 0x2000, id)
            control(id).doubleTap() // back to centre
            XCTAssertEqual(value14(bridge.drain(), status, cc), 0x2000, "\(id) double tap")
        }
    }

    func testJogEdgeBendsAndPlatterScratches() {
        drag("d1.jog", from: CGVector(dx: 0.5, dy: 0.05), to: CGVector(dx: 0.93, dy: 0.5))
        let edge = bridge.drain()
        XCTAssertFalse(edge.isEmpty)
        XCTAssertTrue(edge.allSatisfy { $0.hasPrefix("B0 21 ") }, "edge sends side ticks only: \(edge.prefix(3))")
        XCTAssertTrue(edge.allSatisfy { Int($0.suffix(2), radix: 16)! > 64 }, "clockwise is forward")

        drag("d1.jog", from: CGVector(dx: 0.5, dy: 0.25), to: CGVector(dx: 0.75, dy: 0.5))
        let platter = bridge.drain()
        XCTAssertEqual(platter.first, "90 36 7F")
        XCTAssertEqual(platter.last, "90 36 00")
        XCTAssertTrue(platter.dropFirst().dropLast().allSatisfy { $0.hasPrefix("B0 22 ") })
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

    func testAnswersMixxxPositionQuery() {
        bridge.send(words: positionQuery)
        let messages = bridge.drain()
        XCTAssertEqual(value14(messages, "B0", 0x00), 0x2000, "tempo centred")
        XCTAssertEqual(value14(messages, "B0", 0x13), 0x3FFF, "channel fader up")
        XCTAssertEqual(value14(messages, "B1", 0x13), 0x3FFF)
        XCTAssertEqual(value14(messages, "B6", 0x1F), 0x2000, "crossfader centred")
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
        assertTap("d1.play", "90", "0B")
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
        bridge.send(words: [0x2090_0B7F])
        Thread.sleep(forTimeInterval: 0.5)
        XCTAssertEqual(control("d1.play").value as? String, "lit")
        alive.cancel()
        wait(for: "No Mixxx")
        XCTAssertEqual(control("d1.play").value as? String, "off")
    }

    func testMixxxFeedbackLightsButtons() {
        XCTAssertEqual(control("d1.play").value as? String, "off")
        bridge.send(words: [0x2090_0B7F])
        Thread.sleep(forTimeInterval: 0.5)
        XCTAssertEqual(control("d1.play").value as? String, "lit")
        bridge.send(words: [0x2090_0B00])
        Thread.sleep(forTimeInterval: 0.5)
        XCTAssertEqual(control("d1.play").value as? String, "off")
    }
}
