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

    func testProfilesChangeLabelsOnly() {
        XCTAssertEqual(FLX4.PadMode.stems.label(.builtIn), "STEMS")
        XCTAssertEqual(FLX4.PadMode.stems.label(.rekordbox), "KEYBOARD")
    }

    func testProfilesDimWhatTheirMappingIgnores() {
        XCTAssertFalse(Profile.builtIn.supports(.padFX))
        XCTAssertFalse(Profile.builtIn.supports(.smartCFX))
        XCTAssertTrue(Profile.extended.supports(.smartCFX))
        XCTAssertFalse(Profile.extended.supports(.outputLevels))
        XCTAssertTrue(Profile.rekordbox.supports(.outputLevels))
    }

    // MARK: - As on the board (docs/FLX4-REFERENCE.md, from AlphaTheta's MIDI list)

    /// FX CH SELECT: the four notes of each position, as listed on p.2.
    func testFXSelectSendsFourNotesInEveryPosition() {
        func bytes(_ position: FLX4.FXSelect) -> [[UInt8]] {
            position.messages.map { [$0.status, $0.note, $0.on ? 0x7F : 0] }
        }
        XCTAssertEqual(bytes(.ch1), [[0x94, 0x10, 0x7F], [0x94, 0x11, 0], [0x95, 0x10, 0], [0x95, 0x11, 0]])
        XCTAssertEqual(bytes(.ch2), [[0x94, 0x10, 0], [0x94, 0x11, 0], [0x95, 0x10, 0], [0x95, 0x11, 0x7F]])
        XCTAssertEqual(bytes(.both), [[0x94, 0x10, 0x7F], [0x94, 0x11, 0], [0x95, 0x10, 0], [0x95, 0x11, 0x7F]])
    }

    /// The two CH buttons move the switch, which is never on neither channel.
    func testFXSelectButtonsNeverLeaveBothChannelsOff() {
        XCTAssertEqual(FLX4.FXSelect.ch1.toggled(0), .ch1)
        XCTAssertEqual(FLX4.FXSelect.ch1.toggled(1), .both)
        XCTAssertEqual(FLX4.FXSelect.both.toggled(0), .ch2)
        XCTAssertEqual(FLX4.FXSelect.both.toggled(1), .ch1)
        XCTAssertEqual(FLX4.FXSelect.ch2.toggled(1), .ch2)
        XCTAssertEqual(FLX4.FXSelect.ch2.toggled(0), .both)
        for position in FLX4.FXSelect.allCases {
            XCTAssertTrue(position.has(0) || position.has(1))
            XCTAssertEqual(position.messages.filter(\.on).count, position == .both ? 2 : 1)
        }
        XCTAssertEqual(fxSelect, .ch1, "the app starts on CH1")
    }

    /// FX ON/OFF: 94 for CH1 and CH1&CH2, 95 for CH2.
    func testFXOnOffChannelFollowsFXSelect() {
        XCTAssertEqual(FLX4.FXSelect.ch1.onOffStatus, 0x94)
        XCTAssertEqual(FLX4.FXSelect.ch2.onOffStatus, 0x95)
        XCTAssertEqual(FLX4.FXSelect.both.onOffStatus, 0x94)
        XCTAssertTrue((FLX4.fxOnOff.note, FLX4.fxOnOff.shifted) == (0x47, 0x43))
    }

    /// BEAT SYNC sends on release: the note on and off for a short press, the long note's off after a long one.
    func testSyncSendsOnRelease() {
        func bytes(shift: Bool, long: Bool) -> [[UInt8]] {
            FLX4.syncRelease(shift: shift, long: long).map { [$0.note, $0.on ? 0x7F : 0] }
        }
        XCTAssertEqual(bytes(shift: false, long: false), [[0x58, 0x7F], [0x58, 0]])
        XCTAssertEqual(bytes(shift: true, long: false), [[0x60, 0x7F], [0x60, 0]])
        XCTAssertEqual(bytes(shift: false, long: true), [[0x5C, 0]])
        XCTAssertEqual(FLX4.syncLongSeconds, 1)
    }

    /// Level meter: "Green1: 0x26~0x40, Up to Green2: 0x41~0x56, Up to Orenge1: 0x57~0x64,
    /// Up to Orenge2: 0x65~0x76, Up to Red: 0x77~0x7F".
    func testMeterStepsAreTheBoards() {
        let expected: [(ClosedRange<UInt8>, Int)] = [
            (0x00...0x25, 0), (0x26...0x40, 1), (0x41...0x56, 2), (0x57...0x64, 3), (0x65...0x76, 4), (0x77...0x7F, 5),
        ]
        for (values, segments) in expected {
            for value in values { XCTAssertEqual(FLX4.meterSegments(value), segments, "value \(value)") }
        }
    }

    /// The platter sends CC 0x22 with vinyl mode on and 0x23 with it off; the software sets the mode
    /// on note 0x17 and it starts on. SHIFT + platter is 0x29 in both.
    func testPlatterFollowsVinylMode() {
        XCTAssertEqual(FLX4.vinylMode, 0x17)
        XCTAssertEqual(FLX4.platterCC(shift: false, vinylMode: nil), 0x22)
        XCTAssertEqual(FLX4.platterCC(shift: false, vinylMode: 0x7F), 0x22)
        XCTAssertEqual(FLX4.platterCC(shift: false, vinylMode: 0), 0x23)
        for mode: UInt8? in [nil, 0, 0x7F] { XCTAssertEqual(FLX4.platterCC(shift: true, vinylMode: mode), 0x29) }
    }

    /// FX ON/OFF blinks after a note on, is lit after a note off, and is dark until either arrives.
    func testFXOnLightBlinksWhileOn() {
        XCTAssertEqual(FLX4.fxOnLight(nil), .off)
        XCTAssertEqual(FLX4.fxOnLight(0x7F), .blinking)
        XCTAssertEqual(FLX4.fxOnLight(1), .blinking)
        XCTAssertEqual(FLX4.fxOnLight(0), .lit)
    }

    /// LEVEL/DEPTH is 14-bit like the other knobs: MSB on 0x02, LSB on 0x22.
    func testEffectLevelIs14Bit() {
        XCTAssertEqual(FLX4.fxCC, 0xB4)
        XCTAssertEqual(FLX4.fxLevel, 0x02)
        XCTAssertTrue(FLX4.split14(0.75) == (95, 127))
    }

    /// Fader start, as the MIDI list gives it (p.2): 9n 66 "From the bottom to other position" and
    /// 9n 52 "From other than the bottom to the bottom".
    func testChannelFaderStartIsSentAtTheBottomOnly() {
        XCTAssertTrue((FLX4.faderStart, FLX4.faderStop) == (0x66, 0x52))
        XCTAssertEqual(FLX4.channelFaderStart(from: 0, to: 0.01), 0x66)
        XCTAssertEqual(FLX4.channelFaderStart(from: 0, to: 1), 0x66)
        XCTAssertEqual(FLX4.channelFaderStart(from: 0.01, to: 0), 0x52)
        XCTAssertEqual(FLX4.channelFaderStart(from: 1, to: 0), 0x52)
        for (from, to) in [(0.0, 0.0), (1.0, 1.0), (0.2, 0.9), (1.0, 0.1), (0.5, 0.5)] {
            XCTAssertNil(FLX4.channelFaderStart(from: from, to: to), "\(from) to \(to)")
        }
    }

    /// Crossfader start: 90 66 "From the right edge to left", 90 52 "From other than right edge to
    /// the right edge", 91 66 "From the left edge to right", 91 52 "From other than left edge to the
    /// left edge".
    func testCrossfaderStartIsSentAtTheEdgesOnly() {
        func bytes(_ from: Double, _ to: Double) -> [[UInt8]] {
            FLX4.crossfaderStart(from: from, to: to).map { [FLX4.deckNote($0.deck), $0.note] }
        }
        XCTAssertEqual(bytes(1, 0.9), [[0x90, 0x66]])
        XCTAssertEqual(bytes(0.9, 1), [[0x90, 0x52]])
        XCTAssertEqual(bytes(0, 0.1), [[0x91, 0x66]])
        XCTAssertEqual(bytes(0.1, 0), [[0x91, 0x52]])
        XCTAssertEqual(bytes(1, 0), [[0x90, 0x66], [0x91, 0x52]], "edge to edge in one move")
        XCTAssertEqual(bytes(0, 1), [[0x90, 0x52], [0x91, 0x66]])
        for (from, to) in [(0.5, 0.5), (0.0, 0.0), (1.0, 1.0), (0.2, 0.8), (0.8, 0.2)] {
            XCTAssertEqual(bytes(from, to), [], "\(from) to \(to)")
        }
    }

    func testModeButtonsAndTheirShiftModes() {
        XCTAssertEqual(FLX4.PadMode.buttons.map(\.shifted), [.stems, .padFX2, .beatLoop, .keyShift])
    }
}
