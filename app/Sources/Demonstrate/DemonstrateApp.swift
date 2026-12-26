import AppKit
import Combine
import SwiftUI

/// Where the app keeps its settings (lobby seats, difficulty, pile-on, stops, card style). A run with a test hook
/// (see DebugPilot) keeps them in a domain of its own, emptied at launch, so a test never changes the player's
/// settings and never starts from them. DEMONSTRATE_SETTINGS=<name> picks a domain by hand and keeps what is in it.
enum Prefs {
    static let testHooks = ["DEMONSTRATE_AUTOSTART", "DEMONSTRATE_DECK", "DEMONSTRATE_IMPORT", "DEMONSTRATE_IMPORT_SAVE",
                            "DEMONSTRATE_MY_DECKS_SHEET", "DEMONSTRATE_LOBBY_DUMP", "DEMONSTRATE_AUTOPILOT",
                            "DEMONSTRATE_SNAPSHOT", "DEMONSTRATE_SCRIPT", "DEMONSTRATE_PLAYMAT", "DEMONSTRATE_PLAYMAT_OPPONENTS",
                            "DEMONSTRATE_EMOTES", "DEMONSTRATE_DRAFT", "DEMONSTRATE_MENU", "DEMONSTRATE_SEATS", "DEMONSTRATE_SEED",
                            "DEMONSTRATE_REPORTS"]
    /// The app runs under a test hook (or a settings domain named by hand).
    static let testRun: Bool = {
        let env = ProcessInfo.processInfo.environment
        return env["DEMONSTRATE_SETTINGS"] != nil || testHooks.contains { env[$0] != nil }
    }()
    static let store: UserDefaults = {
        let env = ProcessInfo.processInfo.environment
        if let name = env["DEMONSTRATE_SETTINGS"], let d = UserDefaults(suiteName: name) { return d }
        guard testHooks.contains(where: { env[$0] != nil }), let d = UserDefaults(suiteName: "local.demonstrate.test") else { return .standard }
        d.removePersistentDomain(forName: "local.demonstrate.test")
        return d
    }()
}

@main
struct DemonstrateApp: App {
    @StateObject private var engine = Engine()
    @ObservedObject private var tiles = TileSettings.shared

    init() {
        // Running as a bare SwiftPM executable (no .app bundle): become a regular foreground app.
        NSApplication.shared.setActivationPolicy(.regular)
        NSApplication.shared.activate(ignoringOtherApps: true)
    }

    var body: some Scene {
        WindowGroup("Demonstrate") {
            RootView()
                .defaultAppStorage(Prefs.store)
                .environmentObject(engine)
                .frame(minWidth: 1280, minHeight: 800)
                .demonstrateStyle()
                .preferredColorScheme(.dark)
                .onAppear {
                    // a test run's window is always the smallest size, whatever the display or the last run left:
                    // reference pictures stay comparable
                    if Prefs.testRun {
                        DispatchQueue.main.async {
                            NSApp.windows.first { $0.title == "Demonstrate" }?.setContentSize(NSSize(width: 1280, height: 800))
                        }
                    }
                    CardImages.shared.cacheDir = engine.root?.appendingPathComponent("engine/cache/demonstrate-images")
                    KeywordIconImages.shared.engineDir = engine.root?.appendingPathComponent("engine")
                    PlaymatImages.shared.engineDir = engine.root?.appendingPathComponent("engine")
                    engine.launch()
                    DebugPilot.shared.attach(engine)
                    Emotes.shared.attach(engine)
                    Animations.shared.attach(engine)
                    GameKeys.shared.attach(engine)
                    Recap.shared.attach(engine)
                    Attention.shared.attach(engine)
                    GameStats.shared.attach(engine)
                    GameSummaryTracker.shared.attach(engine)
                }
        }
        .windowResizability(.contentMinSize)
        .commands {
            CommandMenu("Game") {
                Button("Pass Until End of Turn") { engine.endTurn() }
                    .keyboardShortcut("e", modifiers: .command)
                    .disabled(!engine.canAct)
                Button("Undo Last Action") { engine.undo() }
                    .disabled(!engine.canAct)
                Button("Keyboard Shortcuts") { engine.showingKeys = true }
                    .disabled(engine.status != .playing)
                Divider()
                Button("Concede Game…") { engine.confirmingConcede = true }
                    .disabled(!engine.canAct)
                Button("Report a Problem…") { engine.reportProblem() }
                    .keyboardShortcut("r", modifiers: [.command, .shift])
                    .disabled(!engine.canReport)
                Button(engine.backTitleCaps) { engine.backToLobby() }
                    .disabled(!(engine.status == .playing && (engine.gameOver || engine.state?.mePlayer?.lost == true)))
                Divider()
                Picker("Card Style", selection: Binding(get: { tiles.style }, set: { tiles.choose($0) })) {
                    ForEach(TileStyle.allCases) { Text($0.label).tag($0) }
                }
            }
        }
        // the tuning panel (TuningPanel.swift): Design > Tuning Panel, or DEMONSTRATE_TUNE=1
        Window("Design Tuning", id: "tuning") {
            TuningPanel().preferredColorScheme(.dark)
        }
        .defaultSize(width: 680, height: 760)
        .commands {
            CommandMenu("Design") { TuningMenuButton() }
        }
        Settings {
            ScrollView { SettingsView().padding(Metric.space("settings", 20)) }
                .frame(width: Metric.size("settings.width", 520), height: Metric.size("settings.height", 640))
                .background(Theme.panel)
                .demonstrateStyle()
                .preferredColorScheme(.dark)
        }
    }
}

struct RootView: View {
    @EnvironmentObject var engine: Engine
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        ZStack {
            TableBackground()
            switch engine.status {
            case .booting, .lobby:
                // the menu is there at once; Play waits for the card pool
                MainMenuView()
            case .failed(let message):
                VStack(spacing: Metric.space("status.retry", 16)) {
                    StatusView(title: "The game engine is not running", detail: message, spinning: false)
                    Button("Restart the engine") { engine.restart() }.controlSize(.large)
                }
            case .starting:
                StatusView(title: "Shuffling up…", detail: "", spinning: true)
            case .drafting:
                DraftView()
            case .playing:
                if let state = engine.state {
                    GameView(state: state)
                }
            }
            if let toast = engine.toast, engine.status == .playing {
                VStack {
                    Text(toast)
                        .font(.callout)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, Metric.space("toast.padX", 14))
                        .padding(.vertical, Metric.space("toast.padY", 8))
                        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: Metric.radius("toast.corner", 8)))
                        .overlay(RoundedRectangle(cornerRadius: Metric.radius("toast.corner", 8)).stroke(Theme.wash(.strong)))
                        .shadow(radius: 6)
                        .padding(.top, Metric.space("toast.top", 10))
                        .onTapGesture { engine.toast = nil }
                    Spacer()
                }
                .transition(.opacity)
            }
            if let ask = engine.asks.first, engine.status == .playing || engine.status == .starting {
                AskOverlay(ask: ask)
            }
            if let crash = engine.crash, engine.status == .playing {
                EngineErrorOverlay(detail: crash)
            } else if engine.gameOver {
                GameOverOverlay()
            } else if engine.status == .playing, engine.state?.mePlayer?.lost == true, !engine.watching {
                EliminatedOverlay()
            }
            if engine.showingKeys, engine.status == .playing { KeysOverlay() }
            TokenNotice()
            CardPreviewLayer()
        }
        .coordinateSpace(name: "root")
        .environment(\.previewSpace, "root")
        .onAppear {
            let env = ProcessInfo.processInfo.environment
            if env["DEMONSTRATE_TUNE"] != nil { openWindow(id: "tuning") }
            // a test's way to make the panel's changes: "color.base.panel=#5A1010;font.lobby.title=34"
            if let sets = env["DEMONSTRATE_TUNE_SET"] {
                let pairs = sets.split(separator: ";").compactMap { pair -> (String, String)? in
                    let kv = pair.split(separator: "=", maxSplits: 1).map(String.init)
                    return kv.count == 2 ? (kv[0], kv[1]) : nil
                }
                DispatchQueue.main.async { Tokens.shared.set(Dictionary(pairs, uniquingKeysWith: { _, new in new })) }
            }
        }
        .sheet(isPresented: Binding(get: { engine.reporting }, set: { if !$0 { engine.closeReport() } })) {
            ReportSheet().environmentObject(engine).demonstrateStyle().preferredColorScheme(.dark)
        }
        .alert("Demonstrate", isPresented: Binding(get: { engine.notice != nil }, set: { if !$0 { engine.notice = nil } })) {
            Button("OK") { engine.notice = nil }
        } message: {
            Text(engine.notice ?? "")
        }
    }
}

