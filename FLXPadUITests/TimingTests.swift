import XCTest

/// How long the app takes from a touch to its MIDI message, and what fast movements send.
/// The app is asked (FLXPAD_TOUCH_TIMING) to say, before each message, how long ago the touch that
/// caused it happened: the time UIKit stamps on the touch against the clock when the message is
/// handed to CoreMIDI and to the bridge link.
final class TimingTests: AppTestCase {
    override var latchShift: Bool { false }
    override var touchTiming: Bool { true }
    override class var sharesLaunch: Bool { true } // no test leaves a mode, a latch or a light behind

    /// Limits for the simulator, where a touch waits for the next screen frame (1/60 s) before the
    /// app sees it, on a Mac that is running other tests.
    private let medianLimit = 0.040, worstLimit = 0.150

    /// The screen's frames in a second: the app hears of a moving finger once per frame.
    private let framesPerSecond = 60.0

    /// Plays one finger and returns how long that took.
    private func timed(_ finger: Finger, line: UInt = #line) -> TimeInterval {
        let start = Date()
        touch([finger], line: line)
        return Date().timeIntervalSince(start)
    }

    private func report(_ name: String, _ delays: [TimeInterval], line: UInt = #line) {
        let sorted = delays.sorted()
        guard let worst = sorted.last else { return XCTFail("\(name): nothing timed", line: line) }
        let median = sorted[sorted.count / 2]
        print(String(format: "TIMING %@: %d messages, median %.2f ms, worst %.2f ms", name, sorted.count, median * 1000, worst * 1000))
        XCTAssertLessThan(median, medianLimit, "\(name): median delay", line: line)
        XCTAssertLessThan(worst, worstLimit, "\(name): worst delay", line: line)
    }

    /// The delays of the messages, all of which must have been caused by a touch.
    private func delays(_ messages: [FakeBridge.Message], _ name: String, line: UInt = #line) -> [TimeInterval] {
        XCTAssertTrue(messages.allSatisfy { $0.delay != nil }, "\(name): every message is timed", line: line)
        return messages.compactMap(\.delay)
    }

    func testDelayFromTouchToMessageForPadsPlayAndJog() {
        var pads: [TimeInterval] = [], play: [TimeInterval] = []
        for round in 1...3 {
            tap((1...8).map { "d1.pad\($0)" })
            let got = bridge.drainTimed(16)
            XCTAssertEqual(got.count, 16, "pads, round \(round)")
            pads += delays(got, "pads")
            tap(["d1.play", "d2.play", "d1.play", "d2.play"])
            let taps = bridge.drainTimed(8)
            XCTAssertEqual(taps.map(\.text), ["90 0B 7F", "90 0B 00", "91 0B 7F", "91 0B 00", "90 0B 7F", "90 0B 00",
                                              "91 0B 7F", "91 0B 00"], "PLAY, round \(round)")
            play += delays(taps, "PLAY")
        }
        report("pads", pads)
        report("PLAY", play)

        touch([turn("d1.jog", 0, 1.0, radius: 0.5, turns: 0.5)])
        let jog = bridge.drainTimed(3)
        XCTAssertEqual(jog.first?.text, "90 36 7F")
        XCTAssertEqual(jog.last?.text, "90 36 00")
        let ticks = jog.dropFirst().dropLast()
        XCTAssertGreaterThan(ticks.count, 20, "about one message per move of the finger")
        report("jog touch", delays([jog[0]], "jog touch"))
        report("jog ticks", delays(Array(ticks), "jog ticks"))
    }

    /// A message that no touch caused carries no delay: the report is about touches only.
    func testOnlyTouchesAreTimed() {
        press("d1.sync", for: 1.5) // the long-press note is sent by a timer, its release by the finger
        let got = bridge.drainTimed(2)
        XCTAssertEqual(got.map(\.text), ["90 5C 7F", "90 5C 00"])
        XCTAssertNil(got.first?.delay, "sent by the timer")
        XCTAssertNotNil(got.last?.delay, "sent by the finger lifting")
    }

