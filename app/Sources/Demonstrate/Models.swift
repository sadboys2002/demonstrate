import Foundation

// Mirrors the JSON the bridge writes (bridge/src/demonstrate/bridge/StateWriter.java, BridgeGui.java).

struct GameState: Decodable {
    var turn: Int
    var phase: String?
    var activePlayer: Int?
    var me: Int?
    var gameOver: Bool
    var players: [PlayerState]
    var stack: [StackItem]
    var combat: [CombatEntry]
    var log: [LogEntry]
    var prompt: Prompt
    /// Only in a game of Planechase.
    var planechase: PlanechaseState?

    var mePlayer: PlayerState? { players.first { $0.id == me } }

    /// The planes and phenomena face up (normally one).
    var planes: [Card] { (planechase?.planes ?? []).compactMap { card($0) } }

    /// A player's command zone as the table shows it: in Planechase the plane is shown on its own (it sits with
    /// whoever's turn it is) and the planar die is a button.
    func commandShown(_ p: PlayerState) -> [Card] {
        guard let pc = planechase else { return p.command }
        return p.command.filter { !pc.planes.contains($0.id) && $0.name != "Planar Dice" }
    }

    /// Any card the snapshot knows about, by id.
    func card(_ id: Int?) -> Card? {
        guard let id else { return nil }
        for p in players {
            for zone in [p.battlefield, p.command, p.hand, p.graveyard, p.exile] {
                if let c = zone.first(where: { $0.id == id }) { return c }
            }
        }
        return nil
    }

    /// What an attacker is attacking, as text.
    func defenderName(_ entry: CombatEntry) -> String {
        if let p = player(entry.defenderPlayer) { return p.id == me ? "you" : p.name }
        return card(entry.defenderCard)?.name ?? "?"
    }

    /// True while the local player is choosing attackers.
    var declaringAttackers: Bool {
        guard phase == "COMBAT_DECLARE_ATTACKERS", activePlayer == me else { return false }
        // aimed at a player, or at a planeswalker: then the prompt's chosen thing is a card and no player is
        return !prompt.chosenPlayers.isEmpty || attackAim != nil
    }

    /// The opponent's planeswalker my next declared attacker will go at, if I aimed at one.
    var attackAim: Card? {
        guard phase == "COMBAT_DECLARE_ATTACKERS", activePlayer == me, prompt.chosenPlayers.isEmpty, prompt.message.contains("to attack") else { return nil }
        return prompt.chosen.lazy.compactMap { card($0) }.first { $0.controller != me && $0.isWalker }
    }

    /// Opponents' planeswalkers, which can be attacked in place of their controller.
    var attackableWalkers: [Card] {
        opponents.filter { !$0.lost }.flatMap { $0.battlefield.filter(\.isWalker) }
    }

    /// The creatures attacking this permanent (a planeswalker).
    func attackers(of card: Card) -> [Card] {
        combat.filter { $0.defenderCard == card.id }.compactMap { self.card($0.attacker) }
    }

    /// Their combined power, leaving out the blocked ones.
    func unblockedDamage(to card: Card) -> Int {
        combat.filter { $0.defenderCard == card.id && $0.blockers.isEmpty }.compactMap { self.card($0.attacker)?.power }.reduce(0) { $0 + max(0, $1) }
    }

    /// True while the local player is choosing blockers.
    var declaringBlockers: Bool {
        phase == "COMBAT_DECLARE_BLOCKERS" && activePlayer != me && prompt.okEnabled
            && combat.contains { $0.defenderPlayer == me || card($0.defenderCard)?.controller == me }
    }
    var opponents: [PlayerState] { players.filter { $0.id != me } }
    func player(_ id: Int?) -> PlayerState? { players.first { $0.id == id } }
}

