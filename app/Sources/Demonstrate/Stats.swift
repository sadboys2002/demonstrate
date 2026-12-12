import Combine
import Foundation
import SwiftUI

// The record of finished games, and the Stats page of the main menu that reads it.
//
// A game is written down once: when it ends, or when you leave a game you are already out of. A game you never
// finished and were not out of (the app quit, the engine restarted) is not counted. The record is a JSON file,
// ~/Library/Application Support/Demonstrate/stats.json. A run with a test hook keeps its record in memory only,
// so a test never adds to the player's; DEMONSTRATE_STATS=<file> reads and writes that file instead (in any run).

/// One finished game.
struct GameRecord: Codable, Identifiable, Equatable {
    struct Seat: Codable, Equatable {
        var name: String
        /// The first commander's name; empty in a draft game.
        var commander: String
        /// The deck's name, where the app knows it (a precon, one of your decks, a draft deck).
        var deck: String
        var me: Bool
        var won: Bool
        /// Why this player was out: life, poison, commanderDamage, decking, conceded, effect, opponentWon, draw; empty for the winner.
        var lossReason: String
    }

    var id = UUID()
    var date: Date
    /// "commander" or "draft".
    var mode: String
    /// easy, normal or hard.
    var difficulty: String
    var planechase: Bool
    /// A match of a draft's tournament (not a practice game).
    var tournament: Bool
    /// The turn the game ended on.
    var turns: Int
    /// won, lost or draw: how it went for you.
    var result: String
    var seats: [Seat]

    var mine: Seat? { seats.first { $0.me } }
    var winner: Seat? { seats.first { $0.won } }
    var opponents: [Seat] { seats.filter { !$0.me } }
}

final class GameStats: ObservableObject {
    static let shared = GameStats()

    @Published private(set) var records: [GameRecord] = []
    /// Why the record could not be read or written, for the page.
    @Published private(set) var problem: String?

    /// What Start told us about the game being played, until it is written down.
    private struct Current {
        var mode: String
        var difficulty: String
        var planechase: Bool
        var tournament: Bool
        var myDeck: String
        var aiDecks: [String]
    }
    private var current: Current?
    private var bag: Set<AnyCancellable> = []
    private let file: URL?

    private init() {
        let env = ProcessInfo.processInfo.environment
        if let path = env["DEMONSTRATE_STATS"], !path.isEmpty {
            file = URL(fileURLWithPath: path)
        } else if Prefs.testRun {
            file = nil
        } else {
            file = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
                .appendingPathComponent("Demonstrate/stats.json")
        }
        load()
    }

    var path: String { file?.path ?? "" }

    private static var coder: (JSONEncoder, JSONDecoder) {
        let e = JSONEncoder(), d = JSONDecoder()
        e.dateEncodingStrategy = .iso8601
        d.dateDecodingStrategy = .iso8601
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        return (e, d)
    }

    private func load() {
        guard let file, let data = try? Data(contentsOf: file) else { return }
        do {
            records = try Self.coder.1.decode([GameRecord].self, from: data)
        } catch {
            // left as it is on disk: nothing is written over a file that could not be read
            problem = "The record in \(file.lastPathComponent) could not be read, so games are not being added to it."
        }
    }

    private func save() {
        guard let file, problem == nil else { return }
        do {
            try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            try Self.coder.0.encode(records).write(to: file, options: .atomic)
        } catch {
            problem = "Could not save the record: \(error.localizedDescription)"
        }
    }

    /// Forgets every game. The file goes to the Trash, so it can be put back.
    func clear() {
        records = []
        problem = nil
        if let file, FileManager.default.fileExists(atPath: file.path) {
            try? FileManager.default.trashItem(at: file, resultingItemURL: nil)
        }
    }

    // MARK: recording

    /// A game is starting: what the lobby chose, which the game's state does not say.
    func begin(mode: String, difficulty: String, planechase: Bool = false, tournament: Bool = false, myDeck: String = "", aiDecks: [String] = []) {
        current = Current(mode: mode, difficulty: difficulty, planechase: planechase, tournament: tournament, myDeck: myDeck, aiDecks: aiDecks)
    }

