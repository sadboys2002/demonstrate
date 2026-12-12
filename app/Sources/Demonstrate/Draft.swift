import AppKit
import SwiftUI

// Booster draft (docs/draft-mode-plan.md): choosing a set or cube in the lobby, then picking a card from each pack.
// The bridge's Draft.java runs the draft itself; its messages are documented there.

// MARK: - messages

/// A card as the draft sends it: a printing, not a card in a game.
struct DraftCard: Decodable, Hashable {
    var name: String
    var set: String
    var number: String?
    var rarity: String
    var type: String
    var cost: String
    var cmc: Int
    var colors: String
    var text: String
    var power: String?
    var toughness: String?
    var land: Bool

    /// As a Card, for the views that draw one (the inspector); the id only has to be unique on the screen.
    func card(id: Int) -> Card {
        Card(id: id, name: name, type: type, cost: cost, text: text, power: power.flatMap { Int($0) },
             toughness: toughness.flatMap { Int($0) }, loyalty: nil, set: set, colors: colors, land: land,
             creature: type.contains("Creature"), faceDown: false, zone: nil, controller: nil, owner: nil, tapped: false,
             sick: false, token: false, commander: false, attacking: false, blocking: false, damage: 0, counters: [:],
             attachedTo: nil, icons: nil)
    }

    /// Where it goes in a list of picks: by its color, lands on their own.
    var group: DraftGroup {
        if land { return .land }
        switch colors.count {
        case 0: return .colorless
        case 1: return DraftGroup(rawValue: colors) ?? .colorless
        default: return .multi
        }
    }

    var rarityColor: Color {
        switch rarity {
        case "U": return Color(red: 0.70, green: 0.78, blue: 0.86)
        case "R": return Color(red: 0.89, green: 0.74, blue: 0.36)
        case "M": return Color(red: 0.93, green: 0.45, blue: 0.20)
        case "S": return Color(red: 0.70, green: 0.50, blue: 0.90)
        default: return Color(white: 0.55)
        }
    }

    var rarityName: String {
        switch rarity {
        case "C": return "Common"
        case "U": return "Uncommon"
        case "R": return "Rare"
        case "M": return "Mythic rare"
        case "S": return "Special"
        case "L": return "Basic land"
        default: return rarity
        }
    }

    var costSymbols: [String] { card(id: 0).costSymbols }

    /// The scan of this printing (the set being drafted), else any of the card's.
    func image(_ images: CardImages) -> NSImage? {
        if let number, !number.isEmpty, let img = images.image(named: name, set: set, number: number) { return img }
        return images.image(named: name)
    }

    func loadImage() {
        if let number, !number.isEmpty { CardImages.shared.load(named: name, set: set, number: number) }
        else { CardImages.shared.load(named: name) }
    }
}

enum DraftGroup: String, CaseIterable {
    case W, U, B, R, G, multi, colorless, land

    var title: String {
        switch self {
        case .W: return "White"
        case .U: return "Blue"
        case .B: return "Black"
        case .R: return "Red"
        case .G: return "Green"
        case .multi: return "Multicolored"
        case .colorless: return "Colorless"
        case .land: return "Lands"
        }
    }

    /// The mana symbol drawn by the title, if any.
    var symbol: String? {
        switch self {
        case .W, .U, .B, .R, .G: return rawValue
        case .colorless: return "C"
        default: return nil
        }
    }
}

/// Something that can be drafted: a set Forge has boosters for, or a cube.
struct DraftSet: Decodable, Identifiable, Hashable {
    var id: String
    var name: String
    var code: String?
    var block: String?
    var date: String?
    var type: String?
    var packs: Int
    /// The AI drafters pick by Forge's pick rankings for this set (by its card ratings when not).
    var ranked: Bool?
    var packSize: Int?
    var cards: Int?
    var players: Int?

    var isCube: Bool { id.hasPrefix("cube:") }
    var year: String { String((date ?? "").prefix(4)) }
}

struct DraftSets: Decodable {
    var sets: [DraftSet]
    var cubes: [DraftSet]
}

struct DraftPack: Decodable, Equatable {
    var name: String
    var pack: Int
    var packs: Int
    var pick: Int
    var players: Int
    var cards: [DraftCard]
    var picks: [DraftCard]
}

struct Drafter: Decodable, Identifiable {
    var seat: Int
    var name: String
    var colors: String
    var value: Double?
    var deck: [DraftCard]
    var sideboard: [DraftCard]?
    var id: Int { seat }
}

struct DraftDone: Decodable {
    var name: String
    var file: String?
    /// The set the basic lands are taken from.
    var landSet: String?
    var pool: [DraftCard]
    var drafters: [Drafter]
}