    /// A fast spin of the platter: every tick of the turn is sent, in few messages.
    func testFastJogSpinSendsTheWholeTurn() {
        for (turns, seconds) in [(1.5, 0.6), (-1.5, 0.6), (3.0, 1.0)] {
            let took = timed(turn("d1.jog", 0, seconds + 0.08, radius: 0.5, turns: turns))
            let got = bridge.drain(3)
            XCTAssertEqual(got.first, "90 36 7F")
            XCTAssertEqual(got.last, "90 36 00")
            let ticks = got.dropFirst().dropLast()
            XCTAssertTrue(ticks.allSatisfy { $0.hasPrefix("B0 22 ") }, "platter ticks only: \(got.prefix(3))")
            let steps = ticks.map { Int($0.suffix(2), radix: 16)! - 64 }
            XCTAssertTrue(steps.allSatisfy { $0 != 0 && ($0 > 0) == (turns > 0) }, "one direction, no empty message")
            XCTAssertEqual(Double(steps.reduce(0, +)), turns * 720, accuracy: 2, "\(turns) turns of 720 ticks")
            // One message for each frame the finger moved in, or two where a frame came late and
            // its step is more than the 63 ticks one message holds.
            let split = steps.filter { abs($0) == 63 }.count
            XCTAssertLessThanOrEqual(Double(ticks.count - split), took * framesPerSecond + 2, "no more than one a frame")
            XCTAssertGreaterThanOrEqual(Double(ticks.count), seconds * framesPerSecond / 4, "and not thinned out")
        }
    }

    /// A fast sweep of a fader: few messages, and the last one is where the finger stopped.
    func testFastFaderSweepEndsWhereTheFingerDid() {
        let travel = Double(frame("d1.volume").height) - 14 - 32 // height less label and thumb, see FaderView
        drag("d1.volume", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: -1)) // to the top, wherever it was
        _ = bridge.drain()
        let top = CGVector(dx: 0.5, dy: 0.1)
        /// Sweeps the channel fader and returns its messages, checked for pairing and number.
        func sweep(from: CGVector, to: CGVector, seconds: TimeInterval, line: UInt = #line) -> [String] {
            let took = timed(slide("d1.volume", 0, seconds + 0.08, from: from, to: to), line: line)
            let got = bridge.drain(2)
            XCTAssertTrue(got.allSatisfy { $0.hasPrefix("B0 13 ") || $0.hasPrefix("B0 33 ") }, "\(got.prefix(4))", line: line)
            XCTAssertEqual(got.count % 2, 0, line: line)
            for i in stride(from: 0, to: got.count - 1, by: 2) {
                XCTAssertTrue(got[i].hasPrefix("B0 13 ") && got[i + 1].hasPrefix("B0 33 "), "MSB then LSB", line: line)
            }
            XCTAssertLessThanOrEqual(Double(got.count / 2), took * framesPerSecond + 2, "no more than one a frame", line: line)
            XCTAssertGreaterThanOrEqual(got.count / 2, 2, "and not just the end", line: line)
            return got
        }
        // Half of the way down in a fifth of a second, from the top stop.
        let half = CGVector(dx: 0.5, dy: 0.1 + travel / 2 / Double(frame("d1.volume").height))
        let down = sweep(from: top, to: half, seconds: 0.2)
        XCTAssertEqual(Double(value14(down, "B0", 0x13) ?? -1), 8191.5, accuracy: 16383 / travel + 1, "half way")
        // Past the bottom: exactly zero.
        let bottom = sweep(from: half, to: CGVector(dx: 0.5, dy: 1.5), seconds: 0.2)
        XCTAssertEqual(Array(bottom.suffix(2)), ["B0 13 00", "B0 33 00"], "the bottom stop")
        // Past the top: exactly full.
        let full = sweep(from: CGVector(dx: 0.5, dy: 0.9), to: CGVector(dx: 0.5, dy: -1.0), seconds: 0.2)
        XCTAssertEqual(Array(full.suffix(2)), ["B0 13 7F", "B0 33 7F"], "the top stop")
        // The crossfader, end to end and back to an exact end.
        touch([slide("crossfader", 0, 0.2, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 1.5, dy: 0.5))])
        XCTAssertEqual(Array(bridge.drain(2).suffix(2)), ["B6 1F 7F", "B6 3F 7F"], "crossfader right")
        touch([slide("crossfader", 0, 0.2, from: CGVector(dx: 0.9, dy: 0.5), to: CGVector(dx: -1.0, dy: 0.5))])
        XCTAssertEqual(Array(bridge.drain(2).suffix(2)), ["B6 1F 00", "B6 3F 00"], "crossfader left")
    }
}
