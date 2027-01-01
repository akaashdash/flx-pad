import SwiftUI
import XCTest
@testable import FLXPad

/// The whole control surface, built inside the test and played by handing touches straight to its
/// controls. This covers the finger patterns the simulator's event synthesiser cannot play
/// (FLXPadUITests/TouchTests has the others, as real touch events): a finger that lifts before
/// one that came later, more than five fingers, and touches the system cancels.
final class SurfaceTests: XCTestCase {
    private final class Finger: UITouch {
        var point = CGPoint.zero
        override func location(in view: UIView?) -> CGPoint { point }
        override var tapCount: Int { 1 }
    }

    private var window: UIWindow!
    private var sent: [String] = []

    override func setUpWithError() throws {
        setenv("FLXPAD_LATCH_SHIFT", "0", 1) // SHIFT held, as on an iPad
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        window = UIWindow(windowScene: scene)
        window.frame = CGRect(x: 0, y: 0, width: 1180, height: 820)
        window.rootViewController = UIHostingController(rootView: ContentView())
        window.isHidden = false
        window.layoutIfNeeded()
        RunLoop.main.run(until: Date().addingTimeInterval(0.2))
        decks.forEach { $0.shift = false; $0.padMode = .hotCue }
        fxSelect = .ch1
        MIDI.shared.onSend = { [weak self] in self?.sent.append(String(format: "%02X %02X %02X", $0, $1, $2)) }
    }

    override func tearDown() {
        MIDI.shared.onSend = nil
        window.isHidden = true
        window = nil
        unsetenv("FLXPAD_LATCH_SHIFT")
    }

    private func control(_ id: String, file: StaticString = #filePath, line: UInt = #line) -> UIView {
        func find(_ view: UIView) -> UIView? {
            view.accessibilityIdentifier == id ? view : view.subviews.lazy.compactMap(find).first
        }
        guard let found = find(window) else {
            XCTFail("\(id) is not in the window", file: file, line: line)
            return UIView()
        }
        return found
    }

    /// Fingers by name, so a test reads as a list of what each one does.
    private var fingers: [String: Finger] = [:]

    private func down(_ id: String, finger: String? = nil) {
        let touch = Finger()
        fingers[finger ?? id] = touch
        control(id).touchesBegan([touch], with: nil)
    }

    private func up(_ id: String, finger: String? = nil) {
        guard let touch = fingers.removeValue(forKey: finger ?? id) else { return XCTFail("\(id) is not down") }
        control(id).touchesEnded([touch], with: nil)
    }

    private func cancel(_ id: String) {
        guard let touch = fingers.removeValue(forKey: id) else { return XCTFail("\(id) is not down") }
        control(id).touchesCancelled([touch], with: nil)
    }

    /// What was sent since the last call.
    private func drain() -> [String] {
        defer { sent = [] }
        return sent
    }

    /// Nothing is left held: SHIFT is up and the buttons send their plain notes.
    private func assertNothingStuck(line: UInt = #line) {
        XCTAssertFalse(anyShift, "SHIFT is up", line: line)
        for id in ["d1.play", "d2.play", "d1.pad1", "load1"] { down(id); up(id) }
        XCTAssertEqual(drain(), ["90 0B 7F", "90 0B 00", "91 0B 7F", "91 0B 00", "97 00 7F", "97 00 00", "96 46 7F", "96 46 00"],
                       "nothing stuck", line: line)
    }

    func testTheSurfaceIsTheAppsAndShiftIsHeld() {
        for id in ["d1.shift", "d2.shift", "d1.jog", "d2.jog", "d1.pad1", "d2.pad8", "crossfader", "fx.on", "browse"] {
            XCTAssertGreaterThan(control(id).bounds.width, 0, id)
        }
        down("d1.shift")
        XCTAssertTrue(decks[0].shift)
        up("d1.shift")
        XCTAssertFalse(decks[0].shift)
        XCTAssertEqual(drain(), ["90 3F 7F", "90 3F 00"])
        assertNothingStuck()
    }

