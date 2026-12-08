import AppKit
import Foundation

/// Owns the Forge bridge process and the JSON-lines conversation with it.
final class Engine: ObservableObject {
    enum Status: Equatable {
        case booting
        case lobby
        case starting
        case playing
        case failed(String)
    }

    @Published var status: Status = .booting
    @Published var decks: [String] = []
    /// Decks of our own, from the project's decks/ folder; started by path.
    @Published var ourDecks: [OurDeck] = []
    @Published var state: GameState?
    @Published var log: [LogEntry] = []
    @Published var asks: [Ask] = []
    @Published var winner: String?
    @Published var gameOver = false
    @Published var inspected: Card?
    @Published var flash = false
    @Published var notice: String?
    /// Information that needs no answer (another player's vote, say): shown briefly, never blocks play.
    @Published var toast: String?
    /// Popovers and confirmations open above the table; while any is, the prompt's Return/Escape shortcuts are off.
    @Published var popovers = 0
    @Published var confirmingConcede = false
    /// In a game and still playing it: what the Game menu's commands need.
    var canAct: Bool { status == .playing && !gameOver && crash == nil && state?.mePlayer?.lost != true }
    var promptHasKeys: Bool {
        popovers <= 0 && !confirmingConcede && asks.isEmpty && crash == nil && !gameOver && notice == nil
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

    private var process: Process?
    private var stdinHandle: FileHandle?
    private var buffer = Data()
    private let parseQueue = DispatchQueue(label: "demonstrate.engine.parse")
    private let decoder = JSONDecoder()
    let root: URL?

    init() {
        root = Engine.findRoot()
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: nil) { [weak self] _ in
            self?.process?.terminate()
        }
    }

    private static func loadStops(_ key: String, fallback: Set<String>) -> Set<String> {
        (UserDefaults.standard.array(forKey: key) as? [String]).map(Set.init) ?? fallback
    }

    private func saveStops() {
        UserDefaults.standard.set(Array(myStops), forKey: "stops.mine")
        UserDefaults.standard.set(Array(theirStops), forKey: "stops.theirs")
        sendStops()
    }

    func sendStops() {
        send(["t": "stops", "mine": Array(myStops), "theirs": Array(theirStops)])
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

    func launch() {
        guard process == nil else { return }
        guard let root else {
            status = .failed("Could not find the Demonstrate project folder (set DEMONSTRATE_ROOT, and run bridge/build.sh first).")
            return
        }
        let java = root.appendingPathComponent("tools/jdk/Contents/Home/bin/java")
        guard let classpath = try? String(contentsOf: root.appendingPathComponent("bridge/build/run.classpath"), encoding: .utf8) else {
            status = .failed("Bridge is not built. Run bridge/build.sh.")
            return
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
                    self.ourDecks = m.ours ?? []
                    self.status = .lobby
                    self.sendStops()
                }
            case "state":
                let s = try decoder.decode(GameState.self, from: line)
                DispatchQueue.main.async {
                    self.state = s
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
                        if m.kind == "info" {
                            let title = (m.title ?? "").trimmingCharacters(in: .whitespaces)
                            self.showToast((title.isEmpty ? "" : title + " — ") + Card.plain(text))
                        } else {
                            self.notice = Card.plain(text)
                        }
                    }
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
                    if self.status == .starting { self.status = .lobby }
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
        guard let stdinHandle, var data = try? JSONSerialization.data(withJSONObject: message) else { return }
        data.append(0x0A)
        try? stdinHandle.write(contentsOf: data)
    }

    func startGame(human: String, ai: [String]) {
        log = []
        state = nil
        asks = []
        winner = nil
        gameOver = false
        notice = nil
        watching = false
        crash = nil
        status = .starting
        send(["t": "start", "human": human, "ai": ai])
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
        send(["t": "quitMatch"])
        state = nil
        asks = []
        gameOver = false
        crash = nil
        status = .lobby
    }
}
