import Foundation

/// Which Mixxx mapping the app is paired with. It only changes labels and dimming:
/// the MIDI the app sends is the same in every profile.
enum Profile: String, CaseIterable {
    case builtIn, extended, rekordbox

    /// Controls that some mappings leave unused.
    enum Feature { case padFX, smartCFX, outputLevels }

    var title: String {
        switch self {
        case .builtIn: return "Built-in"
        case .extended: return "Extended"
        case .rekordbox: return "rekordbox"
        }
    }

    func supports(_ feature: Feature) -> Bool {
        switch feature {
        case .padFX, .smartCFX: return self != .builtIn
        case .outputLevels: return self == .rekordbox
        }
    }

    static let key = "profile"
    static var current: Profile { UserDefaults.standard.string(forKey: key).flatMap(Profile.init) ?? .builtIn }
}
