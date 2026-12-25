import AppKit
import Foundation

/// Owns the Forge bridge process and the JSON-lines conversation with it.
final class Engine: ObservableObject {
    enum Status: Equatable {
        case booting
        case lobby
        case starting
        case playing
        /// A booster draft (Draft.swift): opening packs, picking, the finished draft.
        case drafting
        case failed(String)
    }

    @Published var status: Status = .booting
    @Published var decks: [String] = []
    /// The strongest precons, which Hard opponents with a random deck get.
    @Published var strongDecks: [String] = []
    /// Precon name -> its commanders, for the art beside a seat's deck.
    @Published var preconCommanders: [String: [String]] = [:]
    /// The test decks, from the project's decks/ folder; started by path.
    @Published var ourDecks: [OurDeck] = []
    /// Decks the user imported (engine/user/decks/commander); started by path.
    @Published var myDecks: [OurDeck] = []
    @Published var myDecksDir = ""
    /// The engine's latest answer to an import check (see DeckImport in the bridge), and to a saved deck's view.
    @Published var deckCheck: DeckCheck?
    @Published var deckView: DeckCheck?
    /// The engine's answer to the latest save or rename.
    @Published var deckSaved: DeckSaved?
    /// Test hooks (DebugPilot): a list to open the import sheet with, save it when it checks clean, then play it.
    var pilotImportText: String?
    var pilotSave = false
    var pilotPlay = false
    var pilotOpenMyDecks = false

    /// Numbers the import checks; an answer to an older one (the text has changed since) is dropped.
    private(set) var checkSerial = 0
    @Published var state: GameState?
    @Published var log: [LogEntry] = []
    @Published var asks: [Ask] = []
    @Published var winner: String?
    @Published var gameOver = false
    @Published var inspected: Card?
    @Published var flash = false
    @Published var notice: String?
    /// The latest roll of the planar die in a game of Planechase.
    @Published var dieRoll: DieRoll?
    private var dieSerial = 0
    /// Booster draft (Draft.swift, Draft.java in the bridge): what can be drafted, the pack in front of me, the
    /// finished draft, and whether a pick is on its way to the engine.
    @Published var draftSets: DraftSets?
    @Published var cubeSaved: CubeSaved?
    @Published var draftPack: DraftPack?
    @Published var draftDone: DraftDone?
    @Published var draftError: String?
    @Published var draftWaiting = false
    /// Forge's deck from my pool (draftSuggest), and the engine's answer to the latest save of my deck.
    @Published var draftSuggestion: DraftSuggestion?
    @Published var draftSaved: DraftSavedMessage?
    /// My deck as the deck builder has it (kept here, not in the view: a game in between must not lose it).
    @Published var draftBuild = DraftBuild()
    /// The game being played is a draft game: leaving it goes back to the deck builder, not the lobby.
    @Published var draftGame = false
    /// The deck builder or the tournament, once the draft is done.
    @Published var draftScreen: DraftScreen = .builder
    /// The draft's tournament (nil: none started, or not known yet: draftTournamentKnown).
    @Published var draftTournament: DraftTournament?
    @Published var draftTournamentKnown = false
    /// Go to the tournament screen when the standings come (a tournament started, a saved draft opened).
    var draftShowTournament = false
    /// My saved drafts, for the lobby.
    @Published var draftList: [SavedDraft]?
    /// Test hook (DEMONSTRATE_DRAFT_SAVE): the deck builder saves Forge's suggestion as soon as it has it.
    var pilotSaveDeck = false

    struct DieRoll: Equatable {
        /// "Chaos", "Planeswalk" or "Blank", as Forge says it.
        let result: String
        /// Who rolled: whoever's turn it is.
        let player: Int?
        let serial: Int
    }