/// My deck in the deck builder: places in the pool (its cards without the basic lands), basic land counts, the deck
/// as last saved, and whether Forge's suggestion was asked for yet.
struct DraftBuild: Equatable {
    var deck: Set<Int> = []
    var basics: [String: Int] = [:]
    var savedAs: String?
    var suggested = false
}

struct DraftSuggestion: Decodable, Equatable {
    var name: String
    var main: [DraftCard]
    var basics: [String: Int]
    var colors: String
}

struct DraftSavedMessage: Decodable, Equatable {
    var ok: Bool
    var name: String?
    var cards: Int?
    var message: String?
}

// MARK: - engine

extension Engine {
    /// Asks for the list of sets and cubes once; it does not change while the app runs.
    func requestDraftSets() {
        if draftSets == nil { send(["t": "draftSets"]) }
    }

    func startDraft(id: String, seed: Int? = nil) {
        draftBuild = DraftBuild()
        draftGame = false
        draftPack = nil
        draftDone = nil
        draftError = nil
        draftWaiting = true
        status = .drafting
        var m: [String: Any] = ["t": "draftStart", "id": id]
        if let seed { m["seed"] = seed }
        send(m)
    }

    /// Picks the card at that place in the pack in front of me.
    func draftPick(_ index: Int) {
        guard !draftWaiting, let pack = draftPack, pack.cards.indices.contains(index) else { return }
        draftWaiting = true
        send(["t": "draftPick", "card": index])
    }

    func leaveDraft() {
        status = .lobby
        draftPack = nil
        draftDone = nil
        draftError = nil
        draftWaiting = false
        draftSuggestion = nil
        draftSaved = nil
        draftBuild = DraftBuild()
        draftGame = false
    }

    /// Plays my saved deck against the AI drafter in that seat (1 to 7), 1v1 at 20 life.
    func playDraft(opponent seat: Int) {
        guard let d = draftDone else { return }
        prepareGame()
        draftGame = true
        var m: [String: Any] = ["t": "start", "draft": ["name": d.name, "opponent": seat]]
        if let level = Prefs.store.string(forKey: "lobby.aiLevel"), ["easy", "normal", "hard"].contains(level) { m["difficulty"] = level }
        else { m["difficulty"] = "normal" }
        send(m)
    }

    /// Asks Forge to build a deck from my pool; the answer comes as draftSuggestion.
    func suggestDraftDeck() {
        guard let d = draftDone else { return }
        draftSuggestion = nil
        send(["t": "draftSuggest", "name": d.name, "landSet": d.landSet ?? ""])
    }

    /// Saves my deck: those cards of my pool and these basic lands; the answer comes as draftSaved.
    func saveDraftDeck(_ cards: [DraftCard], basics: [String: Int]) {
        guard let d = draftDone else { return }
        draftSaved = nil
        send(["t": "draftSave", "name": d.name, "landSet": d.landSet ?? "", "basics": basics,
              "main": cards.map { ["name": $0.name, "set": $0.set, "number": $0.number ?? ""] }])
    }
}

// MARK: - choosing what to draft (in the lobby)

struct DraftChooser: View {
    @EnvironmentObject var engine: Engine
    @AppStorage("draft.choice") private var choice = ""
    @State private var search = ""

    private var sets: [DraftSet] { filter(engine.draftSets?.sets ?? []) }
    private var cubes: [DraftSet] { filter(engine.draftSets?.cubes ?? []) }
    private var chosen: DraftSet? {
        let all = (engine.draftSets?.sets ?? []) + (engine.draftSets?.cubes ?? [])
        return all.first { $0.id == choice }
    }

