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
}

struct GameOverMessage: Decodable {
    var winner: String?
}

struct NoticeMessage: Decodable {
    var kind: String?
    var title: String?
    var message: String?
}
