import AppKit
import Combine
import Foundation
import SwiftUI

// The summary of one game for the player's deck: how it went, life over the game, mana spent by turn and by kind of
// spell, the commander's casts and damage, cards that were in hand and never played, what the damage came from, and
// the biggest swings. It is shown when the game is over (or when you are out) and saved, once per game, as
// ~/Library/Application Support/Demonstrate/summaries/<date-time> <deck>.json with a readable .html beside it.
// A later report across games reads the JSON files; nothing here adds games up.
//
// The tracker follows the states as they arrive (GameJournal.record). It counts what the state shows:
//   spells       my items on the stack that are not abilities, each once, with the card as it was in my hand or
//                command zone: its type gives the kind, its cost the mana (commander tax added, X added when the
//                game log says what X was). Mana paid into abilities is not counted.
//   lands        my lands in play at the last state of each of my turns
//   hand         every card seen in my hand; "never played" is one that was never on the stack as mine and never
//                on my battlefield
//   damage       the game log's DAMAGE lines ("X deals N combat damage to P."), the source's controller read from
//                the battlefield at that moment
// A test run keeps the summary in memory only, unless DEMONSTRATE_REPORTS names a folder (see Records).

struct GameSummary: Codable, Equatable {
    struct Player: Codable, Equatable {
        var name: String
        var deck: String
        var commanders: [String]
        var me: Bool
        var won: Bool
        var finalLife: Int
        /// The turn this player was out on; nil for one still in at the end.
        var outOnTurn: Int?
        var lossReason: String
        /// How it ended for this player, as the game-over screen says it.
        var how: String
    }
    struct LifePoint: Codable, Equatable {
        var turn: Int
        /// Whose turn it was (a player's name).
        var player: String
        /// Every player's life at the end of the turn, in the order of `players`.
        var life: [Int]
    }
    struct Spell: Codable, Equatable {
        var turn: Int
        var name: String
        /// creature, planeswalker, instant, sorcery, artifact, enchantment, battle or other.
        var kind: String
        var mana: Int
        var commander: Bool
        var myTurn: Bool
    }
    struct TurnMana: Codable, Equatable {
        var turn: Int
        var myTurn: Bool
        var spent: Int
        var spells: Int
        /// My lands in play at the end of the turn (my turns only; 0 on others').
        var lands: Int
        var landPlayed: Bool
    }
    struct Kind: Codable, Equatable {
        var kind: String
        var spells: Int
        var mana: Int
    }
    struct Commander: Codable, Equatable {
        var name: String
        var casts: Int
        /// Combat damage this commander has dealt to each opponent, as the game counts commander damage.
        var damage: [Amount]
    }
    struct Amount: Codable, Equatable {
        var name: String
        var amount: Int
    }
    struct Held: Codable, Equatable {
        var name: String
        /// The turn it was first seen in my hand (0: the opening hand).
        var turn: Int
        /// Still in my hand when the game ended.
        var inHand: Bool
    }
    struct Swing: Codable, Equatable {
        var turn: Int
        var whoseTurn: String
        var player: String
        var from: Int
        var to: Int
    }

    var version = 1
    var date: Date
    var seed: Int
    /// "commander" or "draft".
    var mode: String
    var difficulty: String
    var pileOn: Int
    var planechase: Bool
    var deck: String
    /// won, lost or draw.
    var result: String
    /// The game ran to its end; false when I left a game I was out of while the others played on.
    var finished: Bool
    /// The turn the game ended on (or the turn I left on).
    var turns: Int
    var myTurns: Int
    /// One sentence: how I went out, or how I won.
    var outcome: String
    var players: [Player]
    var life: [LifePoint]
    var spells: [Spell]
    var mana: [TurnMana]
    var manaSpent: Int
    var kinds: [Kind]
    var commanders: [Commander]
    /// Commander damage I took, by commander.
    var commanderDamageTaken: [Amount]
    var cardsSeen: Int
    var cardsCast: Int
    var landsPlayed: Int
    var neverPlayed: [Held]
    /// Damage dealt to me over the game: by player, and the cards that dealt most.
    var damageTakenByPlayer: [Amount]
    var damageTakenByCard: [Amount]
    /// Damage my permanents dealt to each opponent.
    var damageDealt: [Amount]
    /// The largest changes of a player's life within one turn.
    var swings: [Swing]

    var me: Player? { players.first { $0.me } }
    var myIndex: Int? { players.firstIndex { $0.me } }
    var myLife: [Int] { myIndex.map { i in life.map { $0.life[i] } } ?? [] }
}

/// Follows the game being played and makes its summary.
final class GameSummaryTracker: ObservableObject {
    static let shared = GameSummaryTracker()

    /// The summary of the game on screen, once I am out of it or it is over.
    @Published private(set) var summary: GameSummary?
    /// Where it was saved (the JSON file), if it was.
    @Published private(set) var saved: URL?
    @Published private(set) var problem: String?

