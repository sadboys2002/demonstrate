import SwiftUI

/// Permanents that are the same in every way that shows sit as one pile with a count: twelve Forests, thirty Saproling
/// tokens. A click uses the top one, which then differs (tapped, chosen, attacking) and leaves the pile for a pile of
/// its own kind. Settings can turn it off.
enum Piles {
    static var enabled: Bool { Prefs.store.object(forKey: "pilePermanents") as? Bool ?? true }

    /// The cards of one row as piles, each pile where its first card stood. Pure, for the checks.
    /// Two cards share a pile when everything the state says about them is equal but their ids, neither has anything
    /// attached, the prompt lights both the same way, and in combat they attack the same thing or block the same creatures.
    static func group(_ row: [Card], attached: [Int: [Card]], state: GameState?) -> [[Card]] {
        var piles: [[Card]] = []
        var keys: [(card: Card, mark: String)] = []
        for card in row {
            guard attached[card.id]?.isEmpty ?? true else {
                piles.append([card])
                keys.append((card, "alone \(card.id)"))
                continue
            }
            var same = card
            same.id = 0
            if !card.isCreature { same.sick = false }   // only a creature shows it
            let mark = Self.mark(card, state)
            if let at = keys.firstIndex(where: { $0.mark == mark && $0.card == same }) {
                piles[at].append(card)
            } else {
                piles.append([card])
                keys.append((same, mark))
            }
        }
        return piles
    }

    /// What the card's own fields do not say: how the prompt lights it, and its place in combat.
    private static func mark(_ card: Card, _ state: GameState?) -> String {
        guard let state else { return "" }
        let p = state.prompt
        var m = p.chosen.contains(card.id) ? "c" : p.selectableCards.contains(card.id) ? "s" : p.actionableCards.contains(card.id) ? "a" : "-"
        if card.attacking, let entry = state.combat.first(where: { $0.attacker == card.id }) {
            // an attacker somebody blocks is alone: its blockers are told by its id
            m += entry.blockers.isEmpty ? " at \(entry.defenderPlayer ?? -1)/\(entry.defenderCard ?? -1)" : " blocked \(card.id)"
        }
        if card.blocking {
            m += " blocks " + state.combat.filter { $0.blockers.contains(card.id) }.map { String($0.attacker) }.joined(separator: ",")
        }
        if state.attackAim?.id == card.id || !state.attackers(of: card).isEmpty { m += " aimed \(card.id)" }
        return m
    }
}

/// A pile on the table: the top card, the edges of the ones under it, and how many there are.
struct PileView: View {
    @ObservedObject private var tiles = TileSettings.shared
    let cards: [Card]

    var body: some View {
        let under = min(cards.count - 1, 2)
        let step = Metric.size("pile.step", 3)
        ZStack(alignment: .topLeading) {
            ForEach((0..<under).reversed(), id: \.self) { i in
                RoundedRectangle(cornerRadius: tiles.style.corner)
                    .fill(Theme.panel)
                    .overlay(RoundedRectangle(cornerRadius: tiles.style.corner).strokeBorder(Theme.wash(.medium), lineWidth: Metric.border("tile.plain", 1)))
                    .frame(width: tiles.style.size(large: false).width, height: tiles.style.size(large: false).height)
                    .offset(x: CGFloat(i + 1) * step, y: CGFloat(i + 1) * step)
            }
            CardTile(card: cards[0])
                .background(RoundedRectangle(cornerRadius: tiles.style.corner).fill(Theme.panel))
                .overlay(alignment: .bottomLeading) {
                    Text("×\(cards.count)")
                        .font(.system(size: Metric.font("pile.count", 11), weight: .heavy, design: .rounded)).monospacedDigit()
                        .foregroundStyle(Theme.onAccent)
                        .padding(.horizontal, Metric.space("pile.countX", 5)).padding(.vertical, Metric.space("pile.countY", 1))
                        .background(Capsule().fill(Theme.accent))
                        .overlay(Capsule().strokeBorder(Theme.shade(.strong), lineWidth: Metric.border("panelEdge", 1)))
                        .padding(Metric.space("pile.countInset", 3))
                        .allowsHitTesting(false)
                }
        }
        .padding(.trailing, CGFloat(under) * step)
        .padding(.bottom, CGFloat(under) * step)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(Text("\(cards.count) × \(cards[0].name)\(cards[0].tapped ? ", tapped" : "")"))
    }
}
