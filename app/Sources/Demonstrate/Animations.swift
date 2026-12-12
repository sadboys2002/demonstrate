import AppKit
import Combine
import SwiftUI

/// Short animations for things that happen in the game, worked out from the change between two game states (the
/// engine sends no events for them): a player gains or loses life, gets poison counters, a Saga reaches its next
/// chapter, a permanent transforms or turns face up, two cards meld. Settings can turn them off.
final class Animations: ObservableObject {
    static let shared = Animations()

    enum Kind: Equatable {
        /// Life changed by this much.
        case life(Int)
        /// This many poison counters more.
        case poison(Int)
        /// A Saga's chapter, 1-based.
        case chapter(Int)
        /// The permanent turned to another face (transformed, turned face up, became a copy).
        case flip
        /// Two cards melded into this one; the names of the two.
        case meld([String])
    }

    enum Target: Hashable {
        case player(Int)
        case card(Int)
    }

    struct Event: Identifiable, Equatable {
        let id: Int
        let target: Target
        let kind: Kind
    }

    /// The animations playing now. Each removes itself when done.
    @Published private(set) var playing: [Event] = []
    /// Every event of this game, oldest first, for tests.
    private(set) var history: [Event] = []
    @Published var enabled: Bool { didSet { Prefs.store.set(enabled, forKey: "animations.on") } }

    private var serial = 0
    private var previous: GameState?
    private var bag: Set<AnyCancellable> = []

    private init() {
        enabled = Prefs.store.object(forKey: "animations.on") as? Bool ?? true
    }

    func attach(_ engine: Engine) {
        engine.$state.receive(on: DispatchQueue.main).sink { [weak self] new in
            guard let self else { return }
            let old = self.previous
            self.previous = new
            guard let new, let old, Emotes.sameGame(old, new) else {
                self.playing = []
                if new == nil || old == nil { self.history = [] }
                return
            }
            for (target, kind) in Self.events(old: old, new: new) { self.play(target, kind) }
        }.store(in: &bag)
    }

    func play(_ target: Target, _ kind: Kind) {
        serial += 1
        let e = Event(id: serial, target: target, kind: kind)
        history.append(e)
        guard enabled else { return }
        playing.append(e)
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.duration(kind)) { [weak self] in
            self?.playing.removeAll { $0.id == e.id }
        }
    }

    static func duration(_ kind: Kind) -> TimeInterval {
        switch kind {
        case .life: return 1.6
        case .poison: return 1.8
        case .chapter: return 1.9
        case .flip: return 0.9
        case .meld: return 2.2
        }
    }

    func events(for target: Target) -> [Event] { playing.filter { $0.target == target } }

    /// What to animate for the change from `old` to `new`. Pure, for the checks.
    static func events(old: GameState, new: GameState) -> [(Target, Kind)] {
        var out: [(Target, Kind)] = []
        let before = Dictionary(uniqueKeysWithValues: old.players.map { ($0.id, $0) })
        for p in new.players {
            guard let o = before[p.id], !o.lost else { continue }
            if p.life != o.life { out.append((.player(p.id), .life(p.life - o.life))) }
            let poison = (p.counters["Poison"] ?? 0) - (o.counters["Poison"] ?? 0)
            if poison > 0 { out.append((.player(p.id), .poison(poison))) }
        }

        let oldField = Dictionary(old.players.flatMap { p in p.battlefield.map { ($0.id, ($0, p.id)) } }, uniquingKeysWith: { a, _ in a })
        let newField = Dictionary(new.players.flatMap { p in p.battlefield.map { ($0.id, ($0, p.id)) } }, uniquingKeysWith: { a, _ in a })
        var anywhere = Set<Int>()
        for p in new.players {
            for zone in [p.battlefield, p.hand, p.graveyard, p.exile, p.command] { anywhere.formUnion(zone.map(\.id)) }
        }
        anywhere.formUnion(new.stack.compactMap(\.source))
        // permanents gone from every zone we can see: the halves of a meld (the library is not sent, so a card put
        // into it vanishes too: such a card only counts beside a melded one)
        var vanished: [Int: [Card]] = [:]   // controller -> cards
        for (id, (c, ctl)) in oldField where !anywhere.contains(id) { vanished[ctl, default: []].append(c) }

        for p in new.players {
            for c in p.battlefield {
                // a Saga's next chapter: more lore counters than before (none if it was not on the battlefield)
                if c.type.contains("Saga") {
                    let was = oldField[c.id].map { $0.0.counters["Lore"] ?? 0 } ?? 0
                    if let now = c.counters["Lore"], now > was { out.append((.card(c.id), .chapter(now))) }
                }
                if let (o, ctl) = oldField[c.id] {
                    guard o.name != c.name || (o.faceDown && !c.faceDown) else { continue }
                    // the same card with another face; a meld when a card of the same player vanished with it
                    if let gone = vanished[ctl]?.first, !c.faceDown, !o.faceDown {
                        vanished[ctl]?.removeFirst()
                        out.append((.card(c.id), .meld([o.name, gone.name])))
                    } else {
                        out.append((.card(c.id), .flip))
                    }
                } else if !old.players.contains(where: { pl in (pl.hand + pl.graveyard + pl.exile + pl.command).contains { $0.id == c.id } }),
                          !old.stack.contains(where: { $0.source == c.id }),
                          let gone = vanished[p.id], gone.count >= 2, !c.token {
                    // a card that was nowhere before, while two of this player's permanents vanished: their meld
                    vanished[p.id] = Array(gone.dropFirst(2))
                    out.append((.card(c.id), .meld([gone[0].name, gone[1].name])))
                }
            }
        }
        return out
    }
}

