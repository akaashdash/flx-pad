import XCTest

/// Every button, without and with SHIFT, and the bytes it sends.
final class ButtonTests: AppTestCase {
    private let deckButtons: [(name: String, note: String, shifted: String)] = [
        ("play", "0B", "0E"), ("cue", "0C", "48"), ("sync", "58", "60"), ("loopIn", "10", "4C"),
        ("loopOut", "11", "4E"), ("reloop", "4D", "50"), ("callLeft", "51", "3E"), ("callRight", "53", "3D"),
        ("headphones", "54", "68"),
    ]

    func testDeckButtonsOnBothDecksWithAndWithoutShift() {
        // Named as printed on the board.
        for (id, name) in [("loopIn", "IN"), ("loopOut", "OUT"), ("reloop", "4 BEAT EXIT")] {
            for deck in [1, 2] { XCTAssertEqual(control("d\(deck).\(id)").label, name) }
        }
        for (deck, status) in [(1, "90"), (2, "91")] {
            assertTaps(deckButtons.map { ("d\(deck).\($0.name)", status, $0.note) }, "deck \(deck)")
            tapShift(deck, on: true)
            expectLights(["d1.shift", "d2.shift"], ["d\(deck).shift": "lit"], "SHIFT \(deck) held")
            assertTaps(deckButtons.map { ("d\(deck).\($0.name)", status, $0.shifted) }, "deck \(deck) with SHIFT")
            // The other deck is not shifted.
            assertTap("d\(3 - deck).play", deck == 1 ? "91" : "90", "0B")
            tapShift(deck, on: false)
            expectLights(["d1.shift", "d2.shift"], [:], "SHIFT \(deck) released")
            assertTap("d\(deck).play", status, "0B")
        }
    }

    /// BEAT SYNC sends nothing when pressed, only when let go (MIDI list, note 3). Held for a second
    /// it sends the long-press note instead of its own (manual p.17).
    func testSyncSendsOnReleaseAndALongPressAfterASecond() {
        /// Presses for `seconds`, then returns the messages and the time between the first and last.
        func hold(_ deck: Int, _ seconds: TimeInterval) -> (messages: [String], spread: TimeInterval) {
            press("d\(deck).sync", for: seconds)
            let got = bridge.drainTimed(2)
            return (got.map(\.text), got.last.map { $0.time - got[0].time } ?? 0)
        }
        for (deck, status) in [(1, "90"), (2, "91")] {
            // Had the press itself sent the note, on and off would be 0.6 s apart.
            let short = hold(deck, 0.6)
            XCTAssertEqual(short.messages, ["\(status) 58 7F", "\(status) 58 00"], "short press")
            XCTAssertLessThan(short.spread, 0.3, "both at release")
            let long = hold(deck, 1.6)
            XCTAssertEqual(long.messages, ["\(status) 5C 7F", "\(status) 5C 00"], "long press")
            XCTAssertGreaterThan(long.spread, 0.3, "on after a second, off at release")
            XCTAssertLessThan(long.spread, 1.0, "not before a second")
            tapShift(deck, on: true)
            let shifted = hold(deck, 1.6)
            XCTAssertEqual(shifted.messages, ["\(status) 60 7F", "\(status) 60 00"], "SHIFT + held sync")
            XCTAssertLessThan(shifted.spread, 0.3, "both at release")
            tapShift(deck, on: false)
        }
    }

    func testMixerAndEffectButtonsWithAndWithoutEitherShift() {
        let buttons: [(id: String, status: String, note: String, shifted: String)] = [
            ("load1", "96", "46", "68"), ("load2", "96", "47", "7A"), ("browse", "96", "41", "42"),
            ("smartCFX", "96", "00", "08"), ("fx.select", "94", "63", "64"), ("fx.left", "94", "4A", "66"),
            ("fx.right", "94", "4B", "6B"), ("fx.on", "94", "47", "43"),
        ]
        assertTaps(buttons.map { ($0.id, $0.status, $0.note) }, "at launch")
        for deck in [1, 2] {
            tapShift(deck, on: true)
            assertTaps(buttons.map { ($0.id, $0.status, $0.shifted) }, "with SHIFT \(deck)")
            tapShift(deck, on: false)
        }
        assertTaps(buttons.map { ($0.id, $0.status, $0.note) }, "afterwards")
    }

