import XCTest
@testable import FLXPad

/// A finger for the controls' touch methods: only where it is and how often it has tapped.
private final class FakeTouch: UITouch {
    var point = CGPoint.zero
    var taps = 1
    override func location(in view: UIView?) -> CGPoint { point }
    override var tapCount: Int { taps }
}

final class ControlsTests: XCTestCase {
    /// A volume-like fader 100 points of travel long, and the values it reported.
    private func fader(_ value: Double, center: Double? = nil) -> (FaderView, () -> [Double]) {
        var sent: [Double] = []
        let view = FaderView("", value: value, center: center, thumb: 20) { sent.append($0) }
        view.frame = CGRect(x: 0, y: 0, width: 40, height: 120)
        return (view, { sent })
    }

    func testFaderFollowsTheFingerAndStopsAtItsEnds() {
        let (view, sent) = fader(1)
        let finger = FakeTouch()
        finger.point.y = 10
        view.touchesBegan([finger], with: nil)
        finger.point.y = 35
        view.touchesMoved([finger], with: nil)
        finger.point.y = 60
        view.touchesMoved([finger], with: nil)
        XCTAssertEqual(sent(), [0.75, 0.5])
        finger.point.y = 500
        view.touchesMoved([finger], with: nil)
        view.touchesEnded([finger], with: nil)
        XCTAssertEqual(sent(), [0.75, 0.5, 0], "the end stop, once")
    }

    /// The system may report the last bit of a movement only when the finger lifts.
    func testFaderCountsWhereTheFingerLifts() {
        let (view, sent) = fader(1)
        let finger = FakeTouch()
        view.touchesBegan([finger], with: nil)
        finger.point.y = 40
        view.touchesMoved([finger], with: nil)
        finger.point.y = 50
        view.touchesEnded([finger], with: nil)
        XCTAssertEqual(sent(), [0.6, 0.5])
        XCTAssertEqual(view.value, 0.5)
    }

    func testDoubleTapGoesToTheDetentAndOnlyWhereThereIsOne() {
        let finger = FakeTouch()
        finger.taps = 2
        let (tempo, tempoSent) = fader(0.2, center: 0.5)
        tempo.touchesBegan([finger], with: nil)
        tempo.touchesEnded([finger], with: nil)
        XCTAssertEqual(tempoSent(), [0.5])
        let (volume, volumeSent) = fader(0.2)
        volume.touchesBegan([finger], with: nil)
        volume.touchesEnded([finger], with: nil)
        XCTAssertEqual(volumeSent(), [])
    }

    /// A momentary button reports down and up; a latching one changes at each touch down only.
    func testPadIsMomentaryUnlessItLatches() {
        var sent: [Bool] = []
        let finger = FakeTouch()
        let pad = PadView("", color: .white) { sent.append($0) }
        pad.touchesBegan([finger], with: nil)
        pad.touchesEnded([finger], with: nil)
        pad.touchesBegan([finger], with: nil)
        pad.touchesCancelled([finger], with: nil) // a cancelled touch must not leave the note on
        XCTAssertEqual(sent, [true, false, true, false])
        sent = []
        let latch = PadView("", color: .white, latching: true) { sent.append($0) }
        for _ in 1...2 {
            latch.touchesBegan([finger], with: nil)
            latch.touchesEnded([finger], with: nil)
        }
        XCTAssertEqual(sent, [true, false])
    }

    /// Two fingers on one button are one press, let go when the last one lifts or is cancelled.
    func testPadIsHeldUntilItsLastFingerLifts() {
        var sent: [Bool] = []
        let one = FakeTouch(), two = FakeTouch()
        let pad = PadView("", color: .white) { sent.append($0) }
        pad.touchesBegan([one], with: nil)
        pad.touchesBegan([two], with: nil)
        pad.touchesEnded([one], with: nil)
        XCTAssertEqual(sent, [true], "still held by the second finger")
        pad.touchesCancelled([two], with: nil)
        XCTAssertEqual(sent, [true, false])
        pad.touchesBegan([one, two], with: nil) // both in the same instant
        pad.touchesEnded([one, two], with: nil)
        XCTAssertEqual(sent, [true, false, true, false])
    }

    func testDelayWordIsAJitterReductionTimestamp() {
        XCTAssertEqual(UMP.delay(0), 0x0020_0000)
        XCTAssertEqual(UMP.delay(0.001), 0x0020_001F) // 31.25 units, rounded
        XCTAssertEqual(UMP.delay(1), 0x0020_7A12)
        XCTAssertEqual(UMP.delay(60), 0x0020_FFFF, "longest it can say")
        XCTAssertEqual(UMP.delay(-1), 0x0020_0000)
        XCTAssertEqual(UMP.shortMessages([UMP.delay(1), UMP.pack(0x90, 0x0B, 0x7F)]).count, 1, "not a MIDI message")
    }
}