    func rolled(_ result: String) {
        dieSerial += 1
        dieRoll = DieRoll(result: result, player: state?.activePlayer, serial: dieSerial)
    }
    /// Information that needs no answer (another player's vote, say): shown briefly, never blocks play.
    @Published var toast: String?
    /// Popovers and confirmations open above the table; while any is, the prompt's Return/Escape shortcuts are off.
    @Published var popovers = 0
    /// The card of my hand the arrow keys have walked to (GameKeys); Return plays it.
    @Published var handCursor: Int?
    /// A test's stand-in for the pointer resting on a card (script step "hover").
    @Published var debugHover: Int?
    /// The list of keys is up (?).
    @Published var showingKeys = false
    @Published var confirmingConcede = false
    /// "Report a problem" (GameJournal.swift): its sheet is up; the window's picture taken as it opened; the last report saved.
    @Published var reporting = false
    var reportPicture: Data?
    @Published var lastReport: URL?
    /// In a game and still playing it: what the Game menu's commands need.
    var canAct: Bool { status == .playing && !gameOver && crash == nil && state?.mePlayer?.lost != true }
    var promptHasKeys: Bool {
        popovers <= 0 && !confirmingConcede && !reporting && asks.isEmpty && crash == nil && !gameOver && notice == nil
            && (state?.mePlayer?.lost != true || watching)
    }
    private var toastSerial = 0

