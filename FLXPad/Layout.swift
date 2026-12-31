import CoreAudioKit
import SwiftUI
import UIKit

@main
struct FLXPadApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

/// iPadOS's own screen with the "Advertise MIDI Service" switch: with it on, a computer can connect
/// to the iPad as a Bluetooth MIDI device (on a Mac: Audio MIDI Setup > MIDI Studio > Bluetooth).
struct BluetoothMIDI: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UINavigationController {
        UINavigationController(rootViewController: CABTMIDILocalPeripheralViewController())
    }

    func updateUIViewController(_ controller: UINavigationController, context: Context) {}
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
        if let control = view as? ControlView, !control.label.isEmpty {
            view.accessibilityLabel = control.label.replacingOccurrences(of: "\n", with: " ")
        }
        return view
    }
    func updateUIView(_ view: V, context: Context) {}
}

struct ContentView: View {
    @ObservedObject private var midi = MIDI.shared
    @AppStorage(Profile.key) private var profile = Profile.builtIn

    /// iPadOS 26 treats the top 32 points of every app as its window's title bar: two quick taps
    /// there shrink the app into a window, whatever is under them (measured on an iPad with
    /// 26.0.1; no setting of the app switches it off). So no control reaches into that strip.
    static func timing(_ midi: MIDI) -> String {
#if DEBUG
        if MIDI.timesTouches { return " · answers " + midi.answers.map { String(format: "%.1f", $0 * 1000) }.joined(separator: " ") }
#endif
        return ""
    }

    static let titleBar: CGFloat = {
        if #available(iOS 26, *) { return 28 }
        return 0
    }()

