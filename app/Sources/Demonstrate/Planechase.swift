import AppKit
import SwiftUI

/// The plane in a game of Planechase, in the side pane: its picture or text, the planar die with the latest roll, and
/// the button that rolls it (a special action: my main phase, an empty stack, {X} for the X-th roll this turn).
struct PlanePanel: View {
    @EnvironmentObject var engine: Engine
    let state: GameState
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    private var dieCard: Card? { state.planechase?.die.flatMap { state.card($0) } }
    private var canRoll: Bool { dieCard.map { state.prompt.actionableCards.contains($0.id) } ?? false }
    private var cost: Int { state.planechase?.rolls ?? 0 }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("plane.rows", 6)) {
            HStack {
                Text("PLANECHASE").font(.system(size: Metric.font("plane.header", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                Spacer()
                if let me = state.me, let left = state.planechase?.planarDecks[String(me)] {
                    Text("\(left) in your planar deck").font(.system(size: Metric.font("plane.deckCount", 11))).foregroundStyle(Theme.dim)
                }
            }
            ForEach(state.planes) { plane in
                planeView(plane)
            }
            if state.planes.isEmpty {
                Text("No plane face up").font(.system(size: Metric.font("plane.empty", 11))).foregroundStyle(Theme.dim)
            }
            HStack(spacing: Metric.space("plane.dieGap", 10)) {
                PlanarDie(roll: engine.dieRoll)
                VStack(alignment: .leading, spacing: Metric.space("plane.rollRows", 4)) {
                    Text(rollSentence).font(.system(size: Metric.font("plane.roll", 11))).foregroundStyle(Theme.ink)
                        .fixedSize(horizontal: false, vertical: true)
                    if let die = dieCard, !state.gameOver {
                        Button { engine.click(card: die) } label: {
                            HStack(spacing: Metric.space("plane.buttonInline", 4)) {
                                Text("Roll the planar die")
                                if cost > 0 { ManaCostView(symbols: [String(cost)], size: Metric.size("plane.rollCost", 11)) } else { Text("· free").foregroundStyle(.secondary) }
                            }
                        }
                        .disabled(!canRoll)
                        .help(canRoll ? "Roll it: chaos (1 in 6) sets off the plane's chaos ability, the planeswalker symbol (1 in 6) moves to the next plane."
                                      : "You can roll the planar die in your main phase while the stack is empty.")
                    }
                }
            }
        }
    }

    private var rollSentence: String {
        guard let r = engine.dieRoll else { return "No roll yet this game." }
        let who = r.player == state.me ? "You" : (state.players.first { $0.id == r.player }?.name ?? "Someone")
        switch r.result {
        case "Chaos": return "\(who) rolled chaos: the plane's chaos ability."
        case "Planeswalk": return "\(who) rolled the planeswalker symbol: on to a new plane."
        default: return "\(who) rolled a blank: nothing happens."
        }
    }

    @ViewBuilder private func planeView(_ plane: Card) -> some View {
        let picture = showImages ? images.image(for: plane) : nil
        VStack(alignment: .leading, spacing: Metric.space("plane.cardRows", 4)) {
            if let picture {
                let shown = PlanarDieImages.landscape(picture, key: plane.name)
                Image(nsImage: shown).resizable().interpolation(.high)
                    .aspectRatio(shown.size.width / max(1, shown.size.height), contentMode: .fit)
                    .frame(maxWidth: .infinity)
                    .clipShape(RoundedRectangle(cornerRadius: Metric.radius("plane.picture", 6)))
            }
            HStack(alignment: .firstTextBaseline) {
                Text(plane.name).font(.system(size: Metric.font("plane.name", 13), weight: .semibold)).foregroundStyle(Theme.ink)
                Spacer()
                Text(plane.type.replacingOccurrences(of: " - ", with: " — ")).font(.system(size: Metric.font("plane.type", 11))).foregroundStyle(Theme.dim)
            }
            if picture == nil {
                Text(plane.plainText).font(.system(size: Metric.font("plane.text", 11))).foregroundStyle(Theme.ink)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .contentShape(Rectangle())
        .onTapGesture { engine.inspected = plane }
        .help("Click to read \(plane.name) in the side pane")
        .task(id: plane.name) { if showImages { images.load(plane) } }
    }
}

/// The planar die: blank, chaos or the planeswalker symbol (Forge's pictures), tumbling in when a new roll comes.
struct PlanarDie: View {
    let roll: Engine.DieRoll?
    @State private var spin: Double = 0
    @State private var scale: CGFloat = 1

    private var symbol: NSImage? {
        switch roll?.result {
        case "Chaos": return PlanarDieImages.shared.image("planar_chaos.png")
        case "Planeswalk": return PlanarDieImages.shared.image("planar_walk.png")
        default: return nil
        }
    }

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: Metric.radius("plane.die", 9))
                .fill(LinearGradient(colors: [Color(white: 0.24), Color(white: 0.1)], startPoint: .topLeading, endPoint: .bottomTrailing))
            RoundedRectangle(cornerRadius: Metric.radius("plane.die", 9)).strokeBorder(.white.opacity(0.25), lineWidth: Metric.border("plane.die", 1))
            if let symbol {
                Image(nsImage: symbol).resizable().interpolation(.high).padding(Metric.space("plane.dieSymbol", 7))
            }
        }
        .frame(width: Metric.size("plane.die", 46), height: Metric.size("plane.die", 46))
        .rotationEffect(.degrees(spin))
        .scaleEffect(scale)
        .shadow(color: roll?.result == "Chaos" ? .orange.opacity(0.8) : roll?.result == "Planeswalk" ? .cyan.opacity(0.8) : .clear, radius: Metric.size("plane.dieGlow", 8))
        .onChange(of: roll) { _, new in
            guard new != nil, Animations.shared.enabled else { return }
            spin = -540
            scale = 0.5
            withAnimation(.spring(response: Metric.time("plane.dieRoll.response", 0.7), dampingFraction: Metric.time("plane.dieRoll.damping", 0.65))) { spin = 0; scale = 1 }
        }
        .accessibilityLabel(Text("Planar die: \(roll?.result ?? "not rolled")"))
    }
}

/// Forge's die faces from res/skins/default.
final class PlanarDieImages {
    static let shared = PlanarDieImages()
    private var cache: [String: NSImage] = [:]

    private static var turned: [String: NSImage] = [:]

    /// Scryfall keeps a plane's scan upright with the card printed on its side; turned a quarter to read it.
    static func landscape(_ img: NSImage, key: String) -> NSImage {
        guard img.size.height > img.size.width else { return img }
        if let done = turned[key] { return done }
        let out = NSImage(size: NSSize(width: img.size.height, height: img.size.width))
        out.lockFocus()
        let t = NSAffineTransform()
        t.translateX(by: 0, yBy: img.size.width)
        t.rotate(byDegrees: -90)
        t.concat()
        img.draw(in: NSRect(origin: .zero, size: img.size))
        out.unlockFocus()
        turned[key] = out
        return out
    }

    func image(_ file: String) -> NSImage? {
        if let done = cache[file] { return done }
        guard let url = PlaymatImages.shared.engineDir?.appendingPathComponent("res/skins/default/" + file),
              let img = NSImage(contentsOf: url) else { return nil }
        cache[file] = img
        return img
    }
}
