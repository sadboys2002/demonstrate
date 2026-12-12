import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// What lies under a player's side of the table. Stored as a short string:
///   ""                       none, the plain panel
///   "commander"              the art of that player's commander (Scryfall's art crop)
///   "forge:adv_bg_forest.jpg" one of the pictures Forge ships in res/skins/default
///   "card:Llanowar Elves"    the art of any card
///   "file:/path/to/mat.jpg"  a picture of one's own, copied into Application Support/Demonstrate/playmats
enum Playmat: Equatable {
    case none
    case commander
    case forge(String)
    case card(String)
    case file(String)

    init(_ s: String) {
        if s == "commander" { self = .commander }
        else if s.hasPrefix("forge:") { self = .forge(String(s.dropFirst(6))) }
        else if s.hasPrefix("card:") { self = .card(String(s.dropFirst(5))) }
        else if s.hasPrefix("file:") { self = .file(String(s.dropFirst(5))) }
        else { self = .none }
    }

    var stored: String {
        switch self {
        case .none: return ""
        case .commander: return "commander"
        case .forge(let f): return "forge:" + f
        case .card(let n): return "card:" + n
        case .file(let p): return "file:" + p
        }
    }

    var label: String {
        switch self {
        case .none: return "None"
        case .commander: return "Commander's art"
        case .forge(let f): return Self.forgeMats.first { $0.file == f }?.label ?? f
        case .card(let n): return "Art of \(n)"
        case .file(let p): return (p as NSString).lastPathComponent
        }
    }

    /// Forge's own backgrounds that make a good mat (res/skins/default), with names for the menu.
    static let forgeMats: [(file: String, label: String)] = [
        ("adv_bg_forest.jpg", "Forest village"), ("adv_bg_island.jpg", "Island bridges"),
        ("adv_bg_mountain.jpg", "Red mountains"), ("adv_bg_plains.jpg", "Wheat fields"),
        ("adv_bg_swamp.jpg", "Swamp house"), ("adv_bg_cave.jpg", "Canyon"), ("adv_bg_waste.jpg", "Frozen waste"),
        ("adv_bg_castle.jpg", "Throne room"), ("adv_bg_common.jpg", "Town gate"), ("adv_bg_dungeon.jpg", "Dungeon stair"),
        ("adv_bg_match.jpg", "Pine lake"), ("bg_day.jpg", "Sunrise"), ("bg_night.jpg", "Moonrise"),
        ("bg_match.jpg", "Slate"), ("bg_texture.jpg", "Shards"),
    ]
}

/// The playmat choices, kept with the other settings (Prefs.store). DEMONSTRATE_PLAYMAT and
/// DEMONSTRATE_PLAYMAT_OPPONENTS set them for one run.
final class PlaymatSettings: ObservableObject {
    static let shared = PlaymatSettings()

    /// How the opponents' mats are picked.
    enum Others: String, CaseIterable, Identifiable {
        case commander, forge, none
        var id: String { rawValue }
        var label: String {
            switch self {
            case .commander: return "Their commander's art"
            case .forge: return "One of Forge's mats each"
            case .none: return "None"
            }
        }
    }

    /// How much of the picture shows through.
    enum Strength: String, CaseIterable, Identifiable {
        case subtle, normal, vivid
        var id: String { rawValue }
        var label: String { rawValue.capitalized }
        var opacity: Double {
            switch self {
            case .subtle: return 0.22
            case .normal: return 0.4
            case .vivid: return 0.62
            }
        }
    }

    @Published var mine: Playmat { didSet { Prefs.store.set(mine.stored, forKey: "playmat.mine") } }
    @Published var others: Others { didSet { Prefs.store.set(others.rawValue, forKey: "playmat.opponents") } }
    @Published var strength: Strength { didSet { Prefs.store.set(strength.rawValue, forKey: "playmat.strength") } }

    private init() {
        let env = ProcessInfo.processInfo.environment
        mine = Playmat(env["DEMONSTRATE_PLAYMAT"] ?? Prefs.store.string(forKey: "playmat.mine") ?? "commander")
        others = Others(rawValue: env["DEMONSTRATE_PLAYMAT_OPPONENTS"] ?? Prefs.store.string(forKey: "playmat.opponents") ?? "")
            ?? .commander
        strength = Strength(rawValue: Prefs.store.string(forKey: "playmat.strength") ?? "") ?? .normal
    }

