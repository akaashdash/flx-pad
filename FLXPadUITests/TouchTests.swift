import XCTest

/// Several fingers at once, as a DJ plays a controller, sent as real touch events by XCTest's
/// event synthesiser. SHIFT is the held button of the iPad here, not the simulator's latch.
/// Every check is on the exact messages and their order.
///
/// The simulator plays only some finger patterns faithfully (see Touch): fingers that stay down
/// while others come and go one after another. What it cannot play (a finger lifting before one
/// that came later, more than five fingers) is covered by FLXPadTests/SurfaceTests, which hands
/// the touches to the same controls inside the app.
final class TouchTests: AppTestCase {
    override var latchShift: Bool { false }
    override class var sharesLaunch: Bool { true } // every test ends with assertNothingStuck

    /// How long a later finger rests on its button, and from one such finger to the next.
    private let rest = 0.14, pace = 0.22

    /// Plays the fingers and returns what the app sent, with the time each message arrived.
    /// The synthesiser's own taps (see `play`) make `count` a lower bound, so this waits longer
    /// for the app to fall quiet.
    private func playTimed(_ fingers: [Finger], expecting count: Int, line: UInt = #line) -> [FakeBridge.Message] {
        touch(fingers, line: line)
        return bridge.drainTimed(count, patient: true)
    }

    /// The messages less the synthesiser's own taps: a note on with its note off right behind,
    /// and the same note on again later, when the finger really comes.
    private func withoutOwnTaps(_ messages: [FakeBridge.Message]) -> [String] {
        var got = messages, out: [String] = []
        while let first = got.first {
            got.removeFirst()
            if let next = got.first, first.text.hasSuffix(" 7F"), next.text == first.text.dropLast(2) + "00",
               next.time - first.time < rest / 3, got.dropFirst().contains(where: { $0.text == first.text }) {
                got.removeFirst()
            } else {
                out.append(first.text)
            }
        }
        return out
    }

    /// Plays the fingers and returns what the app sent, less the synthesiser's own taps: it taps
    /// every later finger for an instant before its turn (see Touch). The fingers of these tests
    /// rest at least `rest` on a button. Waits until `count` messages are left after that.
    private func play(_ fingers: [Finger], expecting count: Int, line: UInt = #line) -> [String] {
        var got = playTimed(fingers, expecting: count, line: line)
        let deadline = Date().addingTimeInterval(5)
        while withoutOwnTaps(got).count < count, Date() < deadline { got += bridge.drainTimed(1, patient: true) }
        return withoutOwnTaps(got)
    }

    /// Later fingers pressing these controls one after another, the first at `start`.
    private func oneByOne(_ ids: [String], from start: TimeInterval) -> [Finger] {
        ids.enumerated().map { hold($1, start + Double($0) * pace, start + Double($0) * pace + rest) }
    }

    /// When the last of `count` such fingers has lifted, with a moment to spare.
    private func end(_ count: Int, from start: TimeInterval) -> TimeInterval { start + Double(count) * pace + 0.1 }

    /// Nothing is left held: SHIFT is up on both decks and a button sends its plain note again.
    private func assertNothingStuck(line: UInt = #line) {
        assertTaps([("d1.play", "90", "0B"), ("d2.play", "91", "0B"), ("d1.pad1", "97", "00"), ("load1", "96", "46")],
                   "nothing stuck", line: line)
    }

    /// Each MSB of a 14-bit control is followed at once by its own LSB, whatever else moves.
    private func assertPairs(_ messages: [String], line: UInt = #line) {
        XCTAssertEqual(messages.count % 2, 0, "MSB and LSB come in pairs", line: line)
        for i in stride(from: 0, to: messages.count - 1, by: 2) {
            let msb = messages[i].split(separator: " "), lsb = messages[i + 1].split(separator: " ")
            XCTAssertEqual(lsb[0], msb[0], "\(messages[i]) then \(messages[i + 1])", line: line)
            XCTAssertEqual(Int(lsb[1], radix: 16), Int(msb[1], radix: 16)! + 0x20, "\(messages[i]) then \(messages[i + 1])", line: line)
        }
    }

