import XCTest

/// Base of the tests that operate the app against a FakeBridge. Each test gets a fresh app,
/// except in the classes that say their tests leave the app as they found it.
/// Expected values come from Mixxx's Pioneer-DDJ-FLX4.midi.xml and AlphaTheta's FLX4 MIDI message
/// list, not from the app's own tables.
///
/// The tests are split over several classes because xcodebuild hands out whole classes to its
/// parallel simulators.
class AppTestCase: XCTestCase {
    var bridge: FakeBridge!
    var app: XCUIApplication!
    /// Where every control is on the screen, read once per launch: the layout does not move.
    private(set) var frames: [String: CGRect] = [:]

    /// SHIFT latches unless a class asks for the real, held button.
    var latchShift: Bool { true }
    /// Asks the app to report how long each message took from its touch.
    var touchTiming: Bool { false }
    /// False for tests that end while the app is still answering the bridge.
    var endsQuiet: Bool { true }
    /// True if the tests of the class leave the app as they found it: they share one launch,
    /// which saves the five seconds a launch takes. A failed test still gets the next one a fresh app.
    class var sharesLaunch: Bool { false }
    private static var shared: (owner: ObjectIdentifier, bridge: FakeBridge, app: XCUIApplication, frames: [String: CGRect])?

    override func setUpWithError() throws {
        continueAfterFailure = true
        if let shared = Self.shared, shared.owner == ObjectIdentifier(Self.self), shared.app.state == .runningForeground {
            (bridge, app, frames) = (shared.bridge, shared.app, shared.frames)
            return
        }
        Self.endShared()
        XCUIDevice.shared.orientation = .landscapeLeft
        bridge = try FakeBridge()
        app = XCUIApplication()
        app.launchEnvironment["FLXPAD_BRIDGE_PORT"] = String(bridge.port)
        app.launchEnvironment["FLXPAD_LATCH_SHIFT"] = latchShift ? "1" : "0"
        if touchTiming { app.launchEnvironment["FLXPAD_TOUCH_TIMING"] = "1" }
        app.launchArguments = ["-profile", "builtIn"]
        launch()
        if Self.sharesLaunch { Self.shared = (ObjectIdentifier(Self.self), bridge, app, frames) }
    }

    override func tearDown() {
        guard app != nil, bridge != nil else { return } // a test that was skipped before the launch
        // Anything a control sent late, after its own check had passed.
        if endsQuiet { XCTAssertEqual(bridge.drain(), [], "sent after the test") }
        // No touch of the test made iPadOS take the app out of full screen (see fillScreen).
        XCTAssertEqual(app.windows.firstMatch.frame, app.frame, "the app still fills the screen")
        if Self.shared == nil || testRun?.hasSucceeded == false { Self.endShared(); end() }
    }

    override class func tearDown() {
        endShared()
        super.tearDown()
    }

    private func end() {
        app.terminate()
        bridge.stop()
    }

    private static func endShared() {
        shared?.app.terminate()
        shared?.bridge.stop()
        shared = nil
    }

    func launch() {
        app.launch()
        let status = app.staticTexts["status"]
        let linked = NSPredicate(format: "label CONTAINS 'Simulator bridge'")
        wait(for: [expectation(for: linked, evaluatedWith: status)], timeout: 10)
        fillScreen()
        frames = [:]
        if let screen = try? app.snapshot() {
            Touch.screenHeight = screen.frame.height
            func walk(_ node: XCUIElementSnapshot) {
                if !node.identifier.isEmpty { frames[node.identifier] = node.frame }
                node.children.forEach(walk)
            }
            walk(screen)
        }
        _ = bridge.drain()
    }

    /// iPadOS 26 can show the app scaled down in a window, and the simulator remembers that from
    /// one launch to the next. The controls are then no longer where their frames say, so the
    /// window is dragged back out by its bottom right corner.
    private func fillScreen() {
        let screen = app.frame
        var window = app.windows.firstMatch.frame
        if window != screen {
            let origin = XCUIApplication(bundleIdentifier: "com.apple.springboard").coordinate(withNormalizedOffset: .zero)
            origin.withOffset(CGVector(dx: window.maxX - 4, dy: window.maxY - 4))
                .press(forDuration: 0.3, thenDragTo: origin.withOffset(CGVector(dx: screen.maxX - 2, dy: screen.maxY - 2)))
            Thread.sleep(forTimeInterval: 1)
            window = app.windows.firstMatch.frame
        }
        XCTAssertEqual(window, screen, "the app fills the screen")
    }

