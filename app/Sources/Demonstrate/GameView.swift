import SwiftUI

private let phaseOrder: [(key: String, label: String)] = [
    ("UNTAP", "Untap"), ("UPKEEP", "Upkeep"), ("DRAW", "Draw"), ("MAIN1", "Main 1"),
    ("COMBAT_BEGIN", "Combat"), ("COMBAT_DECLARE_ATTACKERS", "Attack"), ("COMBAT_DECLARE_BLOCKERS", "Block"),
    ("COMBAT_FIRST_STRIKE_DAMAGE", "First strike"), ("COMBAT_DAMAGE", "Damage"), ("COMBAT_END", "End combat"),
    ("MAIN2", "Main 2"), ("END_OF_TURN", "End"), ("CLEANUP", "Cleanup"),
]

struct GameView: View {
    @EnvironmentObject var engine: Engine
    let state: GameState

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: Metric.space("table.rows", 8)) {
                HStack(alignment: .top, spacing: Metric.space("table.opponents", 8)) {
                    ForEach(state.opponents) { opp in
                        OpponentPanel(state: state, player: opp)
                    }
                }
                .frame(maxHeight: .infinity)
                TurnStrip(state: state)
                if let me = state.mePlayer {
                    MyBoard(state: state, me: me)
                        .frame(maxHeight: .infinity)
                    OffBoardSelectables(state: state)
                    RecapStrip()
                    HandView(me: me)
                }
            }
            .padding(Metric.space("table.edge", 10))
            Sidebar(state: state)
                .frame(width: Metric.size("sidebar.width", 300))
        }
        .background(TableBackground())
        .overlay {
            if engine.flash {
                Rectangle().strokeBorder(Theme.danger, lineWidth: Metric.border("flash", 5)).allowsHitTesting(false)
            }
        }
    }
}

// MARK: panels

struct PanelBox<Content: View>: View {
    var highlighted = false
    /// The playmat under the panel, and whose commander's art it may be.
    var mat: Playmat = .none
    var commander: String?
    @ViewBuilder var content: Content

    var body: some View {
        content
            .padding(Metric.space("seat.panelInset", 8))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .background {
                ZStack {
                    Theme.panel
                    PlaymatBackdrop(mat: mat, commander: commander)
                }
                .clipShape(RoundedRectangle(cornerRadius: Metric.radius("seat.panel", 14), style: .continuous))
                .shadow(color: highlighted ? Theme.accent.opacity(0.35) : Theme.shade(.medium), radius: Metric.size("surface.panel.shadow", 10), y: highlighted ? 0 : Metric.size("surface.panel.shadowY", 4))
            }
            // whose turn it is: the accent around their side of the table
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("seat.panel", 14), style: .continuous)
                .strokeBorder(highlighted ? AnyShapeStyle(Theme.accentInk) : AnyShapeStyle(LinearGradient(colors: [Theme.wash(.medium), Theme.wash(.faint)], startPoint: .top, endPoint: .bottom)),
                              lineWidth: highlighted ? Metric.border("seat.panelLit", 2) : Metric.border("panelEdge", 1)))
    }
}

struct PlayerHeader: View {
    @EnvironmentObject var engine: Engine
    let state: GameState
    let player: PlayerState

    private var selectable: Bool { state.prompt.selectablePlayers.contains(player.id) }
    /// The opponent my next declared attacker will go at.
    private var attackTarget: Bool { state.declaringAttackers && state.prompt.chosenPlayers.contains(player.id) }
    /// Picked in a prompt that lets me choose players (proliferate, "any number of target players").
    private var picked: Bool { !state.declaringAttackers && state.prompt.chosenPlayers.contains(player.id) }
    private var canBeAttacked: Bool { state.declaringAttackers && player.id != state.me && !player.lost }
    private var incoming: Int { state.combat.filter { $0.defenderPlayer == player.id }.count }
    private var edge: Color { attackTarget ? Theme.danger : picked ? Theme.chosen : selectable || canBeAttacked ? Theme.selectable : .clear }
    /// The game is asking me something: no opponent is "thinking", whatever the priority flags say.
    private var waitingForMe: Bool {
        let p = state.prompt
        return !engine.asks.isEmpty || state.mePlayer?.hasPriority == true || !p.selectableCards.isEmpty || !p.selectablePlayers.isEmpty
            || !p.selectableStack.isEmpty || state.declaringAttackers || state.declaringBlockers
    }
    /// Commander damage this player has taken, one entry per dealing commander.
    private var commanderDamageToMe: [CommanderDamage] { state.commanderDamage(to: player) }

    /// The card keeping this player in a game they would otherwise be out of by now.
    private var keptIn: Shield? {
        guard state.wouldBeOut(player) != nil else { return nil }
        let shields = player.shields ?? []
        return shields.first { $0.kind == "cantLose" } ?? (player.life <= 0 ? shields.first { $0.kind == "zeroLife" } : nil)
    }

