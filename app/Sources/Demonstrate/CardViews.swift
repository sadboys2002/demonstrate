import SwiftUI

enum Theme {
    static let table = Color(red: 0.07, green: 0.10, blue: 0.11)
    static let panel = Color(red: 0.11, green: 0.15, blue: 0.16)
    static let panelEdge = Color.white.opacity(0.08)
    static let ink = Color(red: 0.92, green: 0.93, blue: 0.90)
    static let dim = Color(red: 0.60, green: 0.64, blue: 0.62)
    static let actionable = Color(red: 0.36, green: 0.78, blue: 0.52)
    static let selectable = Color(red: 0.98, green: 0.80, blue: 0.30)
    static let chosen = Color(red: 0.38, green: 0.66, blue: 1.0)
    static let danger = Color(red: 0.93, green: 0.36, blue: 0.33)

    /// Card frame colour from Forge's colour string ("W", "UB", "C"...).
    static func frame(_ colors: String?, land: Bool) -> Color {
        let letters = (colors ?? "").uppercased().filter { "WUBRG".contains($0) }
        if letters.count > 1 { return Color(red: 0.72, green: 0.60, blue: 0.28) }
        switch letters.first {
        case "W": return Color(red: 0.86, green: 0.83, blue: 0.70)
        case "U": return Color(red: 0.30, green: 0.52, blue: 0.78)
        case "B": return Color(red: 0.36, green: 0.32, blue: 0.38)
        case "R": return Color(red: 0.78, green: 0.36, blue: 0.28)
        case "G": return Color(red: 0.32, green: 0.60, blue: 0.38)
        default: return land ? Color(red: 0.50, green: 0.42, blue: 0.34) : Color(red: 0.55, green: 0.58, blue: 0.60)
        }
    }

    static func mana(_ symbol: String) -> Color {
        switch symbol.uppercased() {
        case "W": return Color(red: 0.96, green: 0.93, blue: 0.78)
        case "U": return Color(red: 0.55, green: 0.76, blue: 0.95)
        case "B": return Color(red: 0.62, green: 0.56, blue: 0.62)
        case "R": return Color(red: 0.95, green: 0.58, blue: 0.48)
        case "G": return Color(red: 0.55, green: 0.82, blue: 0.60)
        default: return Color(red: 0.80, green: 0.80, blue: 0.80)
        }
    }
}

/// Wraps children onto as many rows as needed.
struct FlowLayout: Layout {
    var spacing: CGFloat = 6

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let rows = arrange(width: proposal.width ?? .infinity, subviews: subviews)
        return CGSize(width: proposal.width ?? rows.width, height: rows.height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let result = arrange(width: bounds.width, subviews: subviews)
        for (i, origin) in result.origins.enumerated() {
            subviews[i].place(at: CGPoint(x: bounds.minX + origin.x, y: bounds.minY + origin.y), proposal: .unspecified)
        }
    }

    private func arrange(width: CGFloat, subviews: Subviews) -> (origins: [CGPoint], width: CGFloat, height: CGFloat) {
        var origins: [CGPoint] = []
        var x: CGFloat = 0, y: CGFloat = 0, rowHeight: CGFloat = 0, maxWidth: CGFloat = 0
        for sv in subviews {
            let size = sv.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > width {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            origins.append(CGPoint(x: x, y: y))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
            maxWidth = max(maxWidth, x - spacing)
        }
        return (origins, maxWidth, y + rowHeight)
    }
}

struct ManaCostView: View {
    let symbols: [String]
    var size: CGFloat = 13

    var body: some View {
        HStack(spacing: 1.5) {
            ForEach(Array(symbols.enumerated()), id: \.offset) { _, s in
                Text(s.replacingOccurrences(of: "/", with: ""))
                    .font(.system(size: size * 0.62, weight: .bold, design: .rounded))
                    .foregroundStyle(.black.opacity(0.85))
                    .frame(width: size, height: size)
                    .background(Circle().fill(Theme.mana(s)))
            }
        }
    }
}

enum CardHighlight {
    case none, actionable, selectable, chosen
}

/// A text-rendered card. Small on the battlefield, larger in hand.
struct CardTile: View {
    @EnvironmentObject var engine: Engine
    let card: Card
    var large = false
    var interactive = true
    /// Lines the name may take; a card under another one shows only a strip, where a second line would be cut off.
    var nameLines = 2

    private var width: CGFloat { large ? 118 : 92 }
    private var height: CGFloat { large ? 86 : 62 }

