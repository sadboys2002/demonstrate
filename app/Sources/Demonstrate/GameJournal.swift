import AppKit
import Foundation
import SwiftUI

// The running record of the game being played, and "Report a problem", which saves it.
//
// The journal keeps what a chat needs to look at a game afterwards: what Start sent (the seed, the decks, the
// difficulty and pile-on), the whole game log in the format of bridge/deck_games.py's gSEED.log (the engine's log
// lines, plus a TABLE and a BOARD line whenever those change, so bridge/death_stats.py and resource_stats.py read
// it as they read a test game), and the last state the engine sent, as it came.
//
// A report is a folder, ~/Library/Application Support/Demonstrate/reports/<date-time>/ (see ProblemReport). Nothing
// is written anywhere else and nothing is sent anywhere. DEMONSTRATE_REPORTS=<folder> keeps reports/ (and the game
// summaries' summaries/, GameSummary.swift) in that folder instead; a run with another test hook and without it writes reports
// to a temporary folder, so a test never adds to the player's.

/// Where the app keeps its reports and game summaries.
enum Records {
    static let base: URL? = {
        let env = ProcessInfo.processInfo.environment
        if let path = env["DEMONSTRATE_REPORTS"], !path.isEmpty { return URL(fileURLWithPath: path) }
        if Prefs.testRun { return nil }
        return FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?.appendingPathComponent("Demonstrate")
    }()

    /// "2026-12-13 21.04.33": a folder or file name that sorts by time.
    static func stamp(_ date: Date = Date()) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH.mm.ss"
        return f.string(from: date)
    }

    /// A name under `folder` that is not taken: "x", then "x-2", "x-3".
    static func free(_ name: String, ext: String = "", in folder: URL) -> URL {
        let suffix = ext.isEmpty ? "" : "." + ext
        var url = folder.appendingPathComponent(name + suffix)
        var n = 2
        while FileManager.default.fileExists(atPath: url.path) {
            url = folder.appendingPathComponent("\(name)-\(n)\(suffix)")
            n += 1
        }
        return url
    }
}

final class GameJournal {
    static let shared = GameJournal()

    struct Deck {
        /// What Start sent for the seat: a path or a precon's name; "draft:<name>" for a draft deck.
        var sent: String
        var name: String
    }

    /// What Start said about the game: the state does not say it.
    struct Game {
        var date = Date()
        var seed: Int
        /// "commander" or "draft".
        var mode: String
        var difficulty: String?
        var pileOn: Int?
        var planechase = false
        /// The start message as it was sent to the engine.
        var command: [String: Any]
        /// In seat order, me first. A draft game knows only my deck.
        var decks: [Deck]
    }

    private(set) var game: Game?
    /// The game log so far, one line each: "<seconds> T<turn> <TYPE>: <text>".
    private(set) var lines: [String] = []
    /// The last state the engine sent: decoded, and as it came.
    private(set) var lastState: GameState?
    private(set) var lastRaw: Data?
    private var lastTable = ""
    private var lastBoard = ""
    private var lastPools = ""
    private var lastPhase: String?

    /// A seed for a new game: DEMONSTRATE_SEED in a test run, otherwise drawn here, so every game has one to report.
    static func newSeed() -> Int {
        if let s = ProcessInfo.processInfo.environment["DEMONSTRATE_SEED"].flatMap(Int.init) { return s }
        return Int.random(in: 1...999_999_999)
    }

    func begin(_ game: Game) {
        self.game = game
        lines = []
        lastState = nil
        lastRaw = nil
        lastTable = ""
        lastBoard = ""
        lastPools = ""
        lastPhase = nil
        GameSummaryTracker.shared.begin(game)
    }

    /// A state arrived: its log lines, and the table and the board where they changed.
    func record(_ s: GameState, raw: Data) {
        guard let game else { return }
        let t = Int(Date().timeIntervalSince(game.date))
        for e in s.log {
            lines.append("\(t) T\(s.turn) \(e.type): \(e.text.replacingOccurrences(of: "\n", with: " "))")
        }
        // floating mana, as each step sees it
        let pools = s.players.filter { !$0.mana.isEmpty }.map { p in
            p.name + " " + p.mana.sorted { $0.key < $1.key }.map { "{\($0.key)}x\($0.value)" }.joined()
        }.joined(separator: "; ")
        if pools != lastPools || (!pools.isEmpty && s.phase != lastPhase) {
            lines.append("\(t) T\(s.turn) POOL: \(s.phase ?? "None"): \(pools.isEmpty ? "empty" : pools)")
        }
        lastPools = pools
        lastPhase = s.phase
        let table = Self.tableLine(s)
        if table != lastTable {
            lines.append("\(t) T\(s.turn) TABLE: \(table)")
            lastTable = table
        }
        let board = Self.boardLine(s)
        if board != lastBoard {
            lines.append("\(t) T\(s.turn) BOARD: \(board)")
            lastBoard = board
        }
        lastState = s
        lastRaw = raw
        GameSummaryTracker.shared.record(s)
    }

