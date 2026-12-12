import AppKit
import SwiftUI
import UniformTypeIdentifiers

// The main menu: what the app opens on and comes back to after a game. The right-hand pane holds one page at a time;
// a row opens the page under it and Back (top left of the pane, or Escape) goes up again.
//
//   Main menu ─ Play ─ Commander Quickplay, Draft Quickplay (start at once), Commander, Draft (setup pages)
//             ├ Stats (laid out, nothing recorded yet)
//             ├ Manage ─ Decks ─ a deck, Cubes, Playmats
//             └ Settings

enum MenuPage: Hashable {
    case play, commander, draft, stats, manage, decks, deck(String), cubes, playmats, settings

    var title: String {
        switch self {
        case .play: return "Play"
        case .commander: return "Commander"
        case .draft: return "Draft"
        case .stats: return "Stats"
        case .manage: return "Manage"
        case .decks: return "Decks"
        case .deck: return "Deck"
        case .cubes: return "Cubes"
        case .playmats: return "Playmats"
        case .settings: return "Settings"
        }
    }

    /// The pages down to the one of that name, for DEMONSTRATE_MENU ("commander" is Play > Commander).
    static func path(named name: String) -> [MenuPage] {
        switch name {
        case "play": return [.play]
        case "commander": return [.play, .commander]
        case "draft": return [.play, .draft]
        case "stats": return [.stats]
        case "manage": return [.manage]
        case "decks": return [.manage, .decks]
        case "cubes": return [.manage, .cubes]
        case "playmats": return [.manage, .playmats]
        case "settings": return [.settings]
        default: return name.hasPrefix("quick-") ? [.play] : []
        }
    }
}

/// Where the menu is. Kept outside the view so the page you started a game from is there again after it.
final class MenuNav: ObservableObject {
    static let shared = MenuNav()

    enum Sheet: Identifiable {
        case importDeck(replacing: String?, text: String)
        var id: String {
            switch self { case .importDeck(let r, _): return "import:" + (r ?? "") }
        }
    }

    /// The pages open, the main menu's own (no page) first.
    @Published var path: [MenuPage]
    @Published var sheet: Sheet?
    /// What the last deck import did, shown on the Decks page until the next one.
    @Published var lastSaved: String?
    /// A test's Quickplay (DEMONSTRATE_MENU=quick-…) has been started.
    var quickDone = false

    private init() {
        let env = ProcessInfo.processInfo.environment
        if let name = env["DEMONSTRATE_MENU"] {
            path = MenuPage.path(named: name)
        } else if env["DEMONSTRATE_DRAFT"] != nil {
            path = [.play, .draft]
        } else {
            path = []
        }
    }

    func open(_ page: MenuPage) { path.append(page) }
    func back() { if !path.isEmpty { path.removeLast() } }

    static func savedSentence(_ s: DeckSaved) -> String {
        let name = s.name ?? "the deck"
        guard s.replaced == true, let ch = s.changes else { return "Saved “\(name)” to your decks; it is in your seat." }
        var parts: [String] = []
        if let c = ch.commander { parts.append("commander \(c)") }
        if !ch.added.isEmpty { parts.append("added " + ch.added.joined(separator: ", ")) }
        if !ch.removed.isEmpty { parts.append("removed " + ch.removed.joined(separator: ", ")) }
        return "Replaced “\(name)”: " + (parts.isEmpty ? "no cards changed." : parts.joined(separator: "; ") + ".")
    }
}

