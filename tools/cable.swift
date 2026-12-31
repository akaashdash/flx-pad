// The Mac's end of the cable to a real iPad, for FLXPadUITests/CableTests.
//
//   swift tools/cable.swift <seconds>
//
// Prints every MIDI message the iPad sends over the cable ("RX 90 0B 7F"). When LOAD 1 arrives
// it sends the iPad every note on there is (and both meters at full); when LOAD 2 arrives, every
// one off again. The iPad must be enabled in Audio MIDI Setup; quit Mixxx first, or it plays along.
import CoreMIDI
import Foundation

setvbuf(stdout, nil, _IOLBF, 0)
func name(_ endpoint: MIDIEndpointRef) -> String {
    var text: Unmanaged<CFString>?
    MIDIObjectGetStringProperty(endpoint, kMIDIPropertyDisplayName, &text)
    return (text?.takeRetainedValue() as String?) ?? ""
}
let sources = (0..<MIDIGetNumberOfSources()).map { MIDIGetSource($0) }.filter { name($0) == "iPad" }
let destinations = (0..<MIDIGetNumberOfDestinations()).map { MIDIGetDestination($0) }.filter { name($0) == "iPad" }
guard let source = sources.first, let destination = destinations.first else {
    print("no iPad on the cable: enable it in Audio MIDI Setup"); exit(1)
}
var client = MIDIClientRef(), input = MIDIPortRef(), output = MIDIPortRef()
MIDIClientCreate("FLX-Pad cable test" as CFString, nil, nil, &client)
MIDIOutputPortCreate(client, "out" as CFString, &output)

func flood(_ value: UInt8) {
    var messages: [[UInt8]] = [[0xB0, 0x02, value], [0xB1, 0x02, value]]
    for status in UInt8(0x90)...0x9F { for note in UInt8(0)...127 { messages.append([status, note, value]) } }
    for chunk in stride(from: 0, to: messages.count, by: 64) {  // small packets, a pause between them
        var list = MIDIPacketList()
        var packet = MIDIPacketListInit(&list)
        let bytes = messages[chunk..<min(chunk + 64, messages.count)]
        var buffer = [UInt8](repeating: 0, count: 1024)
        buffer.withUnsafeMutableBytes { raw in
            let big = raw.baseAddress!.assumingMemoryBound(to: MIDIPacketList.self)
            packet = MIDIPacketListInit(big)
            for message in bytes { packet = MIDIPacketListAdd(big, 1024, packet, 0, 3, message) }
            MIDISend(output, destination, big)
        }
        usleep(4000)
    }
    print("FLOOD", value)
}

MIDIInputPortCreateWithBlock(client, "in" as CFString, &input) { list, _ in
    var packet = UnsafeRawPointer(list).advanced(by: MemoryLayout<UInt32>.size).assumingMemoryBound(to: MIDIPacket.self)
    for _ in 0..<list.pointee.numPackets {
        let length = Int(packet.pointee.length)
        let bytes = withUnsafeBytes(of: packet.pointee.data) { Array($0.prefix(length)) }
        var i = 0
        while i + 2 < bytes.count + 0 && i < bytes.count {  // three-byte channel messages
            guard bytes[i] & 0x80 != 0, i + 2 < bytes.count else { i += 1; continue }
            let message = Array(bytes[i...i + 2])
            print("RX", message.map { String(format: "%02X", $0) }.joined(separator: " "))
            if message == [0x96, 0x46, 0x7F] { DispatchQueue.global().async { flood(0x7F) } }
            if message == [0x96, 0x47, 0x7F] { DispatchQueue.global().async { flood(0) } }
            i += 3
        }
        packet = UnsafePointer(MIDIPacketNext(packet))
    }
}
MIDIPortConnectSource(input, source, nil)
print("READY")
RunLoop.main.run(until: Date().addingTimeInterval(Double(CommandLine.arguments.dropFirst().first ?? "60") ?? 60))
