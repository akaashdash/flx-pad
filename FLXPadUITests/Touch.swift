import ObjectiveC
import UIKit
import XCTest

/// One finger: where and when it goes down, where it moves, and when it lifts. Times are seconds
/// from the start of the gesture; points are on the screen as the app shows it.
struct Finger {
    var down: TimeInterval
    var at: CGPoint
    var moves: [(time: TimeInterval, to: CGPoint)] = []
    var up: TimeInterval
}

/// Plays several fingers at once, which XCUITest's public gestures cannot. It builds the same event
/// record XCUITest builds for its own taps, through classes XCTest does not publish
/// (XCSynthesizedEventRecord, XCPointerEventPath), so it also skips the search for the element
/// and the wait for the app to settle that make a public tap take a second.
///
/// What the simulator plays faithfully (Xcode 26.6, found by trying):
/// - any number of fingers one after another, never two down at once;
/// - up to five fingers that go down in the same instant and lift in the same instant;
/// - those, plus later fingers that come and go while the first ones stay down, one group of
///   same-instant fingers at a time. Each later finger is also tapped once, for an instant, before
///   its turn: at the start for the first group, and when the group before it lifts for the others.
/// What it garbles: a finger that lifts while one that came later stays down (the later one is
/// lifted instead), later fingers that overlap each other, and more than five fingers.
/// Only one record plays at a time.
enum Touch {
    enum Failure: Error { case unavailable(String), failed(String) }

    /// The height of the app's landscape screen. The events take points of the upright screen
    /// (the orientation the record can be given changes nothing), so each point is turned: the
    /// tests hold the device turned left, which puts the upright screen's top on the app's left.
    static var screenHeight: CGFloat = 0

    private static func upright(_ p: CGPoint) -> CGPoint { CGPoint(x: screenHeight - p.y, y: p.x) }

    private typealias InitPath = @convention(c) (AnyObject, Selector, CGPoint, Double) -> Unmanaged<AnyObject>
    private typealias Move = @convention(c) (AnyObject, Selector, CGPoint, Double) -> Void
    private typealias Lift = @convention(c) (AnyObject, Selector, Double) -> Void
    private typealias InitRecord = @convention(c) (AnyObject, Selector, NSString) -> Unmanaged<AnyObject>
    private typealias Add = @convention(c) (AnyObject, Selector, AnyObject) -> Void
    private typealias Run = @convention(c) (AnyObject, Selector, AutoreleasingUnsafeMutablePointer<NSError?>?) -> Bool

    /// The implementation of an Objective-C method, to call it with arguments `perform` cannot pass.
    private static func method<T>(_ cls: AnyClass, _ name: String) throws -> (T, Selector) {
        let selector = NSSelectorFromString(name)
        guard let found = class_getInstanceMethod(cls, selector) else { throw Failure.unavailable("\(cls) \(name)") }
        return (unsafeBitCast(method_getImplementation(found), to: T.self), selector)
    }

    private static func allocate(_ name: String) throws -> (cls: AnyClass, object: AnyObject) {
        guard let cls = NSClassFromString(name) as? NSObject.Type,
              let object = cls.perform(NSSelectorFromString("alloc"))?.takeUnretainedValue()
        else { throw Failure.unavailable(name) }
        return (cls, object)
    }

    /// Plays the fingers and returns once the last one has lifted.
    static func perform(_ fingers: [Finger]) throws {
        let empty = try allocate("XCSynthesizedEventRecord")
        let (initRecord, initRecordName): (InitRecord, Selector) = try method(empty.cls, "initWithName:")
        let record = initRecord(empty.object, initRecordName, "fingers").takeRetainedValue()
        let (add, addName): (Add, Selector) = try method(empty.cls, "addPointerEventPath:")
        for finger in fingers {
            let blank = try allocate("XCPointerEventPath")
            let (initPath, initPathName): (InitPath, Selector) = try method(blank.cls, "initForTouchAtPoint:offset:")
            let (move, moveName): (Move, Selector) = try method(blank.cls, "moveToPoint:atOffset:")
            let (lift, liftName): (Lift, Selector) = try method(blank.cls, "liftUpAtOffset:")
            let path = initPath(blank.object, initPathName, upright(finger.at), finger.down).takeRetainedValue()
            for step in finger.moves { move(path, moveName, upright(step.to), step.time) }
            lift(path, liftName, finger.up)
            add(record, addName, path)
        }
        let (run, runName): (Run, Selector) = try method(empty.cls, "synthesizeWithError:")
        var error: NSError?
        guard run(record, runName, &error) else { throw Failure.failed(error?.localizedDescription ?? "no reason given") }
    }
}