/// Floating numbers and pulses on a player's life total: life up (green, rising, with sparkles) or down (red).
struct PlayerAnimations: View {
    let player: Int
    @ObservedObject private var anim = Animations.shared

    var body: some View {
        ZStack {
            ForEach(anim.events(for: .player(player))) { e in
                if case .life(let n) = e.kind { LifeFloat(amount: n).id(e.id) }
            }
        }
        .allowsHitTesting(false)
    }
}

/// Poison over a player's whole header.
struct PoisonAnimations: View {
    let player: Int
    @ObservedObject private var anim = Animations.shared

    var body: some View {
        ZStack {
            ForEach(anim.events(for: .player(player))) { e in
                if case .poison(let n) = e.kind { PoisonFloat(amount: n).id(e.id) }
            }
        }
        .allowsHitTesting(false)
    }
}

/// "+5" popping out beside the life total, holding a moment, then rising away; a green ring pulsing round the total
/// and sparkles drifting up. A loss is "−3" in red, dropping.
struct LifeFloat: View {
    let amount: Int
    @State private var pop = false
    @State private var away = false

    private var gain: Bool { amount > 0 }
    private var color: Color { gain ? Theme.token("color.effect.lifeGain", 0.36, 0.9, 0.5) : Theme.token("color.effect.lifeLoss", 1, 0.38, 0.35) }

    var body: some View {
        ZStack {
            Circle()
                .stroke(color, lineWidth: 3)
                .frame(width: 46, height: 46)
                .scaleEffect(pop ? 1.6 : 0.7)
                .opacity(pop ? 0 : 1)
            if gain {
                ForEach(0..<6, id: \.self) { i in
                    Image(systemName: "sparkle")
                        .font(.system(size: CGFloat(8 + (i % 3) * 3), weight: .bold))
                        .foregroundStyle(color)
                        .offset(x: CGFloat(i * 10 - 25), y: away ? -50 - CGFloat(i % 3) * 10 : 6)
                        .opacity(away ? 0 : 1)
                        .animation(.easeOut(duration: 1.3).delay(Double(i) * 0.07), value: away)
                }
            }
            Text(gain ? "+\(amount)" : "−\(-amount)")
                .font(.system(size: 17, weight: .black, design: .rounded))
                .foregroundStyle(.white)
                .padding(.horizontal, 7)
                .padding(.vertical, 1)
                .background(Capsule().fill(color.opacity(0.95)).shadow(color: .black.opacity(0.6), radius: 3))
                .fixedSize()
                .scaleEffect(pop ? 1 : 0.3)
                .offset(x: 38, y: away ? (gain ? -24 : 20) : -2)
                .opacity(away ? 0 : 1)
        }
        .frame(width: 46, height: 46)
        .onAppear {
            withAnimation(.spring(response: 0.3, dampingFraction: 0.5)) { pop = true }
            withAnimation(.easeIn(duration: 0.7).delay(0.8)) { away = true }
        }
        .accessibilityLabel(Text(gain ? "Gained \(amount) life" : "Lost \(-amount) life"))
    }
}

/// A poison counter: the header washes toxic green, drops fall through it and "+1" with the poison mark swells up.
struct PoisonFloat: View {
    let amount: Int
    @State private var pop = false
    @State private var away = false
    private static var toxic: Color { Theme.token("color.effect.poison", 0.55, 0.88, 0.2) }

    var body: some View {
        GeometryReader { geo in
            ZStack {
                RoundedRectangle(cornerRadius: 8).fill(Self.toxic.opacity(away ? 0 : 0.32))
                ForEach(0..<8, id: \.self) { i in
                    Image(systemName: "drop.fill")
                        .font(.system(size: CGFloat(9 + (i % 3) * 3)))
                        .foregroundStyle(Self.toxic)
                        .position(x: geo.size.width * (0.08 + 0.12 * CGFloat(i)), y: pop ? geo.size.height + 8 : -6)
                        .opacity(away ? 0 : 1)
                        .animation(.easeIn(duration: 0.9).delay(Double(i % 4) * 0.09), value: pop)
                }
                Label("+\(amount)", systemImage: "drop.triangle.fill")
                    .font(.system(size: 20, weight: .black, design: .rounded))
                    .foregroundStyle(Self.toxic)
                    .shadow(color: .black, radius: 3)
                    .fixedSize()
                    .scaleEffect(pop ? 1.1 : 0.3)
                    .opacity(away ? 0 : 1)
            }
        }
        .onAppear {
            withAnimation(.spring(response: 0.35, dampingFraction: 0.55)) { pop = true }
            withAnimation(.easeIn(duration: 0.6).delay(1.1)) { away = true }
        }
        .accessibilityLabel(Text("\(amount) poison counter\(amount == 1 ? "" : "s")"))
    }
}