    private var highlight: CardHighlight {
        guard interactive, let p = engine.state?.prompt else { return .none }
        if p.chosen.contains(card.id) { return .chosen }
        if p.selectableCards.contains(card.id) { return .selectable }
        if p.actionableCards.contains(card.id) { return .actionable }
        return .none
    }

    private var borderColor: Color {
        switch highlight {
        case .chosen: return Theme.chosen
        case .selectable: return Theme.selectable
        case .actionable: return Theme.actionable
        case .none: return .black.opacity(0.5)
        }
    }

    var body: some View {
        let frame = Theme.frame(card.colors, land: card.isLand)
        VStack(alignment: .leading, spacing: 2) {
            HStack(alignment: .top, spacing: 3) {
                Text(card.name)
                    .font(.system(size: large ? 11.5 : 10, weight: .semibold))
                    .lineLimit(nameLines)
                    .minimumScaleFactor(0.85)
                    .foregroundStyle(.black.opacity(0.88))
                Spacer(minLength: 0)
                if large { ManaCostView(symbols: card.costSymbols, size: 12).fixedSize().layoutPriority(1) }
            }
            Spacer(minLength: 0)
            if let note = combatNote {
                Text(note)
                    .font(.system(size: 8.5, weight: .bold))
                    .foregroundStyle(.white)
                    .lineLimit(1)
                    .padding(.horizontal, 3)
                    .background(RoundedRectangle(cornerRadius: 3).fill((card.attacking ? Theme.danger : Theme.chosen).opacity(0.9)))
            }
            HStack(alignment: .bottom, spacing: 3) {
                Text(badges)
                    .font(.system(size: 9, weight: .medium))
                    .foregroundStyle(.black.opacity(0.7))
                    .lineLimit(2)
                Spacer(minLength: 0)
                if let p = card.power, let t = card.toughness {
                    Text("\(p)/\(t)")
                        .font(.system(size: large ? 12 : 11, weight: .bold, design: .rounded))
                        .foregroundStyle(card.damage > 0 ? Theme.danger : .black.opacity(0.9))
                        .padding(.horizontal, 4)
                        .background(RoundedRectangle(cornerRadius: 3).fill(.white.opacity(0.55)))
                } else if let l = card.loyalty, !l.isEmpty {
                    Text(l)
                        .font(.system(size: 11, weight: .bold, design: .rounded))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 5)
                        .background(RoundedRectangle(cornerRadius: 3).fill(.black.opacity(0.7)))
                }
            }
        }
        .padding(5)
        .frame(width: width, height: height)
        .background(
            RoundedRectangle(cornerRadius: 6)
                .fill(LinearGradient(colors: [frame, frame.opacity(0.78)], startPoint: .top, endPoint: .bottom))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 6)
                .strokeBorder(borderColor, lineWidth: highlight == .none ? 1 : 2.5)
        )
        .shadow(color: highlight == .none ? .clear : borderColor.opacity(0.7), radius: 5)
        .overlay(alignment: .topTrailing) {
            if card.attacking || card.blocking {
                Image(systemName: card.attacking ? "bolt.fill" : "shield.fill")
                    .font(.system(size: 10, weight: .bold))
                    .foregroundStyle(.white)
                    .padding(3)
                    .background(Circle().fill(card.attacking ? Theme.danger : Theme.chosen))
                    .offset(x: 4, y: -4)
            }
        }
        .overlay(alignment: .topLeading) {
            if card.tapped {
                Image(systemName: "arrow.clockwise")
                    .font(.system(size: 9, weight: .heavy))
                    .foregroundStyle(.white)
                    .padding(3)
                    .background(Circle().fill(.black.opacity(0.75)))
                    .offset(x: -4, y: -4)
            }
        }
        .saturation(card.tapped ? 0.35 : 1)
        .opacity(card.tapped ? 0.78 : 1)
        .contentShape(Rectangle())
        .onHover { inside in
            if inside { engine.inspected = card }
        }
        .onTapGesture {
            if interactive { engine.click(card: card) }
        }
        .contextMenu {
            if interactive, removableFromCombat {
                Button("Remove from combat") { engine.removeFromCombat(card) }
            }
        }
        .help(card.name)
        .accessibilityLabel(Text("\(card.name)\(card.tapped ? ", tapped" : "")"))
    }

    /// "→ defender" on an attacker, "⛨ attacker" on a blocker.
    private var combatNote: String? {
        guard interactive, let s = engine.state, card.attacking || card.blocking else { return nil }
        if let entry = s.combat.first(where: { $0.attacker == card.id }) {
            return "→ " + s.defenderName(entry)
        }
        let blocked = s.combat.filter { $0.blockers.contains(card.id) }.compactMap { s.card($0.attacker)?.name }
        return blocked.isEmpty ? nil : "blocks " + blocked.joined(separator: ", ")
    }

    private var removableFromCombat: Bool {
        guard let s = engine.state, card.controller == s.me else { return false }
        return (card.attacking && s.declaringAttackers) || (card.blocking && s.declaringBlockers)
    }

    private var badges: String {
        var parts: [String] = []
        if let host = card.attachedTo, let name = engine.state?.card(host)?.name { parts.append("on \(name)") }
        if card.commander { parts.append("Cmdr") }
        if card.token { parts.append("Token") }
        if card.sick && card.isCreature && !card.tapped { parts.append("Sick") }
        for (name, n) in card.counters.sorted(by: { $0.key < $1.key }) {
            parts.append("\(n) \(name)")
        }
        if card.damage > 0 { parts.append("\(card.damage) dmg") }
        return parts.joined(separator: " · ")
    }
}

