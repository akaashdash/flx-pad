import SwiftUI
import UIKit

@main
struct FLXPadApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

/// Hosts one UIKit control; SwiftUI only does the layout.
struct Control<V: UIView>: UIViewRepresentable {
    let id: String
    let make: () -> V
    init(_ id: String, _ make: @escaping () -> V) { self.id = id; self.make = make }
    func makeUIView(context: Context) -> V {
        let view = make()
        view.isAccessibilityElement = true
        view.accessibilityIdentifier = id // used by the UI tests
        return view
    }
    func updateUIView(_ view: V, context: Context) {}
}

struct ContentView: View {
    @ObservedObject private var midi = MIDI.shared
    @AppStorage(Profile.key) private var profile = Profile.builtIn

    var body: some View {
        HStack(spacing: 10) {
            DeckView(deck: 0)
            MixerView(peers: midi.peers, mixxx: midi.mixxxAlive, profile: $profile).frame(width: 330)
            DeckView(deck: 1)
        }
        .padding(10)
        .background(Color(white: 0.06).ignoresSafeArea())
        .preferredColorScheme(.dark)
        .statusBarHidden()
        .persistentSystemOverlays(.hidden)
        .defersSystemGestures(on: .all)
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onChange(of: profile) { _ in // repaint labels and dimming
            DispatchQueue.main.async { NotificationCenter.default.post(name: .ledChanged, object: nil) }
        }
    }
}

// MARK: - Building blocks

/// Deck button: sends the SHIFT variant while SHIFT is held, and releases the same note it pressed.
func deckKey(_ id: String, _ label: String, _ key: FLX4.Key, deck: Int, color: UIColor = .systemOrange) -> some View {
    let status = FLX4.deckNote(deck)
    var sent = key.note
    return Control("d\(deck + 1).\(id)") {
        let v = PadView(label, color: color) { down in
            if down { sent = decks[deck].shift ? key.shifted : key.note }
            MIDI.shared.note(status, sent, down)
        }
        v.led = { ledKey(status, key.note) }
        return v
    }
}

/// Mixer / FX button whose SHIFT variant depends on either SHIFT.
func globalKey(_ id: String, _ label: String, status: UInt8, _ key: FLX4.Key, color: UIColor = .systemOrange) -> some View {
    var sent = key.note
    return Control(id) {
        let v = PadView(label, color: color) { down in
            if down { sent = anyShift ? key.shifted : key.note }
            MIDI.shared.note(status, sent, down)
        }
        v.led = { ledKey(status, key.note) }
        return v
    }
}

/// BEAT SYNC: a press sends 0x58; holding it also sends 0x5C (hardware long press; the 1 s delay is a guess).
func syncKey(deck: Int) -> some View {
    let status = FLX4.deckNote(deck)
    var sent = FLX4.sync.note
    var hold: DispatchWorkItem?, held = false
    return Control("d\(deck + 1).sync") {
        let v = PadView("BEAT\nSYNC", color: .systemCyan) { down in
            if down {
                sent = decks[deck].shift ? FLX4.sync.shifted : FLX4.sync.note
                if sent == FLX4.sync.note {
                    let item = DispatchWorkItem { held = true; MIDI.shared.note(status, FLX4.syncLong, true) }
                    hold = item
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1, execute: item)
                }
            } else {
                hold?.cancel()
                hold = nil
                if held { held = false; MIDI.shared.note(status, FLX4.syncLong, false) }
            }
            MIDI.shared.note(status, sent, down)
        }
        v.led = { ledKey(status, FLX4.sync.note) }
        return v
    }
}

func knob(_ id: String, _ label: String, status: UInt8, cc: UInt8, color: UIColor = .systemOrange) -> some View {
    Control(id) { KnobView(label, color: color) { MIDI.shared.cc14(status, cc, $0) } }
}

// MARK: - Deck

