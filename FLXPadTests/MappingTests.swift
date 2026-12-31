import XCTest
@testable import FLXPad

/// Every message the app can send, built from the tables in FLX4.swift the way Layout.swift and
/// Controls.swift combine them, checked against the XML of each mapping the app can be paired with.
/// A message the mapping does not bind must be listed here as ignored, and the other way round.
final class MappingTests: XCTestCase {
    /// The address of a message: status byte and note or CC number.
    private struct Address: Hashable, Comparable, CustomStringConvertible {
        let status: UInt8, data1: UInt8

        init(_ status: UInt8, _ data1: UInt8) {
            self.status = status
            self.data1 = data1
        }

        var description: String { String(format: "%02X %02X", status, data1) }

        static func < (a: Address, b: Address) -> Bool { (a.status, a.data1) < (b.status, b.data1) }
    }

    private static let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()

    private static func xml(_ profile: Profile) -> URL {
        let dist = root.appendingPathComponent("mappings/dist")
        switch profile {
        case .builtIn:
            return URL(fileURLWithPath: "/Applications/Mixxx.app/Contents/Resources/controllers/Pioneer-DDJ-FLX4.midi.xml")
        case .rekordbox: return dist.appendingPathComponent("Pioneer-DDJ-FLX4-flxpad-rekordbox.midi.xml")
        case .extended: return dist.appendingPathComponent("Pioneer-DDJ-FLX4-flxpad-extended.midi.xml")
        }
    }

    // MARK: - What the app sends

    private static func deckKeys() -> [FLX4.Key] {
        [FLX4.play, FLX4.cue, FLX4.sync, FLX4.loopIn, FLX4.loopOut, FLX4.reloop, FLX4.callLeft, FLX4.callRight,
         FLX4.headphoneCue, FLX4.jogTouch]
    }

    private static func pads(_ mode: FLX4.PadMode, _ deck: Int, shift: Bool, _ pads: ClosedRange<Int> = 1...8) -> [Address] {
        pads.map { Address(FLX4.padStatus(deck, shift: shift), mode.firstPad + UInt8($0 - 1)) }
    }

    private static func fourteenBit(_ status: UInt8, _ cc: UInt8) -> [Address] {
        [Address(status, cc), Address(status, cc + 0x20)]
    }

    private static func sent() -> Set<Address> {
        var out: [Address] = []
        for deck in 0...1 {
            let note = FLX4.deckNote(deck), cc = FLX4.deckCC(deck)
            out += deckKeys().flatMap { [Address(note, $0.note), Address(note, $0.shifted)] }
            out += [Address(note, FLX4.shift), Address(note, FLX4.syncLong)]
            out += [Address(note, FLX4.faderStart), Address(note, FLX4.faderStop)]
            for mode in FLX4.PadMode.allCases {
                out.append(Address(note, mode.modeNote))
                out += pads(mode, deck, shift: false) + pads(mode, deck, shift: true)
            }
            out += [FLX4.jogPlatter, FLX4.jogPlatterVinylOff, FLX4.jogSearch, FLX4.jogSide].map { Address(cc, $0) }
            out += [FLX4.tempo, FLX4.volume, FLX4.trim, FLX4.eqHi, FLX4.eqMid, FLX4.eqLow]
                .flatMap { fourteenBit(cc, $0) }
            out += fourteenBit(FLX4.mixerCC, FLX4.filter(deck))
            out += [FLX4.load(deck).note, FLX4.load(deck).shifted].map { Address(FLX4.mixerNote, $0) }
        }
        // FX CH SELECT sends the same four notes in every position, and FX ON/OFF follows it.
        for position in FLX4.FXSelect.allCases {
            out += position.messages.map { Address($0.status, $0.note) }
            out += [FLX4.fxOnOff.note, FLX4.fxOnOff.shifted].map { Address(position.onOffStatus, $0) }
        }
        out += [FLX4.crossfader, FLX4.headphoneMix, FLX4.masterLevel, FLX4.headphoneLevel]
            .flatMap { fourteenBit(FLX4.mixerCC, $0) }
        out += [FLX4.browse.note, FLX4.browse.shifted].map { Address(FLX4.mixerCC, $0) }
        out += [FLX4.browsePress, FLX4.smartCFX].flatMap { [Address(FLX4.mixerNote, $0.note), Address(FLX4.mixerNote, $0.shifted)] }
        out += [FLX4.fxSelect, FLX4.fxLeft, FLX4.fxRight]
            .flatMap { [Address(FLX4.fxNote, $0.note), Address(FLX4.fxNote, $0.shifted)] }
        out += fourteenBit(FLX4.fxCC, FLX4.fxLevel)
        return Set(out)
    }