struct PlayerState: Decodable, Identifiable {
    var id: Int
    var name: String
    var ai: Bool
    var life: Int
    var lost: Bool
    var hasPriority: Bool
    var counters: [String: Int]
    var mana: [String: Int]
    var handCount: Int
    var libraryCount: Int
    var hand: [Card]
    var battlefield: [Card]
    var graveyard: [Card]
    var exile: [Card]
    var command: [Card]
    var commanders: [CommanderInfo]
    var commanderDamage: [String: Int]
    /// Why this player is out, from Forge: life, poison, commanderDamage, decking, conceded, effect, opponentWon, draw.
    var lossReason: String?
    /// The card behind an "effect" or "opponentWon" loss.
    var lossSource: String?
    /// Whose card that was (a player id), when the engine knows.
    var lossSourceController: Int?
    var won: Bool?
    /// The card that won the game for this player, when it was not simply being the last one left.
    var winSource: String?
    /// The cards that keep this player in the game, or keep them from winning it (see StateWriter.shields).
    var shields: [Shield]?
    /// What keeps this player's unspent mana from emptying at the end of a step (see StateWriter.manaStays).
    var manaStays: [ManaStay]?
}

/// One reason a player's unspent mana does not simply empty when a step ends.
struct ManaStay: Decodable, Hashable {
    /// keep (a card says this mana is not lost), convert (mana that would be lost becomes colorless instead),
    /// turn (`count` mana now in the pool stays until end of turn)
    var kind: String
    /// Letters of W U B R G C: the types kept, the type converted to, or the types of the mana that stays this turn.
    var types: String
    /// The card to name; empty for "turn".
    var source: String
    var count: Int?
}

extension PlayerState {
    static let manaTypes = ["W", "U", "B", "R", "G", "C"]
    static let manaWords = ["W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless"]

    /// The mana pool in W U B R G C order, without the empty types.
    var floating: [(type: String, count: Int)] {
        Self.manaTypes.compactMap { t in (mana[t] ?? 0) > 0 ? (t, mana[t]!) : nil }
    }
    var floatingTotal: Int { mana.values.reduce(0, +) }

    private var stays: [ManaStay] { manaStays ?? [] }
    /// Types a card keeps as they are.
    private var keptTypes: Set<String> { Set(stays.filter { $0.kind == "keep" }.flatMap { $0.types.map(String.init) }) }
    private var converts: Bool { stays.contains { $0.kind == "convert" } }
    private var untilEndOfTurn: Int { stays.first { $0.kind == "turn" }?.count ?? 0 }
    private func cards(_ kind: String) -> String {
        var names: [String] = []
        for s in stays where s.kind == kind && !s.source.isEmpty && !names.contains(s.source) { names.append(s.source) }
        return names.joined(separator: ", ")
    }
    private func words(_ types: Set<String>) -> String {
        Self.manaTypes.filter(types.contains).compactMap { Self.manaWords[$0] }.joined(separator: " and ")
    }

    /// A card keeps or converts this player's unspent mana, whether or not there is any right now.
    var manaOutlasts: Bool { !keptTypes.isEmpty || converts }

    /// What the end of the current step does to the mana now in the pool, in a few words, with the card behind it:
    /// "stays · Upwelling", "becomes colorless · Kruphix, God of Horizons", "green stays · Omnath, Locus of Mana",
    /// "3 stay this turn". Nil when it all simply empties.
    var manaFate: String? {
        let present = Set(floating.map(\.type))
        guard !present.isEmpty else { return nil }
        let lost = present.subtracting(keptTypes)
        let kept = present.intersection(keptTypes)
        if lost.isEmpty { return "stays · " + cards("keep") }
        if converts {
            // colorless that "becomes colorless" just stays
            if lost == ["C"] { return "stays · " + (kept.isEmpty ? cards("convert") : "\(cards("keep")), \(cards("convert"))") }
            if kept.isEmpty { return "becomes colorless · " + cards("convert") }
            return "\(words(kept)) stays, the rest becomes colorless"   // two cards: their names are in the tooltip
        }
        var parts: [String] = []
        if !kept.isEmpty { parts.append("only \(words(kept)) stays · " + cards("keep")) }
        if untilEndOfTurn > 0 {
            parts.append(untilEndOfTurn >= floatingTotal ? "stays this turn" : "\(untilEndOfTurn) of it stay\(untilEndOfTurn == 1 ? "s" : "") this turn")
        }
        return parts.isEmpty ? nil : parts.joined(separator: "; ")
    }

