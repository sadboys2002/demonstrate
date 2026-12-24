import SwiftUI

/// The app's colors. Each one is a design token (Tokens, app/Resources/demonstrate.tokens.json) so it can be tuned in
/// Penpot while the app runs; the value written here is the fallback when the token is missing.
enum Theme {
    private static func c(_ token: String, _ r: Double, _ g: Double, _ b: Double) -> Color {
        Tokens.shared.color(token, Color(red: r, green: g, blue: b))
    }

    static var table: Color { c("color.base.table", 0.08, 0.09, 0.11) }
    static var panel: Color { c("color.base.panel", 0.12, 0.14, 0.16) }
    static var panelEdge: Color { Tokens.shared.color("color.base.panelEdge", Theme.wash(.soft)) }
    static var ink: Color { c("color.base.ink", 0.91, 0.92, 0.95) }
    static var dim: Color { c("color.base.dim", 0.62, 0.65, 0.69) }
    static var actionable: Color { c("color.base.actionable", 0.37, 0.81, 0.51) }
    static var selectable: Color { c("color.base.selectable", 0.98, 0.79, 0.29) }
    static var chosen: Color { c("color.base.chosen", 0.40, 0.69, 1.00) }
    static var danger: Color { c("color.base.danger", 0.95, 0.39, 0.35) }

    /// Card frame colour from Forge's colour string ("W", "UB", "C"...).
    static func frame(_ colors: String?, land: Bool) -> Color {
        let letters = (colors ?? "").uppercased().filter { "WUBRG".contains($0) }
        if letters.count > 1 { return c("color.frame.multi", 0.73, 0.60, 0.27) }
        switch letters.first {
        case "W": return c("color.frame.W", 0.87, 0.84, 0.71)
        case "U": return c("color.frame.U", 0.30, 0.53, 0.78)
        case "B": return c("color.frame.B", 0.36, 0.36, 0.44)
        case "R": return c("color.frame.R", 0.78, 0.36, 0.29)
        case "G": return c("color.frame.G", 0.29, 0.60, 0.39)
        default: return land ? c("color.frame.land", 0.50, 0.42, 0.34) : c("color.frame.colorless", 0.56, 0.57, 0.61)
        }
    }

    static func mana(_ symbol: String) -> Color {
        switch symbol.uppercased() {
        case "W": return c("color.mana.W", 0.96, 0.93, 0.78)
        case "U": return c("color.mana.U", 0.58, 0.76, 0.97)
        case "B": return c("color.mana.B", 0.59, 0.58, 0.68)
        case "R": return c("color.mana.R", 0.96, 0.58, 0.51)
        case "G": return c("color.mana.G", 0.54, 0.82, 0.61)
        default: return c("color.mana.C", 0.80, 0.81, 0.83)
        }
    }

    /// A color of the animations or the card back, by token name ("color.effect.poison"), with its fallback.
    static func token(_ name: String, _ r: Double, _ g: Double, _ b: Double) -> Color { c(name, r, g, b) }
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
        HStack(spacing: Metric.space("mana.gap", 1.5)) {
            ForEach(Array(symbols.enumerated()), id: \.offset) { _, s in
                Text(s.replacingOccurrences(of: "/", with: ""))
                    .font(.system(size: size * 0.62, weight: .bold, design: .rounded))
                    .foregroundStyle(Theme.shade(.heavy))
                    .frame(width: size, height: size)
                    .background(Circle().fill(Theme.mana(s)))
            }
        }
    }
}

enum CardHighlight {
    case none, actionable, selectable, chosen
}

/// How a card is drawn on the table, chosen in Settings. To add a style: a case here with its label, sizes and
/// picture, and a face in `CardTile`. The raw value is what Settings stores, so do not rename a case.
enum TileStyle: String, CaseIterable, Identifiable {
    /// A small card of our own: name bar, the art, the mana cost and power/toughness. The default.
    case art
    /// Real card proportions (63:88), showing the Scryfall scan.
    case scan
    /// Frame colour, name and status text; no pictures.
    case text

    static let standard = TileStyle.art
    var id: String { rawValue }

    var label: String {
        switch self {
        case .art: return "Illustrated"
        case .scan: return "Card scans"
        case .text: return "Text only"
        }
    }

    var summary: String {
        switch self {
        case .art: return "Name, art, mana cost and power/toughness. Names stay readable, also on attached cards."
        case .scan: return "The printed card, smaller. More cards fit in a row; click a card to read it."
        case .text: return "Coloured tiles with the name. Nothing is downloaded for the table."
        }
    }

    /// The Scryfall picture a tile of this style and width is drawn from.
    func picture(width: CGFloat) -> ImageVersion? {
        switch self {
        case .art: return .art
        case .scan: return width * 2 <= 146 ? .small : .normal
        case .text: return nil
        }
    }

    func size(large: Bool) -> CGSize {
        switch self {
        case .scan:
            return large ? CGSize(width: Metric.size("scan.handWidth", 66), height: Metric.size("scan.handHeight", 92))
                : CGSize(width: Metric.size("scan.width", 58), height: Metric.size("scan.height", 81))
        case .text, .art:
            return large ? CGSize(width: Metric.size("tile.handWidth", 118), height: Metric.size("tile.handHeight", 86))
                : CGSize(width: Metric.size("tile.width", 92), height: Metric.size("tile.height", 62))
        }
    }