    // MARK: - Ignored by each mapping

    /// Messages the app sends that the mapping leaves unbound, on purpose.
    private static func ignored(by profile: Profile) -> Set<Address> {
        // FX CH SELECT: every mapping reads CH1 from the first effect channel and CH2 from the second,
        // and none binds the two notes that are always off.
        var out = [Address(FLX4.fxNote, FLX4.fxCH2), Address(FLX4.fxNoteCH2, FLX4.fxCH1)]
        // SHIFT + Beat FX arrows: only the rekordbox-style mapping uses them (to move between effect slots).
        if profile != .rekordbox {
            out += [FLX4.fxLeft.shifted, FLX4.fxRight.shifted].map { Address(FLX4.fxNote, $0) }
            // MASTER and PHONES level: on the real FLX4 these set the hardware outputs.
            out += [FLX4.masterLevel, FLX4.headphoneLevel].flatMap { fourteenBit(FLX4.mixerCC, $0) }
        }
        for deck in 0...1 {
            // Fader start: only the rekordbox-style mapping binds it.
            if profile != .rekordbox {
                out += [FLX4.faderStart, FLX4.faderStop].map { Address(FLX4.deckNote(deck), $0) }
            }
            switch profile {
            case .builtIn:
                // No Pad FX in Mixxx's own mapping.
                for mode in [FLX4.PadMode.padFX1, .padFX2] {
                    out += pads(mode, deck, shift: false) + pads(mode, deck, shift: true)
                }
                // SHIFT + BEAT JUMP pads: only 7 and 8 (jump size) do something.
                out += pads(.beatJump, deck, shift: true, 1...6)
                out += pads(.beatLoop, deck, shift: true)
            case .extended:
                // ElHanko's base has nothing on the SHIFT layer of BEAT JUMP and BEAT LOOP.
                out += pads(.beatJump, deck, shift: true) + pads(.beatLoop, deck, shift: true)
            case .rekordbox:
                // As in rekordbox: SHIFT + BEAT JUMP pads 7 and 8 change the jump size, the rest nothing.
                out += pads(.beatJump, deck, shift: true, 1...6) + pads(.beatLoop, deck, shift: true)
            }
        }
        if profile == .builtIn {
            // LEVEL/DEPTH is read from its MSB alone.
            out.append(Address(FLX4.fxCC, FLX4.fxLevel + 0x20))
            // No Smart CFX, and no SHIFT + LOAD.
            out += [FLX4.smartCFX.note, FLX4.smartCFX.shifted].map { Address(FLX4.mixerNote, $0) }
            out += [0, 1].map { Address(FLX4.mixerNote, FLX4.load($0).shifted) }
        }
        return Set(out)
    }

    // MARK: - Tests

    /// Collects (status, midino) of each <control> in <controls>; <outputs> are not inputs.
    private final class Bindings: NSObject, XMLParserDelegate {
        var found: Set<Address> = []
        private var inControls = false, text = ""
        private var status: UInt8?, data1: UInt8?

        func parser(_ parser: XMLParser, didStartElement name: String, namespaceURI: String?,
                    qualifiedName: String?, attributes: [String: String]) {
            if name == "controls" { inControls = true }
            if name == "control" { status = nil; data1 = nil }
            text = ""
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) { text += string }

        func parser(_ parser: XMLParser, didEndElement name: String, namespaceURI: String?, qualifiedName: String?) {
            let value = UInt8(text.trimmingCharacters(in: .whitespacesAndNewlines).dropFirst(2), radix: 16)
            switch name {
            case "status": status = value
            case "midino": data1 = value
            case "control": if inControls, let status, let data1 { found.insert(Address(status, data1)) }
            case "controls": inControls = false
            default: break
            }
            text = ""
        }
    }

    private func bound(_ profile: Profile) throws -> Set<Address> {
        let url = Self.xml(profile)
        let parser = XMLParser(data: try Data(contentsOf: url))
        let bindings = Bindings()
        parser.delegate = bindings
        XCTAssertTrue(parser.parse(), "cannot parse \(url.path)")
        XCTAssertGreaterThan(bindings.found.count, 200, url.path)
        return bindings.found
    }