    // MARK: - Finding controls

    /// The element itself, for XCUITest's own gestures, labels and pictures.
    func control(_ id: String) -> XCUIElement {
        app.descendants(matching: .any)[id].firstMatch
    }

    func frame(_ id: String, file: StaticString = #filePath, line: UInt = #line) -> CGRect {
        guard let frame = frames[id] else {
            XCTFail("\(id) is not on screen", file: file, line: line)
            return .zero
        }
        return frame
    }

    /// A point of a control, as a fraction of its size from its top left corner.
    func point(_ id: String, _ offset: CGVector = CGVector(dx: 0.5, dy: 0.5),
               file: StaticString = #filePath, line: UInt = #line) -> CGPoint {
        let f = frame(id, file: file, line: line)
        return CGPoint(x: f.minX + f.width * offset.dx, y: f.minY + f.height * offset.dy)
    }

    // MARK: - Fingers

    func touch(_ fingers: [Finger], file: StaticString = #filePath, line: UInt = #line) {
        do { try Touch.perform(fingers) } catch { XCTFail("touch failed: \(error)", file: file, line: line) }
    }

    /// A finger resting on a control from `down` to `up`.
    func hold(_ id: String, _ down: TimeInterval, _ up: TimeInterval, at offset: CGVector = CGVector(dx: 0.5, dy: 0.5),
              file: StaticString = #filePath, line: UInt = #line) -> Finger {
        Finger(down: down, at: point(id, offset, file: file, line: line), up: up)
    }

