import AppKit
import SwiftUI
import UniformTypeIdentifiers

/// The lobby's deck menus, in one place so the picker and the test dump agree: your imported decks, the project's
/// test decks, the bundled precons.
enum DeckGroups {
    static func all(_ engine: Engine) -> [(title: String, decks: [(label: String, tag: String)])] {
        var out: [(String, [(String, String)])] = []
        if !engine.myDecks.isEmpty { out.append(("My decks", engine.myDecks.map { ($0.label, $0.path) })) }
        if !engine.ourDecks.isEmpty { out.append(("Test decks", engine.ourDecks.map { ($0.label, $0.path) })) }
        out.append(("Precons", engine.decks.map { ($0, $0) }))
        return out
    }
}

// MARK: - import

/// Paste or open a decklist; the engine reads and checks it as you type, and saves it to My decks.
struct ImportSheet: View {
    @EnvironmentObject var engine: Engine
    @Environment(\.dismiss) private var dismiss
    /// Re-importing a saved deck: its name, kept unless you change it.
    var replacing: String?
    var initialText = ""
    var onSaved: (DeckSaved) -> Void

    @State private var text = ""
    @State private var name = ""
    @State private var nameEdited = false
    /// Picked here when the list does not say which card leads the deck.
    @State private var commander = ""
    @State private var partner = ""
    @State private var pending: DispatchWorkItem?
    @State private var saving = false
    @State private var failure: String?
    @State private var dropTargeted = false