    var body: some View {
        HStack(spacing: 10) {
            DeckView(deck: 0)
            MixerView(peers: midi.peers, mixxx: midi.mixxxAlive, timing: ContentView.timing(midi), profile: $profile)
                .frame(width: 330)
            DeckView(deck: 1)
        }
        .padding(10)
        .padding(.top, ContentView.titleBar)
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
/// `light: false` is for the buttons whose light the software cannot set (no MIDI-OUT in the MIDI list).
func deckKey(_ id: String, _ label: String, _ key: FLX4.Key, deck: Int, color: UIColor = .systemOrange,
             light: Bool = true) -> some View {
    let status = FLX4.deckNote(deck)
    var sent = key.note
    return Control("d\(deck + 1).\(id)") {
        let v = PadView(label, color: color) { down in
            if down { sent = decks[deck].shift ? key.shifted : key.note }
            MIDI.shared.note(status, sent, down)
        }
        if light { v.led = { ledKey(status, key.note) } }
        return v
    }
}

/// Mixer / FX button whose SHIFT variant depends on either SHIFT. `status` is read at each press.
/// These buttons have no light the software can set.
func globalKey(_ id: String, _ label: String, status: @escaping () -> UInt8, _ key: FLX4.Key,
               color: UIColor = .systemOrange, configure: @escaping (PadView) -> Void = { _ in }) -> some View {
    var sent = (status: status(), note: key.note)
    return Control(id) {
        let v = PadView(label, color: color) { down in
            if down { sent = (status(), anyShift ? key.shifted : key.note) }
            MIDI.shared.note(sent.status, sent.note, down)
        }
        configure(v)
        return v
    }
}

func globalKey(_ id: String, _ label: String, status: UInt8, _ key: FLX4.Key, color: UIColor = .systemOrange) -> some View {
    globalKey(id, label, status: { status }, key, color: color)
}

/// BEAT SYNC sends nothing when pressed, only when let go (MIDI list, note 3): a short press sends
/// its note on and off together. Held for `syncLongSeconds` it sends the long-press note instead,
/// on at that moment and off at release; when the board sends that one is not documented.
func syncKey(deck: Int) -> some View {
    let status = FLX4.deckNote(deck)
    var hold: DispatchWorkItem?, long = false, shifted = false
    return Control("d\(deck + 1).sync") {
        let v = PadView("BEAT\nSYNC", color: .systemCyan) { down in
            if down {
                shifted = decks[deck].shift
                guard !shifted else { return } // SHIFT + BEAT SYNC has no long press
                let item = DispatchWorkItem { long = true; MIDI.shared.note(status, FLX4.syncLong, true) }
                hold = item
                DispatchQueue.main.asyncAfter(deadline: .now() + FLX4.syncLongSeconds, execute: item)
            } else {
                hold?.cancel()
                hold = nil
                for message in FLX4.syncRelease(shift: shifted, long: long) {
                    MIDI.shared.note(status, message.note, message.on)
                }
                long = false
            }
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
                // Named as printed on the board (manual p.15-16).
                deckKey("loopIn", "IN", FLX4.loopIn, deck: deck)
                deckKey("loopOut", "OUT", FLX4.loopOut, deck: deck)
                deckKey("reloop", "4 BEAT\nEXIT", FLX4.reloop, deck: deck, light: false)
                deckKey("callLeft", "◀ CUE/\nLOOP CALL", FLX4.callLeft, deck: deck, color: .systemGray, light: false)
                deckKey("callRight", "CUE/ ▶\nLOOP CALL", FLX4.callRight, deck: deck, color: .systemGray, light: false)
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
            v.blinking = { current() == mode.shifted }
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
    /// Test only: how long the software took to answer each press, in milliseconds.
    let timing: String
    @Binding var profile: Profile
    @State private var bluetooth = false

    var body: some View {
        VStack(spacing: 8) {
            Text(status)
                .font(.caption.bold())
                .foregroundColor(mixxx ? .green : .orange)
                .lineLimit(1)
                .accessibilityIdentifier("status")
                .contentShape(Rectangle())
                .onTapGesture { bluetooth = true } // the status line opens iPadOS's Bluetooth MIDI switch
                .sheet(isPresented: $bluetooth) { BluetoothMIDI() }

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
                        MIDI.shared.tap(FLX4.mixerNote, anyShift ? FLX4.browsePress.shifted : FLX4.browsePress.note)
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
                        KnobView("LEVEL", value: 0, color: .systemRed) { MIDI.shared.cc14(FLX4.fxCC, FLX4.fxLevel, $0) }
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
                        fxOnKey
                    }
                    .frame(height: 40)
                    Spacer()
                }
                .frame(width: 78)
                ChannelStrip(deck: 1)
            }

            Control("crossfader") { () -> FaderView in
                var last = 0.5
                return FaderView("", value: last, center: 0.5, horizontal: true, thumb: 56) { value in
                    MIDI.shared.cc14(FLX4.mixerCC, FLX4.crossfader, value)
                    if anyShift { // fader start
                        for start in FLX4.crossfaderStart(from: last, to: value) {
                            MIDI.shared.tap(FLX4.deckNote(start.deck), start.note)
                        }
                    }
                    last = value
                }
            }
            .frame(height: 64)
        }
    }

    /// Whether Mixxx is there, then what carries the MIDI (Wi-Fi peer, computer or simulator bridge).
    private var status: String {
        if peers.isEmpty { return "○ Waiting for a connection…" }
        return (mixxx ? "● Mixxx connected · " : "○ No Mixxx · ") + peers.joined(separator: ", ") + timing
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

    /// FX CH SELECT is one switch on the board; here its two channels are two buttons, of which
    /// at least one is lit. Every change sends the four notes of the new position.
    private func fxChannel(_ deck: Int) -> some View {
        Control("fx.ch\(deck + 1)") {
            PadView("CH\(deck + 1)", color: .systemRed, lit: { fxSelect.has(deck) }) { down in
                let next = fxSelect.toggled(deck)
                guard down, next != fxSelect else { return }
                fxSelect = next
                MIDI.shared.sendFXSelect()
                NotificationCenter.default.post(name: .ledChanged, object: nil) // repaint both buttons
            }
        }
    }

    /// FX ON/OFF is sent on the channel FX CH SELECT picks. Its light "blinks when NOTE ON is
    /// received, and ... lights up when NOTE OFF is received" (MIDI list, note 4).
    private var fxOnKey: some View {
        let light = ledKey(FLX4.fxNote, FLX4.fxOnOff.note)
        return globalKey("fx.on", "ON", status: { fxSelect.onOffStatus }, FLX4.fxOnOff, color: .systemRed) { v in
            v.led = { light }
            v.steady = { FLX4.fxOnLight(MIDI.shared.received(light)) == .lit }
            v.blinking = { FLX4.fxOnLight(MIDI.shared.received(light)) == .blinking }
        }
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
                Control("d\(deck + 1).volume") { () -> FaderView in
                    var last = 1.0
                    return FaderView("VOL", value: last) { value in
                        MIDI.shared.cc14(cc, FLX4.volume, value)
                        if anyShift, let note = FLX4.channelFaderStart(from: last, to: value) { // fader start
                            MIDI.shared.tap(FLX4.deckNote(deck), note)
                        }
                        last = value
                    }
                }
            }
            .frame(maxHeight: .infinity)
        }
    }
}
