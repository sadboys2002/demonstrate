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

    var mePlayer: PlayerState? { players.first { $0.id == me } }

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
        phase == "COMBAT_DECLARE_ATTACKERS" && activePlayer == me && !prompt.chosenPlayers.isEmpty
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
    var won: Bool?
    /// The card that won the game for this player, when it was not simply being the last one left.
    var winSource: String?
    /// The cards that keep this player in the game, or keep them from winning it (see StateWriter.shields).
    var shields: [Shield]?
}

/// One card's hold on how a player's game can end.
struct Shield: Decodable, Hashable {
    /// cantLose, zeroLife (no loss for 0 or less life), rescue (replaces the loss, once), lifeFloor (damage stops at 1 life), cantWin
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
            return "\(who) lost the game to \(player.lossSource ?? "a card's effect")."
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

    var isLand: Bool { land ?? false }
    var isCreature: Bool { creature ?? false }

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
}

struct Envelope: Decodable {
    var t: String
}

struct ReadyMessage: Decodable {
    var decks: [String]
    var ours: [OurDeck]?
}

/// A deck from the project's decks/ folder. The engine reads it by its path and tags its cards (see Classifier in the bridge).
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

struct NoticeMessage: Decodable {
    var kind: String?
    var title: String?
    var message: String?
}