struct MainMenuView: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var nav = MenuNav.shared

    var body: some View {
        HStack(spacing: 0) {
            MenuHero().frame(maxWidth: .infinity, maxHeight: .infinity)
            pane
                .frame(width: Metric.size("menu.pane", 620))
                .frame(maxHeight: .infinity)
                .background(Theme.panel)
                .overlay(alignment: .leading) { Rectangle().fill(Theme.panelEdge).frame(width: Metric.border("panelEdge", 1)) }
        }
        .sheet(item: $nav.sheet) { which in
            switch which {
            case .importDeck(let replacing, let text):
                ImportSheet(replacing: replacing, initialText: text) { saved in
                    if let path = saved.path { Prefs.store.set(path, forKey: "lobby.human") }
                    nav.lastSaved = MenuNav.savedSentence(saved)
                    engine.pilotSaved(saved)
                }
                .environmentObject(engine)
            }
        }
        .onAppear(perform: ready)
        .onChange(of: engine.status) { _, _ in ready() }
        .onChange(of: engine.draftSets?.sets.count) { _, _ in ready() }
    }

    /// Once the card pool is loaded: the sets for Draft Quickplay, and what a test asked to have open.
    private func ready() {
        guard engine.status == .lobby else { return }
        engine.requestDraftSets()
        // a test's press of a Quickplay row: DEMONSTRATE_MENU=quick-commander | quick-draft
        if !nav.quickDone, let quick = ProcessInfo.processInfo.environment["DEMONSTRATE_MENU"], quick.hasPrefix("quick-") {
            if quick == "quick-commander", engine.decks.count >= 4 { nav.quickDone = true; quickCommander() }
            if quick == "quick-draft", engine.draftSets != nil { nav.quickDone = true; quickDraft() }
            return
        }
        if let text = engine.pilotImportText {
            engine.pilotImportText = nil
            nav.path = [.manage, .decks]
            nav.sheet = .importDeck(replacing: nil, text: text)
        } else if engine.pilotOpenMyDecks {
            engine.pilotOpenMyDecks = false
            nav.path = [.manage, .decks] + (engine.myDecks.first.map { [.deck($0.path)] } ?? [])
        }
    }

    private var pane: some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.pane.stack", 18)) {
            VStack(alignment: .leading, spacing: Metric.space("menu.header", 6)) {
                // the same height with and without Back, so the page below does not jump
                Button(action: nav.back) {
                    Label(nav.path.count > 1 ? nav.path[nav.path.count - 2].title : "Main menu", systemImage: "chevron.left")
                        .font(.system(size: Metric.font("menu.back", 13), weight: .medium))
                        .foregroundStyle(Theme.dim)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .keyboardShortcut(.cancelAction)
                .opacity(nav.path.isEmpty ? 0 : 1)
                .disabled(nav.path.isEmpty)
                .accessibilityHidden(nav.path.isEmpty)
                Text(title).font(.system(size: Metric.font("menu.pageTitle", 22), weight: .bold)).foregroundStyle(Theme.ink).lineLimit(1)
            }
            page.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        }
        .padding(Metric.space("menu.pane.padding", 32))
    }

    private var title: String {
        switch nav.path.last {
        case nil: return "Main menu"
        case .deck(let path): return engine.myDecks.first { $0.path == path }?.name ?? "Deck"
        case let page?: return page.title
        }
    }

    private var loading: Bool { engine.status == .booting }

    @ViewBuilder private var page: some View {
        switch nav.path.last {
        case nil:
            MenuList {
                MenuRow(title: "Play", detail: "A game of Commander or a booster draft") { nav.open(.play) }
                MenuRow(title: "Stats", detail: "Games played and how the AI opponents did") { nav.open(.stats) }
                MenuRow(title: "Manage", detail: "Your decks, cubes and playmats") { nav.open(.manage) }
                MenuRow(title: "Settings", detail: "Card style, pictures, playmat, animations") { nav.open(.settings) }
            }
        case .play:
            MenuList {
                MenuRow(title: "Commander Quickplay", detail: loading ? "Loading the card pool…" : "A random precon for you and three AI opponents",
                        icon: "play.fill", disabled: engine.decks.count < 4, action: quickCommander)
                MenuRow(title: "Draft Quickplay", detail: engine.draftSets == nil ? "Reading the sets…" : "A booster draft of a random set, with seven AI drafters",
                        icon: "play.fill", disabled: engine.draftSets == nil, action: quickDraft)
                MenuRow(title: "Commander", detail: "Choose the decks, the difficulty and the variant", disabled: loading) { nav.open(.commander) }
                MenuRow(title: "Draft", detail: "Choose a set or a cube, or open a saved draft", disabled: loading) { nav.open(.draft) }
            }
        case .commander:
            ScrollView { CommanderSetup().frame(maxWidth: .infinity, alignment: .leading) }
        case .draft:
            ScrollView { DraftChooser().frame(maxWidth: .infinity, alignment: .leading) }
        case .stats:
            StatsPage()
        case .manage:
            MenuList {
                MenuRow(title: "Decks", detail: loading ? "Loading the card pool…" : engine.myDecks.isEmpty ? "Import a Commander deck of your own" : count(engine.myDecks.count, "imported deck"),
                        disabled: loading) { nav.open(.decks) }
                MenuRow(title: "Cubes", detail: loading ? "Loading the card pool…" : "Import a draft set of your own", disabled: loading) { nav.open(.cubes) }
                MenuRow(title: "Playmats", detail: "Pictures of your own under your side of the table") { nav.open(.playmats) }
            }
        case .decks:
            DecksPage()
        case .deck(let path):
            DeckPage(path: path)
        case .cubes:
            CubesPage()
        case .playmats:
            PlaymatsPage()
        case .settings:
            ScrollView { SettingsView().frame(maxWidth: .infinity, alignment: .leading) }
        }
    }

    private func count(_ n: Int, _ what: String) -> String { n == 1 ? "1 \(what)" : "\(n) \(what)s" }

    /// A random precon in every seat, at the difficulty and pile-on last set on the Commander page.
    private func quickCommander() {
        let decks = engine.decks.shuffled()
        guard decks.count >= 4 else { return }
        engine.startGame(human: decks[0], ai: Array(decks[1...3]), difficulty: engine.aiLevel,
                         pileOn: Int((Prefs.store.object(forKey: "lobby.pileOn") as? Double ?? 100).rounded()))
    }

    /// A random set, among those Forge has pick rankings for (the AI drafts those best) when there are any.
    private func quickDraft() {
        let sets = engine.draftSets?.sets ?? []
        let ranked = sets.filter { $0.ranked == true }
        if let set = (ranked.isEmpty ? sets : ranked).randomElement() { engine.startDraft(id: set.id) }
    }
}

