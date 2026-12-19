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
        case "U": return Theme.token("color.rarity.uncommon", 0.72, 0.79, 0.87)
        case "R": return Theme.token("color.rarity.rare", 0.87, 0.73, 0.34)
        case "M": return Theme.token("color.rarity.mythic", 0.95, 0.46, 0.21)
        case "S": return Theme.token("color.rarity.special", 0.61, 0.55, 0.96)
        default: return Theme.token("color.rarity.common", 0.53, 0.55, 0.58)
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
    /// A cube the player imported (Manage > Cubes), and its file.
    var mine: Bool?
    var path: String?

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
    /// My deck as saved, when a saved draft is opened again (draftOpen).
    var deck: DraftSavedDeck?

    /// My picks without the basic lands: those come free, in any number. The deck builder counts places in this.
    var spells: [DraftCard] { pool.filter { !$0.type.contains("Basic") } }
}

struct DraftSavedDeck: Decodable {
    var main: [DraftCard]
    var basics: [String: Int]
}

/// My deck in the deck builder: places in the pool (its cards without the basic lands), basic land counts, the deck
/// as last saved, and whether Forge's suggestion was asked for yet.
struct DraftBuild: Equatable {
    var deck: Set<Int> = []
    var basics: [String: Int] = [:]
    var savedAs: String?
    var suggested = false

    /// The deck in one string, to tell unsaved changes.
    var signature: String {
        deck.sorted().map(String.init).joined(separator: ",") + "|"
            + DeckBuilderView.basicNames.map { "\(basics[$0] ?? 0)" }.joined(separator: ",")
    }

    /// Cards (by printing, else by name) and basic lands as places in the pool.
    static func places(of cards: [DraftCard], in pool: [DraftCard]) -> Set<Int> {
        var picked: Set<Int> = []
        for c in cards {
            let free = pool.indices.filter { !picked.contains($0) }
            if let i = free.first(where: { pool[$0].name == c.name && pool[$0].set == c.set && pool[$0].number == c.number })
                ?? free.first(where: { pool[$0].name == c.name }) {
                picked.insert(i)
            }
        }
        return picked
    }
}

/// A draft saved in Forge's draft folder, as the lobby lists them.
struct SavedDraft: Decodable, Identifiable, Equatable {
    var name: String
    var setName: String
    /// When it last changed, in ms since 1970.
    var date: Double
    /// My deck is built and saved.
    var saved: Bool
    var tournament: SavedTournament?
    var id: String { name }

    enum CodingKeys: String, CodingKey { case name, setName = "set", date, saved, tournament }

    var status: String {
        guard let t = tournament else { return saved ? "Deck built, no tournament yet" : "Deck not built yet" }
        let record = TournamentRecord(wins: t.wins, losses: t.losses, draws: t.draws, place: t.place).text
        return t.finished ? "Tournament over: \(ordinal(t.place)) place, \(record)" : "Tournament: round \(t.round) of \(t.rounds), \(record)"
    }
}

struct SavedTournament: Decodable, Equatable {
    var round: Int
    var rounds: Int
    var finished: Bool
    var wins: Int
    var losses: Int
    var draws: Int
    var place: Int
}

struct DraftList: Decodable { var drafts: [SavedDraft] }

/// The tournament after a draft (Tournament.java): three Swiss rounds against the AI drafters.
struct DraftTournament: Decodable, Equatable {
    var rounds: Int
    var round: Int
    var finished: Bool
    var standings: [TournamentPlayer]
    var matches: [[TournamentMatch]]
    /// My opponent this round, until my match is played.
    var next: TournamentOpponent?
    var me: TournamentRecord
}

struct TournamentPlayer: Decodable, Equatable, Identifiable {
    var seat: Int
    var name: String
    var colors: String
    var wins: Int
    var losses: Int
    var draws: Int
    var points: Int
    var place: Int
    var id: Int { seat }
    var record: String { TournamentRecord(wins: wins, losses: losses, draws: draws, place: place).text }
}

struct TournamentMatch: Decodable, Equatable {
    var a: Int
    /// nil: a bye.
    var b: Int?
    var aName: String
    var bName: String
    /// The winner's seat, -1 for a draw, nil until played.
    var winner: Int?
}

struct TournamentOpponent: Decodable, Equatable {
    var seat: Int
    var name: String
    var colors: String
}

struct TournamentRecord: Decodable, Equatable {
    var wins: Int
    var losses: Int
    var draws: Int
    var place: Int
    var text: String { draws > 0 ? "\(wins)–\(losses)–\(draws)" : "\(wins)–\(losses)" }
}

struct DraftStandings: Decodable {
    var name: String
    var tournament: DraftTournament?
}

/// 1st, 2nd, 3rd, 4th…
func ordinal(_ n: Int) -> String {
    let tens = n % 100
    let suffix = (11...13).contains(tens) ? "th" : [1: "st", 2: "nd", 3: "rd"][n % 10] ?? "th"
    return "\(n)\(suffix)"
}

/// What the draft screen shows once the draft is done.
enum DraftScreen { case builder, tournament }

struct DraftSuggestion: Decodable, Equatable {
    var name: String
    var main: [DraftCard]
    var basics: [String: Int]
    var colors: String
}

/// What importing a cube did (Manage > Cubes).
struct CubeSaved: Decodable, Equatable {
    var ok: Bool
    var name: String?
    var cards: Int?
    var unknown: [String]?
    var unknownCount: Int?
    var exists: Bool?
    var message: String?
    var path: String?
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

    /// The list again, after a cube was imported or deleted.
    func reloadDraftSets() { send(["t": "draftSets"]) }

    /// Reads a list of card names as a cube of one's own; the answer comes as cubeSaved, then the list again.
    func importCube(text: String, name: String, replace: Bool = false) {
        cubeSaved = nil
        send(["t": "cubeImport", "text": text, "name": name, "replace": replace])
    }

    /// Moves an imported cube to the Trash; nil when it worked.
    func deleteCube(path: String) -> String? {
        do {
            try FileManager.default.trashItem(at: URL(fileURLWithPath: path), resultingItemURL: nil)
        } catch {
            return error.localizedDescription
        }
        reloadDraftSets()
        return nil
    }

    func startDraft(id: String, seed: Int? = nil) {
        resetDraft()
        draftWaiting = true
        status = .drafting
        var m: [String: Any] = ["t": "draftStart", "id": id]
        if let seed { m["seed"] = seed }
        send(m)
    }