    /// A finger sliding in a straight line over a control.
    func slide(_ id: String, _ down: TimeInterval, _ up: TimeInterval, from: CGVector, to: CGVector,
               file: StaticString = #filePath, line: UInt = #line) -> Finger {
        let a = point(id, from, file: file, line: line), b = point(id, to, file: file, line: line)
        return path(down, up) { t in CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t) }
    }

    /// A finger going round a jog wheel: `radius` is a fraction of the wheel's, `from` is in turns
    /// clockwise from the top, and `turns` is how far it goes (negative = anticlockwise).
    func turn(_ id: String, _ down: TimeInterval, _ up: TimeInterval, radius: CGFloat, from: CGFloat = 0, turns: CGFloat,
              file: StaticString = #filePath, line: UInt = #line) -> Finger {
        let f = frame(id, file: file, line: line)
        let r = min(f.width, f.height) / 2 * radius
        return path(down, up) { t in
            let angle = (from + turns * t) * 2 * .pi - .pi / 2
            return CGPoint(x: f.midX + cos(angle) * r, y: f.midY + sin(angle) * r)
        }
    }

    /// Rests a moment, moves through 30 points a second, and rests again before lifting.
    private func path(_ down: TimeInterval, _ up: TimeInterval, _ position: (CGFloat) -> CGPoint) -> Finger {
        let rest = 0.04, steps = max(Int(((up - down - 2 * rest) * 30).rounded()), 1)
        var finger = Finger(down: down, at: position(0), up: up)
        for step in 1...steps {
            let t = Double(step) / Double(steps)
            finger.moves.append((down + rest + (up - down - 2 * rest) * t, position(CGFloat(t))))
        }
        return finger
    }

    /// One finger after another, each a short tap.
    func tap(_ ids: String..., file: StaticString = #filePath, line: UInt = #line) {
        tap(ids, file: file, line: line)
    }

    func tap(_ ids: [String], file: StaticString = #filePath, line: UInt = #line) {
        touch(ids.enumerated().map { hold($1, Double($0) * 0.08, Double($0) * 0.08 + 0.04, file: file, line: line) },
              file: file, line: line)
    }

    func press(_ id: String, for seconds: TimeInterval) { touch([hold(id, 0, seconds)]) }

    func doubleTap(_ id: String) { touch([hold(id, 0, 0.04), hold(id, 0.12, 0.16)]) }

    func drag(_ id: String, from: CGVector, to: CGVector, seconds: TimeInterval = 0.3) {
        touch([slide(id, 0, seconds, from: from, to: to)])
    }

    // MARK: - Messages

    /// Taps a button and expects its press (7F) and release (00).
    func assertTap(_ id: String, _ status: String, _ note: String, file: StaticString = #filePath, line: UInt = #line) {
        tap(id, file: file, line: line)
        XCTAssertEqual(bridge.drain(2), ["\(status) \(note) 7F", "\(status) \(note) 00"], id, file: file, line: line)
    }

    /// Taps buttons one after another, in one gesture, and expects each one's press and release in turn.
    func assertTaps(_ buttons: [(id: String, status: String, note: String)], _ step: String = "",
                    file: StaticString = #filePath, line: UInt = #line) {
        tap(buttons.map(\.id), file: file, line: line)
        let expected = buttons.flatMap { ["\($0.status) \($0.note) 7F", "\($0.status) \($0.note) 00"] }
        XCTAssertEqual(bridge.drain(expected.count), expected, step, file: file, line: line)
    }

    /// Taps SHIFT, which latches unless the class holds it for real.
    func tapShift(_ deck: Int, on: Bool, file: StaticString = #filePath, line: UInt = #line) {
        tap("d\(deck).shift", file: file, line: line)
        XCTAssertEqual(bridge.drain(1), ["9\(deck - 1) 3F \(on ? "7F" : "00")"], "shift \(deck)", file: file, line: line)
    }

    /// The last 14-bit value sent for a control: MSB on `cc`, LSB on `cc + 0x20`.
    func value14(_ messages: [String], _ status: String, _ cc: UInt8) -> Int? {
        func last(_ n: UInt8) -> Int? {
            messages.last { $0.hasPrefix("\(status) \(String(format: "%02X", n)) ") }
                .flatMap { Int($0.suffix(2), radix: 16) }
        }
        guard let msb = last(cc), let lsb = last(cc + 0x20) else { return nil }
        return msb << 7 | lsb
    }

    /// The new value of a 14-bit control, which must be the only thing that was sent.
    func drained14(_ status: String, _ cc: UInt8, _ id: String, file: StaticString = #filePath, line: UInt = #line) -> Int {
        let messages = bridge.drain(2)
        let prefixes = [cc, cc + 0x20].map { "\(status) \(String(format: "%02X", $0)) " }
        XCTAssertTrue(messages.allSatisfy { m in prefixes.contains { m.hasPrefix($0) } }, "\(id): \(messages.prefix(4))",
                      file: file, line: line)
        let value = value14(messages, status, cc)
        XCTAssertNotNil(value, "\(id) sent nothing", file: file, line: line)
        return value ?? -1
    }

    /// A MIDI 1.0 message for the app, as a Universal MIDI Packet.
    func send(_ status: UInt8, _ data1: UInt8, _ data2: UInt8) -> UInt32 {
        0x2000_0000 | UInt32(status) << 16 | UInt32(data1) << 8 | UInt32(data2)
    }

    // MARK: - Lights

    /// Accessibility values of every control, from one snapshot of the screen.
    func values() -> [String: String] {
        var out: [String: String] = [:]
        func walk(_ node: XCUIElementSnapshot) {
            if !node.identifier.isEmpty, let value = node.value as? String, !value.isEmpty { out[node.identifier] = value }
            node.children.forEach(walk)
        }
        do { walk(try app.snapshot()) } catch { XCTFail("no snapshot: \(error)") }
        return out
    }

    /// Waits until the controls whose light is on (or blinking) among `ids` are as expected.
    func expectLights(_ ids: [String], _ expected: [String: String], _ step: String,
                      file: StaticString = #filePath, line: UInt = #line) {
        let deadline = Date().addingTimeInterval(3)
        var seen: [String: String] = [:]
        repeat {
            let all = values()
            for id in ids { XCTAssertNotNil(all[id], "\(id) is not on screen", file: file, line: line) }
            seen = all.filter { ids.contains($0.key) && $0.value != "off" }
        } while seen != expected && Date() < deadline
        XCTAssertEqual(seen, expected, step, file: file, line: line)
    }

    func picture(_ id: String) -> Data { control(id).screenshot().pngRepresentation }

    /// How many different pictures a control shows over a second: more than one if it blinks.
    func looks(_ id: String) -> Int {
        var seen = Set<Data>()
        for _ in 1...8 {
            seen.insert(picture(id))
            Thread.sleep(forTimeInterval: 0.13)
        }
        return seen.count
    }
}