struct StatusView: View {
    let title: String
    let detail: String
    let spinning: Bool

    var body: some View {
        VStack(spacing: Metric.space("status.stack", 12)) {
            if spinning { ProgressView().controlSize(.large) }
            Text(title).font(.system(size: Metric.font("status.title", 18), weight: .semibold)).foregroundStyle(Theme.ink)
            Text(detail).font(.system(size: Metric.font("status.detail", 13))).foregroundStyle(Theme.dim).multilineTextAlignment(.center).frame(maxWidth: Metric.size("status.detailWidth", 460))
        }
    }
}

struct GameOverOverlay: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var tracker = GameSummaryTracker.shared

    /// Forge ended the game for everyone at once with nobody winning.
    private var isDraw: Bool {
        guard let players = engine.state?.players, !players.isEmpty else { return false }
        return players.allSatisfy { $0.lossReason == "draw" }
    }

    var body: some View {
        ZStack {
            Theme.shade(.strong).ignoresSafeArea()
            VStack(spacing: Metric.space("overlay.stack", 14)) {
                Text("Game over").font(.system(size: Metric.font("overlay.gameOver.title", 22), weight: .bold)).foregroundStyle(Theme.ink)
                Text(engine.state?.players.first { $0.won == true }?.id == engine.state?.me && engine.state?.me != nil
                     ? "You win" : engine.winner.map { "\($0) wins" } ?? (isDraw ? "A draw" : "No winner")).font(.system(size: Metric.font("overlay.gameOver.winner", 15))).foregroundStyle(Theme.dim)
                if isDraw, let state = engine.state, let me = state.mePlayer {
                    // one sentence, not the same one under "OUT" four times: nobody is out
                    Text(state.lossSentence(me) ?? "").font(.system(size: Metric.font("overlay.gameOver.line", 13))).foregroundStyle(Theme.ink)
                        .multilineTextAlignment(.center).frame(maxWidth: Metric.size("overlay.gameOver.linesWidth", 440))
                } else if let state = engine.state {
                    // how it ended for each player, in seat order
                    VStack(alignment: .leading, spacing: Metric.space("overlay.gameOver.lines", 5)) {
                        ForEach(state.players) { p in
                            if let line = p.won == true ? state.winSentence : state.lossSentence(p) {
                                HStack(alignment: .firstTextBaseline, spacing: Metric.space("overlay.gameOver.lineGap", 6)) {
                                    Text(p.won == true ? "WON" : "OUT")
                                        .font(.system(size: Metric.font("overlay.gameOver.tag", 9), weight: .heavy))
                                        .foregroundStyle(p.won == true ? Theme.actionable : Theme.danger)
                                        .frame(width: Metric.size("overlay.gameOver.tagWidth", 30), alignment: .leading)
                                    Text(line).font(.system(size: Metric.font("overlay.gameOver.line", 13))).foregroundStyle(Theme.ink)
                                        .fixedSize(horizontal: false, vertical: true)
                                }
                            }
                        }
                    }
                    .frame(maxWidth: Metric.size("overlay.gameOver.linesWidth", 440), alignment: .leading)
                }
                if let summary = tracker.summary { SummaryBox(summary: summary) }
                HStack(spacing: Metric.space("overlay.buttons", 10)) {
                    Button("Report a problem…") { engine.reportProblem() }
                    Button(engine.backTitle) { engine.backToLobby() }
                        .keyboardShortcut(engine.reporting ? nil : .defaultAction).buttonStyle(.primary)
                }
                .controlSize(.large)
            }
            .padding(Metric.space("overlay.padding", 30))
            .background(RoundedRectangle(cornerRadius: Metric.radius("overlay.corner", 16)).fill(Theme.panel))
        }
    }
}

/// The game's summary for your deck (GameSummary.swift), as the screens that end a game show it: it scrolls when
/// the window is too short for all of it.
struct SummaryBox: View {
    let summary: GameSummary

    var body: some View {
        ScrollView {
            GameSummaryView(summary: summary).padding(Metric.space("summary.box", 12))
        }
        .frame(width: Metric.size("summary.width", 520))
        .frame(maxHeight: Metric.size("summary.maxHeight", 400))
        .fixedSize(horizontal: false, vertical: true)
        .background(RoundedRectangle(cornerRadius: Metric.radius("summary.box", 12)).fill(Theme.wash(.faint)))
    }
}

/// Shown when you are out of a game the other three are still playing.
struct EliminatedOverlay: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var tracker = GameSummaryTracker.shared

    var body: some View {
        ZStack {
            Theme.shade(.strong).ignoresSafeArea()
            VStack(spacing: Metric.space("overlay.stack", 14)) {
                Text("You are out of the game").font(.system(size: Metric.font("overlay.eliminated.title", 22), weight: .bold)).foregroundStyle(Theme.ink)
                if let me = engine.state?.mePlayer, me.lossReason != nil, let why = engine.state?.lossSentence(me) {
                    Text(why).font(.system(size: Metric.font("overlay.eliminated.why", 13))).foregroundStyle(Theme.ink)
                        .multilineTextAlignment(.center).frame(maxWidth: Metric.size("overlay.eliminated.whyWidth", 420))
                }
                Text("The other players are still playing.").font(.system(size: Metric.font("overlay.eliminated.note", 13))).foregroundStyle(Theme.dim)
                if let summary = tracker.summary { SummaryBox(summary: summary) }
                HStack(spacing: Metric.space("overlay.buttons", 10)) {
                    Button("Keep watching") { engine.watching = true }
                    Button("Report a problem…") { engine.reportProblem() }
                    Button(engine.backTitle) { engine.backToLobby() }.keyboardShortcut(engine.reporting ? nil : .defaultAction).buttonStyle(.primary)
                }
                .controlSize(.large)
            }
            .padding(Metric.space("overlay.padding", 30))
            .background(RoundedRectangle(cornerRadius: Metric.radius("overlay.corner", 16)).fill(Theme.panel))
        }
    }
}

/// Shown when Forge itself hit an error mid-game.
struct EngineErrorOverlay: View {
    @EnvironmentObject var engine: Engine
    let detail: String

    var body: some View {
        ZStack {
            Theme.shade(.strong).ignoresSafeArea()
            VStack(alignment: .leading, spacing: Metric.space("overlay.error.stack", 12)) {
                Text("The game engine hit an error").font(.system(size: Metric.font("overlay.error.title", 18), weight: .bold)).foregroundStyle(Theme.ink)
                Text("This game may be stuck. You can try to carry on, or go back to the menu and start another. Details are in engine/bridge.log.")
                    .font(.system(size: Metric.font("overlay.error.text", 13))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                Text(detail).font(.system(size: Metric.font("overlay.error.detail", 11), design: .monospaced)).foregroundStyle(Theme.dim).lineLimit(4).textSelection(.enabled)
                HStack {
                    Spacer()
                    Button("Report a problem…") { engine.reportProblem() }
                    Button("Carry on") { engine.crash = nil }
                    Button(engine.backTitle) { engine.backToLobby() }.keyboardShortcut(engine.reporting ? nil : .defaultAction).buttonStyle(.primary)
                }
                .controlSize(.large)
            }
            .padding(Metric.space("overlay.error.padding", 24))
            .frame(width: Metric.size("overlay.error.width", 520))
            .background(RoundedRectangle(cornerRadius: Metric.radius("overlay.corner", 16)).fill(Theme.panel))
        }
    }
}

/// Play > Commander: the seats, the opponents' play and the variant of a Commander game (a page of the main menu).
struct CommanderSetup: View {
    @EnvironmentObject var engine: Engine
    @AppStorage("lobby.human") private var human = ""
    @AppStorage("lobby.ai1") private var ai1 = ""
    @AppStorage("lobby.ai2") private var ai2 = ""
    @AppStorage("lobby.ai3") private var ai3 = ""
    @AppStorage("lobby.aiLevel") private var difficulty = "normal"
    @AppStorage("lobby.pileOn") private var pileOn = 100.0
    @AppStorage("lobby.planechase") private var planechase = false

    private static let random = "Random precon"
    /// How much the opponents play out before each move, weakest first (see Main.start in the bridge).
    /// Measured in AI-only games with the lab; harder levels win more and take longer per turn.
    private static let difficulties: [(level: String, label: String, note: String)] = [
        ("easy", "Easy", "Plays by rules of thumb without looking ahead. Quick turns."),
        ("normal", "Normal", "Tries out its main options before it plays. Turns take a few seconds."),
        ("hard", "Hard", "Tries out the most lines, including your next turn, before it plays, and its random decks are among the strongest. The slowest turns."),
    ]