    private func filter(_ list: [DraftSet]) -> [DraftSet] {
        let q = search.trimmingCharacters(in: .whitespaces)
        guard !q.isEmpty else { return list }
        return list.filter {
            $0.name.localizedCaseInsensitiveContains(q) || ($0.code ?? "").caseInsensitiveCompare(q) == .orderedSame
                || ($0.block ?? "").localizedCaseInsensitiveContains(q) || $0.year == q
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let lists = engine.draftSets {
                TextField("Search by name, set code or year", text: $search)
                    .textFieldStyle(.roundedBorder)
                List(selection: Binding(get: { chosen?.id }, set: { choice = $0 ?? choice })) {
                    if !sets.isEmpty {
                        Section("Sets, newest first (\(sets.count))") {
                            ForEach(sets) { row($0).tag($0.id) }
                        }
                    }
                    if !cubes.isEmpty {
                        Section("Cubes (\(cubes.count))") {
                            ForEach(cubes) { row($0).tag($0.id) }
                        }
                    }
                }
                .listStyle(.inset(alternatesRowBackgrounds: true))
                .frame(height: 340)
                .clipShape(RoundedRectangle(cornerRadius: 6))
                .overlay {
                    if sets.isEmpty && cubes.isEmpty {
                        Text("Nothing matches “\(search)”.").font(.system(size: 12)).foregroundStyle(Theme.dim)
                    }
                }
                Text(note(chosen))
                    .font(.system(size: 12)).foregroundStyle(Theme.dim)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, minHeight: 32, alignment: .topLeading)
                HStack {
                    Text("\(lists.sets.count) sets and \(lists.cubes.count) cubes").font(.system(size: 11)).foregroundStyle(Theme.dim)
                    Spacer()
                    Button("Start draft") {
                        if let c = chosen { engine.startDraft(id: c.id) }
                    }
                    .keyboardShortcut(.defaultAction)
                    .controlSize(.large)
                    .disabled(chosen == nil)
                }
            } else {
                HStack(spacing: 10) {
                    ProgressView().controlSize(.small)
                    Text("Reading the sets Forge has boosters for…").font(.system(size: 12)).foregroundStyle(Theme.dim)
                }
                .frame(maxWidth: .infinity, minHeight: 200)
            }
        }
        .onAppear {
            engine.requestDraftSets()
        }
        .onChange(of: engine.draftSets?.sets.count) { _, _ in
            // the newest set to start with
            if chosen == nil, let first = engine.draftSets?.sets.first { choice = first.id }
        }
    }

    private func row(_ s: DraftSet) -> some View {
        HStack(spacing: 8) {
            Text(s.name).font(.system(size: 12.5)).foregroundStyle(Theme.ink).lineLimit(1)
            if let code = s.code {
                Text(code).font(.system(size: 10.5, design: .monospaced)).foregroundStyle(Theme.dim)
            }
            Spacer()
            if s.isCube {
                Text("\(s.cards ?? 0) cards").font(.system(size: 11)).foregroundStyle(Theme.dim)
            } else {
                Text(s.year).font(.system(size: 11).monospacedDigit()).foregroundStyle(Theme.dim)
            }
        }
    }

    private func note(_ s: DraftSet?) -> String {
        guard let s else { return "Pick a set or a cube to draft." }
        let players = s.players ?? 8
        if s.isCube {
            return "\(s.packs) packs of \(s.packSize ?? 15) from a cube of \(s.cards ?? 0) cards, you and \(players - 1) AI drafters. "
                + "The AI picks by the cube's own rankings where it has them."
        }
        let block = s.block.map { $0 != s.name ? " (\($0) block)" : "" } ?? ""
        let rankings = s.ranked == true ? "The AI drafters pick by Forge's pick rankings for this set."
                                        : "Forge has no pick rankings for this set, so the AI drafters pick by its card ratings."
        return "\(s.packs) packs of \(s.name)\(block), \(s.year), you and \(players - 1) AI drafters. \(rankings) "
            + "Then you build a 40-card deck from your picks."
    }
}

// MARK: - the draft screen

struct DraftView: View {
    @EnvironmentObject var engine: Engine

    var body: some View {
        if let pack = engine.draftPack {
            DraftPickView(pack: pack)
        } else if let done = engine.draftDone {
            DeckBuilderView(done: done)
        } else if let error = engine.draftError {
            VStack(spacing: 16) {
                StatusView(title: "The draft could not go on", detail: error, spinning: false)
                Button("Back to the lobby") { engine.leaveDraft() }.controlSize(.large)
            }
        } else {
            StatusView(title: "Opening the packs…", detail: "", spinning: true)
        }
    }
}