    var body: some View {
        HStack(spacing: Metric.space("seat.lifeGap", 8)) {
            // A lifegain deck reaches four and five digits. My own bar is 210 points wide: at full size "1,000" took
            // the room of the counts beside it, and their numbers were squeezed away.
            let digits = String(abs(player.life)).count
            Text("\(player.life)")
                .font(.system(size: digits <= 3 ? Metric.font("seat.life", 24) : digits == 4 ? Metric.font("seat.lifeFourDigits", 18) : Metric.font("seat.lifeFiveDigits", 13), weight: .bold, design: .rounded))
                .foregroundStyle(player.lost ? Theme.dim : keptIn != nil ? Theme.chosen : Theme.ink)
                .lineLimit(1)
                .fixedSize()
                .frame(minWidth: Metric.size("seat.lifeMin", 38))
                .overlay(alignment: .center) { PlayerAnimations(player: player.id) }
                .zIndex(1)
                .help(keptIn.map { state.shieldSentence($0, for: player) } ?? "")
            VStack(alignment: .leading, spacing: Metric.space("seat.rows", 1)) {
                HStack(spacing: Metric.space("seat.nameRow", 5)) {
                    Text(player.name)
                        .font(.system(size: Metric.font("seat.name", 14), weight: .semibold))
                        .foregroundStyle(Theme.ink)
                        .lineLimit(1)
                    if state.activePlayer == player.id {
                        Text("TURN").font(.system(size: Metric.font("seat.badge", 10), weight: .heavy)).foregroundStyle(Theme.onAccent)
                            .padding(.horizontal, Metric.space("seat.badgeX", 4)).padding(.vertical, Metric.space("seat.badgeY", 1))
                            .background(Capsule().fill(Theme.accent))
                    }
                    if player.hasPriority {
                        if player.ai, !player.lost, !state.gameOver, !waitingForMe {
                            ThinkingMark()
                        } else {
                            Circle().fill(Theme.selectable).frame(width: Metric.size("seat.priorityDot", 7), height: Metric.size("seat.priorityDot", 7)).help("Has priority")
                        }
                    }
                    if player.lost && state.lossLabel(player) == nil {
                        Text("OUT").font(.system(size: Metric.font("seat.badge", 10), weight: .heavy)).foregroundStyle(Theme.danger)
                    }
                    if attackTarget {
                        Text("ATTACKING").font(.system(size: Metric.font("seat.badge", 10), weight: .heavy)).foregroundStyle(.white)
                            .padding(.horizontal, Metric.space("seat.badgeX", 4)).padding(.vertical, Metric.space("seat.badgeY", 1))
                            .background(Capsule().fill(Theme.danger))
                    }
                    if picked {
                        Text("CHOSEN").font(.system(size: Metric.font("seat.badge", 10), weight: .heavy)).foregroundStyle(.black)
                            .padding(.horizontal, Metric.space("seat.badgeX", 4)).padding(.vertical, Metric.space("seat.badgeY", 1))
                            .background(Capsule().fill(Theme.chosen))
                    }
                    if incoming > 0 {
                        Label("\(incoming)", systemImage: "bolt.fill")
                            .font(.system(size: Metric.font("seat.incoming", 11), weight: .bold)).foregroundStyle(Theme.danger)
                            .labelStyle(.titleAndIcon)
                            .help("\(incoming) attacking creature\(incoming == 1 ? "" : "s") coming at \(player.name)")
                    }
                }
                if player.lost, let why = state.lossLabel(player) {
                    // on a line of its own: beside the name there is no room for both in an opponent's panel
                    Text("OUT · \(why)")
                        .font(.system(size: Metric.font("seat.status", 11), weight: .heavy)).foregroundStyle(Theme.danger)
                        .lineLimit(1)
                        .help(state.lossSentence(player) ?? "")
                }
                if !player.lost {
                    ForEach(["cantLose", "zeroLife", "rescue", "lifeFloor", "cantWin"], id: \.self) { kind in
                        let of = (player.shields ?? []).filter { $0.kind == kind }
                        if !of.isEmpty { ShieldChip(state: state, player: player, kind: kind, shields: of) }
                    }
                }
                HStack(spacing: Metric.space("seat.counts", 8)) {
                    Label("\(player.handCount)", systemImage: "rectangle.portrait.on.rectangle.portrait.fill").help("Cards in hand")
                    LibraryCount(count: player.libraryCount, victim: player.id == state.me ? "you" : player.name, out: player.lost)
                    ZoneButton(title: "Graveyard", icon: "leaf.fill", cards: player.graveyard)
                    ZoneButton(title: "Exile", icon: "circle.dashed", cards: player.exile)
                }
                .lineLimit(1)
                .fixedSize()
                .font(.system(size: Metric.font("seat.counts", 12), weight: .medium).monospacedDigit())
                .foregroundStyle(Theme.ink.opacity(0.8))
                .labelStyle(ZoneCountStyle())
                if player.libraryCount == 0, !player.lost {
                    // a line of its own: the count above is one small number among four
                    // Jace, Wielder of Mysteries and Laboratory Maniac turn that draw into a win
                    let wins = (player.shields ?? []).first { $0.kind == "drawWins" }
                    let who = player.id == state.me ? "you" : player.name
                    let tip = wins.map { "\(who == "you" ? "Your" : who + "'s") library is empty: the next card \(who == "you" ? "you" : "they") would draw wins \(who == "you" ? "you" : "them") the game instead (\($0.source))." }
                        ?? LibraryCount.sentence(0, victim: who)
                    // the card's name is in the tooltip: with it the line was wider than my 210-point bar
                    Text(wins != nil ? "NO LIBRARY · next draw wins" : "NO LIBRARY · out at next draw")
                        .font(.system(size: Metric.font("seat.status", 11), weight: .heavy)).foregroundStyle(wins != nil ? .black : .white)
                        .lineLimit(1).fixedSize()
                        .padding(.horizontal, Metric.space("seat.statusX", 5)).padding(.vertical, Metric.space("seat.statusY", 1))
                        .background(Capsule().fill(wins != nil ? Theme.actionable : Theme.danger))
                        .help(tip)
                        .accessibilityLabel(Text(tip))
                }
                if !player.counters.isEmpty {
                    // a row of its own: my own bar is 210 points wide, and one more item in the row above squeezed
                    // every number in it (hand, library, the counters themselves) down to nothing
                    HStack(spacing: Metric.space("seat.counters", 8)) {
                        if let energy = player.counters["Energy"] {
                            // a resource, not a threat: its own chip instead of the red of poison and the like
                            Label("\(energy)", systemImage: "bolt.circle.fill")
                                .font(.system(size: Metric.font("seat.counters", 11), weight: .bold)).foregroundStyle(Theme.selectable)
                                .help("\(energy) energy counter\(energy == 1 ? "" : "s") ({E})")
                                .accessibilityLabel(Text("\(energy) energy"))
                        }
                        if let poison = player.counters["Poison"] {
                            PoisonChip(amount: poison, victim: player.id == state.me ? "you" : player.name, out: player.lost)
                        }
                        ForEach(player.counters.filter { $0.key != "Energy" && $0.key != "Poison" }.sorted(by: { $0.key < $1.key }), id: \.key) { k, v in
                            Text("\(v) \(k)").foregroundStyle(Theme.danger)
                        }
                    }
                    .font(.system(size: Metric.font("seat.counters", 11)))
                    .labelStyle(.titleAndIcon)
                    .lineLimit(1)
                    .fixedSize()
                }
                if !player.lost, !player.floating.isEmpty || player.manaOutlasts {
                    ManaPoolChip(player: player, you: player.id == state.me)
                }
                if !commanderDamageToMe.isEmpty {
                    // a row of its own: with two or three commanders at the table it would push the counts above off the bar
                    HStack(spacing: Metric.space("seat.commanderDamage", 5)) {
                        ForEach(commanderDamageToMe) { CommanderDamageChip(damage: $0, victim: player.id == state.me ? "you" : player.name, out: player.lost) }
                    }
                }
            }
            Spacer(minLength: 0)
        }
        .padding(Metric.space("seat.nameBarInset", 6))
        .overlay { PoisonAnimations(player: player.id) }
        .background(RoundedRectangle(cornerRadius: Metric.radius("seat.nameBar", 8)).fill(attackTarget ? Theme.danger.opacity(0.18) : picked ? Theme.chosen.opacity(0.22) : selectable ? Theme.selectable.opacity(0.18) : .clear))
        .overlay(RoundedRectangle(cornerRadius: Metric.radius("seat.nameBar", 8)).strokeBorder(edge, style: StrokeStyle(lineWidth: Metric.border("seat.nameBar", 2), dash: attackTarget || selectable || picked ? [] : [4, 3])))
        .help(canBeAttacked ? "Click to aim your next attackers at \(player.name)" : "")
        .contentShape(Rectangle())
        .onTapGesture { engine.click(player: player.id) }
        .accessibilityLabel(Text("\(player.name), \(player.life) life"))
    }
}

/// The priority dot of an opponent the game is waiting for: it pulses, and after a few seconds says "thinking…", so a
/// pause has a reason. It starts over each time priority comes to that player.
struct ThinkingMark: View {
    @ObservedObject private var anim = Animations.shared
    @State private var dim = false
    @State private var long = false

    var body: some View {
        HStack(spacing: Metric.space("seat.thinking", 4)) {
            Circle().fill(Theme.selectable)
                .frame(width: Metric.size("seat.priorityDot", 7), height: Metric.size("seat.priorityDot", 7))
                .opacity(dim ? 0.3 : 1)
            if long {
                Text("thinking…").font(.system(size: Metric.font("seat.thinking", 11), weight: .medium)).foregroundStyle(Theme.selectable)
                    .lineLimit(1).fixedSize()
                    .transition(.opacity)
            }
        }
        .help("Has priority")
        .accessibilityLabel(Text(long ? "Thinking" : "Has priority"))
        .onAppear {
            if anim.enabled {
                withAnimation(.easeInOut(duration: Metric.time("seat.thinking.pulse", 0.7)).repeatForever(autoreverses: true)) { dim = true }
            }
        }
        .task {
            try? await Task.sleep(nanoseconds: UInt64(Metric.time("seat.thinking.after", 3) * 1_000_000_000))
            if !Task.isCancelled { withAnimation(.easeOut(duration: 0.2)) { long = true } }
        }
    }
}

/// One line of a name bar for the cards that keep the player in the game ("Can't lose · Platinum Angel"), or from
/// winning it. Filled in once they are the only thing keeping the player in: at 0 or less life, ten poison, 21
/// commander damage. All the cards of one kind share a line, so four Platinum Angels do not fill the bar.
/// A player's floating (unspent) mana in their name bar, and what the end of the step does to it. With a card that
/// keeps or converts unspent mana around, the rule is shown even while the pool is empty.
struct ManaPoolChip: View {
    let player: PlayerState
    let you: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("manaPool.rows", 1)) {
            if !player.floating.isEmpty {
                HStack(spacing: Metric.space("manaPool.items", 5)) {
                    Text("MANA").font(.system(size: Metric.font("manaPool.label", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                    ForEach(player.floating, id: \.type) { m in
                        HStack(spacing: Metric.space("manaPool.count", 1.5)) {
                            ManaCostView(symbols: [m.type], size: Metric.size("mana.pool", 13))
                            Text("\(m.count)").font(.system(size: Metric.font("manaPool.count", 11), weight: .bold)).foregroundStyle(Theme.ink)
                        }
                    }
                }
                .lineLimit(1)
                .fixedSize()
            }
            if let line = player.floating.isEmpty ? player.manaRule : player.manaFate {
                HStack(alignment: .firstTextBaseline, spacing: Metric.space("manaPool.rule", 3)) {
                    Image(systemName: line.contains("becomes colorless") ? "arrow.triangle.2.circlepath" : "pin.fill")
                    Text(line).lineLimit(3).fixedSize(horizontal: false, vertical: true)
                }
                .font(.system(size: Metric.font("manaPool.rule", 10), weight: .semibold))
                .foregroundStyle(player.floating.isEmpty ? Theme.dim : Theme.selectable)
            }
        }
        .help(player.manaSentence(you: you))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text(player.manaSentence(you: you)))
    }
}

struct ShieldChip: View {
    let state: GameState
    let player: PlayerState
    let kind: String
    let shields: [Shield]