    private var game: GameJournal.Game?
    private var last: GameState?
    private var bag: Set<AnyCancellable> = []

    private var turnOwner: [Int: String] = [:]
    private var lifeAt: [Int: [Int]] = [:]
    private var landsAt: [Int: Int] = [:]
    private var landTurns: Set<Int> = []
    private var outTurn: [Int: Int] = [:]
    private var outHow: [Int: String] = [:]
    private var known: [Int: Card] = [:]
    private var handSeen: [Int: (name: String, turn: Int)] = [:]
    private var handOrder: [Int] = []
    private var castIds: Set<Int> = []
    private var playedIds: Set<Int> = []
    private var stackSeen: Set<Int> = []
    private var spells: [GameSummary.Spell] = []
    private var commanderCasts: [Int: Int] = [:]
    /// My X spells on the stack whose X the log has not said yet: the spell's place in `spells`, the number of {X} in its cost.
    private var pendingX: [(name: String, index: Int, xs: Int)] = []
    /// Who last had a card of that name on the stack or in play: a spell has left the stack by the time the log says what it dealt.
    private var ownerOf: [String: Int] = [:]
    private var takenByPlayer: [String: Int] = [:]
    private var takenByCard: [String: Int] = [:]
    private var dealt: [String: Int] = [:]
    private var wasOut = false
    private var written = false

    var folder: URL? { Records.base?.appendingPathComponent("summaries") }

    func attach(_ engine: Engine) {
        // the last state (who won, why the others are out) arrives around the same moment as "game over"
        engine.$gameOver.combineLatest(engine.$state)
            .debounce(for: .milliseconds(400), scheduler: DispatchQueue.main)
            .sink { [weak self] over, state in
                guard over, let state else { return }
                self?.finish(state, finished: true)
            }.store(in: &bag)
    }

    func begin(_ game: GameJournal.Game) {
        self.game = game
        summary = nil
        saved = nil
        problem = nil
        last = nil
        turnOwner = [:]; lifeAt = [:]; landsAt = [:]; landTurns = []; outTurn = [:]; outHow = [:]
        known = [:]; handSeen = [:]; handOrder = []; castIds = []; playedIds = []; stackSeen = []
        spells = []; commanderCasts = [:]; pendingX = []
        ownerOf = [:]; takenByPlayer = [:]; takenByCard = [:]; dealt = [:]
        wasOut = false
        written = false
    }

    // MARK: following the game

    private static let damageLine = try! NSRegularExpression(pattern: "^(.+) deals (\\d+) (?:combat|non-combat) damage to (.+?)\\.?$")
    private static let xValue = try! NSRegularExpression(pattern: "\\(X=(-?\\d+)\\)")

    /// The mana a cost asks for: "{2}{G}{G}" is 4; a hybrid symbol counts its larger half, {X} nothing.
    static func manaValue(_ cost: String) -> Int {
        cost.split(separator: "}").reduce(0) { sum, raw in
            let sym = raw.replacingOccurrences(of: "{", with: "").trimmingCharacters(in: .whitespaces).uppercased()
            if sym.isEmpty || sym == "X" { return sum }
            if let n = Int(sym) { return sum + n }
            let halves = sym.split(separator: "/").map { Int($0) ?? 1 }
            return sum + (halves.max() ?? 1)
        }
    }

    static func kind(of type: String) -> String {
        let front = type.components(separatedBy: "—").first ?? type
        for (word, kind) in [("Creature", "creature"), ("Planeswalker", "planeswalker"), ("Instant", "instant"), ("Sorcery", "sorcery"),
                             ("Battle", "battle"), ("Artifact", "artifact"), ("Enchantment", "enchantment")] where front.contains(word) {
            return kind
        }
        return "other"
    }