/// The left of the menu: the game's name over a picture, and the loading note while the card pool is read.
struct MenuHero: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var mats = PlaymatSettings.shared

    /// My own mat when it is a picture on disk; one of Forge's otherwise (card art needs a loaded game).
    private var backdrop: Playmat {
        switch mats.mine {
        case .forge, .file: return mats.mine
        default: return .forge("bg_night.jpg")
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.hero.stack", 8)) {
            Text("Demonstrate").font(.system(size: Metric.font("menu.hero.title", 30), weight: .heavy)).foregroundStyle(Theme.ink)
            Text("Commander and booster draft against AI opponents")
                .font(.system(size: Metric.font("menu.hero.subtitle", 15))).foregroundStyle(Theme.dim)
            HStack(spacing: Metric.space("menu.hero.loading", 8)) {
                if engine.status == .booting {
                    ProgressView().controlSize(.small)
                    Text("Loading the card pool. This takes 10 to 15 seconds.")
                } else {
                    Text("\(engine.decks.count) precons" + (engine.myDecks.isEmpty ? "" : " and \(engine.myDecks.count) of your decks") + " ready")
                }
            }
            .font(.system(size: Metric.font("menu.hero.note", 12))).foregroundStyle(Theme.dim)
            .frame(height: Metric.size("menu.hero.noteHeight", 18))
        }
        .padding(Metric.space("menu.hero.padding", 40))
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
        .background {
            // under the title bar too, like the pane beside it
            ZStack {
                PlaymatPicture(mat: backdrop).opacity(0.5)
                LinearGradient(colors: [Theme.table.opacity(0.1), Theme.table], startPoint: .top, endPoint: .bottom)
            }
            .ignoresSafeArea()
        }
        .accessibilityElement(children: .combine)
    }
}

/// A page of rows, one under the other.
struct MenuList<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        VStack(spacing: Metric.space("menu.rows", 10)) { content }
    }
}

/// One choice of a menu page: its name, a line about it, and an arrow (or a play mark when it starts a game).
struct MenuRow: View {
    let title: String
    var detail = ""
    var icon = "chevron.right"
    var disabled = false
    let action: () -> Void
    @State private var hover = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: Metric.space("menu.row.gap", 12)) {
                VStack(alignment: .leading, spacing: Metric.space("menu.row.lines", 3)) {
                    Text(title).font(.system(size: Metric.font("menu.row.title", 18), weight: .semibold)).foregroundStyle(Theme.ink).lineLimit(1)
                    if !detail.isEmpty {
                        Text(detail).font(.system(size: Metric.font("menu.row.detail", 12))).foregroundStyle(Theme.dim).lineLimit(1)
                    }
                }
                Spacer(minLength: 0)
                Image(systemName: icon).font(.system(size: Metric.font("menu.row.icon", 13), weight: .semibold))
                    .foregroundStyle(icon == "play.fill" ? Theme.actionable : Theme.dim)
            }
            .padding(.horizontal, Metric.space("menu.row.padX", 18))
            .padding(.vertical, Metric.space("menu.row.padY", 14))
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(hover && !disabled ? 0.11 : 0.05)))
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).strokeBorder(Theme.panelEdge))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(disabled)
        .opacity(disabled ? 0.5 : 1)
        .onHover { hover = $0 }
    }
}

