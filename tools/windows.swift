// Prints, once a second, every extra window a Mixxx process has on screen besides its main one:
// "<seconds> <pid> <width>x<height>". The test runner uses it to catch a pop-up nobody answers,
// such as "A deck is currently playing. Exit Mixxx?". Sizes only: titles need a permission.
import CoreGraphics
import Foundation

setvbuf(stdout, nil, _IOLBF, 0)
while true {
    let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
    var windows: [Int: [(Int, Int)]] = [:]
    for window in all as? [[String: Any]] ?? [] {
        guard let owner = window[kCGWindowOwnerName as String] as? String, owner.lowercased() == "mixxx",
              let pid = window[kCGWindowOwnerPID as String] as? Int,
              let layer = window[kCGWindowLayer as String] as? Int, layer == 0 || layer == 8,
              let bounds = window[kCGWindowBounds as String] as? [String: Any],
              let width = bounds["Width"] as? Double, let height = bounds["Height"] as? Double
        else { continue }
        windows[pid, default: []].append((Int(width), Int(height)))
    }
    let now = Int(Date().timeIntervalSince1970)
    for (pid, sizes) in windows where sizes.count > 1 {
        let main = sizes.max { $0.0 * $0.1 < $1.0 * $1.1 }!
        for size in sizes where size != main { print("\(now) \(pid) \(size.0)x\(size.1)") }
    }
    Thread.sleep(forTimeInterval: 1)
}
