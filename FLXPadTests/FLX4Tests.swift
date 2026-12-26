import XCTest
@testable import FLXPad

final class FLX4Tests: XCTestCase {
    func testPackIsMIDI1ChannelVoiceUMP() {
        XCTAssertEqual(UMP.pack(0x90, 0x0B, 0x7F), 0x2090_0B7F)
    }

    func testShortMessagesSkipsSysEx() {
        // A 2-word SysEx7 packet whose 2nd word looks like a channel voice message, then a real note.
        let words: [UInt32] = [0x3006_F000, 0x2000_0000, 0x2090_0B7F, 0x20B0_0240]
        let msgs = UMP.shortMessages(words)
        XCTAssertEqual(msgs.count, 2)
        XCTAssertTrue(msgs[0] == (0x90, 0x0B, 0x7F))
        XCTAssertTrue(msgs[1] == (0xB0, 0x02, 0x40))
    }

    func testSysExIsReassembledAcrossPackets() {
        // F0 <positionQuery> F7 as two SysEx7 packets: start (6 bytes) and end (4 bytes).
        var assembler = UMP.SysExAssembler()
        XCTAssertEqual(assembler.feed([0x3016_0040, 0x0500_0004]), [])
        XCTAssertEqual(assembler.feed([0x3034_0500, 0x5002_0000]), [FLX4.positionQuery])
    }

    func testSplit14() {
        XCTAssertTrue(FLX4.split14(0) == (0, 0))
        XCTAssertTrue(FLX4.split14(0.5) == (64, 0)) // 8192 = Mixxx tempo centre
        XCTAssertTrue(FLX4.split14(1) == (127, 127))
        XCTAssertTrue(FLX4.split14(2) == (127, 127))
    }

    func testTempoFaderMatchesHardwareDirection() {
        XCTAssertEqual(FLX4.tempoValue(position: 1), 0) // top = "-"
        XCTAssertEqual(FLX4.tempoValue(position: 0), 1) // bottom = "+"
        XCTAssertEqual(FLX4.tempoValue(position: 0.5), 0.5)
    }

    func testJogValuesAreCentredOn64AndChunked() {
        XCTAssertEqual(FLX4.jogValues(0), [])
        XCTAssertEqual(FLX4.jogValues(5), [69])
        XCTAssertEqual(FLX4.jogValues(-70), [1, 57])
        XCTAssertEqual(FLX4.jogValues(100), [127, 101])
    }

    func testPadAddressing() {
        XCTAssertEqual(FLX4.padStatus(0, shift: false), 0x97)
        XCTAssertEqual(FLX4.padStatus(1, shift: true), 0x9A)
        XCTAssertEqual(FLX4.PadMode.stems.firstPad + 3, 0x43) // stem 4 mute on Mixxx
    }

    func testPadLabelsFollowMixxxMapping() {
        XCTAssertEqual(FLX4.PadMode.sampler.padLabel(4, deck: 0), "S9")
        XCTAssertEqual(FLX4.PadMode.sampler.padLabel(7, deck: 1), "S16")
        XCTAssertEqual(FLX4.PadMode.stems.padLabel(4, deck: 0), "FX 1")
        XCTAssertEqual(FLX4.PadMode.beatJump.padLabel(1, deck: 0), "1 ▶")
    }

    func testProfilesChangeLabelsOnly() {
        XCTAssertEqual(FLX4.PadMode.stems.label(.builtIn), "STEMS")
        XCTAssertEqual(FLX4.PadMode.stems.label(.rekordbox), "KEYBOARD")
        XCTAssertEqual(FLX4.PadMode.padFX1.padLabel(0, deck: 0, profile: .builtIn), "—")
        XCTAssertEqual(FLX4.PadMode.padFX2.padLabel(7, deck: 0, profile: .rekordbox), "SPINBACK")
        XCTAssertEqual(FLX4.PadMode.keyShift.padLabel(0, deck: 0, profile: .extended), "+4")
    }
}