// MARK: - Stats

/// Laid out for what it will show; nothing is recorded yet.
struct StatsPage: View {
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: Metric.space("menu.stats.sections", 18)) {
                Text("Nothing is recorded yet. Your games and how the AI opponents did will show here.")
                    .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                section("Games") {
                    tiles([("Played", "–"), ("Won", "–"), ("Win rate", "–")])
                }
                section("By mode") {
                    line("Commander", "No games yet")
                    line("Booster draft", "No games yet")
                }
                section("AI opponents") {
                    line("Easy", "No games yet")
                    line("Normal", "No games yet")
                    line("Hard", "No games yet")
                }
                section("Recent games") {
                    Text("No games yet").font(.system(size: Metric.font("menu.stats.line", 13))).foregroundStyle(Theme.dim)
                        .frame(maxWidth: .infinity, minHeight: Metric.size("menu.stats.empty", 60))
                        .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(0.05)))
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func section<C: View>(_ title: String, @ViewBuilder _ content: () -> C) -> some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.stats.rows", 6)) {
            Text(title.uppercased()).font(.system(size: Metric.font("menu.sectionTitle", 10), weight: .semibold)).foregroundStyle(Theme.dim)
            content()
        }
    }

    private func tiles(_ items: [(String, String)]) -> some View {
        HStack(spacing: Metric.space("menu.stats.tiles", 10)) {
            ForEach(items, id: \.0) { item in
                VStack(alignment: .leading, spacing: Metric.space("menu.stats.tileLines", 2)) {
                    Text(item.1).font(.system(size: Metric.font("menu.stats.value", 22), weight: .bold)).foregroundStyle(Theme.ink)
                    Text(item.0).font(.system(size: Metric.font("menu.stats.label", 11))).foregroundStyle(Theme.dim)
                }
                .padding(Metric.space("menu.stats.tile", 12))
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(0.05)))
            }
        }
    }

    private func line(_ label: String, _ value: String) -> some View {
        HStack {
            Text(label).foregroundStyle(Theme.ink)
            Spacer()
            Text(value).foregroundStyle(Theme.dim)
        }
        .font(.system(size: Metric.font("menu.stats.line", 13)))
        .padding(.horizontal, Metric.space("menu.stats.linePadX", 12))
        .padding(.vertical, Metric.space("menu.stats.linePadY", 8))
        .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(0.05)))
    }
}

// MARK: - Manage > Decks

/// The imported Commander decks: import one, or open one to see its checks, rename, re-import or delete it.
struct DecksPage: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var nav = MenuNav.shared

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.manage.stack", 12)) {
            HStack {
                Button("Import Deck…") { nav.sheet = .importDeck(replacing: nil, text: "") }.controlSize(.large)
                Spacer()
                Text(engine.myDecks.isEmpty ? "" : engine.myDecks.count == 1 ? "1 deck" : "\(engine.myDecks.count) decks")
                    .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim)
            }
            if let saved = nav.lastSaved {
                Text(saved).font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.actionable).fixedSize(horizontal: false, vertical: true)
            }
            if engine.myDecks.isEmpty {
                MenuEmpty(text: "No imported decks yet. Paste a list from Moxfield, Archidekt, MTGO or Arena, or open a file.")
            } else {
                ScrollView {
                    MenuList {
                        ForEach(engine.myDecks) { d in
                            MenuRow(title: d.name, detail: d.commanders.joined(separator: " & ") + (d.cards != 100 ? " · \(d.cards) cards" : "")) {
                                nav.open(.deck(d.path))
                            }
                        }
                    }
                }
            }
            Spacer(minLength: 0)
            Text(engine.myDecksDir).font(.system(size: Metric.font("myDecks.folder", 11))).foregroundStyle(Theme.dim).lineLimit(1).truncationMode(.middle)
                .textSelection(.enabled)
        }
    }
}

