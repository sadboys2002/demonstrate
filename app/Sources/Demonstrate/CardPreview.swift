import AppKit
import SwiftUI

/// Reading a card without clicking it: the card the pointer rests on is shown whole beside it (above it, for a card in
/// my hand). On the table it waits a moment first, so nothing flickers while the pointer crosses the board; holding
/// Shift shows it at once. A click, a scroll or leaving the card takes it away. Settings can turn it off.
final class CardPreview: ObservableObject {
    static let shared = CardPreview()

    struct Showing: Equatable {
        let card: Card
        /// The tile's frame in the window (the "root" coordinate space).
        let frame: CGRect
        /// Above the tile (the hand) instead of beside it.
        let above: Bool
    }

    @Published private(set) var showing: Showing?
    /// The card the pointer is on, waiting to be shown.
    private var pending: Showing?
    private var serial = 0
    private var monitor: Any?

    static var enabled: Bool { Prefs.store.object(forKey: "hoverPreview") as? Bool ?? true }
    static var rest: TimeInterval { Metric.time("preview.rest", 0.35) }

    private init() {
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.flagsChanged, .leftMouseDown, .rightMouseDown, .scrollWheel]) { [weak self] e in
            guard let self else { return e }
            if e.type == .flagsChanged {
                if e.modifierFlags.contains(.shift), let p = self.pending { self.show(p) }
            } else {
                // the click uses the card and the scroll moves it: either way the picture is in the way or in the wrong place
                self.pending = nil
                self.serial += 1
                if self.showing != nil { self.showing = nil }
            }
            return e
        }
    }

    /// The pointer came onto a card's tile.
    func enter(_ card: Card, frame: CGRect, above: Bool, wait: TimeInterval) {
        guard Self.enabled, !(card.faceDown && (card.name.isEmpty || card.name == "Face-down card")) else { return }
        let s = Showing(card: card, frame: frame, above: above)
        serial += 1
        let mine = serial
        pending = s
        if wait <= 0 || NSEvent.modifierFlags.contains(.shift) { show(s); return }
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak self] in
            guard let self, self.serial == mine, let p = self.pending else { return }
            self.show(p)
        }
    }

    /// The pointer left that card's tile, or the tile went away.
    func leave(_ card: Int) {
        if pending?.card.id == card { pending = nil; serial += 1 }
        if showing?.card.id == card { showing = nil }
    }

    private func show(_ s: Showing) {
        pending = s
        if showing != s { showing = s }
    }
}

private struct PreviewSpaceKey: EnvironmentKey {
    static let defaultValue: String? = nil
}

extension EnvironmentValues {
    /// The coordinate space card previews are placed in; nil where there is no room for one (a popover).
    var previewSpace: String? {
        get { self[PreviewSpaceKey.self] }
        set { self[PreviewSpaceKey.self] = newValue }
    }
}

/// Tells `CardPreview` when the pointer is on this card's tile, and where the tile is.
struct PreviewOnHover: ViewModifier {
    enum Mode {
        case none
        /// After the pointer has rested on the card (the table).
        case rest
        /// At once, above the card (my hand).
        case instant
    }

    let card: Card
    let mode: Mode
    /// The keys are on this card: shown as if the pointer were.
    var focused = false
    @Environment(\.previewSpace) private var space
    @State private var inside = false

    func body(content: Content) -> some View {
        if mode == .none || space == nil {
            content
        } else {
            content
                .onHover { now in
                    inside = now
                    if !now, !focused { CardPreview.shared.leave(card.id) }
                }
                .onChange(of: focused) { _, now in
                    if !now, !inside { CardPreview.shared.leave(card.id) }
                }
                .background {
                    // the frame is only read while the pointer is here: a board of a hundred tiles measures one
                    if inside || focused, let space {
                        GeometryReader { geo in
                            Color.clear.onAppear {
                                CardPreview.shared.enter(card, frame: geo.frame(in: .named(space)), above: mode == .instant,
                                                         wait: mode == .instant ? 0 : CardPreview.rest)
                            }
                        }
                    }
                }
                .onDisappear { if inside || focused { CardPreview.shared.leave(card.id) } }
        }
    }
}

/// Draws the previewed card over the whole window, clear of the tile it belongs to. Never takes a click.
struct CardPreviewLayer: View {
    @ObservedObject private var preview = CardPreview.shared

    var body: some View {
        GeometryReader { geo in
            if let s = preview.showing {
                let note = Self.note(s.card)
                let w = HandPreview.width
                let h = HandPreview.height + (note == nil ? 0 : Metric.size("preview.noteHeight", 24))
                let gap = Metric.size("handPreview.gap", 8)
                let edge = Metric.size("preview.edge", 8)
                VStack(spacing: Metric.space("preview.note", 4)) {
                    HandPreview(card: s.card)
                    if let note {
                        Text(note)
                            .font(.system(size: Metric.font("preview.note", 12), weight: .semibold)).foregroundStyle(Theme.ink)
                            .lineLimit(1)
                            .padding(.horizontal, Metric.space("preview.noteX", 8)).padding(.vertical, Metric.space("preview.noteY", 2))
                            .background(Capsule().fill(Theme.shade(.heavy)))
                    }
                }
                .frame(width: w, height: h)
                .position(Self.place(s, size: CGSize(width: w, height: h), in: geo.size, gap: gap, edge: edge))
                .transition(.opacity)
                .id(s.card.id)
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    /// The centre of a preview of `size` for the tile at `s.frame`: above it, or to its right, or to its left when the
    /// right has no room; always whole inside the window.
    static func place(_ s: CardPreview.Showing, size: CGSize, in window: CGSize, gap: CGFloat, edge: CGFloat) -> CGPoint {
        let halfW = size.width / 2, halfH = size.height / 2
        func clampX(_ x: CGFloat) -> CGFloat { min(max(x, halfW + edge), max(window.width - halfW - edge, halfW + edge)) }
        func clampY(_ y: CGFloat) -> CGFloat { min(max(y, halfH + edge), max(window.height - halfH - edge, halfH + edge)) }
        if s.above {
            return CGPoint(x: clampX(s.frame.midX), y: clampY(s.frame.minY - gap - halfH))
        }
        let right = s.frame.maxX + gap + halfW
        let x = right + halfW + edge <= window.width ? right : s.frame.minX - gap - halfW
        return CGPoint(x: clampX(x), y: clampY(s.frame.midY))
    }

    /// What the printed card cannot say about a permanent: its power and toughness now, its counters, its damage.
    static func note(_ card: Card) -> String? {
        guard card.zone == "Battlefield" else { return nil }
        var parts: [String] = []
        if let p = card.power, let t = card.toughness { parts.append("\(p)/\(t)") }
        else if let l = card.loyalty, !l.isEmpty { parts.append("\(l) loyalty") }
        for (name, n) in card.counters.sorted(by: { $0.key < $1.key }) where name != "Loyalty" { parts.append("\(n) \(name)") }
        if card.damage > 0 { parts.append("\(card.damage) damage") }
        if card.tapped { parts.append("tapped") }
        return parts.isEmpty ? nil : parts.joined(separator: " · ")
    }
}
