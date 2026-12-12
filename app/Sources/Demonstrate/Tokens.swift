import AppKit
import Observation
import SwiftUI

/// The app's design tokens: colors (Theme), and type sizes, spacing, radii, sizes and motion (Metric) (docs/design-tool-plan.md). Penpot is where they
/// are tuned; this store reads them from files and redraws the app when a file changes, without a rebuild.
///
/// A token file is in Penpot's format, Tokens Studio's flavor of the W3C design-token format, as Penpot's
/// `get-file-tokens` returns it: one group per token set, `$metadata` naming the active sets and their order, groups
/// nested by the dots of a token's name, and each token `{"$value": "#121A1C", "$type": "color"}`. A value may point
/// at another token, `"{color.base.panel}"`, and a number may be arithmetic on others, `"{scale.font.11} * 1.5"`.
///
/// The files, later ones winning token by token:
///   1. the app's own: Contents/Resources/demonstrate/demonstrate.tokens.json in a packaged app (make_app.sh), or
///      app/Resources/demonstrate.tokens.json when the app runs from the project folder
///   2. ~/Library/Application Support/Demonstrate/tokens.json if there is one: what tuning writes (left out of test
///      runs, so a snapshot never depends on it)
///   3. DEMONSTRATE_TOKENS=<path>
/// They are checked twice a second. Theme's members read this store inside `body`, so Observation redraws exactly the
/// views that use a token when it changes, and nothing else loses its state. A file that doesn't parse leaves the last
/// good values; a token that is missing or can't be read falls back to the value written in the code.
@Observable
final class Tokens {
    static let shared = Tokens()

    private(set) var colors: [String: Color] = [:]
    private(set) var numbers: [String: Double] = [:]
    /// What was wrong with the last load (a file that doesn't parse, a value that can't be read), or nil.
    private(set) var problem: String?
    /// The override files that are there now (Application Support's tokens.json, DEMONSTRATE_TOKENS): while one is,
    /// the app isn't showing just the values it ships with. TokenNotice says so on screen.
    private(set) var overrides: [String] = []
    /// Every token as it stands, by name: what the tuning panel lists (TuningPanel.swift).
    private(set) var entries: [Entry] = []

    /// A token as the files give it: its value as written ("#121A1C", "11", "{scale.font.11}"), and the value the
    /// app ships with, to tell a change and to put it back.
    struct Entry: Identifiable, Equatable {
        let name: String
        let type: String
        let value: String
        let description: String
        /// The value in the app's own token file; nil for a token only an override has.
        let base: String?
        var id: String { name }
        var changed: Bool { base != value }
        /// "scale.font" when the value points at a step of that scale, as type sizes, spacing and radii do.
        var scale: String? {
            guard value.hasPrefix("{scale."), value.hasSuffix("}"), !value.dropFirst().contains("{") else { return nil }
            let parts = value.dropFirst().dropLast().split(separator: ".")
            return parts.count == 3 ? parts[0] + "." + parts[1] : nil
        }
    }

    @ObservationIgnored let files: [URL]
    @ObservationIgnored private var stamps: [URL: Stamp] = [:]
    @ObservationIgnored private var lastGood: [URL: [String: Raw]] = [:]
    @ObservationIgnored private var timer: DispatchSourceTimer?

    private struct Stamp: Equatable { let modified: Date?; let size: Int? }
    private struct Raw { let type: String; let value: String; var description = "" }

    init(files: [URL] = Tokens.locate()) {
        self.files = files
        reload()
        let t = DispatchSource.makeTimerSource(queue: .main)
        t.schedule(deadline: .now() + 0.5, repeating: 0.5, leeway: .milliseconds(100))
        t.setEventHandler { [weak self] in self?.checkFiles() }
        t.resume()
        timer = t
    }

    func color(_ name: String, _ fallback: Color) -> Color { colors[name] ?? fallback }
    func number(_ name: String, _ fallback: Double) -> Double { numbers[name] ?? fallback }

    // MARK: files

