// Gives the iPad simulator a MIDI port on this Mac. Run: swift tools/bridge.swift
// Creates the virtual port "FLX-Pad Simulator" and relays it to the app over localhost TCP.
// The tests set FLXPAD_BRIDGE_NAME, FLXPAD_BRIDGE_PORT (0 takes any free port, which the "bridge
// ready" line names) and FLXPAD_BRIDGE_QUIET, which stops the printing of every message.
import CoreMIDI
import Foundation
import Network

setbuf(stdout, nil)
let port = UInt16(ProcessInfo.processInfo.environment["FLXPAD_BRIDGE_PORT"] ?? "") ?? 51000
let name = (ProcessInfo.processInfo.environment["FLXPAD_BRIDGE_NAME"] ?? "FLX-Pad Simulator") as CFString
let quiet = ProcessInfo.processInfo.environment["FLXPAD_BRIDGE_QUIET"] != nil
var client = MIDIClientRef(), source = MIDIEndpointRef(), destination = MIDIEndpointRef()
var app: NWConnection?
let queue = DispatchQueue(label: "bridge")

func log(_ direction: String, _ words: [UInt32]) {
    if quiet { return }
    print(direction, words.map { String(format: "%08X", $0) }.joined(separator: " "))
}

MIDIClientCreateWithBlock(name, &client, nil)
MIDISourceCreateWithProtocol(client, name, ._1_0, &source)
MIDIDestinationCreateWithProtocol(client, name, ._1_0, &destination) { list, _ in
    var words: [UInt32] = []
    for packet in list.unsafeSequence() {
        let start = UnsafeRawPointer(packet)
            .advanced(by: MemoryLayout<MIDIEventPacket>.offset(of: \.words)!)
            .assumingMemoryBound(to: UInt32.self)
        words += UnsafeBufferPointer(start: start, count: Int(packet.pointee.wordCount))
    }
    queue.async {
        log("to-app  ", words)
        let data = words.reduce(into: Data()) { d, w in withUnsafeBytes(of: w.bigEndian) { d.append(contentsOf: $0) } }
        app?.send(content: data, completion: .idempotent)
    }
}

func forward(_ word: UInt32) {
    var list = MIDIEventList()
    var w = word
    withUnsafeMutablePointer(to: &list) { ptr in
        let packet = MIDIEventListInit(ptr, ._1_0)
        _ = MIDIEventListAdd(ptr, MemoryLayout<MIDIEventList>.size, packet, 0, 1, &w)
        MIDIReceivedEventList(source, ptr)
    }
}

var buffer = Data()
func receive(_ c: NWConnection) {
    c.receive(minimumIncompleteLength: 1, maximumLength: 4096) { data, _, done, error in
        if let data { buffer.append(data) }
        while buffer.count >= 4 {
            let word = buffer.prefix(4).reduce(UInt32(0)) { $0 << 8 | UInt32($1) }
            buffer = Data(buffer.dropFirst(4))
            log("from-app", [word])
            forward(word)
        }
        if done || error != nil { c.cancel(); print("app disconnected") } else { receive(c) }
    }
}

let parameters = NWParameters.tcp
parameters.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!)
parameters.allowLocalEndpointReuse = true
let listener = try NWListener(using: parameters)
listener.newConnectionHandler = { c in
    app?.cancel()
    app = c
    buffer = Data()
    c.start(queue: queue)
    print("app connected")
    receive(c)
}
listener.stateUpdateHandler = { state in
    if case .failed(let error) = state { print("cannot listen:", error); exit(1) }
    if case .ready = state { print("bridge ready on port \(listener.port?.rawValue ?? port)") }
}
listener.start(queue: queue)
RunLoop.main.run()