    /// A control releases the note it pressed, whatever SHIFT does while it is held.
    func testAControlReleasesTheNoteItPressedWhateverShiftDoesMeanwhile() {
        let controls: [(id: String, plain: String, shifted: String)] = [
            ("d1.pad1", "97 00", "98 00"), ("d1.play", "90 0B", "90 0E"), ("d1.cue", "90 0C", "90 48"),
            ("d1.loopIn", "90 10", "90 4C"), ("d1.headphones", "90 54", "90 68"), ("load2", "96 47", "96 7A"),
            ("smartCFX", "96 00", "96 08"), ("fx.on", "94 47", "94 43"), ("d1.mode.sampler", "90 22", "90 6F"),
        ]
        for control in controls {
            // SHIFT down, control down, SHIFT up, control up.
            down("d1.shift"); down(control.id); up("d1.shift"); up(control.id)
            XCTAssertEqual(drain(), ["90 3F 7F", "\(control.shifted) 7F", "90 3F 00", "\(control.shifted) 00"],
                           "\(control.id): SHIFT lifts first")
            // Control down, SHIFT down, control up, SHIFT up.
            down(control.id); down("d1.shift"); up(control.id); up("d1.shift")
            XCTAssertEqual(drain(), ["\(control.plain) 7F", "90 3F 7F", "\(control.plain) 00", "90 3F 00"],
                           "\(control.id): SHIFT comes later")
        }
        down("d1.mode.hotCue"); up("d1.mode.hotCue")
        XCTAssertEqual(drain(), ["90 1B 7F", "90 1B 00"])
        assertNothingStuck()
    }

    /// BEAT SYNC decides at the press whether it is shifted, and sends when let go.
    func testSyncPressedWithShiftIsShiftedEvenIfShiftLiftsFirst() {
        down("d2.shift"); down("d2.sync"); up("d2.shift"); up("d2.sync")
        XCTAssertEqual(drain(), ["91 3F 7F", "91 3F 00", "91 60 7F", "91 60 00"])
        down("d2.sync"); down("d2.shift"); up("d2.sync"); up("d2.shift")
        XCTAssertEqual(drain(), ["91 3F 7F", "91 58 7F", "91 58 00", "91 3F 00"])
        assertNothingStuck()
    }

    /// Two pads: the first one down is the first one up.
    func testTwoPadsLetGoInTheOrderTheyWerePressed() {
        down("d1.pad1"); down("d1.pad2"); up("d1.pad1"); up("d1.pad2")
        XCTAssertEqual(drain(), ["97 00 7F", "97 01 7F", "97 00 00", "97 01 00"])
        assertNothingStuck()
    }

    /// All eight pads of a deck held at once, then ten fingers over both decks.
    func testEightAndTenFingers() {
        for (deck, status) in [(1, "97"), (2, "99")] {
            for pad in 1...8 { down("d\(deck).pad\(pad)") }
            for pad in (1...8).reversed() { up("d\(deck).pad\(pad)") }
            XCTAssertEqual(drain(), (0..<8).map { "\(status) 0\($0) 7F" } + (0..<8).reversed().map { "\(status) 0\($0) 00" },
                           "deck \(deck)")
        }
        let ten = (1...4).flatMap { [("d1.pad\($0)", "97 0\($0 - 1)"), ("d2.pad\($0)", "99 0\($0 - 1)")] }
            + [("d1.play", "90 0B"), ("d2.play", "91 0B")]
        ten.forEach { down($0.0) }
        ten.forEach { up($0.0) } // in the order they went down
        XCTAssertEqual(drain(), ten.map { "\($0.1) 7F" } + ten.map { "\($0.1) 00" })
        assertNothingStuck()
    }

