import XCTest

/// Operates every control and checks the MIDI bytes, and lights every light.
/// Expected values come from Mixxx's Pioneer-DDJ-FLX4.midi.xml and AlphaTheta's FLX4 MIDI message
/// list, not from the app's own tables.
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
        launch()
    }

    override func tearDown() {
        app.terminate()
        bridge.stop()
    }

    private func launch() {
        app.launch()
        let status = app.staticTexts["status"]
        let linked = NSPredicate(format: "label CONTAINS 'Simulator bridge'")
        wait(for: [expectation(for: linked, evaluatedWith: status)], timeout: 10)
        _ = bridge.drain()
    }

    // MARK: - Helpers

    private func control(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)[id].firstMatch
    }

    /// Taps a button and expects its press (7F) and release (00).
    private func assertTap(_ id: String, _ status: String, _ note: String, file: StaticString = #filePath, line: UInt = #line) {
        control(id).tap()
        XCTAssertEqual(bridge.drain(), ["\(status) \(note) 7F", "\(status) \(note) 00"], id, file: file, line: line)
    }

    /// Holds or releases SHIFT (it latches in the simulator).
    private func tapShift(_ deck: Int, on: Bool, file: StaticString = #filePath, line: UInt = #line) {
        control("d\(deck).shift").tap()
        XCTAssertEqual(bridge.drain(), ["9\(deck - 1) 3F \(on ? "7F" : "00")"], "shift \(deck)", file: file, line: line)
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

    /// The new value of a 14-bit control, which must be the only thing that was sent.
    private func drained14(_ status: String, _ cc: UInt8, _ id: String, file: StaticString = #filePath, line: UInt = #line) -> Int {
        let messages = bridge.drain()
        let prefixes = [cc, cc + 0x20].map { "\(status) \(String(format: "%02X", $0)) " }
        XCTAssertTrue(messages.allSatisfy { m in prefixes.contains { m.hasPrefix($0) } }, "\(id): \(messages.prefix(4))",
                      file: file, line: line)
        let value = value14(messages, status, cc)
        XCTAssertNotNil(value, "\(id) sent nothing", file: file, line: line)
        return value ?? -1
    }

    private func send(_ status: UInt8, _ data1: UInt8, _ data2: UInt8) -> UInt32 {
        0x2000_0000 | UInt32(status) << 16 | UInt32(data1) << 8 | UInt32(data2)
    }

    /// Accessibility values of every control, from one snapshot of the screen.
    private func values() -> [String: String] {
        var out: [String: String] = [:]
        func walk(_ node: XCUIElementSnapshot) {
            if !node.identifier.isEmpty, let value = node.value as? String, !value.isEmpty { out[node.identifier] = value }
            node.children.forEach(walk)
        }
        do { walk(try app.snapshot()) } catch { XCTFail("no snapshot: \(error)") }
        return out
    }

    /// Waits until the controls whose light is on (or blinking) among `ids` are as expected.
    private func expectLights(_ ids: [String], _ expected: [String: String], _ step: String,
                              file: StaticString = #filePath, line: UInt = #line) {
        let deadline = Date().addingTimeInterval(3)
        var seen: [String: String] = [:]
        repeat {
            let all = values()
            for id in ids { XCTAssertNotNil(all[id], "\(id) is not on screen", file: file, line: line) }
            seen = all.filter { ids.contains($0.key) && $0.value != "off" }
        } while seen != expected && Date() < deadline
        XCTAssertEqual(seen, expected, step, file: file, line: line)
    }

    private func picture(_ id: String) -> Data { control(id).screenshot().pngRepresentation }

    // MARK: - Buttons

    private let deckButtons: [(name: String, note: String, shifted: String)] = [
        ("play", "0B", "0E"), ("cue", "0C", "48"), ("sync", "58", "60"), ("loopIn", "10", "4C"),
        ("loopOut", "11", "4E"), ("reloop", "4D", "50"), ("callLeft", "51", "3E"), ("callRight", "53", "3D"),
        ("headphones", "54", "68"),
    ]

    func testDeckButtonsOnBothDecksWithAndWithoutShift() {
        for (deck, status) in [(1, "90"), (2, "91")] {
            for button in deckButtons { assertTap("d\(deck).\(button.name)", status, button.note) }
            tapShift(deck, on: true)
            expectLights(["d1.shift", "d2.shift"], ["d\(deck).shift": "lit"], "SHIFT \(deck) held")
            for button in deckButtons { assertTap("d\(deck).\(button.name)", status, button.shifted) }
            // The other deck is not shifted.
            assertTap("d\(3 - deck).play", deck == 1 ? "91" : "90", "0B")
            tapShift(deck, on: false)
            expectLights(["d1.shift", "d2.shift"], [:], "SHIFT \(deck) released")
            assertTap("d\(deck).play", status, "0B")
        }
    }

    func testHoldingSyncSendsLongPressExceptWithShift() {
        for (deck, status) in [(1, "90"), (2, "91")] {
            control("d\(deck).sync").press(forDuration: 1.5)
            XCTAssertEqual(bridge.drain(), ["\(status) 58 7F", "\(status) 5C 7F", "\(status) 5C 00", "\(status) 58 00"])
            tapShift(deck, on: true)
            control("d\(deck).sync").press(forDuration: 1.5)
            XCTAssertEqual(bridge.drain(), ["\(status) 60 7F", "\(status) 60 00"], "SHIFT + held sync")
            tapShift(deck, on: false)
        }
    }

    func testMixerAndEffectButtonsWithAndWithoutEitherShift() {
        let buttons: [(id: String, status: String, note: String, shifted: String)] = [
            ("load1", "96", "46", "68"), ("load2", "96", "47", "7A"), ("browse", "96", "41", "42"),
            ("smartCFX", "96", "00", "08"), ("fx.select", "94", "63", "64"), ("fx.left", "94", "4A", "66"),
            ("fx.right", "94", "4B", "6B"), ("fx.on", "94", "47", "43"),
        ]
        for button in buttons { assertTap(button.id, button.status, button.note) }
        for deck in [1, 2] {
            tapShift(deck, on: true)
            for button in buttons { assertTap(button.id, button.status, button.shifted) }
            tapShift(deck, on: false)
        }
        for button in buttons { assertTap(button.id, button.status, button.note) }

        // The Beat FX channel lever positions latch, and do not care about SHIFT.
        for shifted in [false, true] {
            if shifted { tapShift(1, on: true) }
            for (id, status, note) in [("fx.ch1", "94", "10"), ("fx.ch2", "95", "11")] {
                control(id).tap()
                XCTAssertEqual(bridge.drain(), ["\(status) \(note) 7F"])
                expectLights(["fx.ch1", "fx.ch2"], [id: "lit"], id)
                control(id).tap()
                XCTAssertEqual(bridge.drain(), ["\(status) \(note) 00"])
                expectLights(["fx.ch1", "fx.ch2"], [:], id)
            }
        }
    }

    // MARK: - Pads and pad modes

    private let modes: [(button: String, shifted: Bool, note: String, first: Int)] = [
        ("hotCue", false, "1B", 0x00), ("padFX1", false, "1E", 0x10), ("beatJump", false, "20", 0x20),
        ("sampler", false, "22", 0x30), ("hotCue", true, "69", 0x40), ("padFX1", true, "6B", 0x50),
        ("beatJump", true, "6D", 0x60), ("sampler", true, "6F", 0x70),
    ]
    private let modeButtons = ["hotCue", "padFX1", "beatJump", "sampler"]

    /// Taps the eight pads and checks all their messages at once.
    private func assertPads(_ deck: Int, _ status: String, _ first: Int, _ step: String, line: UInt = #line) {
        var expected: [String] = []
        for pad in 1...8 {
            control("d\(deck).pad\(pad)").tap()
            let note = String(format: "%02X", first + pad - 1)
            expected += ["\(status) \(note) 7F", "\(status) \(note) 00"]
        }
        XCTAssertEqual(bridge.drain(), expected, "deck \(deck) \(step)", line: line)
    }

    /// Every mode on both decks: the mode button's message and light, then the pads without and with SHIFT.
    func testEveryPadInEveryModeWithAndWithoutShift() {
        for (deck, button, plain, shiftedPads) in [(1, "90", "97", "98"), (2, "91", "99", "9A")] {
            let lights = modeButtons.map { "d\(deck).mode.\($0)" }
            expectLights(lights, ["d\(deck).mode.hotCue": "lit"], "at launch")
            for mode in modes {
                let id = "d\(deck).mode.\(mode.button)"
                let step = "\(mode.button)\(mode.shifted ? " +SHIFT" : "")"
                if mode.shifted { tapShift(deck, on: true) }
                assertTap(id, button, mode.note)
                expectLights(lights, [id: mode.shifted ? "blinking" : "lit"], "deck \(deck) \(step)")
                if mode.shifted {
                    assertPads(deck, shiftedPads, mode.first, step)
                    tapShift(deck, on: false)
                    assertPads(deck, plain, mode.first, step)
                } else {
                    assertPads(deck, plain, mode.first, step)
                    tapShift(deck, on: true)
                    assertPads(deck, shiftedPads, mode.first, step)
                    tapShift(deck, on: false)
                }
            }
        }
    }

    /// Selects a pad mode as on the board: the shifted ones need SHIFT held on that deck.
    private func selectMode(_ deck: Int, _ button: String, _ shifted: Bool, _ note: String) {
        if shifted { tapShift(deck, on: true) }
        assertTap("d\(deck).mode.\(button)", "9\(deck - 1)", note)
        if shifted { tapShift(deck, on: false) }
    }

    /// In every mode on both decks, each pad shows its own light and no other.
    func testEveryPadLightInEveryMode() {
        let pads = [1, 2].flatMap { deck in (1...8).map { "d\(deck).pad\($0)" } }
        for (deck, status) in [(1, UInt8(0x97)), (2, 0x99)] {
            for mode in modes {
                let first = UInt8(mode.first)
                // Lit before the mode is selected: it must show up as soon as the pads change meaning.
                bridge.send(words: [send(status, first, 0x7F)])
                selectMode(deck, mode.button, mode.shifted, mode.note)
                let step = "deck \(deck) mode \(mode.note)"
                expectLights(pads.filter { $0.hasPrefix("d\(deck)") }, ["d\(deck).pad1": "lit"], step)
                bridge.send(words: [send(status, first, 0)])
                for pad in 2...8 {
                    bridge.send(words: [send(status, first + UInt8(pad - 1), 0x7F), send(status, first + UInt8(pad - 2), 0)])
                    expectLights(pads.filter { $0.hasPrefix("d\(deck)") }, ["d\(deck).pad\(pad)": "lit"], "\(step) pad \(pad)")
                }
                bridge.send(words: [send(status, first + 7, 0)])
                // The SHIFT channel carries no light of its own.
                bridge.send(words: [send(status + 1, first, 0x7F)])
                expectLights(pads, [:], "\(step) after")
                bridge.send(words: [send(status + 1, first, 0)])
            }
        }
    }

    // MARK: - Lights

    func testEveryButtonAndMeterLight() {
        var lights: [(id: String, status: UInt8, data1: UInt8)] = []
        let notes: [(String, UInt8)] = [("play", 0x0B), ("cue", 0x0C), ("sync", 0x58), ("loopIn", 0x10), ("loopOut", 0x11),
                                        ("reloop", 0x4D), ("callLeft", 0x51), ("callRight", 0x53), ("headphones", 0x54)]
        for (deck, status) in [(1, UInt8(0x90)), (2, 0x91)] {
            lights += notes.map { ("d\(deck).\($0.0)", status, $0.1) }
        }
        lights += [("load1", 0x96, 0x46), ("load2", 0x96, 0x47), ("smartCFX", 0x96, 0x00), ("fx.select", 0x94, 0x63),
                   ("fx.left", 0x94, 0x4A), ("fx.right", 0x94, 0x4B), ("fx.on", 0x94, 0x47),
                   ("d1.meter", 0xB0, 0x02), ("d2.meter", 0xB1, 0x02)]
        let ids = lights.map(\.id)
        expectLights(ids, [:], "at launch")
        for (index, light) in lights.enumerated() {
            bridge.send(words: [send(light.status, light.data1, 0x7F)])
            expectLights(ids, [light.id: "lit"], light.id)
            // Buttons are also put out with a note off, which Mixxx may send instead of velocity 0.
            let noteOff = light.status & 0xF0 == 0x90 && index % 2 == 0
            bridge.send(words: [noteOff ? send(light.status - 0x10, light.data1, 0x40) : send(light.status, light.data1, 0)])
            expectLights(ids, [:], "\(light.id) off")
        }
        // The light follows the unshifted note only.
        bridge.send(words: [send(0x90, 0x0E, 0x7F)])
        Thread.sleep(forTimeInterval: 0.5)
        expectLights(ids, [:], "shifted play note")
    }

    func testMetersShowTheLevel() {
        for (id, status) in [("d1.meter", UInt8(0xB0)), ("d2.meter", 0xB1)] {
            var pictures: Set<Data> = []
            for level: UInt8 in [0, 40, 90, 127] {
                bridge.send(words: [send(status, 0x02, level)])
                Thread.sleep(forTimeInterval: 0.3)
                pictures.insert(picture(id))
            }
            XCTAssertEqual(pictures.count, 4, "\(id): each level looks different")
        }
    }

    /// Takes pictures over more than one blink: a Shift mode must change, a normal mode must not.
    func testModeLightReallyBlinksOnScreen() {
        func looks(_ id: String) -> Int {
            var seen = Set<Data>()
            for _ in 1...8 {
                seen.insert(picture(id))
                Thread.sleep(forTimeInterval: 0.13)
            }
            return seen.count
        }
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "steady")
        selectMode(1, "beatJump", true, "6D")
        XCTAssertGreaterThan(looks("d1.mode.beatJump"), 1, "blinking")
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "the others stay still")
    }

    // MARK: - Knobs, faders, encoder, jogs

    func testEveryKnob() {
        var knobs: [(String, String, UInt8)] = []
        for (deck, status) in [(1, "B0"), (2, "B1")] {
            knobs += [("d\(deck).trim", status, 0x04), ("d\(deck).eqHi", status, 0x07),
                      ("d\(deck).eqMid", status, 0x0B), ("d\(deck).eqLow", status, 0x0F)]
        }
        knobs += [("d1.cfx", "B6", 0x17), ("d2.cfx", "B6", 0x18), ("headMix", "B6", 0x0C),
                  ("masterLevel", "B6", 0x08), ("headLevel", "B6", 0x0D)]
        for (id, status, cc) in knobs {
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
            XCTAssertGreaterThan(drained14(status, cc, id), 0x2000, "\(id) up")
            control(id).doubleTap() // back to centre
            XCTAssertEqual(drained14(status, cc, id), 0x2000, "\(id) double tap")
            drag(id, from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 1.0))
            XCTAssertLessThan(drained14(status, cc, id), 0x2000, "\(id) down")
        }
    }

    func testEveryFaderAndTheEffectLevel() {
        for (id, status) in [("d1.volume", "B0"), ("d2.volume", "B1")] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.1), to: CGVector(dx: 0.5, dy: 0.7))
            let low = drained14(status, 0x13, id)
            XCTAssertLessThan(low, 0x3000, id)
            control(id).doubleTap() // a volume fader has no detent
            XCTAssertEqual(bridge.drain(), [], "\(id) double tap")
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.1))
            XCTAssertGreaterThan(drained14(status, 0x13, id), low, "\(id) up")
        }
        // Tempo: the hardware sends more towards "+", which is at the bottom.
        for (id, status) in [("d1.tempo", "B0"), ("d2.tempo", "B1")] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.85))
            XCTAssertGreaterThan(drained14(status, 0x00, id), 0x2000, "\(id) towards +")
            control(id).doubleTap()
            XCTAssertEqual(drained14(status, 0x00, id), 0x2000, "\(id) double tap")
            drag(id, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.15))
            XCTAssertLessThan(drained14(status, 0x00, id), 0x2000, "\(id) towards -")
        }
        drag("crossfader", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.9, dy: 0.5))
        XCTAssertGreaterThan(drained14("B6", 0x1F, "crossfader"), 0x2000)
        control("crossfader").doubleTap()
        XCTAssertEqual(drained14("B6", 0x1F, "crossfader"), 0x2000, "crossfader double tap")
        drag("crossfader", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.1, dy: 0.5))
        XCTAssertLessThan(drained14("B6", 0x1F, "crossfader"), 0x2000)

        // The effect LEVEL knob is 7-bit and starts at zero.
        drag("fx.level", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
        let up = bridge.drain()
        XCTAssertTrue(!up.isEmpty && up.allSatisfy { $0.hasPrefix("B4 02 ") }, "\(up.prefix(3))")
        control("fx.level").doubleTap()
        XCTAssertEqual(bridge.drain(), ["B4 02 40"])
        drag("fx.level", from: CGVector(dx: 0.5, dy: 0.1), to: CGVector(dx: 0.5, dy: 3.5))
        XCTAssertEqual(bridge.drain().last, "B4 02 00")
    }

    func testBrowseScrollsBothWaysWithAndWithoutEitherShift() {
        func scroll(_ cc: String) {
            drag("browse", from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.95))
            let down = bridge.drain()
            XCTAssertTrue(!down.isEmpty && down.allSatisfy { $0 == "B6 \(cc) 01" }, "down: \(down.prefix(3))")
            drag("browse", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.05))
            let up = bridge.drain()
            XCTAssertTrue(!up.isEmpty && up.allSatisfy { $0 == "B6 \(cc) 7F" }, "up: \(up.prefix(3))")
        }
        scroll("40")
        for deck in [1, 2] {
            tapShift(deck, on: true)
            scroll("64")
            tapShift(deck, on: false)
        }
    }

    /// The outer ring bends, clockwise and back; the platter sends touch, ticks and release.
    func testJogsOnBothDecksWithAndWithoutShift() {
        let top = CGVector(dx: 0.5, dy: 0.05), right = CGVector(dx: 0.93, dy: 0.5)
        for (deck, note, cc) in [(1, "90", "B0"), (2, "91", "B1")] {
            let id = "d\(deck).jog"
            for (shifted, touch, platterCC) in [(false, "36", "22"), (true, "67", "29")] {
                if shifted { tapShift(deck, on: true) }
                for (from, to, forward) in [(top, right, true), (right, top, false)] {
                    drag(id, from: from, to: to)
                    let edge = bridge.drain()
                    XCTAssertFalse(edge.isEmpty)
                    XCTAssertTrue(edge.allSatisfy { $0.hasPrefix("\(cc) 21 ") }, "side ticks only: \(edge.prefix(3))")
                    XCTAssertTrue(edge.allSatisfy { (Int($0.suffix(2), radix: 16)! > 64) == forward }, "\(id) direction")
                }
                drag(id, from: CGVector(dx: 0.5, dy: 0.25), to: CGVector(dx: 0.75, dy: 0.5))
                let platter = bridge.drain()
                XCTAssertEqual(platter.first, "\(note) \(touch) 7F", id)
                XCTAssertEqual(platter.last, "\(note) \(touch) 00", id)
                let ticks = platter.dropFirst().dropLast()
                XCTAssertTrue(!ticks.isEmpty && ticks.allSatisfy { $0.hasPrefix("\(cc) \(platterCC) ") },
                              "\(id): \(platter.prefix(3))")
                if shifted { tapShift(deck, on: false) }
            }
        }
    }

    // MARK: - Profiles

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

    // MARK: - Link with Mixxx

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

    /// Every knob and fader reports where it is, and nothing else is sent.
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
        expected.append("B4 02 00")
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
        bridge.send(words: [0x2090_0B7F, 0x2097_007F, 0x20B0_027F])
        let ids = ["d1.play", "d1.pad1", "d1.meter"]
        expectLights(ids, ["d1.play": "lit", "d1.pad1": "lit", "d1.meter": "lit"], "while Mixxx is there")
        alive.cancel()
        wait(for: "No Mixxx")
        expectLights(ids, [:], "Mixxx gone")
    }
}