    /// A saved draft again (from the lobby's list): into the deck builder with my saved deck, or into its
    /// tournament when one is going on.
    func openDraft(name: String) {
        resetDraft()
        draftWaiting = true
        draftShowTournament = true
        status = .drafting
        send(["t": "draftOpen", "name": name])
    }

    func requestDraftList() {
        send(["t": "draftList"])
    }

    /// The tournament of the draft in the deck builder: its standings, or (start) begins it.
    func requestTournament(start: Bool = false, seed: Int? = nil) {
        guard let d = draftDone else { return }
        if start { draftShowTournament = true }
        var m: [String: Any] = ["t": "draftTournament", "name": d.name]
        if start { m["start"] = true }
        if let seed { m["seed"] = seed }
        send(m)
    }

    /// Plays my match of the tournament's round; its result comes back as new standings when the game ends.
    func playTournamentMatch() {
        guard let d = draftDone, draftTournament?.next != nil else { return }
        prepareGame()
        draftGame = true
        draftScreen = .tournament
        GameStats.shared.begin(mode: "draft", difficulty: aiLevel, tournament: true, myDeck: d.name)
        startDraftGame(["name": d.name, "tournament": true], deck: d.name)
    }

    /// The lobby's AI difficulty, for draft games.
    var aiLevel: String {
        let level = Prefs.store.string(forKey: "lobby.aiLevel") ?? "normal"
        return ["easy", "normal", "hard"].contains(level) ? level : "normal"
    }

    /// Where leaving a game goes: the lobby, or back to the draft's deck builder or tournament.
    var backTitle: String {
        !draftGame ? "Back to the menu" : draftScreen == .tournament ? "Back to the tournament" : "Back to the deck"
    }
    var backTitleCaps: String {
        !draftGame ? "Back to the Menu" : draftScreen == .tournament ? "Back to the Tournament" : "Back to the Deck"
    }

    private func resetDraft() {
        draftBuild = DraftBuild()
        draftGame = false
        draftScreen = .builder
        draftTournament = nil
        draftTournamentKnown = false
        draftShowTournament = false
        draftSuggestion = nil
        draftSaved = nil
        draftPack = nil
        draftDone = nil
        draftError = nil
    }

    /// Picks the card at that place in the pack in front of me.
    func draftPick(_ index: Int) {
        guard !draftWaiting, let pack = draftPack, pack.cards.indices.contains(index) else { return }
        draftWaiting = true
        send(["t": "draftPick", "card": index])
    }

    func leaveDraft() {
        status = .lobby
        resetDraft()
        draftWaiting = false
        requestDraftList()
    }

    /// Plays my saved deck against the AI drafter in that seat (1 to 7), 1v1 at 20 life.
    func playDraft(opponent seat: Int) {
        guard let d = draftDone else { return }
        prepareGame()
        draftGame = true
        draftScreen = .builder
        GameStats.shared.begin(mode: "draft", difficulty: aiLevel, myDeck: d.name)
        startDraftGame(["name": d.name, "opponent": seat], deck: d.name)
    }

    /// Starts a draft game, seeded like every game, and opens its journal (GameJournal.swift).
    private func startDraftGame(_ draft: [String: Any], deck: String) {
        let seed = GameJournal.newSeed()
        let start: [String: Any] = ["t": "start", "draft": draft, "difficulty": aiLevel, "seed": seed]
        GameJournal.shared.begin(.init(seed: seed, mode: "draft", difficulty: aiLevel, command: start,
                                       decks: [.init(sent: "draft:" + deck, name: deck)]))
        send(start)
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
    @AppStorage("draft.tab") private var tab = "new"
    @State private var search = ""
    @State private var savedChoice: String?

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
        VStack(alignment: .leading, spacing: Metric.space("draft.chooser.stack", 12)) {
            Segmented(selection: $tab, options: [("new", "New Draft"), ("saved", engine.draftList.map { "Your Drafts (\($0.count))" } ?? "Your Drafts")], fill: true)
                .frame(width: Metric.size("draft.chooser.tabs", 280))
            if tab == "saved" {
                savedDrafts
            } else {
                newDraft
            }
        }
        .onAppear {
            engine.requestDraftSets()
            engine.requestDraftList()
        }
        .onChange(of: engine.draftSets?.sets.count) { _, _ in
            // the newest set to start with
            if chosen == nil, let first = engine.draftSets?.sets.first { choice = first.id }
        }
    }

    /// Drafts kept in Forge's draft folder: open one again to build, practice or carry on with its tournament.
    @ViewBuilder private var savedDrafts: some View {
        let list = engine.draftList ?? []
        List(selection: Binding(get: { savedChoice ?? list.first?.id }, set: { savedChoice = $0 })) {
            ForEach(list) { d in
                VStack(alignment: .leading, spacing: Metric.space("draft.saved.rowGap", 2)) {
                    Text(d.name).font(.system(size: Metric.font("draft.saved.name", 13), weight: .medium)).foregroundStyle(Theme.ink).lineLimit(1)
                    Text(d.status).font(.system(size: Metric.font("draft.saved.status", 11))).foregroundStyle(d.tournament.map { $0.finished ? Theme.dim : Theme.actionable } ?? Theme.dim)
                }
                .padding(.vertical, Metric.space("draft.saved.rowPad", 2))
                .tag(d.id)
                .contentShape(Rectangle())
                .onTapGesture(count: 2) { engine.openDraft(name: d.name) }
            }
        }
        .listStyle(.inset(alternatesRowBackgrounds: true))
        .frame(height: Metric.size("draft.chooser.listHeight", 340) + Metric.size("draft.chooser.noteHeight", 32) + Metric.size("draft.saved.extraHeight", 26))
        .clipShape(RoundedRectangle(cornerRadius: Metric.radius("draft.chooser.list", 6)))
        .overlay {
            if engine.draftList == nil {
                ProgressView().controlSize(.small)
            } else if list.isEmpty {
                Text("No drafts yet. Every draft you finish is kept here.").font(.system(size: Metric.font("draft.chooser.empty", 12))).foregroundStyle(Theme.dim)
            }
        }
        HStack {
            Text("Kept in Forge's draft folder").font(.system(size: Metric.font("draft.chooser.count", 11))).foregroundStyle(Theme.dim)
            Spacer()
            Button("Open") {
                if let name = savedChoice ?? list.first?.id { engine.openDraft(name: name) }
            }
            .keyboardShortcut(.defaultAction).buttonStyle(.primary)
            .controlSize(.large)
            .disabled(list.isEmpty)
        }
    }