struct DeckView: View {
    let deck: Int

    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 6) {
                deckKey("loopIn", "LOOP\nIN", FLX4.loopIn, deck: deck)
                deckKey("loopOut", "LOOP\nOUT", FLX4.loopOut, deck: deck)
                deckKey("reloop", "RELOOP\nEXIT", FLX4.reloop, deck: deck)
                deckKey("callLeft", "◀ CUE/\nLOOP CALL", FLX4.callLeft, deck: deck, color: .systemGray)
                deckKey("callRight", "CUE/ ▶\nLOOP CALL", FLX4.callRight, deck: deck, color: .systemGray)
            }
            .frame(height: 44)

            HStack(spacing: 8) {
                Control("d\(deck + 1).jog") { JogView(deck: deck) }
                    .aspectRatio(1, contentMode: .fit)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                Control("d\(deck + 1).tempo") {
                    FaderView("TEMPO", value: 0.5, center: 0.5) { MIDI.shared.cc14(FLX4.deckCC(deck), FLX4.tempo, FLX4.tempoValue(position: $0)) }
                }
                .frame(width: 52)
            }

            HStack(spacing: 8) {
                VStack(spacing: 6) {
                    Control("d\(deck + 1).shift") {
                        PadView("SHIFT", color: .white, latching: MIDI.latchShift) { down in
                            decks[deck].shift = down
                            MIDI.shared.note(FLX4.deckNote(deck), FLX4.shift, down)
                        }
                    }
                    syncKey(deck: deck)
                    deckKey("cue", "CUE", FLX4.cue, deck: deck, color: .systemOrange)
                    deckKey("play", "▶︎ ‖", FLX4.play, deck: deck, color: .systemGreen)
                }
                .frame(width: 76)
                PadsView(deck: deck)
            }
            .frame(height: 330)
        }
    }
}

struct PadsView: View {
    let deck: Int
    var body: some View {
        VStack(spacing: 6) {
            HStack(spacing: 6) {
                ForEach(FLX4.PadMode.buttons, id: \.self) { modeButton($0) }
            }
            .frame(height: 48)
            ForEach([0, 4], id: \.self) { row in
                HStack(spacing: 6) {
                    ForEach(row..<row + 4, id: \.self) { pad($0) }
                }
            }
        }
    }

    /// One of the board's four mode buttons; with this deck's SHIFT held it selects the second mode.
    private func modeButton(_ mode: FLX4.PadMode) -> some View {
        var sent = mode
        return Control("d\(deck + 1).mode.\(mode)") {
            let current = { decks[deck].padMode }
            let v = PadView("", color: mode.color, lit: { current() == mode || current() == mode.shifted },
                            title: { mode.label(Profile.current) }) { down in
                if down {
                    sent = decks[deck].shift ? mode.shifted : mode
                    decks[deck].padMode = sent
                    NotificationCenter.default.post(name: .ledChanged, object: nil) // repaint for the new mode
                }
                MIDI.shared.note(FLX4.deckNote(deck), sent.modeNote, down)
            }
            v.shiftTitle = { mode.shifted.label(Profile.current) }
            v.shiftActive = { current() == mode.shifted }
            if mode == .padFX1 { v.dimmed = { !Profile.current.supports(.padFX) } }
            return v
        }
    }

    private func pad(_ index: Int) -> some View {
        var sent = (status: UInt8(0), note: UInt8(0))
        return Control("d\(deck + 1).pad\(index + 1)") {
            let v = PadView("", color: .systemGray) { down in // blank, like the hardware
                if down {
                    let state = decks[deck]
                    sent = (FLX4.padStatus(deck, shift: state.shift), state.padMode.firstPad + UInt8(index))
                }
                MIDI.shared.note(sent.status, sent.note, down)
            }
            v.led = { ledKey(FLX4.padStatus(deck, shift: false), decks[deck].padMode.firstPad + UInt8(index)) }
            return v
        }
    }
}

extension FLX4.PadMode {
    var color: UIColor {
        [UIColor.systemPink, .systemIndigo, .systemBlue, .systemPurple][rawValue % 4]
    }
}

// MARK: - Mixer

struct MixerView: View {
    let peers: [String]
    let mixxx: Bool
    @Binding var profile: Profile