    func record(_ s: GameState) {
        guard game != nil, let me = s.mePlayer else { return }
        last = s
        let myTurn = s.activePlayer == s.me
        if s.turn >= 1 {
            if let active = s.player(s.activePlayer) { turnOwner[s.turn] = active.name }
            lifeAt[s.turn] = s.players.map(\.life)
            if myTurn, !me.lost { landsAt[s.turn] = me.battlefield.filter(\.isLand).count }
        } else {
            lifeAt[0] = s.players.map(\.life)
        }
        for p in s.players where p.lost && outTurn[p.id] == nil {
            outTurn[p.id] = s.turn
            outHow[p.id] = s.lossSentence(p) ?? ""
        }

        // my cards, as I last saw them; what has been in my hand; what reached my battlefield
        for c in me.battlefield where handSeen[c.id] != nil { playedIds.insert(c.id) }
        for c in me.hand where !c.token && !c.faceDown {
            if handSeen[c.id] == nil {
                handSeen[c.id] = (c.name, max(0, s.turn))
                handOrder.append(c.id)
            }
        }
        for c in me.hand + me.command + me.graveyard + me.exile + me.battlefield where !c.faceDown { known[c.id] = c }

        // my spells: each item of mine on the stack that is not an ability, once
        for item in s.stack where item.controller == s.me && !item.ability && !stackSeen.contains(item.id) {
            stackSeen.insert(item.id)
            guard let source = item.source else { continue }
            let card = known[source]
            let name = card?.name ?? item.sourceName ?? "?"
            let isCommander = me.commanders.contains { $0.id == source }
            var mana = Self.manaValue(card?.cost ?? "")
            if isCommander {
                mana += 2 * (commanderCasts[source] ?? 0)
                commanderCasts[source, default: 0] += 1
            }
            castIds.insert(source)
            spells.append(.init(turn: s.turn, name: name, kind: Self.kind(of: card?.type ?? ""), mana: mana, commander: isCommander, myTurn: myTurn))
            let xs = (card?.cost ?? "").uppercased().components(separatedBy: "{X}").count - 1
            if xs > 0 { pendingX.append((name, spells.count - 1, xs)) }
        }

        for item in s.stack {
            if let name = item.sourceName, let who = item.controller { ownerOf[name] = who }
        }
        for p in s.players {
            for c in p.battlefield { ownerOf[c.name] = p.id }
        }
        for e in s.log {
            let text = e.text
            let range = NSRange(text.startIndex..., in: text)
            switch e.type {
            case "LAND":
                if text.hasPrefix(me.name + " played ") || text.hasPrefix("You played ") { landTurns.insert(s.turn) }
            case "STACK_RESOLVE":
                // "Farmer Cotton - Creature 1 / 1 (X=3)": what X was, for my X spell of that name
                guard let i = pendingX.firstIndex(where: { text.hasPrefix($0.name + " - ") }),
                      let m = Self.xValue.firstMatch(in: text, range: range), let r = Range(m.range(at: 1), in: text),
                      let x = Int(text[r]) else { break }
                let p = pendingX.remove(at: i)
                spells[p.index].mana += max(0, x) * p.xs
            case "DAMAGE":
                guard let m = Self.damageLine.firstMatch(in: text, range: range),
                      let a = Range(m.range(at: 1), in: text), let n = Range(m.range(at: 2), in: text), let b = Range(m.range(at: 3), in: text),
                      let amount = Int(text[n]) else { break }
                let source = String(text[a]), target = String(text[b])
                let owner = s.players.first { p in p.battlefield.contains { $0.name == source } }
                    ?? ownerOf[source].flatMap { s.player($0) } ?? s.players.first { p in p.commanders.contains { $0.name == source } }
                if target == me.name || target == "You" || target == "you" {
                    takenByCard[source, default: 0] += amount
                    takenByPlayer[owner.map { $0.id == s.me ? "your own cards" : $0.name } ?? "Unknown", default: 0] += amount
                } else if owner?.id == s.me, s.players.contains(where: { $0.name == target }) {
                    dealt[target, default: 0] += amount
                }
            default:
                break
            }
        }

        // out of the game: the summary can be shown while the others play on
        if me.lost, !wasOut {
            wasOut = true
            summary = make(s, finished: false)
        }
    }

    /// Leaving a game: one I am already out of gets its summary saved, as the game's record is (Stats.swift).
    func leaving(_ state: GameState?) {
        guard let state, state.mePlayer?.lost == true else { return }
        finish(state, finished: state.gameOver)
    }

    private func finish(_ state: GameState, finished: Bool) {
        guard game != nil, !written, state.mePlayer != nil else { return }
        written = true
        let s = make(state, finished: finished)
        summary = s
        save(s)
    }

    // MARK: the summary