    /// The player would be out by now without these cards.
    private var holding: Bool {
        guard state.wouldBeOut(player) != nil else { return false }
        return kind == "cantLose" || (kind == "zeroLife" && player.life <= 0)
    }
    private var words: String {
        switch kind {
        case "cantLose": return holding ? "KEPT IN BY" : "Can't lose ·"
        case "zeroLife": return holding ? "KEPT IN BY" : "No loss at 0 life ·"
        case "rescue": return "One rescue ·"
        case "lifeFloor": return "Damage stops at 1 ·"
        case "cantWin": return "Can't win ·"
        default: return kind
        }
    }
    /// "Platinum Angel (yours)", or for several cards their names, each once.
    private var sources: String {
        if shields.count == 1 { return state.shieldSource(shields[0], for: player) }
        var names: [String] = []
        for s in shields where !names.contains(s.source) { names.append(s.source) }
        return names.map { n in
            let count = shields.filter { $0.source == n }.count
            return count > 1 ? "\(count) × \(n)" : n
        }.joined(separator: ", ")
    }
    private var tip: String { shields.map { state.shieldSentence($0, for: player) }.joined(separator: "\n") }
    private var tint: Color { kind == "cantWin" ? Theme.selectable : Theme.chosen }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Metric.space("shield.icon", 3)) {
            Image(systemName: kind == "cantWin" ? "nosign" : "shield.lefthalf.filled")
            // up to three lines: my own bar is narrow, and the card's name is the point of the line
            Text("\(words) \(sources)")
                .lineLimit(3)
                .fixedSize(horizontal: false, vertical: true)
        }
        .font(.system(size: Metric.font("shield.line", 11), weight: holding ? .heavy : .semibold))
        .foregroundStyle(holding ? Color.black : tint)
        .padding(.horizontal, holding ? Metric.space("shield.pillX", 5) : 0)
        .padding(.vertical, holding ? Metric.space("shield.pillY", 1) : 0)
        .background(RoundedRectangle(cornerRadius: Metric.radius("shield.pill", 6)).fill(holding ? tint : .clear))
        .help(tip)
        .accessibilityLabel(Text(tip))
    }
}

/// "⚔ 7" for commander damage taken from one commander; from 15 on it is filled in and counts against 21.
struct CommanderDamageChip: View {
    let damage: CommanderDamage
    /// "you" or the player's name, for the tooltip.
    let victim: String
    var out = false

    private var warn: Bool { damage.close && !out }
    private var tip: String {
        let left = CommanderDamage.lethal - damage.amount
        let have = victim == "you" ? "You have" : "\(victim) has"
        let head = "\(have) taken \(damage.amount) commander damage from \(damage.source)."
        if left <= 0 { return head }
        return head + " \(left) more from that commander and \(victim == "you" ? "you are" : "they are") out."
    }

    var body: some View {
        Text(damage.close ? "⚔ \(damage.amount)/\(CommanderDamage.lethal)" : "⚔ \(damage.amount)")
            .font(.system(size: Metric.font("seat.commanderDamage", 11), weight: damage.close ? .heavy : .semibold))
            .monospacedDigit()
            .lineLimit(1)
            .fixedSize()
            .foregroundStyle(warn ? Color.white : Theme.danger)
            .padding(.horizontal, damage.close ? Metric.space("seat.chipX", 5) : 0)
            .padding(.vertical, damage.close ? Metric.space("seat.chipY", 1) : 0)
            .background(Capsule().fill(warn ? Theme.danger : .clear))
            .overlay(Capsule().strokeBorder(damage.close && !warn ? Theme.danger : .clear, lineWidth: Metric.border("seat.chip", 1)))
            .help(tip)
            .accessibilityLabel(Text(tip))
    }
}

/// "☠ 3 poison" in a name bar; from 7 on it is filled in and counts against the ten that put a player out.
struct PoisonChip: View {
    let amount: Int
    /// "you" or the player's name, for the tooltip.
    let victim: String
    var out = false

    static let lethal = 10
    /// From here on the count is drawn as a warning.
    static let warnAt = 7
    private var close: Bool { amount >= Self.warnAt }
    private var warn: Bool { close && !out }
    private var tip: String {
        let left = Self.lethal - amount
        let head = "\(victim == "you" ? "You have" : "\(victim) has") \(amount) poison counter\(amount == 1 ? "" : "s")."
        if left <= 0 { return head }
        return head + " \(left) more and \(victim == "you" ? "you are" : "they are") out. Poison counters do not go away."
    }

    var body: some View {
        Text(close ? "☠ \(amount)/\(Self.lethal) poison" : "☠ \(amount) poison")
            .font(.system(size: Metric.font("seat.poison", 11), weight: close ? .heavy : .semibold))
            .monospacedDigit()
            .lineLimit(1)
            .fixedSize()
            .foregroundStyle(warn ? Color.white : Theme.danger)
            .padding(.horizontal, close ? Metric.space("seat.chipX", 5) : 0)
            .padding(.vertical, close ? Metric.space("seat.chipY", 1) : 0)
            .background(Capsule().fill(warn ? Theme.danger : .clear))
            .overlay(Capsule().strokeBorder(close && !warn ? Theme.danger : .clear, lineWidth: Metric.border("seat.chip", 1)))
            .help(tip)
            .accessibilityLabel(Text(tip))
    }
}

/// The library count in a name bar. Yellow from ten cards down, red from three: a player with no cards left is out
/// the next time they would draw.
struct LibraryCount: View {
    let count: Int
    /// "you" or the player's name, for the tooltip.
    let victim: String
    var out = false

    static let lowAt = 10
    static let criticalAt = 3
    static func sentence(_ count: Int, victim: String) -> String {
        let you = victim == "you"
        if count == 0 { return "\(you ? "Your" : "\(victim)'s") library is empty: \(you ? "you are" : "they are") out the next time \(you ? "you" : "they") would draw a card." }
        let head = "\(count) card\(count == 1 ? "" : "s") in \(you ? "your" : "\(victim)'s") library."
        return count <= lowAt ? head + " With none left, \(you ? "you are" : "they are") out at \(you ? "your" : "their") next draw." : head
    }
    private var tint: Color? { out || count > Self.lowAt ? nil : count <= Self.criticalAt ? Theme.danger : Theme.selectable }

    var body: some View {
        let tip = out ? "Cards in library" : Self.sentence(count, victim: victim)
        Label("\(count)", systemImage: tint == nil ? "square.stack.3d.up.fill" : "square.stack.3d.up.trianglebadge.exclamationmark")
            .fontWeight(tint == nil ? .medium : .heavy)
            .foregroundStyle(tint ?? Theme.ink.opacity(0.8))
            .help(tip)
            .accessibilityLabel(Text(tip))
    }
}

/// A zone's count: the mark dimmer than the number, close together.
struct ZoneCountStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: Metric.space("seat.countGap", 3)) {
            configuration.icon.opacity(0.65)
            configuration.title
        }
    }
}

struct ZoneButton: View {
    let title: String
    let icon: String
    let cards: [Card]
    @State private var open = false
    @State private var arrived = false
    @EnvironmentObject var engine: Engine

