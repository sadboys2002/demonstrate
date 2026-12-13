import AppKit
import SwiftUI

/// The tuning panel (docs/design-tool-plan.md, Phase 5): a window that lists every design token with a control to
/// change it, for the things that only make sense live: springs, timings, the feel of a size while playing. Open it
/// from the Design menu (Option-Command-T), or start the app with DEMONSTRATE_TUNE=1.
///
/// A change is written at once to the override file the app already watches (Tokens.overrideTarget: Application
/// Support's tokens.json, or DEMONSTRATE_TOKENS), as a whole token document, so `design/tokens-keep.sh` keeps it
/// the same way it keeps a pull from Penpot. Penpot stays the place for boards and lasting decisions: after a keep,
/// `design/tokens-push.sh` sends the values there. Don't run `design/tokens-pull.sh --watch` at the same time: it
/// writes the same file.
///
/// The panel's own sizes are plain numbers, not tokens, so tuning never moves the tool under the pointer.
struct TuningPanel: View {
    /// DEMONSTRATE_TUNE=<text> opens the panel already searching for it ("lobby", "motion.emote"); "1" just opens it.
    @State private var search: String = {
        let v = ProcessInfo.processInfo.environment["DEMONSTRATE_TUNE"] ?? ""
        return v == "1" ? "" : v
    }()
    @State private var group = "all"
    @State private var changedOnly = false

    private static let groups: [(id: String, label: String)] = [
        ("all", "All"), ("color", "Colors"), ("font", "Type"), ("space", "Spacing"), ("radius", "Radii"),
        ("size", "Sizes"), ("border", "Lines"), ("motion", "Motion"), ("scale", "Scales"),
    ]

    var body: some View {
        let tokens = Tokens.shared
        let query = search.trimmingCharacters(in: .whitespaces)
        let shown = tokens.entries.filter { e in
            (group == "all" || e.name.hasPrefix(group + "."))
                && (!changedOnly || e.changed)
                && (query.isEmpty || e.name.localizedCaseInsensitiveContains(query) || e.description.localizedCaseInsensitiveContains(query))
        }
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                TextField("Search by name or where it is used", text: $search).textFieldStyle(.roundedBorder)
                Toggle("Changed only", isOn: $changedOnly).toggleStyle(.checkbox)
            }
            Picker("Group", selection: $group) {
                ForEach(Self.groups, id: \.id) { Text($0.label).tag($0.id) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            if tokens.overrideTarget == nil {
                Text("This is a test run, which reads no override file, so changes can't be written. Start the app normally, or with DEMONSTRATE_TOKENS=<file>.")
                    .font(.system(size: 11)).foregroundStyle(Theme.warning).fixedSize(horizontal: false, vertical: true)
            }
            List(shown) { TuningRow(entry: $0) }
                .listStyle(.inset(alternatesRowBackgrounds: true))
                .overlay {
                    if shown.isEmpty { Text(changedOnly ? "Nothing is changed." : "No token matches.").foregroundStyle(Theme.dim) }
                }
            footer(tokens, shown: shown.count)
        }
        .padding(12)
        .frame(minWidth: 620, minHeight: 420)
        .background(Color(nsColor: .windowBackgroundColor))
    }

    private func footer(_ tokens: Tokens, shown: Int) -> some View {
        let changed = tokens.entries.filter(\.changed).count
        return VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 10) {
                Text("\(shown) of \(tokens.entries.count) tokens · \(changed) changed").font(.system(size: 11)).foregroundStyle(Theme.dim)
                Spacer()
                Button("Show File") {
                    if let url = tokens.overrideTarget { NSWorkspace.shared.activateFileViewerSelecting([url]) }
                }
                .disabled(tokens.overrides.isEmpty)
                Button("Reset All") { tokens.resetAll() }
                    .disabled(tokens.overrides.isEmpty)
                    .help("Removes the override file: the app goes back to the values it ships with")
            }
            if let url = tokens.overrideTarget {
                Text("Changes go to \((url.path as NSString).abbreviatingWithTildeInPath). Keep them with design/tokens-keep.sh, then design/tokens-push.sh sends them to Penpot.")
                    .font(.system(size: 10)).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
            if let problem = tokens.problem {
                Text(problem).font(.system(size: 10)).foregroundStyle(.red).lineLimit(3).textSelection(.enabled)
            }
        }
    }
}