    /// How much of an attached card shows above the card it is on.
    var strip: CGFloat { self == .scan ? Metric.size("scan.strip", 12) : Metric.size("tile.strip", 17) }
    var corner: CGFloat { self == .scan ? Metric.radius("scan.corner", 4) : Metric.radius("tile.corner", 6) }
}

/// The card style in use. Settings, the lobby and the Game menu change and remember it; DEMONSTRATE_TILES=art|scan|text
/// picks one for a single run (test hook).
final class TileSettings: ObservableObject {
    static let shared = TileSettings()
    @Published var style: TileStyle

    private init() {
        let named = ProcessInfo.processInfo.environment["DEMONSTRATE_TILES"] ?? Prefs.store.string(forKey: "tileStyle")
        style = named.flatMap(TileStyle.init(rawValue:)) ?? .standard
    }

    func choose(_ s: TileStyle) {
        style = s
        Prefs.store.set(s.rawValue, forKey: "tileStyle")
    }
}

/// What a face-down card shows.
struct CardBack: View {
    private static var tan: Color { Theme.token("color.cardBack.trim", 0.87, 0.73, 0.34) }

    var body: some View {
        ZStack {
            LinearGradient(colors: [Theme.token("color.cardBack.top", 0.24, 0.22, 0.36), Theme.token("color.cardBack.bottom", 0.12, 0.11, 0.19)],
                           startPoint: .top, endPoint: .bottom)
            RoundedRectangle(cornerRadius: Metric.radius("cardBack.trim", 3))
                .strokeBorder(Self.tan.opacity(0.45), lineWidth: Metric.border("cardBack.trim", 1))
                .padding(Metric.space("cardBack.trim", 3))
            Image(systemName: "eye.slash.fill").font(.system(size: Metric.font("cardBack.icon", 13))).foregroundStyle(Self.tan.opacity(0.7))
        }
    }
}

