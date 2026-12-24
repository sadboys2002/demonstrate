import SwiftUI

/// A blocking question from the engine, drawn over the board so the table stays visible behind it.
struct AskOverlay: View {
    @EnvironmentObject var engine: Engine
    @ObservedObject private var held = HeldKeys.shared
    /// The eye in the dialog's corner is being pressed.
    @State private var pressed = false
    let ask: Ask

    /// The dialog steps aside so the table under it can be looked at: Option held, or the eye pressed.
    private var peeking: Bool { held.option || pressed }

    var body: some View {
        ZStack {
            Theme.shade(.medium).ignoresSafeArea().opacity(peeking ? 0 : 1)
            VStack(alignment: .leading, spacing: Metric.space("dialog.stack", 12)) {
                HStack(alignment: .top) {
                    if let title = ask.title, !title.isEmpty {
                        Text(Card.plain(title)).font(.system(size: Metric.font("dialog.title", 15), weight: .semibold)).foregroundStyle(Theme.ink)
                    }
                    Spacer(minLength: 0)
                    Label("Hold ⌥", systemImage: "eye")
                        .font(.system(size: Metric.font("help", 11), weight: .medium)).foregroundStyle(Theme.dim)
                        .padding(.horizontal, Metric.space("dialog.peekX", 6)).padding(.vertical, Metric.space("dialog.peekY", 2))
                        .background(Capsule().fill(Theme.wash(.faint)))
                        .contentShape(Capsule())
                        .onLongPressGesture(minimumDuration: 60, perform: {}, onPressingChanged: { pressed = $0 })
                        .help("Hold Option, or press here, to see the table under this question")
                        .accessibilityLabel("Show the table under this question")
                }
                if let card = ask.card {
                    CardTile(card: card, large: true, interactive: false)
                }
                content
            }
            .padding(Metric.space("dialog.padding", 18))
            .frame(width: Metric.size("dialog.width", 520))
            .background(RoundedRectangle(cornerRadius: Metric.radius("dialog.corner", 14)).fill(Theme.panel))
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("dialog.corner", 14)).strokeBorder(Theme.panelEdge))
            .shadow(radius: Metric.size("dialog.shadow", 30))
            .opacity(peeking ? Metric.size("dialog.peekOpacity", 0.12) : 1)
        }
        .animation(.easeOut(duration: Metric.time("dialog.peek", 0.12)), value: peeking)
        // with Option held the pointer reaches the table, so a card there can be read (CardPreview)
        .allowsHitTesting(!held.option)
        .id(ask.id)
    }

    @ViewBuilder private var content: some View {
        switch ask.kind {
        case "confirm": ConfirmAsk(ask: ask)
        case "choose": ChooseAsk(ask: ask)
        case "order", "arrange": OrderAsk(ask: ask)
        case "distribute": DistributeAsk(ask: ask)
        case "input": InputAsk(ask: ask)
        default:
            Button("OK") { engine.answer(ask, value: nil) }.keyboardShortcut(.defaultAction).buttonStyle(.primary)
        }
    }
}

/// Tall enough for the rows, up to a scrolling maximum.
private func listHeight(_ items: [AskItem]) -> CGFloat {
    let rows = items.reduce(CGFloat(0)) { $0 + ($1.card != nil ? 78 : $1.enabled == false && $1.why != nil ? 58 : 34) + Metric.space("dialog.listRows", 4) }
    return min(Metric.size("dialog.listMax", 380), max(Metric.size("dialog.listMin", 40), rows))
}

private struct ItemRow: View {
    let item: AskItem
    var body: some View {
        HStack(spacing: Metric.space("dialog.itemInline", 8)) {
            if let card = item.card {
                CardTile(card: card, interactive: false)
            }
            if let cost = item.loyalty {
                // the cost apart from the words: plus and minus are told apart at a glance, also by colour
                Text(cost)
                    .font(.system(size: Metric.font("dialog.loyalty", 13), weight: .heavy, design: .rounded))
                    .foregroundStyle(.white)
                    .frame(width: Metric.size("dialog.loyaltyWidth", 34), height: Metric.size("dialog.loyaltyHeight", 22))
                    .background(LoyaltyShape().fill(off ? Theme.dim.opacity(0.5) : cost.hasPrefix("+") ? Theme.actionable.opacity(0.75)
                                                    : cost.hasPrefix("−") ? Theme.danger.opacity(0.8) : Theme.dim))
            }
            VStack(alignment: .leading, spacing: Metric.space("dialog.itemLines", 2)) {
                Text(item.loyalty == nil ? Card.plain(item.label) : Self.withoutCost(Card.plain(item.label)))
                    .font(.system(size: Metric.font("dialog.item", 13)))
                    .foregroundStyle(off ? Theme.dim.opacity(0.7) : Theme.ink)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if off, let why = item.why {
                    Label(why, systemImage: "nosign")
                        .font(.system(size: Metric.font("dialog.why", 11), weight: .semibold))
                        .foregroundStyle(Theme.selectable)
                }
            }
        }
        .help(off ? item.why ?? "Not available now" : "")
    }

