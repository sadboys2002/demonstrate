import Combine
import SwiftUI

/// Emotes: a player shows an emoji to the table for a few seconds. I pick mine from a palette; the AI players react
/// to what happens in the game (a big hit, a board wipe, their commander dying, someone knocked out, my emotes).
/// Everything here is the app's: the engine knows nothing of emotes.
final class Emotes: ObservableObject {
    static let shared = Emotes()

    struct Shown: Equatable {
        let emoji: String
        let serial: Int
    }

    /// What each player is showing right now, by player id.
    @Published private(set) var showing: [Int: Shown] = [:]
    /// Every emote of this game, oldest first, for tests and the log.
    private(set) var history: [(player: Int, emoji: String)] = []

    /// My palette.
    static let palette = ["👋", "👍", "😂", "😮", "😱", "😡", "😢", "🤔", "😎", "🙏", "🎉", "🤝"]
    /// How long an emote stays up.
    static var duration: TimeInterval { Metric.time("emote.duration", 3.2) }

    /// How chatty the opponents are. DEMONSTRATE_EMOTES=always|normal|fewer|off sets it for a run ("always" reacts to
    /// every trigger at once, for tests).
    enum Chat: String, CaseIterable, Identifiable {
        case normal, fewer, off, always
        var id: String { rawValue }
        var label: String {
            switch self {
            case .normal: return "Normal"
            case .fewer: return "Fewer"
            case .off: return "Off"
            case .always: return "Always (test)"
            }
        }
        /// The chance an AI reacts to a trigger.
        var chance: Double {
            switch self {
            case .normal: return 0.55
            case .fewer: return 0.2
            case .off: return 0
            case .always: return 1
            }
        }
    }

    @Published var chat: Chat { didSet { Prefs.store.set(chat.rawValue, forKey: "emotes.opponents") } }

    private var serial = 0
    private var lastByPlayer: [Int: Date] = [:]
    private var lastAI = Date.distantPast
    private var bag: Set<AnyCancellable> = []
    private var previous: GameState?
    private var rng = SystemRandomNumberGenerator()

    private init() {
        let env = ProcessInfo.processInfo.environment["DEMONSTRATE_EMOTES"]
        chat = Chat(rawValue: env ?? Prefs.store.string(forKey: "emotes.opponents") ?? "") ?? .normal
    }

    /// Follows the engine's game states and lets the AI players react to the changes.
    func attach(_ engine: Engine) {
        engine.$state.receive(on: DispatchQueue.main).sink { [weak self] new in
            guard let self else { return }
            let old = self.previous
            self.previous = new
            guard let new else { self.reset(); return }
            guard let old, Self.sameGame(old, new) else { self.reset(); return }
            for r in Self.reactions(old: old, new: new) { self.consider(r) }
        }.store(in: &bag)
    }

    private func reset() {
        showing = [:]
        history = []
        lastByPlayer = [:]
    }

    /// I show an emote. The opponents may answer it.
    func send(_ emoji: String, from me: Int, state: GameState?) {
        show(emoji, by: me)
        guard let state else { return }
        if let answer = Self.answers[emoji] {
            // one opponent at most answers, the first one still in the game who wants to
            for p in state.players.shuffled() where p.ai && !p.lost {
                if consider(Reaction(player: p.id, choices: answer, weight: 0.6)) { break }
            }
        }
    }