    private var check: DeckCheck? { engine.deckCheck }
    private var fresh: Bool { pending == nil && check?.id == engine.checkSerial && engine.checkSerial > 0 }
    private var errors: [DeckCheckItem] { check?.errors ?? [] }
    private var canSave: Bool { fresh && errors.isEmpty && check?.message == nil && !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !saving }
    private var picks: [String] {
        check?.commanderFromList == true ? [] : [commander, partner].filter { !$0.isEmpty }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("import.sections", 12)) {
            VStack(alignment: .leading, spacing: Metric.space("import.header", 3)) {
                Text(replacing.map { "Re-import “\($0)”" } ?? "Import a deck").font(.system(size: Metric.font("import.title", 18), weight: .semibold)).foregroundStyle(Theme.ink)
                Text("Paste a list from Moxfield, Archidekt, MTGO, Arena or plain text, or open a file. The checks update as you type.")
                    .font(.system(size: Metric.font("import.subtitle", 12))).foregroundStyle(Theme.dim)
            }
            ZStack(alignment: .topLeading) {
                TextEditor(text: $text)
                    .font(.system(size: Metric.font("import.list", 12), design: .monospaced))
                    .scrollContentBackground(.hidden)
                    .padding(Metric.space("import.editor", 6))
                    .accessibilityIdentifier("importText")
                if text.isEmpty {
                    Text("1 Sol Ring\n1x Command Tower (CMR) 350\n…").font(.system(size: Metric.font("import.list", 12), design: .monospaced))
                        .foregroundStyle(Theme.dim.opacity(0.6)).padding(.horizontal, Metric.space("import.placeholderX", 11)).padding(.vertical, Metric.space("import.placeholderY", 6)).allowsHitTesting(false)
                }
            }
            .frame(height: Metric.size("import.editorHeight", 190))
            .background(RoundedRectangle(cornerRadius: Metric.radius("import.editor", 6)).fill(Theme.table))
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("import.editor", 6)).strokeBorder(dropTargeted ? Theme.chosen : Theme.panelEdge, lineWidth: dropTargeted ? Metric.border("import.drop", 2) : Metric.border("panelEdge", 1)))
            .onDrop(of: [.fileURL], isTargeted: $dropTargeted) { providers in
                guard let p = providers.first else { return false }
                _ = p.loadObject(ofClass: URL.self) { url, _ in
                    if let url { DispatchQueue.main.async { load(url) } }
                }
                return true
            }
            HStack(spacing: Metric.space("import.buttons", 10)) {
                Button("Open File…", action: openFile)
                Button("Paste") { text = NSPasteboard.general.string(forType: .string) ?? text }
                Spacer()
                if !fresh && !text.isEmpty { ProgressView().controlSize(.small) }
                if let c = check, fresh {
                    Text(summary(c)).font(.system(size: Metric.font("import.summary", 12))).foregroundStyle(errors.isEmpty ? Theme.dim : Theme.danger)
                }
            }
            Grid(alignment: .leading, horizontalSpacing: Metric.space("import.gridColumns", 12), verticalSpacing: Metric.space("import.gridRows", 8)) {
                GridRow {
                    Text("Name").foregroundStyle(Theme.dim).gridColumnAlignment(.trailing)
                    TextField("Deck name", text: Binding(get: { name }, set: { name = $0; nameEdited = true; schedule() }))
                        .textFieldStyle(.roundedBorder)
                }
                GridRow {
                    Text("Commander").foregroundStyle(Theme.dim)
                    commanderRow
                }
            }
            .font(.system(size: Metric.font("import.form", 13)))
            if let c = check, fresh, let path = c.exists {
                replaceBanner(c, path: path)
            }
            ScrollView {
                if let c = check, fresh {
                    DeckCheckView(check: c, onSuggestion: replace)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            .frame(maxHeight: .infinity)
            HStack {
                if let failure { Text(failure).font(.system(size: Metric.font("import.failure", 12))).foregroundStyle(Theme.danger) }
                Spacer()
                Button("Cancel") { dismiss() }.keyboardShortcut(.cancelAction)
                Button(check?.exists != nil && fresh ? "Replace" : "Save") { save() }
                    .keyboardShortcut(.defaultAction)
                    .disabled(!canSave)
            }
        }
        .padding(Metric.space("import.padding", 22))
        .frame(width: Metric.size("import.width", 760), height: Metric.size("import.height", 760))
        .background(Theme.panel)
        .onAppear {
            if let replacing { name = replacing; nameEdited = true }
            if !initialText.isEmpty { text = initialText }
            if !text.isEmpty { schedule() }
        }
        .onChange(of: text) { _, _ in schedule() }
        .onChange(of: engine.deckCheck?.id) { _, _ in adopt() }
        .onChange(of: engine.deckSaved) { _, saved in
            guard saving, let saved else { return }
            saving = false
            if saved.ok { onSaved(saved); dismiss() } else { failure = saved.message }
        }
    }

    @ViewBuilder private var commanderRow: some View {
        if let c = check, fresh, c.commanderFromList == true {
            Text((c.commanders ?? []).joined(separator: " & ") + "  ·  from the list")
                .foregroundStyle(Theme.ink).lineLimit(1)
        } else if let candidates = check?.candidates, !candidates.isEmpty {
            HStack(spacing: Metric.space("import.pickers", 10)) {
                Picker("Commander", selection: Binding(get: { commander }, set: { commander = $0; partner = ""; schedule() })) {
                    Text("Choose…").tag("")
                    ForEach(candidates.keys.sorted(), id: \.self) { Text($0).tag($0) }
                }
                .labelsHidden().frame(width: Metric.size("import.commanderPicker", 250))
                if let partners = candidates[commander], !partners.isEmpty {
                    Picker("With", selection: Binding(get: { partner }, set: { partner = $0; schedule() })) {
                        Text("No second commander").tag("")
                        ForEach(partners, id: \.self) { Text($0).tag($0) }
                    }
                    .frame(width: Metric.size("import.partnerPicker", 300))
                }
            }
        } else if check != nil, !text.isEmpty {
            Text("No card in the list can be a commander.").foregroundStyle(Theme.dim)
        } else {
            Text("From the list, or chosen here").foregroundStyle(Theme.dim)
        }
    }

    private func replaceBanner(_ c: DeckCheck, path: String) -> some View {
        let ch = c.changes
        let same = ch.map { $0.added.isEmpty && $0.removed.isEmpty && $0.commander == nil } ?? false
        return VStack(alignment: .leading, spacing: Metric.space("import.bannerRows", 4)) {
            Label(same ? "“\(c.name ?? "")” is saved with exactly this list." : "A deck called “\(c.name ?? "")” is saved. Saving replaces it:",
                  systemImage: "arrow.triangle.2.circlepath")
                .font(.system(size: Metric.font("import.bannerTitle", 12), weight: .medium)).foregroundStyle(Theme.selectable)
            if let ch, !same {
                if let cmd = ch.commander { Text("Commander: \(cmd)").font(.system(size: Metric.font("import.bannerLines", 12))) }
                if !ch.added.isEmpty { Text("+ " + ch.added.joined(separator: ", ")).font(.system(size: Metric.font("import.bannerLines", 12))).foregroundStyle(Theme.actionable) }
                if !ch.removed.isEmpty { Text("− " + ch.removed.joined(separator: ", ")).font(.system(size: Metric.font("import.bannerLines", 12))).foregroundStyle(Theme.danger) }
            }
        }
        .textSelection(.enabled)
        .padding(Metric.space("import.bannerPadding", 10))
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(RoundedRectangle(cornerRadius: Metric.radius("import.banner", 6)).fill(Theme.selectable.opacity(0.08)))
    }

    private func summary(_ c: DeckCheck) -> String {
        if c.message != nil { return "Could not check the list" }
        let n = c.cards ?? 0
        let e = errors.count, w = c.warnings?.count ?? 0
        var parts = ["\(n) cards"]
        if e > 0 { parts.append(e == 1 ? "1 error" : "\(e) errors") }
        if w > 0 { parts.append(w == 1 ? "1 warning" : "\(w) warnings") }
        if e == 0 { parts.append("ready to save") }
        return parts.joined(separator: " · ")
    }

    /// The engine checks the text a moment after you stop typing.
    private func schedule() {
        pending?.cancel()
        failure = nil
        let item = DispatchWorkItem {
            pending = nil
            engine.checkImport(text: text, name: nameEdited ? name : "", commanders: picks)
        }
        pending = item
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.35, execute: item)
    }

    /// A new check: take its name while you have not typed one, drop a commander pick it no longer offers.
    private func adopt() {
        guard let c = check, fresh else { return }
        if !nameEdited, let n = c.suggestedName { name = n }
        if c.commanderFromList != true, !commander.isEmpty, c.candidates?[commander] == nil {
            commander = ""; partner = ""; schedule()
        }
        if engine.pilotSave, canSave { save() }
    }

    private func save() {
        guard canSave else { return }
        saving = true
        failure = nil
        engine.saveImport(text: text, name: nameEdited ? name : (check?.name ?? ""), commanders: picks, replace: check?.exists != nil)
    }

    /// "Did you mean …?": put that name in place of the one Forge did not know.
    private func replace(_ written: String, with name: String) {
        if let r = text.range(of: written) { text.replaceSubrange(r, with: name) }
    }

    private func openFile() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.allowedContentTypes = [.plainText, .text, .commaSeparatedText] + ["dck", "dec", "txt", "mwdeck"].compactMap { UTType(filenameExtension: $0) }
        panel.allowsOtherFileTypes = true
        panel.message = "A decklist: Moxfield, Archidekt, MTGO (.txt, .dek), Arena, or a Forge .dck"
        if panel.runModal() == .OK, let url = panel.url { load(url) }
    }

    private func load(_ url: URL) {
        guard let data = try? Data(contentsOf: url) else { failure = "Could not read \(url.lastPathComponent)"; return }
        text = String(data: data, encoding: .utf8) ?? String(data: data, encoding: .isoLatin1) ?? ""
        if !nameEdited || name.isEmpty {
            name = url.deletingPathExtension().lastPathComponent
            nameEdited = true
        }
        schedule()
    }
}