    private func make(_ state: GameState, finished: Bool) -> GameSummary {
        let game = self.game!
        let me = state.mePlayer!
        let everyoneDrew = !state.players.isEmpty && state.players.allSatisfy { $0.lossReason == "draw" }
        let result = me.won == true ? "won" : everyoneDrew || (!me.lost && !state.players.contains { $0.won == true }) ? "draw" : "lost"
        var aiDecks = game.decks.dropFirst().makeIterator()
        let players = state.players.map { p -> GameSummary.Player in
            let mine = p.id == state.me
            let deck = mine ? (game.decks.first?.name ?? "") : (aiDecks.next()?.name ?? "")
            return .init(name: mine ? "You" : p.name, deck: deck, commanders: p.commanders.map(\.name), me: mine, won: p.won == true,
                         finalLife: p.life, outOnTurn: p.lost ? outTurn[p.id] : nil, lossReason: p.won == true ? "" : (p.lossReason ?? ""),
                         how: p.won == true ? (state.winSentence ?? "") : (p.lost ? (outHow[p.id] ?? state.lossSentence(p) ?? "") : ""))
        }
        func shown(_ name: String) -> String { name == me.name ? "You" : name }

        let turns = lifeAt.keys.filter { $0 >= 1 }.sorted()
        let life = turns.map { GameSummary.LifePoint(turn: $0, player: shown(turnOwner[$0] ?? ""), life: lifeAt[$0] ?? []) }
        let myTurns = turns.filter { turnOwner[$0] == me.name }

        // mana: one entry per turn of mine, and per other turn on which I cast something
        var byTurn: [Int: (spent: Int, spells: Int)] = [:]
        for sp in spells {
            byTurn[sp.turn, default: (0, 0)].spent += sp.mana
            byTurn[sp.turn, default: (0, 0)].spells += 1
        }
        let manaTurns = Set(myTurns).union(byTurn.keys).sorted()
        let mana = manaTurns.map { t in
            GameSummary.TurnMana(turn: t, myTurn: turnOwner[t] == me.name, spent: byTurn[t]?.spent ?? 0, spells: byTurn[t]?.spells ?? 0,
                                 lands: landsAt[t] ?? 0, landPlayed: landTurns.contains(t))
        }
        var kinds: [String: GameSummary.Kind] = [:]
        for sp in spells {
            kinds[sp.kind, default: .init(kind: sp.kind, spells: 0, mana: 0)].spells += 1
            kinds[sp.kind]!.mana += sp.mana
        }

        let commanders = me.commanders.map { c -> GameSummary.Commander in
            let damage = state.players.filter { $0.id != state.me }.compactMap { p -> GameSummary.Amount? in
                guard let n = p.commanderDamage[String(c.id)], n > 0 else { return nil }
                return .init(name: p.name, amount: n)
            }
            return .init(name: c.name, casts: max(c.casts, commanderCasts[c.id] ?? 0), damage: damage)
        }
        // "Atraxa", or "Tana (Tymna's partner deck)" only where the commander's name does not say whose it is
        let cmdTaken = state.commanderDamage(to: me).filter { !$0.mine && $0.amount > 0 }.map { d in
            GameSummary.Amount(name: d.owner == nil || d.owner == d.name ? d.name : "\(d.name) (\(d.owner!))", amount: d.amount)
        }

        let inHand = Set(me.hand.map(\.id))
        let never = handOrder.filter { !castIds.contains($0) && !playedIds.contains($0) }.compactMap { id -> GameSummary.Held? in
            guard let h = handSeen[id] else { return nil }
            return .init(name: h.name, turn: h.turn, inHand: inHand.contains(id))
        }

        func amounts(_ d: [String: Int]) -> [GameSummary.Amount] {
            d.sorted { ($0.value, $1.key) > ($1.value, $0.key) }.map { .init(name: $0.key, amount: $0.value) }
        }

        // swings: a player's life at the end of a turn against the turn before, the eight largest of 5 or more
        var swings: [GameSummary.Swing] = []
        var before = lifeAt[0] ?? life.first?.life ?? []
        for point in life {
            for (i, now) in point.life.enumerated() where i < before.count && i < players.count && abs(now - before[i]) >= 5 {
                swings.append(.init(turn: point.turn, whoseTurn: point.player, player: players[i].name, from: before[i], to: now))
            }
            before = point.life
        }
        swings.sort { (abs($0.to - $0.from), $1.turn) > (abs($1.to - $1.from), $0.turn) }

        var outcome = ""
        if result == "won" {
            outcome = state.winSentence ?? "You won."
        } else if result == "lost" {
            outcome = (outHow[me.id] ?? state.lossSentence(me) ?? "You lost.")
        } else {
            outcome = "Nobody won."
        }

        return GameSummary(date: game.date, seed: game.seed, mode: game.mode, difficulty: game.difficulty ?? "", pileOn: game.pileOn ?? 100,
                           planechase: game.planechase, deck: game.decks.first?.name ?? "", result: result, finished: finished,
                           turns: state.turn, myTurns: myTurns.count, outcome: outcome, players: players, life: life, spells: spells,
                           mana: mana, manaSpent: spells.reduce(0) { $0 + $1.mana }, kinds: kinds.values.sorted { ($0.mana, $1.kind) > ($1.mana, $0.kind) },
                           commanders: commanders, commanderDamageTaken: cmdTaken, cardsSeen: handSeen.count, cardsCast: castIds.count,
                           landsPlayed: landTurns.count, neverPlayed: never, damageTakenByPlayer: amounts(takenByPlayer),
                           damageTakenByCard: Array(amounts(takenByCard).prefix(8)), damageDealt: amounts(dealt.reduce(into: [:]) { $0[$1.key] = $1.value }),
                           swings: Array(swings.prefix(8)))
    }

