import XCTest

/// A real iPad on the cable to a Mac running tools/cable.swift, which writes down what arrives
/// and answers LOAD 1 and LOAD 2 with every light on and off. Only when asked (FLXPAD_CABLE=1,
/// see tools/test_cable.sh): the simulator has no cable. The other tests check what the app
/// sends on the stand-in bridge; these check that the cable carries the same, both ways.
final class CableTests: AppTestCase {
    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["FLXPAD_CABLE"] == "1", "needs a real iPad on the cable")
        try super.setUpWithError()
    }

    private func drainAll() -> [String] {
        var all: [String] = []
        var quiet = 0
        while quiet < 2 {
            let got = bridge.drain()
            all += got
            quiet = got.isEmpty ? quiet + 1 : 0
        }
        return all
    }

    /// Every control touched once, then the faders, knobs and platters moved, slowly and fast.
    /// The Mac compares what it received with the CABLE-SENT lines this prints.
    func testEveryControlsMessagesCrossTheCable() {
        var sent: [String] = []
        let ids = frames.keys.filter { !["status", "profile"].contains($0) }.sorted()
        XCTAssertGreaterThan(ids.count, 70)
        for id in ids {
            tap(id)
            sent += bridge.drain()
        }
        for deck in [1, 2] {  // both ends of every fader, a slow and a fast platter turn
            for id in ["d\(deck).volume", "d\(deck).tempo"] {
                touch([slide(id, 0, 0.4, from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.9))])
                touch([slide(id, 0, 0.08, from: CGVector(dx: 0.5, dy: 0.9), to: CGVector(dx: 0.5, dy: 0.1))])
            }
            touch([turn("d\(deck).jog", 0, 1.0, radius: 0.5, turns: 0.5)])
            touch([turn("d\(deck).jog", 0, 0.15, radius: 0.5, turns: 2)])
            touch([turn("d\(deck).jog", 0, 0.5, radius: 0.9, turns: -1)])
            sent += drainAll()
        }
        touch([slide("crossfader", 0, 0.1, from: CGVector(dx: 0.1, dy: 0.5), to: CGVector(dx: 0.9, dy: 0.5))])
        sent += drainAll()
        XCTAssertGreaterThan(sent.count, 400, "the controls sent their messages")
        print("CABLE-COUNT \(sent.count)")
        for message in sent { print("CABLE-SENT \(message)") }
    }

    /// Every light the software can set, set over the cable, is the same as set over the bridge.
    func testEveryLightIsSetOverTheCable() {
        func lit(_ step: String) -> [String: String] {
            Thread.sleep(forTimeInterval: 2.5)
            var seen: [String: String] = [:]
            for _ in 1...4 {  // blinking lights are sometimes off
                for (id, value) in values() where value != "off" { seen[id] = value == "lit" || value == "blinking" ? "on" : value }
                Thread.sleep(forTimeInterval: 0.3)
            }
            print("CABLE-LIT \(step): \(seen.count)")
            return seen
        }
        func flood(_ value: UInt8) -> [UInt32] {
            var words = [send(0xB0, 0x02, value), send(0xB1, 0x02, value)]
            for status in UInt8(0x90)...0x9F { for note in UInt8(0)...127 { words.append(send(status, note, value)) } }
            return words
        }
        // Knobs and faders report their position here too, and a few lights are the app's own.
        let atLaunch = lit("at launch")
        bridge.send(words: flood(0x7F))
        let byBridge = lit("bridge on")
        XCTAssertGreaterThan(byBridge.count, atLaunch.count + 25, "the bridge lit the board")
        bridge.send(words: flood(0))
        let offByBridge = lit("bridge off")
        XCTAssertLessThan(offByBridge.count, atLaunch.count + 3, "the bridge put the board out")

        tap("load1")  // the Mac answers with everything on
        let byCable = lit("cable on")
        XCTAssertEqual(byCable, byBridge, "the cable lights what the bridge lights")
        tap("load2")  // and with everything off
        XCTAssertEqual(lit("cable off"), offByBridge, "the cable puts out what the bridge puts out")
        _ = bridge.drain()
    }
}