    var body: some View {
        Button {
            open.toggle()
        } label: {
            Label("\(cards.count)", systemImage: icon)
                // a card has just arrived: the count lights up for a moment
                .foregroundStyle(arrived ? Theme.accentInk : Theme.ink.opacity(0.8))
                .scaleEffect(arrived ? 1.25 : 1)
        }
        .buttonStyle(.plain)
        .disabled(cards.isEmpty)
        .help("\(title), newest first")
        .onChange(of: cards.count) { was, now in
            guard now > was else { return }
            withAnimation(.spring(response: Metric.time("zone.arrive.response", 0.25), dampingFraction: 0.5)) { arrived = true }
            DispatchQueue.main.asyncAfter(deadline: .now() + Metric.time("zone.arrive.hold", 0.9)) {
                withAnimation(.easeOut(duration: 0.3)) { arrived = false }
            }
        }
        .popover(isPresented: $open) {
            ScrollView {
                FlowLayout(spacing: Metric.space("zone.cards", 6)) {
                    // the engine lists a zone oldest first; what just went there is what is looked for
                    ForEach(cards.reversed()) { CardTile(card: $0) }
                }
                .padding(Metric.space("zone.inset", 10))
            }
            .frame(width: Metric.size("zone.width", 420), height: Metric.size("zone.height", 260))
            .background(Theme.panel)
            .environment(\.previewSpace, nil)   // a popover is its own small window: no room for a whole card
            .onAppear { engine.popovers += 1 }
            .onDisappear { engine.popovers -= 1 }
            .onExitCommand { open = false }
        }
    }
}

/// One player's permanents in three rows: creatures, then artifacts, enchantments and the rest, then lands.
/// Auras and equipment are not given a place of their own: they sit behind the card they are attached to.
struct Battlefield: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var tiles = TileSettings.shared
    @AppStorage("pilePermanents") private var pile = true
    let cards: [Card]
    /// Keep all three rows at card height even when empty (my own board), so cards do not jump between rows' places.
    var fixedRows = false

    var body: some View {
        let (rows, attached) = layout()
        ScrollView {
            VStack(alignment: .leading, spacing: Metric.space("board.rows", 5)) {
                ForEach(0..<3, id: \.self) { i in
                    if fixedRows || !rows[i].isEmpty {
                        if i > 0 && (fixedRows || rows[..<i].contains { !$0.isEmpty }) {
                            Rectangle().fill(Theme.panelEdge.opacity(0.6)).frame(height: Metric.size("board.divider", 1))
                        }
                        FlowLayout(spacing: Metric.space("board.cards", 5)) {
                            // the same permanent many times over is one pile with a count (Piles)
                            ForEach(pile ? Piles.group(rows[i], attached: attached, state: engine.state) : rows[i].map { [$0] }, id: \.first!.id) { cards in
                                if cards.count > 1 {
                                    PileView(cards: cards)
                                } else {
                                    CardStack(card: cards[0], attached: attached[cards[0].id] ?? [])
                                }
                            }
                        }
                        .frame(maxWidth: .infinity, minHeight: fixedRows ? tiles.style.size(large: false).height : 0, alignment: .topLeading)
                    }
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.top, Metric.space("board.top", 4))
        }
    }
}

extension Battlefield {
    /// The three rows, and for each card in them everything attached to it.
    fileprivate func layout() -> (rows: [[Card]], attached: [Int: [Card]]) {
        // Whatever is attached to one of these cards counts, whoever controls it (an opponent's Pacifism on my creature).
        let everything = engine.state?.players.flatMap(\.battlefield) ?? cards
        let onBoard = Set(everything.map(\.id))
        let direct = Dictionary(grouping: everything.filter { $0.attachedTo != nil }, by: { $0.attachedTo! })
        // An aura can sit on another aura (Estrid's masks): the whole chain is drawn with the card at its root.
        func chain(_ id: Int, _ depth: Int = 0) -> [Card] {
            depth > 8 ? [] : (direct[id] ?? []).flatMap { [$0] + chain($0.id, depth + 1) }
        }
        // A card of mine attached to a card on any battlefield is drawn there, with its host.
        let free = cards.filter { !($0.attachedTo.map(onBoard.contains) ?? false) }
        let rows = [free.filter { $0.isCreature },
                    free.filter { !$0.isLand && !$0.isCreature },
                    free.filter { $0.isLand && !$0.isCreature }]
        return (rows, Dictionary(uniqueKeysWithValues: free.map { ($0.id, chain($0.id)) }))
    }
}

/// A permanent with what is attached to it: each aura or equipment shows its name strip above the card it is on.
struct CardStack: View {
    @ObservedObject private var tiles = TileSettings.shared
    let card: Card
    let attached: [Card]
    private var strip: CGFloat { tiles.style.strip }

    /// Card tiles are slightly see-through; in a stack the card underneath must not show through.
    private func solid(_ c: Card, strip: Bool = false) -> some View {
        CardTile(card: c, nameLines: strip ? 1 : 2).background(RoundedRectangle(cornerRadius: tiles.style.corner).fill(Theme.panel))
    }

    var body: some View {
        if attached.isEmpty {
            CardTile(card: card)
        } else {
            ZStack(alignment: .top) {
                ForEach(Array(attached.enumerated()), id: \.element.id) { i, a in
                    solid(a, strip: true).padding(.top, CGFloat(i) * strip)
                }
                solid(card).padding(.top, CGFloat(attached.count) * strip)
            }
        }
    }
}

struct OpponentPanel: View {
    let state: GameState
    let player: PlayerState
    @ObservedObject private var mats = PlaymatSettings.shared