    func testEveryMessageIsBoundOrListedAsIgnored() throws {
        let sent = Self.sent()
        for profile in Profile.allCases {
            let unbound = sent.subtracting(try bound(profile))
            let ignored = Self.ignored(by: profile)
            XCTAssertEqual(unbound.subtracting(ignored).sorted(), [], "\(profile): unbound and not listed")
            XCTAssertEqual(ignored.subtracting(unbound).sorted(), [], "\(profile): listed as ignored, but bound or never sent")
        }
    }

    /// The app dims a control exactly when the mapping ignores it.
    func testDimmingMatchesTheMappings() throws {
        let features: [(Profile.Feature, [Address])] = [
            (.padFX, [0, 1].flatMap { deck in
                [FLX4.PadMode.padFX1, .padFX2].flatMap { Self.pads($0, deck, shift: false) + Self.pads($0, deck, shift: true) }
            }),
            (.smartCFX, [Address(FLX4.mixerNote, FLX4.smartCFX.note), Address(FLX4.mixerNote, FLX4.smartCFX.shifted)]),
            (.outputLevels, Self.fourteenBit(FLX4.mixerCC, FLX4.masterLevel)
                + Self.fourteenBit(FLX4.mixerCC, FLX4.headphoneLevel)),
        ]
        for profile in Profile.allCases {
            let bound = try bound(profile)
            for (feature, messages) in features {
                XCTAssertEqual(profile.supports(feature), bound.isSuperset(of: messages), "\(profile) \(feature)")
                XCTAssertEqual(!profile.supports(feature), bound.isDisjoint(with: messages), "\(profile) \(feature)")
            }
        }
    }

    /// `sent()` mirrors the tables by hand, so a new entry in FLX4.swift must be added to it.
    func testNoTableEntryIsMissingFromThisTest() throws {
        let known: Set<String> = [
            // used by sent()
            "deckNote", "deckCC", "padStatus", "mixerNote", "mixerCC", "fxNote", "fxCC", "shift", "play", "cue",
            "sync", "syncLong", "loopIn", "loopOut", "reloop", "callLeft", "callRight", "headphoneCue", "jogTouch",
            "jogPlatter", "jogPlatterVinylOff", "jogSearch", "jogSide", "tempo", "volume", "trim", "eqHi", "eqMid",
            "eqLow", "crossfader", "headphoneMix", "filter", "browse", "browsePress", "load", "smartCFX",
            "masterLevel", "headphoneLevel", "fxSelect", "fxLeft", "fxRight", "fxOnOff", "fxLevel", "faderStart",
            "faderStop",
            // used by sent() through FXSelect
            "fxNoteCH2", "fxCH1", "fxCH2",
            // not messages the app sends
            "vuMeter", "vinylMode", "positionQuery", "jogTicksPerTurn", "buttons", "tempoValue", "split14",
            "jogValues", "syncRelease", "syncLongSeconds", "meterSteps", "meterSegments", "fxOnLight", "platterCC",
            "channelFaderStart", "crossfaderStart",
        ]
        let source = try String(contentsOf: Self.root.appendingPathComponent("FLXPad/FLX4.swift"), encoding: .utf8)
        let function = try NSRegularExpression(pattern: #"static func (\w+)"#)
        let constant = try NSRegularExpression(pattern: #"(\w+)\s*(?::\s*[\[\]\w]+\s*)?="#)
        let layout = source.components(separatedBy: "enum UMP")[0] // the FLX4 tables, not the packet code
        var names: Set<String> = []
        for line in layout.components(separatedBy: "\n").map({ $0.trimmingCharacters(in: .whitespaces) }) {
            let pattern = line.hasPrefix("static func") ? function : constant
            guard line.hasPrefix("static ") else { continue }
            for match in pattern.matches(in: line, range: NSRange(line.startIndex..., in: line)) {
                names.insert(String(line[Range(match.range(at: 1), in: line)!]))
            }
        }
        XCTAssertEqual(names.subtracting(known).sorted(), [], "new in FLX4.swift: add it to MappingTests")
        XCTAssertEqual(known.subtracting(names).sorted(), [], "gone from FLX4.swift")
        XCTAssertEqual(FLX4.PadMode.allCases.count, 8)
    }
}