    /// What the pile-on dial does at its value (TableRead's reach term in the bridge, docs/ai-skill-todo.md S3a).
    private var pileOnNote: String {
        switch Int(pileOn.rounded()) {
        case 0: return "Off: the opponents pick whom to attack by boards and threats alone, not by who is closest to losing."
        case ..<100: return "Milder than standard: the player closest to losing draws fewer of the attacks."
        case 100: return "Standard: attacks lean toward the player closest to losing, you included (about two in three)."
        default: return "Stronger than standard: the opponents gang up harder on the player closest to losing, you included."
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("lobby.stack", 12)) {
            Text("You against three AI opponents. \(engine.decks.count) preconstructed decks are bundled"
                 + (engine.myDecks.isEmpty ? "." : ", and \(engine.myDecks.count) of yours."))
                .font(.system(size: Metric.font("lobby.subtitle", 13))).foregroundStyle(Theme.dim)
            commanderLobby
        }
        .onAppear {
            // a test's choice of decks: DEMONSTRATE_SEATS=a|b|c|d
            guard let seats = ProcessInfo.processInfo.environment["DEMONSTRATE_SEATS"]?.components(separatedBy: "|") else { return }
            for (i, deck) in seats.prefix(4).enumerated() {
                switch i { case 0: human = deck; case 1: ai1 = deck; case 2: ai2 = deck; default: ai3 = deck }
            }
        }
    }