    var body: some View {
        PanelBox(highlighted: state.activePlayer == player.id, mat: mats.mat(for: player, in: state),
                 commander: player.commanders.first?.name) {
            VStack(alignment: .leading, spacing: Metric.space("opponent.rows", 4)) {
                PlayerHeader(state: state, player: player)
                if !state.commandShown(player).isEmpty {
                    HStack(alignment: .center, spacing: Metric.space("commandZone.cards", 6)) {
                        Text("COMMAND\nZONE").font(.system(size: Metric.font("commandZone.opponent", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                        ForEach(state.commandShown(player)) { CardTile(card: $0) }
                    }
                    .padding(Metric.space("commandZone.inset", 4))
                    .background(RoundedRectangle(cornerRadius: Metric.radius("commandZone.corner", 8)).fill(Theme.shade(.soft)))
                }
                Battlefield(cards: player.battlefield)
            }
        }
        .opacity(player.lost ? 0.45 : 1)
        .overlay(alignment: .topTrailing) { EmoteBubble(player: player.id).padding(Metric.space("emote.opponentInset", 10)) }
    }
}

struct MyBoard: View {
    let state: GameState
    let me: PlayerState
    @ObservedObject private var mats = PlaymatSettings.shared

    var body: some View {
        PanelBox(highlighted: state.activePlayer == me.id, mat: mats.mat(for: me, in: state),
                 commander: me.commanders.first?.name) {
            HStack(alignment: .top, spacing: Metric.space("myBoard.columns", 10)) {
                VStack(alignment: .leading, spacing: Metric.space("myBoard.rows", 6)) {
                    PlayerHeader(state: state, player: me)
                    if !state.commandShown(me).isEmpty {
                        Text("COMMAND ZONE").font(.system(size: Metric.font("commandZone.mine", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                        ForEach(state.commandShown(me)) { CardTile(card: $0, large: true) }
                    }
                    Spacer(minLength: 0)
                    if !state.gameOver { EmoteButton(state: state) }
                }
                .frame(width: Metric.size("myBoard.seatWidth", 210))
                .overlay(alignment: .topTrailing) { EmoteBubble(player: me.id).offset(x: Metric.size("emote.mineOffsetX", 10), y: -Metric.size("emote.mineOffsetY", 4)) }
                Battlefield(cards: me.battlefield, fixedRows: true)
            }
        }
    }
}

struct HandView: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var tiles = TileSettings.shared
    let me: PlayerState

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(.horizontal) {
                HStack(spacing: Metric.space("hand.cards", 6)) {
                    // the card under the pointer is shown whole above the hand, at once (CardPreview)
                    ForEach(me.hand) { CardTile(card: $0, large: true, preview: .instant).id($0.id) }
                }
                .padding(.horizontal, Metric.space("hand.x", 4))
                .padding(.vertical, Metric.space("hand.y", 6))
            }
            // the arrow keys walk the hand (GameKeys): keep the card they are on in view
            .onChange(of: engine.handCursor) { _, id in
                if let id { proxy.scrollTo(id) }
            }
        }
        .frame(height: tiles.style.size(large: true).height + Metric.size("hand.chrome", 18))
        .background(RoundedRectangle(cornerRadius: Metric.radius("hand.corner", 10)).fill(Theme.shade(.soft)))
    }
}

/// Cards the prompt lets you pick that are not on the table (graveyards, exile): shown in a strip so they can be clicked.
struct OffBoardSelectables: View {
    @ObservedObject private var tiles = TileSettings.shared
    let state: GameState

    var body: some View {
        let wanted = Set(state.prompt.selectableCards).union(state.prompt.actionableCards)
        let onBoard = Set(state.players.flatMap { $0.battlefield + $0.command + $0.hand }.map(\.id))
        let elsewhere = state.players.flatMap { $0.graveyard + $0.exile }.filter { wanted.contains($0.id) && !onBoard.contains($0.id) }
        if !elsewhere.isEmpty {
            HStack(spacing: Metric.space("offBoard.gap", 6)) {
                Text("GRAVEYARD\n& EXILE").font(.system(size: Metric.font("offBoard.label", 11), weight: .heavy)).foregroundStyle(Theme.selectable)
                ScrollView(.horizontal) {
                    HStack(spacing: Metric.space("offBoard.cards", 5)) { ForEach(elsewhere) { CardTile(card: $0) } }.padding(Metric.space("offBoard.inset", 4))
                }
            }
            .frame(height: tiles.style.size(large: false).height + Metric.size("offBoard.chrome", 14))
        }
    }
}

struct TurnStrip: View {
    @EnvironmentObject var engine: Engine
    let state: GameState
    @State private var editingStops = false

    static let parts: [(label: String, keys: [String])] = [
        ("Beginning", ["UNTAP", "UPKEEP", "DRAW"]), ("Main 1", ["MAIN1"]),
        ("Combat", ["COMBAT_BEGIN", "COMBAT_DECLARE_ATTACKERS", "COMBAT_DECLARE_BLOCKERS", "COMBAT_FIRST_STRIKE_DAMAGE", "COMBAT_DAMAGE", "COMBAT_END"]),
        ("Main 2", ["MAIN2"]), ("End", ["END_OF_TURN", "CLEANUP"]),
    ]

    /// One step or part: the accent when the turn is there, a gold mark under it when the game stops there for you.
    private func step(_ label: String, current: Bool, stops: Bool) -> some View {
        Text(label)
            .font(.system(size: Metric.font("turnStrip.phase", 11), weight: current ? .bold : .medium))
            .foregroundStyle(current ? Theme.onAccent : stops ? Theme.ink : Theme.dim)
            .padding(.horizontal, Metric.space("turnStrip.phaseX", 6))
            .padding(.vertical, Metric.space("turnStrip.phaseY", 2))
            .background(Capsule().fill(current ? Theme.accent : .clear))
            .overlay(alignment: .bottom) {
                if stops && !current { Capsule().fill(Theme.selectable).frame(width: Metric.size("turnStrip.stopMarkWidth", 12), height: Metric.size("turnStrip.stopMarkHeight", 2)) }
            }
    }

    var body: some View {
        HStack(spacing: Metric.space("turnStrip.items", 4)) {
            Text("Turn \(state.turn)")
                .font(.system(size: Metric.font("turnStrip.turn", 13), weight: .semibold))
                .foregroundStyle(Theme.ink)
            Text(state.player(state.activePlayer)?.name ?? "")
                .font(.system(size: Metric.font("turnStrip.player", 12)))
                .foregroundStyle(Theme.dim)
                .lineLimit(1)
            Spacer(minLength: Metric.space("turnStrip.spacer", 6))
            // the turn's five parts; the part the turn is in opens up to show its steps
            ForEach(Array(Self.parts.enumerated()), id: \.offset) { i, part in
                if i > 0 {
                    Image(systemName: "chevron.compact.right").font(.system(size: Metric.font("turnStrip.arrow", 11))).foregroundStyle(Theme.dim.opacity(0.5))
                }
                let here = part.keys.contains(state.phase ?? "")
                let stopped = (state.activePlayer == state.me ? engine.myStops : engine.theirStops)
                if here && part.keys.count > 1 {
                    HStack(spacing: Metric.space("turnStrip.steps", 2)) {
                        Text(part.label.uppercased()).font(.system(size: Metric.font("turnStrip.part", 10), weight: .heavy)).tracking(0.5).foregroundStyle(Theme.accentInk)
                            .padding(.horizontal, Metric.space("turnStrip.partX", 6))
                        ForEach(phaseOrder.filter { part.keys.contains($0.key) }, id: \.key) { p in
                            step(p.label, current: state.phase == p.key, stops: stopped.contains(p.key))
                        }
                    }
                    .padding(Metric.space("turnStrip.open", 2))
                    .background(Capsule().fill(Theme.accent.opacity(0.18)))
                } else {
                    step(part.label, current: here, stops: part.keys.contains { stopped.contains($0) })
                }
            }
            Button {
                editingStops.toggle()
            } label: {
                Label("Stops", systemImage: "hand.raised")
            }
            .buttonStyle(.plain)
            .font(.system(size: Metric.font("turnStrip.stops", 11), weight: .medium))
            .foregroundStyle(Theme.ink)
            .padding(.leading, Metric.space("turnStrip.stopsLead", 6))
            .help("Choose the steps where the game waits for you")
            .popover(isPresented: $editingStops, arrowEdge: .bottom) {
                StopsEditor()
                    .onAppear { engine.popovers += 1 }
                    .onDisappear { engine.popovers -= 1 }
                    .onExitCommand { editingStops = false }
            }
        }
        .padding(.horizontal, Metric.space("turnStrip.x", 8))
        .frame(height: Metric.size("turnStrip.height", 28))
        .background(Capsule().fill(Theme.shade(.soft)))
        .overlay(Capsule().strokeBorder(Theme.wash(.soft), lineWidth: Metric.border("panelEdge", 1)))
    }
}

// MARK: sidebar

struct Sidebar: View {
    @EnvironmentObject var engine: Engine
    let state: GameState

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("sidebar.sections", 10)) {
            SideCard {
                CardInspector(card: engine.inspected)
                    .frame(maxWidth: .infinity)
            }
            if state.planechase != nil {
                SideCard { PlanePanel(state: state) }
            }
            // what the game is asking, with what it is about above it: the one place to act
            SideCard(lit: true) {
                VStack(alignment: .leading, spacing: Metric.space("sidebar.action", 10)) {
                    CombatList(state: state)
                    StackView(state: state)
                    PromptView(state: state)
                }
            }
            SideCard(title: "Log") { LogView() }
                .overlay(alignment: .topTrailing) { LogFilterButton().padding(Metric.space("sidebar.cardInset", 12)) }
                .frame(maxHeight: .infinity)
        }
        .padding(Metric.space("sidebar.inset", 10))
        .frame(maxHeight: .infinity, alignment: .top)
        .background(Theme.shade(.soft).ignoresSafeArea())
        .overlay(alignment: .leading) { Rectangle().fill(Theme.wash(.faint)).frame(width: Metric.border("panelEdge", 1)).ignoresSafeArea() }
    }
}

/// One block of the side column, on its own card; `lit` is the block that wants an answer.
struct SideCard<Content: View>: View {
    var title = ""
    var lit = false
    @ViewBuilder var content: Content