    /// The standing rule, for a player with an empty pool: "Mana stays · Upwelling".
    var manaRule: String? {
        guard manaOutlasts else { return nil }
        let all = keptTypes.count == Self.manaTypes.count
        if all { return "Mana stays · " + cards("keep") }
        if converts {
            return keptTypes.isEmpty ? "Unspent mana becomes colorless · " + cards("convert")
                : "\(words(keptTypes).capitalized) mana stays, other mana becomes colorless · \(cards("keep")), \(cards("convert"))"
        }
        return "\(words(keptTypes).capitalized) mana stays · " + cards("keep")
    }

    /// The tooltip: what is floating and what happens to it.
    func manaSentence(you: Bool) -> String {
        let who = you ? "You have" : "\(name) has"
        let whose = you ? "Your" : "\(name)'s"
        let pool = floating.map { "\($0.count) \(Self.manaWords[$0.type] ?? $0.type)" }.joined(separator: ", ")
        var lines: [String] = []
        if !floating.isEmpty { lines.append("\(who) \(pool) mana floating (unspent).") }
        let all = keptTypes.count == Self.manaTypes.count
        if all {
            lines.append("\(whose) unspent mana is not lost as steps and turns end (\(cards("keep"))).")
        } else {
            if !keptTypes.isEmpty { lines.append("\(whose) unspent \(words(keptTypes)) mana is not lost as steps and turns end (\(cards("keep"))).") }
            if converts { lines.append("\(keptTypes.isEmpty ? "Unspent" : "Other unspent") mana becomes colorless at the end of each step instead of being lost (\(cards("convert"))).") }
            else if !floating.isEmpty && untilEndOfTurn < floatingTotal {
                lines.append(keptTypes.isEmpty && untilEndOfTurn == 0 ? "It empties when this step ends." : "The rest empties when this step ends.")
            }
        }
        if untilEndOfTurn > 0 { lines.append("\(untilEndOfTurn) of it stay\(untilEndOfTurn == 1 ? "s" : "") until end of turn.") }
        return lines.joined(separator: "\n")
    }
}

/// One card's hold on how a player's game can end.
struct Shield: Decodable, Hashable {
    /// cantLose, zeroLife (no loss for 0 or less life), rescue (replaces the loss, once), lifeFloor (damage stops at 1 life), cantWin,
    /// drawWins (library empty: the next draw wins the game)
    var kind: String
    /// The card to name.
    var source: String
    /// Whose card it is.
    var controller: Int?

    var keepsIn: Bool { kind != "cantWin" }
}

/// Commander damage one player has taken from one commander.
struct CommanderDamage: Identifiable {
    /// The dealing commander's card id: two decks may have the same commander, so the name will not do.
    var id: Int
    var name: String
    /// Whose commander it is; nil if nobody at the table lists it any more.
    var owner: String?
    /// It is the local player's own commander.
    var mine = false
    var amount: Int

    static let lethal = 21
    /// From here on the count is drawn as a warning.
    static let warnAt = 15
    var close: Bool { amount >= Self.warnAt }
    var source: String { mine ? "\(name) (your commander)" : owner.map { "\(name) (\($0)'s commander)" } ?? name }
}

extension GameState {
    /// Commander damage `player` has taken, one entry per commander, the largest first.
    func commanderDamage(to player: PlayerState) -> [CommanderDamage] {
        player.commanderDamage.compactMap { key, amount -> CommanderDamage? in
            guard let id = Int(key) else { return nil }
            let owner = players.first { $0.commanders.contains { $0.id == id } }
            let name = owner?.commanders.first { $0.id == id }?.name ?? "a commander"
            return CommanderDamage(id: id, name: name, owner: owner?.name, mine: owner != nil && owner?.id == me, amount: amount)
        }
        .sorted { ($0.amount, $1.id) > ($1.amount, $0.id) }
    }

    /// What would have put `player` out by now, were a card not keeping them in: nil while nothing would.
    func wouldBeOut(_ player: PlayerState) -> String? {
        if player.lost { return nil }
        if player.life <= 0 { return "\(player.life) life" }
        if (player.counters["Poison"] ?? 0) >= 10 { return "\(player.counters["Poison"] ?? 10) poison counters" }
        if let d = commanderDamage(to: player).first(where: { $0.amount >= CommanderDamage.lethal }) { return "\(d.amount) commander damage" }
        return nil
    }