    @ViewBuilder private var newDraft: some View {
        VStack(alignment: .leading, spacing: Metric.space("draft.chooser.stack", 12)) {
            if let lists = engine.draftSets {
                TextField("Search by name, set code or year", text: $search)
                    .textFieldStyle(DemoFieldStyle())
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
                .frame(height: Metric.size("draft.chooser.listHeight", 340))
                .clipShape(RoundedRectangle(cornerRadius: Metric.radius("draft.chooser.list", 6)))
                .overlay {
                    if sets.isEmpty && cubes.isEmpty {
                        Text("Nothing matches “\(search)”.").font(.system(size: Metric.font("draft.chooser.empty", 12))).foregroundStyle(Theme.dim)
                    }
                }
                Text(note(chosen))
                    .font(.system(size: Metric.font("draft.chooser.note", 12))).foregroundStyle(Theme.dim)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, minHeight: Metric.size("draft.chooser.noteHeight", 32), alignment: .topLeading)
                HStack {
                    Text("\(lists.sets.count) sets and \(lists.cubes.count) cubes").font(.system(size: Metric.font("draft.chooser.count", 11))).foregroundStyle(Theme.dim)
                    Spacer()
                    Button("Start draft") {
                        if let c = chosen { engine.startDraft(id: c.id) }
                    }
                    .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    .controlSize(.large)
                    .disabled(chosen == nil)
                }
            } else {
                HStack(spacing: Metric.space("draft.chooser.loading", 10)) {
                    ProgressView().controlSize(.small)
                    Text("Reading the sets Forge has boosters for…").font(.system(size: Metric.font("draft.chooser.empty", 12))).foregroundStyle(Theme.dim)
                }
                .frame(maxWidth: .infinity, minHeight: Metric.size("draft.chooser.loadingHeight", 200))
            }
        }
    }

    private func row(_ s: DraftSet) -> some View {
        HStack(spacing: Metric.space("draft.set.row", 8)) {
            Text(s.name).font(.system(size: Metric.font("draft.set.name", 13))).foregroundStyle(Theme.ink).lineLimit(1)
            if let code = s.code {
                Text(code).font(.system(size: Metric.font("draft.set.code", 11), design: .monospaced)).foregroundStyle(Theme.dim)
            }
            Spacer()
            if s.isCube {
                Text("\(s.cards ?? 0) cards").font(.system(size: Metric.font("draft.set.detail", 11))).foregroundStyle(Theme.dim)
            } else {
                Text(s.year).font(.system(size: Metric.font("draft.set.detail", 11)).monospacedDigit()).foregroundStyle(Theme.dim)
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
            if engine.draftScreen == .tournament, let t = engine.draftTournament {
                TournamentView(done: done, tournament: t)
            } else {
                DeckBuilderView(done: done)
            }
        } else if let error = engine.draftError {
            VStack(spacing: Metric.space("status.retry", 16)) {
                StatusView(title: "The draft could not go on", detail: error, spinning: false)
                Button("Back to the menu") { engine.leaveDraft() }.controlSize(.large)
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
            VStack(alignment: .leading, spacing: Metric.space("draft.pick.stack", 10)) {
                header
                PackGrid(cards: pack.cards, selected: $selected, hovered: $hovered, waiting: engine.draftWaiting) { engine.draftPick($0) }
                footer
            }
            .padding(Metric.space("draft.pick.padding", 16))
            DraftPicksPane(picks: pack.picks, shown: shownCard, inspected: $inspected)
                .frame(width: Metric.size("draft.pane.width", 310))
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
        HStack(alignment: .firstTextBaseline, spacing: Metric.space("draft.header.gap", 12)) {
            Text(pack.name).font(.display(Metric.font("draft.pick.title", 22), .bold)).tracking(-0.2).foregroundStyle(Theme.ink)
            Text("Pack \(pack.pack) of \(pack.packs), pick \(pack.pick)")
                .font(.system(size: Metric.font("draft.pick.progress", 15), weight: .medium)).foregroundStyle(Theme.ink)
            Text("· passing \(pack.pack % 2 == 1 ? "left" : "right")").font(.system(size: Metric.font("draft.pick.passing", 12))).foregroundStyle(Theme.dim)
            Spacer()
            Text("\(pack.picks.count) of \(total) picks").font(.system(size: Metric.font("draft.pick.count", 12)).monospacedDigit()).foregroundStyle(Theme.dim)
            Button("Leave Draft…") { confirmLeave = true }
        }
    }

    private var footer: some View {
        HStack(spacing: Metric.space("draft.pick.footer", 12)) {
            if engine.draftWaiting {
                ProgressView().controlSize(.small)
                Text("The other drafters are picking…").font(.system(size: Metric.font("draft.pick.hint", 12))).foregroundStyle(Theme.dim)
            } else if let selected, pack.cards.indices.contains(selected) {
                Text("Take \(pack.cards[selected].name)?").font(.system(size: Metric.font("draft.pick.take", 13))).foregroundStyle(Theme.ink)
            } else {
                Text("Click a card to choose it, click it again (or press Return) to take it.")
                    .font(.system(size: Metric.font("draft.pick.hint", 12))).foregroundStyle(Theme.dim)
            }
            Spacer()
            Button("Pick") { if let selected { engine.draftPick(selected) } }
                .keyboardShortcut(.defaultAction).buttonStyle(.primary)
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

    private static var spacing: CGFloat { Metric.space("draft.pack.grid", 10) }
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
        return (best.columns, min(best.width, Metric.size("draft.pack.cardMax", 300)).rounded(.down))
    }

    var body: some View {
        GeometryReader { geo in
            let fit = Self.layout(count: cards.count, in: geo.size)
            // too small to read with every card in view: as many columns as fit at the smallest width, and scroll
            let floor = Metric.size("draft.pack.cardMin", 140)
            let width = max(fit.width, floor)
            let columns = fit.width >= floor ? fit.columns : max(1, Int((geo.size.width + Self.spacing) / (width + Self.spacing)))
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
            .animation(.easeOut(duration: Metric.time("draft.pack.waitFade", 0.15)), value: waiting)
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
        .overlay(RoundedRectangle(cornerRadius: corner).strokeBorder(selected ? Theme.chosen : Theme.shade(.medium), lineWidth: selected ? Metric.border("draft.face.chosen", 4) : Metric.border("draft.face.plain", 1)))
        .shadow(color: selected ? Theme.chosen.opacity(0.6) : Theme.shade(.medium), radius: selected ? 10 : 4, y: 2)
        .scaleEffect(selected ? 1.03 : 1)
        .animation(.spring(response: Metric.time("draft.face.pick.response", 0.25), dampingFraction: Metric.time("draft.face.pick.damping", 0.7)), value: selected)
        .contentShape(Rectangle())
        .help("\(card.name) · \(card.rarityName)")
    }

    private var textFace: some View {
        VStack(alignment: .leading, spacing: Metric.space("draft.face.stack", 4)) {
            HStack(alignment: .top) {
                Text(card.name).font(.system(size: max(10, width * 0.075), weight: .semibold)).foregroundStyle(Theme.ink)
                    .lineLimit(2)
                Spacer(minLength: 2)
                ManaCostView(symbols: card.costSymbols, size: max(9, width * 0.065))
            }
            Text(card.type).font(.system(size: max(9, width * 0.058))).foregroundStyle(Theme.dim).lineLimit(2)
            Rectangle().fill(card.rarityColor).frame(height: Metric.size("draft.face.rarityBar", 2))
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
        VStack(spacing: Metric.space("sidebar.sections", 10)) {
            SideCard {
                DraftInspector(card: shown)
                    .frame(height: Metric.size("draft.picks.inspector", 360), alignment: .top)
            }
            SideCard { VStack(alignment: .leading, spacing: Metric.space("draft.pane.stack", 12)) {
            HStack(alignment: .firstTextBaseline) {
                Text("Your picks").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
                Text("\(picks.count)").font(.system(size: Metric.font("draft.picks.count", 12)).monospacedDigit()).foregroundStyle(Theme.dim)
                Spacer()
                ColorTally(cards: picks)
            }
            ManaCurve(cards: picks)
            ScrollView {
                VStack(alignment: .leading, spacing: Metric.space("draft.picks.groups", 10)) {
                    if picks.isEmpty {
                        Text("Nothing yet.").font(.system(size: Metric.font("draft.picks.empty", 12))).foregroundStyle(Theme.dim)
                    }
                    ForEach(DraftGroup.allCases, id: \.self) { g in
                        let cards = picks.filter { $0.group == g }.sorted { ($0.cmc, $0.name) < ($1.cmc, $1.name) }
                        if !cards.isEmpty {
                            VStack(alignment: .leading, spacing: Metric.space("draft.picks.rows", 3)) {
                                HStack(spacing: Metric.space("draft.picks.groupHead", 5)) {
                                    if let s = g.symbol { ManaCostView(symbols: [s], size: Metric.size("draft.picks.groupSymbol", 11)) }
                                    Text("\(g.title) \(cards.count)").font(.system(size: Metric.font("draft.picks.group", 11), weight: .semibold)).foregroundStyle(Theme.dim)
                                }
                                ForEach(Array(cards.enumerated()), id: \.offset) { _, c in
                                    HStack(spacing: Metric.space("draft.picks.row", 6)) {
                                        Circle().fill(c.rarityColor).frame(width: Metric.size("draft.picks.rarityDot", 5), height: Metric.size("draft.picks.rarityDot", 5))
                                        Text(c.name).font(.system(size: Metric.font("draft.picks.name", 12))).foregroundStyle(Theme.ink).lineLimit(1)
                                        Spacer(minLength: 4)
                                        ManaCostView(symbols: c.costSymbols, size: Metric.size("draft.picks.cost", 10))
                                    }
                                    .contentShape(Rectangle())
                                    .onTapGesture { inspected = c }
                                    .background(inspected == c ? Theme.chosen.opacity(0.18) : .clear, in: RoundedRectangle(cornerRadius: Metric.radius("draft.picks.row", 3)))
                                }
                            }
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        } }
            .frame(maxHeight: .infinity, alignment: .top)
        }
        .padding(Metric.space("sidebar.inset", 10))
        .background(Theme.shade(.soft).ignoresSafeArea())
        .overlay(alignment: .leading) { Rectangle().fill(Theme.wash(.faint)).frame(width: Metric.border("panelEdge", 1)).ignoresSafeArea() }
    }
}

/// How many cards of each color: a spell of two colors counts for both.
struct ColorTally: View {
    let cards: [DraftCard]

    var body: some View {
        HStack(spacing: Metric.space("draft.tally.gap", 6)) {
            ForEach(["W", "U", "B", "R", "G"], id: \.self) { c in
                let n = cards.filter { !$0.land && $0.colors.contains(c) }.count
                if n > 0 {
                    HStack(spacing: Metric.space("draft.tally.pair", 2)) {
                        ManaCostView(symbols: [c], size: Metric.size("draft.tally.symbol", 10))
                        Text("\(n)").font(.system(size: Metric.font("draft.tally.count", 11)).monospacedDigit()).foregroundStyle(Theme.ink)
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
        HStack(alignment: .bottom, spacing: Metric.space("draft.curve.gap", 6)) {
            ForEach(0..<6, id: \.self) { i in
                VStack(spacing: Metric.space("draft.curve.bar", 2)) {
                    Text(counts[i] > 0 ? "\(counts[i])" : "").font(.system(size: Metric.font("draft.curve.label", 11)).monospacedDigit()).foregroundStyle(Theme.dim)
                    RoundedRectangle(cornerRadius: Metric.radius("draft.curve.bar", 2))
                        .fill(Theme.accent)
                        .frame(height: max(2, CGFloat(counts[i]) / CGFloat(top) * 38))
                    Text(Self.labels[i]).font(.system(size: Metric.font("draft.curve.label", 11))).foregroundStyle(Theme.dim)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .frame(height: Metric.size("draft.curve.height", 62))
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
    private var pool: [DraftCard] { done.spells }
    private var draftedBasics: Int { done.pool.count - pool.count }
    private var deckCards: [DraftCard] { deck.sorted().map { pool[$0] } }
    private var basicCount: Int { basics.values.reduce(0, +) }
    private var total: Int { deck.count + basicCount }
    private var signature: String { engine.draftBuild.signature }
    private var unsaved: Bool { savedAs != signature && total > 0 }

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: Metric.space("draft.builder.stack", 12)) {
                header
                deckColumns
                Divider().overlay(Theme.panelEdge)
                sideboard
            }
            .padding(Metric.space("draft.builder.padding", 16))
            pane.frame(width: Metric.size("draft.pane.width", 310))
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
        HStack(alignment: .firstTextBaseline, spacing: Metric.space("draft.header.gap", 12)) {
            VStack(alignment: .leading, spacing: Metric.space("draft.header.titleGap", 2)) {
                Text("Build your deck").font(.display(Metric.font("draft.title", 28), .bold)).tracking(-0.2).foregroundStyle(Theme.ink)
                Text(done.name).font(.system(size: Metric.font("draft.subtitle", 12))).foregroundStyle(Theme.dim)
            }
            Spacer()
            Text(countText)
                .font(.system(size: Metric.font("draft.builder.count", 13), weight: .semibold).monospacedDigit())
                .foregroundStyle(total >= 40 ? Theme.actionable : Theme.ink)
            Button("Suggest a Deck") { engine.suggestDraftDeck() }
                .help("Forge builds 40 cards from your pool in its two best colors by its rankings")
            Button("Clear") { deck = []; basics = [:] }.disabled(total == 0)
            Button("Save Deck") { engine.saveDraftDeck(deckCards, basics: basics) }.buttonStyle(.primary)
                .keyboardShortcut("s", modifiers: .command)
                .disabled(total == 0)
            Button("Back to the Menu") { if unsaved { confirmLeave = true } else { engine.leaveDraft() } }
        }
    }

    private var countText: String {
        let lands = basicCount + deckCards.filter(\.land).count
        let need = total < 40 ? " · \(40 - total) to go" : ""
        return "\(total) cards, \(lands) lands\(need)"
    }

    /// The deck in columns by mana value, lands last, each column a stack of overlapping cards.
    private var deckColumns: some View {
        let width = Metric.size("draft.deck.cardWidth", 112)
        let strip = Metric.size("draft.deck.strip", 24)
        return ScrollView([.vertical, .horizontal]) {
            HStack(alignment: .top, spacing: Metric.space("draft.deck.columns", 10)) {
                ForEach(0..<7, id: \.self) { col in
                    let cards = deck.sorted().filter { i in
                        let c = pool[i]
                        return col == 6 ? c.land : (!c.land && min(max(c.cmc, 1), 6) - 1 == col)
                    }.sorted { (pool[$0].colors, pool[$0].name) < (pool[$1].colors, pool[$1].name) }
                    VStack(alignment: .leading, spacing: Metric.space("draft.deck.column", 4)) {
                        Text(col == 6 ? "Lands \(cards.count + basicCount)" : "\(Self.columns[col])  \(cards.count)")
                            .font(.system(size: Metric.font("draft.deck.columnHead", 11), weight: .semibold)).foregroundStyle(Theme.dim)
                        VStack(spacing: -(width * 88 / 63 - strip)) {
                            ForEach(cards, id: \.self) { i in
                                card(pool[i], width: width) { deck.remove(i) }
                            }
                        }
                        if col == 6 && basicCount > 0 {
                            Text(Self.basicNames.filter { (basics[$0] ?? 0) > 0 }.map { "\(basics[$0]!) \($0)" }.joined(separator: "\n"))
                                .font(.system(size: Metric.font("draft.deck.basics", 11))).foregroundStyle(Theme.ink)
                        }
                    }
                    .frame(width: width, alignment: .topLeading)
                }
            }
            .padding(.bottom, Metric.space("draft.deck.bottom", 4))
            .overlay {
                if total == 0 {
                    Text("Click a card in the sideboard to add it, or use Suggest a Deck.")
                        .font(.system(size: Metric.font("draft.deck.empty", 12))).foregroundStyle(Theme.dim)
                }
            }
        }
        .frame(minHeight: Metric.size("draft.deck.minHeight", 200), maxHeight: .infinity)
        .layoutPriority(1)
    }

    private var sideboard: some View {
        let rest = pool.indices.filter { !deck.contains($0) && (filter == nil || pool[$0].group == filter) }
            .sorted { (pool[$0].group.rawValue, pool[$0].cmc, pool[$0].name) < (pool[$1].group.rawValue, pool[$1].cmc, pool[$1].name) }
        return VStack(alignment: .leading, spacing: Metric.space("draft.sideboard.stack", 8)) {
            HStack(spacing: Metric.space("draft.sideboard.head", 6)) {
                Text("Sideboard \(pool.count - deck.count)").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
                if draftedBasics > 0 {
                    Text("(\(draftedBasics) basic lands drafted left out: basics are free)").font(.system(size: Metric.font("draft.sideboard.note", 11))).foregroundStyle(Theme.dim)
                }
                Spacer()
                chip(nil, "All")
                ForEach(DraftGroup.allCases, id: \.self) { g in
                    if pool.contains(where: { $0.group == g }) { chip(g, g.symbol == nil ? g.title : nil) }
                }
            }
            ScrollView {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: Metric.size("draft.sideboard.cardWidth", 100), maximum: Metric.size("draft.sideboard.cardMax", 110)), spacing: Metric.space("draft.sideboard.grid", 8))], alignment: .leading, spacing: Metric.space("draft.sideboard.grid", 8)) {
                    ForEach(rest, id: \.self) { i in
                        card(pool[i], width: Metric.size("draft.sideboard.cardWidth", 100)) { deck.insert(i) }
                    }
                }
            }
        }
        .frame(height: Metric.size("draft.sideboard.height", 290))
    }

    private func chip(_ g: DraftGroup?, _ label: String?) -> some View {
        Button {
            filter = g
        } label: {
            HStack(spacing: Metric.space("draft.chip.gap", 3)) {
                if let s = g?.symbol { ManaCostView(symbols: [s], size: Metric.size("draft.chip.symbol", 11)) }
                if let label { Text(label).font(.system(size: Metric.font("draft.chip.label", 11))) }
            }
            .padding(.horizontal, Metric.space("draft.chip.padX", 6)).padding(.vertical, Metric.space("draft.chip.padY", 3))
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
        VStack(spacing: Metric.space("sidebar.sections", 10)) {
            SideCard {
                DraftInspector(card: hovered).frame(height: Metric.size("draft.builder.inspector", 250), alignment: .top)
            }
            SideCard { VStack(alignment: .leading, spacing: Metric.space("draft.pane.stack", 12)) {
            Text("Basic lands").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
            ForEach(Self.basicNames, id: \.self) { name in
                HStack(spacing: Metric.space("draft.basics.row", 8)) {
                    ManaCostView(symbols: [Self.basicSymbols[name]!], size: Metric.size("draft.basics.symbol", 13))
                    Text(name).font(.system(size: Metric.font("draft.basics.name", 12))).foregroundStyle(Theme.ink)
                    Spacer()
                    StepControl(value: Binding(get: { basics[name] ?? 0 }, set: { basics[name] = max(0, $0) }), range: 0...40, label: name)
                }
            }
            RowDivider()
            HStack {
                Text("Spells by mana value").font(.system(size: Metric.font("draft.pane.subheading", 11), weight: .semibold)).foregroundStyle(Theme.dim)
                Spacer()
                ColorTally(cards: deckCards)
            }
            ManaCurve(cards: deckCards)
            if let r = engine.draftSaved {
                Text(r.message ?? (r.ok ? "Saved." : "Not saved."))
                    .font(.system(size: Metric.font("draft.builder.saved", 12))).foregroundStyle(r.ok ? Theme.actionable : Theme.danger)
                    .fixedSize(horizontal: false, vertical: true)
            } else if unsaved {
                Text("Not saved yet.").font(.system(size: Metric.font("draft.builder.saved", 12))).foregroundStyle(Theme.dim)
            }
            RowDivider()
            tournament
            HStack(spacing: Metric.space("draft.practice.row", 8)) {
                Text("Practice").font(.system(size: Metric.font("draft.practice.label", 13))).foregroundStyle(Theme.dim)
                PopUp(label: done.drafters.first { $0.seat == opponent }.map { "\($0.name) (\($0.colors.isEmpty ? "colorless" : $0.colors))" } ?? "Choose…") {
                    Picker("Practice", selection: $opponent) {
                        ForEach(done.drafters) { d in
                            Text("\(d.name) (\(d.colors.isEmpty ? "colorless" : d.colors))").tag(d.seat)
                        }
                    }
                }
                .frame(maxWidth: .infinity)
                Button("Play") { engine.playDraft(opponent: opponent) }
                    .disabled(!ready)
                    .help(!ready ? "Save the deck first" : "A practice game against this drafter's deck, one on one at 20 life; it doesn't count in the tournament")
            }
            if savedAs != signature && total >= 40 {
                Text("Save the deck to play it.").font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim)
            }
            Spacer(minLength: 0)
        } }
            .frame(maxHeight: .infinity, alignment: .top)
        }
        .padding(Metric.space("sidebar.inset", 10))
        .background(Theme.shade(.soft).ignoresSafeArea())
        .overlay(alignment: .leading) { Rectangle().fill(Theme.wash(.faint)).frame(width: Metric.border("panelEdge", 1)).ignoresSafeArea() }
    }

    /// The deck is saved as it is, and legal: it can be played.
    private var ready: Bool { savedAs == signature && total >= 40 }

    /// The tournament: start it, carry on with it, or see how it ended.
    @ViewBuilder private var tournament: some View {
        HStack(alignment: .center, spacing: Metric.space("draft.tournament.row", 8)) {
            VStack(alignment: .leading, spacing: Metric.space("draft.header.titleGap", 2)) {
                Text("Tournament").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
                Text(tournamentNote).font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 4)
            if let t = engine.draftTournament {
                Button(t.finished ? "Results" : "Continue") { engine.draftScreen = .tournament }
                    .controlSize(.large)
                    .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    .disabled(!t.finished && !ready)
                    .help(!t.finished && !ready ? "Save the deck first" : "")
            } else {
                Button("Start") { engine.requestTournament(start: true) }
                    .controlSize(.large)
                    .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    .disabled(!ready || !engine.draftTournamentKnown)
                    .help(!ready ? "Save the deck first" : "Three rounds against the other drafters")
            }
        }
    }

    private var tournamentNote: String {
        guard let t = engine.draftTournament else {
            return "Three rounds against the other drafters, one game each, paired by record."
        }
        if t.finished { return "Over: you finished \(ordinal(t.me.place)), \(t.me.text)." }
        return "Round \(t.round) of \(t.rounds), you are \(t.me.text)."
    }

    /// Forge's suggestion as my deck: its pool cards by printing (else by name), its basic lands by count.
    private func apply(_ s: DraftSuggestion) {
        deck = DraftBuild.places(of: s.main, in: pool)
        basics = s.basics
    }
}

/// A draft card read in the side pane: the scan of the printing drafted, its name, cost, type and rules.
struct DraftInspector: View {
    let card: DraftCard?
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("draft.inspector.stack", 8)) {
            if let card {
                let img = showImages ? card.image(images) : nil
                if let img {
                    Image(nsImage: img).resizable().aspectRatio(contentMode: .fit)
                        .clipShape(RoundedRectangle(cornerRadius: Metric.radius("draft.inspector.card", 10)))
                        .frame(maxWidth: .infinity)
                }
                HStack(alignment: .firstTextBaseline) {
                    Text(card.name).font(.system(size: Metric.font("draft.inspector.name", 15), weight: .semibold)).foregroundStyle(Theme.ink)
                    Spacer()
                    ManaCostView(symbols: card.costSymbols, size: Metric.size("draft.inspector.cost", 14))
                }
                HStack(spacing: Metric.space("draft.inspector.typeRow", 6)) {
                    Text(card.type).font(.system(size: Metric.font("draft.inspector.type", 12))).foregroundStyle(Theme.dim)
                    Spacer()
                    Text("\(card.set) · \(card.rarityName)").font(.system(size: Metric.font("draft.inspector.set", 11))).foregroundStyle(card.rarityColor)
                }
                if img == nil {
                    ScrollView {
                        Text(Card.plain(card.text)).font(.system(size: Metric.font("draft.inspector.text", 12))).foregroundStyle(Theme.ink)
                            .frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled)
                    }
                    if let p = card.power, let t = card.toughness {
                        Text("\(p)/\(t)").font(.system(size: Metric.font("draft.inspector.strength", 13), weight: .bold, design: .rounded)).foregroundStyle(Theme.ink)
                    }
                }
            } else {
                EmptyState(symbol: "rectangle.portrait.on.rectangle.portrait", text: "Point at a card to read it")
                    .frame(maxWidth: .infinity, minHeight: Metric.size("draft.inspector.emptyHeight", 80))
            }
        }
        .task(id: card?.name) { if showImages { card?.loadImage() } }
    }
}

// MARK: - the tournament

/// Between the rounds: the standings, every result so far, and my next match; at the end, my place.
struct TournamentView: View {
    @EnvironmentObject var engine: Engine
    let done: DraftDone
    let tournament: DraftTournament

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: Metric.space("draft.tournament.stack", 16)) {
                header
                HStack(alignment: .top, spacing: Metric.space("draft.tournament.columns", 24)) {
                    standings.frame(width: Metric.size("draft.standings.width", 420))
                    results.frame(maxWidth: .infinity, alignment: .topLeading)
                }
                myDeck.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
            .padding(Metric.space("draft.tournament.padding", 20))
            pane.frame(width: Metric.size("draft.tournament.paneWidth", 330))
        }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline, spacing: Metric.space("draft.header.gap", 12)) {
            VStack(alignment: .leading, spacing: Metric.space("draft.header.titleGap", 2)) {
                Text(tournament.finished ? "Tournament over" : "Round \(tournament.round) of \(tournament.rounds)")
                    .font(.display(Metric.font("draft.title", 28), .bold)).tracking(-0.2).foregroundStyle(Theme.ink)
                Text(done.name).font(.system(size: Metric.font("draft.subtitle", 12))).foregroundStyle(Theme.dim)
            }
            Spacer()
            Button("Edit Deck") { engine.draftScreen = .builder }
                .help("Change your deck between rounds; save it to play it")
            Button("Back to the Menu") { engine.leaveDraft() }
                .help("The tournament is saved: open it again from Your drafts")
        }
    }

    private var standings: some View {
        VStack(alignment: .leading, spacing: Metric.space("draft.standings.stack", 6)) {
            Text("Standings").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
            VStack(spacing: 0) {
                row(place: "", name: "Player", colors: nil, record: "Record", points: "Points")
                    .font(.system(size: Metric.font("draft.standings.head", 11), weight: .semibold)).foregroundStyle(Theme.dim)
                    .padding(.bottom, Metric.space("draft.standings.headGap", 4))
                ForEach(tournament.standings) { p in
                    row(place: "\(p.place)", name: p.seat == 0 ? "You" : p.name, colors: p.colors, record: p.record, points: "\(p.points)")
                        .font(.system(size: Metric.font("draft.standings.row", 13), weight: p.seat == 0 ? .bold : .regular))
                        .foregroundStyle(Theme.ink)
                        .padding(.vertical, Metric.space("draft.standings.rowPad", 5))
                        .background(p.seat == 0 ? Theme.chosen.opacity(0.18) : Color.clear, in: RoundedRectangle(cornerRadius: Metric.radius("draft.standings.row", 4)))
                }
            }
            .padding(Metric.space("draft.standings.padding", 10))
            .background(Theme.panel.opacity(0.6), in: RoundedRectangle(cornerRadius: Metric.radius("draft.standings.table", 8)))
            Text("Three points for a win, one for a draw. Ties go to the player whose opponents did better.")
                .font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim)
        }
    }

    private func row(place: String, name: String, colors: String?, record: String, points: String) -> some View {
        HStack(spacing: Metric.space("draft.standings.cells", 12)) {
            Text(place).monospacedDigit().foregroundStyle(Theme.dim).frame(width: Metric.size("draft.standings.place", 18), alignment: .trailing)
            Text(name).lineLimit(1).frame(maxWidth: .infinity, alignment: .leading)
            Group {
                if let colors { ManaCostView(symbols: colors.map(String.init), size: Metric.size("draft.standings.symbol", 13)) } else { Text("Colors") }
            }
            .frame(width: Metric.size("draft.standings.colors", 70), alignment: .leading)
            Text(record).monospacedDigit().frame(width: Metric.size("draft.standings.record", 50), alignment: .trailing)
            Text(points).monospacedDigit().frame(width: Metric.size("draft.standings.points", 44), alignment: .trailing)
        }
        .padding(.horizontal, Metric.space("draft.standings.rowPadX", 6))
    }

    /// Every round side by side, the first on the left; a round not reached yet has no pairings.
    private var results: some View {
        HStack(alignment: .top, spacing: Metric.space("draft.results.columns", 12)) {
            ForEach(0..<max(tournament.rounds, tournament.matches.count), id: \.self) { i in
                VStack(alignment: .leading, spacing: Metric.space("draft.results.round", 4)) {
                    Text("Round \(i + 1)").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold))
                        .foregroundStyle(i < tournament.matches.count ? Theme.ink : Theme.dim)
                    if i < tournament.matches.count {
                        ForEach(Array(tournament.matches[i].enumerated()), id: \.offset) { _, m in match(m) }
                    } else {
                        Text("Paired after round \(i).").font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(Metric.space("draft.results.matchPad", 8))
                            .background(Theme.panel.opacity(0.3), in: RoundedRectangle(cornerRadius: Metric.radius("draft.results.match", 6)))
                    }
                }
                .frame(maxWidth: .infinity, alignment: .topLeading)
            }
        }
    }

    /// One match: the two players, the winner marked and the loser dimmed; mine stands out as my row of the standings does.
    private func match(_ m: TournamentMatch) -> some View {
        let mine = m.a == 0 || m.b == 0
        return VStack(alignment: .leading, spacing: Metric.space("draft.results.players", 3)) {
            player(m.a == 0 ? "You" : m.aName, won: m.winner == m.a, lost: m.winner != nil && m.winner != m.a && m.winner != -1, mine: m.a == 0)
            if let b = m.b {
                player(b == 0 ? "You" : m.bName, won: m.winner == b, lost: m.winner != nil && m.winner != b && m.winner != -1, mine: b == 0)
            } else {
                Text("Bye").font(.system(size: Metric.font("draft.results.line", 13))).foregroundStyle(Theme.dim)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(Metric.space("draft.results.matchPad", 8))
        .background(mine ? Theme.chosen.opacity(0.18) : Theme.panel.opacity(0.6), in: RoundedRectangle(cornerRadius: Metric.radius("draft.results.match", 6)))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(line(m))
    }

    private func player(_ name: String, won: Bool, lost: Bool, mine: Bool) -> some View {
        HStack(spacing: Metric.space("draft.results.mark", 4)) {
            Text(name).lineLimit(1)
                .font(.system(size: Metric.font("draft.results.line", 13), weight: mine || won ? .semibold : .regular))
                .foregroundStyle(lost ? Theme.dim : Theme.ink)
            Spacer(minLength: 0)
            if won {
                Image(systemName: "checkmark").font(.system(size: Metric.font("draft.results.mark", 10), weight: .bold)).foregroundStyle(Theme.actionable)
            }
        }
    }

    /// The deck I play, as last built: how it is made up, and its cards by mana value. It fills what is left of the window.
    private var myDeck: some View {
        let spells = done.spells
        let cards = engine.draftBuild.deck.sorted().compactMap { $0 < spells.count ? spells[$0] : nil }
            .sorted { ($0.land ? 99 : $0.cmc, $0.name) < ($1.land ? 99 : $1.cmc, $1.name) }
        let basics = DeckBuilderView.basicNames.compactMap { n in (engine.draftBuild.basics[n] ?? 0) > 0 ? "\(engine.draftBuild.basics[n]!) \(n)" : nil }
        let lands = engine.draftBuild.basics.values.reduce(0, +) + cards.filter(\.land).count
        return VStack(alignment: .leading, spacing: Metric.space("draft.standings.stack", 6)) {
            HStack(alignment: .firstTextBaseline, spacing: Metric.space("draft.header.gap", 12)) {
                Text("Your deck").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.ink)
                Text("\(cards.count + engine.draftBuild.basics.values.reduce(0, +)) cards: \(cards.count - cards.filter(\.land).count) spells, \(lands) lands")
                    .font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim)
            }
            HStack(alignment: .top, spacing: Metric.space("draft.tournament.columns", 24)) {
                VStack(alignment: .leading, spacing: Metric.space("draft.deck.summary", 10)) {
                    ColorTally(cards: cards)
                    ManaCurve(cards: cards)
                    if !basics.isEmpty {
                        Text(basics.joined(separator: " · ")).font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .frame(width: Metric.size("draft.deck.summaryWidth", 190), alignment: .leading)
                ScrollView {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: Metric.size("draft.deck.card", 84)), spacing: Metric.space("draft.deck.grid", 8))],
                              alignment: .leading, spacing: Metric.space("draft.deck.grid", 8)) {
                        ForEach(Array(cards.enumerated()), id: \.offset) { _, c in
                            GeometryReader { geo in DraftCardFace(card: c, width: geo.size.width) }
                                .aspectRatio(63.0 / 88.0, contentMode: .fit)
                        }
                    }
                    .padding(Metric.space("draft.deck.gridPad", 4))
                }
            }
            .padding(Metric.space("draft.standings.padding", 10))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .background(Theme.panel.opacity(0.6), in: RoundedRectangle(cornerRadius: Metric.radius("draft.standings.table", 8)))
        }
    }

    /// "Jessica beat Gavin", "You lost to Lilian", "Nolan has a bye", "You and Gavin: to play".
    private func line(_ m: TournamentMatch) -> String {
        let a = m.a == 0 ? "You" : m.aName
        guard let b = m.b else { return "\(a) \(m.a == 0 ? "have" : "has") a bye" }
        let bn = b == 0 ? "You" : m.bName
        guard let w = m.winner else { return "\(a) and \(bn): to play" }
        if w == -1 { return "\(a) and \(bn) drew" }
        if m.a == 0 || b == 0 {
            let other = m.a == 0 ? bn : a
            return w == 0 ? "You beat \(other)" : "You lost to \(other)"
        }
        return w == m.a ? "\(a) beat \(bn)" : "\(bn) beat \(a)"
    }

    private var pane: some View {
        VStack(alignment: .leading, spacing: Metric.space("draft.match.stack", 14)) {
            if let next = tournament.next {
                Text("Your match").font(.system(size: Metric.font("draft.pane.heading", 13), weight: .semibold)).foregroundStyle(Theme.dim)
                VStack(alignment: .leading, spacing: Metric.space("draft.match.block", 6)) {
                    Text("Round \(tournament.round)").font(.system(size: Metric.font("draft.match.round", 12))).foregroundStyle(Theme.dim)
                    Text(next.name).font(.system(size: Metric.font("draft.match.opponent", 22), weight: .bold)).foregroundStyle(Theme.ink)
                    HStack(spacing: Metric.space("draft.match.colors", 6)) {
                        ManaCostView(symbols: next.colors.map(String.init), size: Metric.size("draft.match.symbol", 16))
                        Text(colorName(next.colors)).font(.system(size: Metric.font("draft.match.colorName", 12))).foregroundStyle(Theme.dim)
                    }
                }
                Text("You are \(tournament.me.text), \(ordinal(tournament.me.place)) of \(tournament.standings.count). One game, 20 life; the AI plays at the lobby's difficulty (\(engine.aiLevel)).")
                    .font(.system(size: Metric.font("draft.match.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                Button {
                    engine.playTournamentMatch()
                } label: {
                    Text("Play Round \(tournament.round)").frame(maxWidth: .infinity)
                }
                .controlSize(.large)
                .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                if engine.draftBuild.savedAs != engine.draftBuild.signature {
                    Text("Your deck has changes that aren't saved: the deck as last saved plays.")
                        .font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.danger).fixedSize(horizontal: false, vertical: true)
                }
                Text("Leaving the game before it ends doesn't count: you play the match again.")
                    .font(.system(size: Metric.font("draft.pane.note", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            } else if tournament.finished {
                let place = tournament.me.place
                Image(systemName: place == 1 ? "trophy.fill" : "flag.checkered")
                    .font(.system(size: Metric.font("draft.match.trophy", 30))).foregroundStyle(place == 1 ? Theme.actionable : Theme.dim)
                Text(place == 1 ? "You won the tournament" : "You finished \(ordinal(place))")
                    .font(.display(Metric.font("draft.title", 28), .bold)).tracking(-0.2).foregroundStyle(Theme.ink)
                Text("\(tournament.me.text) after \(tournament.rounds) rounds, \(ordinal(place)) of \(tournament.standings.count).")
                    .font(.system(size: Metric.font("draft.match.result", 13))).foregroundStyle(Theme.ink)
                Text("The draft and your deck stay saved. Open them again from Play > Draft > Your Drafts to build again or play practice games.")
                    .font(.system(size: Metric.font("draft.match.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
            if let e = engine.draftError {
                Text(e).font(.system(size: Metric.font("draft.error", 12))).foregroundStyle(Theme.danger).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
        .padding(Metric.space("draft.tournament.panePadding", 16))
        .background(Theme.shade(.soft).ignoresSafeArea())
        .overlay(alignment: .leading) { Rectangle().fill(Theme.wash(.faint)).frame(width: Metric.border("panelEdge", 1)).ignoresSafeArea() }
    }

    private func colorName(_ c: String) -> String {
        let names: [Character: String] = ["W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"]
        let parts = c.compactMap { names[$0] }
        switch parts.count {
        case 0: return "colorless"
        case 1: return parts[0]
        default: return parts.dropLast().joined(separator: ", ") + " and " + parts.last!
        }
    }
}