    private var off: Bool { item.enabled == false }

    /// "+1: Draw a card." without the "+1: " the badge already shows.
    private static func withoutCost(_ label: String) -> String {
        guard let colon = label.firstIndex(of: ":"), label.distance(from: label.startIndex, to: colon) <= 4 else { return label }
        return label[label.index(after: colon)...].trimmingCharacters(in: .whitespaces)
    }
}

struct ConfirmAsk: View {
    @EnvironmentObject var engine: Engine
    let ask: Ask

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("dialog.confirm", 14)) {
            Text(Card.plain(ask.message ?? ""))
                .font(.system(size: Metric.font("dialog.message", 13))).foregroundStyle(Theme.ink)
                .fixedSize(horizontal: false, vertical: true)
            HStack {
                Spacer()
                ForEach(Array((ask.options ?? ["OK"]).enumerated()), id: \.offset) { i, label in
                    if i == (ask.default ?? 0) {
                        Button(label) { engine.answer(ask, value: i) }.keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    } else {
                        Button(label) { engine.answer(ask, value: i) }
                    }
                }
            }
            .controlSize(.large)
        }
    }
}

struct ChooseAsk: View {
    @EnvironmentObject var engine: Engine
    let ask: Ask
    @State private var picked: [Int] = []

    private var items: [AskItem] { ask.items ?? [] }
    private var informational: Bool { (ask.min ?? 0) < 0 }
    private var minCount: Int { max(0, ask.min ?? 0) }
    private var maxCount: Int { (ask.max ?? -1) < 0 ? items.count : ask.max! }
    private var single: Bool { maxCount == 1 }
    @State private var filter = ""

    /// Long enough to want a filter: a library, a graveyard.
    private var long: Bool { items.count > Self.longFrom }
    static let longFrom = 10

    /// The items shown, by their place in the question (the answer is given in those). A long list of cards to pick
    /// from is sorted by kind, then cost, then name, and narrowed by the filter; anything else is as the engine sent it.
    private var shown: [Int] { Self.shown(items, filter: filter, sorted: long && !informational) }

