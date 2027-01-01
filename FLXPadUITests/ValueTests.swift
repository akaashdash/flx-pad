import XCTest

/// Knobs and faders.
final class ValueTests: AppTestCase {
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
            doubleTap(id) // back to centre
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
            doubleTap(id) // a volume fader has no detent
            XCTAssertEqual(bridge.drain(), [], "\(id) double tap")
            drag(id, from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.1))
            XCTAssertGreaterThan(drained14(status, 0x13, id), low, "\(id) up")
        }
        // Tempo: the hardware sends more towards "+", which is at the bottom.
        for (id, status) in [("d1.tempo", "B0"), ("d2.tempo", "B1")] {
            drag(id, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.85))
            XCTAssertGreaterThan(drained14(status, 0x00, id), 0x2000, "\(id) towards +")
            doubleTap(id)
            XCTAssertEqual(drained14(status, 0x00, id), 0x2000, "\(id) double tap")
            drag(id, from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.5, dy: 0.15))
            XCTAssertLessThan(drained14(status, 0x00, id), 0x2000, "\(id) towards -")
        }
        drag("crossfader", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.9, dy: 0.5))
        XCTAssertGreaterThan(drained14("B6", 0x1F, "crossfader"), 0x2000)
        doubleTap("crossfader")
        XCTAssertEqual(drained14("B6", 0x1F, "crossfader"), 0x2000, "crossfader double tap")
        drag("crossfader", from: CGVector(dx: 0.5, dy: 0.5), to: CGVector(dx: 0.1, dy: 0.5))
        XCTAssertLessThan(drained14("B6", 0x1F, "crossfader"), 0x2000)

        // LEVEL/DEPTH is 14-bit like the other knobs (MSB B4 02, LSB B4 22), and starts at zero.
        drag("fx.level", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.0))
        XCTAssertGreaterThan(drained14("B4", 0x02, "fx.level"), 0, "fx.level up")
        doubleTap("fx.level")
        XCTAssertEqual(bridge.drain(2), ["B4 02 40", "B4 22 00"], "fx.level double tap")
        drag("fx.level", from: CGVector(dx: 0.5, dy: 0.1), to: CGVector(dx: 0.5, dy: 3.5))
        XCTAssertEqual(drained14("B4", 0x02, "fx.level"), 0, "fx.level down")
    }

    /// Fader start (MIDI list p.2): with SHIFT held a channel fader sends 9n 52 on reaching the
    /// bottom and 9n 66 on leaving it, after its position; the crossfader the same at its edges.
    func testFaderStartWithShift() {
        func notes() -> [String] { bridge.drain(1).filter { !$0.hasPrefix("B") } }
        func move(_ id: String, _ from: CGFloat, _ to: CGFloat, times: Int = 1) {
            let across = id == "crossfader"
            for _ in 1...times {
                drag(id, from: CGVector(dx: across ? from : 0.5, dy: across ? 0.5 : from),
                     to: CGVector(dx: across ? to : 0.5, dy: across ? 0.5 : to))
            }
        }
        for (deck, status) in [(1, "90"), (2, "91")] {
            let id = "d\(deck).volume"
            move(id, 0.1, 0.95, times: 2) // to the bottom
            move(id, 0.95, 0.1, times: 2) // and the top
            XCTAssertEqual(notes(), [], "\(id) without SHIFT")
            tapShift(deck, on: true)
            move(id, 0.1, 0.95, times: 2)
            XCTAssertEqual(notes(), ["\(status) 52 7F", "\(status) 52 00"], "\(id) to the bottom")
            move(id, 0.8, 0.5)
            let start = bridge.drain(3)
            XCTAssertEqual(start.filter { !$0.hasPrefix("B") }, ["\(status) 66 7F", "\(status) 66 00"], "\(id) off the bottom")
            XCTAssertTrue(start.first?.hasPrefix("B\(deck - 1) 13 ") == true, "the position comes first: \(start.prefix(3))")
            move(id, 0.95, 0.1, times: 2)
            XCTAssertEqual(notes(), [], "\(id) on to the top")
            tapShift(deck, on: false)
        }
        move("crossfader", 0.5, 0.98)
        XCTAssertEqual(notes(), [], "crossfader without SHIFT")
        tapShift(2, on: true)
        move("crossfader", 0.6, 0.4)
        XCTAssertEqual(notes(), ["90 66 7F", "90 66 00"], "off the right edge")
        move("crossfader", 0.5, 0.98)
        XCTAssertEqual(notes(), ["90 52 7F", "90 52 00"], "back to the right edge")
        move("crossfader", 0.98, 0.02, times: 2)
        XCTAssertEqual(notes(), ["90 66 7F", "90 66 00", "91 52 7F", "91 52 00"], "to the left edge")
        move("crossfader", 0.4, 0.6)
        XCTAssertEqual(notes(), ["91 66 7F", "91 66 00"], "off the left edge")
        tapShift(2, on: false)
    }
}