    private func save(_ s: GameSummary) {
        guard let folder else { return }
        do {
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let deck = s.deck.isEmpty ? s.mode : (s.deck as NSString).lastPathComponent
            let safe = deck.replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: ":", with: "-")
            let json = Records.free("\(Records.stamp(s.date)) \(safe)", ext: "json", in: folder)
            let e = JSONEncoder()
            e.dateEncodingStrategy = .iso8601
            e.outputFormatting = [.prettyPrinted, .sortedKeys]
            try e.encode(s).write(to: json, options: .atomic)
            try s.page().write(to: json.deletingPathExtension().appendingPathExtension("html"), atomically: true, encoding: .utf8)
            saved = json
        } catch {
            problem = "Could not save the summary: \(error.localizedDescription)"
        }
    }
}

// MARK: - words and the page

extension GameSummary {
    static func kindLabel(_ kind: String, _ n: Int) -> String {
        let one = n == 1
        switch kind {
        case "creature": return one ? "creature" : "creatures"
        case "planeswalker": return one ? "planeswalker" : "planeswalkers"
        case "instant": return one ? "instant" : "instants"
        case "sorcery": return one ? "sorcery" : "sorceries"
        case "artifact": return one ? "artifact" : "artifacts"
        case "enchantment": return one ? "enchantment" : "enchantments"
        case "battle": return one ? "battle" : "battles"
        default: return one ? "other spell" : "other spells"
        }
    }

    var headline: String {
        let at = "turn \(turns)"
        switch result {
        case "won": return "Won on \(at)"
        case "lost": return me?.outOnTurn.map { "Lost on turn \($0)" } ?? "Lost on \(at)"
        default: return "A draw on \(at)"
        }
    }

    /// "Gavi, Nest Warden out on turn 19 · Obuun won": the opponents, in the order they went out.
    var opponentsLine: String {
        let out = players.filter { !$0.me && $0.outOnTurn != nil }.sorted { ($0.outOnTurn ?? 0) < ($1.outOnTurn ?? 0) }
            .map { "\($0.name) out on turn \($0.outOnTurn ?? 0)" }
        let won = players.filter { !$0.me && $0.won }.map { "\($0.name) won" }
        let inGame = players.filter { !$0.me && !$0.won && $0.outOnTurn == nil }.map { "\($0.name) still in at \($0.finalLife)" }
        return (out + won + inGame).joined(separator: " · ")
    }

    var kindsLine: String {
        kinds.map { "\($0.spells) \(Self.kindLabel($0.kind, $0.spells)) (\($0.mana) mana)" }.joined(separator: " · ")
    }

    var commanderLines: [String] {
        commanders.map { c in
            let damage = c.damage.isEmpty ? "no commander damage dealt" : "commander damage: " + c.damage.map { "\($0.amount) to \($0.name)" }.joined(separator: ", ")
            return "\(c.name): \(c.casts == 0 ? "never cast" : c.casts == 1 ? "cast once" : "cast \(c.casts) times"), \(damage)"
        }
    }

    func swingLine(_ w: Swing) -> String {
        let change = w.to - w.from
        let who = w.player == "You" ? "you" : w.player
        let whose = w.whoseTurn == "You" ? "your turn" : w.whoseTurn.isEmpty ? "" : "\(w.whoseTurn)'s turn"
        return "Turn \(w.turn)\(whose.isEmpty ? "" : " (\(whose))"): \(who) \(w.from) → \(w.to) (\(change > 0 ? "+" : "−")\(abs(change)))"
    }

    private static func esc(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;").replacingOccurrences(of: ">", with: "&gt;")
    }