    /// The 14-bit values one control sent, in order.
    private func values14(_ messages: [String], _ status: String, _ cc: UInt8) -> [Int] {
        let msb = "\(status) \(String(format: "%02X", cc)) ", lsb = "\(status) \(String(format: "%02X", cc + 0x20)) "
        var out: [Int] = [], high = 0
        for m in messages {
            if m.hasPrefix(msb) { high = Int(m.suffix(2), radix: 16)! }
            if m.hasPrefix(lsb) { out.append(high << 7 | Int(m.suffix(2), radix: 16)!) }
        }
        return out
    }

    /// Where a fader that stood at `start` ends after a finger slid over it, as a 14-bit value.
    /// A vertical fader travels its height less its label (14) and thumb (32); see FaderView.
    private func faderValue(_ id: String, start: Double, from: CGVector, to: CGVector) -> Int {
        let travel = Double(frame(id).height) - 14 - 32
        let moved = Double(point(id, to).y - point(id, from).y) / travel
        return Int((min(max(start - moved, 0), 1) * 16383).rounded())
    }

    /// One point of finger travel on a channel fader, in 14-bit steps: the tolerance of a position.
    private func onePoint(_ id: String) -> Int { Int(16383 / (Double(frame(id).height) - 46)) + 1 }

    /// Both channel faders to the top, where a test that reads their position expects them.
    private func fadersToTheTop() {
        let from = CGVector(dx: 0.5, dy: 0.5), to = CGVector(dx: 0.5, dy: -1)
        touch([slide("d1.volume", 0, 0.3, from: from, to: to), slide("d2.volume", 0, 0.3, from: from, to: to)])
        _ = bridge.drain()
    }

    // MARK: - SHIFT held

    /// A tap on SHIFT is a press and a release: it does not latch.
    func testShiftIsHeldNotLatched() {
        XCTAssertEqual(play([hold("d1.shift", 0, 0.3)], expecting: 2), ["90 3F 7F", "90 3F 00"])
        XCTAssertEqual(play([hold("d2.shift", 0, 0.15)], expecting: 2), ["91 3F 7F", "91 3F 00"])
        assertNothingStuck()
    }

    /// SHIFT held with one finger while another presses every deck button in turn, then PLAY of the
    /// other deck, which is not shifted.
    func testShiftHeldWhileEveryDeckButtonIsPressed() {
        let buttons: [(name: String, shifted: String)] = [
            ("play", "0E"), ("cue", "48"), ("loopIn", "4C"), ("loopOut", "4E"), ("reloop", "50"),
            ("callLeft", "3E"), ("callRight", "3D"), ("headphones", "68"),
        ]
        for (deck, status, other) in [(1, "90", "91"), (2, "91", "90")] {
            let ids = buttons.map { "d\(deck).\($0.name)" } + ["d\(3 - deck).play"]
            let fingers = [hold("d\(deck).shift", 0, end(ids.count, from: 0.2))] + oneByOne(ids, from: 0.2)
            var expected = ["\(status) 3F 7F"]
            for button in buttons { expected += ["\(status) \(button.shifted) 7F", "\(status) \(button.shifted) 00"] }
            expected += ["\(other) 0B 7F", "\(other) 0B 00", "\(status) 3F 00"]
            XCTAssertEqual(play(fingers, expecting: expected.count), expected, "deck \(deck)")

            // BEAT SYNC sends its note on and off together when let go, like the synthesiser's own
            // tap, so that tap is not told apart here: SHIFT + BEAT SYNC, once or twice, in between.
            let sync = playTimed([hold("d\(deck).shift", 0, 0.6), hold("d\(deck).sync", 0.2, 0.4)], expecting: 4).map(\.text)
            let pair = ["\(status) 60 7F", "\(status) 60 00"]
            XCTAssertTrue(sync == ["\(status) 3F 7F"] + pair + ["\(status) 3F 00"]
                          || sync == ["\(status) 3F 7F"] + pair + pair + ["\(status) 3F 00"], "SHIFT + BEAT SYNC: \(sync)")
            assertNothingStuck()
        }
    }