/// Animations on a card tile: a Saga's chapter numeral, a flip, a meld burst.
struct CardAnimations: View {
    let card: Int
    @ObservedObject private var anim = Animations.shared

    var body: some View {
        ZStack {
            ForEach(anim.events(for: .card(card))) { e in
                switch e.kind {
                case .chapter(let n): ChapterBanner(chapter: n).id(e.id)
                case .flip: FlipFlash().id(e.id)
                case .meld(let names): MeldBurst(names: names).id(e.id)
                default: EmptyView()
                }
            }
        }
        .allowsHitTesting(false)
    }
}

/// Whether the card under these animations should turn as it flips (its tile reads this).
extension Animations {
    func flipping(_ card: Int) -> Bool {
        playing.contains { e in
            guard e.target == .card(card) else { return false }
            if case .flip = e.kind { return true }
            if case .meld = e.kind { return true }
            return false
        }
    }
}

/// "II" in gold popping up over the Saga with "CHAPTER" under it, holding a moment, then fading.
struct ChapterBanner: View {
    let chapter: Int
    @State private var pop = false
    @State private var away = false
    private static var gold: Color { Theme.token("color.effect.chapter", 0.98, 0.82, 0.4) }

    private var numeral: String {
        let r = ["", "I", "II", "III", "IV", "V", "VI", "VII"]
        return chapter < r.count ? r[chapter] : "\(chapter)"
    }

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 4).fill(.black.opacity(0.6))
            VStack(spacing: 0) {
                Text(numeral)
                    .font(.system(size: 30, weight: .black, design: .serif))
                    .foregroundStyle(LinearGradient(colors: [Self.gold, .white, Self.gold], startPoint: .top, endPoint: .bottom))
                    .shadow(color: Self.gold.opacity(0.9), radius: pop ? 10 : 2)
                Text("CHAPTER").font(.system(size: 7.5, weight: .heavy)).foregroundStyle(Self.gold)
            }
            .scaleEffect(pop ? 1 : 0.3)
        }
        .opacity(away ? 0 : 1)
        .onAppear {
            withAnimation(.spring(response: 0.35, dampingFraction: 0.5)) { pop = true }
            withAnimation(.easeIn(duration: 0.5).delay(1.3)) { away = true }
        }
        .accessibilityLabel(Text("Chapter \(numeral)"))
    }
}

/// A sweep of light across a card that has just turned to another face (the tile itself turns over, see CardTile).
struct FlipFlash: View {
    @State private var go = false

    var body: some View {
        GeometryReader { geo in
            LinearGradient(colors: [.clear, .white.opacity(0.75), .clear], startPoint: .leading, endPoint: .trailing)
                .frame(width: geo.size.width * 0.5)
                .offset(x: go ? geo.size.width : -geo.size.width * 0.5)
        }
        .clipped()
        .onAppear { withAnimation(.easeInOut(duration: 0.7)) { go = true } }
    }
}

/// Two cards made one: rings of light bursting out of the card and the two names joining under "MELD".
struct MeldBurst: View {
    let names: [String]
    @State private var go = false
    private static var glow: Color { Theme.token("color.effect.meld", 0.75, 0.6, 1.0) }

    var body: some View {
        ZStack {
            ForEach(0..<3, id: \.self) { i in
                Circle()
                    .stroke(Self.glow, lineWidth: 3)
                    .scaleEffect(go ? 2.2 + CGFloat(i) * 0.4 : 0.1)
                    .opacity(go ? 0 : 0.9)
                    .animation(.easeOut(duration: 1.2).delay(Double(i) * 0.15), value: go)
            }
            VStack(spacing: 1) {
                Text("MELD").font(.system(size: 11, weight: .black)).foregroundStyle(.white)
                Text(names.joined(separator: " + "))
                    .font(.system(size: 8, weight: .semibold)).foregroundStyle(.white.opacity(0.9))
                    .lineLimit(2).multilineTextAlignment(.center)
            }
            .padding(4)
            .background(RoundedRectangle(cornerRadius: 4).fill(Self.glow.opacity(0.85)))
            .opacity(go ? 0 : 1)
            .animation(.easeIn(duration: 0.5).delay(1.5), value: go)
        }
        .onAppear { go = true }
        .accessibilityLabel(Text("\(names.joined(separator: " and ")) melded"))
    }
}

/// Turns a card tile over when its card flips or melds: from edge-on back to its face.
struct FlipTurn: ViewModifier {
    let card: Int
    @ObservedObject private var anim = Animations.shared
    @State private var angle: Double = 0

    func body(content: Content) -> some View {
        content
            .rotation3DEffect(.degrees(angle), axis: (x: 0, y: 1, z: 0), perspective: 0.6)
            .onChange(of: anim.flipping(card)) { _, now in
                guard now else { return }
                angle = 90
                withAnimation(.spring(response: 0.55, dampingFraction: 0.7)) { angle = 0 }
            }
    }
}
