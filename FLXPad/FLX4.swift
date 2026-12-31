// MIDI layout of the Pioneer DDJ-FLX4, copied from Mixxx's mapping
// (mixxxdj/mixxx: res/controllers/Pioneer-DDJ-FLX4.midi.xml and -script.js) and checked against
// AlphaTheta's "DDJ-FLX4 List of MIDI messages" (docs/FLX4-REFERENCE.md).
enum FLX4 {
    /// A deck button: the note it sends, and the note it sends while SHIFT is held.
    struct Key { let note: UInt8; let shifted: UInt8 }

    // Status bytes
    static func deckNote(_ deck: Int) -> UInt8 { 0x90 + UInt8(deck) }
    static func deckCC(_ deck: Int) -> UInt8 { 0xB0 + UInt8(deck) }
    static func padStatus(_ deck: Int, shift: Bool) -> UInt8 { 0x97 + UInt8(deck * 2) + (shift ? 1 : 0) }
    static let mixerNote: UInt8 = 0x96, mixerCC: UInt8 = 0xB6
    static let fxNote: UInt8 = 0x94, fxNoteCH2: UInt8 = 0x95, fxCC: UInt8 = 0xB4

    // Deck buttons (deckNote)
    static let shift: UInt8 = 0x3F
    static let play = Key(note: 0x0B, shifted: 0x0E)
    static let cue = Key(note: 0x0C, shifted: 0x48)
    static let sync = Key(note: 0x58, shifted: 0x60)
    static let syncLong: UInt8 = 0x5C // long press
    /// "Press for at least a second: Sets the relevant deck as the master" (manual p.17).
    static let syncLongSeconds = 1.0
    static let loopIn = Key(note: 0x10, shifted: 0x4C)
    static let loopOut = Key(note: 0x11, shifted: 0x4E)
    static let reloop = Key(note: 0x4D, shifted: 0x50)
    static let callLeft = Key(note: 0x51, shifted: 0x3E)
    static let callRight = Key(note: 0x53, shifted: 0x3D)
    static let headphoneCue = Key(note: 0x54, shifted: 0x68)
    static let jogTouch = Key(note: 0x36, shifted: 0x67)
    /// Fader start, sent only while SHIFT is held: "PLAY message" and "CUE message" (MIDI list p.2).
    static let faderStart: UInt8 = 0x66, faderStop: UInt8 = 0x52

    // Deck CCs (deckCC). 14-bit controls send MSB on cc, LSB on cc + 0x20.
    static let jogPlatter: UInt8 = 0x22, jogSearch: UInt8 = 0x29, jogSide: UInt8 = 0x21
    static let jogPlatterVinylOff: UInt8 = 0x23 // the platter while vinyl mode is off
    static let vinylMode: UInt8 = 0x17 // output only (deckNote): 0 switches vinyl mode off; it starts on
    static let tempo: UInt8 = 0x00, volume: UInt8 = 0x13, trim: UInt8 = 0x04
    static let eqHi: UInt8 = 0x07, eqMid: UInt8 = 0x0B, eqLow: UInt8 = 0x0F
    static let vuMeter: UInt8 = 0x02 // output only

    // Mixer (mixerCC / mixerNote)
    static let crossfader: UInt8 = 0x1F, headphoneMix: UInt8 = 0x0C
    static func filter(_ deck: Int) -> UInt8 { 0x17 + UInt8(deck) }
    static let browse = Key(note: 0x40, shifted: 0x64) // CC, relative: 0x01 down, 0x7F up
    static let browsePress = Key(note: 0x41, shifted: 0x42)
    static func load(_ deck: Int) -> Key { Key(note: 0x46 + UInt8(deck), shifted: deck == 0 ? 0x68 : 0x7A) }
    static let smartCFX = Key(note: 0x00, shifted: 0x08)
    static let masterLevel: UInt8 = 0x08, headphoneLevel: UInt8 = 0x0D // 14-bit CCs

    // Beat FX (fxNote / fxCC)
    static let fxSelect = Key(note: 0x63, shifted: 0x64)
    static let fxLeft = Key(note: 0x4A, shifted: 0x66), fxRight = Key(note: 0x4B, shifted: 0x6B)
    static let fxOnOff = Key(note: 0x47, shifted: 0x43)
    static let fxLevel: UInt8 = 0x02 // 14-bit CC
    static let fxCH1: UInt8 = 0x10, fxCH2: UInt8 = 0x11 // FX CH SELECT notes, on fxNote and fxNoteCH2

