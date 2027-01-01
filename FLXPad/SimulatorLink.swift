import Foundation
import Network

/// The simulator cannot see the Mac's MIDI ports, so MIDI travels as 32-bit UMP words
/// over localhost TCP to `tools/bridge.swift` (or to a UI test).
final class SimulatorLink {
    static let port = UInt16(ProcessInfo.processInfo.environment["FLXPAD_BRIDGE_PORT"] ?? "") ?? 51000

#if targetEnvironment(simulator)
    static let inSimulator = true
#else
    static let inSimulator = false
#endif
    /// Always in the simulator. On an iPad only when a UI test names its port, so the same tests
    /// can run there; the real MIDI destinations get every message as well.
    static var wanted: Bool { inSimulator || ProcessInfo.processInfo.environment["FLXPAD_BRIDGE_PORT"] != nil }

    private var connection: NWConnection?
    private var buffer = Data()
    private let onWords: ([UInt32]) -> Void
    private let onState: (Bool) -> Void

    init(onWords: @escaping ([UInt32]) -> Void, onState: @escaping (Bool) -> Void) {
        self.onWords = onWords
        self.onState = onState
        connect()
    }

    func send(_ word: UInt32) {
        connection?.send(content: withUnsafeBytes(of: word.bigEndian) { Data($0) }, completion: .idempotent)
    }

    private func connect() {
        let c = NWConnection(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: Self.port)!, using: .tcp)
        c.stateUpdateHandler = { [weak self, weak c] state in
            switch state {
            case .ready: self?.onState(true)
            case .waiting, .failed: c?.cancel()
            case .cancelled:
                self?.onState(false)
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self?.connect() }
            default: break
            }
        }
        connection = c
        buffer = Data()
        c.start(queue: .main)
        receive(c)
    }

    private func receive(_ c: NWConnection) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 4096) { [weak self] data, _, done, error in
            guard let self else { return }
            if let data { buffer.append(data) }
            var words: [UInt32] = []
            while buffer.count >= 4 {
                words.append(buffer.prefix(4).reduce(0) { $0 << 8 | UInt32($1) })
                buffer = Data(buffer.dropFirst(4))
            }
            if !words.isEmpty { onWords(words) }
            if done || error != nil { c.cancel() } else { receive(c) }
        }
    }
}