// MARK: - the checks

/// Errors, warnings and information about a deck, each with the cards it names; then the deck's tags and its list.
struct DeckCheckView: View {
    let check: DeckCheck
    /// Offered for names Forge does not know: (name as written, a close name Forge knows).
    var onSuggestion: ((String, String) -> Void)?
    /// The list starts open (a saved deck's view) or folded (the import sheet, where the checks come first).
    @State var showList = false

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("deckCheck.rows", 10)) {
            if let m = check.message { Text(m).foregroundStyle(Theme.danger) }
            if check.message == nil, (check.errors ?? []).isEmpty, (check.warnings ?? []).isEmpty {
                row(DeckCheckItem(kind: "ok", text: "Nothing to warn about: \(check.cards ?? 0) cards with the commander, singleton, "
                                  + "in its color identity, nothing banned, no Game Changers.", cards: []),
                    icon: "checkmark.circle.fill", color: Theme.actionable)
            }
            ForEach(check.errors ?? [], id: \.self) { row($0, icon: "xmark.octagon.fill", color: Theme.danger) }
            ForEach(check.warnings ?? [], id: \.self) { row($0, icon: "exclamationmark.triangle.fill", color: .orange) }
            ForEach(check.info ?? [], id: \.self) { row($0, icon: "info.circle", color: Theme.dim) }
            if let tags = check.tags, !tags.isEmpty {
                row(DeckCheckItem(kind: "tags", text: "Card tags (as the lobby shows them):",
                                  cards: tags.keys.sorted().map { "\($0): \(tags[$0]!.joined(separator: ", "))" }),
                    icon: "tag", color: Theme.dim, lines: true)
            }
            if let list = check.list {
                DisclosureGroup("The list", isExpanded: $showList) {
                    VStack(alignment: .leading, spacing: Metric.space("deckCheck.listSections", 6)) {
                        section("Commander", list.commanders)
                        section("Companion", list.companion)
                        section("Deck", list.main)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.top, Metric.space("deckCheck.listTop", 4))
                }
                .font(.system(size: Metric.font("deckCheck.text", 12)))
                .foregroundStyle(Theme.ink)
            }
        }
        .font(.system(size: Metric.font("deckCheck.text", 12)))
        .textSelection(.enabled)
    }

    @ViewBuilder private func section(_ title: String, _ cards: [String]) -> some View {
        if !cards.isEmpty {
            Text(title.uppercased()).font(.system(size: Metric.font("deckCheck.sectionTitle", 10), weight: .semibold)).foregroundStyle(Theme.dim)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: Metric.size("deckCheck.listColumn", 210)), alignment: .leading)], alignment: .leading, spacing: Metric.space("deckCheck.listRows", 2)) {
                ForEach(cards, id: \.self) { Text($0).font(.system(size: Metric.font("deckCheck.listCard", 11))).lineLimit(1) }
            }
        }
    }

    private func row(_ item: DeckCheckItem, icon: String, color: Color, lines: Bool = false) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: Metric.space("deckCheck.iconGap", 8)) {
            Image(systemName: icon).foregroundStyle(color).frame(width: Metric.size("deckCheck.icon", 14))
            VStack(alignment: .leading, spacing: Metric.space("deckCheck.lines", 3)) {
                Text(item.text).foregroundStyle(Theme.ink).fixedSize(horizontal: false, vertical: true)
                if let suggestions = item.suggestions {
                    ForEach(item.cards, id: \.self) { card in
                        HStack(spacing: Metric.space("deckCheck.suggestions", 6)) {
                            Text(card).foregroundStyle(color)
                            let close = suggestions[card] ?? []
                            if close.isEmpty {
                                Text("— nothing close").foregroundStyle(Theme.dim)
                            } else {
                                Text("— did you mean").foregroundStyle(Theme.dim)
                                ForEach(close, id: \.self) { s in
                                    if let onSuggestion {
                                        Button(s) { onSuggestion(written(card), s) }.buttonStyle(.link)
                                    } else {
                                        Text(s)
                                    }
                                }
                            }
                        }
                    }
                } else if lines {
                    ForEach(item.cards, id: \.self) { Text($0).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true) }
                } else if !item.cards.isEmpty {
                    Text(item.cards.joined(separator: " · ")).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }

    /// "2 Lightnig Bolt" -> "Lightnig Bolt"
    private func written(_ card: String) -> String {
        let parts = card.split(separator: " ", maxSplits: 1)
        return parts.count == 2 && Int(parts[0]) != nil ? String(parts[1]) : card
    }
}

