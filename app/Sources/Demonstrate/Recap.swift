import AppKit
import Combine
import SwiftUI

/// What happened between my turns, said in one strip above my hand when the turn comes back to me: what each
/// opponent cast and put on the table, whose life went where, what I lost. It is worked out from the table as my
/// last turn ended and the table now (the log has it all, but in the order it happened). Gone at my first action.
final class Recap: ObservableObject {
    static let shared = Recap()

    struct Part: Identifiable, Equatable {
        let id: Int
        /// "You", or the opponent's short name.
        let who: String
        let text: String
        let mine: Bool
    }

    @Published private(set) var parts: [Part] = []
    /// Every recap of this game as "who: text" lines, oldest first, for tests.
    private(set) var history: [[String]] = []

    /// The table as my last turn ended.
    private var mark: GameState?
    private var previous: GameState?
    /// Spells seen on the stack since my turn ended, by who cast them.
    private var casts: [Int: Set<Int>] = [:]
    private var bag: Set<AnyCancellable> = []

    /// What I send the engine that counts as acting: the strip has been read by then.
    static let actions: Set<String> = ["card", "ok", "cancel", "player", "stack", "mana", "endTurn", "attackAll", "resolveStack", "undo"]

    func attach(_ engine: Engine) {
        engine.$state.receive(on: DispatchQueue.main).sink { [weak self] new in
            guard let self else { return }
            let old = self.previous
            self.previous = new
            guard let new else { self.reset(); return }
            if let old, !Emotes.sameGame(old, new) { self.reset() }
            let mine = new.activePlayer == new.me
            if old?.activePlayer == old?.me, !mine { self.casts = [:] }
            for item in new.stack where !item.ability && item.controller != new.me {
                if let who = item.controller { self.casts[who, default: []].insert(item.id) }
            }
            if mine {
                if let mark = self.mark, let old, old.activePlayer != old.me, new.mePlayer?.lost != true {
                    let parts = Self.parts(from: mark, to: new, casts: self.casts.mapValues(\.count))
                    self.history.append(parts.map { "\($0.who): \($0.text)" })
                    self.parts = parts
                }
                self.mark = new
            } else if !self.parts.isEmpty {
                self.parts = []
            }
        }.store(in: &bag)
    }

    /// I did something: the strip goes.
    func acted() {
        if !parts.isEmpty { parts = [] }
    }

    private func reset() {
        mark = nil
        casts = [:]
        history = []
        if !parts.isEmpty { parts = [] }
    }

    static func short(_ name: String) -> String { name.components(separatedBy: ",").first ?? name }

    /// The strip's parts for the change from `old` (my turn ending) to `new` (my turn again): me first, then each
    /// opponent something happened to. Pure, for the checks.
    static func parts(from old: GameState, to new: GameState, casts: [Int: Int]) -> [Part] {
        var out: [Part] = []
        let before = Dictionary(old.players.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
        let wasOnTable = Set(old.players.flatMap(\.battlefield).map(\.id))

        func names(_ cards: [Card]) -> String? {
            let real = cards.filter { !$0.token }.map(\.name)
            let tokens = cards.count - real.count
            var list = Array(real.prefix(2))
            let more = real.count - list.count
            if tokens > 0 { list.append("\(tokens) token\(tokens == 1 ? "" : "s")") }
            if more > 0 { list.append("\(more) more") }
            return list.isEmpty ? nil : list.joined(separator: ", ")
        }

        if let me = new.mePlayer, let was = before[me.id] {
            var segs: [String] = []
            if me.life < was.life { segs.append("took \(was.life - me.life)") }
            if me.life > was.life { segs.append("gained \(me.life - was.life)") }
            let poison = (me.counters["Poison"] ?? 0) - (was.counters["Poison"] ?? 0)
            if poison > 0 { segs.append("\(poison) poison") }
            let still = Set(me.battlefield.map(\.id))
            if let gone = names(was.battlefield.filter { !still.contains($0.id) }) { segs.append("lost \(gone)") }
            if me.handCount < was.handCount { segs.append("\(was.handCount - me.handCount) fewer in hand") }
            if !segs.isEmpty { out.append(Part(id: me.id, who: "You", text: segs.joined(separator: " · "), mine: true)) }
        }
        for p in new.players where p.id != new.me {
            guard let was = before[p.id], !was.lost else { continue }
            var segs: [String] = []
            if p.lost { segs.append("is out") }
            if let n = casts[p.id], n > 0 { segs.append("cast \(n) spell\(n == 1 ? "" : "s")") }
            if !p.lost, let fresh = names(p.battlefield.filter { !wasOnTable.contains($0.id) && !$0.isLand }) { segs.append("new: \(fresh)") }
            if !p.lost, p.life != was.life { segs.append("\(was.life) → \(p.life) life") }
            if !segs.isEmpty { out.append(Part(id: p.id, who: short(p.name), text: segs.joined(separator: " · "), mine: false)) }
        }
        return out
    }
}

/// The recap above my hand: one chip a player, in a row that scrolls sideways when it must.
struct RecapStrip: View {
    @ObservedObject private var recap = Recap.shared

