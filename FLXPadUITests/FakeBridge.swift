import Foundation
import Network
import XCTest

/// Stands in for tools/bridge.swift: records what the app sends and can send messages back.
final class FakeBridge {
    struct Message {
        let text: String
        /// When it arrived, in seconds since boot.
        let time: TimeInterval
        /// From the touch to the app sending it, if the app was launched with FLXPAD_TOUCH_TIMING.
        let delay: TimeInterval?
    }

    let port: UInt16
    private let listener: NWListener
    private var connection: NWConnection?
    private var buffer = Data()
    private var received: [Message] = []
    private var delay: TimeInterval?
    private let lock = NSLock()
    private let queue = DispatchQueue(label: "fake-bridge")

    /// Listens on a port the system picks: the simulators of parallel test runs share the Mac's ports.
    init() throws {
        (listener, port) = try Self.listen(on: queue)
        listener.newConnectionHandler = { [weak self] c in
            guard let self else { return }
            connection = c
            c.start(queue: queue)
            read(c)
        }
    }

    private static func listen(on queue: DispatchQueue) throws -> (NWListener, UInt16) {
        while true {
            let listener = try NWListener(using: .tcp, on: .any)
            let ready = DispatchSemaphore(value: 0)
            listener.stateUpdateHandler = { state in
                if case .ready = state { ready.signal() }
            }
            listener.newConnectionHandler = { $0.cancel() } // required to start; replaced by the caller
            listener.start(queue: queue)
            guard ready.wait(timeout: .now() + 5) == .success, let port = listener.port?.rawValue else {
                throw NSError(domain: "FakeBridge", code: 1, userInfo: [NSLocalizedDescriptionKey: "cannot listen"])
            }
            // Not the real bridge's port, nor the one the unit tests point the app at.
            if port != 51000, port != 59999 { return (listener, port) }
            listener.cancel()
        }
    }

    func stop() {
        connection?.cancel()
        listener.cancel()
    }

    private func read(_ c: NWConnection) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 4096) { [weak self] data, _, done, error in
            guard let self else { return }
            if let data { buffer.append(data) }
            while buffer.count >= 4 {
                let b = [UInt8](buffer.prefix(4))
                buffer = Data(buffer.dropFirst(4))
                if b[0] >> 4 == 0 {
                    // A UMP utility message: the app's delay report for the message that follows,
                    // in the 1/31250 s of a jitter-reduction timestamp.
                    delay = Double(UInt16(b[2]) << 8 | UInt16(b[3])) / 31250
                    continue
                }
                lock.lock()
                received.append(Message(text: String(format: "%02X %02X %02X", b[1], b[2], b[3]),
                                        time: ProcessInfo.processInfo.systemUptime, delay: delay))
                lock.unlock()
                delay = nil
            }
            if !done, error == nil { read(c) }
        }
    }

    private var count: Int {
        lock.lock()
        defer { lock.unlock() }
        return received.count
    }

    /// Messages received since the last call. Waits until `count` have arrived (or forever is over),
    /// then for the app to stay quiet for a moment, so that anything extra shows up too. Without a
    /// count, as when nothing is expected, the quiet moment is long; `patient` makes it long too.
    func drainTimed(_ expected: Int? = nil, patient: Bool = false) -> [Message] {
        if let expected {
            let deadline = Date().addingTimeInterval(5)
            while count < expected, Date() < deadline { Thread.sleep(forTimeInterval: 0.01) }
        }
        var seen = -1
        while seen != count { // quiet = nothing new during one pause
            seen = count
            Thread.sleep(forTimeInterval: expected == nil || patient ? 0.4 : 0.12)
        }
        lock.lock()
        defer { received = []; lock.unlock() }
        return received
    }

    func drain(_ expected: Int? = nil) -> [String] { drainTimed(expected).map(\.text) }

    func send(words: [UInt32]) {
        let data = words.reduce(into: Data()) { d, w in withUnsafeBytes(of: w.bigEndian) { d.append(contentsOf: $0) } }
        connection?.send(content: data, completion: .idempotent)
    }
}