/// A card on the table, in the hand or in a list. Small on the battlefield, larger in hand.
struct CardTile: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var tiles = TileSettings.shared
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true
    @AppStorage("showKeywordIcons") private var showIcons = true
    let card: Card
    var large = false
    var interactive = true
    /// Lines the name may take; a card under another one shows only a strip, where a second line would be cut off.
    var nameLines = 2
    /// Whether resting the pointer on the tile shows the whole card (CardPreview): after a moment, or at once in my hand.
    var preview = PreviewOnHover.Mode.rest

    private var style: TileStyle { tiles.style }
    /// The arrow keys are on this card of my hand.
    private var walkedTo: Bool { preview == .instant && engine.handCursor == card.id }
    private var size: CGSize { style.size(large: large) }

    /// The picture this style draws the card from, if any and if pictures are wanted.
    private var picture: ImageVersion? { showImages ? style.picture(width: size.width) : nil }
    /// That picture, once it has arrived. Tokens and face-down cards have none.
    private var pictureImage: NSImage? {
        guard !card.token, !card.faceDown, let picture else { return nil }
        return images.image(for: card, picture)
    }

    private var highlight: CardHighlight {
        guard interactive, let p = engine.state?.prompt else { return .none }
        if p.chosen.contains(card.id) { return .chosen }
        if p.selectableCards.contains(card.id) { return .selectable }
        if p.actionableCards.contains(card.id) { return .actionable }
        return .none
    }

    /// The creatures attacking this card (a planeswalker), mine or anybody's.
    private var attackedBy: [Card] {
        guard interactive, card.isWalker, let s = engine.state else { return [] }
        return s.attackers(of: card)
    }
    /// My next declared attacker goes at this planeswalker.
    private var aimedAt: Bool { interactive && engine.state?.attackAim?.id == card.id }
    /// I am declaring attackers and could aim them at this planeswalker.
    private var attackable: Bool {
        guard interactive, card.isWalker, let s = engine.state, s.declaringAttackers, card.controller != s.me else { return false }
        return s.attackableWalkers.contains { $0.id == card.id }
    }

    private var borderColor: Color {
        if aimedAt || !attackedBy.isEmpty { return Theme.danger }
        switch highlight {
        case .chosen: return Theme.chosen
        case .selectable: return Theme.selectable
        case .actionable: return Theme.actionable
        case .none: return Theme.shade(.medium)
        }
    }

    /// Nothing to point out about this card: no highlight, not attacked, not aimed at.
    private var plain: Bool { highlight == .none && !aimedAt && attackedBy.isEmpty }

    private var frameColor: Color { Theme.frame(card.colors, land: card.isLand) }
    private var frameFill: LinearGradient {
        LinearGradient(colors: [frameColor, frameColor.opacity(0.78)], startPoint: .top, endPoint: .bottom)
    }

    var body: some View {
        Group {
            switch style {
            case .text: textFace
            case .scan: scanFace
            case .art: artFace
            }
        }
        .frame(width: size.width, height: size.height)
        .clipShape(RoundedRectangle(cornerRadius: style.corner))
        .overlay(
            RoundedRectangle(cornerRadius: style.corner)
                .strokeBorder(borderColor, lineWidth: plain ? Metric.border("tile.plain", 1) : Metric.border("tile.lit", 2.5))
        )
        .overlay {
            // while I declare attackers: a planeswalker I could aim at, drawn like the opponents' name bars
            if attackable, plain {
                RoundedRectangle(cornerRadius: style.corner)
                    .strokeBorder(Theme.selectable, style: StrokeStyle(lineWidth: 2, dash: [4, 3]))
            }
        }
        .shadow(color: plain ? .clear : borderColor.opacity(0.7), radius: Metric.size("tile.glow", 5))
        .overlay { if interactive { CardAnimations(card: card.id) } }
        .modifier(FlipTurn(card: card.id))
        .overlay(alignment: .topTrailing) {
            if card.attacking || card.blocking {
                Image(systemName: card.attacking ? "bolt.fill" : "shield.fill")
                    .font(.system(size: Metric.font("tile.combatIcon", 10), weight: .bold))
                    .foregroundStyle(.white)
                    .padding(Metric.space("tile.badge", 3))
                    .background(Circle().fill(card.attacking ? Theme.danger : Theme.chosen))
                    .offset(x: Metric.size("tile.badgeOffset", 4), y: -Metric.size("tile.badgeOffset", 4))
            }
        }
        .overlay(alignment: .topLeading) {
            if card.tapped {
                Image(systemName: "arrow.clockwise")
                    .font(.system(size: Metric.font("tile.tappedIcon", 9), weight: .heavy))
                    .foregroundStyle(.white)
                    .padding(Metric.space("tile.badge", 3))
                    .background(Circle().fill(Theme.shade(.heavy)))
                    .offset(x: -Metric.size("tile.badgeOffset", 4), y: -Metric.size("tile.badgeOffset", 4))
            }
        }
        .saturation(card.tapped ? 0.35 : 1)
        .opacity(card.tapped ? 0.78 : 1)
        // a scan turns like a real card, but only part of the way: a quarter turn would take the room of two cards
        .rotationEffect(.degrees(style == .scan && card.tapped ? 14 : 0))
        .contentShape(Rectangle())
        // a click shows the card in the side pane (hovering does not: the pane would flick through every card the
        // pointer crosses); a lit card is also played, tapped or chosen, as before
        .onTapGesture {
            engine.inspected = card
            if interactive { engine.click(card: card) }
        }
        .contextMenu {
            Button("Show in side pane") { engine.inspected = card }
            if interactive, removableFromCombat {
                Button("Remove from combat") { engine.removeFromCombat(card) }
            }
        }
        .overlay {
            // the card of my hand the arrow keys are on
            if walkedTo {
                RoundedRectangle(cornerRadius: style.corner).strokeBorder(Theme.ink, lineWidth: Metric.border("tile.cursor", 2))
            }
        }
        .offset(y: walkedTo ? -Metric.size("hand.cursorLift", 5) : 0)
        .modifier(PreviewOnHover(card: card, mode: preview, focused: walkedTo || (interactive && engine.debugHover == card.id)))
        .accessibilityLabel(Text("\(card.name)\(card.tapped ? ", tapped" : "")"))
        .task(id: "\(card.name)|\(style.rawValue)|\(card.faceDown)|\(showImages)") {
            if let picture { images.load(card, picture) }
        }
    }

    // MARK: faces

    /// The text-only tile.
    private var textFace: some View {
        VStack(alignment: .leading, spacing: Metric.space("tile.rows", 2)) {
            HStack(alignment: .top, spacing: Metric.space("tile.inline", 3)) {
                Text(card.name)
                    .font(.system(size: large ? Metric.font("tile.nameHand", 11) : Metric.font("tile.name", 10), weight: .semibold))
                    .lineLimit(nameLines)
                    .minimumScaleFactor(0.85)
                    .foregroundStyle(Theme.shade(.heavy))
                Spacer(minLength: 0)
                if large { ManaCostView(symbols: card.costSymbols, size: Metric.size("mana.textHand", 12)).fixedSize().layoutPriority(1) }
            }
            iconRow
            Spacer(minLength: 0)
            combatPill
            HStack(alignment: .bottom, spacing: Metric.space("tile.inline", 3)) {
                Text(badges())
                    .font(.system(size: Metric.font("tile.badges", 9), weight: .medium))
                    .foregroundStyle(Theme.shade(.strong))
                    .lineLimit(2)
                Spacer(minLength: 0)
                strengthBox
            }
        }
        .padding(Metric.space("tile.text", 5))
        .frame(width: size.width, height: size.height)
        .background(frameFill)
    }

    /// The scan, with what the scan cannot know (current power/toughness, counters, combat) drawn over it.
    private var scanFace: some View {
        ZStack {
            if card.faceDown {
                CardBack()
                if card.name != "Face-down card" { drawnName.padding(Metric.space("tile.drawnName", 4)) }
            } else if let img = pictureImage {
                Image(nsImage: img).resizable().interpolation(.high)
            } else {
                // tokens have no scan; a card whose scan has not arrived looks the same until it does
                frameFill
                VStack(spacing: Metric.space("tile.rows", 2)) {
                    drawnName
                    Spacer(minLength: 0)
                }
                .padding(Metric.space("tile.drawnName", 4))
            }
            VStack(alignment: .leading, spacing: Metric.space("tile.rows", 2)) {
                HStack(spacing: 0) {
                    Spacer(minLength: 0)
                    iconRow
                }
                .padding(.top, size.height * 0.12)
                Spacer(minLength: 0)
                combatPill
                statusPill(badges(short: true))
                HStack(spacing: 0) {
                    Spacer(minLength: 0)
                    strengthBox
                }
            }
            .padding(Metric.space("scan.overlay", 2))
        }
    }

    private var drawnName: some View {
        VStack(spacing: Metric.space("tile.drawnNameGap", 1)) {
            Text(card.name)
                .font(.system(size: Metric.font("tile.drawnName", 9), weight: .semibold))
                .lineLimit(3)
                .minimumScaleFactor(0.8)
                .multilineTextAlignment(.center)
                .foregroundStyle(card.faceDown ? Theme.wash(.bright) : Theme.shade(.heavy))
            if card.token {
                Text("TOKEN").font(.system(size: Metric.font("tile.tokenLabel", 8), weight: .heavy)).foregroundStyle(Theme.shade(.strong))
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
    }

    /// A small card of our own: name bar in the frame colour, the art, the cost and power/toughness.
    private var artFace: some View {
        let bar: CGFloat = large ? Metric.size("tile.nameBarHand", 17) : Metric.size("tile.nameBar", 14)
        return VStack(spacing: 0) {
            HStack(spacing: Metric.space("tile.inline", 3)) {
                Text(card.name.isEmpty ? "Face-down" : card.name)
                    .padding(.leading, card.tapped ? Metric.space("tile.tappedInset", 7) : 0)   // the tapped mark sits on this corner
                    .font(.system(size: large ? Metric.font("tile.artNameHand", 11) : Metric.font("tile.artName", 10), weight: .semibold))
                    .lineLimit(1)
                    .minimumScaleFactor(0.75)
                    .foregroundStyle(Theme.shade(.heavy))
                Spacer(minLength: 0)
                if large { ManaCostView(symbols: card.costSymbols, size: Metric.size("mana.artHand", 11)).fixedSize().layoutPriority(1) }
            }
            .padding(.horizontal, Metric.space("tile.nameBar", 4))
            .frame(height: bar)
            .background(frameColor)
            ZStack {
                if card.faceDown {
                    CardBack()
                } else if let img = pictureImage {
                    Image(nsImage: img).resizable().interpolation(.high).scaledToFill()
                        .frame(width: size.width, height: size.height - bar).clipped()
                } else {
                    frameFill.opacity(0.8)
                }
                VStack(alignment: .leading, spacing: Metric.space("tile.rows", 2)) {
                    HStack(spacing: 0) {
                        Spacer(minLength: 0)
                        iconRow
                    }
                    Spacer(minLength: 0)
                    combatPill
                    statusPill(badges())
                    HStack(alignment: .bottom, spacing: Metric.space("tile.inline", 3)) {
                        if !large, !card.costSymbols.isEmpty {
                            ManaCostView(symbols: card.costSymbols, size: Metric.size("mana.art", 10))
                                .padding(Metric.space("tile.manaPill", 1.5))
                                .background(Capsule().fill(Theme.shade(.strong)))
                        }
                        Spacer(minLength: 0)
                        strengthBox
                    }
                }
                .padding(Metric.space("tile.artOverlay", 3))
            }
            .frame(width: size.width, height: size.height - bar)
        }
    }

    // MARK: parts the faces share

    /// The permanent's keyword icons (Settings can turn them off).
    @ViewBuilder private var iconRow: some View {
        if showIcons, let icons = card.icons, !icons.isEmpty {
            KeywordIconRow(icons: icons, size: style == .scan ? Metric.size("icon.scan", 11) : (large ? Metric.size("icon.hand", 15) : Metric.size("icon.tile", 13)),
                           limit: style == .scan ? 4 : (large ? 7 : 6))
        }
    }

    @ViewBuilder private var combatPill: some View {
        if let note = combatNote {
            Text(note)
                .font(.system(size: Metric.font("tile.pill", 9), weight: .bold))
                .foregroundStyle(.white)
                .lineLimit(1)
                .padding(.horizontal, Metric.space("tile.pillX", 3))
                .background(RoundedRectangle(cornerRadius: Metric.radius("tile.pill", 3)).fill((card.blocking ? Theme.chosen : Theme.danger).opacity(0.9)))
                .help(combatHelp)
        }
    }

    /// Status text that has to stay readable on top of a picture.
    @ViewBuilder private func statusPill(_ text: String) -> some View {
        if !text.isEmpty {
            Text(text)
                .font(.system(size: Metric.font("tile.pill", 9), weight: .semibold))
                .foregroundStyle(.white)
                .lineLimit(style == .scan ? 2 : 1)
                .padding(.horizontal, Metric.space("tile.pillX", 3))
                .padding(.vertical, Metric.space("tile.pillY", 1))
                .background(RoundedRectangle(cornerRadius: Metric.radius("tile.pill", 3)).fill(Theme.shade(.strong)))
        }
    }

    @ViewBuilder private var strengthBox: some View {
        let onPicture = style != .text
        if let p = card.power, let t = card.toughness {
            Text("\(p)/\(t)")
                .font(.system(size: large ? Metric.font("tile.strengthHand", 12) : Metric.font("tile.strength", 11), weight: .bold, design: .rounded))
                .foregroundStyle(card.damage > 0 ? Theme.danger : Theme.shade(.heavy))
                .padding(.horizontal, Metric.space("tile.strengthX", 4))
                .background(RoundedRectangle(cornerRadius: Metric.radius("tile.strength", 3)).fill(.white.opacity(onPicture ? 0.92 : 0.55)))
        } else if let l = card.loyalty, !l.isEmpty {
            // the loyalty shield of a printed planeswalker: its shape and the white edge keep it apart from a
            // power/toughness box and readable on dark art
            Text(l)
                .font(.system(size: large ? Metric.font("tile.loyaltyHand", 13) : Metric.font("tile.loyalty", 12), weight: .heavy, design: .rounded))
                .foregroundStyle(.white)
                .padding(.horizontal, Metric.space("tile.loyaltyX", 6))
                .padding(.top, Metric.space("tile.loyaltyTop", 1)).padding(.bottom, Metric.space("tile.loyaltyBottom", 3))
                .frame(minWidth: Metric.size("tile.loyaltyMin", 24))
                .background(LoyaltyShape().fill(Theme.shade(.heavy)))
                .overlay(LoyaltyShape().stroke(Theme.wash(.bright), lineWidth: Metric.border("tile.loyalty", 1.2)))
                .help("\(l) loyalty")
                .accessibilityLabel(Text("\(l) loyalty"))
        }
    }

    /// "→ defender" on an attacker, "⛨ attacker" on a blocker.
    private var combatNote: String? {
        guard interactive, let s = engine.state else { return nil }
        let on = attackedBy
        if !on.isEmpty {
            // a planeswalker under attack: how many creatures, and the damage coming through as the blocks stand
            let dmg = s.unblockedDamage(to: card)
            return style == .scan ? "⚔ \(dmg) dmg" : "⚔ ×\(on.count) · \(dmg) dmg"   // a scan is 58 points wide
        }
        if aimedAt { return style == .scan ? "⚔ target" : "⚔ your target" }
        guard card.attacking || card.blocking else { return nil }
        if let entry = s.combat.first(where: { $0.attacker == card.id }) {
            return "→ " + s.defenderName(entry)
        }
        let blocked = s.combat.filter { $0.blockers.contains(card.id) }.compactMap { s.card($0.attacker)?.name }
        return blocked.isEmpty ? nil : "blocks " + blocked.joined(separator: ", ")
    }

    private var combatHelp: String {
        guard let s = engine.state else { return "" }
        let on = attackedBy
        guard !on.isEmpty else { return aimedAt ? "Your next attackers go at \(card.name)" : "" }
        let dmg = s.unblockedDamage(to: card)
        let names = on.map { c in "\(c.name)\(c.power.map { " (\($0))" } ?? "")" }.joined(separator: ", ")
        let fate = Int(card.loyalty ?? "").map { dmg >= $0 ? " That is enough to destroy it." : " It would be left with \($0 - dmg) loyalty." } ?? ""
        return "\(card.name) is attacked by \(names). \(dmg) damage is unblocked.\(fate)"
    }

    private var removableFromCombat: Bool {
        guard let s = engine.state, card.controller == s.me else { return false }
        return (card.attacking && s.declaringAttackers) || (card.blocking && s.declaringBlockers)
    }

    /// `short` leaves out what a narrow card has no room for: what it is attached to, and that it is a token.
    private func badges(short: Bool = false) -> String {
        var parts: [String] = []
        if !short, let host = card.attachedTo, let name = engine.state?.card(host)?.name { parts.append("on \(name)") }
        if card.commander { parts.append("Cmdr") }
        if !short, card.token { parts.append("Token") }
        if card.sick && card.isCreature && !card.tapped { parts.append("Sick") }
        // loyalty counters are the number in the shield; twice on one tile, the second covered the card
        let shown = card.loyalty?.isEmpty == false && card.power == nil ? card.counters.filter { $0.key != "Loyalty" } : card.counters
        for (name, n) in shown.sorted(by: { $0.key < $1.key }) {
            parts.append("\(n) \(name)")
        }
        if card.damage > 0 { parts.append("\(card.damage) dmg") }
        return parts.joined(separator: " · ")
    }
}

/// The outline of a planeswalker's loyalty box: flat on top, a point at the bottom.
struct LoyaltyShape: Shape {
    func path(in r: CGRect) -> Path {
        var p = Path()
        let dip = min(4, r.height * 0.22), c: CGFloat = 3
        p.move(to: CGPoint(x: r.minX + c, y: r.minY))
        p.addLine(to: CGPoint(x: r.maxX - c, y: r.minY))
        p.addQuadCurve(to: CGPoint(x: r.maxX, y: r.minY + c), control: CGPoint(x: r.maxX, y: r.minY))
        p.addLine(to: CGPoint(x: r.maxX, y: r.maxY - dip))
        p.addLine(to: CGPoint(x: r.midX, y: r.maxY))
        p.addLine(to: CGPoint(x: r.minX, y: r.maxY - dip))
        p.addLine(to: CGPoint(x: r.minX, y: r.minY + c))
        p.addQuadCurve(to: CGPoint(x: r.minX + c, y: r.minY), control: CGPoint(x: r.minX, y: r.minY))
        p.closeSubpath()
        return p
    }
}

enum ImageVersion: String {
    /// 146×204, for a scan the size of a tile.
    case small
    /// 488×680, the readable scan.
    case normal
    /// The illustration alone, about 626×457.
    case art = "art_crop"
}

/// Fetches card pictures from Scryfall by name and caches them on disk. Everything asked for within a moment
/// (a whole board appearing) is looked up in one request.
final class CardImages: ObservableObject {
    static let shared = CardImages()
    /// Keyed by card name and version.
    @Published private(set) var images: [String: NSImage] = [:]
    private var inFlight: Set<String> = []
    private var missing: Set<String> = []
    private var waiting: [Wanted] = []
    private var flushPlanned = false
    private var lastRequest = Date.distantPast
    /// Picture addresses by card name (or by printing, "name|SET|number"), then by version. Touched on `queue` only.
    private var addresses: [String: [String: String]] = [:]
    private let queue = DispatchQueue(label: "demonstrate.images")
    var cacheDir: URL?

    private struct Wanted {
        let name: String, version: ImageVersion, key: String
        /// A printing (a card in a draft pack): its set and collector number, as Forge names them.
        var edition: String? = nil, number: String? = nil
        /// What the addresses are filed under: the name, or the printing.
        var lookup: String { edition.map { "\(name)|\($0)|\(number ?? "")" } ?? name }
    }

    private func key(_ name: String, _ version: ImageVersion) -> String { name + "|" + version.rawValue }
    private func key(_ name: String, set: String, number: String, _ version: ImageVersion) -> String {
        "\(name)|\(set)|\(number)|\(version.rawValue)"
    }

    /// The picture of one printing (a card of a draft pack, which shows the set being drafted).
    func image(named name: String, set: String, number: String, _ version: ImageVersion = .normal) -> NSImage? {
        images[key(name, set: set, number: number, version)]
    }

    func load(named name: String, set: String, number: String, _ version: ImageVersion = .normal) {
        let k = key(name, set: set, number: number, version)
        guard !name.isEmpty, images[k] == nil, !inFlight.contains(k), !missing.contains(k) else { return }
        inFlight.insert(k)
        enqueue(Wanted(name: name, version: version, key: k, edition: set, number: number))
    }

    func image(for card: Card, _ version: ImageVersion = .normal) -> NSImage? { images[key(card.name, version)] }

    /// A picture by card name alone (a playmat's art).
    func image(named name: String, _ version: ImageVersion = .normal) -> NSImage? { images[key(name, version)] }

    func load(_ card: Card, _ version: ImageVersion = .normal) {
        guard !card.faceDown, !card.token else { return }
        load(named: card.name, version)
    }

    func load(named name: String, _ version: ImageVersion = .normal) {
        let k = key(name, version)
        guard !name.isEmpty, images[k] == nil, !inFlight.contains(k), !missing.contains(k) else { return }
        inFlight.insert(k)
        enqueue(Wanted(name: name, version: version, key: k))
    }

    private func enqueue(_ w: Wanted) {
        waiting.append(w)
        guard !flushPlanned else { return }
        flushPlanned = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            let batch = self.waiting
            self.waiting = []
            self.flushPlanned = false
            self.queue.async { self.fetch(batch) }
        }
    }

    private func file(_ name: String, _ suffix: String) -> URL? {
        cacheDir?.appendingPathComponent(name.replacingOccurrences(of: "/", with: "_") + suffix)
    }

    private func file(_ w: Wanted) -> URL? {
        file(w.lookup.replacingOccurrences(of: "|", with: "."), (w.version == .normal ? "" : "." + w.version.rawValue) + ".jpg")
    }

    private func fetch(_ batch: [Wanted]) {
        if let cacheDir { try? FileManager.default.createDirectory(at: cacheDir, withIntermediateDirectories: true) }
        // 1. what is on disk already
        var todo: [Wanted] = []
        for w in batch {
            if let f = file(w), let img = NSImage(contentsOf: f) { finish(w.key, img) } else { todo.append(w) }
        }
        guard !todo.isEmpty else { return }
        // 2. where the pictures are: one request for up to 75 names
        var unknown: [String] = []
        var printings: [String: Wanted] = [:]
        for w in todo where w.edition != nil && addresses[w.lookup] == nil { printings[w.lookup] = w }
        for name in Set(todo.map(\.lookup)) where addresses[name] == nil {
            if let f = file(name.replacingOccurrences(of: "|", with: "."), ".urls.json"), let data = try? Data(contentsOf: f),
               let known = try? JSONDecoder().decode([String: String].self, from: data) {
                addresses[name] = known
            } else if printings[name] == nil {
                unknown.append(name)
            }
        }
        // printings: by set and collector number, up to 75 a request; one Scryfall does not know goes by its name
        let wantedPrintings = printings.values.filter { addresses[$0.lookup] == nil }
        for start in stride(from: 0, to: wantedPrintings.count, by: 75) {
            let batch = Array(wantedPrintings[start..<min(start + 75, wantedPrintings.count)])
            let body = try? JSONSerialization.data(withJSONObject: ["identifiers": batch.map {
                ["set": ($0.edition ?? "").lowercased(), "collector_number": $0.number ?? ""] }])
            let reply = api(URL(string: "https://api.scryfall.com/cards/collection")!, body: body)
            let cards = reply?["data"] as? [[String: Any]] ?? []
            for w in batch {
                let match = cards.first {
                    ($0["set"] as? String)?.caseInsensitiveCompare(w.edition ?? "") == .orderedSame && ($0["collector_number"] as? String) == w.number
                }
                if let found = match.flatMap({ Self.pictures(of: $0, named: w.name) }) {
                    addresses[w.lookup] = found
                    if let f = file(w.lookup.replacingOccurrences(of: "|", with: "."), ".urls.json"), let data = try? JSONEncoder().encode(found) { try? data.write(to: f) }
                } else if let known = addresses[w.name] {
                    addresses[w.lookup] = known
                } else if !unknown.contains(w.name) {
                    unknown.append(w.name)
                }
            }
        }
        for start in stride(from: 0, to: unknown.count, by: 75) {
            let names = Array(unknown[start..<min(start + 75, unknown.count)])
            let body = try? JSONSerialization.data(withJSONObject: ["identifiers": names.map { ["name": $0] }])
            let reply = api(URL(string: "https://api.scryfall.com/cards/collection")!, body: body)
            let cards = reply?["data"] as? [[String: Any]] ?? []
            for name in names {
                // a split card's full name is not found this way; ask for it alone
                var found = cards.lazy.compactMap { Self.pictures(of: $0, named: name) }.first
                if found == nil, reply != nil {
                    var comps = URLComponents(string: "https://api.scryfall.com/cards/named")!
                    comps.queryItems = [URLQueryItem(name: "exact", value: name)]
                    found = api(comps.url!, body: nil).flatMap { Self.pictures(of: $0, named: nil) }
                }
                addresses[name] = found ?? [:]
                if let found, let f = file(name, ".urls.json"), let data = try? JSONEncoder().encode(found) { try? data.write(to: f) }
            }
        }
        // a printing Scryfall did not find takes the picture its name has
        for w in todo where w.edition != nil && addresses[w.lookup] == nil { addresses[w.lookup] = addresses[w.name] }
        // 3. the pictures themselves, from Scryfall's image servers, a few at a time
        let known = addresses
        DispatchQueue.concurrentPerform(iterations: todo.count) { i in
            let w = todo[i]
            guard let address = known[w.lookup]?[w.version.rawValue], let url = URL(string: address),
                  let data = self.get(url, accept: "image/*", body: nil), let img = NSImage(data: data) else {
                self.finish(w.key, nil)
                return
            }
            if let f = self.file(w) { try? data.write(to: f) }
            self.finish(w.key, img)
        }
    }

    /// The pictures of a card as Scryfall describes it. With a name, the card must have that name or a face with it;
    /// a face's own pictures are used, so a transformed permanent shows its back.
    private static func pictures(of card: [String: Any], named name: String?) -> [String: String]? {
        let faces = card["card_faces"] as? [[String: Any]] ?? []
        func same(_ a: Any?) -> Bool { name == nil || (a as? String)?.caseInsensitiveCompare(name!) == .orderedSame }
        let face = name == nil ? nil : faces.first { same($0["name"]) }
        guard same(card["name"]) || face != nil else { return nil }
        return (face?["image_uris"] ?? card["image_uris"] ?? faces.first?["image_uris"]) as? [String: String]
    }

    /// One call to Scryfall's API, no more than two a second.
    private func api(_ url: URL, body: Data?) -> [String: Any]? {
        let wait = 0.5 - Date().timeIntervalSince(lastRequest)
        if wait > 0 { Thread.sleep(forTimeInterval: wait) }
        lastRequest = Date()
        guard let data = get(url, accept: "application/json", body: body) else { return nil }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }

    private func get(_ url: URL, accept: String, body: Data?) -> Data? {
        var req = URLRequest(url: url)
        req.setValue("Demonstrate/0.1", forHTTPHeaderField: "User-Agent")
        req.setValue(accept, forHTTPHeaderField: "Accept")
        if let body {
            req.httpMethod = "POST"
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let sem = DispatchSemaphore(value: 0)
        var result: Data?
        URLSession.shared.dataTask(with: req) { data, response, _ in
            if let data, (response as? HTTPURLResponse)?.statusCode == 200 { result = data }
            sem.signal()
        }.resume()
        sem.wait()
        return result
    }

    private func finish(_ k: String, _ img: NSImage?) {
        DispatchQueue.main.async {
            self.inFlight.remove(k)
            if let img { self.images[k] = img } else { self.missing.insert(k) }
        }
    }
}

/// Settings (⌘,): how cards are drawn, and whether pictures are fetched at all.
struct SettingsView: View {
    @ObservedObject private var tiles = TileSettings.shared
    @AppStorage("showCardImages") private var showImages = true
    @AppStorage("showKeywordIcons") private var showIcons = true
    @AppStorage("hoverPreview") private var hoverPreview = true
    @AppStorage("pilePermanents") private var pilePermanents = true
    @ObservedObject private var mats = PlaymatSettings.shared
    @ObservedObject private var emotes = Emotes.shared
    @ObservedObject private var anim = Animations.shared

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("settingsGroups", 20)) {
            GroupCard(title: "Cards") {
                SettingRow(title: "Card style", help: tiles.style.summary, stacked: true) {
                    Segmented(selection: Binding(get: { tiles.style }, set: { tiles.choose($0) }),
                              options: TileStyle.allCases.map { ($0, $0.label) }, fill: true)
                }
                RowDivider()
                SettingRow(title: "Card pictures from Scryfall", help: "Off: cards are drawn without pictures, on the table and in the side pane.") {
                    Toggle("Card pictures from Scryfall", isOn: $showImages).toggleStyle(SwitchToggleStyle())
                }
                RowDivider()
                SettingRow(title: "Show a card when the pointer rests on it",
                           help: "The whole card beside the one under the pointer, after a moment; at once in your hand, or with Shift held. Off: click a card to read it in the side pane.") {
                    Toggle("Show a card when the pointer rests on it", isOn: $hoverPreview).toggleStyle(SwitchToggleStyle())
                }
                RowDivider()
                SettingRow(title: "Keyword icons on permanents",
                           help: "Flying, trample, deathtouch, protection and the rest as small icons on the table; hover one for its name. The side pane lists them in words.") {
                    Toggle("Keyword icons on permanents", isOn: $showIcons).toggleStyle(SwitchToggleStyle())
                }
            }
            GroupCard(title: "Table") {
                SettingRow(title: "Pile up identical permanents",
                           help: "Twelve Forests or thirty of the same token are one pile with a count. A click uses the top one. Off: every permanent has a tile of its own.") {
                    Toggle("Pile up identical permanents", isOn: $pilePermanents).toggleStyle(SwitchToggleStyle())
                }
                RowDivider()
                SettingRow(title: "Playmat", help: "The picture under your side of the table, and under the opponents'.", stacked: true) { PlaymatPicker() }
                RowDivider()
                SettingRow(title: "Playmat strength", help: "How much of the mats shows through under the cards.") {
                    Segmented(selection: $mats.strength, options: PlaymatSettings.Strength.allCases.map { ($0, $0.label) })
                }
            }
            GroupCard(title: "Motion") {
                SettingRow(title: "Animations", help: "Life gained and lost, poison counters, a Saga's next chapter, a card turning over, two cards melding.") {
                    Toggle("Animations", isOn: $anim.enabled).toggleStyle(SwitchToggleStyle())
                }
                RowDivider()
                SettingRow(title: "Opponents' emotes", help: "The opponents react to big moments with an emoji now and then, and may answer yours.") {
                    Segmented(selection: $emotes.chat, options: Emotes.Chat.allCases.filter { $0 != .always }.map { ($0, $0.label) })
                }
            }
        }
    }
}