// MARK: - my decks

/// The imported decks: each one's list and checks, and rename, re-import, show in Finder, delete.
struct MyDecksSheet: View {
    @EnvironmentObject var engine: Engine
    @Environment(\.dismiss) private var dismiss
    var onImport: (String?) -> Void

    @State private var selected: String?
    @State private var renaming = false
    @State private var newName = ""
    @State private var confirmDelete = false
    @State private var failure: String?
    @State private var awaitingRename = false

    private var deck: OurDeck? { engine.myDecks.first { $0.path == selected } }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 0) {
                List(selection: $selected) {
                    ForEach(engine.myDecks) { d in
                        VStack(alignment: .leading, spacing: Metric.space("myDecks.listLines", 2)) {
                            Text(d.name).foregroundStyle(Theme.ink)
                            Text(d.commanders.joined(separator: " & ") + (d.cards != 100 ? " · \(d.cards) cards" : ""))
                                .font(.system(size: Metric.font("myDecks.listDetail", 11))).foregroundStyle(Theme.dim).lineLimit(1)
                        }
                        .tag(d.path)
                    }
                }
                .frame(width: Metric.size("myDecks.listWidth", 270))
                Divider()
                detail.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
            Divider()
            HStack {
                Text(engine.myDecksDir).font(.system(size: Metric.font("myDecks.folder", 11))).foregroundStyle(Theme.dim).lineLimit(1).truncationMode(.middle)
                    .textSelection(.enabled)
                Spacer()
                if let failure { Text(failure).font(.system(size: Metric.font("myDecks.failure", 12))).foregroundStyle(Theme.danger) }
                Button("Import Deck…") { onImport(nil) }
                Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
            }
            .padding(Metric.space("myDecks.footer", 12))
        }
        .frame(width: Metric.size("myDecks.width", 900), height: Metric.size("myDecks.height", 640))
        .background(Theme.panel)
        .onAppear {
            if selected == nil { selected = engine.myDecks.first?.path }
            if let s = selected { engine.viewDeck(path: s) }
        }
        .onChange(of: selected) { _, path in
            failure = nil
            if let path { engine.viewDeck(path: path) }
        }
        .onChange(of: engine.deckSaved) { _, saved in
            guard awaitingRename, let saved else { return }
            awaitingRename = false
            if saved.ok { selected = saved.path; if let p = saved.path { engine.viewDeck(path: p) } } else { failure = saved.message }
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
                    selected = engine.myDecks.first { $0.path != d.path }?.path
                }
            }
        } message: {
            Text("You can put it back from the Trash.")
        }
    }

    @ViewBuilder private var detail: some View {
        if let d = deck {
            VStack(alignment: .leading, spacing: Metric.space("myDecks.sections", 12)) {
                VStack(alignment: .leading, spacing: Metric.space("myDecks.header", 3)) {
                    Text(d.name).font(.system(size: Metric.font("myDecks.title", 18), weight: .semibold)).foregroundStyle(Theme.ink)
                    Text(d.commanders.joined(separator: " & ") + " · \(d.cards) cards").font(.system(size: Metric.font("myDecks.subtitle", 12))).foregroundStyle(Theme.dim)
                }
                HStack(spacing: Metric.space("myDecks.buttons", 8)) {
                    Button("Rename…") { newName = d.name; renaming = true }
                    Button("Re-import…") { onImport(d.name) }
                    Button("Show in Finder") { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: d.path)]) }
                    Spacer()
                    Button("Delete…", role: .destructive) { confirmDelete = true }
                }
                Divider()
                ScrollView {
                    if let v = engine.deckView, v.path == d.path {
                        DeckCheckView(check: v, showList: true).frame(maxWidth: .infinity, alignment: .leading).id(v.path)
                    } else {
                        ProgressView().frame(maxWidth: .infinity).padding(Metric.space("myDecks.loading", 30))
                    }
                }
            }
            .padding(Metric.space("myDecks.padding", 18))
        } else {
            VStack(spacing: Metric.space("myDecks.empty", 10)) {
                Text(engine.myDecks.isEmpty ? "No imported decks yet." : "Choose a deck.").foregroundStyle(Theme.dim)
                if engine.myDecks.isEmpty { Button("Import Deck…") { onImport(nil) } }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}