    /// The seats, the opponents' play and the variant.
    @ViewBuilder private var commanderLobby: some View {
            GroupCard(title: "Seats") {
                deckRow("You", $human, seat: 0)
                RowDivider()
                deckRow("Opponent 1", $ai1, seat: 1)
                deckRow("Opponent 2", $ai2, seat: 2)
                deckRow("Opponent 3", $ai3, seat: 3)
            }
            GroupCard(title: "Opponents' play") {
                SettingRow(title: "Difficulty", help: Self.difficulties.first { $0.level == difficulty }?.note ?? "", stacked: true) {
                    Segmented(selection: $difficulty, options: Self.difficulties.map { ($0.level, $0.label) }, fill: true)
                }
                RowDivider()
                SettingRow(title: "Pile-on", help: pileOnNote, stacked: true) {
                    HStack(spacing: Metric.space("lobby.pileOn.row", 10)) {
                        Slider(value: $pileOn, in: 0...200, step: 25) {
                            Text("Pile-on")
                        } minimumValueLabel: {
                            Text("Off").font(.system(size: Metric.font("lobby.sliderLabel", 11))).foregroundStyle(Theme.dim)
                        } maximumValueLabel: {
                            Text("Double").font(.system(size: Metric.font("lobby.sliderLabel", 11))).foregroundStyle(Theme.dim)
                        }
                        .labelsHidden()
                        Text("\(Int(pileOn.rounded()))%").font(.system(size: Metric.font("lobby.pileOn.value", 13), weight: .semibold).monospacedDigit()).foregroundStyle(Theme.ink)
                            .frame(width: Metric.size("lobby.pileOn.valueWidth", 44), alignment: .trailing)
                        Button("Standard") { pileOn = 100 }.controlSize(.small)
                            .opacity(Int(pileOn.rounded()) != 100 ? 1 : 0).disabled(Int(pileOn.rounded()) == 100)
                    }
                }
            }
            GroupCard(title: "Variant") {
                SettingRow(title: "Planechase",
                           help: planechase ? "Each player brings ten planar cards drawn at random. Roll the planar die in your main phase: chaos sets off the plane, the planeswalker symbol moves on to the next."
                                            : "Off: plain Commander.") {
                    Toggle("Planechase", isOn: $planechase).toggleStyle(SwitchToggleStyle())
                }
            }
            if let deck = (engine.myDecks + engine.ourDecks).first(where: { $0.path == human }), !deck.tags.isEmpty {
                // what is unusual about the deck you picked: the same tags the test runner prints
                Text(deck.tags.keys.sorted().map { "\($0): \(deck.tags[$0]!.joined(separator: ", "))" }.joined(separator: "\n"))
                    .font(.system(size: Metric.font("lobby.deckTags", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
            Button {
                let level = Self.difficulties.contains { $0.level == difficulty } ? difficulty : "normal"
                let seats = RandomDecks.fill(human: chosen(human), ai: [ai1, ai2, ai3].map(chosen),
                                             precons: engine.decks, strong: engine.strongDecks, hard: level == "hard")
                engine.startGame(human: seats.human, ai: seats.ai, difficulty: level,
                                 pileOn: Int(pileOn.rounded()), planechase: planechase)
            } label: {
                Label("Start game", systemImage: "play.fill").frame(maxWidth: .infinity)
            }
            .keyboardShortcut(.defaultAction).buttonStyle(.primary)
            .controlSize(.extraLarge)
            .disabled(engine.decks.isEmpty)
    }

    private func deckRow(_ label: String, _ selection: Binding<String>, seat: Int) -> some View {
        HStack(spacing: Metric.space("lobby.seat.gap", 12)) {
            SeatArt(seat: seat, commander: commander(of: selection.wrappedValue))
            Text(label).font(.system(size: Metric.font("lobby.label", 13), weight: .medium)).foregroundStyle(Theme.ink)
                .frame(width: Metric.size("lobby.seat.label", 84), alignment: .leading)
            // a saved deck that is no longer offered (deleted, renamed, or a test's own) shows as a random precon,
            // which is what Start game makes of it anyway; the saved choice is only replaced when another is picked
            let groups = DeckGroups.all(engine)
            let chosen = groups.lazy.flatMap(\.decks).first { $0.tag == selection.wrappedValue }?.label
            PopUp(label: chosen ?? Self.random, dimmed: chosen == nil) {
                Picker(label, selection: Binding(get: { known(selection.wrappedValue) ? selection.wrappedValue : "" },
                                                 set: { selection.wrappedValue = $0 })) {
                    Text(Self.random).tag("")
                    ForEach(groups, id: \.title) { group in
                        Section(group.title) {
                            ForEach(group.decks, id: \.tag) { Text($0.label).tag($0.tag) }
                        }
                    }
                }
            }
            .accessibilityLabel(label)
        }
    }

    /// The first commander of a seat's deck, when the deck is chosen and known.
    private func commander(of choice: String) -> String? {
        engine.preconCommanders[choice]?.first ?? (engine.ourDecks + engine.myDecks).first { $0.path == choice }?.commanders.first
    }

    private func known(_ choice: String) -> Bool {
        engine.decks.contains(choice) || (engine.ourDecks + engine.myDecks).contains { $0.path == choice }
    }

    /// The deck picked for a seat; nil is a random precon.
    private func chosen(_ choice: String) -> String? { known(choice) ? choice : nil }
}

/// Test scaffolding, driven by environment variables so it never runs in normal use:
///   DEMONSTRATE_AUTOSTART=1         start a game with the first four precons as soon as the engine is ready (2: the next four...)
///   DEMONSTRATE_PLANECHASE=1       with AUTOSTART: a game of Planechase
///   DEMONSTRATE_DECK=<name>         with AUTOSTART: my deck is that one from decks/ or My decks ("Atraxa Superfriends [B2]")
///   DEMONSTRATE_MENU=<page>         open the main menu on that page: play, commander, draft, stats, manage, decks, cubes, playmats, settings;
///                                   quick-commander or quick-draft presses that Quickplay row
///   DEMONSTRATE_SEATS=<a|b|c|d>     the decks chosen on the Commander page (precon names or paths; you first, then the opponents)
///   DEMONSTRATE_STATS=<json file>   keep the record of games there (a test run otherwise keeps it in memory only)
///   DEMONSTRATE_IMPORT=<file>       open the import sheet with that file's text (over Manage > Decks)
///   DEMONSTRATE_IMPORT_SAVE=1       with IMPORT: save it once the check has no errors (2: and start a game with it in my seat)
///   DEMONSTRATE_MY_DECKS_SHEET=1    open Manage > Decks on the first imported deck
///   DEMONSTRATE_LOBBY_DUMP=<json>   write the lobby's deck groups, the latest import check and save there whenever they change
///   DEMONSTRATE_AUTOPILOT=<turn>    press OK / answer defaults until that turn number is reached
///   DEMONSTRATE_SNAPSHOT=<png path> write a picture of the window there (DEMONSTRATE_SNAPSHOT_AFTER seconds, default 25; later if the card pool is still loading) and quit
///   DEMONSTRATE_TUNE=1|<search>     open the tuning panel at launch, searching for that text (not a test hook: it works in normal use too)
///   DEMONSTRATE_TUNE_SET=<a=b;c=d>  change tokens as the tuning panel would, at launch
///   DEMONSTRATE_SCRIPT=<file>       run a list of steps once my first main phase arrives (see "scripted demo" below)
///   DEMONSTRATE_PLAYMAT=<mat>       my playmat for this run ("forge:bg_day.jpg", "card:Name", see Playmat);
///   DEMONSTRATE_PLAYMAT_OPPONENTS=  commander, forge or none
///   DEMONSTRATE_EMOTES=always       how often the opponents emote (always, normal, fewer, off); always: every trigger, at once
///   DEMONSTRATE_DRAFT=<what>        booster draft: "chooser" opens the lobby on it, "set:DOM" or "cube:<file>" starts one
///                                   or open:<saved draft>|open:latest (DEMONSTRATE_DRAFT_SEED, _CHOICE, _TAB=new|saved,
///                                   _PICKS=<n>|all, _SAVE, _PLAY=<seat>, _TOURNAMENT=start|play|all, _DUMP=<json>; see attachDraft)
final class DebugPilot {
    static let shared = DebugPilot()
    private var bag: Set<AnyCancellable> = []
    private var lastKey = ""
    private var tried: Set<String> = []

    func attach(_ engine: Engine) {
        let env = ProcessInfo.processInfo.environment
        if env["DEMONSTRATE_AUTOSTART"] != nil {
            engine.$decks.filter { $0.count >= 4 }.first().sink { decks in
                // @Published fires in willSet; start after the engine has finished handling "ready"
                // DEMONSTRATE_AUTOSTART=2, 3... takes the next four precons instead of the first four
                let from = (max(1, Int(env["DEMONSTRATE_AUTOSTART"] ?? "") ?? 1) - 1) * 4 % max(1, decks.count - 3)
                // DEMONSTRATE_DECK=<name of a deck in decks/> puts that deck in my seat
                DispatchQueue.main.async {
                    let mine = env["DEMONSTRATE_DECK"].flatMap { name in (engine.ourDecks + engine.myDecks).first { $0.name == name }?.path }
                    // DEMONSTRATE_DIFFICULTY=easy|normal|hard sets the opponents' look-ahead (without it: Forge's own)
                    engine.startGame(human: mine ?? decks[from], ai: Array(decks[(from + 1)...(from + 3)]),
                                     difficulty: env["DEMONSTRATE_DIFFICULTY"], planechase: env["DEMONSTRATE_PLANECHASE"] == "1")
                }
            }.store(in: &bag)
        }
        if let what = env["DEMONSTRATE_DRAFT"] {
            attachDraft(engine, what: what, env: env)
        }
        if let until = env["DEMONSTRATE_AUTOPILOT"].flatMap(Int.init) {
            engine.$state.compactMap { $0 }.receive(on: DispatchQueue.main).sink { [weak self] s in
                guard let self, s.turn < until else { return }
                let p = s.prompt
                let key = "\(s.turn)|\(s.phase ?? "")|\(p.message)|\(p.okEnabled)|\(s.stack.count)|\(p.chosen)|\(p.selectableCards)|\(p.actionableCards.count)"
                guard key != self.lastKey else { return }
                self.lastKey = key
                // play the first playable card from hand on my own turn, pay by clicking what is selectable
                let mine = s.mePlayer.map { $0.hand + $0.command } ?? []
                if s.activePlayer == s.me, s.stack.isEmpty,
                   let c = mine.first(where: { p.actionableCards.contains($0.id) && !self.tried.contains("\(s.turn)-\($0.id)") }) {
                    self.tried.insert("\(s.turn)-\(c.id)")
                    engine.click(card: c)
                } else if p.okEnabled {
                    engine.ok()
                } else if let me = s.me, p.selectablePlayers.contains(me) {
                    engine.click(player: me)
                } else if let id = p.selectableCards.first(where: { !p.chosen.contains($0) }),
                          let c = s.players.flatMap({ $0.battlefield + $0.hand }).first(where: { $0.id == id }) {
                    engine.click(card: c)
                }
            }.store(in: &bag)
            engine.$asks.receive(on: DispatchQueue.main).sink { asks in
                guard let a = asks.first, (engine.state?.turn ?? 0) < until else { return }
                switch a.kind {
                case "confirm": engine.answer(a, value: a.default ?? 0)
                case "choose": engine.answer(a, value: Array(0..<max(0, a.min ?? 0)))
                case "order", "arrange": engine.answer(a, value: Array(0..<(a.items?.count ?? 0)))
                default: engine.answer(a, value: nil)
                }
            }.store(in: &bag)
        }
        if let path = env["DEMONSTRATE_IMPORT"] {
            engine.pilotImportText = (try? String(contentsOfFile: path, encoding: .utf8)) ?? ""
            engine.pilotSave = env["DEMONSTRATE_IMPORT_SAVE"] != nil
            engine.pilotPlay = env["DEMONSTRATE_IMPORT_SAVE"] == "2"
        }
        engine.pilotOpenMyDecks = env["DEMONSTRATE_MY_DECKS_SHEET"] != nil
        if let path = env["DEMONSTRATE_LOBBY_DUMP"] {
            engine.$myDecks.map { _ in () }.merge(with: engine.$deckCheck.map { _ in () }, engine.$deckSaved.map { _ in () }, engine.$decks.map { _ in () },
                                                     engine.$state.map { _ in () }, engine.$deckView.map { _ in () })
                .debounce(for: .milliseconds(300), scheduler: DispatchQueue.main)
                .sink { Self.dumpLobby(engine, to: path) }.store(in: &bag)
        }
        if let path = env["DEMONSTRATE_SNAPSHOT"] {
            let after = env["DEMONSTRATE_SNAPSHOT_AFTER"].flatMap(Double.init) ?? 25
            let started = Date()
            var waited = false
            func shoot() {
                // the card pool can take longer to load than the wait: a picture of "Loading…" is no use, so wait for
                // the engine (a minute more at most), then a few seconds for the lobby and its sheet to settle
                if engine.status == .booting, Date().timeIntervalSince(started) < after + 60 {
                    waited = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { shoot() }
                    return
                }
                if waited {
                    waited = false
                    DispatchQueue.main.asyncAfter(deadline: .now() + 4) { shoot() }
                    return
                }
                Self.snapshot(to: path)
                // an open sheet (the deck import) would hold up quitting
                for w in NSApp.windows { if let sheet = w.attachedSheet { w.endSheet(sheet) } }
                NSApp.terminate(nil)
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + after) { shoot() }
        }
        if let path = env["DEMONSTRATE_SCRIPT"], let text = try? String(contentsOfFile: path, encoding: .utf8) {
            let steps = text.split(separator: "\n").compactMap { line -> [String: Any]? in
                (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any]
            }
            runScript(steps, engine)
        }
    }

    /// DEMONSTRATE_DRAFT: the lobby in Booster Draft mode ("chooser", with DEMONSTRATE_DRAFT_CHOICE preselected), or
    /// a draft started at once ("set:DOM", "cube:<file>", seeded by DEMONSTRATE_DRAFT_SEED). DEMONSTRATE_DRAFT_PICKS=<n>
    /// takes the first card of each pack n times ("all": to the end); DEMONSTRATE_DRAFT_SAVE=1 then saves the deck Forge
    /// suggests in the deck builder, and DEMONSTRATE_DRAFT_PLAY=<seat> then plays it against that AI drafter;
    /// DEMONSTRATE_DRAFT_TOURNAMENT=start starts the tournament after saving, =play also plays my first match,
    /// =all plays every round to the end (each game conceded at once);
    /// DEMONSTRATE_DRAFT=open:<name>|open:latest opens a saved draft; DEMONSTRATE_DRAFT_TAB=saved shows Your drafts;
    /// DEMONSTRATE_DRAFT_DUMP=<json> writes the screen, the pack, the picks, the finished
    /// draft, the suggestion and the save whenever they change.
    private func attachDraft(_ engine: Engine, what: String, env: [String: String]) {
        Prefs.store.set("draft", forKey: "lobby.mode")
        if let choice = env["DEMONSTRATE_DRAFT_CHOICE"] { Prefs.store.set(choice, forKey: "draft.choice") }
        if let tab = env["DEMONSTRATE_DRAFT_TAB"] { Prefs.store.set(tab, forKey: "draft.tab") }
        let tournament = env["DEMONSTRATE_DRAFT_TOURNAMENT"]
        engine.pilotSaveDeck = env["DEMONSTRATE_DRAFT_SAVE"] != nil || env["DEMONSTRATE_DRAFT_PLAY"] != nil || tournament != nil
        if let tournament {
            // start the tournament once the deck is saved; "play" then plays my first match
            engine.$draftSaved.compactMap { $0 }.filter(\.ok).first().receive(on: DispatchQueue.main).sink { _ in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                    engine.requestTournament(start: true, seed: env["DEMONSTRATE_DRAFT_SEED"].flatMap(Int.init))
                }
            }.store(in: &bag)
            if tournament == "play" {
                engine.$draftTournament.compactMap { $0 }.filter { $0.next != nil && $0.round == 1 }.first()
                    .receive(on: DispatchQueue.main).sink { _ in
                        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { engine.playTournamentMatch() }
                    }.store(in: &bag)
            }
            if tournament == "all" {
                // every round: play my match, concede it at once, back to the tournament
                var played = 0
                engine.$draftTournament.combineLatest(engine.$status).receive(on: DispatchQueue.main).sink { t, status in
                    guard let t, status == .drafting, t.next != nil, t.round > played else { return }
                    played = t.round
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { engine.playTournamentMatch() }
                }.store(in: &bag)
                var conceded = 0
                engine.$state.compactMap { $0 }.receive(on: DispatchQueue.main).sink { s in
                    guard engine.draftGame, conceded < played, !engine.gameOver else { return }
                    conceded = played
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1) { engine.send(["t": "concede"]) }
                }.store(in: &bag)
                engine.$gameOver.removeDuplicates().filter { $0 }.receive(on: DispatchQueue.main).sink { _ in
                    DispatchQueue.main.asyncAfter(deadline: .now() + 2) { if engine.draftGame && engine.status != .drafting { engine.backToLobby() } }
                }.store(in: &bag)
            }
        }
        if let seat = env["DEMONSTRATE_DRAFT_PLAY"].flatMap(Int.init) {
            engine.$draftSaved.compactMap { $0 }.filter(\.ok).first().receive(on: DispatchQueue.main).sink { _ in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { engine.playDraft(opponent: seat) }
            }.store(in: &bag)
        }
        if what.hasPrefix("open:") {
            // a saved draft again: "open:latest" is the newest
            let name = String(what.dropFirst(5))
            engine.$draftList.compactMap { $0 }.first().receive(on: DispatchQueue.main).sink { list in
                if let d = name == "latest" ? list.first : list.first(where: { $0.name == name }) {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { engine.openDraft(name: d.name) }
                }
            }.store(in: &bag)
            engine.$status.filter { $0 == .lobby }.first().sink { _ in
                DispatchQueue.main.async { engine.requestDraftList() }
            }.store(in: &bag)
        } else if what != "chooser" {
            engine.$status.filter { $0 == .lobby }.first().sink { _ in
                DispatchQueue.main.async { engine.startDraft(id: what, seed: env["DEMONSTRATE_DRAFT_SEED"].flatMap(Int.init)) }
            }.store(in: &bag)
        }
        var left = env["DEMONSTRATE_DRAFT_PICKS"].map { $0 == "all" ? Int.max : (Int($0) ?? 0) } ?? 0
        engine.$draftPack.compactMap { $0 }.receive(on: DispatchQueue.main).sink { _ in
            guard left > 0 else { return }
            left -= 1
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { engine.draftPick(0) }
        }.store(in: &bag)
        if let path = env["DEMONSTRATE_DRAFT_DUMP"] {
            engine.$draftPack.map { _ in () }.merge(with: engine.$draftDone.map { _ in () }, engine.$draftSets.map { _ in () },
                                                    engine.$status.map { _ in () }, engine.$draftError.map { _ in () },
                                                    engine.$draftSuggestion.map { _ in () }, engine.$draftSaved.map { _ in () },
                                                    engine.$state.map { _ in () })
                .merge(with: engine.$draftTournament.map { _ in () }, engine.$draftScreen.map { _ in () }, engine.$draftList.map { _ in () })
                .debounce(for: .milliseconds(300), scheduler: DispatchQueue.main)
                .sink { Self.dumpDraft(engine, to: path) }.store(in: &bag)
        }
    }

    private static func dumpDraft(_ engine: Engine, to path: String) {
        var out: [String: Any] = ["status": "\(engine.status)", "error": engine.draftError ?? ""]
        if let l = engine.draftSets { out["sets"] = l.sets.count; out["cubes"] = l.cubes.count; out["firstSet"] = l.sets.first?.id ?? "" }
        out["choice"] = Prefs.store.string(forKey: "draft.choice") ?? ""
        if let p = engine.draftPack {
            out["pack"] = ["name": p.name, "pack": p.pack, "pick": p.pick, "cards": p.cards.map(\.name), "picks": p.picks.map(\.name)] as [String: Any]
        }
        if let d = engine.draftDone {
            out["done"] = ["name": d.name, "file": d.file ?? "", "pool": d.pool.map(\.name),
                           "drafters": d.drafters.map { ["name": $0.name, "colors": $0.colors, "cards": $0.deck.count] as [String: Any] }] as [String: Any]
        }
        if let s = engine.draftSuggestion {
            out["suggestion"] = ["main": s.main.map(\.name), "basics": s.basics, "colors": s.colors] as [String: Any]
        }
        if let g = engine.state {
            out["game"] = ["draftGame": engine.draftGame, "turn": g.turn,
                           "players": g.players.map { ["name": $0.name, "life": $0.life, "library": $0.libraryCount, "commanders": $0.commanders.count] as [String: Any] }] as [String: Any]
        }
        out["screen"] = engine.draftScreen == .tournament ? "tournament" : "builder"
        if let t = engine.draftTournament {
            out["tournament"] = ["round": t.round, "rounds": t.rounds, "finished": t.finished, "next": t.next?.name ?? "",
                                 "me": ["wins": t.me.wins, "losses": t.me.losses, "place": t.me.place],
                                 "standings": t.standings.map { "\($0.place). \($0.name) \($0.record)" }] as [String: Any]
        }
        if let l = engine.draftList {
            out["drafts"] = l.map { ["name": $0.name, "status": $0.status] }
        }
        if let b = engine.draftDone?.deck {
            out["openedDeck"] = b.main.count + b.basics.values.reduce(0, +)
        }
        out["build"] = ["cards": engine.draftBuild.deck.count + engine.draftBuild.basics.values.reduce(0, +),
                        "saved": engine.draftBuild.savedAs == engine.draftBuild.signature] as [String: Any]
        if let r = engine.draftSaved {
            out["saved"] = ["ok": r.ok, "cards": r.cards ?? 0, "message": r.message ?? ""] as [String: Any]
        }
        if let data = try? JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: path))
        }
    }