    /// The summary as a page that needs nothing else: the same figures as the JSON, readable.
    func page() -> String {
        let e = Self.esc
        let day = DateFormatter()
        day.dateStyle = .medium
        day.timeStyle = .short
        var h = "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><title>\(e(deck)) — \(e(headline))</title>\n"
        h += "<style>body{font:14px/1.5 -apple-system,Helvetica,sans-serif;max-width:860px;margin:2em auto;padding:0 1em;color:#1c1c1e;background:#fafafa}"
        h += "h1{font-size:22px;margin-bottom:0}h2{font-size:15px;margin-top:1.6em;border-bottom:1px solid #ddd;padding-bottom:.2em}"
        h += "table{border-collapse:collapse}td,th{padding:.2em .8em .2em 0;text-align:left;vertical-align:top}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}"
        h += ".dim{color:#6e6e73}svg{background:#fff;border:1px solid #ddd}"
        h += "@media(prefers-color-scheme:dark){body{background:#1c1c1e;color:#f2f2f7}h2{border-color:#3a3a3c}.dim{color:#98989d}svg{background:#2c2c2e;border-color:#3a3a3c}}</style></head><body>\n"
        h += "<h1>\(e(deck.isEmpty ? "Game" : deck)): \(e(headline))</h1>\n"
        h += "<p class=\"dim\">\(e(day.string(from: date))) · \(mode == "draft" ? "Draft game" : planechase ? "Planechase" : "Commander")"
        h += " · \(e(difficulty.isEmpty ? "difficulty not set" : difficulty.capitalized)) · pile-on \(pileOn)% · seed \(seed)"
        h += finished ? "</p>\n" : " · left while the others played on</p>\n"
        h += "<p>\(e(outcome))</p>\n"

        h += "<h2>The table</h2>\n<table><tr><th>Player</th><th>Deck</th><th>Commander</th><th class=\"n\">Final life</th><th>How it ended</th></tr>\n"
        for p in players {
            let end = p.won ? "Won" : p.outOnTurn.map { "Out on turn \($0)" } ?? "Still in"
            h += "<tr><td>\(e(p.name))</td><td>\(e((p.deck as NSString).lastPathComponent))</td><td>\(e(p.commanders.joined(separator: ", ")))</td>"
            h += "<td class=\"n\">\(p.finalLife)</td><td>\(end)\(p.how.isEmpty ? "" : ": " + e(p.how))</td></tr>\n"
        }
        h += "</table>\n"

        h += "<h2>Life over the game</h2>\n" + lifeChart() + "\n"
        h += "<p class=\"dim\">Each player's life at the end of every turn. The heavy line is yours.</p>\n"

        h += "<h2>Mana</h2>\n<p>\(manaSpent) mana spent on \(spells.count) spell\(spells.count == 1 ? "" : "s") over \(myTurns) turn\(myTurns == 1 ? "" : "s") of your own"
        h += spells.isEmpty ? ".</p>\n" : ": \(e(kindsLine)).</p>\n"
        h += "<table><tr><th class=\"n\">Turn</th><th></th><th class=\"n\">Lands</th><th class=\"n\">Mana spent</th><th>Spells</th></tr>\n"
        for t in mana {
            let cast = spells.filter { $0.turn == t.turn }.map { "\(e($0.name)) (\($0.mana))" }.joined(separator: ", ")
            h += "<tr><td class=\"n\">\(t.turn)</td><td class=\"dim\">\(t.myTurn ? (t.landPlayed ? "land played" : "no land played") : "another player's turn")</td>"
            h += "<td class=\"n\">\(t.myTurn ? String(t.lands) : "")</td><td class=\"n\">\(t.spent)</td><td>\(cast)</td></tr>\n"
        }
        h += "</table>\n<p class=\"dim\">Mana is each spell's cost, with commander tax and with X where the game log said what X was. Mana paid into abilities is not counted.</p>\n"

        if !commanders.isEmpty {
            h += "<h2>Commander</h2>\n<ul>" + commanderLines.map { "<li>\(e($0))</li>" }.joined() + "</ul>\n"
            if !commanderDamageTaken.isEmpty {
                h += "<p>Commander damage you took: " + commanderDamageTaken.map { "\($0.amount) from \(e($0.name))" }.joined(separator: ", ") + ".</p>\n"
            }
        }

        h += "<h2>Cards</h2>\n<p>\(cardsSeen) cards were in your hand over the game: \(cardsCast) cast, \(landsPlayed) land\(landsPlayed == 1 ? "" : "s") played, \(neverPlayed.count) never played.</p>\n"
        if !neverPlayed.isEmpty {
            h += "<table><tr><th>Never played</th><th class=\"n\">In hand from</th><th></th></tr>\n"
            for c in neverPlayed {
                h += "<tr><td>\(e(c.name))</td><td class=\"n\">\(c.turn == 0 ? "opening hand" : "turn \(c.turn)")</td><td class=\"dim\">\(c.inHand ? "still in hand at the end" : "left your hand another way")</td></tr>\n"
            }
            h += "</table>\n"
        }

        h += "<h2>Damage</h2>\n"
        h += damageTakenByPlayer.isEmpty ? "<p>You took no damage.</p>\n"
            : "<p>Damage you took: " + damageTakenByPlayer.map { "\($0.amount) from \(e($0.name))" }.joined(separator: ", ") + ".</p>\n"
        if !damageTakenByCard.isEmpty {
            h += "<p>Most of it from: " + damageTakenByCard.map { "\(e($0.name)) (\($0.amount))" }.joined(separator: ", ") + ".</p>\n"
        }
        h += damageDealt.isEmpty ? "<p>Your permanents dealt no damage to players.</p>\n"
            : "<p>Damage your permanents dealt: " + damageDealt.map { "\($0.amount) to \(e($0.name))" }.joined(separator: ", ") + ".</p>\n"

        if !swings.isEmpty {
            h += "<h2>Biggest swings</h2>\n<ul>" + swings.map { "<li>\(e(swingLine($0)))</li>" }.joined() + "</ul>\n"
        }
        h += "</body></html>\n"
        return h
    }

