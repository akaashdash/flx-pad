import CoreMIDI
import Foundation
import Network

extension Notification.Name {
    /// Posted on the main thread; `object` is the changed key (UInt16), or nil to redraw everything.
    static let ledChanged = Notification.Name("FLXPad.ledChanged")
    /// Asks every knob and fader to send its current position.
    static let resendPositions = Notification.Name("FLXPad.resendPositions")
}

func ledKey(_ status: UInt8, _ data1: UInt8) -> UInt16 { UInt16(status) << 8 | UInt16(data1) }

/// Per-deck controller state that the real FLX4 keeps in its firmware.
final class DeckState {
    var shift = false
    var padMode = FLX4.PadMode.hotCue
}
let decks = [DeckState(), DeckState()]
var anyShift: Bool { decks.contains { $0.shift } }
/// Where the FX CH SELECT switch is. The app starts on CH1.
var fxSelect = FLX4.FXSelect.ch1

/// Sends to every MIDI destination: the network (RTP-MIDI) session for Wi-Fi, and the computer
/// when the iPad is enabled over USB in the Mac's Audio MIDI Setup.
final class MIDI: ObservableObject {
    static let shared = MIDI()

    /// SHIFT stays on until tapped again. Only in the simulator, where a mouse cannot hold two buttons;
    /// on an iPad it is held like the real button. FLXPAD_LATCH_SHIFT=0 or 1 chooses for the tests.
    static var latchShift: Bool {
        switch ProcessInfo.processInfo.environment["FLXPAD_LATCH_SHIFT"] {
        case "0": return false
        case "1": return true
        default: return SimulatorLink.inSimulator
        }
    }

#if DEBUG
    /// Test only (FLXPAD_TOUCH_TIMING=1): each message caused by a touch is preceded on the bridge
    /// link by how long ago that touch was.
    static let timesTouches = ProcessInfo.processInfo.environment["FLXPAD_TOUCH_TIMING"] == "1"
    /// When the touch now being handled happened (seconds since boot); nil outside a touch.
    var touchTime: TimeInterval?
    /// Test only (FLXPAD_TOUCH_TIMING=1): the button a touch last pressed and when, until the
    /// software answers with that button's light; and how long each such answer took, from the
    /// touch to its arrival back here. That is the whole way there and back.
    private var awaited: (key: UInt16, touched: TimeInterval)?
    @Published private(set) var answers: [TimeInterval] = []
    /// Test only: is shown every message sent, for the unit tests that press the app's own controls.
    var onSend: ((UInt8, UInt8, UInt8) -> Void)?
#endif

    @Published private(set) var peers: [String] = []
    /// True while Mixxx's keep-alive (its position query) keeps arriving.
    @Published private(set) var mixxxAlive = false
    private var values: [UInt16: UInt8] = [:] // last value received per (status, data1), main thread only
    private var client = MIDIClientRef(), outPort = MIDIPortRef(), inPort = MIDIPortRef()
    private let session = MIDINetworkSession.default()
    // Browsing Bonjour from the app makes iOS ask for local network access up front.
    private let browser = NWBrowser(for: .bonjour(type: "_apple-midi._udp", domain: nil), using: .udp)

    private var sysex = UMP.SysExAssembler()
    private var lastPositionQuery = -Double.infinity
    private var link: SimulatorLink?
    private var linked = false

    private init() {
        session.isEnabled = true
        session.connectionPolicy = .anyone
        browser.start(queue: .main)
        MIDIClientCreateWithBlock("FLX-Pad" as CFString, &client) { [weak self] notification in
            guard notification.pointee.messageID == .msgSetupChanged else { return }
            DispatchQueue.main.async { self?.connectEndpoints() } // cable plugged or unplugged
        }
        MIDIOutputPortCreate(client, "FLX-Pad Out" as CFString, &outPort)
        MIDIInputPortCreateWithProtocol(client, "FLX-Pad In" as CFString, ._1_0, &inPort) { [weak self] list, _ in
            var words: [UInt32] = []
            for packet in list.unsafeSequence() {
                let start = UnsafeRawPointer(packet)
                    .advanced(by: MemoryLayout<MIDIEventPacket>.offset(of: \.words)!)
                    .assumingMemoryBound(to: UInt32.self)
                words += UnsafeBufferPointer(start: start, count: Int(packet.pointee.wordCount))
            }
            let arrived = ProcessInfo.processInfo.systemUptime
            DispatchQueue.main.async { self?.handle(words, arrived) }
        }
        NotificationCenter.default.addObserver(
            forName: Notification.Name(MIDINetworkNotificationSessionDidChange), object: nil, queue: .main
        ) { [weak self] _ in self?.connectEndpoints() }
        connectEndpoints()
        Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { [weak self] _ in self?.checkMixxx() }
        if SimulatorLink.wanted {
            link = SimulatorLink(
                onWords: { [weak self] in self?.handle($0) },
                onState: { [weak self] up in self?.linked = up; self?.refreshPeers() })
        }
    }