/// The big readable version of the card last clicked.
struct CardInspector: View {
    let card: Card?
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("inspector.rows", 8)) {
            if let card {
                if showImages, let scan = images.image(for: card) {
                    // a plane or phenomenon is printed on its side
                    let img = card.type.hasPrefix("Plane") || card.type.hasPrefix("Phenomenon") ? PlanarDieImages.landscape(scan, key: card.name) : scan
                    Image(nsImage: img)
                        .resizable()
                        .aspectRatio(contentMode: .fit)
                        .clipShape(RoundedRectangle(cornerRadius: Metric.radius("inspector.picture", 10)))
                        .frame(maxWidth: .infinity)
                }
                HStack(alignment: .firstTextBaseline) {
                    Text(card.name).font(.system(size: Metric.font("inspector.name", 15), weight: .semibold)).foregroundStyle(Theme.ink)
                    Spacer()
                    ManaCostView(symbols: card.costSymbols, size: Metric.size("mana.inspector", 14))
                }
                Text(card.type).font(.system(size: Metric.font("inspector.type", 12))).foregroundStyle(Theme.dim)
                ScrollView {
                    VStack(alignment: .leading, spacing: Metric.space("inspector.text", 6)) {
                        // in the scrolling part: a fixed row here would take its height from the picture
                        if let icons = card.icons, !icons.isEmpty {
                            KeywordIconLegend(icons: icons)
                        }
                        Text(card.plainText)
                            .font(.system(size: Metric.font("inspector.text", 12)))
                            .foregroundStyle(Theme.ink)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .textSelection(.enabled)
                    }
                }
                .frame(maxHeight: showImages && images.image(for: card) != nil
                       ? Metric.size("inspector.textWithPicture", 90) : Metric.size("inspector.textAlone", 220))
                if let p = card.power, let t = card.toughness {
                    Text("\(p)/\(t)").font(.system(size: Metric.font("inspector.strength", 13), weight: .bold, design: .rounded)).foregroundStyle(Theme.ink)
                }
            } else {
                EmptyState(symbol: "rectangle.portrait.on.rectangle.portrait", text: "Click a card to read it")
                    .frame(maxWidth: .infinity, minHeight: Metric.size("inspector.emptyHeight", 80))
            }
        }
        .onChange(of: card) { _, new in
            if showImages, let new { images.load(new) }
        }
    }
}