    static func shown(_ items: [AskItem], filter: String, sorted: Bool) -> [Int] {
        var order = Array(items.indices)
        if sorted, items.allSatisfy({ $0.card != nil }) {
            let kinds = ["Creature", "Planeswalker", "Battle", "Instant", "Sorcery", "Artifact", "Enchantment", "Land"]
            func key(_ i: Int) -> (Int, Int, String) {
                let c = items[i].card!
                let kind = kinds.firstIndex { c.type.contains($0) } ?? kinds.count
                let cost = c.costSymbols.reduce(0) { $0 + (Int($1) ?? ($1 == "X" ? 0 : 1)) }
                return (kind, cost, c.name)
            }
            order.sort { key($0) < key($1) }
        }
        let want = filter.trimmingCharacters(in: .whitespaces).lowercased()
        guard !want.isEmpty else { return order }
        return order.filter { i in
            let item = items[i]
            return item.label.lowercased().contains(want) || (item.card.map { "\($0.name) \($0.type) \($0.text)".lowercased().contains(want) } ?? false)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("dialog.sections", 10)) {
            if !informational && !single {
                Text(minCount == maxCount ? "Choose \(minCount)" : "Choose \(minCount) to \(maxCount)")
                    .font(.system(size: Metric.font("help", 11))).foregroundStyle(Theme.dim)
            }
            if long {
                // a library or a graveyard to pick from: type a part of a name, a type or a rule to narrow it
                HStack(spacing: Metric.space("dialog.filter", 8)) {
                    TextField("Filter by name, type or text", text: $filter).textFieldStyle(DemoFieldStyle())
                    Text(shown.count == items.count ? "\(items.count)" : "\(shown.count) of \(items.count)")
                        .font(.system(size: Metric.font("help", 11)).monospacedDigit()).foregroundStyle(Theme.dim)
                }
            }
            ScrollView {
                VStack(spacing: Metric.space("dialog.listRows", 4)) {
                    ForEach(Array(shown.enumerated()), id: \.element) { place, i in
                        let item = items[i]
                        let on = picked.contains(i)
                        HStack(spacing: Metric.space("dialog.itemInline", 8)) {
                            if place < 9, !informational, item.enabled != false {
                                // the row's number key picks it
                                KeyCap("\(place + 1)")
                                    .background {
                                        Button("") { toggle(i, item) }
                                            .keyboardShortcut(KeyEquivalent(Character("\(place + 1)")), modifiers: [])
                                            .buttonStyle(.plain).opacity(0).accessibilityHidden(true)
                                    }
                            }
                            ItemRow(item: item)
                        }
                            .padding(Metric.space("dialog.row", 6))
                            .background(RoundedRectangle(cornerRadius: Metric.radius("dialog.row", 6)).fill(on ? Theme.chosen.opacity(0.28) : Theme.wash(.faint)))
                            .overlay(RoundedRectangle(cornerRadius: Metric.radius("dialog.row", 6)).strokeBorder(on ? Theme.chosen : .clear, lineWidth: Metric.border("dialog.chosen", 1.5)))
                            .contentShape(Rectangle())
                            .onTapGesture { toggle(i, item) }
                    }
                }
            }
            .frame(height: listHeight(shown.map { items[$0] }))
            HStack {
                Spacer()
                if informational {
                    Button("OK") { engine.answer(ask, value: [Int]()) }.keyboardShortcut(.defaultAction).buttonStyle(.primary)
                } else {
                    if minCount == 0 {
                        Button(single ? "None" : "Choose none") { engine.answer(ask, value: [Int]()) }.keyboardShortcut(.cancelAction)
                    }
                    Button("Confirm") { engine.answer(ask, value: picked) }
                        .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                        .disabled(picked.isEmpty || picked.count < minCount || picked.count > maxCount)
                }
            }
            .controlSize(.large)
        }
        .onAppear { picked = ask.preselected ?? [] }
    }

    private func toggle(_ i: Int, _ item: AskItem) {
        guard !informational, item.enabled != false else { return }
        if let at = picked.firstIndex(of: i) {
            picked.remove(at: at)
        } else if single {
            picked = [i]
        } else if picked.count < maxCount {
            picked.append(i)
        }
    }
}

/// Put items in an order. For "order" asks some items may also be left out (remainingMin...remainingMax).
/// When nothing can be left out, neighbours that read the same are one row with a count and move together.
struct OrderAsk: View {
    @EnvironmentObject var engine: Engine
    let ask: Ask
    /// Rows from first to last; each is the item indices it stands for.
    @State private var rows: [[Int]] = []
    @State private var excluded: Set<Int> = []
    @State private var remember = false