    /// The mat of a player at this table. Opponents on Forge's mats get one each by seat, never the same as mine.
    func mat(for player: PlayerState, in state: GameState) -> Playmat {
        if player.id == state.me { return mine }
        switch others {
        case .none: return .none
        case .commander: return .commander
        case .forge:
            var files = Playmat.forgeMats.map(\.file)
            if case .forge(let taken) = mine { files.removeAll { $0 == taken } }
            let seat = state.opponents.firstIndex { $0.id == player.id } ?? 0
            // the same commander gets the same mat from game to game (String.hashValue changes every launch)
            let name = player.commanders.first?.name ?? player.name
            let h = name.unicodeScalars.reduce(5381) { ($0 &* 33 &+ Int($1.value)) & 0x7fffffff }
            return .forge(files[(h + seat * 5) % files.count])
        }
    }
}

/// The pictures of mats: Forge's files and one's own, read once; card art comes from CardImages.
final class PlaymatImages {
    static let shared = PlaymatImages()
    /// The engine folder (its res/ holds Forge's pictures); set when the app starts.
    var engineDir: URL?
    private var cache: [String: NSImage] = [:]

    /// Where pictures of one's own are kept, so a mat survives the original being moved.
    static var ownDir: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Demonstrate/playmats")
    }

    func file(_ mat: Playmat) -> NSImage? {
        let url: URL?
        switch mat {
        case .forge(let f): url = engineDir?.appendingPathComponent("res/skins/default/" + f)
        case .file(let p): url = URL(fileURLWithPath: p)
        default: return nil
        }
        guard let url else { return nil }
        if let done = cache[url.path] { return done }
        guard let img = NSImage(contentsOf: url) else { return nil }
        cache[url.path] = img
        return img
    }

    /// Copies a picture into ownDir and returns the mat for the copy.
    static func adopt(_ source: URL) throws -> Playmat {
        guard let dir = ownDir else { throw CocoaError(.fileNoSuchFile) }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        var target = dir.appendingPathComponent(source.lastPathComponent)
        if target.standardizedFileURL != source.standardizedFileURL {
            var n = 2
            let base = source.deletingPathExtension().lastPathComponent, ext = source.pathExtension
            while FileManager.default.fileExists(atPath: target.path) {
                target = dir.appendingPathComponent("\(base) \(n).\(ext)")
                n += 1
            }
            try FileManager.default.copyItem(at: source, to: target)
        }
        return .file(target.path)
    }
}

/// The picture of a mat, filling its frame, or nothing while it loads or when there is none.
struct PlaymatPicture: View {
    let mat: Playmat
    /// For "commander": whose commander.
    var commander: String?
    @ObservedObject private var images = CardImages.shared
    @AppStorage("showCardImages") private var showImages = true

    /// The card whose art is wanted, if the mat is a card's art (Scryfall pictures must be on).
    private var artName: String? {
        guard showImages else { return nil }
        switch mat {
        case .commander: return commander
        case .card(let n): return n
        default: return nil
        }
    }

    private var image: NSImage? {
        if let artName { return images.image(named: artName, .art) }
        return PlaymatImages.shared.file(mat)
    }

    var body: some View {
        GeometryReader { geo in
            if let image {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFill()
                    .frame(width: geo.size.width, height: geo.size.height).clipped()
            }
        }
        .task(id: artName) { if let artName { images.load(named: artName, .art) } }
    }
}

/// A player's mat under their panel: the picture at the chosen strength, darker toward the top so the life total and
/// the name stay readable.
struct PlaymatBackdrop: View {
    let mat: Playmat
    var commander: String?
    @ObservedObject private var settings = PlaymatSettings.shared

    var body: some View {
        if mat != .none {
            PlaymatPicture(mat: mat, commander: commander)
                .opacity(settings.strength.opacity)
                .overlay(LinearGradient(colors: [Theme.panel.opacity(0.85), Theme.panel.opacity(0)],
                                        startPoint: .top, endPoint: UnitPoint(x: 0.5, y: 0.35)))
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
    }
}

/// Picks my mat (the lobby and Settings), with a preview, and how the opponents' are picked.
struct PlaymatPicker: View {
    @ObservedObject private var settings = PlaymatSettings.shared
    /// My commander, for the preview of "commander", when the deck in my seat is known.
    var commander: String?
    var showOthers = true
    @State private var askingCard = false
    @State private var cardName = ""
    @State private var error: String?

    private static let pickCard = "pick:card", pickFile = "pick:file"