    private func lifeChart() -> String {
        guard life.count > 1 else { return "<p class=\"dim\">The game was too short to draw.</p>" }
        let w = 820.0, hgt = 240.0, left = 34.0, bottom = 22.0, top = 10.0
        let all = life.flatMap(\.life)
        let hi = Double(max(all.max() ?? 40, 40)), lo = Double(min(all.min() ?? 0, 0))
        func x(_ i: Int) -> Double { left + (w - left - 8) * Double(i) / Double(max(1, life.count - 1)) }
        func y(_ v: Int) -> Double { top + (hgt - top - bottom) * (1 - (Double(v) - lo) / max(1, hi - lo)) }
        let colors = ["#0a84ff", "#ff9f0a", "#30d158", "#bf5af2", "#ff453a", "#64d2ff", "#ffd60a", "#ac8e68"]
        var s = "<svg viewBox=\"0 0 \(Int(w)) \(Int(hgt))\" width=\"\(Int(w))\" height=\"\(Int(hgt))\" role=\"img\" aria-label=\"Life over the game\">"
        for v in stride(from: 0, through: Int(hi), by: 10) {
            s += "<line x1=\"\(left)\" x2=\"\(w - 8)\" y1=\"\(y(v))\" y2=\"\(y(v))\" stroke=\"#8884\" stroke-width=\"1\"/>"
            s += "<text x=\"\(left - 6)\" y=\"\(y(v) + 4)\" font-size=\"11\" text-anchor=\"end\" fill=\"#888\">\(v)</text>"
        }
        for (i, p) in players.enumerated() {
            let pts = life.enumerated().map { "\(String(format: "%.1f", x($0.offset))),\(String(format: "%.1f", y($0.element.life[i])))" }.joined(separator: " ")
            s += "<polyline points=\"\(pts)\" fill=\"none\" stroke=\"\(colors[i % colors.count])\" stroke-width=\"\(p.me ? 3 : 1.5)\"/>"
            s += "<text x=\"\(left + 8 + Double(i) * 190)\" y=\"\(hgt - 6)\" font-size=\"11\" fill=\"\(colors[i % colors.count])\">\(Self.esc(p.name))</text>"
        }
        s += "<text x=\"\(w - 8)\" y=\"\(hgt - 6)\" font-size=\"11\" text-anchor=\"end\" fill=\"#888\">turn \(life.first?.turn ?? 1) to \(life.last?.turn ?? 1)</text>"
        return s + "</svg>"
    }
}

// MARK: - the panel

/// The summary as the game-over screens show it.
struct GameSummaryView: View {
    let summary: GameSummary
    @ObservedObject private var tracker = GameSummaryTracker.shared

    var body: some View {
        let s = summary
        VStack(alignment: .leading, spacing: Metric.space("summary.sections", 10)) {
            HStack(spacing: Metric.space("summary.tiles", 8)) {
                tile("\(s.myTurns)", "your turns")
                tile("\(s.me?.finalLife ?? 0)", "final life")
                tile("\(s.manaSpent)", "mana spent")
                tile("\(s.spells.count)", s.spells.count == 1 ? "spell cast" : "spells cast")
                tile("\(s.neverPlayed.count)", "never played")
            }
            if s.life.count > 1 {
                section("Life over the game") {
                    LifeChart(summary: s).frame(height: Metric.size("summary.chart", 64))
                        .accessibilityLabel("Your life went from \(s.myLife.first ?? 0) to \(s.myLife.last ?? 0) over \(s.life.count) turns.")
                }
            }
            if !s.mana.isEmpty {
                section("Mana spent on your turns, against your lands") {
                    ManaBars(turns: s.mana.filter(\.myTurn)).frame(height: Metric.size("summary.bars", 44))
                    if !s.spells.isEmpty { line(s.kindsLine) }
                }
            }
            if !s.commanders.isEmpty {
                section("Commander") {
                    ForEach(s.commanderLines, id: \.self) { line($0) }
                    if !s.commanderDamageTaken.isEmpty {
                        line("Commander damage you took: " + s.commanderDamageTaken.map { "\($0.amount) from \($0.name)" }.joined(separator: ", "))
                    }
                }
            }
            if !s.neverPlayed.isEmpty {
                section("In hand and never played") {
                    let names = s.neverPlayed.map(\.name)
                    line(names.prefix(10).joined(separator: ", ") + (names.count > 10 ? ", and \(names.count - 10) more" : ""))
                }
            }
            if !s.damageTakenByPlayer.isEmpty {
                section("Damage you took") {
                    line(s.damageTakenByPlayer.map { "\($0.amount) from \($0.name)" }.joined(separator: " · "))
                    if !s.damageTakenByCard.isEmpty {
                        line("Most from " + s.damageTakenByCard.prefix(4).map { "\($0.name) (\($0.amount))" }.joined(separator: ", "))
                    }
                }
            }
            if !s.swings.isEmpty {
                section("Biggest swings") {
                    ForEach(Array(s.swings.prefix(3).enumerated()), id: \.offset) { line(s.swingLine($0.element)) }
                }
            }
            if let file = tracker.saved {
                HStack(spacing: Metric.space("summary.links", 12)) {
                    Button("Open the full summary") { NSWorkspace.shared.open(file.deletingPathExtension().appendingPathExtension("html")) }
                    Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([file]) }
                }
                .buttonStyle(.link).font(.system(size: Metric.font("summary.line", 12)))
            } else if let problem = tracker.problem {
                Text(problem).font(.system(size: Metric.font("summary.line", 12))).foregroundStyle(Theme.danger)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func tile(_ value: String, _ label: String) -> some View {
        VStack(alignment: .leading, spacing: Metric.space("summary.tileLines", 1)) {
            Text(value).font(.system(size: Metric.font("summary.value", 18), weight: .bold).monospacedDigit()).foregroundStyle(Theme.ink)
            Text(label).font(.system(size: Metric.font("summary.label", 10))).foregroundStyle(Theme.dim).lineLimit(1)
        }
        .padding(.horizontal, Metric.space("summary.tilePadX", 10)).padding(.vertical, Metric.space("summary.tilePadY", 6))
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: Metric.radius("summary.tile", 8)).fill(Theme.wash(.faint)))
        .accessibilityElement(children: .combine)
    }