    /// FX CH SELECT is a switch with three positions: each move sends all four notes, one channel
    /// is always selected, and FX ON/OFF goes out on 95 only in the CH2 position (MIDI list p.2).
    func testFXChannelSelectAndTheChannelOfFXOn() {
        let lever = ["fx.ch1", "fx.ch2"]
        /// Taps a CH button, then checks the notes, the lights and where FX ON/OFF is sent.
        func move(_ id: String, _ ch1: Bool, _ ch2: Bool, sends: Bool = true, fxOn: String, line: UInt = #line) {
            tap(id)
            let notes = ["94 10 \(ch1 ? "7F" : "00")", "94 11 00", "95 10 00", "95 11 \(ch2 ? "7F" : "00")"]
            XCTAssertEqual(sends ? bridge.drain(4) : bridge.drain(), sends ? notes : [], id, line: line)
            var lit: [String: String] = [:]
            if ch1 { lit["fx.ch1"] = "lit" }
            if ch2 { lit["fx.ch2"] = "lit" }
            expectLights(lever, lit, "after \(id)", line: line)
            assertTap("fx.on", fxOn, "47", line: line)
            guard sends else { return }
            tapShift(2, on: true)
            assertTap("fx.on", fxOn, "43", line: line)
            tapShift(2, on: false)
        }
        expectLights(lever, ["fx.ch1": "lit"], "at launch")
        move("fx.ch1", true, false, sends: false, fxOn: "94") // the last channel cannot be switched off
        move("fx.ch2", true, true, fxOn: "94")
        move("fx.ch1", false, true, fxOn: "95")
        move("fx.ch2", false, true, sends: false, fxOn: "95")
        tapShift(1, on: true) // the switch does not care about SHIFT
        tap("fx.ch1")
        XCTAssertEqual(bridge.drain(4), ["94 10 7F", "94 11 00", "95 10 00", "95 11 7F"])
        tapShift(1, on: false)
        move("fx.ch2", true, false, fxOn: "94")
    }

    /// iPadOS 26 shrinks an app into a window when the top 32 points of it are tapped twice. From
    /// 26.5 it leaves controls there alone; 26.0.1 does not, so the app keeps every control below
    /// that strip. The top row of buttons is the nearest, and each is pressed twice in a row often.
    func testDoubleTapsInTheTopRowArePressesAndDoNotShrinkTheApp() {
        if #available(iOS 26, *) {
            let reaching = frames.filter { $0.value.height > 0 && $0.value.minY < 32 }.keys.sorted()
            XCTAssertEqual(reaching, [], "controls in the window's title bar strip")
            XCTAssertGreaterThan(frames.count, 70, "the controls were found")
        }
        let row: [(name: String, note: String)] = [("loopIn", "10"), ("loopOut", "11"), ("reloop", "4D"),
                                                     ("callLeft", "51"), ("callRight", "53")]
        for (deck, status) in [(1, "90"), (2, "91")] {
            for button in row {
                let pair = ["\(status) \(button.note) 7F", "\(status) \(button.note) 00"]
                doubleTap("d\(deck).\(button.name)")
                XCTAssertEqual(bridge.drain(4), pair + pair, "d\(deck).\(button.name)")
                XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "full screen after d\(deck).\(button.name)")
            }
        }
        // XCUITest's own double tap, as slow as a person's.
        control("d1.callRight").doubleTap()
        XCTAssertEqual(bridge.drain(4), ["90 53 7F", "90 53 00", "90 53 7F", "90 53 00"])
        control("d2.loopIn").doubleTap()
        XCTAssertEqual(bridge.drain(4), ["91 10 7F", "91 10 00", "91 10 7F", "91 10 00"])
        XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "full screen")
    }

    /// XCUITest's own gestures, which the other tests replace by faster synthesised fingers,
    /// send the same as those.
    func testXCUITestsOwnGesturesSendTheSame() {
        control("d1.play").tap()
        XCTAssertEqual(bridge.drain(2), ["90 0B 7F", "90 0B 00"], "tap")
        control("d2.pad8").tap()
        XCTAssertEqual(bridge.drain(2), ["99 07 7F", "99 07 00"], "tap on a pad")
        let knob = control("d1.eqHi")
        knob.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.8))
            .press(forDuration: 0.05, thenDragTo: knob.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.0)))
        XCTAssertGreaterThan(drained14("B0", 0x07, "drag"), 0x2000, "drag")
        knob.doubleTap()
        XCTAssertEqual(drained14("B0", 0x07, "double tap"), 0x2000, "double tap")
        control("d1.sync").press(forDuration: 1.6)
        XCTAssertEqual(bridge.drain(2), ["90 5C 7F", "90 5C 00"], "long press")
    }
}