    func attach(_ engine: Engine) {
        // the last state (who won, why the others are out) arrives around the same moment as "game over"
        engine.$gameOver.combineLatest(engine.$state)
            .debounce(for: .milliseconds(400), scheduler: DispatchQueue.main)
            .sink { [weak self] over, state in
                guard over, let state else { return }
                self?.finish(state)
            }.store(in: &bag)
    }

    /// Leaving a game: one you are already out of counts as lost, though the others had not finished.
    func leaving(_ state: GameState?) {
        guard let state, state.mePlayer?.lost == true else { return }
        finish(state)
    }

    private func finish(_ state: GameState) {
        guard let game = current, let me = state.mePlayer else { return }
        current = nil
        let everyoneDrew = !state.players.isEmpty && state.players.allSatisfy { $0.lossReason == "draw" }
        let result = me.won == true ? "won" : everyoneDrew || (!me.lost && !state.players.contains { $0.won == true }) ? "draw" : "lost"
        var ai = game.aiDecks.makeIterator()
        let seats = state.players.map { p -> GameRecord.Seat in
            GameRecord.Seat(name: p.id == state.me ? "You" : p.name, commander: p.commanders.first?.name ?? "",
                            deck: p.id == state.me ? game.myDeck : (ai.next() ?? ""), me: p.id == state.me,
                            won: p.won == true, lossReason: p.won == true ? "" : (p.lossReason ?? ""))
        }
        records.append(GameRecord(date: Date(), mode: game.mode, difficulty: game.difficulty, planechase: game.planechase,
                                  tournament: game.tournament, turns: state.turn, result: result, seats: seats))
        save()
    }

    // MARK: figures

    struct Tally: Identifiable {
        var id: String
        var games = 0
        var won = 0
        var rate: String { games == 0 ? "–" : "\(Int((Double(won) / Double(games) * 100).rounded()))%" }
    }

    var played: Int { records.count }
    var won: Int { records.filter { $0.result == "won" }.count }

    /// Your games and wins by some key of the game, in the order given (keys with no games included).
    func mine(by key: (GameRecord) -> String, order: [String]) -> [Tally] {
        order.map { k in
            let games = records.filter { key($0) == k }
            return Tally(id: k, games: games.count, won: games.filter { $0.result == "won" }.count)
        }
    }

    /// Your decks, most played first: the deck's name, or the commander when the name is not known.
    var myDecks: [Tally] {
        var out: [String: Tally] = [:]
        for r in records where r.mode == "commander" {
            guard let m = r.mine else { continue }
            let k = m.deck.isEmpty ? m.commander : m.deck
            guard !k.isEmpty else { continue }
            out[k, default: Tally(id: k)].games += 1
            if r.result == "won" { out[k]!.won += 1 }
        }
        return out.values.sorted { ($0.games, $1.id) > ($1.games, $0.id) }
    }

    /// The AI opponents' commanders in Commander games, most wins first: games at the table and games won.
    var aiCommanders: [Tally] {
        var out: [String: Tally] = [:]
        for r in records where r.mode == "commander" {
            for s in r.opponents where !s.commander.isEmpty {
                out[s.commander, default: Tally(id: s.commander)].games += 1
                if s.won { out[s.commander]!.won += 1 }
            }
        }
        return out.values.sorted { ($0.won, $0.games, $1.id) > ($1.won, $1.games, $0.id) }
    }

    /// How your lost games ended, most often first.
    var losses: [(reason: String, count: Int)] {
        var out: [String: Int] = [:]
        for r in records where r.result == "lost" { out[r.mine?.lossReason ?? "", default: 0] += 1 }
        return out.sorted { ($0.value, $1.key) > ($1.value, $0.key) }.map { ($0.key, $0.value) }
    }

    static func lossLabel(_ reason: String) -> String {
        switch reason {
        case "life": return "Ran out of life"
        case "poison": return "Ten poison counters"
        case "commanderDamage": return "Commander damage"
        case "decking": return "Drew from an empty library"
        case "conceded": return "Conceded"
        case "effect": return "A card's effect"
        case "opponentWon": return "An opponent's card won the game"
        default: return "Other"
        }
    }
}

// MARK: - the page