    private var items: [AskItem] { ask.items ?? [] }
    private var arranging: Bool { ask.kind == "arrange" }
    // how many may be left out of the result; a negative maximum from the engine means "any number"
    private var remainingMin: Int { arranging ? 0 : max(0, ask.remainingMin ?? 0) }
    private var remainingMax: Int {
        if arranging { return 0 }
        let m = ask.remainingMax ?? 0
        return m < 0 ? items.count : m
    }
    private var valid: Bool { excluded.count >= remainingMin && excluded.count <= remainingMax }
    private var order: [Int] { rows.flatMap { $0 } }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("dialog.sections", 10)) {
            Text(remainingMax > 0
                 ? "Tick the ones to choose\(remainingMin > 0 ? " (leave out at least \(remainingMin))" : ""). First is on top."
                 : ask.canRemember == true
                 ? "The first one resolves first. Use the arrows to reorder; if the order makes no difference, just confirm."
                 : "First is on top. Use the arrows to reorder.")
                .font(.system(size: Metric.font("help", 11))).foregroundStyle(Theme.dim)
                .fixedSize(horizontal: false, vertical: true)
            if let top = ask.top, !top.isEmpty {
                Text(top.uppercased()).font(.system(size: Metric.font("dialog.topLabel", 11), weight: .heavy)).foregroundStyle(Theme.dim)
            }
            ScrollView {
                VStack(spacing: Metric.space("dialog.listRows", 4)) {
                    ForEach(Array(rows.enumerated()), id: \.element) { pos, row in
                        let i = row[0]
                        HStack(spacing: Metric.space("dialog.orderInline", 6)) {
                            ItemRow(item: items[i]).opacity(excluded.contains(i) ? 0.4 : 1)
                            if row.count > 1 {
                                Text("×\(row.count)")
                                    .font(.system(size: Metric.font("dialog.count", 11), weight: .heavy)).foregroundStyle(Theme.ink)
                                    .help("\(row.count) of the same, one after another")
                            }
                            if remainingMax > 0 {
                                Toggle("Include", isOn: Binding(
                                    get: { !excluded.contains(i) },
                                    set: { if $0 { excluded.remove(i) } else { excluded.insert(i) } }))
                                    .toggleStyle(DemoToggleStyle(bare: true)).help("Include")
                            }
                            Button { move(pos, -1) } label: { Image(systemName: "chevron.up") }
                                .disabled(pos == 0 || items[i].movable == false)
                            Button { move(pos, 1) } label: { Image(systemName: "chevron.down") }
                                .disabled(pos == rows.count - 1 || items[i].movable == false)
                        }
                        .padding(Metric.space("dialog.row", 6))
                        .background(RoundedRectangle(cornerRadius: Metric.radius("dialog.row", 6)).fill(Theme.wash(.faint)))
                    }
                }
            }
            // an ability's text takes two lines of the row
            .frame(height: min(Metric.size("dialog.listMax", 380), max(listHeight(rows.map { items[$0[0]] }), CGFloat(rows.count) * Metric.size("dialog.orderRow", 50))))
            HStack {
                if ask.canRemember == true {
                    Toggle("Don't ask again for these abilities", isOn: $remember)
                        .font(.system(size: Metric.font("dialog.remember", 12)))
                        .help("For the rest of this game, when exactly these abilities trigger together again, they go in this order without a question.")
                }
                Spacer()
                Button("Confirm") {
                    let chosen = order.filter { !excluded.contains($0) }
                    engine.answer(ask, value: remember ? ["order": chosen, "remember": true] as [String: Any] : chosen)
                }
                    .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    .disabled(!valid)
            }
            .controlSize(.large)
        }
        .onAppear {
            let all = Array(items.indices)
            rows = []
            for i in all {
                // Only a pure ordering groups its rows: where items can be left out, each needs its own tick box.
                // Abilities that read the same are gathered wherever they stand in the engine's list (it goes creature by
                // creature: two Soul Wardens, Suture Priest, two Soul Wardens, ...): they are interchangeable.
                func same(_ row: [Int]) -> Bool {
                    items[row[0]].label == items[i].label && items[row[0]].card?.name == items[i].card?.name && items[row[0]].movable != false
                }
                let at = remainingMax == 0 && items[i].movable != false
                    ? (ask.canRemember == true ? rows.firstIndex(where: same) : rows.indices.last.flatMap { same(rows[$0]) ? $0 : nil })
                    : nil
                if let at { rows[at].append(i) } else { rows.append([i]) }
            }
            // Items the engine listed as "not chosen yet" (the first sourceCount) start unticked, as far as the limits allow
            let source = Array(all.prefix(ask.sourceCount ?? 0))
            excluded = Set(source.suffix(min(source.count, remainingMax)))
            if excluded.count < remainingMin { excluded.formUnion(all.filter { !excluded.contains($0) }.suffix(remainingMin - excluded.count)) }
        }
    }

    private func move(_ pos: Int, _ delta: Int) {
        let to = pos + delta
        guard to >= 0, to < rows.count else { return }
        rows.swapAt(pos, to)
    }
}

struct DistributeAsk: View {
    @EnvironmentObject var engine: Engine
    let ask: Ask
    @State private var amounts: [Int] = []