    /// One SHIFT let go while the other is held: the mixer stays shifted, that deck does not.
    func testOneOfTwoShiftsLetGo() {
        down("d1.shift"); down("d2.shift"); up("d1.shift")
        down("load1"); up("load1"); down("d1.play"); up("d1.play"); down("d2.play"); up("d2.play")
        up("d2.shift")
        XCTAssertEqual(drain(), ["90 3F 7F", "91 3F 7F", "90 3F 00", "96 68 7F", "96 68 00", "90 0B 7F", "90 0B 00",
                                 "91 0E 7F", "91 0E 00", "91 3F 00"])
        assertNothingStuck()
    }

    /// Two fingers on one pad: the note stays on until the second one lifts too.
    func testAPadIsLetGoByItsLastFinger() {
        down("d1.pad3", finger: "first"); down("d1.pad3", finger: "second"); up("d1.pad3", finger: "first")
        XCTAssertEqual(drain(), ["97 02 7F"])
        up("d1.pad3", finger: "second")
        XCTAssertEqual(drain(), ["97 02 00"])
        assertNothingStuck()
    }

    /// The platter turned with SHIFT held is a search; SHIFT let go mid-turn, it stays one, and
    /// the touch note that went on is the one that goes off.
    func testJogKeepsWhatItStartedWhenShiftLifts() {
        let jog = control("d1.jog"), finger = Finger()
        let mid = CGPoint(x: jog.bounds.midX, y: jog.bounds.midY), r = jog.bounds.width / 4
        func at(_ turns: CGFloat) -> CGPoint {
            CGPoint(x: mid.x + sin(turns * 2 * .pi) * r, y: mid.y - cos(turns * 2 * .pi) * r)
        }
        down("d1.shift")
        finger.point = at(0)
        jog.touchesBegan([finger], with: nil)
        finger.point = at(0.05)
        jog.touchesMoved([finger], with: nil)
        up("d1.shift")
        finger.point = at(0.1)
        jog.touchesMoved([finger], with: nil)
        jog.touchesEnded([finger], with: nil)
        let got = drain()
        XCTAssertEqual(got.count, 6)
        XCTAssertEqual(Array(got.prefix(2)), ["90 3F 7F", "90 67 7F"])
        XCTAssertEqual(got[3], "90 3F 00")
        XCTAssertEqual(got.last, "90 67 00")
        // Search ticks before and after SHIFT lifts: a tenth of a turn is 72, less a rounded-off one.
        let ticks = [got[2], got[4]]
        XCTAssertTrue(ticks.allSatisfy { $0.hasPrefix("B0 29 ") }, "\(ticks)")
        XCTAssertTrue([71, 72].contains(ticks.reduce(0) { $0 + Int($1.suffix(2), radix: 16)! - 64 }), "\(ticks)")
        assertNothingStuck()
    }

    /// One finger moving a fader by a fraction of its travel (up and right are positive).
    private func slide(_ id: String, by fraction: CGFloat) {
        guard let fader = control(id) as? FaderView else { return XCTFail("\(id) is not a fader") }
        let finger = Finger()
        finger.point = CGPoint(x: fader.bounds.midX, y: fader.bounds.midY)
        fader.touchesBegan([finger], with: nil)
        if fader.horizontal { finger.point.x += fraction * fader.dragLength } else { finger.point.y -= fraction * fader.dragLength }
        fader.touchesMoved([finger], with: nil)
        fader.touchesEnded([finger], with: nil)
    }

    /// What was sent since the last call, without the faders' own position messages.
    private func drainNotes() -> [String] { drain().filter { !$0.hasPrefix("B") } }

