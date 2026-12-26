import Foundation
import Network
import XCTest

/// Stands in for tools/bridge.swift: records what the app sends and can send messages back.
final class FakeBridge {
    let port: UInt16
    private let listener: NWListener
    private var connection: NWConnection?
    private var buffer = Data()
    private var received: [String] = []
    private let lock = NSLock()
    private let queue = DispatchQueue(label: "fake-bridge")

    init() throws {
        port = UInt16.random(in: 52000...60000)
        listener = try NWListener(using: .tcp, on: NWEndpoint.Port(rawValue: port)!)
        listener.newConnectionHandler = { [weak self] c in
            guard let self else { return }
            connection = c
            c.start(queue: queue)
            read(c)
        }
        listener.start(queue: queue)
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
                lock.lock()
                received.append(String(format: "%02X %02X %02X", b[1], b[2], b[3]))
                lock.unlock()
            }
            if !done, error == nil { read(c) }
        }
    }

    /// Messages received since the last call, after the app has been quiet for a moment.
    func drain() -> [String] {
        Thread.sleep(forTimeInterval: 0.4)
        lock.lock()
        defer { received = []; lock.unlock() }
        return received
    }

    func send(words: [UInt32]) {
        let data = words.reduce(into: Data()) { d, w in withUnsafeBytes(of: w.bigEndian) { d.append(contentsOf: $0) } }
        connection?.send(content: data, completion: .idempotent)
    }
}