    // MARK: the TABLE and BOARD lines, as bridge/deck_games.py writes them

    /// One player after another, in seat order: name, life, poison counters, cards in library, differently named
    /// Gates with a "+" when Maze's End is in play, the most commander damage taken from one commander, "out" if lost.
    static func tableLine(_ s: GameState) -> String {
        s.players.map { p in
            let gates = Set(p.battlefield.filter { c in
                (c.type.components(separatedBy: "—").last ?? "").split(separator: " ").contains("Gate")
            }.map(\.name)).count
            let maze = p.battlefield.contains { $0.name == "Maze's End" } ? "+" : ""
            let cmd = max(p.commanderDamage.values.max() ?? 0, 0)
            return "\(p.name) | life \(p.life) poison \(p.counters["Poison"] ?? 0) library \(p.libraryCount) gates \(gates)\(maze) cmd \(cmd)"
                + (p.lost ? " out" : "")
        }.joined(separator: " || ")
    }

    private static func hasKeyword(_ c: Card, _ keyword: String) -> Bool {
        c.text.range(of: "(^|\\n|, )\(keyword)(,|\\n|$| \\(| [A-Z{0-9])", options: [.regularExpression, .caseInsensitive]) != nil
    }

    /// The phase, then one player after another: creatures (power/toughness, then f flying, r reach, v vigilance,
    /// d defender, x trample, n menace, t tapped, a attacking), the hand where the app may see it ("?" where not, then
    /// the count), and lands, untapped lands and untapped permanents that make mana.
    static func boardLine(_ s: GameState) -> String {
        var parts = [s.phase ?? "None"]
        for p in s.players where !p.lost {
            let creatures = p.battlefield.filter(\.isCreature).map { c -> String in
                let flags: [(String, Bool)] = [("f", hasKeyword(c, "Flying")), ("r", hasKeyword(c, "Reach")), ("v", hasKeyword(c, "Vigilance")),
                                               ("d", hasKeyword(c, "Defender")), ("x", hasKeyword(c, "Trample")), ("n", hasKeyword(c, "Menace")),
                                               ("t", c.tapped), ("a", c.attacking)]
                return "\(c.name) \(c.power ?? 0)/\(c.toughness ?? 0)" + flags.filter(\.1).map { " " + $0.0 }.joined()
            }
            let hand = p.hand.count == p.handCount ? p.hand.map(\.name).joined(separator: "; ") : "?"
            let lands = p.battlefield.filter(\.isLand)
            let mana = p.battlefield.filter { c in
                !c.tapped && (c.isLand || c.text.range(of: "\\{T\\}[^\\n]*: Add ", options: .regularExpression) != nil) && !(c.isCreature && c.sick)
            }.count
            parts.append("\(p.name) | creatures \(creatures.joined(separator: "; ")) | hand \(hand) (\(p.handCount)) | lands \(lands.count) untapped "
                         + "\(lands.filter { !$0.tapped }.count) mana \(mana)")
        }
        return parts.joined(separator: " || ")
    }
}

// MARK: - the report

/// "Report a problem": a folder with everything a chat needs to look at this game again.
///
///   report.json   the seed, the decks, the difficulty and pile-on, the app's version (its commit), the turn and
///                 phase, the start message as sent, and the note
///   note.txt      what the player wrote
///   game.log      the game log (deck_games.py's gSEED.log format)
///   state.json    the last state the app received
///   bridge.log    the engine's log (engine/bridge.log), as far as it had got
///   window.png    the window as it was when the button was pressed
///   decks/        the four decks' files, "<seat> <name>.dck", seat 0 is the player's
///
/// bridge/report_replay.py plays a report's game again on its seed, or prints its last board (README, "Replaying a report").
enum ProblemReport {
    static var folder: URL {
        Records.base?.appendingPathComponent("reports")
            ?? FileManager.default.temporaryDirectory.appendingPathComponent("demonstrate-reports")
    }