    func showToast(_ text: String) {
        toastSerial += 1
        let serial = toastSerial
        toast = text
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
            if self.toastSerial == serial { self.toast = nil }
        }
    }
    /// True once you chose to keep watching a game you are out of.
    @Published var watching = false
    /// Counts the engine's "setupDone" messages: a board setup (test hook) is applied on another engine thread, and
    /// nothing may be sent to the game until it has finished.
    @Published var setupsDone = 0
    /// Set when the engine reported an uncaught error during a game; the game is probably stuck.
    @Published var crash: String?
    /// Steps where the engine stops for me even with an empty stack, on my turn and on opponents' turns.
    @Published var myStops: Set<String> = Engine.loadStops("stops.mine", fallback: ["MAIN1", "MAIN2"]) { didSet { saveStops() } }
    @Published var theirStops: Set<String> = Engine.loadStops("stops.theirs", fallback: []) { didSet { saveStops() } }
    /// Pass priority for me when I have nothing I could play (Forge's own check, the one behind the highlights).
    /// Off by default in a test run, whose scripts expect to stop where the stops say.
    @Published var autoPass: Bool = Prefs.store.object(forKey: "stops.autoPass") as? Bool ?? !Prefs.testRun { didSet { saveStops() } }

    private var process: Process?
    private var stdinHandle: FileHandle?
    private var buffer = Data()
    private let parseQueue = DispatchQueue(label: "demonstrate.engine.parse")
    private let decoder = JSONDecoder()
    let root: URL?
    /// The engine a packaged app carries (make_app.sh): Contents/Resources/demonstrate, read only. nil when the app runs
    /// from the project folder (./run.sh), or when DEMONSTRATE_ROOT names one.
    let payload: URL?

    init() {
        let packaged = ProcessInfo.processInfo.environment["DEMONSTRATE_ROOT"] == nil ? Engine.findPayload() : nil
        payload = packaged
        root = packaged.flatMap(Engine.prepareHome) ?? Engine.findRoot()
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: nil) { [weak self] _ in
            self?.process?.terminate()
        }
    }

    private static func loadStops(_ key: String, fallback: Set<String>) -> Set<String> {
        (Prefs.store.array(forKey: key) as? [String]).map(Set.init) ?? fallback
    }

    private func saveStops() {
        Prefs.store.set(Array(myStops), forKey: "stops.mine")
        Prefs.store.set(Array(theirStops), forKey: "stops.theirs")
        Prefs.store.set(autoPass, forKey: "stops.autoPass")
        sendStops()
    }

    func sendStops() {
        send(["t": "stops", "mine": Array(myStops), "theirs": Array(theirStops), "autoPass": autoPass])
    }

    /// The project folder holding tools/, bridge/ and engine/. DEMONSTRATE_ROOT wins; otherwise walk up from the binary and the cwd.
    static func findRoot() -> URL? {
        let fm = FileManager.default
        func ok(_ u: URL) -> Bool { fm.fileExists(atPath: u.appendingPathComponent("bridge/build/run.classpath").path) }
        if let env = ProcessInfo.processInfo.environment["DEMONSTRATE_ROOT"] {
            let u = URL(fileURLWithPath: env)
            if ok(u) { return u }
        }
        var starts: [URL] = [URL(fileURLWithPath: fm.currentDirectoryPath)]
        if let exe = Bundle.main.executableURL { starts.append(exe.deletingLastPathComponent()) }
        for start in starts {
            var u = start
            for _ in 0..<8 {
                if ok(u) { return u }
                u = u.deletingLastPathComponent()
            }
        }
        return nil
    }

    static func findPayload() -> URL? {
        guard let u = Bundle.main.resourceURL?.appendingPathComponent("demonstrate"),
              FileManager.default.fileExists(atPath: u.appendingPathComponent("classpath.txt").path) else { return nil }
        return u
    }

    /// A packaged app writes nothing into itself: Forge's preferences, card data cache, imported decks and the engine's
    /// log go to ~/Library/Application Support/Demonstrate, laid out like the project folder (engine/ with res/ and
    /// forge.profile.properties, decks/ and bridge/data/ beside it), the read-only parts linked from the app.
    static func prepareHome(_ payload: URL) -> URL? {
        let fm = FileManager.default
        guard let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first else { return nil }
        let home = support.appendingPathComponent("Demonstrate")
        let engine = home.appendingPathComponent("engine")
        do {
            try fm.createDirectory(at: engine, withIntermediateDirectories: true)
            // the links follow the app when it is moved or replaced by a newer build
            for (link, target) in [(engine.appendingPathComponent("res"), "res"), (home.appendingPathComponent("decks"), "decks"),
                                   (home.appendingPathComponent("bridge"), "bridge")] {
                let to = payload.appendingPathComponent(target).path
                if (try? fm.destinationOfSymbolicLink(atPath: link.path)) == to { continue }
                try? fm.removeItem(at: link)
                try fm.createSymbolicLink(atPath: link.path, withDestinationPath: to)
            }
            let profile = "userDir=\(engine.path)/user\ncacheDir=\(engine.path)/cache\n"
            try profile.write(to: engine.appendingPathComponent("forge.profile.properties"), atomically: true, encoding: .utf8)
        } catch {
            return nil
        }
        return home
    }

    func launch() {
        guard process == nil else { return }
        guard let root else {
            status = .failed("Could not find the Demonstrate project folder (set DEMONSTRATE_ROOT, and run bridge/build.sh first).")
            return
        }
        let java = payload?.appendingPathComponent("jdk/bin/java") ?? root.appendingPathComponent("tools/jdk/Contents/Home/bin/java")
        // DEMONSTRATE_CLASSPATH=<a run.classpath file>: run a bridge built somewhere else (a test build of one's own)
        let classpathFile = ProcessInfo.processInfo.environment["DEMONSTRATE_CLASSPATH"].map { URL(fileURLWithPath: $0) }
            ?? root.appendingPathComponent("bridge/build/run.classpath")
        let classpath: String
        if let payload, ProcessInfo.processInfo.environment["DEMONSTRATE_CLASSPATH"] == nil {
            // a packaged app lists its jars by name, one a line, in the order of the project's run.classpath
            guard let names = try? String(contentsOf: payload.appendingPathComponent("classpath.txt"), encoding: .utf8) else {
                status = .failed("This copy of Demonstrate is incomplete (no classpath.txt). Build it again with make_app.sh.")
                return
            }
            classpath = names.split(separator: "\n").map { payload.appendingPathComponent("lib/" + $0).path }.joined(separator: ":")
        } else {
            guard let text = try? String(contentsOf: classpathFile, encoding: .utf8) else {
                status = .failed("Bridge is not built. Run bridge/build.sh.")
                return
            }
            classpath = text
        }
        let p = Process()
        p.executableURL = java
        p.arguments = ["-Xmx4g", "-cp", classpath.trimmingCharacters(in: .whitespacesAndNewlines),
                       "demonstrate.bridge.Main", "--assets", root.appendingPathComponent("engine").path + "/"]
        p.currentDirectoryURL = root.appendingPathComponent("engine")
        let stdin = Pipe(), stdout = Pipe()
        p.standardInput = stdin
        p.standardOutput = stdout
        let logURL = root.appendingPathComponent("engine/bridge.log")
        FileManager.default.createFile(atPath: logURL.path, contents: nil)
        p.standardError = (try? FileHandle(forWritingTo: logURL)) ?? FileHandle.nullDevice
        stdout.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard let self, !data.isEmpty else { return }
            self.parseQueue.async { self.consume(data) }
        }
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async {
                guard let self else { return }
                self.process = nil
                if proc.terminationStatus != 0 || self.status == .booting {
                    self.status = .failed("The game engine stopped (exit \(proc.terminationStatus)). See engine/bridge.log.")
                }
            }
        }
        do {
            try p.run()
        } catch {
            status = .failed("Could not start the game engine: \(error.localizedDescription)")
            return
        }
        process = p
        stdinHandle = stdin.fileHandleForWriting
    }

    // MARK: incoming

    private func consume(_ data: Data) {
        buffer.append(data)
        while let nl = buffer.firstIndex(of: 0x0A) {
            let line = buffer.subdata(in: buffer.startIndex..<nl)
            buffer.removeSubrange(buffer.startIndex...nl)
            if !line.isEmpty { handle(line) }
        }
    }

    private func handle(_ line: Data) {
        guard let env = try? decoder.decode(Envelope.self, from: line) else { return }
        do {
            switch env.t {
            case "ready":
                let m = try decoder.decode(ReadyMessage.self, from: line)
                DispatchQueue.main.async {
                    self.decks = m.decks
                    self.strongDecks = m.strong ?? []
                    self.preconCommanders = m.commanders ?? [:]
                    self.ourDecks = m.ours ?? []
                    self.myDecks = m.mine ?? []
                    self.myDecksDir = m.myDecksDir ?? ""
                    self.status = .lobby
                    self.sendStops()
                }
            case "state":
                let s = try decoder.decode(GameState.self, from: line)
                DispatchQueue.main.async {
                    self.state = s
                    GameJournal.shared.record(s, raw: line)
                    if s.mePlayer?.lost == true, !self.asks.isEmpty { self.asks = [] }
                    if !s.log.isEmpty {
                        self.log.append(contentsOf: s.log)
                        if self.log.count > 600 { self.log.removeFirst(self.log.count - 600) }
                    }
                    if self.status == .starting { self.status = .playing }
                }
            case "ask":
                let a = try decoder.decode(Ask.self, from: line)
                DispatchQueue.main.async { self.asks.append(a) }
            case "gameOver":
                let m = try decoder.decode(GameOverMessage.self, from: line)
                DispatchQueue.main.async {
                    self.winner = m.winner?.isEmpty == false ? m.winner : nil   // a draw comes with an empty name
                    self.gameOver = true
                }
            case "notice":
                let m = try decoder.decode(NoticeMessage.self, from: line)
                DispatchQueue.main.async {
                    if m.kind == "flash" {
                        self.flash = true
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { self.flash = false }
                    } else if let text = m.message, !text.isEmpty {
                        if m.title == "Planar Dice", let r = text.range(of: "result: ") {
                            // shown on the die in the plane panel, by whoever's turn it is
                            self.rolled(String(text[r.upperBound...]).trimmingCharacters(in: .whitespacesAndNewlines))
                        } else if m.kind == "info" {
                            let title = (m.title ?? "").trimmingCharacters(in: .whitespaces)
                            self.showToast((title.isEmpty ? "" : title + " — ") + Card.plain(text))
                        } else {
                            self.notice = Card.plain(text)
                        }
                    }
                }
            case "myDecks":
                let m = try decoder.decode(MyDecksMessage.self, from: line)
                DispatchQueue.main.async { self.myDecks = m.decks }
            case "deckCheck":
                let m = try decoder.decode(DeckCheck.self, from: line)
                DispatchQueue.main.async {
                    if m.path != nil {
                        self.deckView = m
                    } else if m.id == self.checkSerial {
                        self.deckCheck = m
                    }
                }
            case "deckSaved":
                let m = try decoder.decode(DeckSaved.self, from: line)
                DispatchQueue.main.async { self.deckSaved = m }
            case "draftSets":
                let m = try decoder.decode(DraftSets.self, from: line)
                DispatchQueue.main.async { self.draftSets = m }
            case "cubeSaved":
                let m = try decoder.decode(CubeSaved.self, from: line)
                DispatchQueue.main.async { self.cubeSaved = m }
            case "draftPack":
                let m = try decoder.decode(DraftPack.self, from: line)
                DispatchQueue.main.async {
                    guard self.status == .drafting else { return }   // a draft left in the meantime
                    self.draftPack = m
                    self.draftWaiting = false
                }
            case "draftDone":
                let m = try decoder.decode(DraftDone.self, from: line)
                DispatchQueue.main.async {
                    guard self.status == .drafting else { return }
                    self.draftDone = m
                    self.draftPack = nil
                    self.draftWaiting = false
                    if let saved = m.deck {
                        // a saved draft opened again: my deck as saved, no suggestion over it
                        var b = DraftBuild(deck: DraftBuild.places(of: saved.main, in: m.spells), basics: saved.basics)
                        b.savedAs = b.signature
                        b.suggested = true
                        self.draftBuild = b
                    }
                    self.requestTournament()
                }
            case "draftStandings":
                let m = try decoder.decode(DraftStandings.self, from: line)
                DispatchQueue.main.async {
                    guard m.name == self.draftDone?.name else { return }
                    self.draftTournament = m.tournament
                    self.draftTournamentKnown = true
                    if self.draftShowTournament {
                        self.draftShowTournament = false
                        if m.tournament != nil { self.draftScreen = .tournament }
                    }
                }
            case "draftList":
                let m = try decoder.decode(DraftList.self, from: line)
                DispatchQueue.main.async { self.draftList = m.drafts }
            case "draftSuggested":
                let m = try decoder.decode(DraftSuggestion.self, from: line)
                DispatchQueue.main.async { self.draftSuggestion = m }
            case "draftSaved":
                let m = try decoder.decode(DraftSavedMessage.self, from: line)
                DispatchQueue.main.async { self.draftSaved = m }
            case "draftError":
                let m = try decoder.decode(NoticeMessage.self, from: line)
                DispatchQueue.main.async {
                    self.draftError = m.message ?? "The draft stopped."
                    self.draftWaiting = false
                }
            case "setupDone":
                DispatchQueue.main.async { self.setupsDone += 1 }
            case "crash":
                let m = try decoder.decode(NoticeMessage.self, from: line)
                DispatchQueue.main.async { self.crash = m.message ?? "Unknown error" }
            case "error":
                let m = try decoder.decode(NoticeMessage.self, from: line)
                DispatchQueue.main.async {
                    self.notice = m.message
                    if self.status == .starting { self.status = self.draftGame ? .drafting : .lobby }
                }
            default:
                break
            }
        } catch {
            let text = String(data: line.prefix(300), encoding: .utf8) ?? ""
            NSLog("Demonstrate: could not decode %@ message: %@ — %@", env.t, String(describing: error), text)
        }
    }

    // MARK: outgoing

    func send(_ message: [String: Any]) {
        if let t = message["t"] as? String, Recap.actions.contains(t) { Recap.shared.acted() }
        guard let stdinHandle, var data = try? JSONSerialization.data(withJSONObject: message) else { return }
        data.append(0x0A)
        try? stdinHandle.write(contentsOf: data)
    }

    /// difficulty: how much the opponents look ahead, "easy", "normal" or "hard"; nil leaves Forge's own setting (the
    /// full desktop look-ahead), which test autostarts rely on. pileOn: how strongly the AIs attack the player closest
    /// to losing, in percent (100 as measured, 0 off); nil is 100.
    func startGame(human: String, ai: [String], difficulty: String? = nil, pileOn: Int? = nil, planechase: Bool = false) {
        prepareGame()
        draftGame = false
        // every game is seeded, so a report of it can be played again on the same deal and the same dice
        let seed = GameJournal.newSeed()
        var start: [String: Any] = ["t": "start", "human": human, "ai": ai, "seed": seed]
        if let difficulty { start["difficulty"] = difficulty }
        if let pileOn { start["pileOn"] = pileOn }
        if planechase { start["planechase"] = true }
        // for the record of games (Stats.swift): the decks by name, where they are known
        let named: (String) -> String = { path in (self.myDecks + self.ourDecks).first { $0.path == path }?.name ?? path }
        GameStats.shared.begin(mode: "commander", difficulty: difficulty ?? "normal", planechase: planechase,
                               myDeck: named(human), aiDecks: ai.map(named))
        GameJournal.shared.begin(.init(seed: seed, mode: "commander", difficulty: difficulty, pileOn: pileOn, planechase: planechase,
                                       command: start, decks: ([human] + ai).map { .init(sent: $0, name: named($0)) }))
        send(start)
    }

    /// What every new game starts from: no state, log, questions or result of the game before.
    func prepareGame() {
        log = []
        state = nil
        asks = []
        winner = nil
        gameOver = false
        notice = nil
        watching = false
        crash = nil
        reporting = false
        status = .starting
        dieRoll = nil
    }

    func ok() { send(["t": "ok"]) }
    func cancel() { send(["t": "cancel"]) }
    func click(card: Card) { send(["t": "card", "id": card.id]) }
    /// Forge's right click: take a creature out of the attack or block being declared.
    func removeFromCombat(_ card: Card) { send(["t": "card", "id": card.id, "button": 3]) }
    /// Pass priority automatically until this turn is over (any new prompt that needs me still interrupts).
    func endTurn() { send(["t": "endTurn"]) }
    /// Pass priority automatically until the stack is empty (an opponent's spell or attack, or any question, still stops it).
    func resolveStack() { send(["t": "resolveStack"]) }
    /// Say yes to the optional trigger being asked about, now and for the rest of the game.
    func alwaysYes() { send(["t": "alwaysYes"]) }
    /// Forget every "Always yes": optional abilities are asked about again.
    func askAgain() { send(["t": "askAgain"]) }
    func click(player: Int) { send(["t": "player", "id": player]) }
    func click(stack: Int) { send(["t": "stack", "id": stack]) }
    func pay(mana: String) { send(["t": "mana", "color": mana]) }
    func undo() { send(["t": "undo"]) }
    /// Every creature that can attack does, at whoever the attack is aimed at (Forge's Alpha Strike).
    func attackAll() { send(["t": "attackAll"]) }
    // MARK: my decks

    /// Asks the engine to read a decklist and check it. commanders: the user's pick when the list names none.
    func checkImport(text: String, name: String, commanders: [String]) {
        checkSerial += 1
        send(["t": "importCheck", "id": checkSerial, "text": text, "name": name, "commanders": commanders])
    }

    func saveImport(text: String, name: String, commanders: [String], replace: Bool) {
        deckSaved = nil
        send(["t": "importSave", "text": text, "name": name, "commanders": commanders, "replace": replace])
    }

    func viewDeck(path: String) {
        deckView = nil
        send(["t": "deckView", "path": path])
    }

    func renameDeck(path: String, to name: String) {
        deckSaved = nil
        send(["t": "deckRename", "path": path, "name": name])
    }

    /// Moves the deck's file to the Trash (it can be put back from there) and has the engine read the folder again.
    func deleteDeck(path: String) -> String? {
        do {
            try FileManager.default.trashItem(at: URL(fileURLWithPath: path), resultingItemURL: nil)
        } catch {
            return error.localizedDescription
        }
        if deckView?.path == path { deckView = nil }
        reloadMyDecks()
        return nil
    }

    func reloadMyDecks() { send(["t": "myDecks"]) }

    /// DEMONSTRATE_IMPORT_SAVE=2: once the pilot's import is saved, play it against the first three precons.
    func pilotSaved(_ saved: DeckSaved) {
        guard pilotPlay, saved.ok, let path = saved.path else { return }
        pilotPlay = false
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { self.startGame(human: path, ai: Array(self.decks.prefix(3))) }
    }

    /// Leaving the game also closes whatever the engine was asking; it takes the default answers from here on.
    func concede() {
        send(["t": "concede"])
        asks = []
    }

    func answer(_ ask: Ask, value: Any?) {
        send(["t": "answer", "id": ask.id, "value": value ?? NSNull()])
        asks.removeAll { $0.id == ask.id }
    }

    /// Start the engine again after it stopped.
    func restart() {
        guard process == nil else { return }
        state = nil
        asks = []
        gameOver = false
        crash = nil
        notice = nil
        status = .booting
        launch()
    }

    func backToLobby() {
        GameStats.shared.leaving(state)
        GameSummaryTracker.shared.leaving(state)
        send(["t": "quitMatch"])
        state = nil
        asks = []
        gameOver = false
        crash = nil
        reporting = false
        status = draftGame ? .drafting : .lobby
    }
}