    var body: some View {
        if !recap.parts.isEmpty {
            HStack(spacing: Metric.space("recap.items", 8)) {
                Text("SINCE YOUR TURN").font(.system(size: Metric.font("recap.label", 10), weight: .heavy)).tracking(0.5).foregroundStyle(Theme.dim)
                    .fixedSize()
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: Metric.space("recap.chips", 6)) {
                        ForEach(recap.parts) { part in
                            HStack(spacing: Metric.space("recap.chip", 5)) {
                                Text(part.who).font(.system(size: Metric.font("recap.who", 11), weight: .bold)).foregroundStyle(part.mine ? Theme.accentInk : Theme.ink)
                                Text(part.text).font(.system(size: Metric.font("recap.text", 11))).foregroundStyle(Theme.ink.opacity(0.85))
                            }
                            .lineLimit(1)
                            .fixedSize()
                            .padding(.horizontal, Metric.space("recap.chipX", 8)).padding(.vertical, Metric.space("recap.chipY", 3))
                            .background(Capsule().fill(Theme.wash(.faint)))
                            .accessibilityElement(children: .combine)
                        }
                    }
                }
                Button { recap.acted() } label: { Image(systemName: "xmark") }
                    .buttonStyle(.plain)
                    .font(.system(size: Metric.font("recap.close", 10), weight: .bold)).foregroundStyle(Theme.dim)
                    .help("Hide. It also goes at your first action.")
                    .accessibilityLabel("Hide the recap")
            }
            .padding(.horizontal, Metric.space("recap.x", 10))
            .frame(height: Metric.size("recap.height", 26))
            .background(Capsule().fill(Theme.shade(.soft)))
            .overlay(Capsule().strokeBorder(Theme.wash(.soft), lineWidth: Metric.border("panelEdge", 1)))
            .transition(.opacity)
        }
    }
}

/// When the game waits for me and the app is not in front: a mark on the Dock icon, and one bounce. Gone when the app
/// comes forward or the game moves on. The wait has to last a moment first: priority that is passed for me does not count.
final class Attention {
    static let shared = Attention()
    private var bag: Set<AnyCancellable> = []
    private var asked = false

    static func waiting(_ engine: Engine) -> Bool {
        guard engine.status == .playing, !engine.gameOver, engine.crash == nil, let me = engine.state?.mePlayer, !me.lost else { return false }
        return !engine.asks.isEmpty || me.hasPriority
    }

    func attach(_ engine: Engine) {
        guard !Prefs.testRun else { return }
        engine.$state.map { _ in () }.merge(with: engine.$asks.map { _ in () })
            .debounce(for: .seconds(1.5), scheduler: DispatchQueue.main)
            .sink { [weak self, weak engine] in
                guard let self, let engine else { return }
                if Self.waiting(engine), !NSApp.isActive {
                    NSApp.dockTile.badgeLabel = "●"
                    if !self.asked {
                        self.asked = true
                        NSApp.requestUserAttention(.informationalRequest)
                    }
                } else {
                    self.clear()
                }
            }.store(in: &bag)
        NotificationCenter.default.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
            self?.clear()
        }
    }

    private func clear() {
        asked = false
        if NSApp.dockTile.badgeLabel != nil { NSApp.dockTile.badgeLabel = nil }
    }
}