/// The BROWSE encoder and the jog wheels, one finger at a time.
final class JogTests: AppTestCase {
    func testBrowseScrollsBothWaysWithAndWithoutEitherShift() {
        func scroll(_ cc: String) {
            drag("browse", from: CGVector(dx: 0.5, dy: 0.2), to: CGVector(dx: 0.5, dy: 0.95))
            let down = bridge.drain(1)
            XCTAssertTrue(!down.isEmpty && down.allSatisfy { $0 == "B6 \(cc) 01" }, "down: \(down.prefix(3))")
            drag("browse", from: CGVector(dx: 0.5, dy: 0.8), to: CGVector(dx: 0.5, dy: 0.05))
            let up = bridge.drain(1)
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
    /// With vinyl mode switched off by the software (note 0x17) the platter sends CC 0x23, not 0x22.
    func testJogsOnBothDecksWithAndWithoutShiftAndVinylMode() {
        let top = CGVector(dx: 0.5, dy: 0.05), right = CGVector(dx: 0.93, dy: 0.5)
        for (deck, note, cc) in [(1, "90", "B0"), (2, "91", "B1")] {
            let id = "d\(deck).jog"
            for (shifted, touch, platterCC) in [(false, "36", "22"), (true, "67", "29")] {
                if shifted { tapShift(deck, on: true) }
                for (from, to, forward) in [(top, right, true), (right, top, false)] {
                    drag(id, from: from, to: to)
                    let edge = bridge.drain(1)
                    XCTAssertFalse(edge.isEmpty)
                    XCTAssertTrue(edge.allSatisfy { $0.hasPrefix("\(cc) 21 ") }, "side ticks only: \(edge.prefix(3))")
                    XCTAssertTrue(edge.allSatisfy { (Int($0.suffix(2), radix: 16)! > 64) == forward }, "\(id) direction")
                }
                drag(id, from: CGVector(dx: 0.5, dy: 0.25), to: CGVector(dx: 0.75, dy: 0.5))
                let platter = bridge.drain(3)
                XCTAssertEqual(platter.first, "\(note) \(touch) 7F", id)
                XCTAssertEqual(platter.last, "\(note) \(touch) 00", id)
                let ticks = platter.dropFirst().dropLast()
                XCTAssertTrue(!ticks.isEmpty && ticks.allSatisfy { $0.hasPrefix("\(cc) \(platterCC) ") },
                              "\(id): \(platter.prefix(3))")
                if shifted { tapShift(deck, on: false) }
            }
            // Vinyl mode: the software switches it per deck, and the touch note stays the same.
            for (mode, platterCC, otherCC) in [(UInt8(0x00), "23", "22"), (0x7F, "22", "22")] {
                bridge.send(words: [send(UInt8(0x90 + deck - 1), 0x17, mode)])
                for (jog, status, expected) in [(deck, cc, platterCC), (3 - deck, deck == 1 ? "B1" : "B0", otherCC)] {
                    drag("d\(jog).jog", from: CGVector(dx: 0.5, dy: 0.25), to: CGVector(dx: 0.75, dy: 0.5))
                    let platter = bridge.drain(3)
                    XCTAssertEqual(platter.first.map { String($0.suffix(5)) }, "36 7F", "vinyl \(mode) deck \(jog)")
                    let ticks = platter.dropFirst().dropLast()
                    XCTAssertTrue(!ticks.isEmpty && ticks.allSatisfy { $0.hasPrefix("\(status) \(expected) ") },
                                  "vinyl \(mode) deck \(jog): \(platter.prefix(3))")
                }
            }
        }
    }
}