/// The pack in front of me, laid out to fit the window, and my picks so far beside it.
struct DraftPickView: View {
    @EnvironmentObject var engine: Engine
    let pack: DraftPack
    @State private var selected: Int?
    @State private var hovered: Int?
    /// A pick clicked in the list beside the pack, shown in the inspector.
    @State private var inspected: DraftCard?
    @State private var confirmLeave = false
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    private var total: Int { pack.packs * (pack.cards.count + pack.pick - 1) }

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 10) {
                header
                PackGrid(cards: pack.cards, selected: $selected, hovered: $hovered, waiting: engine.draftWaiting) { engine.draftPick($0) }
                footer
            }
            .padding(16)
            Divider().overlay(Theme.panelEdge)
            DraftPicksPane(picks: pack.picks, shown: shownCard, inspected: $inspected)
                .frame(width: 310)
        }
        .onChange(of: pack) { _, _ in
            selected = nil
            hovered = nil
        }
        .task(id: "\(pack.pack)-\(pack.pick)-\(showImages)") {
            if showImages { for c in pack.cards { c.loadImage() } }
        }
        .alert("Leave this draft?", isPresented: $confirmLeave) {
            Button("Leave", role: .destructive) { engine.leaveDraft() }
            Button("Keep drafting", role: .cancel) {}
        } message: {
            Text("Your picks are lost: a draft is saved only after the last pick.")
        }
    }

    /// The card shown in the pane: the one under the pointer, else the selected one, else a pick clicked in the list.
    private var shownCard: DraftCard? {
        if let hovered, pack.cards.indices.contains(hovered) { return pack.cards[hovered] }
        if let selected, pack.cards.indices.contains(selected) { return pack.cards[selected] }
        return inspected
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            Text(pack.name).font(.system(size: 20, weight: .bold)).foregroundStyle(Theme.ink)
            Text("Pack \(pack.pack) of \(pack.packs), pick \(pack.pick)")
                .font(.system(size: 15, weight: .medium)).foregroundStyle(Theme.ink)
            Text("· passing \(pack.pack % 2 == 1 ? "left" : "right")").font(.system(size: 12)).foregroundStyle(Theme.dim)
            Spacer()
            Text("\(pack.picks.count) of \(total) picks").font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.dim)
            Button("Leave Draft…") { confirmLeave = true }
        }
    }

    private var footer: some View {
        HStack(spacing: 12) {
            if engine.draftWaiting {
                ProgressView().controlSize(.small)
                Text("The other drafters are picking…").font(.system(size: 12)).foregroundStyle(Theme.dim)
            } else if let selected, pack.cards.indices.contains(selected) {
                Text("Take \(pack.cards[selected].name)?").font(.system(size: 13)).foregroundStyle(Theme.ink)
            } else {
                Text("Click a card to choose it, click it again (or press Return) to take it.")
                    .font(.system(size: 12)).foregroundStyle(Theme.dim)
            }
            Spacer()
            Button("Pick") { if let selected { engine.draftPick(selected) } }
                .keyboardShortcut(.defaultAction)
                .controlSize(.large)
                .disabled(selected == nil || engine.draftWaiting)
        }
    }
}

/// The cards of a pack as large as the space allows with all of them in view.
struct PackGrid: View {
    let cards: [DraftCard]
    @Binding var selected: Int?
    @Binding var hovered: Int?
    var waiting = false
    var take: (Int) -> Void

    private static let spacing: CGFloat = 10
    private static let ratio: CGFloat = 63.0 / 88.0

    /// The widest card with every card in view: the best of every column count.
    static func layout(count: Int, in size: CGSize) -> (columns: Int, width: CGFloat) {
        guard count > 0, size.width > 0, size.height > 0 else { return (1, 150) }
        var best = (columns: 1, width: CGFloat(0))
        for cols in 1...count {
            let rows = Int((Double(count) / Double(cols)).rounded(.up))
            let byWidth = (size.width - CGFloat(cols - 1) * spacing) / CGFloat(cols)
            let byHeight = (size.height - CGFloat(rows - 1) * spacing) / CGFloat(rows) * ratio
            let w = min(byWidth, byHeight)
            if w > best.width { best = (cols, w) }
        }
        return (best.columns, min(best.width, 300).rounded(.down))
    }

    var body: some View {
        GeometryReader { geo in
            let fit = Self.layout(count: cards.count, in: geo.size)
            // too small to read with every card in view: as many columns as fit at 140, and scroll
            let width = max(fit.width, 140)
            let columns = fit.width >= 140 ? fit.columns : max(1, Int((geo.size.width + Self.spacing) / (width + Self.spacing)))
            ScrollView {
                LazyVGrid(columns: Array(repeating: GridItem(.fixed(width), spacing: Self.spacing), count: columns), spacing: Self.spacing) {
                    ForEach(Array(cards.enumerated()), id: \.offset) { i, c in
                        DraftCardFace(card: c, width: width, selected: selected == i)
                            .onHover { inside in
                                if inside { hovered = i } else if hovered == i { hovered = nil }
                            }
                            // one tap gesture only: a double-click one beside it would hold up every single click
                            .onTapGesture {
                                if selected == i { take(i) } else { selected = i }
                            }
                    }
                }
                .frame(maxWidth: .infinity)
            }
            .disabled(waiting)
            .opacity(waiting ? 0.45 : 1)
            .animation(.easeOut(duration: 0.15), value: waiting)
        }
    }
}

/// A card of a pack: its scan, or its text when there is no picture.
struct DraftCardFace: View {
    let card: DraftCard
    let width: CGFloat
    var selected = false
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    private var height: CGFloat { (width * 88 / 63).rounded() }
    private var corner: CGFloat { width * 0.05 }