    static func locate() -> [URL] {
        let env = ProcessInfo.processInfo.environment
        var files: [URL] = []
        // the same choice Engine makes: DEMONSTRATE_ROOT means the project folder even inside a packaged app
        if env["DEMONSTRATE_ROOT"] == nil, let payload = Engine.findPayload() {
            files.append(payload.appendingPathComponent("demonstrate.tokens.json"))
        } else if let root = Engine.findRoot() {
            files.append(root.appendingPathComponent("app/Resources/demonstrate.tokens.json"))
        }
        if !Prefs.testRun, let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first {
            files.append(support.appendingPathComponent("Demonstrate/tokens.json"))
        }
        if let path = env["DEMONSTRATE_TOKENS"], !path.isEmpty {
            files.append(URL(fileURLWithPath: (path as NSString).expandingTildeInPath))
        }
        return files
    }

    private static func stamp(_ url: URL) -> Stamp {
        let a = try? FileManager.default.attributesOfItem(atPath: url.path)
        return Stamp(modified: a?[.modificationDate] as? Date, size: (a?[.size] as? NSNumber)?.intValue)
    }

    private func checkFiles() {
        if files.contains(where: { Self.stamp($0) != stamps[$0] }) { reload() }
    }

    // MARK: loading

    func reload() {
        var raw: [String: Raw] = [:]
        var problems: [String] = []
        for url in files {
            let s = Self.stamp(url)
            stamps[url] = s
            guard s.modified != nil else { lastGood[url] = nil; continue }   // a file that isn't there adds nothing
            do {
                let tokens = try Self.read(Data(contentsOf: url))
                lastGood[url] = tokens
            } catch {
                problems.append("\(url.lastPathComponent): \(error.localizedDescription)")
            }
            raw.merge(lastGood[url] ?? [:]) { _, new in new }
        }

        var colors: [String: Color] = [:]
        var numbers: [String: Double] = [:]
        for (name, token) in raw {
            guard let value = Self.resolve(name, in: raw) else { problems.append("\(name): the alias leads nowhere"); continue }
            switch token.type {
            case "color":
                if let c = Self.color(value) { colors[name] = c } else { problems.append("\(name): not a color, \(value)") }
            case "number", "opacity", "dimension", "dimensions", "sizing", "spacing", "borderRadius", "borderWidth", "fontSizes",
                 "fontWeights", "letterSpacing", "rotation":
                if let n = Self.number(value) { numbers[name] = n } else { problems.append("\(name): not a number, \(value)") }
            default:
                break   // typography, shadow, font families...: not used yet
            }
        }
        let problem = problems.isEmpty ? nil : problems.sorted().joined(separator: "\n")
        if let problem, problem != self.problem { NSLog("Demonstrate tokens: %@", problem) }
        // assign only what changed, so an unchanged reload redraws nothing
        if colors != self.colors { self.colors = colors }
        if numbers != self.numbers { self.numbers = numbers }
        if problem != self.problem { self.problem = problem }
        let overrides = files.dropFirst().filter { stamps[$0]?.modified != nil }.map(\.lastPathComponent)
        if overrides != self.overrides { self.overrides = overrides }
        let shipped = files.first.flatMap { lastGood[$0] } ?? [:]
        let entries = raw.map { name, t in
            Entry(name: name, type: t.type, value: t.value,
                  description: t.description.isEmpty ? shipped[name]?.description ?? "" : t.description, base: shipped[name]?.value)
        }.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        if entries != self.entries { self.entries = entries }
    }

    // MARK: writing (the tuning panel)

    /// The override file a change is written to: DEMONSTRATE_TOKENS if given, else Application Support's tokens.json.
    /// Nil in a test run without DEMONSTRATE_TOKENS, which reads no override.
    var overrideTarget: URL? { files.count > 1 ? files.last : nil }

    /// The steps of a scale ("scale.font"), smallest first.
    func steps(of scale: String) -> [Entry] {
        entries.filter { $0.name.hasPrefix(scale + ".") }
            .sorted { (Self.number($0.value) ?? 0) < (Self.number($1.value) ?? 0) }
    }