    /// "Platinum Angel" or "Abyssal Persecutor (Anya's)": a shield's card, with its controller when it is someone else's.
    func shieldSource(_ shield: Shield, for player: PlayerState) -> String {
        guard let c = shield.controller, c != player.id, let owner = self.player(c) else { return shield.source }
        return "\(shield.source) (\(owner.id == me ? "yours" : owner.name + "'s"))"
    }

    /// A sentence for a shield's tooltip.
    func shieldSentence(_ shield: Shield, for player: PlayerState) -> String {
        let you = player.id == me
        let who = you ? "You" : player.name
        let card = shieldSource(shield, for: player)
        switch shield.kind {
        case "cantLose":
            let now = wouldBeOut(player).map { " \(you ? "You are" : "They are") at \($0) and still in: if \(shield.source) leaves, \(you ? "you are" : "they are") out at once." } ?? ""
            return "\(who) can't lose the game while \(card) is around." + now
        case "zeroLife":
            let now = player.life <= 0 ? " If \(shield.source) leaves, \(you ? "you are" : "they are") out at once." : ""
            return "\(who) \(you ? "don't" : "doesn't") lose the game for having 0 or less life (\(card)). Poison, commander damage and an empty library still count." + now
        case "rescue":
            return "The next time \(you ? "you" : player.name) would lose the game, \(card) replaces the loss. It works once."
        case "lifeFloor":
            return "Damage can't take \(you ? "you" : player.name) below 1 life (\(card)). Loss of life that is not damage still can."
        case "cantWin":
            return "\(who) can't win the game while \(card) is around."
        default:
            return card
        }
    }

    /// A few words for next to "OUT", e.g. "commander damage".
    func lossLabel(_ player: PlayerState) -> String? {
        switch player.lossReason {
        case "life": return "life"
        case "poison": return "poison"
        case "commanderDamage": return "commander damage"
        case "decking": return "empty library"
        case "conceded": return "conceded"
        case "effect": return player.lossSource ?? "a card's effect"
        case "opponentWon": return player.lossSource.map { "\($0) won" } ?? "an opponent won"
        case "draw": return "draw"
        default: return nil
        }
    }

    /// A whole sentence about why `player` is out ("You ..." for the local player), or nil while they are still in.
    func lossSentence(_ player: PlayerState) -> String? {
        let you = player.id == me
        let who = you ? "You" : player.name
        switch player.lossReason {
        case "life":
            return "\(who) ran out of life."
        case "poison":
            return "\(who) got ten poison counters."
        case "commanderDamage":
            let from = commanderDamage(to: player).first { $0.amount >= CommanderDamage.lethal }
            return "\(who) took \(from?.amount ?? CommanderDamage.lethal) combat damage from \(from?.source ?? "one commander")."
        case "decking":
            return "\(who) had to draw from an empty library."
        case "conceded":
            return "\(who) conceded."
        case "effect":
            return "\(who) lost the game to \(lossSourceOwned(player) ?? "a card's effect")."
        case "opponentWon":
            let winner = players.first { $0.won == true && $0.id != player.id }
            let name = winner.map { $0.id == me ? "you" : $0.name } ?? "an opponent"
            return "\(who) lost because \(player.lossSource ?? "a card") won the game for \(name)."
        case "draw":
            return "The game was a draw: a loop nobody could stop or choose to end."
        default:
            return player.lost ? "\(who) \(you ? "are" : "is") out of the game." : nil
        }
    }

    /// The card a player lost to with whose it was: "Estrid's Door to Nothingness", "your Door to Nothingness",
    /// "their own Lich's Mastery". The bare name when the engine could not tell.
    func lossSourceOwned(_ player: PlayerState) -> String? {
        guard let card = player.lossSource else { return nil }
        guard let owner = self.player(player.lossSourceController) else { return card }
        if owner.id == player.id { return "\(player.id == me ? "your" : "their") own \(card)" }
        return owner.id == me ? "your \(card)" : "\(owner.name)'s \(card)"
    }