struct StatsPage: View {
    @ObservedObject private var stats = GameStats.shared
    @State private var confirmClear = false
    /// How many of a long list show before "Show all".
    @State private var allDecks = false
    @State private var allCommanders = false
    @State private var allGames = false

    private static let short = 5
    private static let day: DateFormatter = {
        let f = DateFormatter()
        f.dateStyle = .medium
        f.timeStyle = .short
        return f
    }()

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Metric.space("menu.stats.sections", 18)) {
                if let problem = stats.problem {
                    Text(problem).font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.danger).fixedSize(horizontal: false, vertical: true)
                }
                if stats.records.isEmpty {
                    Text("No games yet. Every game you finish is counted here, and a game you leave after you are out.")
                        .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                }
                section("Games") {
                    tiles([("Played", "\(stats.played)"), ("Won", "\(stats.won)"),
                           ("Win rate", GameStats.Tally(id: "", games: stats.played, won: stats.won).rate)])
                }
                section("By mode") {
                    let modes = stats.mine(by: \.mode, order: ["commander", "draft"])
                    tally("Commander", modes[0], note: "against three AI opponents")
                    tally("Booster draft", modes[1], note: "one against one")
                }
                section("Against the AI, by difficulty") {
                    ForEach(stats.mine(by: \.difficulty, order: ["easy", "normal", "hard"])) { t in
                        tally(t.id.capitalized, t)
                    }
                }
                if !stats.myDecks.isEmpty {
                    section("Your Commander decks") {
                        ForEach(allDecks ? stats.myDecks : Array(stats.myDecks.prefix(Self.short))) { tally($0.id, $0) }
                        more(stats.myDecks.count, $allDecks)
                    }
                }
                if !stats.aiCommanders.isEmpty {
                    section("AI commanders") {
                        ForEach(allCommanders ? stats.aiCommanders : Array(stats.aiCommanders.prefix(Self.short))) { t in
                            line(t.id, t.games == 1 ? "1 game · won \(t.won)" : "\(t.games) games · won \(t.won)")
                        }
                        more(stats.aiCommanders.count, $allCommanders)
                    }
                }
                if !stats.losses.isEmpty {
                    section("How your losses came") {
                        ForEach(stats.losses, id: \.reason) { line(GameStats.lossLabel($0.reason), "\($0.count)") }
                    }
                }
                section("Recent games") {
                    if stats.records.isEmpty {
                        Text("No games yet").font(.system(size: Metric.font("menu.stats.line", 13))).foregroundStyle(Theme.dim)
                            .frame(maxWidth: .infinity, minHeight: Metric.size("menu.stats.empty", 60))
                            .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 14)).fill(Color.white.opacity(0.05)))
                    } else {
                        let recent = Array(stats.records.reversed())
                        ForEach(allGames ? recent : Array(recent.prefix(Self.short))) { game($0) }
                        more(recent.count, $allGames)
                    }
                }
                if !stats.records.isEmpty {
                    HStack {
                        Text(stats.path.isEmpty ? "This run's record is not kept." : stats.path)
                            .font(.system(size: Metric.font("myDecks.folder", 11))).foregroundStyle(Theme.dim).lineLimit(1).truncationMode(.middle)
                            .textSelection(.enabled)
                        Spacer()
                        Button("Clear Stats…", role: .destructive) { confirmClear = true }
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .confirmationDialog("Clear the record of all \(stats.played) games?", isPresented: $confirmClear) {
            Button("Clear Stats", role: .destructive) { stats.clear() }
        } message: {
            Text("The record moves to the Trash, so you can put it back.")
        }
    }

    private func section<C: View>(_ title: String, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.stats.rows", 6)) {
            Text(title.uppercased()).font(.system(size: Metric.font("menu.sectionTitle", 11), weight: .semibold)).foregroundStyle(Theme.dim)
            content()
        }
    }

    private func tiles(_ items: [(String, String)]) -> some View {
        HStack(spacing: Metric.space("menu.stats.tiles", 10)) {
            ForEach(items, id: \.0) { item in
                VStack(alignment: .leading, spacing: Metric.space("menu.stats.tileLines", 2)) {
                    Text(item.1).font(.system(size: Metric.font("menu.stats.value", 22), weight: .bold).monospacedDigit()).foregroundStyle(Theme.ink)
                    Text(item.0).font(.system(size: Metric.font("menu.stats.label", 11))).foregroundStyle(Theme.dim)
                }
                .padding(Metric.space("menu.stats.tile", 12))
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 14)).fill(Color.white.opacity(0.05)))
                .accessibilityElement(children: .combine)
            }
        }
    }

    /// "12 games · won 5 · 42%", or "No games yet".
    private func tally(_ label: String, _ t: GameStats.Tally, note: String = "") -> some View {
        line(label, t.games == 0 ? "No games yet" : "\(t.games == 1 ? "1 game" : "\(t.games) games") · won \(t.won) · \(t.rate)", note: note)
    }

    private func line(_ label: String, _ value: String, note: String = "") -> some View {
        HStack(spacing: Metric.space("menu.stats.lineGap", 8)) {
            Text(label).foregroundStyle(Theme.ink).lineLimit(1)
            if !note.isEmpty {
                Text(note).font(.system(size: Metric.font("menu.stats.label", 11))).foregroundStyle(Theme.dim).lineLimit(1)
            }
            Spacer(minLength: 0)
            Text(value).foregroundStyle(Theme.dim).monospacedDigit().lineLimit(1).layoutPriority(1)
        }
        .font(.system(size: Metric.font("menu.stats.line", 13)))
        .padding(.horizontal, Metric.space("menu.stats.linePadX", 12))
        .padding(.vertical, Metric.space("menu.stats.linePadY", 8))
        .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 14)).fill(Color.white.opacity(0.05)))
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder private func more(_ count: Int, _ all: Binding<Bool>) -> some View {
        if count > Self.short {
            Button(all.wrappedValue ? "Show fewer" : "Show all \(count)") { all.wrappedValue.toggle() }
                .buttonStyle(.link).font(.system(size: Metric.font("menu.note", 12)))
        }
    }

    /// One game: how it went, with what, against whom; then when, at what difficulty and how long.
    private func game(_ r: GameRecord) -> some View {
        let color: Color = r.result == "won" ? Theme.actionable : r.result == "lost" ? Theme.danger : Theme.dim
        let me = r.mine
        let with = [me?.deck ?? "", me?.commander ?? ""].first { !$0.isEmpty } ?? (r.mode == "draft" ? "Draft deck" : "")
        let against = r.opponents.map { $0.commander.isEmpty ? $0.name : $0.commander }.joined(separator: ", ")
        var outcome = ""
        if r.result == "lost" {
            outcome = GameStats.lossLabel(me?.lossReason ?? "")
            if let w = r.winner { outcome += " · \(w.commander.isEmpty ? w.name : w.commander) won" }
        }
        let kind = r.mode == "draft" ? (r.tournament ? "Draft tournament" : "Draft game") : (r.planechase ? "Planechase" : "Commander")
        return HStack(alignment: .top, spacing: Metric.space("menu.stats.gameGap", 10)) {
            Text(r.result == "won" ? "WON" : r.result == "lost" ? "LOST" : "DRAW")
                .font(.system(size: Metric.font("menu.stats.tag", 11), weight: .heavy)).foregroundStyle(color)
                .frame(width: Metric.size("menu.stats.tagWidth", 36), alignment: .leading)
                .padding(.top, Metric.space("menu.stats.tagTop", 2))
            VStack(alignment: .leading, spacing: Metric.space("menu.stats.gameLines", 2)) {
                Text(with.isEmpty ? kind : with).font(.system(size: Metric.font("menu.stats.line", 13), weight: .medium)).foregroundStyle(Theme.ink).lineLimit(1)
                Text("against " + against).lineLimit(1)
                if !outcome.isEmpty { Text(outcome).lineLimit(1) }
                Text("\(kind) · \(r.difficulty.capitalized) · turn \(r.turns) · \(Self.day.string(from: r.date))").lineLimit(1)
            }
            .font(.system(size: Metric.font("menu.stats.label", 11))).foregroundStyle(Theme.dim)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, Metric.space("menu.stats.linePadX", 12))
        .padding(.vertical, Metric.space("menu.stats.linePadY", 8))
        .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 14)).fill(Color.white.opacity(0.05)))
        .accessibilityElement(children: .combine)
    }
}