    var body: some View {
        ZStack(alignment: .topTrailing) {
            if showImages, let img = card.image(images) {
                Image(nsImage: img).resizable().aspectRatio(63.0 / 88.0, contentMode: .fill)
            } else {
                textFace
            }
        }
        .frame(width: width, height: height)
        .clipShape(RoundedRectangle(cornerRadius: corner))
        .overlay(RoundedRectangle(cornerRadius: corner).strokeBorder(selected ? Theme.chosen : .black.opacity(0.5), lineWidth: selected ? 4 : 1))
        .shadow(color: selected ? Theme.chosen.opacity(0.6) : .black.opacity(0.4), radius: selected ? 10 : 4, y: 2)
        .scaleEffect(selected ? 1.03 : 1)
        .animation(.spring(response: 0.25, dampingFraction: 0.7), value: selected)
        .contentShape(Rectangle())
        .help("\(card.name) · \(card.rarityName)")
    }

    private var textFace: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(alignment: .top) {
                Text(card.name).font(.system(size: max(10, width * 0.075), weight: .semibold)).foregroundStyle(Theme.ink)
                    .lineLimit(2)
                Spacer(minLength: 2)
                ManaCostView(symbols: card.costSymbols, size: max(9, width * 0.065))
            }
            Text(card.type).font(.system(size: max(9, width * 0.058))).foregroundStyle(Theme.dim).lineLimit(2)
            Rectangle().fill(card.rarityColor).frame(height: 2)
            Text(Card.plain(card.text)).font(.system(size: max(9, width * 0.058))).foregroundStyle(Theme.ink)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            if let p = card.power, let t = card.toughness {
                HStack { Spacer(); Text("\(p)/\(t)").font(.system(size: max(10, width * 0.07), weight: .bold, design: .rounded)).foregroundStyle(Theme.ink) }
            }
        }
        .padding(width * 0.06)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.panel)
    }
}

/// My picks so far by color, the mana curve of the spells among them, and the card under the pointer.
struct DraftPicksPane: View {
    let picks: [DraftCard]
    let shown: DraftCard?
    @Binding var inspected: DraftCard?

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            DraftInspector(card: shown)
                .frame(height: 360, alignment: .top)
            Divider().overlay(Theme.panelEdge)
            HStack(alignment: .firstTextBaseline) {
                Text("Your picks").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.ink)
                Text("\(picks.count)").font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.dim)
                Spacer()
                ColorTally(cards: picks)
            }
            ManaCurve(cards: picks)
            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    if picks.isEmpty {
                        Text("Nothing yet.").font(.system(size: 12)).foregroundStyle(Theme.dim)
                    }
                    ForEach(DraftGroup.allCases, id: \.self) { g in
                        let cards = picks.filter { $0.group == g }.sorted { ($0.cmc, $0.name) < ($1.cmc, $1.name) }
                        if !cards.isEmpty {
                            VStack(alignment: .leading, spacing: 3) {
                                HStack(spacing: 5) {
                                    if let s = g.symbol { ManaCostView(symbols: [s], size: 11) }
                                    Text("\(g.title) \(cards.count)").font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.dim)
                                }
                                ForEach(Array(cards.enumerated()), id: \.offset) { _, c in
                                    HStack(spacing: 6) {
                                        Circle().fill(c.rarityColor).frame(width: 5, height: 5)
                                        Text(c.name).font(.system(size: 12)).foregroundStyle(Theme.ink).lineLimit(1)
                                        Spacer(minLength: 4)
                                        ManaCostView(symbols: c.costSymbols, size: 10)
                                    }
                                    .contentShape(Rectangle())
                                    .onTapGesture { inspected = c }
                                    .background(inspected == c ? Theme.chosen.opacity(0.18) : .clear, in: RoundedRectangle(cornerRadius: 3))
                                }
                            }
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
        .padding(14)
        .background(Theme.panel.opacity(0.6))
    }
}

/// How many cards of each color: a spell of two colors counts for both.
struct ColorTally: View {
    let cards: [DraftCard]

    var body: some View {
        HStack(spacing: 6) {
            ForEach(["W", "U", "B", "R", "G"], id: \.self) { c in
                let n = cards.filter { !$0.land && $0.colors.contains(c) }.count
                if n > 0 {
                    HStack(spacing: 2) {
                        ManaCostView(symbols: [c], size: 10)
                        Text("\(n)").font(.system(size: 11).monospacedDigit()).foregroundStyle(Theme.ink)
                    }
                }
            }
        }
    }
}