    var body: some View {
        VStack(spacing: 8) {
            Text(status)
                .font(.caption.bold())
                .foregroundColor(mixxx ? .green : .orange)
                .lineLimit(1)
                .accessibilityIdentifier("status")

            Picker("Mapping", selection: $profile) {
                ForEach(Profile.allCases, id: \.self) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            .accessibilityIdentifier("profile")

            HStack(spacing: 6) {
                globalKey("load1", "LOAD\n1", status: FLX4.mixerNote, FLX4.load(0))
                Control("browse") {
                    EncoderView(onStep: { step in
                        MIDI.shared.send(FLX4.mixerCC, anyShift ? FLX4.browse.shifted : FLX4.browse.note, step > 0 ? 0x01 : 0x7F)
                    }, onPress: {
                        let note = anyShift ? FLX4.browsePress.shifted : FLX4.browsePress.note
                        MIDI.shared.note(FLX4.mixerNote, note, true)
                        MIDI.shared.note(FLX4.mixerNote, note, false)
                    })
                }
                .frame(width: 130)
                globalKey("load2", "LOAD\n2", status: FLX4.mixerNote, FLX4.load(1))
            }
            .frame(height: 64)

            HStack(spacing: 6) {
                levelKnob("masterLevel", "MASTER", cc: FLX4.masterLevel)
                smartCFXKey
                levelKnob("headLevel", "PHONES", cc: FLX4.headphoneLevel)
            }
            .frame(height: 58)

            HStack(spacing: 6) {
                ChannelStrip(deck: 0)
                VStack(spacing: 8) {
                    knob("headMix", "HEAD MIX", status: FLX4.mixerCC, cc: FLX4.headphoneMix, color: .systemGray).frame(height: 64)
                    Text("BEAT FX").font(.caption2.bold()).foregroundColor(.red).padding(.top, 8)
                    Control("fx.level") {
                        KnobView("LEVEL", value: 0, color: .systemRed) {
                            MIDI.shared.send(FLX4.fxCC, FLX4.fxLevel, UInt8(($0 * 127).rounded()))
                        }
                    }
                    .frame(height: 64)
                    Group {
                        globalKey("fx.select", "SELECT", status: FLX4.fxNote, FLX4.fxSelect, color: .systemRed)
                        HStack(spacing: 4) {
                            globalKey("fx.left", "◀", status: FLX4.fxNote, FLX4.fxLeft, color: .systemRed)
                            globalKey("fx.right", "▶", status: FLX4.fxNote, FLX4.fxRight, color: .systemRed)
                        }
                        fxChannel(0)
                        fxChannel(1)
                        globalKey("fx.on", "ON", status: FLX4.fxNote, FLX4.fxOnOff, color: .systemRed)
                    }
                    .frame(height: 40)
                    Spacer()
                }
                .frame(width: 78)
                ChannelStrip(deck: 1)
            }

            Control("crossfader") {
                FaderView("", value: 0.5, center: 0.5, horizontal: true, thumb: 56) {
                    MIDI.shared.cc14(FLX4.mixerCC, FLX4.crossfader, $0)
                }
            }
            .frame(height: 64)
        }
    }

    /// Whether Mixxx is there, then what carries the MIDI (Wi-Fi peer, computer or simulator bridge).
    private var status: String {
        if peers.isEmpty { return "○ Waiting for a connection…" }
        return (mixxx ? "● Mixxx connected · " : "○ No Mixxx · ") + peers.joined(separator: ", ")
    }

    private func levelKnob(_ id: String, _ label: String, cc: UInt8) -> some View {
        Control(id) {
            let v = KnobView(label, color: .systemGray) { MIDI.shared.cc14(FLX4.mixerCC, cc, $0) }
            v.dimmed = { !Profile.current.supports(.outputLevels) }
            return v
        }
    }

    private var smartCFXKey: some View {
        var sent = FLX4.smartCFX.note
        return Control("smartCFX") {
            let v = PadView("SMART\nCFX", color: .systemTeal) { down in
                if down { sent = anyShift ? FLX4.smartCFX.shifted : FLX4.smartCFX.note }
                MIDI.shared.note(FLX4.mixerNote, sent, down)
            }
            v.led = { ledKey(FLX4.mixerNote, FLX4.smartCFX.note) }
            v.dimmed = { !Profile.current.supports(.smartCFX) }
            return v
        }
    }

    /// One position of the Beat FX channel lever, as an on/off toggle.
    private func fxChannel(_ deck: Int) -> some View {
        let (status, note) = FLX4.fxChannel(deck)
        return Control("fx.ch\(deck + 1)") { PadView("CH\(deck + 1)", color: .systemRed, latching: true) { MIDI.shared.note(status, note, $0) } }
    }
}

struct ChannelStrip: View {
    let deck: Int

    var body: some View {
        let cc = FLX4.deckCC(deck)
        VStack(spacing: 4) {
            Group {
                knob("d\(deck + 1).trim", "TRIM", status: cc, cc: FLX4.trim, color: .systemGray)
                knob("d\(deck + 1).eqHi", "HI", status: cc, cc: FLX4.eqHi)
                knob("d\(deck + 1).eqMid", "MID", status: cc, cc: FLX4.eqMid)
                knob("d\(deck + 1).eqLow", "LOW", status: cc, cc: FLX4.eqLow)
                knob("d\(deck + 1).cfx", "CFX", status: FLX4.mixerCC, cc: FLX4.filter(deck), color: .systemTeal)
            }
            .frame(minHeight: 44, maxHeight: 62)
            deckKey("headphones", "CUE 🎧", FLX4.headphoneCue, deck: deck).frame(height: 34)
            HStack(spacing: 4) {
                Control("d\(deck + 1).meter") { () -> MeterView in
                    let m = MeterView(label: "")
                    m.led = { ledKey(cc, FLX4.vuMeter) }
                    return m
                }
                .frame(width: 8)
                Control("d\(deck + 1).volume") { FaderView("VOL", value: 1) { MIDI.shared.cc14(cc, FLX4.volume, $0) } }
            }
            .frame(maxHeight: .infinity)
        }
    }
}