    /// The lobby's deck menus as the picker shows them, and the import sheet's latest check and save, as JSON.
    private static func dumpLobby(_ engine: Engine, to path: String) {
        var out: [String: Any] = [:]
        out["status"] = "\(engine.status)"
        out["groups"] = DeckGroups.all(engine).map { ["title": $0.title, "decks": $0.decks.map(\.label), "paths": $0.decks.map(\.tag)] }
        if let c = engine.deckCheck {
            func items(_ i: [DeckCheckItem]?) -> [[String: Any]] { (i ?? []).map { ["kind": $0.kind, "text": $0.text, "cards": $0.cards] } }
            out["check"] = ["name": c.name ?? "", "commanders": c.commanders ?? [], "cards": c.cards ?? 0, "fromList": c.commanderFromList ?? false,
                            "errors": items(c.errors), "warnings": items(c.warnings), "info": items(c.info), "exists": c.exists ?? ""] as [String: Any]
        }
        if let v = engine.deckView {
            out["view"] = ["path": v.path ?? "", "name": v.name ?? "", "cards": v.cards ?? 0, "warnings": (v.warnings ?? []).map(\.kind)] as [String: Any]
        }
        if let s = engine.deckSaved {
            out["saved"] = ["ok": s.ok, "path": s.path ?? "", "name": s.name ?? "", "message": s.message ?? ""] as [String: Any]
        }
        out["game"] = engine.state.map { s in
            ["turn": s.turn, "me": s.mePlayer?.name ?? "", "myCommanders": s.mePlayer?.commanders.map(\.name) ?? []] as [String: Any]
        } ?? [:]
        if let data = try? JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: path))
        }
    }

    static func snapshot(to path: String) {
        let window = NSApp.windows.first(where: { $0.contentView != nil && $0.sheetParent == nil && $0.title != "Design Tuning" })
        func write(_ view: NSView?, _ path: String) {
            guard let view, let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
            view.cacheDisplay(in: view.bounds, to: rep)
            try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: path))
        }
        write(window?.contentView, path)
        // a sheet (the deck import) is a window of its own: "x.png" -> "x.sheet.png"
        if let sheet = window?.attachedSheet {
            write(sheet.contentView, (path as NSString).deletingPathExtension + ".sheet.png")
        }
        // the tuning panel, when it is open: "x.png" -> "x.tuning.png"
        if let panel = NSApp.windows.first(where: { $0.title == "Design Tuning" && $0.isVisible }) {
            write(panel.contentView, (path as NSString).deletingPathExtension + ".tuning.png")
        }
    }

    // MARK: scripted demo
    //
    // DEMONSTRATE_SCRIPT=<file of JSON lines>. The pilot passes priority until it is my first main phase, then
    // runs one step every 0.6 s:
    //   {"setup": ["p0battlefield=...", ...]}   replace the board (bridge test hook); the next step waits for it to finish
    //                                            ("ai": "rules" keeps the opponents on Forge's fixed rules)
    //   {"send": {"t": "crashTest"}}             any raw message to the engine
    //   {"ok": true} / {"cancel": true}          press a prompt button
    //   {"back": true}                           leave the game as its Back to the lobby button does (to the deck after a draft game)
    //   {"card": "Name", "of": 0, "n": 0}        click the n-th card of that name (battlefield, then hand, then command zone);
    //                                            "of" 0 is me, 1-3 the opponents
    //   {"remove": "Name"}                       take my creature out of combat
    //   {"player": 2}                            click opponent 2 (0 is me)
    //   {"until": "MAIN2"}                       press OK until I hold priority in that phase with an empty stack (gives up after 90 s)
    //   {"watch": true}                          "Keep watching" once I am out of the game
    //   {"ask": "distribute"}                    show a sample dialog of that kind (also choose, order, confirm, input, pick)
    //   {"dismiss": true}                        close the sample dialog
    //   {"manual": true}                         stop answering real questions; leave their dialogs up
    //   {"answer": [0, 2]}  {"answer": "Draw"}   answer the real question that is up: item indices (a button's index for a
    //                                            confirm), or the first item or button whose text contains the words
    //   {"untilBlock": true}                     press OK until I am asked to declare blockers (gives up after 90 s)
    //   {"dump": "/path.json"}                   write the prompt, the combat and the questions that are up to a file
    //   {"report": "what happened"}              save a report of the game with that note, as Report a problem… does
    //                                            ("sheet": true only opens its sheet); the dump then names its folder
    //   {"autoplay": "/dir", "every": 4}         play the game out (cards from hand, no attacks); every 4th turn a picture of the window goes
    //                                            to /dir with the attached cards listed in /dir/attached.txt; quits at the end
    //                                            ("then": [steps] runs those once the game is over, then quits)
    //   {"tiles": "scan"}                        draw cards as "art", "scan" or "text" for this run (see TileStyle)
    //   {"inspect": "Name", "of": 0}             show that card in the inspector, as clicking it would
    //   {"emote": "👋"}                          show an emote of mine (the opponents may answer)
    //   {"emotes": "/path.json"}                 write this game's emotes so far, [[player id, emoji], ...]
    //   {"animations": "/path.json"}             write this game's animations so far, [{"player"|"card", "life"|"poison"|...}]
    //   {"frames": "/dir/name", "count": 16, "every": 0.12}   a run of pictures name-01.png on, while the steps carry on;
    //                                            "on": "animation" starts it when an animation plays ("wait": seconds, default 30)
    //   {"roll": "Chaos"}                        show a sample planar die roll (Chaos, Planeswalk or Blank)
    //   {"sleep": 2}  {"snapshot": "/path.png"}  {"quit": true}

    /// Set by a {"manual": true} step: from then on real questions stay up for whoever is driving the window.
    private var manualAsks = false

    private func runScript(_ steps: [[String: Any]], _ engine: Engine) {
        var started = false
        var lastKey = ""
        engine.$asks.receive(on: DispatchQueue.main).sink { asks in
            // real questions get the default answer; sample dialogs (negative ids) stay up
            guard let a = asks.first, a.id >= 0, !self.manualAsks else { return }
            switch a.kind {
            case "confirm": engine.answer(a, value: a.default ?? 0)
            case "choose": engine.answer(a, value: Array(0..<max(0, a.min ?? 0)))
            case "order", "arrange": engine.answer(a, value: Array(0..<(a.items?.count ?? 0)))
            default: engine.answer(a, value: nil)
            }
        }.store(in: &bag)
        engine.$state.compactMap { $0 }.receive(on: DispatchQueue.main).sink { [weak self] s in
            guard let self, !started else { return }
            let p = s.prompt
            if s.activePlayer == s.me, s.phase == "MAIN1", p.okEnabled, s.stack.isEmpty {
                started = true
                self.step(steps[...], engine)
                return
            }
            let key = "\(s.turn)|\(s.phase ?? "")|\(p.message)|\(p.okEnabled)|\(s.stack.count)"
            guard key != lastKey else { return }
            lastKey = key
            if p.okEnabled { engine.ok() } else if let me = s.me, p.selectablePlayers.contains(me) { engine.click(player: me) }
        }.store(in: &bag)
    }

    /// A run of pictures, "<prefix>-01.png" on, one every `every` seconds: at once, or from the moment an animation plays.
    private func frames(_ prefix: String, count: Int, every: Double, onAnimation: Bool, deadline: Date, taken: Int = 0) {
        if onAnimation, taken == 0, Animations.shared.playing.isEmpty {
            guard Date() < deadline else { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) {
                self.frames(prefix, count: count, every: every, onAnimation: true, deadline: deadline)
            }
            return
        }
        Self.snapshot(to: String(format: "%@-%02d.png", prefix, taken + 1))
        guard taken + 1 < count else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + every) {
            self.frames(prefix, count: count, every: every, onAnimation: false, deadline: deadline, taken: taken + 1)
        }
    }

    private func step(_ steps: ArraySlice<[String: Any]>, _ engine: Engine) {
        guard let step = steps.first else { return }
        var delay = 0.6
        let s = engine.state
        func owner(_ i: Int) -> PlayerState? { i == 0 ? s?.mePlayer : s?.opponents.dropFirst(i - 1).first }
        if let lines = step["setup"] as? [String] {
            // The engine replaces the board on another thread: the next step waits until it says it has finished.
            let before = engine.setupsDone
            engine.send(["t": "setup", "lines": lines, "ai": step["ai"] as? String ?? ""])
            afterSetup(before, engine, deadline: Date().addingTimeInterval(30)) { self.step(steps.dropFirst(), engine) }
            return
        } else if let raw = step["send"] as? [String: Any] {
            engine.send(raw)
        } else if step["ok"] != nil {
            engine.ok()
        } else if step["back"] != nil {
            // what "Back to the lobby" does after a game (back to the deck builder after a draft game)
            engine.backToLobby()
        } else if step["cancel"] != nil {
            engine.cancel()
        } else if let style = (step["tiles"] as? String).flatMap(TileStyle.init(rawValue:)) {
            TileSettings.shared.style = style
        } else if let path = step["animations"] as? String {
            let list = Animations.shared.history.map { e -> [String: Any] in
                var o: [String: Any] = [:]
                switch e.target {
                case .player(let id): o["player"] = id
                case .card(let id): o["card"] = id; o["name"] = s?.card(id)?.name ?? ""
                }
                switch e.kind {
                case .life(let n): o["life"] = n
                case .poison(let n): o["poison"] = n
                case .chapter(let n): o["chapter"] = n
                case .flip: o["flip"] = true
                case .meld(let names): o["meld"] = names
                }
                return o
            }
            if let data = try? JSONSerialization.data(withJSONObject: list) { try? data.write(to: URL(fileURLWithPath: path)) }
        } else if let emoji = step["emote"] as? String {
            if let me = s?.me { Emotes.shared.send(emoji, from: me, state: s) }
        } else if let path = step["emotes"] as? String {
            let list = Emotes.shared.history.map { [$0.player, $0.emoji] as [Any] }
            if let data = try? JSONSerialization.data(withJSONObject: list) { try? data.write(to: URL(fileURLWithPath: path)) }
        } else if let key = step["key"] as? String {
            // a key of the game, as if pressed (GameKeys): "space", "right", "shift-return", "z", "a", "?"...
            GameKeys.press(key, engine)
        } else if let name = step["hover"] as? String {
            // as if the pointer rested on that card: its preview shows (CardPreview); "" lets go
            engine.debugHover = owner(step["of"] as? Int ?? 0).map { $0.battlefield + $0.hand + $0.command }?.first { $0.name == name }?.id
        } else if let path = step["piles"] as? String, let s {
            // each player's battlefield as the table piles it, and the keys' state: [["Forest ×3", "Island"], ...]
            let fields = s.players.map { p -> [String] in
                let attached = Dictionary(grouping: s.players.flatMap(\.battlefield).filter { $0.attachedTo != nil }, by: { $0.attachedTo! })
                let free = p.battlefield.filter { $0.attachedTo == nil }
                return Piles.group(free, attached: attached, state: s).map { "\($0[0].name)\($0[0].tapped ? " (tapped)" : "")\($0.count > 1 ? " ×\($0.count)" : "")" }
            }
            let out: [String: Any] = ["piles": fields, "cursor": s.mePlayer?.hand.first { $0.id == engine.handCursor }?.name ?? "",
                                      "preview": CardPreview.shared.showing?.card.name ?? "", "keys": engine.showingKeys,
                                      "recap": Recap.shared.parts.map { "\($0.who): \($0.text)" }, "recaps": Recap.shared.history]
            if let data = try? JSONSerialization.data(withJSONObject: out) { try? data.write(to: URL(fileURLWithPath: path)) }
        } else if let name = step["inspect"] as? String {
            engine.inspected = owner(step["of"] as? Int ?? 0)?.battlefield.first { $0.name == name }
        } else if let name = (step["card"] ?? step["remove"]) as? String {
            let cards = owner(step["of"] as? Int ?? 0).map { $0.battlefield + $0.hand + $0.command }?.filter { $0.name == name } ?? []
            if let c = cards.dropFirst(step["n"] as? Int ?? 0).first {
                if step["remove"] != nil { engine.removeFromCombat(c) } else { engine.click(card: c) }
            } else {
                NSLog("Demonstrate script: no card named %@", name)
            }
        } else if let i = step["player"] as? Int, let p = owner(i) {
            engine.click(player: p.id)
        } else if let kind = step["ask"] as? String {
            engine.asks.removeAll { $0.id < 0 }
            if let a = Self.sampleAsk(kind, s) { engine.asks.append(a) }
        } else if let phase = step["until"] as? String {
            pressOK(until: phase, engine, deadline: Date().addingTimeInterval(90)) { self.step(steps.dropFirst(), engine) }
            return
        } else if step["watch"] != nil {
            engine.watching = true
        } else if step["manual"] != nil {
            manualAsks = true
        } else if let value = step["answer"], let a = engine.asks.first(where: { $0.id >= 0 }) {
            var picked = value as? [Int] ?? []
            if let words = value as? String {
                let labels = a.kind == "confirm" ? a.options ?? [] : (a.items ?? []).map { Card.plain($0.label) }
                picked = labels.firstIndex { $0.localizedCaseInsensitiveContains(words) }.map { [$0] } ?? []
                if picked.isEmpty { NSLog("Demonstrate script: nothing to answer with %@ among %@", words, labels.description) }
            }
            if a.kind == "confirm" { engine.answer(a, value: picked.first ?? 0) } else { engine.answer(a, value: picked) }
        } else if step["untilBlock"] != nil {
            pressOK(until: "", engine, deadline: Date().addingTimeInterval(90), blockers: true) { self.step(steps.dropFirst(), engine) }
            return
        } else if let path = step["dump"] as? String {
            Self.dump(engine, to: path)
        } else if let note = step["report"] as? String {
            // "sheet": true only opens the sheet (for a picture of it); otherwise the report is saved with that note
            engine.reportProblem()
            if step["sheet"] == nil { engine.saveReport(note: note) }
        } else if let dir = step["autoplay"] as? String {
            autoplay(engine, dir: dir, every: step["every"] as? Int ?? 4, then: step["then"] as? [[String: Any]])
            return
        } else if step["dismiss"] != nil {
            engine.asks.removeAll { $0.id < 0 }
        } else if let secs = step["sleep"] as? Double {
            delay = secs
        } else if let path = step["snapshot"] as? String {
            Self.snapshot(to: path)
        } else if let prefix = step["frames"] as? String {
            // the steps carry on meanwhile: this only starts the run of pictures
            frames(prefix, count: step["count"] as? Int ?? 16, every: step["every"] as? Double ?? 0.12,
                   onAnimation: step["on"] as? String == "animation", deadline: Date().addingTimeInterval(step["wait"] as? Double ?? 30))
            delay = 0.05
        } else if let result = step["roll"] as? String {
            engine.rolled(result)
        } else if step["quit"] != nil {
            NSApp.terminate(nil)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { self.step(steps.dropFirst(), engine) }
    }

    /// Plays the rest of the game for me in the simplest way (play what the hand allows, never attack), and records
    /// what the table looked like.
    private func autoplay(_ engine: Engine, dir: String, every: Int, then: [[String: Any]]? = nil) {
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        var lastKey = "", lastAct = Date.distantPast, lastShot = -1
        var tried: Set<Int> = [], triedTurn = -1
        func shoot(_ s: GameState, _ name: String) {
            Self.snapshot(to: "\(dir)/\(name).png")
            let all = s.players.flatMap(\.battlefield)
            let lines = all.compactMap { c -> String? in
                guard let host = c.attachedTo else { return nil }
                let on = all.first { $0.id == host }
                return "  \(c.name) on \(on?.name ?? "something not on the battlefield") (\(s.player(on?.controller)?.name ?? "?"))"
            }
            let text = "\(name): \(all.count) permanents, \(lines.count) attached\n" + lines.joined(separator: "\n") + (lines.isEmpty ? "" : "\n")
            let url = URL(fileURLWithPath: "\(dir)/attached.txt")
            let old = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            try? (old + text).write(to: url, atomically: true, encoding: .utf8)
        }
        // Watch every scrolling area of the window: a panel that scrolls without anyone turning the wheel is a bug.
        func note(_ line: String) {
            let url = URL(fileURLWithPath: "\(dir)/scroll.txt")
            let old = (try? String(contentsOf: url, encoding: .utf8)) ?? ""
            try? (old + line + "\n").write(to: url, atomically: true, encoding: .utf8)
        }
        var wheel = 0, lastWheel = Date.distantPast
        NSEvent.addLocalMonitorForEvents(matching: .scrollWheel) { e in
            wheel += 1
            lastWheel = Date()
            return e
        }
        func scrollViews(_ v: NSView) -> [NSScrollView] {
            (v as? NSScrollView).map { [$0] } ?? [] + v.subviews.flatMap(scrollViews)
        }
        var offsets: [String: Int] = [:]
        var shots = 0
        note("watching scroll positions")
        Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { timer in
            guard let s = engine.state else { return }
            if let root = NSApp.windows.first(where: { $0.contentView != nil })?.contentView {
                for sv in scrollViews(root) {
                    guard let doc = sv.documentView else { continue }
                    let f = sv.convert(sv.bounds, to: nil)
                    // the log scrolls by itself as lines arrive; only areas left of the sidebar are boards and the hand
                    guard f.maxX < root.bounds.width - 300 else { continue }
                    let id = "\(Int(f.minX)),\(Int(f.minY)) \(Int(f.width))x\(Int(f.height))"
                    let visible = sv.documentVisibleRect
                    let fromTop = Int(doc.isFlipped ? visible.minY : doc.bounds.height - visible.maxY)
                    if offsets[id] ?? 0 != fromTop {
                        let age = Date().timeIntervalSince(lastWheel)
                        note("turn \(s.turn) \(s.phase ?? ""): area \(id) is now \(fromTop) pt from its top (content \(Int(doc.bounds.height)) pt); "
                            + "wheel events so far \(wheel), last \(age < 1000 ? String(format: "%.1f s ago", age) : "never")")
                        if fromTop != 0, shots < 12 { shots += 1; Self.snapshot(to: "\(dir)/scrolled\(shots)-turn\(s.turn).png") }
                        offsets[id] = fromTop
                    }
                }
            }
            if engine.gameOver || engine.crash != nil {
                timer.invalidate()
                shoot(s, engine.crash != nil ? "crash" : "end")
                if let then {
                    // "then": steps to run once the game is over (its summary has been written by then), before quitting
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.step((then + [["quit": true]])[...], engine) }
                } else {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { NSApp.terminate(nil) }
                }
                return
            }
            if s.mePlayer?.lost == true, !engine.watching { engine.watching = true }
            if s.turn != lastShot, s.turn % max(1, every) == 0 {
                lastShot = s.turn
                shoot(s, String(format: "turn%03d", s.turn))
            }
            let p = s.prompt
            let key = "\(s.turn)|\(s.phase ?? "")|\(p.message)|\(p.okEnabled)|\(s.stack.count)|\(p.chosen.count)"
            guard key != lastKey || Date().timeIntervalSince(lastAct) > 2 else { return }
            lastKey = key
            lastAct = Date()
            // In my own main phase with nothing on the stack: try each playable card in hand once a turn (lands, spells,
            // the commander), so that my side of the table fills up too. Everything else is answered the plain way.
            if s.turn != triedTurn { triedTurn = s.turn; tried = [] }
            let mine = s.mePlayer.map { $0.hand + $0.command } ?? []
            if s.activePlayer == s.me, s.phase == "MAIN1" || s.phase == "MAIN2", s.stack.isEmpty, p.okEnabled,
               p.selectableCards.isEmpty, p.message.contains("Priority"),
               let c = mine.first(where: { p.actionableCards.contains($0.id) && !tried.contains($0.id) }) {
                tried.insert(c.id)
                engine.click(card: c)
            } else if let target = p.selectablePlayers.first(where: { $0 != s.me }) ?? p.selectablePlayers.first {
                engine.click(player: target)
            } else if let id = p.selectableCards.first(where: { !p.chosen.contains($0) }), !p.okEnabled || (p.min ?? 0) > p.chosen.count {
                engine.send(["t": "card", "id": id])
            } else if p.okEnabled {
                engine.ok()
            } else if p.cancelEnabled {
                engine.cancel()   // a cost I cannot pay, a target I do not have
            } else if let id = p.selectableCards.first(where: { !p.chosen.contains($0) }) {
                engine.send(["t": "card", "id": id])
            }
        }
    }

    /// Passes priority until it is mine in `phase` with nothing on the stack, then runs `next`. OK is pressed once per
    /// prompt (again after 1.5 s of nothing), so that a slow update is not answered twice.
    private func pressOK(until phase: String, _ engine: Engine, deadline: Date, lastKey: String = "", lastPress: Date = .distantPast,
                         blockers: Bool = false, _ next: @escaping () -> Void) {
        var key = lastKey, pressed = lastPress
        if let s = engine.state {
            let p = s.prompt
            if engine.gameOver || s.mePlayer?.lost == true || Date() > deadline || (blockers && s.declaringBlockers)
                || (!blockers && s.phase == phase && s.activePlayer == s.me && p.okEnabled && s.stack.isEmpty && p.message.contains("Priority")) {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6, execute: next)
                return
            }
            let now = "\(s.turn)|\(s.phase ?? "")|\(p.message)|\(p.okEnabled)|\(s.stack.count)"
            if p.okEnabled, now != key || Date().timeIntervalSince(pressed) > 1.5 {
                key = now
                pressed = Date()
                engine.ok()
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
            self.pressOK(until: phase, engine, deadline: deadline, lastKey: key, lastPress: pressed, blockers: blockers, next)
        }
    }

    /// What a picture cannot be searched for: the prompt, who attacks what, and the questions on screen, as JSON.
    private static func dump(_ engine: Engine, to path: String) {
        var out: [String: Any] = [:]
        if let s = engine.state {
            let p = s.prompt
            func names(_ ids: [Int]) -> [String] { ids.map { s.card($0)?.name ?? "#\($0)" } }
            out["turn"] = s.turn
            out["phase"] = s.phase ?? ""
            out["prompt"] = ["message": p.message, "ok": p.okEnabled, "okLabel": p.okLabel ?? "", "cancel": p.cancelEnabled,
                             "cancelLabel": p.cancelLabel ?? "", "selectable": names(p.selectableCards), "actionable": names(p.actionableCards),
                             "chosen": names(p.chosen), "selectablePlayers": p.selectablePlayers.map { s.player($0)?.name ?? "?" },
                             "chosenPlayers": p.chosenPlayers.map { s.player($0)?.name ?? "?" }, "min": p.min ?? -1, "max": p.max ?? -1]
            out["combat"] = s.combat.map { ["attacker": s.card($0.attacker)?.name ?? "?", "defender": s.defenderName($0), "blockers": names($0.blockers)] }
            out["stack"] = s.stack.map { "\($0.sourceName ?? "?"): \(Card.plain($0.text ?? ""))" }
            out["players"] = s.players.map { pl in
                ["name": pl.name, "life": pl.life, "lost": pl.lost, "won": pl.won ?? false, "library": pl.libraryCount, "hand": pl.handCount,
                 "counters": pl.counters, "lossReason": pl.lossReason ?? "", "lossSource": pl.lossSource ?? "", "winSource": pl.winSource ?? "",
                 "battlefield": pl.battlefield.map { c in
                     c.name + (c.loyalty.map { " L\($0)" } ?? "") + (c.counters.isEmpty ? "" : " \(c.counters)") + (c.tapped ? " T" : "")
                 }, "command": s.commandShown(pl).map(\.name)] as [String: Any]
            }
            if let pc = s.planechase {
                out["planechase"] = ["planes": s.planes.map(\.name), "rolls": pc.rolls, "die": pc.die != nil,
                                     "canRoll": pc.die.map { p.actionableCards.contains($0) } ?? false,
                                     "lastRoll": engine.dieRoll?.result ?? ""] as [String: Any]
            }
        }
        out["asks"] = engine.asks.map { a in
            ["kind": a.kind, "title": a.title ?? "", "message": a.message ?? "", "min": a.min ?? -1, "max": a.max ?? -1, "options": a.options ?? [],
             "items": (a.items ?? []).map { "\($0.enabled == false ? "(off) " : "")\(Card.plain($0.label))" }] as [String: Any]
        }
        out["gameOver"] = engine.gameOver
        out["winner"] = engine.winner ?? ""
        out["report"] = engine.lastReport?.path ?? ""
        out["summary"] = GameSummaryTracker.shared.saved?.path ?? ""
        out["seed"] = GameJournal.shared.game?.seed ?? 0
        out["notice"] = engine.notice ?? ""
        out["log"] = engine.log.suffix(25).map { Card.plain($0.text) }
        if let data = try? JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: URL(fileURLWithPath: path))
        }
    }

    /// Runs `next` once the engine has reported the setup finished, and the new board has had a moment to arrive.
    private func afterSetup(_ before: Int, _ engine: Engine, deadline: Date, _ next: @escaping () -> Void) {
        if engine.setupsDone > before {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6, execute: next)
        } else if Date() > deadline {
            NSLog("Demonstrate script: the engine never reported the setup finished; stopping the script")
        } else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { self.afterSetup(before, engine, deadline: deadline, next) }
        }
    }

    /// A made-up question of each kind, built from cards on the table, so the dialogs can be looked at.
    private static func sampleAsk(_ kind: String, _ s: GameState?) -> Ask? {
        let mine = s?.mePlayer?.battlefield ?? []
        let theirs = s?.opponents.flatMap(\.battlefield) ?? []
        func items(_ cards: [Card]) -> [AskItem] { cards.map { AskItem(label: $0.name, card: $0) } }
        switch kind {
        case "confirm":
            return Ask(id: -1, kind: "confirm", title: mine.first?.name ?? "Trigger",
                       message: "Use this ability? You may put a +1/+1 counter on target creature you control.",
                       options: ["Yes", "No"], default: 0, card: mine.first)
        case "choose":
            return Ask(id: -2, kind: "choose", title: "Choose up to two creatures to sacrifice", min: 0, max: 2,
                       items: items(mine + theirs), preselected: [0])
        case "single":
            return Ask(id: -6, kind: "choose", title: "Choose ability to play", min: 0, max: 1,
                       items: [AskItem(label: "{T}: Add {G}.", enabled: true),
                               AskItem(label: "{2}{G}, {T}: Target creature gets +2/+2 until end of turn.", enabled: true),
                               AskItem(label: "{5}{G}{G}: Draw three cards. Activate only as a sorcery.", enabled: false)],
                       preselected: [], card: mine.first)
        case "order":
            return Ask(id: -3, kind: "order", title: "Put these cards on the top of your library in any order",
                       items: items(Array((mine + theirs).prefix(4))), remainingMin: 0, remainingMax: 0, top: "Top of library")
        case "distribute":
            var its = items(Array(theirs.prefix(2)))
            for i in its.indices { its[i].lethal = max(1, its[i].card?.toughness ?? 1) }
            its.append(AskItem(label: s?.opponents.first?.name ?? "Opponent", lethal: s?.opponents.first?.life ?? 40, defender: true))
            let total = (mine.first?.power ?? 6)
            return Ask(id: -4, kind: "distribute", title: "Assign \(total) combat damage from \(mine.first?.name ?? "attacker")",
                       items: its, card: mine.first, total: total, atLeastOne: false, maySkip: false, rule: "defenderLast")
        case "input":
            return Ask(id: -5, kind: "input", title: "Choose a number", message: "How much life do you want to pay?", initial: "2", numeric: true)
        case "pick":
            return Ask(id: -6, kind: "input", title: "Choose a creature type", message: "Choose a creature type for Metallic Mimic.",
                       options: ["Elf", "Goblin", "Human", "Soldier", "Wizard", "Zombie"])
        default:
            return nil
        }
    }
}