    /// Gives tokens new values, written as they would be in Penpot ("#5A1010", "12", "{scale.font.11}"), and writes
    /// the override file: the app's own token document with every value that now differs from it, so the file is
    /// whole and `design/tokens-keep.sh` can keep it. When nothing differs any more the file is removed. The app
    /// redraws at once.
    func set(_ changes: [String: String]) {
        guard let target = overrideTarget, let first = files.first, let data = try? Data(contentsOf: first),
              var doc = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        var differing: [(name: String, value: String, type: String)] = []
        var seen = Set<String>()
        for e in entries {
            seen.insert(e.name)
            let value = changes[e.name] ?? e.value
            if value != e.base { differing.append((e.name, value, e.type)) }
        }
        for (name, value) in changes where !seen.contains(name) { differing.append((name, value, "number")) }
        guard !differing.isEmpty else { resetAll(); return }

        let sets = doc.keys.filter { !$0.hasPrefix("$") }.sorted()
        for d in differing {
            let path = d.name.split(separator: ".").map(String.init)[...]
            var placed = false
            for s in sets where !placed {
                if var node = doc[s] as? [String: Any], Self.put(&node, path, d.value, d.type, create: false) {
                    doc[s] = node
                    placed = true
                }
            }
            if !placed, let s = sets.first, var node = doc[s] as? [String: Any], Self.put(&node, path, d.value, d.type, create: true) {
                doc[s] = node
            }
        }
        guard let out = try? JSONSerialization.data(withJSONObject: doc, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]) else { return }
        try? FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
        do { try out.write(to: target, options: .atomic) } catch { NSLog("Demonstrate tokens: can't write %@: %@", target.path, error.localizedDescription) }
        reload()
    }

    /// Removes the override file the panel writes: back to the values the app ships with.
    func resetAll() {
        if let target = overrideTarget { try? FileManager.default.removeItem(at: target) }
        reload()
    }

    /// Sets the token at `path` under `node`; false if it isn't there and `create` is off.
    private static func put(_ node: inout [String: Any], _ path: ArraySlice<String>, _ value: String, _ type: String, create: Bool) -> Bool {
        guard let key = path.first else { return false }
        if path.count == 1 {
            if var leaf = node[key] as? [String: Any], leaf["$value"] != nil {
                leaf["$value"] = value
                node[key] = leaf
                return true
            }
            guard create else { return false }
            node[key] = ["$value": value, "$type": type]
            return true
        }
        var child = node[key] as? [String: Any] ?? [:]
        if node[key] == nil && !create { return false }
        guard put(&child, path.dropFirst(), value, type, create: create) else { return false }
        node[key] = child
        return true
    }

    /// A color as Penpot writes it: "#RRGGBB", or "#RRGGBBAA" when it isn't opaque.
    static func hex(_ color: Color) -> String {
        guard let c = NSColor(color).usingColorSpace(.sRGB) else { return "#000000" }
        func b(_ v: CGFloat) -> Int { Int((min(max(v, 0), 1) * 255).rounded()) }
        let rgb = String(format: "#%02X%02X%02X", b(c.redComponent), b(c.greenComponent), b(c.blueComponent))
        return c.alphaComponent >= 0.999 ? rgb : rgb + String(format: "%02X", b(c.alphaComponent))
    }

    /// Every token of a file, by dotted name, from the active sets in their order (later sets win).
    private static func read(_ data: Data) throws -> [String: Raw] {
        guard let doc = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw NSError(domain: "Tokens", code: 1, userInfo: [NSLocalizedDescriptionKey: "not a JSON object"])
        }
        let meta = doc["$metadata"] as? [String: Any]
        let sets = doc.keys.filter { !$0.hasPrefix("$") }
        var order = (meta?["tokenSetOrder"] as? [String])?.filter(sets.contains) ?? []
        order += sets.filter { !order.contains($0) }.sorted()
        if let active = meta?["activeSets"] as? [String] { order = order.filter(active.contains) }

        var out: [String: Raw] = [:]
        func walk(_ node: [String: Any], _ prefix: String, _ inheritedType: String?) {
            let groupType = node["$type"] as? String ?? inheritedType
            for (key, child) in node where !key.hasPrefix("$") {
                guard let child = child as? [String: Any] else { continue }
                let name = prefix.isEmpty ? key : prefix + "." + key
                if let value = child["$value"] {
                    let type = child["$type"] as? String ?? groupType ?? ""
                    let text = (value as? String) ?? (value as? NSNumber)?.stringValue
                    if let text {
                        out[name] = Raw(type: type, value: text.trimmingCharacters(in: .whitespaces),
                                        description: child["$description"] as? String ?? "")
                    }
                } else {
                    walk(child, name, groupType)
                }
            }
        }
        for set in order { if let node = doc[set] as? [String: Any] { walk(node, "", nil) } }
        return out
    }

    /// The token's value with every reference ("{other.token}") replaced by that token's value, or nil if one leads
    /// nowhere or round in a circle. A value that is one reference becomes the other token's value as it is; inside a
    /// longer value ("{scale.font.11} * 1.5", Penpot's math) each reference goes in between parentheses.
    private static func resolve(_ name: String, in raw: [String: Raw], seen: Set<String> = []) -> String? {
        guard let value = raw[name]?.value, !seen.contains(name) else { return nil }
        guard value.contains("{") else { return value }
        let inside = seen.union([name])
        var out = ""
        var rest = Substring(value)
        while let open = rest.firstIndex(of: "{") {
            guard let close = rest[open...].firstIndex(of: "}"),
                  let inner = resolve(String(rest[rest.index(after: open)..<close]).trimmingCharacters(in: .whitespaces), in: raw, seen: inside)
            else { return nil }
            let whole = open == value.startIndex && rest.index(after: close) == value.endIndex
            out += rest[..<open] + (whole ? inner : "(" + inner + ")")
            rest = rest[rest.index(after: close)...]
        }
        return out + rest
    }

    /// "#RGB", "#RRGGBB", "#RRGGBBAA", "rgb(r, g, b)" or "rgba(r, g, b, a)" (channels 0-255, alpha 0-1).
    static func color(_ text: String) -> Color? {
        let s = text.lowercased()
        if s.hasPrefix("#") {
            var hex = String(s.dropFirst())
            if hex.count == 3 { hex = hex.map { "\($0)\($0)" }.joined() }
            guard hex.count == 6 || hex.count == 8, let v = UInt64(hex, radix: 16) else { return nil }
            let n = hex.count == 8 ? v : v << 8 | 0xFF
            return Color(.sRGB, red: Double(n >> 24 & 0xFF) / 255, green: Double(n >> 16 & 0xFF) / 255,
                         blue: Double(n >> 8 & 0xFF) / 255, opacity: Double(n & 0xFF) / 255)
        }
        if s.hasPrefix("rgb"), let open = s.firstIndex(of: "("), let close = s.lastIndex(of: ")") {
            let parts = s[s.index(after: open)..<close].split(separator: ",").compactMap { Double($0.trimmingCharacters(in: .whitespaces)) }
            guard parts.count == 3 || parts.count == 4 else { return nil }
            return Color(.sRGB, red: parts[0] / 255, green: parts[1] / 255, blue: parts[2] / 255,
                         opacity: parts.count == 4 ? parts[3] : 1)
        }
        return nil
    }

    /// "11", "11px", "0.3", "8%" (as 0.08), or arithmetic on such numbers with + - * / and parentheses, as Penpot
    /// allows in a token's value: "(11) * 1.5", "4px + 2px".
    static func number(_ text: String) -> Double? {
        var s = text.lowercased().trimmingCharacters(in: .whitespaces)
        if s.hasSuffix("%"), let n = Double(s.dropLast().trimmingCharacters(in: .whitespaces)) { return n / 100 }
        if s.hasSuffix("px") { s.removeLast(2) }
        if let n = Double(s.trimmingCharacters(in: .whitespaces)) { return n }
        var sum = Arithmetic(text.lowercased())
        return sum.value()
    }

    /// A small calculator for token values: numbers (an optional "px" after one is ignored), + - * /, parentheses and a
    /// leading minus. Anything else, or a division by zero, gives nil.
    private struct Arithmetic {
        private let chars: [Character]
        private var at = 0

        init(_ text: String) { chars = Array(text.replacingOccurrences(of: "px", with: "").filter { !$0.isWhitespace }) }

        mutating func value() -> Double? {
            guard !chars.isEmpty, let v = sum(), at == chars.count, v.isFinite else { return nil }
            return v
        }

        private mutating func take(_ c: Character) -> Bool {
            guard at < chars.count, chars[at] == c else { return false }
            at += 1
            return true
        }

        private mutating func sum() -> Double? {
            guard var v = product() else { return nil }
            while true {
                if take("+") { guard let r = product() else { return nil }; v += r }
                else if take("-") { guard let r = product() else { return nil }; v -= r }
                else { return v }
            }
        }

        private mutating func product() -> Double? {
            guard var v = factor() else { return nil }
            while true {
                if take("*") { guard let r = factor() else { return nil }; v *= r }
                else if take("/") { guard let r = factor(), r != 0 else { return nil }; v /= r }
                else { return v }
            }
        }

        private mutating func factor() -> Double? {
            if take("-") { return factor().map { -$0 } }
            if take("(") {
                guard let v = sum(), take(")") else { return nil }
                return v
            }
            let start = at
            while at < chars.count, chars[at].isNumber || chars[at] == "." { at += 1 }
            return at > start ? Double(String(chars[start..<at])) : nil
        }
    }
}