    /// Shows an emote at once (mine, or an AI's when its moment comes).
    func show(_ emoji: String, by player: Int) {
        serial += 1
        let shown = Shown(emoji: emoji, serial: serial)
        showing[player] = shown
        history.append((player, emoji))
        lastByPlayer[player] = Date()
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.duration) { [weak self] in
            if self?.showing[player] == shown { self?.showing[player] = nil }
        }
    }

    // MARK: the AI's reactions

    struct Reaction {
        let player: Int
        let choices: [String]
        /// How much the moment calls for it, 0...1 (scales the chance).
        var weight: Double = 1
    }

    /// Rolls for a reaction and, if it happens, shows it after a short, human-looking delay. One AI emote at a time
    /// across the table, and each AI waits a while between its own.
    @discardableResult
    private func consider(_ r: Reaction) -> Bool {
        guard chat != .off, let emoji = r.choices.randomElement(using: &rng) else { return false }
        let now = Date()
        if chat != .always {
            if now.timeIntervalSince(lastAI) < 2.5 { return false }
            if let last = lastByPlayer[r.player], now.timeIntervalSince(last) < 9 { return false }
            if Double.random(in: 0..<1, using: &rng) >= chat.chance * r.weight { return false }
        }
        lastAI = now
        lastByPlayer[r.player] = now
        let delay = chat == .always ? 0.3 : Double.random(in: 0.5...1.6, using: &rng)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in self?.show(emoji, by: r.player) }
        return true
    }

    /// What the AI answers to my emotes.
    static let answers: [String: [String]] = [
        "👋": ["👋"], "👍": ["👍", "🤝"], "😂": ["😂", "🙃"], "😡": ["😇", "🤷"], "😎": ["🙄", "😏"],
        "🙏": ["🙏", "😇"], "🎉": ["🎉", "👏"], "🤝": ["🤝"], "😢": ["🫂", "😅"], "😱": ["😈", "😬"],
    ]

    /// The same game in both states: the same players, and time has not gone backwards.
    static func sameGame(_ a: GameState, _ b: GameState) -> Bool {
        a.players.map(\.id) == b.players.map(\.id) && a.players.map(\.name) == b.players.map(\.name) && b.turn >= a.turn
    }

    /// The AI players' reactions to what changed from `old` to `new`. Pure, for the checks.
    static func reactions(old: GameState, new: GameState) -> [Reaction] {
        var out: [Reaction] = []
        let before = Dictionary(uniqueKeysWithValues: old.players.map { ($0.id, $0) })
        let ais = new.players.filter { $0.ai }
        func living(_ p: PlayerState) -> Bool { !p.lost }

        for p in new.players {
            guard let o = before[p.id] else { continue }
            // knocked out
            if p.lost && !o.lost {
                if p.ai { out.append(Reaction(player: p.id, choices: ["😵", "🏳️", "🤝"])) }
                // the one whose turn it is did it, most likely
                if let a = new.activePlayer, a != p.id, let killer = ais.first(where: { $0.id == a && living($0) }) {
                    out.append(Reaction(player: killer.id, choices: ["😈", "💪", "😎"]))
                }
                continue
            }
            if p.won == true && o.won != true, p.ai { out.append(Reaction(player: p.id, choices: ["🎉", "😎", "🏆"])) }
            guard living(p) else { continue }
            let lost = o.life - p.life
            // a big hit: a fifth of what was left, and at least 6
            if lost >= max(6, o.life / 5) {
                if p.ai { out.append(Reaction(player: p.id, choices: lost >= 12 ? ["😱", "😵", "🤯"] : ["😬", "😤", "😮"])) }
                if let a = new.activePlayer, a != p.id, let hitter = ais.first(where: { $0.id == a && living($0) }) {
                    out.append(Reaction(player: hitter.id, choices: ["😈", "💪", "😏"], weight: 0.7))
                }
            } else if lost <= -6, p.ai {
                out.append(Reaction(player: p.id, choices: ["😌", "😇", "💚"], weight: 0.6))
            }
            // poison
            if (p.counters["Poison"] ?? 0) > (o.counters["Poison"] ?? 0), p.ai, (p.counters["Poison"] ?? 0) >= 5 {
                out.append(Reaction(player: p.id, choices: ["🤢", "😷"], weight: 0.7))
            }
        }

        // creatures that left the battlefield for a graveyard
        var died: [Int: Int] = [:]   // controller -> count
        var commanderDied: Set<Int> = []
        let graves = Set(new.players.flatMap { $0.graveyard.map(\.id) } + new.players.flatMap { $0.command.map(\.id) })
        for o in old.players {
            for c in o.battlefield where c.isCreature && graves.contains(c.id) {
                died[o.id, default: 0] += 1
                if c.commander { commanderDied.insert(o.id) }
            }
        }
        let total = died.values.reduce(0, +)
        if total >= 4 {
            // a board wipe: the ones who lost the most are upset, the others are impressed
            for p in ais where living(p) {
                let mine = died[p.id] ?? 0
                out.append(Reaction(player: p.id, choices: mine >= 2 ? ["😭", "🤯", "😡"] : ["😮", "😳"], weight: mine >= 2 ? 1 : 0.4))
            }
        } else {
            for id in commanderDied {
                if let p = ais.first(where: { $0.id == id && living($0) }) { out.append(Reaction(player: p.id, choices: ["😢", "😠", "💀"])) }
            }
        }
        return out
    }
}

/// An emote above a player's panel: the emoji in a bubble that pops in and fades out.
struct EmoteBubble: View {
    let player: Int
    @ObservedObject private var emotes = Emotes.shared

    var body: some View {
        ZStack {
            if let shown = emotes.showing[player] {
                Text(shown.emoji)
                    .font(.system(size: Metric.font("emote.emoji", 34)))
                    .padding(.horizontal, Metric.space("emote.bubbleX", 10))
                    .padding(.vertical, Metric.space("emote.bubbleY", 4))
                    .background(Capsule().fill(Color.white.opacity(0.92)).shadow(color: .black.opacity(0.5), radius: Metric.size("emote.shadow", 6), y: Metric.size("emote.shadowY", 2)))
                    .id(shown.serial)
                    .transition(.scale(scale: 0.3, anchor: .bottom).combined(with: .opacity))
                    .accessibilityLabel(Text("Emote \(shown.emoji)"))
            }
        }
        .animation(.spring(response: Metric.time("emote.pop.response", 0.3), dampingFraction: Metric.time("emote.pop.damping", 0.55)), value: emotes.showing[player])
        .allowsHitTesting(false)
    }
}

/// My emote button and its palette.
struct EmoteButton: View {
    let state: GameState
    @State private var open = false
    @State private var lastSent = Date.distantPast

    var body: some View {
        Button { open.toggle() } label: {
            Label("Emote", systemImage: "face.smiling")
                .font(.system(size: Metric.font("emote.button", 11), weight: .medium))
        }
        .buttonStyle(.borderless)
        .foregroundStyle(Theme.dim)
        .help("Show an emoji to the table")
        .popover(isPresented: $open, arrowEdge: .trailing) {
            LazyVGrid(columns: Array(repeating: GridItem(.fixed(Metric.size("emote.cell", 38)), spacing: Metric.space("emote.grid", 4)), count: 4), spacing: Metric.space("emote.grid", 4)) {
                ForEach(Emotes.palette, id: \.self) { e in
                    Button { send(e) } label: { Text(e).font(.system(size: Metric.font("emote.paletteEmoji", 26))).frame(width: Metric.size("emote.cell", 38), height: Metric.size("emote.cell", 38)) }
                        .buttonStyle(.borderless)
                }
            }
            .padding(Metric.space("emote.palette", 10))
        }
    }

    private func send(_ emoji: String) {
        open = false
        // one a second at most: a bubble is meant to be read
        guard Date().timeIntervalSince(lastSent) > 1, let me = state.me else { return }
        lastSent = Date()
        Emotes.shared.send(emoji, from: me, state: state)
    }
}
