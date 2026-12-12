import AppKit
import SwiftUI

/// A keyword icon of a permanent, as the engine sends it: Forge's name for it ("flying", "protect_rw") and where its
/// 80x80 picture sits in Forge's res/skins/default/sprite_ability.png. Forge decides which icons a card gets (see
/// StateWriter.abilityIcons in the bridge).
struct KeywordIcon: Decodable, Hashable {
    var name: String
    var x: Int
    var y: Int

    init(from decoder: Decoder) throws {
        var c = try decoder.unkeyedContainer()
        name = try c.decode(String.self)
        x = try c.decode(Int.self)
        y = try c.decode(Int.self)
    }

    private static let colors = ["w": "white", "u": "blue", "b": "black", "r": "red", "g": "green"]

    /// What the icon stands for, in words: the tooltip and the side pane's line.
    var label: String {
        func colorList(_ code: String) -> String {
            code.compactMap { Self.colors[String($0)] }.joined(separator: " and ")
        }
        if name.hasPrefix("protect_") {
            let rest = String(name.dropFirst("protect_".count))
            switch rest {
            case "all": return "Protection from everything"
            case "coloredspells": return "Protection from colored spells"
            case "generic": return "Protection"
            default: return "Protection from " + colorList(rest)
            }
        }
        if name.hasPrefix("hexproof_") {
            let rest = String(name.dropFirst("hexproof_".count))
            return rest == "c" ? "Hexproof from monocolored" : "Hexproof from " + colorList(rest)
        }
        switch name {
        case "double_strike": return "Double strike"
        case "first_strike": return "First strike"
        case "landwalk": return "Landwalk"
        default: return name.prefix(1).uppercased() + name.dropFirst().replacingOccurrences(of: "_", with: " ")
        }
    }
}

/// The pictures, cut out of Forge's sprite once each.
final class KeywordIconImages {
    static let shared = KeywordIconImages()
    /// The engine folder (engine/ in the project, or the packaged app's home); set when the app starts.
    var engineDir: URL?
    private var sprite: CGImage?
    private var tried = false
    private var cut: [String: NSImage] = [:]

    func image(_ icon: KeywordIcon) -> NSImage? {
        if let done = cut[icon.name] { return done }
        if !tried {
            tried = true
            if let url = engineDir?.appendingPathComponent("res/skins/default/sprite_ability.png"),
               let img = NSImage(contentsOf: url) {
                sprite = img.cgImage(forProposedRect: nil, context: nil, hints: nil)
            }
        }
        guard let sprite, let piece = sprite.cropping(to: CGRect(x: icon.x, y: icon.y, width: 80, height: 80)) else { return nil }
        let image = NSImage(cgImage: piece, size: NSSize(width: 80, height: 80))
        cut[icon.name] = image
        return image
    }
}

/// A row of a permanent's keyword icons; past `limit` the rest is a "+n" that names them on hover.
struct KeywordIconRow: View {
    let icons: [KeywordIcon]
    var size: CGFloat = Metric.size("icon.tile", 13)
    var limit = 6

    var body: some View {
        let shown = icons.count > limit ? Array(icons.prefix(limit - 1)) : icons
        let rest = icons.dropFirst(shown.count)
        HStack(spacing: Metric.space("keyword.gap", 1.5)) {
            ForEach(shown, id: \.self) { icon in
                if let img = KeywordIconImages.shared.image(icon) {
                    Image(nsImage: img).resizable().interpolation(.high)
                        .frame(width: size, height: size)
                        .shadow(color: .black.opacity(0.6), radius: Metric.size("keyword.shadow", 1))
                        .help(icon.label)
                        .accessibilityLabel(Text(icon.label))
                }
            }
            if !rest.isEmpty {
                Text("+\(rest.count)")
                    .font(.system(size: size * 0.62, weight: .bold))
                    .foregroundStyle(.white)
                    .padding(.horizontal, Metric.space("keyword.moreX", 2))
                    .frame(height: size)
                    .background(RoundedRectangle(cornerRadius: Metric.radius("keyword.more", 2)).fill(.black.opacity(0.75)))
                    .help(rest.map(\.label).joined(separator: ", "))
            }
        }
    }
}

/// The side pane's list: each icon with its keyword written beside it.
struct KeywordIconLegend: View {
    let icons: [KeywordIcon]

    var body: some View {
        FlowLayout(spacing: Metric.space("keywordLegend.items", 8)) {
            ForEach(icons, id: \.self) { icon in
                HStack(spacing: Metric.space("keywordLegend.inline", 4)) {
                    if let img = KeywordIconImages.shared.image(icon) {
                        Image(nsImage: img).resizable().interpolation(.high).frame(width: Metric.size("keywordLegend.icon", 16), height: Metric.size("keywordLegend.icon", 16))
                    }
                    Text(icon.label).font(.system(size: Metric.font("keywordLegend.label", 11.5))).foregroundStyle(Theme.ink)
                }
            }
        }
    }
}