/// One imported deck: its checks and list, and rename, re-import, show in Finder, delete.
struct DeckPage: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var nav = MenuNav.shared
    let path: String

    @State private var renaming = false
    @State private var newName = ""
    @State private var confirmDelete = false
    @State private var failure: String?
    @State private var awaitingRename = false

    private var deck: OurDeck? { engine.myDecks.first { $0.path == path } }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("myDecks.sections", 12)) {
            if let d = deck {
                Text(d.commanders.joined(separator: " & ") + " · \(d.cards) cards").font(.system(size: Metric.font("myDecks.subtitle", 12))).foregroundStyle(Theme.dim)
                HStack(spacing: Metric.space("myDecks.buttons", 8)) {
                    Button("Rename…") { newName = d.name; renaming = true }
                    Button("Re-import…") { nav.sheet = .importDeck(replacing: d.name, text: "") }
                    Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: d.path)]) }
                    Spacer()
                    Button("Delete…", role: .destructive) { confirmDelete = true }
                }
                if let failure { Text(failure).font(.system(size: Metric.font("myDecks.failure", 12))).foregroundStyle(Theme.danger) }
                Divider()
                ScrollView {
                    if let v = engine.deckView, v.path == d.path {
                        DeckCheckView(check: v, showList: true).frame(maxWidth: .infinity, alignment: .leading).id(v.path)
                    } else {
                        ProgressView().frame(maxWidth: .infinity).padding(Metric.space("myDecks.loading", 30))
                    }
                }
            } else {
                MenuEmpty(text: "This deck is no longer in your decks.")
            }
        }
        .onAppear { engine.viewDeck(path: path) }
        .onChange(of: engine.deckSaved) { _, saved in
            guard awaitingRename, let saved else { return }
            awaitingRename = false
            if saved.ok, let p = saved.path {
                // the renamed deck is another file: show that one in this one's place
                nav.path = Array(nav.path.dropLast()) + [.deck(p)]
            } else {
                failure = saved.message
            }
        }
        .alert("Rename the deck", isPresented: $renaming) {
            TextField("Name", text: $newName)
            Button("Rename") {
                guard let d = deck else { return }
                awaitingRename = true
                engine.renameDeck(path: d.path, to: newName)
            }
            Button("Cancel", role: .cancel) {}
        }
        .confirmationDialog("Move “\(deck?.name ?? "")” to the Trash?", isPresented: $confirmDelete) {
            Button("Move to Trash", role: .destructive) {
                guard let d = deck else { return }
                if let err = engine.deleteDeck(path: d.path) {
                    failure = "Could not delete: \(err)"
                } else {
                    nav.back()
                }
            }
        } message: {
            Text("You can put it back from the Trash.")
        }
    }
}

// MARK: - Manage > Cubes

/// Draft sets of one's own: a list of card names read as a cube, kept beside Forge's, and deleted again.
struct CubesPage: View {
    @EnvironmentObject var engine: Engine
    @State private var importing: String?
    @State private var result: CubeSaved?
    @State private var failure: String?
    @State private var deleting: DraftSet?
    /// The list and name of an import refused because the name is taken, to send again as a replacement.
    @State private var pending: (text: String, name: String)?