/// One token: its name, where it is used, and the control that fits it. A color gets a color well, a role that
/// points at a scale step gets the steps to choose from, any other number a slider; the field beside it takes any
/// value Penpot would ("12", "{scale.font.11}", "{scale.space.4} * 1.5"). The arrow puts back the shipped value.
struct TuningRow: View {
    let entry: Tokens.Entry
    /// What is being typed in the field, until Return.
    @State private var draft: String?

    var body: some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 1) {
                Text(entry.name).font(.system(size: 12, design: .monospaced))
                    .foregroundStyle(entry.changed ? Color.accentColor : Color.primary).lineLimit(1)
                if !entry.description.isEmpty {
                    Text(entry.description).font(.system(size: 10)).foregroundStyle(Theme.dim).lineLimit(1)
                }
            }
            .help(entry.description)
            Spacer(minLength: 8)
            control
            Button {
                if let base = entry.base { Tokens.shared.set([entry.name: base]) }
            } label: {
                Image(systemName: "arrow.uturn.backward")
            }
            .buttonStyle(.borderless)
            .disabled(!entry.changed || entry.base == nil)
            .opacity(entry.changed && entry.base != nil ? 1 : 0.15)
            .help(entry.base.map { "Back to \($0)" } ?? "")
        }
        .padding(.vertical, 1)
    }

    @ViewBuilder private var control: some View {
        if entry.type == "color" {
            ColorPicker("", selection: Binding(get: { Tokens.shared.colors[entry.name] ?? .gray },
                                               set: { Tokens.shared.set([entry.name: Tokens.hex($0)]) }), supportsOpacity: true)
                .labelsHidden()
            field
        } else if let scale = entry.scale {
            let steps = Tokens.shared.steps(of: scale)
            Picker("", selection: Binding(get: { String(entry.value.dropFirst().dropLast()) },
                                          set: { Tokens.shared.set([entry.name: "{\($0)}"]) })) {
                ForEach(steps) { Text($0.value).tag($0.name) }
            }
            .labelsHidden()
            .frame(width: 168)
            field
        } else {
            let now = Tokens.shared.numbers[entry.name] ?? 0
            let range = Self.range(entry, now)
            Slider(value: Binding(get: { min(max(now, range.lowerBound), range.upperBound) },
                                  set: { Tokens.shared.set([entry.name: Self.text($0, step: Self.step(entry, range))]) }), in: range)
                .frame(width: 168)
            field
        }
    }

    private var field: some View {
        TextField("", text: Binding(get: { draft ?? entry.value }, set: { draft = $0 }))
            .textFieldStyle(.roundedBorder)
            .font(.system(size: 11, design: .monospaced))
            .frame(width: 118)
            .onSubmit {
                let text = (draft ?? entry.value).trimmingCharacters(in: .whitespaces)
                draft = nil
                if !text.isEmpty, text != entry.value { Tokens.shared.set([entry.name: text]) }
            }
    }

    /// The slider's ends, from the shipped value so they hold still while it moves: nought to three times as much.
    static func range(_ e: Tokens.Entry, _ now: Double) -> ClosedRange<Double> {
        let base = e.base.flatMap(Tokens.number) ?? now
        let top = e.name.hasPrefix("motion.") ? max(base * 3, 1) : max(base * 3, 12)
        return min(0, base * 3)...max(top, now)
    }

    static func step(_ e: Tokens.Entry, _ range: ClosedRange<Double>) -> Double {
        if e.name.hasPrefix("motion.") { return 0.01 }
        return range.upperBound <= 60 ? 0.5 : 1
    }

    /// 11.0 -> "11", 0.35000001 -> "0.35": how Penpot stores a number.
    static func text(_ value: Double, step: Double) -> String {
        let v = (value / step).rounded() * step
        return v == v.rounded() ? String(Int(v)) : String(format: "%.2f", v).replacingOccurrences(of: "0+$", with: "", options: .regularExpression)
    }
}

/// The Design menu's item: commands can't open a window themselves, a view can.
struct TuningMenuButton: View {
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        Button("Tuning Panel") { openWindow(id: "tuning") }
            .keyboardShortcut("t", modifiers: [.command, .option])
    }
}
