import XCTest

/// The eight pad modes: the mode button, whether it needs SHIFT, its note and the note of pad 1.
private let modes: [(button: String, shifted: Bool, note: String, first: Int)] = [
    ("hotCue", false, "1B", 0x00), ("padFX1", false, "1E", 0x10), ("beatJump", false, "20", 0x20),
    ("sampler", false, "22", 0x30), ("hotCue", true, "69", 0x40), ("padFX1", true, "6B", 0x50),
    ("beatJump", true, "6D", 0x60), ("sampler", true, "6F", 0x70),
]
private let modeButtons = ["hotCue", "padFX1", "beatJump", "sampler"]

private extension AppTestCase {
    /// Selects a pad mode as on the board: the shifted ones need SHIFT held on that deck.
    func selectMode(_ deck: Int, _ button: String, _ shifted: Bool, _ note: String) {
        if shifted { tapShift(deck, on: true) }
        assertTap("d\(deck).mode.\(button)", "9\(deck - 1)", note)
        if shifted { tapShift(deck, on: false) }
    }
}

/// The performance pads in their eight modes: the messages of the mode buttons and the pads.
final class PadTests: AppTestCase {
    /// Every mode of a deck: the mode button's message and light, then the eight pads without and
    /// with SHIFT. Each mode is one gesture of taps, checked as one list of messages.
    private func assertEveryPad(deck: Int, button: String, plain: String, shiftedPads: String) {
        let lights = modeButtons.map { "d\(deck).mode.\($0)" }
        let pads = (1...8).map { "d\(deck).pad\($0)" }, shift = "d\(deck).shift"
        func notes(_ status: String, _ first: Int) -> [String] {
            (0..<8).flatMap { ["\(status) \(String(format: "%02X", first + $0)) 7F", "\(status) \(String(format: "%02X", first + $0)) 00"] }
        }
        expectLights(lights, ["d\(deck).mode.hotCue": "lit"], "at launch")
        for mode in modes {
            let id = "d\(deck).mode.\(mode.button)"
            let step = "deck \(deck) \(mode.button)\(mode.shifted ? " +SHIFT" : "")"
            let press = ["\(button) \(mode.note) 7F", "\(button) \(mode.note) 00"]
            let shiftOn = ["\(button) 3F 7F"], shiftOff = ["\(button) 3F 00"]
            let expected: [String]
            if mode.shifted {
                // SHIFT + mode, the pads with SHIFT still on, then without.
                tap([shift, id] + pads + [shift] + pads)
                expected = shiftOn + press + notes(shiftedPads, mode.first) + shiftOff + notes(plain, mode.first)
            } else {
                // The mode, the pads, then the pads with SHIFT.
                tap([id] + pads + [shift] + pads + [shift])
                expected = press + notes(plain, mode.first) + shiftOn + notes(shiftedPads, mode.first) + shiftOff
            }
            XCTAssertEqual(bridge.drain(expected.count), expected, step)
            expectLights(lights, [id: mode.shifted ? "blinking" : "lit"], step)
        }
    }

    func testEveryPadInEveryModeWithAndWithoutShiftOnDeck1() {
        assertEveryPad(deck: 1, button: "90", plain: "97", shiftedPads: "98")
    }

    func testEveryPadInEveryModeWithAndWithoutShiftOnDeck2() {
        assertEveryPad(deck: 2, button: "91", plain: "99", shiftedPads: "9A")
    }

    /// Takes pictures over more than one blink: a Shift mode must change, a normal mode must not.
    func testModeLightReallyBlinksOnScreen() {
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "steady")
        selectMode(1, "beatJump", true, "6D")
        XCTAssertGreaterThan(looks("d1.mode.beatJump"), 1, "blinking")
        XCTAssertEqual(looks("d1.mode.hotCue"), 1, "the others stay still")
    }
}

/// The lights of the pads, in every mode.
final class PadLightTests: AppTestCase {
    /// In every mode, each pad shows its own light and no other.
    private func assertPadLights(deck: Int, status: UInt8) {
        let pads = [1, 2].flatMap { deck in (1...8).map { "d\(deck).pad\($0)" } }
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

    func testEveryPadLightInEveryModeOnDeck1() { assertPadLights(deck: 1, status: 0x97) }

    func testEveryPadLightInEveryModeOnDeck2() { assertPadLights(deck: 2, status: 0x99) }
}