    var body: some View {
        let radius = Metric.radius("sidebar.card", 12)
        VStack(alignment: .leading, spacing: Metric.space("sidebar.cardTitle", 8)) {
            if !title.isEmpty {
                Text(title.uppercased()).font(.system(size: Metric.font("sidebar.heading", 11), weight: .semibold)).tracking(0.6).foregroundStyle(Theme.dim)
            }
            content
        }
        .padding(Metric.space("sidebar.cardInset", 12))
        .frame(maxWidth: .infinity, alignment: .topLeading)
        .surface(.panel, radius: radius)
        .overlay {
            if lit {
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .strokeBorder(LinearGradient(colors: [Theme.accentInk.opacity(0.9), Theme.accent.opacity(0.35)], startPoint: .top, endPoint: .bottom),
                                  lineWidth: Metric.border("sidebar.cardLit", 1.5))
            }
        }
    }
}

struct StackView: View {
    @EnvironmentObject var engine: Engine
    let state: GameState

    var body: some View {
        if !state.stack.isEmpty {
            VStack(alignment: .leading, spacing: Metric.space("stack.items", 4)) {
                Text("STACK").font(.system(size: Metric.font("sidebar.heading", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                ForEach(groups) { group in
                    let item = group.first
                    let selectable = group.ids.contains { state.prompt.selectableStack.contains($0) }
                    VStack(alignment: .leading, spacing: Metric.space("stack.lines", 1)) {
                        HStack(spacing: Metric.space("stack.nameRow", 5)) {
                            Text(item.sourceName ?? "Ability")
                                .font(.system(size: Metric.font("stack.name", 12), weight: .semibold)).foregroundStyle(Theme.ink)
                            if group.ids.count > 1 {
                                Text("×\(group.ids.count)")
                                    .font(.system(size: Metric.font("stack.count", 10), weight: .heavy)).foregroundStyle(Theme.onAccent)
                                    .padding(.horizontal, Metric.space("stack.countX", 5)).padding(.vertical, Metric.space("stack.countY", 1))
                                    .background(Capsule().fill(Theme.accent))
                                    .help("\(group.ids.count) of the same ability, one after another")
                            }
                        }
                        Text(Card.plain(item.text ?? ""))
                            .font(.system(size: Metric.font("stack.text", 11))).foregroundStyle(Theme.dim).lineLimit(3)
                        Text(state.player(item.controller)?.name ?? "")
                            .font(.system(size: Metric.font("stack.controller", 11))).foregroundStyle(Theme.dim.opacity(0.8))
                        let targets = item.targetCards.compactMap { state.card($0)?.name }
                            + item.targetPlayers.compactMap { state.player($0).map { $0.id == state.me ? "you" : $0.name } }
                        if !targets.isEmpty {
                            Text("→ " + targets.joined(separator: ", "))
                                .font(.system(size: Metric.font("stack.targets", 11), weight: .semibold)).foregroundStyle(Theme.selectable).lineLimit(2)
                        }
                    }
                    .padding(Metric.space("stack.inset", 6))
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(RoundedRectangle(cornerRadius: Metric.radius("stack.corner", 6)).fill(Theme.wash(.faint)))
                    .overlay(RoundedRectangle(cornerRadius: Metric.radius("stack.corner", 6)).strokeBorder(selectable ? Theme.selectable : .clear, lineWidth: Metric.border("stack.selectable", 2)))
                    .contentShape(Rectangle())
                    .onTapGesture { engine.click(stack: group.ids.first { state.prompt.selectableStack.contains($0) } ?? item.id) }
                }
            }
        }
    }

    /// Neighbours on the stack that read the same (same source, words, controller and targets) are one row with a count:
    /// six creatures entering beside three Soul Wardens is eighteen rows otherwise, and the prompt below is pushed off the window.
    private struct Group: Identifiable {
        var first: StackItem
        var ids: [Int]
        var id: Int { first.id }
    }

    private var groups: [Group] {
        var out: [Group] = []
        for item in state.stack {
            if let last = out.last?.first, last.sourceName == item.sourceName, last.text == item.text, last.controller == item.controller,
               last.ability == item.ability, last.targetCards == item.targetCards, last.targetPlayers == item.targetPlayers {
                out[out.count - 1].ids.append(item.id)
            } else {
                out.append(Group(first: item, ids: [item.id]))
            }
        }
        return out
    }
}

struct PromptView: View {
    @EnvironmentObject var engine: Engine
    let state: GameState

    var body: some View {
        let prompt = state.prompt
        VStack(alignment: .leading, spacing: Metric.space("prompt.rows", 8)) {
            if let status = Self.status(prompt.message) {
                // the engine's four lines (priority, turn, phase, stack) as a headline and one line under it
                VStack(alignment: .leading, spacing: Metric.space("prompt.status", 3)) {
                    Text(status.title).font(.display(Metric.font("prompt.title", 17), .bold)).foregroundStyle(Theme.ink).lineLimit(1)
                    Text(status.detail).font(.system(size: Metric.font("prompt.detail", 12))).foregroundStyle(Theme.dim).lineLimit(2)
                }
                .frame(maxWidth: .infinity, minHeight: Metric.size("prompt.messageMin", 44), alignment: .topLeading)
                .accessibilityElement(children: .combine)
            } else {
                Text(prompt.message.isEmpty ? "…" : Card.plain(prompt.message))
                    .font(.system(size: Metric.font("prompt.message", 14), weight: .medium))
                    .foregroundStyle(Theme.ink)
                    .frame(maxWidth: .infinity, minHeight: Metric.size("prompt.messageMin", 44), alignment: .topLeading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let why = prompt.autoWhy {
                // Auto is greyed out: say what it could not do, so the mana in the pool is not a puzzle
                Text(Card.plain(why))
                    .font(.system(size: Metric.font("prompt.autoWhy", 11))).foregroundStyle(Theme.selectable)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if let about = prompt.card, !about.faceDown, about.name != "Face-down card" {
                CardTile(card: about, large: true, interactive: false)
            }
            if let me = state.mePlayer, !me.mana.isEmpty {
                HStack(spacing: Metric.space("prompt.mana", 6)) {
                    Text("MANA").font(.system(size: Metric.font("sidebar.heading", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                    ForEach(["W", "U", "B", "R", "G", "C"], id: \.self) { c in
                        if let n = me.mana[c], n > 0 {
                            Button {
                                engine.pay(mana: c)
                            } label: {
                                HStack(spacing: Metric.space("prompt.manaCount", 2)) {
                                    ManaCostView(symbols: [c], size: Metric.size("mana.prompt", 16))
                                    Text("\(n)").font(.system(size: Metric.font("prompt.manaCount", 11), weight: .semibold)).foregroundStyle(Theme.ink)
                                }
                            }
                            .buttonStyle(.plain)
                            .help("Pay with \(c) mana")
                        }
                    }
                }
            }
            if state.declaringAttackers {
                VStack(alignment: .leading, spacing: Metric.space("prompt.aim", 4)) {
                    Text("AIM ATTACKERS AT").font(.system(size: Metric.font("sidebar.heading", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                    FlowLayout(spacing: Metric.space("prompt.aimChips", 5)) {
                        ForEach(state.opponents.filter { !$0.lost }) { opp in
                            let on = prompt.chosenPlayers.contains(opp.id)
                            Button {
                                engine.click(player: opp.id)
                            } label: {
                                Text(opp.name.components(separatedBy: ",").first ?? opp.name)
                                    .font(.system(size: Metric.font("prompt.chip", 11), weight: on ? .bold : .regular))
                                    .lineLimit(1)
                                    .padding(.horizontal, Metric.space("prompt.chipX", 7)).padding(.vertical, Metric.space("prompt.chipY", 3))
                                    .foregroundStyle(on ? .white : Theme.ink)
                                    .background(Capsule().fill(on ? Theme.danger : Theme.wash(.soft)))
                            }
                            .buttonStyle(.plain)
                        }
                        // their planeswalkers can be attacked in their place: one chip each, with its loyalty
                        ForEach(state.attackableWalkers) { walker in
                            let on = state.attackAim?.id == walker.id
                            Button {
                                engine.click(card: walker)
                            } label: {
                                HStack(spacing: Metric.space("prompt.walkerGap", 4)) {
                                    Text(walker.name.components(separatedBy: ",").first ?? walker.name)
                                    Text(walker.loyalty ?? "")
                                        .font(.system(size: Metric.font("prompt.walkerLoyalty", 11), weight: .heavy, design: .rounded))
                                        .padding(.horizontal, Metric.space("prompt.loyaltyX", 4)).padding(.bottom, Metric.space("prompt.loyaltyBottom", 1))
                                        .background(LoyaltyShape().fill(Theme.shade(.strong)))
                                }
                                .font(.system(size: Metric.font("prompt.chip", 11), weight: on ? .bold : .regular))
                                .lineLimit(1)
                                .padding(.horizontal, Metric.space("prompt.chipX", 7)).padding(.vertical, Metric.space("prompt.chipY", 3))
                                .foregroundStyle(on ? .white : Theme.ink)
                                .background(Capsule().fill(on ? Theme.danger : Theme.wash(.soft)))
                                .overlay(Capsule().strokeBorder(on ? Color.clear : Theme.selectable.opacity(0.5), lineWidth: Metric.border("prompt.walkerChip", 1)))
                            }
                            .buttonStyle(.plain)
                            .help("\(walker.name), \(state.player(walker.controller)?.name ?? "an opponent")'s planeswalker with \(walker.loyalty ?? "?") loyalty")
                            .simultaneousGesture(TapGesture().onEnded { engine.inspected = walker })
                        }
                    }
                    Text("Click a creature to attack with it, again to take it back. A planeswalker (dashed edge) can be attacked in place of its controller: click it, or its name here.")
                        .font(.system(size: Metric.font("prompt.howTo", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                }
            } else if state.declaringBlockers {
                let walkers = state.mePlayer?.battlefield.filter { !state.attackers(of: $0).isEmpty } ?? []
                if !walkers.isEmpty {
                    // what the attack is after, before the how-to: the planeswalkers lose loyalty, not I life
                    VStack(alignment: .leading, spacing: Metric.space("prompt.walkers", 2)) {
                        ForEach(walkers) { w in
                            let dmg = state.unblockedDamage(to: w)
                            let left = (Int(w.loyalty ?? "") ?? 0) - dmg
                            Text("⚔ \(w.name) (\(w.loyalty ?? "?") loyalty): \(dmg) unblocked damage, \(left > 0 ? "left with \(left)" : "destroyed")")
                                .font(.system(size: Metric.font("prompt.walkerDamage", 11), weight: .semibold))
                                .foregroundStyle(left > 0 ? Theme.selectable : Theme.danger)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                Text("Click an attacker, then the creatures that block it. Click a blocker again to take it back.")
                    .font(.system(size: Metric.font("prompt.howTo", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            } else if prompt.message.contains("for proliferate") {
                Text("Click the permanents and players (yellow edge) that should get one more of each counter they have; blue is chosen. Nothing is chosen for you: leave out what you do not want to grow, such as your own poison.")
                    .font(.system(size: Metric.font("prompt.howTo", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: Metric.space("prompt.buttons", 8)) {
                if state.mePlayer?.lost == true {
                    // out of the game and watching: nothing to answer, only a way out
                    Button(engine.backTitle) { engine.backToLobby() }.fixedSize()
                    Spacer()
                    Menu {
                        Button("Report a problem…") { engine.reportProblem() }
                    } label: {
                        Image(systemName: "ellipsis.circle")
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                    .accessibilityLabel("More")
                } else {
                    // Return and Escape belong to whatever is on top: a dialog, a popover, an overlay
                    Button { engine.ok() } label: {
                        HStack(spacing: Metric.space("prompt.key", 6)) {
                            Text(prompt.okLabel ?? "OK")
                            if engine.promptHasKeys {
                                Image(systemName: "return").font(.system(size: Metric.font("prompt.key", 10), weight: .bold)).opacity(0.75)
                            }
                        }
                    }
                        .keyboardShortcut(engine.promptHasKeys ? .defaultAction : nil)
                        .buttonStyle(.primary)
                        .disabled(!prompt.okEnabled)
                        .help(prompt.autoWhy.map(Card.plain) ?? "")
                    Button(prompt.cancelLabel ?? "Cancel") { engine.cancel() }
                        .keyboardShortcut(engine.promptHasKeys ? .cancelAction : nil)
                        .disabled(!prompt.cancelEnabled)
                        .fixedSize()
                    if state.stack.count > 1, prompt.okEnabled, prompt.message.hasPrefix("Priority") {
                        // OK resolves one thing and asks again: eighteen Soul Warden triggers are eighteen presses
                        Button("Resolve all") { engine.resolveStack() }
                            .fixedSize()
                            .layoutPriority(-1)
                            .help("Pass priority until the stack is empty. An opponent's spell or attack stops it, and so does any question for you.")
                    }
                    if prompt.optionalTrigger == true, prompt.okEnabled {
                        // Soul's Attendant asks "you may gain 1 life" for every creature that enters
                        Button("Always yes") { engine.alwaysYes() }
                            .fixedSize()
                            .help("Use this ability every time for the rest of the game, without being asked. \"Ask about optional abilities again\" in the … menu undoes it.")
                    }
                    Spacer()
                    Menu {
                        if !state.stack.isEmpty, prompt.okEnabled, prompt.message.hasPrefix("Priority") {
                            Button("Resolve the whole stack") { engine.resolveStack() }
                        }
                        if (prompt.autoAnswers ?? 0) > 0 {
                            Button("Ask about optional abilities again") { engine.askAgain() }
                        }
                        Button("Pass until end of turn  (⇧ Return)") { engine.endTurn() }
                        Button("Undo last action  (Z)") { engine.undo() }
                        Button("Keys  (?)") { engine.showingKeys = true }
                        Button("Report a problem…") { engine.reportProblem() }
                        Button("Concede game…", role: .destructive) { engine.confirmingConcede = true }
                    } label: {
                        Image(systemName: "ellipsis.circle")
                    }
                    .menuStyle(.borderlessButton)
                    .fixedSize()
                }
            }
            .controlSize(.large)
            .confirmationDialog("Concede this game?", isPresented: $engine.confirmingConcede) {
                Button("Concede", role: .destructive) { engine.concede() }
                Button("Keep playing", role: .cancel) {}
            } message: {
                Text("You will be out of the game. The other players keep playing.")
            }
        }
    }
}

extension PromptView {
    /// "Priority: You / Turn: 5 (You) / Phase: Main phase, precombat / Stack: Empty" as a headline and a line.
    static func status(_ message: String) -> (title: String, detail: String)? {
        var fields: [String: String] = [:]
        for line in Card.plain(message).split(separator: "\n") {
            guard let colon = line.range(of: ": ") else { return nil }
            fields[String(line[..<colon.lowerBound])] = String(line[colon.upperBound...])
        }
        guard let who = fields["Priority"], let phase = fields["Phase"] else { return nil }
        var detail = phase
        if let stack = fields["Stack"], stack != "Empty" { detail += " · on the stack: \(stack)" }
        return (who == "You" ? "Your move" : "\(who) has priority", detail)
    }
}

struct LogView: View {
    @EnvironmentObject var engine: Engine
    @AppStorage("log.onlyMine") private var onlyMine = false

    var body: some View {
        // the cards the table shows, longest name first: a line that names one shows it under the pointer
        let known = Self.known(engine.state)
        let entries = engine.log.filter { $0.type != "PHASE" && $0.type != "MANA" && (!onlyMine || $0.type == "TURN" || Self.touchesMe($0.text)) }
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: Metric.space("log.rows", 3)) {
                    ForEach(entries) { entry in
                        LogRow(entry: entry, first: entry.id == entries.first?.id, known: known).id(entry.id)
                    }
                }
            }
            .onChange(of: engine.log.count) { _, _ in
                if let last = entries.last { proxy.scrollTo(last.id, anchor: .bottom) }
            }
        }
        .frame(maxHeight: .infinity)
    }

    /// "You", "Your", "you" or "your" as a word: the line is about me or something of mine.
    static func touchesMe(_ text: String) -> Bool {
        text.range(of: #"\b[Yy]ou(r|rs)?\b"#, options: .regularExpression) != nil
    }

    static func known(_ state: GameState?) -> [Card] {
        guard let state else { return [] }
        var byName: [String: Card] = [:]
        for p in state.players {
            for zone in [p.battlefield, p.command, p.hand, p.graveyard, p.exile] {
                for c in zone where !c.faceDown && c.name.count > 2 && byName[c.name] == nil { byName[c.name] = c }
            }
        }
        return byName.values.sorted { $0.name.count > $1.name.count }
    }
}

/// One line of the log. A turn's first line is set off by a rule; a line about me has a mark in the accent and is
/// brighter; a line that names a card the table shows gives that card when the pointer rests on it.
private struct LogRow: View {
    let entry: LogEntry
    let first: Bool
    let known: [Card]

    var body: some View {
        let text = Card.plain(entry.text)
        if entry.type == "TURN" {
            VStack(alignment: .leading, spacing: Metric.space("log.turn", 4)) {
                if !first { Rectangle().fill(Theme.wash(.soft)).frame(height: Metric.border("panelEdge", 1)) }
                Text(text).font(.system(size: Metric.font("log.entry", 11), weight: .bold)).foregroundStyle(Theme.accentInk)
            }
            .padding(.top, first ? 0 : Metric.space("log.turnTop", 5))
            .frame(maxWidth: .infinity, alignment: .leading)
        } else {
            let mine = LogView.touchesMe(text)
            let card = known.first { text.contains($0.name) }
            HStack(alignment: .top, spacing: Metric.space("log.mark", 5)) {
                Capsule().fill(mine ? Theme.accentInk : Color.clear).frame(width: Metric.size("log.mark", 2))
                Text(text)
                    .font(.system(size: Metric.font("log.entry", 11)))
                    .foregroundStyle(mine ? Theme.ink.opacity(0.9) : Theme.dim)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            .fixedSize(horizontal: false, vertical: true)
            .contentShape(Rectangle())
            .modifier(PreviewOnHover(card: card ?? LogRow.none, mode: card == nil ? .none : .rest))
        }
    }

    /// Stands in where a line names no card (the modifier is told not to show it).
    private static let none = Card(id: -1, name: "", type: "", cost: "", text: "", faceDown: true, tapped: false, sick: false, token: false,
                                   commander: false, attacking: false, blocking: false, damage: 0, counters: [:])
}

/// Above the log: all of it, or only the lines about me.
struct LogFilterButton: View {
    @AppStorage("log.onlyMine") private var onlyMine = false

    var body: some View {
        Button { onlyMine.toggle() } label: {
            Text(onlyMine ? "About me" : "Everything")
                .font(.system(size: Metric.font("log.filter", 11), weight: .medium))
                .foregroundStyle(onlyMine ? Theme.accentInk : Theme.dim)
        }
        .buttonStyle(.plain)
        .help(onlyMine ? "The log shows only lines about you and yours. Click for everything." : "The log shows everything. Click for only the lines about you and yours.")
    }
}

/// Who is attacking whom, and what blocks what.
struct CombatList: View {
    @EnvironmentObject var engine: Engine
    let state: GameState

    var body: some View {
        if !state.combat.isEmpty {
            VStack(alignment: .leading, spacing: Metric.space("combat.items", 4)) {
                Text("COMBAT").font(.system(size: Metric.font("sidebar.heading", 11), weight: .heavy)).foregroundStyle(Theme.dim)
                ScrollView {
                    VStack(alignment: .leading, spacing: Metric.space("combat.rows", 3)) {
                        ForEach(state.combat, id: \.attacker) { entry in
                            let attacker = state.card(entry.attacker)
                            let picked = state.prompt.chosen.contains(entry.attacker)
                            VStack(alignment: .leading, spacing: Metric.space("combat.lines", 1)) {
                                HStack(spacing: Metric.space("combat.inline", 4)) {
                                    Image(systemName: "bolt.fill").font(.system(size: Metric.font("combat.icon", 8))).foregroundStyle(Theme.danger)
                                    Text(label(attacker)).font(.system(size: Metric.font("combat.attacker", 11), weight: .semibold)).foregroundStyle(Theme.ink).lineLimit(1)
                                    Text("→ " + state.defenderName(entry)).font(.system(size: Metric.font("combat.defender", 11))).foregroundStyle(Theme.dim).lineLimit(1)
                                }
                                if !entry.blockers.isEmpty {
                                    HStack(spacing: Metric.space("combat.inline", 4)) {
                                        Image(systemName: "shield.fill").font(.system(size: Metric.font("combat.icon", 8))).foregroundStyle(Theme.chosen)
                                        Text(entry.blockers.map { label(state.card($0)) }.joined(separator: ", "))
                                            .font(.system(size: Metric.font("combat.blockers", 11))).foregroundStyle(Theme.ink).lineLimit(2)
                                    }
                                    .padding(.leading, Metric.space("combat.blockerIndent", 10))
                                }
                            }
                            .padding(.horizontal, Metric.space("combat.rowX", 6)).padding(.vertical, Metric.space("combat.rowY", 4))
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(RoundedRectangle(cornerRadius: Metric.radius("combat.corner", 6)).fill(Theme.wash(.faint)))
                            .overlay(RoundedRectangle(cornerRadius: Metric.radius("combat.corner", 6)).strokeBorder(picked ? Theme.chosen : .clear, lineWidth: Metric.border("combat.picked", 2)))
                            .contentShape(Rectangle())
                            .onTapGesture { if let attacker { engine.inspected = attacker; engine.click(card: attacker) } }
                        }
                    }
                }
                .frame(maxHeight: Metric.size("combat.maxHeight", 150))
                .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func label(_ card: Card?) -> String {
        guard let card else { return "?" }
        if let p = card.power, let t = card.toughness { return "\(card.name) \(p)/\(t)" }
        return card.name
    }
}

/// Where the game waits for you with nothing on the stack. You are always asked when there is something to respond to.
struct StopsEditor: View {
    @EnvironmentObject var engine: Engine

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("stops.rows", 8)) {
            Text("Stop for me at").font(.system(size: Metric.font("stops.title", 13), weight: .semibold))
            Grid(alignment: .leading, horizontalSpacing: Metric.space("stops.columns", 16), verticalSpacing: Metric.space("stops.gridRows", 4)) {
                GridRow {
                    Text("")
                    Text("My turn").font(.system(size: Metric.font("stops.header", 11), weight: .semibold))
                    Text("Opponents' turns").font(.system(size: Metric.font("stops.header", 11), weight: .semibold))
                }
                ForEach(phaseOrder.filter { $0.key != "UNTAP" && $0.key != "CLEANUP" }, id: \.key) { p in
                    GridRow {
                        Text(p.label).font(.system(size: Metric.font("stops.phase", 12)))
                        Toggle("My turn, \(p.label)", isOn: binding(\.myStops, p.key)).toggleStyle(DemoToggleStyle(bare: true))
                        Toggle("Opponents' turns, \(p.label)", isOn: binding(\.theirStops, p.key)).toggleStyle(DemoToggleStyle(bare: true))
                    }
                }
            }
            Text("You are always asked when a spell or ability is on the stack, and to declare attackers and blockers.")
                .font(.system(size: Metric.font("stops.note", 11))).foregroundStyle(Theme.dim).frame(width: Metric.size("stops.noteWidth", 250), alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
            Divider()
            Toggle("Skip when I have nothing to play", isOn: $engine.autoPass).font(.system(size: Metric.font("stops.toggle", 12)))
            Text("Passes for you, at a stop or with something on the stack, when no card you could play or activate is lit. Tapping for mana does not count.")
                .font(.system(size: Metric.font("stops.note", 11))).foregroundStyle(Theme.dim).frame(width: Metric.size("stops.noteWidth", 250), alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
        }
        .demonstrateStyle()
        .padding(Metric.space("stops.inset", 14))
    }

    private func binding(_ path: ReferenceWritableKeyPath<Engine, Set<String>>, _ key: String) -> Binding<Bool> {
        Binding(get: { engine[keyPath: path].contains(key) },
                set: { if $0 { engine[keyPath: path].insert(key) } else { engine[keyPath: path].remove(key) } })
    }
}