    private func handle(_ words: [UInt32], _ arrived: TimeInterval = ProcessInfo.processInfo.systemUptime) {
        UMP.shortMessages(words).forEach { receive($0.0, $0.1, $0.2, arrived) }
        if sysex.feed(words).contains(FLX4.positionQuery) {
            // Mixxx repeats the query every 200 ms as a keep-alive. Answer only the first one after
            // a pause, or the app would keep overriding changes made in Mixxx.
            let now = ProcessInfo.processInfo.systemUptime
            if now - lastPositionQuery > 2 {
                NotificationCenter.default.post(name: .resendPositions, object: nil)
                sendFXSelect() // a switch has a position too
            }
            lastPositionQuery = now
            if !mixxxAlive { mixxxAlive = true }
        }
    }

    /// Mixxx gone: say so, and drop the lights it can no longer update.
    private func checkMixxx() {
        guard mixxxAlive, ProcessInfo.processInfo.systemUptime - lastPositionQuery > 1.5 else { return }
        mixxxAlive = false
        values = [:]
        NotificationCenter.default.post(name: .ledChanged, object: nil)
    }

    private var destinations: [MIDIEndpointRef] = []
    private var sources: Set<MIDIEndpointRef> = []

    private func connectEndpoints() {
        destinations = (0..<MIDIGetNumberOfDestinations()).map { MIDIGetDestination($0) }
        let current = Set((0..<MIDIGetNumberOfSources()).map { MIDIGetSource($0) })
        for source in current.subtracting(sources) { MIDIPortConnectSource(inPort, source, nil) }
        sources = current
        refreshPeers()
    }

    private func refreshPeers() {
        let network = session.connections().map { $0.host.name }
        let wired = destinations.filter { $0 != session.destinationEndpoint() }.map(name)
        peers = (network + wired).sorted()
        if linked { peers.append("Simulator bridge") }
    }

    private func name(_ endpoint: MIDIEndpointRef) -> String {
        var value: Unmanaged<CFString>?
        MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &value)
        return value.map { $0.takeRetainedValue() as String } ?? "MIDI device"
    }

    private func receive(_ status: UInt8, _ data1: UInt8, _ data2: UInt8, _ arrived: TimeInterval) {
        var status = status, data2 = data2
        if status & 0xF0 == 0x80 { status |= 0x10; data2 = 0 } // note off = note on with velocity 0
        let key = ledKey(status, data1)
#if DEBUG
        if let (pressed, touched) = awaited, pressed == key {
            awaited = nil
            answers.append(arrived - touched)
        }
#endif
        guard values[key] != data2 else { return }
        values[key] = data2
        NotificationCenter.default.post(name: .ledChanged, object: key)
    }

    func value(_ key: UInt16) -> UInt8 { values[key] ?? 0 }

    /// The last value received, or nil if the software has not sent this key.
    func received(_ key: UInt16) -> UInt8? { values[key] }

    func sendFXSelect() { fxSelect.messages.forEach { note($0.status, $0.note, $0.on) } }

    func send(_ status: UInt8, _ data1: UInt8, _ data2: UInt8) {
        var list = MIDIEventList()
        var word = UMP.pack(status, data1, data2)
#if DEBUG
        onSend?(status, data1, data2)
        if let touchTime { link?.send(UMP.delay(ProcessInfo.processInfo.systemUptime - touchTime)) }
        if MIDI.timesTouches, let touchTime, status & 0xF0 == 0x90, data2 > 0 { awaited = (ledKey(status, data1), touchTime) }
#endif
        link?.send(word)
        withUnsafeMutablePointer(to: &list) { ptr in
            let packet = MIDIEventListInit(ptr, ._1_0)
            _ = MIDIEventListAdd(ptr, MemoryLayout<MIDIEventList>.size, packet, 0, 1, &word)
            for destination in destinations { MIDISendEventList(outPort, destination, ptr) }
        }
    }

    func note(_ status: UInt8, _ note: UInt8, _ on: Bool) { send(status, note, on ? 0x7F : 0x00) }

    /// A note on and off together, for what has no held state.
    func tap(_ status: UInt8, _ note: UInt8) {
        self.note(status, note, true)
        self.note(status, note, false)
    }

    func cc14(_ status: UInt8, _ cc: UInt8, _ value: Double) {
        let v = FLX4.split14(value)
        send(status, cc, v.msb) // Mixxx applies the value when the LSB arrives
        send(status, cc + 0x20, v.lsb)
    }
}