    /// How the winner won, for the game-over screen.
    var winSentence: String? {
        guard let w = players.first(where: { $0.won == true }) else { return nil }
        let who = w.id == me ? "You" : w.name
        if let card = w.winSource { return "\(who) won the game with \(card)." }
        return w.id == me ? "You are the last player left." : "\(who) is the last player left."
    }
}

struct CommanderInfo: Decodable {
    var id: Int
    var name: String
    var casts: Int
}

struct Card: Decodable, Identifiable, Equatable {
    var id: Int
    var name: String
    var type: String
    var cost: String
    var text: String
    var power: Int?
    var toughness: Int?
    var loyalty: String?
    var set: String?
    var colors: String?
    var land: Bool?
    var creature: Bool?
    var faceDown: Bool
    var zone: String?
    var controller: Int?
    var owner: Int?
    var tapped: Bool
    var sick: Bool
    var token: Bool
    var commander: Bool
    var attacking: Bool
    var blocking: Bool
    var damage: Int
    var counters: [String: Int]
    var attachedTo: Int?
    /// Keyword icons of a permanent (flying, trample, protection...), as Forge's card views would draw them.
    var icons: [KeywordIcon]?

    var isLand: Bool { land ?? false }
    var isCreature: Bool { creature ?? false }
    /// A planeswalker that is not also a creature right now: it shows loyalty where a creature shows power/toughness.
    var isWalker: Bool { loyalty?.isEmpty == false && power == nil }

