import XCTest

/// Every light and both meters, lit by messages from the bridge.
final class LightTests: AppTestCase {
    func testEveryButtonAndMeterLight() {
        var lights: [(id: String, status: UInt8, data1: UInt8)] = []
        let notes: [(String, UInt8)] = [("play", 0x0B), ("cue", 0x0C), ("sync", 0x58), ("loopIn", 0x10), ("loopOut", 0x11),
                                        ("headphones", 0x54)]
        // No MIDI-OUT in the MIDI list: the software cannot light these.
        var dark: [(id: String, status: UInt8, data1: UInt8)] = [
            ("load1", 0x96, 0x46), ("load2", 0x96, 0x47), ("fx.select", 0x94, 0x63), ("fx.left", 0x94, 0x4A),
            ("fx.right", 0x94, 0x4B),
        ]
        for (deck, status) in [(1, UInt8(0x90)), (2, 0x91)] {
            lights += notes.map { ("d\(deck).\($0.0)", status, $0.1) }
            dark += [("reloop", UInt8(0x4D)), ("callLeft", 0x51), ("callRight", 0x53)].map { ("d\(deck).\($0.0)", status, $0.1) }
        }
        lights += [("smartCFX", 0x96, 0x00), ("d1.meter", 0xB0, 0x02), ("d2.meter", 0xB1, 0x02)]
        let ids = lights.map(\.id) + dark.map(\.id)
        expectLights(ids, [:], "at launch")
        bridge.send(words: dark.map { send($0.status, $0.data1, 0x7F) })
        Thread.sleep(forTimeInterval: 0.5)
        expectLights(ids, [:], "buttons without a light")
        for (index, light) in lights.enumerated() {
            bridge.send(words: [send(light.status, light.data1, 0x7F)])
            expectLights(ids, [light.id: light.id.hasSuffix("meter") ? "5" : "lit"], light.id)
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

    /// FX ON/OFF "blinks when NOTE ON is received, and ... lights up when NOTE OFF is received"
    /// (MIDI list, note 4). Until the software says either, it is dark.
    func testFXOnLightBlinksWhileOnAndIsLitWhenOff() {
        expectLights(["fx.on"], [:], "at launch")
        bridge.send(words: [send(0x94, 0x47, 0x7F)])
        expectLights(["fx.on"], ["fx.on": "blinking"], "effect on")
        XCTAssertGreaterThan(looks("fx.on"), 1, "blinks on screen")
        bridge.send(words: [send(0x94, 0x47, 0)])
        expectLights(["fx.on"], ["fx.on": "lit"], "effect off")
        XCTAssertEqual(looks("fx.on"), 1, "steady")
        bridge.send(words: [send(0x94, 0x47, 0x7F), send(0x84, 0x47, 0x40)])
        expectLights(["fx.on"], ["fx.on": "lit"], "a real note off")
    }

    /// Five steps, lit from 0x26, 0x41, 0x57, 0x65 and 0x77 (MIDI list p.2), each looking different.
    func testMetersShowTheBoardsFiveSteps() {
        let meters = ["d1.meter", "d2.meter"]
        var pictures: [String: Set<Data>] = [:]
        let steps: [(UInt8, UInt8, String?)] = [(0x00, 0x25, nil), (0x26, 0x40, "1"), (0x41, 0x56, "2"), (0x57, 0x64, "3"),
                                                (0x65, 0x76, "4"), (0x77, 0x7F, "5")]
        for (lowest, highest, lit) in steps {
            for level in [lowest, highest] {
                // Deck 2 gets the other end of the same step.
                bridge.send(words: [send(0xB0, 0x02, level), send(0xB1, 0x02, lowest + highest - level)])
                var expected: [String: String] = [:]
                if let lit { meters.forEach { expected[$0] = lit } }
                expectLights(meters, expected, "level \(level)")
            }
            for id in meters { pictures[id, default: []].insert(picture(id)) }
        }
        for id in meters { XCTAssertEqual(pictures[id]?.count, 6, "\(id): each step looks different") }
    }
}