/// Fetches card pictures from Scryfall by name, one at a time, and caches them on disk.
final class CardImages: ObservableObject {
    static let shared = CardImages()
    @Published private(set) var images: [String: NSImage] = [:]
    private var inFlight: Set<String> = []
    private var missing: Set<String> = []
    private var lastRequest = Date.distantPast
    private let queue = DispatchQueue(label: "demonstrate.images")
    var cacheDir: URL?

    private func key(_ card: Card) -> String { card.name }

    func image(for card: Card) -> NSImage? { images[key(card)] }

    func load(_ card: Card) {
        let k = key(card)
        guard !card.faceDown, !card.token, !k.isEmpty, images[k] == nil, !inFlight.contains(k), !missing.contains(k) else { return }
        inFlight.insert(k)
        let file = cacheDir?.appendingPathComponent(k.replacingOccurrences(of: "/", with: "_") + ".jpg")
        queue.async {
            if let file, let img = NSImage(contentsOf: file) {
                self.finish(k, img)
                return
            }
            // Be a polite API client: at most ~6 requests a second.
            let wait = 0.16 - Date().timeIntervalSince(self.lastRequest)
            if wait > 0 { Thread.sleep(forTimeInterval: wait) }
            self.lastRequest = Date()
            var comps = URLComponents(string: "https://api.scryfall.com/cards/named")!
            comps.queryItems = [URLQueryItem(name: "exact", value: k), URLQueryItem(name: "format", value: "image"), URLQueryItem(name: "version", value: "normal")]
            var req = URLRequest(url: comps.url!)
            req.setValue("Demonstrate/0.1", forHTTPHeaderField: "User-Agent")
            req.setValue("image/*", forHTTPHeaderField: "Accept")
            let sem = DispatchSemaphore(value: 0)
            var result: NSImage?
            URLSession.shared.dataTask(with: req) { data, response, _ in
                if let data, (response as? HTTPURLResponse)?.statusCode == 200, let img = NSImage(data: data) {
                    result = img
                    if let file {
                        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
                        try? data.write(to: file)
                    }
                }
                sem.signal()
            }.resume()
            sem.wait()
            self.finish(k, result)
        }
    }

    private func finish(_ k: String, _ img: NSImage?) {
        DispatchQueue.main.async {
            self.inFlight.remove(k)
            if let img { self.images[k] = img } else { self.missing.insert(k) }
        }
    }
}

/// The big readable version of whatever card the pointer is over.
struct CardInspector: View {
    let card: Card?
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let card {
                if showImages, let img = images.image(for: card) {
                    Image(nsImage: img)
                        .resizable()
                        .aspectRatio(contentMode: .fit)
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                        .frame(maxWidth: .infinity)
                }
                HStack(alignment: .firstTextBaseline) {
                    Text(card.name).font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink)
                    Spacer()
                    ManaCostView(symbols: card.costSymbols, size: 14)
                }
                Text(card.type).font(.system(size: 11.5)).foregroundStyle(Theme.dim)
                ScrollView {
                    Text(card.plainText)
                        .font(.system(size: 12))
                        .foregroundStyle(Theme.ink)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .textSelection(.enabled)
                }
                .frame(maxHeight: showImages && images.image(for: card) != nil ? 90 : 220)
                if let p = card.power, let t = card.toughness {
                    Text("\(p)/\(t)").font(.system(size: 13, weight: .bold, design: .rounded)).foregroundStyle(Theme.ink)
                }
            } else {
                Text("Hover a card to read it")
                    .font(.system(size: 12))
                    .foregroundStyle(Theme.dim)
                    .frame(maxWidth: .infinity, minHeight: 80)
            }
        }
        .onChange(of: card) { _, new in
            if showImages, let new { images.load(new) }
        }
    }
}