    /// The window as it is now, as a PNG: taken when the button is pressed, before the sheet covers the table.
    static func picture() -> Data? {
        guard let view = NSApp.windows.first(where: { $0.contentView != nil && $0.sheetParent == nil && $0.title == "Demonstrate" })?.contentView,
              let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return nil }
        view.cacheDisplay(in: view.bounds, to: rep)
        return rep.representation(using: .png, properties: [:])
    }

    /// The commit the app was built from: a packaged app carries it (make_app.sh); a run from the project folder asks git.
    static func appVersion(_ engine: Engine) -> String {
        if engine.payload != nil, let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String, !v.isEmpty { return v }
        guard let root = engine.root else { return "unknown" }
        func git(_ args: [String]) -> String? {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/git")
            p.arguments = ["-C", root.path] + args
            let out = Pipe()
            p.standardOutput = out
            p.standardError = FileHandle.nullDevice
            guard (try? p.run()) != nil else { return nil }
            let data = out.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            guard p.terminationStatus == 0 else { return nil }
            return String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard let commit = git(["rev-parse", "--short", "HEAD"]), !commit.isEmpty else { return "unknown" }
        // code changed since that commit and not committed: the commit alone would not say what ran
        let changed = git(["status", "--porcelain", "--untracked-files=no", "--", "app", "bridge", "patches"]).map { !$0.isEmpty } ?? false
        return commit + (changed ? " with uncommitted changes" : "")
    }

    /// Where a seat's deck is on disk: the path Start sent, a precon by its name, or a draft's folder.
    private static func deckFile(_ deck: GameJournal.Deck, _ engine: Engine) -> URL? {
        let fm = FileManager.default
        guard let root = engine.root else { return nil }
        if deck.sent.hasPrefix("draft:") {
            let u = root.appendingPathComponent("engine/user/decks/draft/" + deck.sent.dropFirst("draft:".count))
            return fm.fileExists(atPath: u.path) ? u : nil
        }
        if deck.sent.hasPrefix("/"), fm.fileExists(atPath: deck.sent) { return URL(fileURLWithPath: deck.sent) }
        let precon = root.appendingPathComponent("engine/res/quest/commanderprecons/\(deck.sent).dck")
        return fm.fileExists(atPath: precon.path) ? precon : nil
    }

    /// Writes the report and returns its folder.
    static func save(note: String, picture: Data?, engine: Engine) throws -> URL {
        let fm = FileManager.default
        let journal = GameJournal.shared
        try fm.createDirectory(at: folder, withIntermediateDirectories: true)
        let dir = Records.free(Records.stamp(), in: folder)
        try fm.createDirectory(at: dir, withIntermediateDirectories: true)

        try (note + "\n").write(to: dir.appendingPathComponent("note.txt"), atomically: true, encoding: .utf8)
        try (journal.lines.joined(separator: "\n") + "\n").write(to: dir.appendingPathComponent("game.log"), atomically: true, encoding: .utf8)
        if let raw = journal.lastRaw {
            let pretty = (try? JSONSerialization.jsonObject(with: raw)).flatMap {
                try? JSONSerialization.data(withJSONObject: $0, options: [.prettyPrinted, .sortedKeys])
            }
            try (pretty ?? raw).write(to: dir.appendingPathComponent("state.json"))
        }
        if let log = engine.root?.appendingPathComponent("engine/bridge.log"), fm.fileExists(atPath: log.path) {
            try? fm.copyItem(at: log, to: dir.appendingPathComponent("bridge.log"))
        }
        if let picture { try? picture.write(to: dir.appendingPathComponent("window.png")) }

        var decks: [[String: Any]] = []
        if let game = journal.game {
            let decksDir = dir.appendingPathComponent("decks")
            try fm.createDirectory(at: decksDir, withIntermediateDirectories: true)
            for (seat, deck) in game.decks.enumerated() {
                var entry: [String: Any] = ["seat": seat, "name": deck.name, "sent": deck.sent]
                if let file = deckFile(deck, engine) {
                    let safe = deck.name.replacingOccurrences(of: "/", with: "-").replacingOccurrences(of: ":", with: "-")
                    let copy = "\(seat) \(safe)" + (file.pathExtension.isEmpty ? "" : "." + file.pathExtension)
                    if (try? fm.copyItem(at: file, to: decksDir.appendingPathComponent(copy))) != nil { entry["file"] = "decks/" + copy }
                }
                decks.append(entry)
            }
        }

        let s = journal.lastState
        var report: [String: Any] = [
            "version": 1,
            "date": ISO8601DateFormatter().string(from: Date()),
            "app": appVersion(engine),
            "packaged": engine.payload != nil,
            "note": note,
            "decks": decks,
            "turn": s?.turn ?? 0,
            "phase": s?.phase ?? "",
            "prompt": s?.prompt.message ?? "",
            "questions": engine.asks.map { ["kind": $0.kind, "title": $0.title ?? "", "message": $0.message ?? ""] },
            "gameOver": engine.gameOver,
            "winner": engine.winner ?? "",
            "crash": engine.crash ?? "",
            "players": (s?.players ?? []).map { p in
                ["name": p.name, "me": p.id == s?.me, "life": p.life, "lost": p.lost, "won": p.won ?? false,
                 "lossReason": p.lossReason ?? "", "commanders": p.commanders.map(\.name)] as [String: Any]
            },
        ]
        if let game = journal.game {
            report["seed"] = game.seed
            report["mode"] = game.mode
            report["difficulty"] = game.difficulty ?? ""
            report["pileOn"] = game.pileOn ?? 100
            report["planechase"] = game.planechase
            report["started"] = ISO8601DateFormatter().string(from: game.date)
            report["start"] = game.command
        }
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: dir.appendingPathComponent("report.json"))
        return dir
    }
}