/// A small note in the corner of the window while the tokens aren't simply the ones the app ships with: an override
/// file is in use (tuning with design/tokens-pull.sh, or one left behind), or a token file has a problem. Nothing
/// shows otherwise, and never in a test run, so snapshots stay clean (DEMONSTRATE_TOKEN_NOTICE=1 shows it in one, to
/// take its picture).
struct TokenNotice: View {
    private static let hidden = Prefs.testRun && ProcessInfo.processInfo.environment["DEMONSTRATE_TOKEN_NOTICE"] == nil

    var body: some View {
        let tokens = Tokens.shared
        if !Self.hidden, tokens.problem != nil || !tokens.overrides.isEmpty {
            let problem = tokens.problem
            HStack(spacing: Metric.space("tokenNotice.gap", 5)) {
                Image(systemName: problem == nil ? "paintpalette" : "exclamationmark.triangle.fill")
                Text(problem == nil ? "Design override: \(tokens.overrides.joined(separator: ", "))"
                                    : "Design tokens: \(problem!.split(separator: "\n").count) not read")
            }
            .font(.system(size: Metric.font("tokenNotice.text", 10), weight: .medium))
            .foregroundStyle(problem == nil ? Theme.dim : Theme.danger)
            .padding(.horizontal, Metric.space("tokenNotice.padX", 8))
            .padding(.vertical, Metric.space("tokenNotice.padY", 3))
            .background(Theme.panel.opacity(0.9), in: Capsule())
            .overlay(Capsule().strokeBorder(Theme.panelEdge))
            .help(problem ?? "The app is reading design tokens from \(tokens.overrides.joined(separator: " and ")) on top of its own. "
                  + "design/tokens-keep.sh keeps them; deleting the file goes back to what the app ships with.")
            .padding(Metric.space("tokenNotice.inset", 8))
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading)
        }
    }
}