    var body: some View {
        HStack(alignment: .top, spacing: Metric.space("playmat.previewGap", 12)) {
            preview
            VStack(alignment: .leading, spacing: Metric.space("playmat.rows", 6)) {
                PopUp(label: settings.mine.label) {
                Picker("Playmat", selection: Binding(get: { settings.mine.stored }, set: choose)) {
                    Text("None").tag("")
                    Text("My commander's art").tag("commander")
                    Section("Forge's mats") {
                        ForEach(Playmat.forgeMats, id: \.file) { Text($0.label).tag("forge:" + $0.file) }
                    }
                    Section("Other") {
                        if case .card = settings.mine { Text(settings.mine.label).tag(settings.mine.stored) }
                        if case .file = settings.mine { Text(settings.mine.label).tag(settings.mine.stored) }
                        Text("Art of a card…").tag(Self.pickCard)
                        Text("A picture of my own…").tag(Self.pickFile)
                    }
                }
                }
                .frame(width: Metric.size("playmat.picker", 250))
                if showOthers {
                    HStack(spacing: Metric.space("playmat.opponentsGap", 8)) {
                        Text("Opponents").font(.system(size: Metric.font("playmat.label", 13))).foregroundStyle(Theme.dim)
                        PopUp(label: settings.others.label) {
                            Picker("Opponents", selection: $settings.others) {
                                ForEach(PlaymatSettings.Others.allCases) { Text($0.label).tag($0) }
                            }
                        }
                    }
                    .frame(width: Metric.size("playmat.opponents", 330))
                }
                if let error {
                    Text(error).font(.system(size: Metric.font("playmat.error", 11))).foregroundStyle(Theme.danger)
                }
            }
        }
        .popover(isPresented: $askingCard, arrowEdge: .bottom) {
            VStack(alignment: .leading, spacing: Metric.space("playmat.askRows", 8)) {
                Text("Which card's art?").font(.system(size: Metric.font("playmat.askTitle", 12), weight: .semibold))
                TextField("Card name, e.g. Llanowar Elves", text: $cardName)
                    .textFieldStyle(DemoFieldStyle())
                    .frame(width: Metric.size("playmat.askField", 260))
                    .onSubmit(useCard)
                Text("The art comes from Scryfall, like the card pictures.").font(.system(size: Metric.font("help", 11))).foregroundStyle(.secondary)
                HStack {
                    Spacer()
                    Button("Cancel") { askingCard = false }
                    Button("Use", action: useCard).keyboardShortcut(.defaultAction).buttonStyle(.primary)
                        .disabled(cardName.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
            .padding(Metric.space("playmat.ask", 14))
            .demonstrateStyle()
        }
    }

    private var preview: some View {
        ZStack {
            RoundedRectangle(cornerRadius: Metric.radius("playmat.preview", 6)).fill(Theme.panel)
            if settings.mine == .none {
                Text("No mat").font(.system(size: Metric.font("playmat.previewNote", 11))).foregroundStyle(Theme.dim)
            } else if settings.mine == .commander && commander == nil {
                Text("Your commander's art").font(.system(size: Metric.font("playmat.previewNote", 11))).foregroundStyle(Theme.dim).multilineTextAlignment(.center)
            } else {
                PlaymatPicture(mat: settings.mine, commander: commander)
            }
        }
        .frame(width: Metric.size("playmat.previewWidth", 96), height: Metric.size("playmat.previewHeight", 54))
        .clipShape(RoundedRectangle(cornerRadius: Metric.radius("playmat.preview", 6)))
        .overlay(RoundedRectangle(cornerRadius: Metric.radius("playmat.preview", 6)).strokeBorder(Theme.panelEdge))
        .help(settings.mine.label)
    }

    private func choose(_ tag: String) {
        error = nil
        switch tag {
        case Self.pickCard:
            if case .card(let n) = settings.mine { cardName = n } else { cardName = "" }
            askingCard = true
        case Self.pickFile:
            let panel = NSOpenPanel()
            panel.allowedContentTypes = [.image]
            panel.message = "Choose a picture for your playmat. A copy is kept with Demonstrate's settings."
            guard panel.runModal() == .OK, let url = panel.url else { return }
            do { settings.mine = try PlaymatImages.adopt(url) } catch { self.error = "Could not copy the picture: \(error.localizedDescription)" }
        default:
            settings.mine = Playmat(tag)
        }
    }

    private func useCard() {
        let name = cardName.trimmingCharacters(in: .whitespaces)
        guard !name.isEmpty else { return }
        settings.mine = .card(name)
        askingCard = false
    }
}