/// The whole card, as CardPreview shows it for the card under the pointer: the scan, or the card in words when there
/// is no picture.
struct HandPreview: View {
    static var width: CGFloat { Metric.size("handPreview.width", 250) }
    /// Room kept for it: a scan's height at that width (63:88). The text version is drawn bottom-aligned in it.
    static var height: CGFloat { (width * 88 / 63).rounded() }

    let card: Card
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        Group {
            if showImages, !card.faceDown, let img = images.image(for: card) {
                Image(nsImage: img)
                    .resizable()
                    .aspectRatio(63.0 / 88.0, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: Metric.radius("handPreview", 12)))
            } else {
                CardInspector(card: card)
                    .padding(Metric.space("handPreview", 10))
                    .background(RoundedRectangle(cornerRadius: Metric.radius("handPreview", 12)).fill(Theme.panel))
                    .overlay(RoundedRectangle(cornerRadius: Metric.radius("handPreview", 12))
                        .strokeBorder(Theme.panelEdge, lineWidth: Metric.border("panelEdge", 1)))
            }
        }
        .shadow(color: Theme.shade(.strong), radius: Metric.size("handPreview.shadow", 12), y: Metric.size("handPreview.shadowY", 4))
        .frame(width: Self.width, height: Self.height, alignment: .bottom)
        .task(id: "\(card.name)|\(showImages)") { if showImages { images.load(card) } }
    }
}