/// Type sizes, spacing, radii, sizes, line widths and timings from the token file. Each call names a role and gives the
/// value the code had, which the app also uses while the token is missing: `.font(.system(size: Metric.font("help", 11)))`.
/// Read them inside `body`, like Theme's colors, so a change redraws the views that use them.
///
/// `design/tokens-scan.py` finds these calls and keeps the token file in step: a role used in more than one place
/// takes the same fallback everywhere. Type sizes, spacing and radii point at a primitive of the same value
/// (`font.help` is `{scale.font.11}`), so a scale can be tightened in Penpot later by re-pointing roles.
enum Metric {
    /// A type size in points: token `font.<role>` (Penpot type fontSizes).
    static func font(_ role: String, _ fallback: CGFloat) -> CGFloat { n("font." + role, fallback) }
    /// Padding and the gaps of stacks: `space.<role>` (spacing).
    static func space(_ role: String, _ fallback: CGFloat) -> CGFloat { n("space." + role, fallback) }
    /// A corner radius: `radius.<role>` (borderRadius).
    static func radius(_ role: String, _ fallback: CGFloat) -> CGFloat { n("radius." + role, fallback) }
    /// A width, height or offset: `size.<role>` (sizing).
    static func size(_ role: String, _ fallback: CGFloat) -> CGFloat { n("size." + role, fallback) }
    /// A line or border width: `border.<role>` (borderWidth).
    static func border(_ role: String, _ fallback: CGFloat) -> CGFloat { n("border." + role, fallback) }
    /// A duration or spring parameter in seconds or as a fraction: `motion.<role>` (number).
    static func time(_ role: String, _ fallback: Double) -> Double { Tokens.shared.number("motion." + role, fallback) }

    private static func n(_ name: String, _ fallback: CGFloat) -> CGFloat {
        CGFloat(Tokens.shared.number(name, Double(fallback)))
    }
}