    /// FX CH SELECT, a switch that always rests on CH1, CH2 or CH1&CH2 (MIDI list p.2).
    enum FXSelect: CaseIterable {
        case ch1, ch2, both

        func has(_ deck: Int) -> Bool { self == .both || (self == .ch1) == (deck == 0) }

        /// The position after the app's CH button of `deck` is tapped. The app shows the switch as
        /// two buttons; the last lit one stays lit, because the switch has no "none".
        func toggled(_ deck: Int) -> FXSelect {
            if self == .both { return deck == 0 ? .ch2 : .ch1 }
            return has(deck) ? self : .both
        }

        /// Every move of the switch sends all four notes.
        var messages: [(status: UInt8, note: UInt8, on: Bool)] {
            [(FLX4.fxNote, FLX4.fxCH1, has(0)), (FLX4.fxNote, FLX4.fxCH2, false),
             (FLX4.fxNoteCH2, FLX4.fxCH1, false), (FLX4.fxNoteCH2, FLX4.fxCH2, has(1))]
        }

        /// FX ON/OFF is sent on the second effect channel only in the CH2 position.
        var onOffStatus: UInt8 { self == .ch2 ? FLX4.fxNoteCH2 : FLX4.fxNote }
    }

    enum Light { case off, lit, blinking }

    /// The FX ON/OFF light "blinks when NOTE ON is received, and ... lights up when NOTE OFF is
    /// received" (MIDI list, note 4). `received` is nil until the software has sent either.
    static func fxOnLight(_ received: UInt8?) -> Light {
        guard let received else { return .off }
        return received > 0 ? .blinking : .lit
    }

    /// The CC the platter sends. `vinylMode` is the last value received on the vinyl mode note,
    /// nil if none: the mode starts on.
    static func platterCC(shift: Bool, vinylMode: UInt8?) -> UInt8 {
        shift ? jogSearch : vinylMode == 0 ? jogPlatterVinylOff : jogPlatter
    }

    /// What BEAT SYNC sends when it is let go; it sends nothing when pressed (MIDI list, note 3).
    /// A long press has already sent `syncLong` on, so only its off is left.
    static func syncRelease(shift: Bool, long: Bool) -> [(note: UInt8, on: Bool)] {
        if long { return [(syncLong, false)] }
        let note = shift ? sync.shifted : sync.note
        return [(note, true), (note, false)]
    }

    /// What a channel fader (0 = bottom) sends on its deck when moved with SHIFT held: "From the
    /// bottom to other position" starts, "From other than the bottom to the bottom" goes back
    /// to the cue (MIDI list p.2).
    static func channelFaderStart(from: Double, to: Double) -> UInt8? {
        if from == 0, to > 0 { return faderStart }
        if from > 0, to == 0 { return faderStop }
        return nil
    }

    /// The same for the crossfader (0 = left edge), which starts the deck it moves towards: "From
    /// the right edge to left" starts deck 1 and "From other than right edge to the right edge"
    /// sends it back; deck 2 is the mirror image (MIDI list p.2).
    static func crossfaderStart(from: Double, to: Double) -> [(deck: Int, note: UInt8)] {
        var out: [(deck: Int, note: UInt8)] = []
        if from == 1, to < 1 { out.append((0, faderStart)) }
        if from < 1, to == 1 { out.append((0, faderStop)) }
        if from == 0, to > 0 { out.append((1, faderStart)) }
        if from > 0, to == 0 { out.append((1, faderStop)) }
        return out
    }

    /// Lowest value that lights each step of the channel level meter, from the bottom: green,
    /// green, orange, orange, red (MIDI list p.2).
    static let meterSteps: [UInt8] = [0x26, 0x41, 0x57, 0x65, 0x77]
    static func meterSegments(_ value: UInt8) -> Int { meterSteps.filter { value >= $0 }.count }

    /// SysEx Mixxx sends at startup to ask the controller where its knobs and faders are.
    static let positionQuery: [UInt8] = [0x00, 0x40, 0x05, 0x00, 0x00, 0x04, 0x05, 0x00, 0x50, 0x02]

    /// Mixxx scratches at 720 jog ticks per platter revolution.
    static let jogTicksPerTurn = 720.0

    /// The eight pad modes, in hardware order: four buttons, then the same four with SHIFT.
    enum PadMode: Int, CaseIterable {
        case hotCue, padFX1, beatJump, sampler, stems, padFX2, beatLoop, keyShift