    /// Fader start: with SHIFT held, a channel fader says when it leaves the bottom and when it is
    /// back there. Without SHIFT, and anywhere else on its way, it only sends its position.
    func testChannelFaderStartNeedsShiftAndTheBottom() {
        for (deck, status) in [(1, "90"), (2, "91")] {
            let fader = "d\(deck).volume", cc = "B\(deck - 1)"
            slide(fader, by: -2)
            XCTAssertEqual(drain(), ["\(cc) 13 00", "\(cc) 33 00"], "no SHIFT: only the position")
            slide(fader, by: 0.5)
            XCTAssertEqual(drainNotes(), [])
            slide(fader, by: -2)
            down("d\(3 - deck).shift") // either SHIFT, as for the other mixer controls
            XCTAssertEqual(drainNotes(), ["9\(2 - deck) 3F 7F"])
            slide(fader, by: 0.3)
            let start = drain()
            XCTAssertEqual(start.count, 4)
            XCTAssertTrue(start[0].hasPrefix("\(cc) 13 ") && start[1].hasPrefix("\(cc) 33 "), "\(start)")
            XCTAssertEqual(Array(start.suffix(2)), ["\(status) 66 7F", "\(status) 66 00"], "position first, then the start")
            slide(fader, by: 0.3)
            XCTAssertEqual(drainNotes(), [], "moving on is no start")
            NotificationCenter.default.post(name: .resendPositions, object: nil)
            XCTAssertEqual(drainNotes(), [], "answering Mixxx's position query is no start")
            slide(fader, by: -2)
            XCTAssertEqual(drainNotes(), ["\(status) 52 7F", "\(status) 52 00"])
            slide(fader, by: -0.2)
            XCTAssertEqual(drainNotes(), [], "already at the bottom")
            up("d\(3 - deck).shift")
            XCTAssertEqual(drain(), ["9\(2 - deck) 3F 00"])
        }
        assertNothingStuck()
    }

    /// Crossfader start: leaving an edge starts the deck on the other side, reaching it sends that
    /// deck back.
    func testCrossfaderStartNeedsShiftAndAnEdge() {
        slide("crossfader", by: 2)
        slide("crossfader", by: -0.3)
        slide("crossfader", by: 2)
        XCTAssertEqual(drainNotes(), [], "no SHIFT: only the position")
        down("d1.shift")
        slide("crossfader", by: -0.3)
        XCTAssertEqual(drainNotes(), ["90 3F 7F", "90 66 7F", "90 66 00"], "from the right edge: deck 1 starts")
        slide("crossfader", by: -0.2)
        XCTAssertEqual(drainNotes(), [])
        slide("crossfader", by: 2)
        XCTAssertEqual(drainNotes(), ["90 52 7F", "90 52 00"], "back at the right edge: deck 1 to its cue")
        slide("crossfader", by: -2)
        XCTAssertEqual(drainNotes(), ["90 66 7F", "90 66 00", "91 52 7F", "91 52 00"], "edge to edge")
        slide("crossfader", by: 0.4)
        XCTAssertEqual(drainNotes(), ["91 66 7F", "91 66 00"], "from the left edge: deck 2 starts")
        slide("crossfader", by: -2)
        XCTAssertEqual(drainNotes(), ["91 52 7F", "91 52 00"])
        up("d1.shift")
        XCTAssertEqual(drain(), ["90 3F 00"])
        assertNothingStuck()
    }

    /// A touch the system takes away (a call, a gesture) lets go like a finger lifting.
    func testCancelledTouchesLeaveNothingOn() {
        down("d1.shift"); down("d1.pad1"); down("d1.play")
        let jog = control("d2.jog"), finger = Finger()
        finger.point = CGPoint(x: jog.bounds.midX, y: jog.bounds.midY - 40)
        jog.touchesBegan([finger], with: nil)
        cancel("d1.play"); cancel("d1.pad1"); cancel("d1.shift")
        jog.touchesCancelled([finger], with: nil)
        XCTAssertEqual(drain(), ["90 3F 7F", "98 00 7F", "90 0E 7F", "91 36 7F", "90 0E 00", "98 00 00", "90 3F 00", "91 36 00"])
        assertNothingStuck()
    }
}
