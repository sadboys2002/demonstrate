import Foundation

/// The decks of the seats left on "Random precon". Hard opponents draw from the strongest precons: in the lab's games the
/// deck decided more than any setting of the AI did (docs/difficulty-plan.md, step 6.3). Your own seat always draws from all.
enum RandomDecks {
    /// A nil seat is random; the others are kept. No random seat repeats a deck already at the table while others are left.
    static func fill(human: String?, ai: [String?], precons: [String], strong: [String], hard: Bool) -> (human: String, ai: [String]) {
        var taken = Set(([human] + ai).compactMap { $0 })
        func draw(_ pool: [String]) -> String? {
            guard let deck = pool.filter({ !taken.contains($0) }).randomElement() else { return nil }
            taken.insert(deck)
            return deck
        }
        func anyPrecon() -> String { draw(precons) ?? precons.randomElement() ?? "" }
        let mine = human ?? anyPrecon()
        return (mine, ai.map { $0 ?? (hard ? draw(strong) : nil) ?? anyPrecon() })
    }
}