        /// The four buttons on the board. SHIFT + button gives the mode in `shifted`.
        static let buttons: [PadMode] = [.hotCue, .padFX1, .beatJump, .sampler]
        var shifted: PadMode { PadMode(rawValue: rawValue + 4) ?? self }

        /// The Keyboard button (`stems`) is Stems in Mixxx's own mapping and Extended.
        func label(_ profile: Profile = .builtIn) -> String {
            if self == .stems, profile == .rekordbox { return "KEYBOARD" }
            return ["HOT CUE", "PAD FX 1", "BEAT JUMP", "SAMPLER", "STEMS", "PAD FX 2", "BEAT LOOP", "KEY SHIFT"][rawValue]
        }

        /// Note the mode button sends (deckNote); the last four are sent with SHIFT held.
        var modeNote: UInt8 { [0x1B, 0x1E, 0x20, 0x22, 0x69, 0x6B, 0x6D, 0x6F][rawValue] }
        /// Note of pad 1; pad n sends firstPad + n - 1 on padStatus.
        var firstPad: UInt8 { UInt8(rawValue * 0x10) }
    }

    /// Fader position (1 = top) -> tempo value. The hardware sends its minimum at the top ("-")
    /// and its maximum at the bottom ("+"), the opposite of the other faders.
    static func tempoValue(position: Double) -> Double { 1 - position }

    /// Normalised 0...1 value -> 14-bit (MSB, LSB).
    static func split14(_ value: Double) -> (msb: UInt8, lsb: UInt8) {
        let v = Int((min(max(value, 0), 1) * 16383).rounded())
        return (UInt8(v >> 7), UInt8(v & 0x7F))
    }

    /// Relative jog ticks -> CC values centred on 64, split into ±63 chunks.
    static func jogValues(_ ticks: Int) -> [UInt8] {
        var left = ticks, out: [UInt8] = []
        while left != 0 {
            let step = min(max(left, -63), 63)
            out.append(UInt8(64 + step))
            left -= step
        }
        return out
    }
}

/// MIDI 1.0 messages packed as Universal MIDI Packets (what CoreMIDI's event lists carry).
enum UMP {
    static func pack(_ status: UInt8, _ data1: UInt8, _ data2: UInt8) -> UInt32 {
        0x2000_0000 | UInt32(status) << 16 | UInt32(data1 & 0x7F) << 8 | UInt32(data2 & 0x7F)
    }

    /// A time span as a UMP jitter-reduction timestamp (utility message, 1/31250 s units, at most
    /// about two seconds). The tests ask for it to see how long a touch took to become a message.
    static func delay(_ seconds: Double) -> UInt32 {
        0x0020_0000 | UInt32(min(max(seconds, 0) * 31250, 0xFFFF).rounded())
    }

    /// Reassembles SysEx7 packets (message type 3) into payloads without the F0 / F7 framing.
    struct SysExAssembler {
        private var pending: [UInt8] = []

        mutating func feed(_ words: [UInt32]) -> [[UInt8]] {
            var out: [[UInt8]] = [], i = 0
            while i < words.count {
                let w = words[i], type = w >> 28
                if type == 0x3, i + 1 < words.count {
                    let next = words[i + 1], status = w >> 20 & 0xF, count = Int(w >> 16 & 0xF)
                    let bytes = [w >> 8, w, next >> 24, next >> 16, next >> 8, next].map { UInt8($0 & 0xFF) }
                    if status <= 1 { pending = [] } // complete or start
                    pending += bytes.prefix(count)
                    if status == 0 || status == 3 { out.append(pending); pending = [] }
                }
                i += UMP.sizes[Int(type)]
            }
            return out
        }
    }

    static let sizes = [1, 1, 1, 2, 2, 4, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4] // words per message type

    /// Extracts MIDI 1.0 channel voice messages, skipping other packet types by their size.
    static func shortMessages(_ words: [UInt32]) -> [(UInt8, UInt8, UInt8)] {
        var out: [(UInt8, UInt8, UInt8)] = [], i = 0
        while i < words.count {
            let w = words[i]
            if w >> 28 == 0x2 { out.append((UInt8(w >> 16 & 0xFF), UInt8(w >> 8 & 0x7F), UInt8(w & 0x7F))) }
            i += sizes[Int(w >> 28)]
        }
        return out
    }
}