    private var mine: [DraftSet] { (engine.draftSets?.cubes ?? []).filter { $0.mine == true } }
    private var shipped: Int { (engine.draftSets?.cubes ?? []).filter { $0.mine != true }.count }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.manage.stack", 12)) {
            Text("A cube is a list of cards to draft from: a card a line, with or without a count, such as CubeCobra's plain text export. "
                 + "It needs at least 360 cards for eight drafters.")
                .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            HStack(spacing: Metric.space("menu.manage.buttons", 10)) {
                Button("Import Cube…", action: openFile).controlSize(.large).disabled(importing != nil)
                if importing != nil { ProgressView().controlSize(.small) }
                Spacer()
                Text(mine.isEmpty ? "" : mine.count == 1 ? "1 cube" : "\(mine.count) cubes")
                    .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim)
            }
            if let r = result { resultView(r) }
            if let failure { Text(failure).font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.danger) }
            if engine.draftSets == nil {
                ProgressView().controlSize(.small).frame(maxWidth: .infinity)
            } else if mine.isEmpty {
                MenuEmpty(text: "No cubes of your own yet.")
            } else {
                ScrollView {
                    VStack(spacing: Metric.space("menu.rows", 10)) {
                        ForEach(mine) { cube in
                            HStack(spacing: Metric.space("menu.row.gap", 12)) {
                                VStack(alignment: .leading, spacing: Metric.space("menu.row.lines", 3)) {
                                    Text(cube.name).font(.system(size: Metric.font("menu.item.title", 15), weight: .semibold)).foregroundStyle(Theme.ink).lineLimit(1)
                                    Text("\(cube.cards ?? 0) cards · \(cube.packs) packs of \(cube.packSize ?? 15)")
                                        .font(.system(size: Metric.font("menu.row.detail", 12))).foregroundStyle(Theme.dim)
                                }
                                Spacer(minLength: 0)
                                Button("Show in Finder") {
                                    if let p = cube.path { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: p)]) }
                                }
                                Button("Delete…", role: .destructive) { deleting = cube }
                            }
                            .padding(.horizontal, Metric.space("menu.row.padX", 18))
                            .padding(.vertical, Metric.space("menu.item.padY", 10))
                            .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(0.05)))
                        }
                    }
                }
            }
            Spacer(minLength: 0)
            Text("Your cubes are in the list under Play > Draft, with the \(shipped) that come with Forge.")
                .font(.system(size: Metric.font("myDecks.folder", 11))).foregroundStyle(Theme.dim)
        }
        .onAppear { engine.requestDraftSets() }
        .onChange(of: engine.cubeSaved) { _, saved in
            guard importing != nil, let saved else { return }
            importing = nil
            result = saved
            if saved.ok { pending = nil }
        }
        .confirmationDialog("Move “\(deleting?.name ?? "")” to the Trash?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } })) {
            Button("Move to Trash", role: .destructive) {
                guard let p = deleting?.path else { return }
                result = nil
                failure = engine.deleteCube(path: p).map { "Could not delete: \($0)" }
            }
        } message: {
            Text("Drafts you made from it stay saved. You can put it back from the Trash.")
        }
    }

    @ViewBuilder private func resultView(_ r: CubeSaved) -> some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.manage.result", 4)) {
            if r.ok {
                Text("Saved “\(r.name ?? "")” with \(r.cards ?? 0) cards.").foregroundStyle(Theme.actionable)
            } else {
                Text(r.message ?? "Could not read the list.").foregroundStyle(Theme.danger)
                if r.exists == true, let p = pending {
                    Button("Replace It") { send(p.text, p.name, replace: true) }
                }
            }
            if let unknown = r.unknown, !unknown.isEmpty {
                let more = (r.unknownCount ?? unknown.count) - unknown.count
                Text("Left out, Forge does not know " + (unknown.count == 1 ? "it" : "them") + ": " + unknown.joined(separator: ", ")
                     + (more > 0 ? ", and \(more) more" : ""))
                    .foregroundStyle(Theme.dim).lineLimit(4)
            }
        }
        .font(.system(size: Metric.font("menu.note", 12)))
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
    }

    private func openFile() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.allowedContentTypes = [.plainText, .text, .commaSeparatedText] + ["dck", "txt"].compactMap { UTType(filenameExtension: $0) }
        panel.allowsOtherFileTypes = true
        panel.message = "A cube list: a card name a line (CubeCobra's plain text export, or a Forge .dck)"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        guard let data = try? Data(contentsOf: url), let text = String(data: data, encoding: .utf8) ?? String(data: data, encoding: .isoLatin1) else {
            failure = "Could not read \(url.lastPathComponent)"
            return
        }
        send(text, url.deletingPathExtension().lastPathComponent, replace: false)
    }

    private func send(_ text: String, _ name: String, replace: Bool) {
        failure = nil
        result = nil
        pending = (text, name)
        importing = name
        engine.importCube(text: text, name: name, replace: replace)
    }
}

// MARK: - Manage > Playmats