/// The sheet behind "Report a problem…": a note, then Save.
struct ReportSheet: View {
    @EnvironmentObject var engine: Engine
    @State private var note = ""
    @State private var problem: String?
    @FocusState private var typing: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("report.stack", 12)) {
            Text("Report a problem").font(.system(size: Metric.font("report.title", 15), weight: .bold)).foregroundStyle(Theme.ink)
            Text("Saves this game's seed, decks, settings and logs, the last board and a picture of the window to a folder on this Mac, so a chat can look at the game again. Nothing is sent anywhere.")
                .font(.system(size: Metric.font("report.note", 12))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            Text("What happened?").font(.system(size: Metric.font("report.label", 12), weight: .semibold)).foregroundStyle(Theme.ink)
            TextEditor(text: $note)
                .font(.system(size: Metric.font("report.text", 13)))
                .focused($typing)
                .frame(height: Metric.size("report.textHeight", 110))
                .padding(Metric.space("report.textPad", 4))
                .background(RoundedRectangle(cornerRadius: Metric.radius("report.text", 8)).fill(Theme.wash(.faint)))
                .accessibilityLabel("What happened?")
            if let problem {
                Text(problem).font(.system(size: Metric.font("report.note", 12))).foregroundStyle(Theme.danger).fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                Spacer()
                Button("Cancel") { engine.closeReport() }.keyboardShortcut(.cancelAction)
                Button("Save Report") {
                    if let why = engine.saveReport(note: note) { problem = why }
                }
                .keyboardShortcut(.defaultAction).buttonStyle(.primary)
            }
            .controlSize(.large)
        }
        .padding(Metric.space("report.padding", 20))
        .frame(width: Metric.size("report.width", 460))
        .background(Theme.panel)
        .onAppear { typing = true }
    }
}

extension Engine {
    /// A game is on screen, being played or just over: there is something to report.
    var canReport: Bool { status == .playing && GameJournal.shared.game != nil }

    /// Opens the report sheet; the window's picture is taken first, while the table still shows.
    func reportProblem() {
        guard canReport, !reporting else { return }
        reportPicture = ProblemReport.picture()
        reporting = true
    }

    func closeReport() {
        reporting = false
        reportPicture = nil
    }

    /// Saves the report and shows its folder in the Finder. Returns why it could not be saved, or nil.
    @discardableResult
    func saveReport(note: String, reveal: Bool = !Prefs.testRun) -> String? {
        do {
            let dir = try ProblemReport.save(note: note.trimmingCharacters(in: .whitespacesAndNewlines),
                                             picture: reportPicture ?? ProblemReport.picture(), engine: self)
            lastReport = dir
            closeReport()
            showToast("Report saved: \(dir.lastPathComponent)")
            if reveal { NSWorkspace.shared.activateFileViewerSelecting([dir]) }
            return nil
        } catch {
            return "Could not save the report: \(error.localizedDescription)"
        }
    }
}