    /// Either SHIFT shifts the mixer and effect buttons and the BROWSE encoder, while it is held.
    func testShiftHeldWhileMixerAndEffectButtonsArePressed() {
        let buttons: [(id: String, status: String, shifted: String)] = [
            ("load1", "96", "68"), ("load2", "96", "7A"), ("smartCFX", "96", "08"),
            ("fx.select", "94", "64"), ("fx.left", "94", "66"), ("fx.right", "94", "6B"), ("fx.on", "94", "43"),
        ]
        for (deck, status) in [(1, "90"), (2, "91")] {
            // The buttons one by one, then the encoder turned: SHIFT + BROWSE steps only.
            let turned = end(buttons.count, from: 0.2)
            let fingers = [hold("d\(deck).shift", 0, turned + 0.6)] + oneByOne(buttons.map(\.id), from: 0.2)
                + [slide("browse", turned, turned + 0.4, from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.9))]
            var expected = ["\(status) 3F 7F"]
            for button in buttons { expected += ["\(button.status) \(button.shifted) 7F", "\(button.status) \(button.shifted) 00"] }
            let got = play(fingers, expecting: expected.count + 2)
            XCTAssertEqual(Array(got.prefix(expected.count)), expected, "SHIFT \(deck)")
            var steps = Array(got.dropFirst(expected.count).dropLast())
            // The synthesiser's own tap on the encoder is a press of it, with SHIFT.
            if steps.prefix(2) == ["96 42 7F", "96 42 00"] { steps.removeFirst(2) }
            XCTAssertTrue(!steps.isEmpty && steps.allSatisfy { $0 == "B6 64 01" }, "browse: \(steps.prefix(3))")
            XCTAssertEqual(got.last, "\(status) 3F 00")

            // The encoder pressed: its press sends on and off together, like the synthesiser's tap.
            let press = playTimed([hold("d\(deck).shift", 0, 0.6), hold("browse", 0.2, 0.4)], expecting: 4).map(\.text)
            let pair = ["96 42 7F", "96 42 00"]
            XCTAssertTrue(press == ["\(status) 3F 7F"] + pair + ["\(status) 3F 00"]
                          || press == ["\(status) 3F 7F"] + pair + pair + ["\(status) 3F 00"], "SHIFT + BROWSE press: \(press)")
            assertNothingStuck()
        }
    }

    /// SHIFT held, a second mode chosen, its pads played with SHIFT, then without.
    func testShiftHeldSelectsTheSecondModeAndShiftsThePads() {
        for (deck, button, plain, shifted) in [(1, "90", "97", "98"), (2, "91", "99", "9A")] {
            let ids = ["d\(deck).mode.beatJump"] + (1...8).map { "d\(deck).pad\($0)" }
            var expected = ["\(button) 3F 7F", "\(button) 6D 7F", "\(button) 6D 00"]
            var after: [(id: String, status: String, note: String)] = []
            for pad in 1...8 {
                let note = String(format: "%02X", 0x60 + pad - 1)
                expected += ["\(shifted) \(note) 7F", "\(shifted) \(note) 00"]
                after.append(("d\(deck).pad\(pad)", plain, note))
            }
            expected.append("\(button) 3F 00")
            let fingers = [hold("d\(deck).shift", 0, end(ids.count, from: 0.2))] + oneByOne(ids, from: 0.2)
            XCTAssertEqual(play(fingers, expecting: expected.count), expected, "deck \(deck)")
            let lights = ["hotCue", "padFX1", "beatJump", "sampler"].map { "d\(deck).mode.\($0)" }
            expectLights(lights, ["d\(deck).mode.beatJump": "blinking"], "BEAT LOOP on deck \(deck)")
            assertTaps(after, "deck \(deck) pads once SHIFT is up")
            // The plain mode again, for the next check.
            assertTap("d\(deck).mode.hotCue", button, "1B")
        }
        assertNothingStuck()
    }

    /// SHIFT pressed and let go while a control is held changes nothing for that control: it
    /// releases the note it pressed.
    func testAHeldControlKeepsItsNoteWhileShiftComesAndGoes() {
        let controls: [(id: String, plain: String)] = [
            ("d1.pad1", "97 00"), ("d1.play", "90 0B"), ("d1.cue", "90 0C"), ("load2", "96 47"), ("fx.on", "94 47"),
            ("d1.mode.sampler", "90 22"),
        ]
        for control in controls {
            XCTAssertEqual(play([hold(control.id, 0, 0.6), hold("d1.shift", 0.2, 0.2 + rest)], expecting: 4),
                           ["\(control.plain) 7F", "90 3F 7F", "90 3F 00", "\(control.plain) 00"], control.id)
        }
        assertTap("d1.mode.hotCue", "90", "1B")
        assertNothingStuck()
    }

    /// Both SHIFT buttons held together: each deck is shifted, and a mixer button is shifted once.
    func testBothShiftsHeldTogether() {
        let ids = ["d1.play", "d2.play", "load1", "d1.pad2", "d2.pad2"]
        let last = end(ids.count, from: 0.2)
        let got = play([hold("d1.shift", 0, last), hold("d2.shift", 0, last)] + oneByOne(ids, from: 0.2), expecting: 14)
        XCTAssertEqual(Set(got.prefix(2)), ["90 3F 7F", "91 3F 7F"], "both go down")
        XCTAssertEqual(Array(got.dropFirst(2).dropLast(2)),
                       ["90 0E 7F", "90 0E 00", "91 0E 7F", "91 0E 00", "96 68 7F", "96 68 00", "98 01 7F", "98 01 00",
                        "9A 01 7F", "9A 01 00"])
        XCTAssertEqual(Set(got.suffix(2)), ["90 3F 00", "91 3F 00"], "both come up")
        XCTAssertEqual(got.count, 14)
        // SHIFT 1 comes and goes while SHIFT 2 stays down: the mixer stays shifted, deck 1 does not.
        let one = play([hold("d2.shift", 0, end(3, from: 0.2))] + oneByOne(["d1.shift", "load1", "d1.play"], from: 0.2), expecting: 8)
        XCTAssertEqual(one, ["91 3F 7F", "90 3F 7F", "90 3F 00", "96 68 7F", "96 68 00", "90 0B 7F", "90 0B 00", "91 3F 00"])
        assertNothingStuck()
    }

    // MARK: - Pads together

    /// A held pad is let go after another finger has come and gone.
    func testAPadHeldWhileOtherFingersComeAndGo() {
        XCTAssertEqual(play([hold("d1.pad1", 0, 0.6), hold("d1.pad2", 0.2, 0.2 + rest)], expecting: 4),
                       ["97 00 7F", "97 01 7F", "97 01 00", "97 00 00"])
        // Across the decks, a pad and then a button.
        XCTAssertEqual(play([hold("d1.pad5", 0, end(2, from: 0.2))] + oneByOne(["d2.pad5", "d1.cue"], from: 0.2), expecting: 6),
                       ["97 04 7F", "99 04 7F", "99 04 00", "90 0C 7F", "90 0C 00", "97 04 00"])
        // Two pads held while a third and a fourth are played.
        let last = end(2, from: 0.2)
        let got = play([hold("d1.pad1", 0, last), hold("d2.pad1", 0, last)] + oneByOne(["d1.pad2", "d2.pad2"], from: 0.2),
                       expecting: 8)
        XCTAssertEqual(Set(got.prefix(2)), ["97 00 7F", "99 00 7F"])
        XCTAssertEqual(Array(got.dropFirst(2).dropLast(2)), ["97 01 7F", "97 01 00", "99 01 7F", "99 01 00"])
        XCTAssertEqual(Set(got.suffix(2)), ["97 00 00", "99 00 00"])
        XCTAssertEqual(got.count, 8)
        assertNothingStuck()
    }

    /// Fingers landing in the same instant: every pad sounds and every pad stops.
    func testPadsHitInTheSameInstant() {
        let two = play([hold("d1.pad3", 0, 0.2), hold("d1.pad4", 0, 0.2)], expecting: 4)
        XCTAssertEqual(Set(two.prefix(2)), ["97 02 7F", "97 03 7F"])
        XCTAssertEqual(Set(two.suffix(2)), ["97 02 00", "97 03 00"])
        XCTAssertEqual(two.count, 4)
        // Five fingers, the most the simulator plays: three pads of deck 1, one of deck 2 and PLAY.
        let keys = ["97 04", "97 05", "97 06", "99 00", "91 0B"]
        let five = play(["d1.pad5", "d1.pad6", "d1.pad7", "d2.pad1", "d2.play"].map { hold($0, 0, 0.4) }, expecting: 10)
        XCTAssertEqual(Set(five.prefix(5)), Set(keys.map { "\($0) 7F" }), "all five down")
        XCTAssertEqual(Set(five.suffix(5)), Set(keys.map { "\($0) 00" }), "all five up")
        XCTAssertEqual(five.count, 10)
        assertNothingStuck()
    }

    /// Two fingers on one pad are one press: a second finger coming and going sends nothing, and
    /// the note stays on until the pad is free.
    func testTwoFingersOnOnePadAreOnePress() {
        let left = CGVector(dx: 0.25, dy: 0.5), right = CGVector(dx: 0.75, dy: 0.5)
        let got = playTimed([hold("d1.pad1", 0, 0.7, at: left), hold("d1.pad1", 0.2, 0.4, at: right)], expecting: 2)
        XCTAssertEqual(got.map(\.text), ["97 00 7F", "97 00 00"])
        XCTAssertGreaterThan((got.last?.time ?? 0) - (got.first?.time ?? 0), 0.6, "held by the first finger throughout")
        // Both at once, on the same pad.
        XCTAssertEqual(play([hold("d1.pad2", 0, 0.3, at: left), hold("d1.pad2", 0, 0.3, at: right)], expecting: 2),
                       ["97 01 7F", "97 01 00"])
        assertNothingStuck()
    }

    // MARK: - Faders, knobs and jogs with other fingers

    /// A pad held while a channel fader and an EQ knob move under two more fingers.
    func testPadHeldWhileAFaderAndAKnobMove() {
        fadersToTheTop()
        let from = CGVector(dx: 0.5, dy: 0.2), to = CGVector(dx: 0.5, dy: 0.6)
        let got = play([hold("d1.pad1", 0, 0.7), slide("d1.volume", 0, 0.7, from: from, to: to),
                        slide("d1.eqHi", 0, 0.7, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))],
                       expecting: 6)
        XCTAssertEqual(got.first, "97 00 7F", "the pad goes down first")
        XCTAssertEqual(got.last, "97 00 00", "and comes up last")
        let moves = Array(got.dropFirst().dropLast())
        XCTAssertTrue(moves.allSatisfy { m in ["B0 13 ", "B0 33 ", "B0 07 ", "B0 27 "].contains { m.hasPrefix($0) } },
                      "only the fader and the knob: \(moves.prefix(4))")
        assertPairs(moves)
        let volume = values14(moves, "B0", 0x13), knob = values14(moves, "B0", 0x07)
        XCTAssertEqual(volume, volume.sorted(by: >), "the fader only goes down")
        XCTAssertEqual(knob, knob.sorted(), "the knob only goes up")
        XCTAssertEqual(Double(volume.last ?? -1), Double(faderValue("d1.volume", start: 1, from: from, to: to)),
                       accuracy: Double(onePoint("d1.volume")), "the fader ends where the finger did")
        XCTAssertGreaterThan(knob.last ?? 0, 0x2000)
        // Both moved at the same time: their messages are mixed.
        let firstKnob = moves.firstIndex { $0.hasPrefix("B0 07 ") } ?? 0, lastVolume = moves.lastIndex { $0.hasPrefix("B0 13 ") } ?? 0
        XCTAssertLessThan(firstKnob, lastVolume, "mixed")
        assertNothingStuck()
    }

    /// A channel fader on each deck and the crossfader, three fingers moving together.
    func testAFaderOnEachDeckAndTheCrossfaderMoveTogether() {
        fadersToTheTop()
        let from = CGVector(dx: 0.5, dy: 0.15), to1 = CGVector(dx: 0.5, dy: 0.75), to2 = CGVector(dx: 0.5, dy: 0.45)
        let got = play([slide("d1.volume", 0, 0.6, from: from, to: to1), slide("d2.volume", 0, 0.6, from: from, to: to2),
                        slide("crossfader", 0, 0.6, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.8, dy: 0.5))],
                       expecting: 6)
        XCTAssertTrue(got.allSatisfy { m in ["B0 13 ", "B0 33 ", "B1 13 ", "B1 33 ", "B6 1F ", "B6 3F "].contains { m.hasPrefix($0) } },
                      "only the three faders: \(got.prefix(4))")
        assertPairs(got)
        let one = values14(got, "B0", 0x13), two = values14(got, "B1", 0x13), cross = values14(got, "B6", 0x1F)
        XCTAssertEqual(one, one.sorted(by: >), "fader 1 only goes down")
        XCTAssertEqual(two, two.sorted(by: >), "fader 2 only goes down")
        XCTAssertEqual(cross, cross.sorted(), "the crossfader only goes right")
        XCTAssertEqual(Double(one.last ?? -1), Double(faderValue("d1.volume", start: 1, from: from, to: to1)),
                       accuracy: Double(onePoint("d1.volume")), "fader 1 ends where its finger did")
        XCTAssertEqual(Double(two.last ?? -1), Double(faderValue("d2.volume", start: 1, from: from, to: to2)),
                       accuracy: Double(onePoint("d2.volume")), "fader 2 ends where its finger did")
        XCTAssertGreaterThan(cross.last ?? 0, 0x2000)
        // Together, not one after the other.
        let firstTwo = got.firstIndex { $0.hasPrefix("B1 13 ") } ?? 0, lastOne = got.lastIndex { $0.hasPrefix("B0 13 ") } ?? 0
        XCTAssertLessThan(firstTwo, lastOne, "mixed")
        assertNothingStuck()
    }

    /// Three fingers swiping sideways or pinching are iPadOS's undo, copy and paste. On the pads
    /// they are three pads played: each sounds, each stops, and the app stays as it is.
    func testThreeFingersSwipingAndPinchingAreJustPads() {
        let left = CGVector(dx: 0.2, dy: 0.5), right = CGVector(dx: 0.8, dy: 0.5), mid = CGVector(dx: 0.5, dy: 0.5)
        let pads = ["d1.pad1", "d1.pad2", "d1.pad3"], keys = ["97 00", "97 01", "97 02"]
        for (name, fingers) in [
            ("swipe left", pads.map { slide($0, 0, 0.25, from: right, to: left) }),
            ("swipe right", pads.map { slide($0, 0, 0.25, from: left, to: right) }),
            ("pinch", [slide("d1.pad1", 0, 0.3, from: left, to: right), slide("d1.pad2", 0, 0.3, from: mid, to: mid),
                       slide("d1.pad3", 0, 0.3, from: right, to: left)]),
        ] {
            let got = play(fingers, expecting: 6)
            XCTAssertEqual(got.filter { $0.hasSuffix("7F") }.sorted(), keys.map { "\($0) 7F" }, "three fingers, \(name): pressed")
            XCTAssertEqual(got.filter { $0.hasSuffix("00") }.sorted(), keys.map { "\($0) 00" }, "three fingers, \(name): released")
            XCTAssertEqual(app.state, .runningForeground, "three fingers, \(name)")
            XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "three fingers, \(name): the app shrank")
        }
        assertNothingStuck()
    }

    /// One swipe in from the bottom edge, as a hand resting on the pads slips. The app asks iPadOS
    /// to wait for a second swipe, and it does stay open and full screen. But on an iPad (26.0.1)
    /// the Dock still rises over the bottom middle of the board, and the next touch there goes to
    /// the Dock: seen with PLAY of deck 2. No app can stop that; Guided Access can. A touch
    /// elsewhere sends the Dock away, after which every control works again.
    func testOneSwipeFromTheBottomEdgeStaysInTheApp() {
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let size = app.frame.size
        origin.withOffset(CGVector(dx: size.width * 0.3, dy: size.height - 1))
            .press(forDuration: 0.02, thenDragTo: origin.withOffset(CGVector(dx: size.width * 0.3, dy: size.height * 0.75)),
                   withVelocity: .fast, thenHoldForDuration: 0)
        Thread.sleep(forTimeInterval: 1.5)
        XCTAssertEqual(app.state, .runningForeground, "one swipe from the bottom edge left the app")
        XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "one swipe from the bottom edge shrank the app")
        tap("d1.jog")  // sends the Dock away, if it rose
        Thread.sleep(forTimeInterval: 1)
        _ = bridge.drain()
        assertNothingStuck()
    }

    /// Four and five fingers moving together are also iPadOS's own gestures: a swipe up goes to the
    /// home screen, a pinch closes the app. The four faders pushed up at once, then five fingers
    /// drawn together on faders, must stay with the app and move every control.
    /// No app can switch those gestures off: it takes Settings > Multitasking & Gestures > Four &
    /// Five Finger Gestures. With them on, this fails on an iPad (26.0.1) and in the simulator
    /// (26.5) alike: the faders stop and the app shrinks away. So it runs only when told that they
    /// are off (FLXPAD_GESTURES_OFF=1), to prove that the setting is enough.
    func testFourAndFiveFingersMovingTogetherStayInTheApp() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_GESTURES_OFF"] == "1",
                          "iPadOS's four and five finger gestures are on unless switched off in Settings")
        let down = CGVector(dx: 0.5, dy: 0.8), up = CGVector(dx: 0.5, dy: 0.2)
        for id in ["d1.tempo", "d1.volume", "d2.volume", "d2.tempo"] {  // each has room to go up
            touch([slide(id, 0, 0.3, from: up, to: down)])
        }
        _ = bridge.drain()
        let four = play([slide("d1.tempo", 0, 0.5, from: down, to: up), slide("d1.volume", 0, 0.5, from: down, to: up),
                         slide("d2.volume", 0, 0.5, from: down, to: up), slide("d2.tempo", 0, 0.5, from: down, to: up)],
                        expecting: 8)
        for prefix in ["B0 00 ", "B0 13 ", "B1 13 ", "B1 00 "] {
            XCTAssertTrue(four.contains { $0.hasPrefix(prefix) }, "four fingers swiping up: \(prefix) moved")
        }
        XCTAssertEqual(app.state, .runningForeground, "four fingers swiping up left the app")
        XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "four fingers swiping up shrank the app")

        // Five fingers closing in on the middle of the screen: iPadOS's pinch to the home screen.
        let five = play([slide("d1.tempo", 0, 0.5, from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.6)),
                         slide("d2.tempo", 0, 0.5, from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.6)),
                         slide("d1.volume", 0, 0.5, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.4)),
                         slide("d2.volume", 0, 0.5, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.4)),
                         slide("crossfader", 0, 0.5, from: CGVector(dx: 0.2, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.5))],
                        expecting: 10)
        for prefix in ["B0 00 ", "B0 13 ", "B1 13 ", "B1 00 ", "B6 1F "] {
            XCTAssertTrue(five.contains { $0.hasPrefix(prefix) }, "five fingers pinching: \(prefix) moved")
        }
        XCTAssertEqual(app.state, .runningForeground, "five fingers pinching left the app")
        XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "five fingers pinching shrank the app")
        _ = bridge.drain()
    }

    /// Both platters turned at once, deck 1 forwards and deck 2 backwards, a quarter turn each.
    func testBothJogsTurnedAtOnce() {
        let got = play([turn("d1.jog", 0, 0.6, radius: 0.5, turns: 0.25), turn("d2.jog", 0, 0.6, radius: 0.5, turns: -0.25)],
                       expecting: 6)
        for (status, cc, forward) in [("90", "B0", true), ("91", "B1", false)] {
            let mine = got.filter { $0.hasPrefix(status) || $0.hasPrefix(cc) }
            XCTAssertEqual(mine.first, "\(status) 36 7F", "touch")
            XCTAssertEqual(mine.last, "\(status) 36 00", "release")
            let ticks = mine.dropFirst().dropLast()
            XCTAssertTrue(!ticks.isEmpty && ticks.allSatisfy { $0.hasPrefix("\(cc) 22 ") }, "platter ticks only: \(mine.prefix(3))")
            let sum = ticks.reduce(0) { $0 + Int($1.suffix(2), radix: 16)! - 64 }
            XCTAssertEqual(Double(sum), forward ? 180 : -180, accuracy: 2, "a quarter of 720 ticks")
            XCTAssertTrue(ticks.allSatisfy { (Int($0.suffix(2), radix: 16)! > 64) == forward }, "one direction")
        }
        XCTAssertEqual(got.filter { !$0.hasPrefix("9") && !$0.hasPrefix("B") }, [])
        let firstTwo = got.firstIndex { $0.hasPrefix("B1 22 ") } ?? 0, lastOne = got.lastIndex { $0.hasPrefix("B0 22 ") } ?? 0
        XCTAssertLessThan(firstTwo, lastOne, "mixed")
        assertNothingStuck()
    }

    /// SHIFT held while the platter turns is a search (touch 67, CC 29). A jog's ring bends while
    /// a pad is held on the other deck.
    func testJogWithShiftHeldAndWithAPadHeld() {
        let got = play([hold("d1.shift", 0, 1.0), turn("d1.jog", 0.2, 0.8, radius: 0.5, turns: 0.25)], expecting: 5)
        XCTAssertEqual(Array(got.prefix(2)), ["90 3F 7F", "90 67 7F"])
        XCTAssertEqual(Array(got.suffix(2)), ["90 67 00", "90 3F 00"])
        let search = got.dropFirst(2).dropLast(2)
        XCTAssertTrue(!search.isEmpty && search.allSatisfy { $0.hasPrefix("B0 29 ") }, "search ticks only: \(got.prefix(4))")
        XCTAssertEqual(Double(search.reduce(0) { $0 + Int($1.suffix(2), radix: 16)! - 64 }), 180, accuracy: 2)

        let bend = play([hold("d2.pad1", 0, 1.0), turn("d1.jog", 0.2, 0.8, radius: 0.9, turns: -0.2)], expecting: 3)
        XCTAssertEqual(bend.first, "99 00 7F")
        XCTAssertEqual(bend.last, "99 00 00")
        let ring = bend.dropFirst().dropLast()
        XCTAssertTrue(!ring.isEmpty && ring.allSatisfy { $0.hasPrefix("B0 21 ") && Int($0.suffix(2), radix: 16)! < 64 },
                      "ring ticks backwards, no touch: \(bend.prefix(3))")
        assertNothingStuck()
    }
}