/// Pictures of one's own for the playmat: add, use, delete. Which mat is in use is also in Settings.
struct PlaymatsPage: View {
    @ObservedObject private var mats = PlaymatSettings.shared
    @State private var files: [URL] = []
    @State private var failure: String?
    @State private var deleting: URL?

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("menu.manage.stack", 12)) {
            Text("A picture of your own under your side of the table. A copy is kept with Demonstrate's settings, so the original can be moved.")
                .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            HStack {
                Button("Add Picture…", action: add).controlSize(.large)
                Spacer()
                Text(files.isEmpty ? "" : files.count == 1 ? "1 picture" : "\(files.count) pictures")
                    .font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.dim)
            }
            if let failure { Text(failure).font(.system(size: Metric.font("menu.note", 12))).foregroundStyle(Theme.danger) }
            if files.isEmpty {
                MenuEmpty(text: "No pictures of your own yet. Forge's mats and card art are under Settings.")
            } else {
                ScrollView {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: Metric.size("menu.playmat.tile", 170)), spacing: Metric.space("menu.playmat.grid", 12))],
                              alignment: .leading, spacing: Metric.space("menu.playmat.grid", 12)) {
                        ForEach(files, id: \.path) { tile($0) }
                    }
                }
            }
            Spacer(minLength: 0)
            Text("In use: \(mats.mine.label). Forge's mats and card art are under Settings.")
                .font(.system(size: Metric.font("myDecks.folder", 11))).foregroundStyle(Theme.dim).lineLimit(1).truncationMode(.middle)
        }
        .onAppear(perform: reload)
        .confirmationDialog("Move “\(deleting?.lastPathComponent ?? "")” to the Trash?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } })) {
            Button("Move to Trash", role: .destructive) {
                guard let url = deleting else { return }
                do {
                    try FileManager.default.trashItem(at: url, resultingItemURL: nil)
                    // the mat in use went with it: back to the commander's art
                    if mats.mine == .file(url.path) { mats.mine = .commander }
                } catch {
                    failure = "Could not delete: \(error.localizedDescription)"
                }
                reload()
            }
        } message: {
            Text("You can put it back from the Trash.")
        }
    }

    private func tile(_ url: URL) -> some View {
        let mat = Playmat.file(url.path)
        let inUse = mats.mine == mat
        return VStack(alignment: .leading, spacing: Metric.space("menu.playmat.lines", 6)) {
            PlaymatPicture(mat: mat)
                .frame(height: Metric.size("menu.playmat.picture", 96))
                .clipShape(RoundedRectangle(cornerRadius: Metric.radius("playmat.preview", 6)))
                .overlay(RoundedRectangle(cornerRadius: Metric.radius("playmat.preview", 6))
                    .strokeBorder(inUse ? Theme.chosen : Theme.panelEdge, lineWidth: inUse ? Metric.border("menu.playmat.inUse", 2) : Metric.border("panelEdge", 1)))
            Text(url.lastPathComponent).font(.system(size: Metric.font("menu.playmat.name", 12))).foregroundStyle(Theme.ink).lineLimit(1).truncationMode(.middle)
            HStack {
                Button(inUse ? "In Use" : "Use") { mats.mine = mat }.disabled(inUse)
                Spacer()
                Button(role: .destructive) { deleting = url } label: { Image(systemName: "trash") }
                    .accessibilityLabel("Delete \(url.lastPathComponent)")
            }
            .controlSize(.small)
        }
    }

    private func reload() {
        guard let dir = PlaymatImages.ownDir else { files = []; return }
        let all = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil, options: [.skipsHiddenFiles])) ?? []
        files = all.filter { UTType(filenameExtension: $0.pathExtension)?.conforms(to: .image) == true }
            .sorted { $0.lastPathComponent.localizedCaseInsensitiveCompare($1.lastPathComponent) == .orderedAscending }
    }

    private func add() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        panel.allowsMultipleSelection = true
        panel.message = "Choose pictures for your playmat. A copy of each is kept with Demonstrate's settings."
        guard panel.runModal() == .OK else { return }
        failure = nil
        for url in panel.urls {
            do { _ = try PlaymatImages.adopt(url) } catch { failure = "Could not copy \(url.lastPathComponent): \(error.localizedDescription)" }
        }
        reload()
    }
}

/// What a list page shows with nothing in it.
struct MenuEmpty: View {
    let text: String
    var body: some View {
        Text(text).font(.system(size: Metric.font("menu.empty", 13))).foregroundStyle(Theme.dim).multilineTextAlignment(.center)
            .padding(Metric.space("menu.empty", 24))
            .frame(maxWidth: .infinity)
            .background(RoundedRectangle(cornerRadius: Metric.radius("menu.row", 8)).fill(Color.white.opacity(0.05)))
    }
}