/// The spells by mana value, 0–1 to 6+.
struct ManaCurve: View {
    let cards: [DraftCard]
    private static let labels = ["≤1", "2", "3", "4", "5", "6+"]

    var body: some View {
        let counts = (0..<6).map { i in
            cards.filter { !$0.land && min(max($0.cmc, 1), 6) - 1 == i }.count
        }
        let top = max(counts.max() ?? 0, 1)
        HStack(alignment: .bottom, spacing: 6) {
            ForEach(0..<6, id: \.self) { i in
                VStack(spacing: 2) {
                    Text(counts[i] > 0 ? "\(counts[i])" : "").font(.system(size: 9).monospacedDigit()).foregroundStyle(Theme.dim)
                    RoundedRectangle(cornerRadius: 2)
                        .fill(Theme.actionable.opacity(0.75))
                        .frame(height: max(2, CGFloat(counts[i]) / CGFloat(top) * 38))
                    Text(Self.labels[i]).font(.system(size: 9)).foregroundStyle(Theme.dim)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .frame(height: 62)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Mana curve: " + zip(Self.labels, counts).map { "\($0) \($1)" }.joined(separator: ", "))
    }
}

/// Building my deck from the pool after the draft: the deck in columns by mana value, the rest of the pool below it as
/// the sideboard, basic lands added by count. A click moves a card between the two. Forge can suggest a deck to start
/// from, and checks the deck by its limited rules when it is saved.
struct DeckBuilderView: View {
    @EnvironmentObject var engine: Engine
    let done: DraftDone
    @State private var hovered: DraftCard?
    @State private var filter: DraftGroup?
    @State private var confirmLeave = false
    @AppStorage("draft.opponent") private var opponent = 1

    // the deck itself is kept by the engine (Engine.draftBuild), so a game in between does not lose it
    /// Places in `pool` of the cards in the deck.
    private var deck: Set<Int> {
        get { engine.draftBuild.deck }
        nonmutating set { engine.draftBuild.deck = newValue }
    }
    private var basics: [String: Int] {
        get { engine.draftBuild.basics }
        nonmutating set { engine.draftBuild.basics = newValue }
    }
    /// The deck as it was last saved, to tell unsaved changes.
    private var savedAs: String? {
        get { engine.draftBuild.savedAs }
        nonmutating set { engine.draftBuild.savedAs = newValue }
    }
    private var asked: Bool {
        get { engine.draftBuild.suggested }
        nonmutating set { engine.draftBuild.suggested = newValue }
    }

    static let basicNames = ["Plains", "Island", "Swamp", "Mountain", "Forest"]
    static let basicSymbols = ["Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"]
    private static let columns = ["≤1", "2", "3", "4", "5", "6+"]

    /// My picks without the basic lands: those come free, in any number.
    private var pool: [DraftCard] { done.pool.filter { !$0.type.contains("Basic") } }
    private var draftedBasics: Int { done.pool.count - pool.count }
    private var deckCards: [DraftCard] { deck.sorted().map { pool[$0] } }
    private var basicCount: Int { basics.values.reduce(0, +) }
    private var total: Int { deck.count + basicCount }
    private var signature: String { deck.sorted().map(String.init).joined(separator: ",") + "|" + Self.basicNames.map { "\(basics[$0] ?? 0)" }.joined(separator: ",") }
    private var unsaved: Bool { savedAs != signature && total > 0 }

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 12) {
                header
                deckColumns
                Divider().overlay(Theme.panelEdge)
                sideboard
            }
            .padding(16)
            Divider().overlay(Theme.panelEdge)
            pane.frame(width: 310)
        }
        .onChange(of: engine.draftSuggestion) { _, s in
            guard let s else { return }
            apply(s)
            if engine.pilotSaveDeck {
                engine.pilotSaveDeck = false
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { engine.saveDraftDeck(deckCards, basics: basics) }
            }
        }
        .onChange(of: engine.draftSaved) { _, r in if r?.ok == true { savedAs = signature } }
        .task(id: done.name) {
            for c in pool { c.loadImage() }
            // a first deck to start from, once: Forge's suggestion
            if !asked { asked = true; engine.suggestDraftDeck() }
        }
        .alert("Leave without saving?", isPresented: $confirmLeave) {
            Button("Leave", role: .destructive) { engine.leaveDraft() }
            Button("Keep building", role: .cancel) {}
        } message: {
            Text("The draft itself is saved; the changes to your deck since it was last saved are not.")
        }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline, spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Build your deck").font(.system(size: 22, weight: .bold)).foregroundStyle(Theme.ink)
                Text(done.name).font(.system(size: 12)).foregroundStyle(Theme.dim)
            }
            Spacer()
            Text(countText)
                .font(.system(size: 14, weight: .semibold).monospacedDigit())
                .foregroundStyle(total >= 40 ? Theme.actionable : Theme.ink)
            Button("Suggest a Deck") { engine.suggestDraftDeck() }
                .help("Forge builds 40 cards from your pool in its two best colors by its rankings")
            Button("Clear") { deck = []; basics = [:] }.disabled(total == 0)
            Button("Save Deck") { engine.saveDraftDeck(deckCards, basics: basics) }
                .keyboardShortcut("s", modifiers: .command)
                .disabled(total == 0)
            Button("Back to the Lobby") { if unsaved { confirmLeave = true } else { engine.leaveDraft() } }
        }
    }

    private var countText: String {
        let lands = basicCount + deckCards.filter(\.land).count
        let need = total < 40 ? " · \(40 - total) to go" : ""
        return "\(total) cards, \(lands) lands\(need)"
    }

    /// The deck in columns by mana value, lands last, each column a stack of overlapping cards.
    private var deckColumns: some View {
        let width: CGFloat = 112
        let strip: CGFloat = 24
        return ScrollView([.vertical, .horizontal]) {
            HStack(alignment: .top, spacing: 10) {
                ForEach(0..<7, id: \.self) { col in
                    let cards = deck.sorted().filter { i in
                        let c = pool[i]
                        return col == 6 ? c.land : (!c.land && min(max(c.cmc, 1), 6) - 1 == col)
                    }.sorted { (pool[$0].colors, pool[$0].name) < (pool[$1].colors, pool[$1].name) }
                    VStack(alignment: .leading, spacing: 4) {
                        Text(col == 6 ? "Lands \(cards.count + basicCount)" : "\(Self.columns[col])  \(cards.count)")
                            .font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.dim)
                        VStack(spacing: -(width * 88 / 63 - strip)) {
                            ForEach(cards, id: \.self) { i in
                                card(pool[i], width: width) { deck.remove(i) }
                            }
                        }
                        if col == 6 && basicCount > 0 {
                            Text(Self.basicNames.filter { (basics[$0] ?? 0) > 0 }.map { "\(basics[$0]!) \($0)" }.joined(separator: "\n"))
                                .font(.system(size: 11)).foregroundStyle(Theme.ink)
                        }
                    }
                    .frame(width: width, alignment: .topLeading)
                }
            }
            .padding(.bottom, 4)
            .overlay {
                if total == 0 {
                    Text("Click a card in the sideboard to add it, or use Suggest a Deck.")
                        .font(.system(size: 12)).foregroundStyle(Theme.dim)
                }
            }
        }
        .frame(minHeight: 200, maxHeight: .infinity)
        .layoutPriority(1)
    }

    private var sideboard: some View {
        let rest = pool.indices.filter { !deck.contains($0) && (filter == nil || pool[$0].group == filter) }
            .sorted { (pool[$0].group.rawValue, pool[$0].cmc, pool[$0].name) < (pool[$1].group.rawValue, pool[$1].cmc, pool[$1].name) }
        return VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Text("Sideboard \(pool.count - deck.count)").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.ink)
                if draftedBasics > 0 {
                    Text("(\(draftedBasics) basic lands drafted left out: basics are free)").font(.system(size: 11)).foregroundStyle(Theme.dim)
                }
                Spacer()
                chip(nil, "All")
                ForEach(DraftGroup.allCases, id: \.self) { g in
                    if pool.contains(where: { $0.group == g }) { chip(g, g.symbol == nil ? g.title : nil) }
                }
            }
            ScrollView {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 100, maximum: 110), spacing: 8)], alignment: .leading, spacing: 8) {
                    ForEach(rest, id: \.self) { i in
                        card(pool[i], width: 100) { deck.insert(i) }
                    }
                }
            }
        }
        .frame(height: 290)
    }

    private func chip(_ g: DraftGroup?, _ label: String?) -> some View {
        Button {
            filter = g
        } label: {
            HStack(spacing: 3) {
                if let s = g?.symbol { ManaCostView(symbols: [s], size: 11) }
                if let label { Text(label).font(.system(size: 11)) }
            }
            .padding(.horizontal, 6).padding(.vertical, 3)
            .background(filter == g ? Theme.chosen.opacity(0.3) : Color.clear, in: Capsule())
        }
        .buttonStyle(.plain)
        .foregroundStyle(Theme.ink)
        .help(g?.title ?? "Every color")
    }

    private func card(_ c: DraftCard, width: CGFloat, action: @escaping () -> Void) -> some View {
        DraftCardFace(card: c, width: width)
            .onHover { inside in
                if inside { hovered = c } else if hovered == c { hovered = nil }
            }
            .onTapGesture(perform: action)
    }

    private var pane: some View {
        VStack(alignment: .leading, spacing: 12) {
            DraftInspector(card: hovered).frame(height: 290, alignment: .top)
            Divider().overlay(Theme.panelEdge)
            Text("Basic lands").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.ink)
            ForEach(Self.basicNames, id: \.self) { name in
                HStack(spacing: 8) {
                    ManaCostView(symbols: [Self.basicSymbols[name]!], size: 13)
                    Text(name).font(.system(size: 12)).foregroundStyle(Theme.ink)
                    Spacer()
                    Stepper(value: Binding(get: { basics[name] ?? 0 }, set: { basics[name] = max(0, $0) }), in: 0...40) {
                        Text("\(basics[name] ?? 0)").font(.system(size: 12).monospacedDigit()).foregroundStyle(Theme.ink).frame(width: 22, alignment: .trailing)
                    }
                }
            }
            Divider().overlay(Theme.panelEdge)
            HStack {
                Text("Spells by mana value").font(.system(size: 11, weight: .semibold)).foregroundStyle(Theme.dim)
                Spacer()
                ColorTally(cards: deckCards)
            }
            ManaCurve(cards: deckCards)
            if let r = engine.draftSaved {
                Text(r.message ?? (r.ok ? "Saved." : "Not saved."))
                    .font(.system(size: 12)).foregroundStyle(r.ok ? Theme.actionable : Theme.danger)
                    .fixedSize(horizontal: false, vertical: true)
            } else if unsaved {
                Text("Not saved yet.").font(.system(size: 12)).foregroundStyle(Theme.dim)
            }
            Divider().overlay(Theme.panelEdge)
            HStack(spacing: 8) {
                Picker("Against", selection: $opponent) {
                    ForEach(done.drafters) { d in
                        Text("\(d.name) (\(d.colors.isEmpty ? "colorless" : d.colors))").tag(d.seat)
                    }
                }
                .frame(maxWidth: .infinity)
                Button("Play") { engine.playDraft(opponent: opponent) }
                    .controlSize(.large)
                    .disabled(savedAs != signature || total < 40)
                    .help(savedAs != signature ? "Save the deck first" : "A game against this drafter's deck, one on one at 20 life")
            }
            if savedAs != signature && total >= 40 {
                Text("Save the deck to play it.").font(.system(size: 11)).foregroundStyle(Theme.dim)
            }
            Spacer(minLength: 0)
        }
        .padding(14)
        .background(Theme.panel.opacity(0.6))
    }

    /// Forge's suggestion as my deck: its pool cards by printing (else by name), its basic lands by count.
    private func apply(_ s: DraftSuggestion) {
        var picked: Set<Int> = []
        for c in s.main {
            let free = pool.indices.filter { !picked.contains($0) }
            if let i = free.first(where: { pool[$0].name == c.name && pool[$0].set == c.set && pool[$0].number == c.number })
                ?? free.first(where: { pool[$0].name == c.name }) {
                picked.insert(i)
            }
        }
        deck = picked
        basics = s.basics
    }
}