    /// Mana symbols of the cost, e.g. "{1}{W}{B}" -> ["1", "W", "B"]. Empty for lands.
    var costSymbols: [String] {
        guard cost.contains("{") else { return [] }
        return cost.split(separator: "}").map { $0.replacingOccurrences(of: "{", with: "").trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }

    /// Rules text with Forge's HTML markup removed.
    var plainText: String { Card.plain(text) }

    static func plain(_ s: String) -> String {
        var out = s.replacingOccurrences(of: "\r\n", with: "\n")
        out = out.replacingOccurrences(of: "<br>", with: "\n")
        out = out.replacingOccurrences(of: "<[^>]+>", with: "", options: .regularExpression)
        out = out.replacingOccurrences(of: "\n{3,}", with: "\n\n", options: .regularExpression)
        return out.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

struct StackItem: Decodable, Identifiable {
    var id: Int
    var text: String?
    var source: Int?
    var sourceName: String?
    var controller: Int?
    var ability: Bool
    var targetCards: [Int]
    var targetPlayers: [Int]
}

struct CombatEntry: Decodable {
    var attacker: Int
    var defenderPlayer: Int?
    var defenderCard: Int?
    var blockers: [Int]
}

struct LogEntry: Decodable, Identifiable {
    var type: String
    var text: String
    var id = UUID()
    private enum CodingKeys: String, CodingKey { case type, text }
}

struct Prompt: Decodable {
    var message: String
    var okLabel: String?
    var cancelLabel: String?
    var okEnabled: Bool
    var cancelEnabled: Bool
    /// Why the Auto button is off while a cost is being paid: what I have and can tap does not cover it.
    var autoWhy: String?
    /// The question is whether to use an optional trigger on top of the stack: "Always yes" can be offered.
    var optionalTrigger: Bool?
    /// How many optional abilities are being answered for me this game ("Always yes").
    var autoAnswers: Int?
    var min: Int?
    var max: Int?
    var selectableCards: [Int]
    var actionableCards: [Int]
    var selectablePlayers: [Int]
    var selectableStack: [Int]
    var chosen: [Int]
    var chosenPlayers: [Int]
    /// The card the question is about (the card being scried, the spell being paid for...).
    var card: Card?
}

struct Ask: Decodable, Identifiable {
    var id: Int
    var kind: String
    var title: String?
    var message: String?
    var min: Int?
    var max: Int?
    var items: [AskItem]?
    var preselected: [Int]?
    var options: [String]?
    var `default`: Int?
    var card: Card?
    var total: Int?
    var atLeastOne: Bool?
    var maySkip: Bool?
    var sourceCount: Int?
    var remainingMin: Int?
    var remainingMax: Int?
    var top: String?
    /// Order asks about simultaneous abilities: the engine can keep the answer for the next time the same ones trigger together.
    var canRemember: Bool?
    var initial: String?
    var numeric: Bool?
    /// Combat damage only: "ordered", "defenderLast" or "free" (see BridgeGui.assignCombatDamage).
    var rule: String?
}

struct AskItem: Decodable {
    var label: String
    var card: Card?
    var player: Int?
    var enabled: Bool?
    var movable: Bool?
    var lethal: Int?
    var maxAmount: Int?
    var cardName: String?
    var defender: Bool?
    /// A planeswalker ability's cost, apart from the words: "+1", "−3", "0".
    var loyalty: String?
    /// Why the item cannot be chosen ("Needs 7 loyalty, has 4").
    var why: String?
}

struct Envelope: Decodable {
    var t: String
}

struct ReadyMessage: Decodable {
    var decks: [String]
    /// The strongest precons by the lab's games, best first (bridge/data/strong-precons.txt).
    var strong: [String]?
    /// Precon name -> its commanders.
    var commanders: [String: [String]]?
    var ours: [OurDeck]?
    var mine: [OurDeck]?
    var myDecksDir: String?
}

struct MyDecksMessage: Decodable {
    var decks: [OurDeck]
}

/// One line of a deck check: an error (blocks saving), a warning or information, with the cards it is about.
struct DeckCheckItem: Decodable, Hashable {
    var kind: String
    var text: String
    var cards: [String]
    /// For names Forge does not know: name as written -> close names Forge does know.
    var suggestions: [String: [String]]?
}

/// The engine's reading of a decklist or a saved deck (DeckImport.report in the bridge).
struct DeckCheck: Decodable {
    struct Sections: Decodable {
        var commanders: [String]
        var main: [String]
        var companion: [String]
    }
    struct Changes: Decodable {
        var added: [String]
        var removed: [String]
        var commander: String?
    }
    var id: Int?
    /// Set for a saved deck's view.
    var path: String?
    var message: String?
    var name: String?
    var suggestedName: String?
    var commanders: [String]?
    var commanderFromList: Bool?
    /// Cards that could lead the deck -> those each can pair with (Partner, Background, Friends forever, Doctor's companion).
    var candidates: [String: [String]]?
    var cards: Int?
    var errors: [DeckCheckItem]?
    var warnings: [DeckCheckItem]?
    var info: [DeckCheckItem]?
    var list: Sections?
    var tags: [String: [String]]?
    /// The path of a saved deck by the same name, which saving replaces; what that changes.
    var exists: String?
    var changes: Changes?
}

struct DeckSaved: Decodable, Equatable {
    var ok: Bool
    var message: String?
    var path: String?
    var name: String?
    var replaced: Bool?
    var changes: DeckCheck.Changes?

    static func == (a: DeckSaved, b: DeckSaved) -> Bool { a.ok == b.ok && a.path == b.path && a.message == b.message }
}

/// A deck from the project's decks/ folder or from My decks. The engine reads it by its path and tags its cards (see Classifier in the bridge).
struct OurDeck: Decodable, Identifiable, Hashable {
    var path: String
    var name: String
    var commanders: [String]
    var cards: Int
    /// tag -> the cards that carry it, e.g. "alt-win": ["Jace, Wielder of Mysteries"]
    var tags: [String: [String]]
    var id: String { path }

    /// What the lobby's menu shows: the name, the commander, and a warning when the engine could not read all 100 cards.
    var label: String {
        var text = name
        if let c = commanders.first, !name.contains(c) { text += " — " + c }
        if cards != 100 { text += " (\(cards) cards)" }
        return text
    }
}

struct GameOverMessage: Decodable {
    var winner: String?
}

/// A game of Planechase as the engine sends it (StateWriter.planechase).
struct PlanechaseState: Decodable {
    /// Card ids of the planes and phenomena face up.
    var planes: [Int]
    /// My planar die (the effect whose action rolls it), if I am in the game.
    var die: Int?
    /// How often the die was rolled this turn: the next roll costs that much.
    var rolls: Int
    /// Cards left in each player's planar deck, by player id.
    var planarDecks: [String: Int]
}

struct NoticeMessage: Decodable {
    var kind: String?
    var title: String?
    var message: String?
}