    private var items: [AskItem] { ask.items ?? [] }
    private var total: Int { ask.total ?? 0 }
    private var assigned: Int { amounts.reduce(0, +) }
    /// Why the current split is not allowed, if it is not.
    private var problem: String? {
        guard amounts.count == items.count else { return nil }
        if ask.atLeastOne == true, amounts.contains(where: { $0 < 1 }) { return "Each needs at least 1." }
        func short(_ i: Int) -> Bool { amounts[i] < (items[i].lethal ?? 0) }
        switch ask.rule {
        case "ordered":
            // a blocker (or the defender) may only take damage once everything before it has lethal damage
            for i in items.indices where amounts[i] > 0 {
                if let j = (0..<i).first(where: short) { return "\(Card.plain(items[j].label)) needs lethal damage (\(items[j].lethal ?? 0)) first." }
            }
        case "defenderLast":
            if let d = items.indices.first(where: { items[$0].defender == true }), amounts[d] > 0,
               let j = items.indices.first(where: { items[$0].defender != true && short($0) }) {
                return "\(Card.plain(items[j].label)) needs lethal damage (\(items[j].lethal ?? 0)) before any goes to \(Card.plain(items[d].label))."
            }
        default:
            break
        }
        return nil
    }

    private var valid: Bool { assigned == total && problem == nil }

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("dialog.sections", 10)) {
            Text(problem ?? "\(total - assigned) left to assign")
                .font(.system(size: Metric.font("dialog.status", 11))).foregroundStyle(problem != nil ? Theme.danger : assigned == total ? Theme.actionable : Theme.selectable)
                .fixedSize(horizontal: false, vertical: true)
            ScrollView {
                VStack(spacing: Metric.space("dialog.listRows", 4)) {
                    ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                        HStack {
                            ItemRow(item: item)
                            if let lethal = item.lethal {
                                Text("lethal \(lethal)").font(.system(size: Metric.font("dialog.lethal", 11))).foregroundStyle(Theme.dim)
                            }
                            if i < amounts.count {
                                StepControl(value: Binding(get: { amounts[i] }, set: { amounts[i] = $0 }),
                                            range: 0...min(item.maxAmount ?? total, amounts[i] + (total - assigned)), label: item.label)
                            }
                        }
                        .padding(Metric.space("dialog.row", 6))
                        .background(RoundedRectangle(cornerRadius: Metric.radius("dialog.row", 6)).fill(Theme.wash(.faint)))
                    }
                }
            }
            .frame(height: listHeight(items))
            HStack {
                Spacer()
                if ask.maySkip == true {
                    Button("Skip") { engine.answer(ask, value: nil) }.keyboardShortcut(.cancelAction)
                }
                Button("Confirm") { engine.answer(ask, value: amounts) }
                    .keyboardShortcut(.defaultAction).buttonStyle(.primary)
                    .disabled(!valid)
            }
            .controlSize(.large)
        }
        .onAppear {
            // sensible starting point: lethal to each in order, the rest to the last
            var left = total
            var start = items.map { item -> Int in
                let want = ask.atLeastOne == true ? 1 : min(left, max(0, item.lethal ?? 0))
                let n = min(left, want)
                left -= n
                return n
            }
            if left > 0, !start.isEmpty { start[start.count - 1] += left }
            amounts = start
        }
    }
}

struct InputAsk: View {
    @EnvironmentObject var engine: Engine
    let ask: Ask
    @State private var text = ""

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("dialog.input", 12)) {
            if let m = ask.message, !m.isEmpty {
                Text(Card.plain(m)).font(.system(size: Metric.font("dialog.message", 13))).foregroundStyle(Theme.ink)
            }
            if let options = ask.options, !options.isEmpty {
                PopUp(label: text) {
                    Picker("Value", selection: $text) {
                        ForEach(options, id: \.self) { Text($0).tag($0) }
                    }
                }
            } else {
                TextField(ask.numeric == true ? "Number" : "Value", text: $text)
                    .textFieldStyle(DemoFieldStyle())
                    .onSubmit { engine.answer(ask, value: text) }
            }
            HStack {
                Spacer()
                Button("Cancel") { engine.answer(ask, value: nil) }.keyboardShortcut(.cancelAction)
                Button("OK") { engine.answer(ask, value: text) }.keyboardShortcut(.defaultAction).buttonStyle(.primary)
            }
            .controlSize(.large)
        }
        .onAppear { text = ask.initial ?? ask.options?.first ?? "" }
    }
}