/// A draft card read in the side pane: the scan of the printing drafted, its name, cost, type and rules.
struct DraftInspector: View {
    let card: DraftCard?
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let card {
                let img = showImages ? card.image(images) : nil
                if let img {
                    Image(nsImage: img).resizable().aspectRatio(contentMode: .fit)
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                        .frame(maxWidth: .infinity)
                }
                HStack(alignment: .firstTextBaseline) {
                    Text(card.name).font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.ink)
                    Spacer()
                    ManaCostView(symbols: card.costSymbols, size: 14)
                }
                HStack(spacing: 6) {
                    Text(card.type).font(.system(size: 11.5)).foregroundStyle(Theme.dim)
                    Spacer()
                    Text("\(card.set) · \(card.rarityName)").font(.system(size: 11)).foregroundStyle(card.rarityColor)
                }
                if img == nil {
                    ScrollView {
                        Text(Card.plain(card.text)).font(.system(size: 12)).foregroundStyle(Theme.ink)
                            .frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled)
                    }
                    if let p = card.power, let t = card.toughness {
                        Text("\(p)/\(t)").font(.system(size: 13, weight: .bold, design: .rounded)).foregroundStyle(Theme.ink)
                    }
                }
            } else {
                Text("Point at a card to read it")
                    .font(.system(size: 12)).foregroundStyle(Theme.dim)
                    .frame(maxWidth: .infinity, minHeight: 80)
            }
        }
        .task(id: card?.name) { if showImages { card?.loadImage() } }
    }
}