    private func section<C: View>(_ title: String, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: Metric.space("summary.rows", 3)) {
            Text(title.uppercased()).font(.system(size: Metric.font("summary.title", 10), weight: .semibold)).foregroundStyle(Theme.dim)
            content()
        }
    }

    private func line(_ text: String) -> some View {
        Text(text).font(.system(size: Metric.font("summary.line", 12))).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
    }
}

/// Every player's life at the end of each turn: mine heavy, the others faint.
private struct LifeChart: View {
    let summary: GameSummary

    var body: some View {
        GeometryReader { geo in
            let all = summary.life.flatMap(\.life)
            let hi = CGFloat(max(all.max() ?? 40, 40)), lo = CGFloat(min(all.min() ?? 0, 0))
            let n = summary.life.count
            let point: (Int, Int) -> CGPoint = { i, v in
                CGPoint(x: geo.size.width * CGFloat(i) / CGFloat(max(1, n - 1)),
                        y: geo.size.height * (1 - (CGFloat(v) - lo) / max(1, hi - lo)))
            }
            ZStack {
                Path { p in
                    p.move(to: point(0, 0)); p.addLine(to: point(n - 1, 0))
                }.stroke(Theme.wash(.strong), lineWidth: Metric.border("summary.axis", 1))
                ForEach(Array(summary.players.enumerated()), id: \.offset) { i, player in
                    Path { p in
                        for (k, pt) in summary.life.enumerated() where i < pt.life.count {
                            if k == 0 { p.move(to: point(k, pt.life[i])) } else { p.addLine(to: point(k, pt.life[i])) }
                        }
                    }
                    .stroke(player.me ? Theme.accent : Theme.dim.opacity(0.55),
                            lineWidth: player.me ? Metric.border("summary.myLine", 2.5) : Metric.border("summary.line", 1))
                }
            }
        }
        .padding(.vertical, Metric.space("summary.chartPad", 3))
    }
}

/// One pair of bars per turn of mine: lands in play behind, mana spent in front.
private struct ManaBars: View {
    let turns: [GameSummary.TurnMana]

    var body: some View {
        GeometryReader { geo in
            let top = CGFloat(max(1, turns.map { max($0.lands, $0.spent) }.max() ?? 1))
            HStack(alignment: .bottom, spacing: Metric.space("summary.barGap", 2)) {
                ForEach(turns, id: \.turn) { t in
                    ZStack(alignment: .bottom) {
                        RoundedRectangle(cornerRadius: Metric.radius("summary.bar", 2)).fill(Theme.wash(.strong))
                            .frame(height: max(1, geo.size.height * CGFloat(t.lands) / top))
                        RoundedRectangle(cornerRadius: Metric.radius("summary.bar", 2)).fill(Theme.accent)
                            .frame(height: geo.size.height * CGFloat(t.spent) / top)
                    }
                    .frame(maxWidth: Metric.size("summary.barWidth", 18))
                    .help("Turn \(t.turn): \(t.spent) mana spent, \(t.lands) lands")
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
        }
        .accessibilityLabel("Mana spent on each of your turns: " + turns.map { "\($0.spent) of \($0.lands)" }.joined(separator: ", "))
    }
}
