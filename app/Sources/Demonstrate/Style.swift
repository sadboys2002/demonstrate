import SwiftUI

// The app's own look for the things every screen shares: the display typeface, the accent color, surfaces with
// depth, buttons, and the controls (pop-up, segmented choice, checkbox, stepper) in place of the stock macOS ones.
//
// Colors by what they mean:
//   accent      the app's own color: the main button of a screen, the chosen segment, a ticked box, links, "you"
//   actionable  (green) a card you can play now
//   selectable  (gold) something a prompt lets you choose
//   chosen      (blue) what you have chosen
//   danger      (red) attacks, losses, deleting
//   warning     (orange) a note that doesn't block

extension Theme {
    /// The fill of the main button and of chosen controls.
    static var accent: Color { token("color.base.accent", 0.45, 0.36, 0.84) }
    /// The accent as text or a glyph on a dark surface.
    static var accentInk: Color { token("color.base.accentInk", 0.71, 0.67, 1.00) }
    /// Text on the accent fill.
    static var onAccent: Color { token("color.base.onAccent", 1.00, 1.00, 1.00) }
    /// The darkest surface: wells that text is typed or listed in.
    static var well: Color { token("color.base.well", 0.05, 0.06, 0.08) }
    /// A warning that doesn't block: deck import notes, chaos on the planar die.
    static var warning: Color { token("color.base.warning", 0.99, 0.60, 0.30) }

    /// White over a surface, in five steps: every lighter fill, edge and highlight is one of these.
    enum Wash: String { case faint, soft, medium, strong, bright }
    static func wash(_ step: Wash) -> Color {
        let alpha: Double = switch step { case .faint: 0.05; case .soft: 0.09; case .medium: 0.15; case .strong: 0.25; case .bright: 0.9 }
        return Tokens.shared.color("color.wash.\(step.rawValue)", Color.white.opacity(alpha))
    }
    /// Black over a surface or a picture, in four steps: shadows, plates under words, scrims.
    enum Shade: String { case soft, medium, strong, heavy }
    static func shade(_ step: Shade) -> Color {
        let alpha: Double = switch step { case .soft: 0.25; case .medium: 0.45; case .strong: 0.6; case .heavy: 0.85 }
        return Tokens.shared.color("color.shade.\(step.rawValue)", Color.black.opacity(alpha))
    }
}

extension Font {
    /// The display face: titles, the wordmark, the big numbers. The system face, heavy and a little tight.
    static func display(_ size: CGFloat, _ weight: Font.Weight = .bold) -> Font {
        .system(size: size, weight: weight, design: .default)
    }
}

/// The game's name with its mark: a tilted card in the accent.
struct Wordmark: View {
    var size: CGFloat = 44

    var body: some View {
        HStack(spacing: size * 0.3) {
            ZStack {
                RoundedRectangle(cornerRadius: size * 0.12, style: .continuous).fill(Theme.accent.opacity(0.45))
                    .frame(width: size * 0.5, height: size * 0.7).rotationEffect(.degrees(-14)).offset(x: -size * 0.1)
                RoundedRectangle(cornerRadius: size * 0.12, style: .continuous)
                    .fill(LinearGradient(colors: [Theme.accentInk, Theme.accent], startPoint: .topLeading, endPoint: .bottomTrailing))
                    .frame(width: size * 0.5, height: size * 0.7).rotationEffect(.degrees(8)).offset(x: size * 0.06)
                    .shadow(color: Theme.shade(.medium), radius: 4, y: 2)
            }
            .frame(width: size * 0.8, height: size * 0.85)
            Text("Demonstrate").font(.display(size, .heavy)).tracking(-size * 0.03).foregroundStyle(Theme.ink)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Demonstrate")
    }
}

// MARK: - surfaces

/// The table behind everything: lighter in the middle, darker toward the corners.
struct TableBackground: View {
    var body: some View {
        GeometryReader { g in
            ZStack {
                Theme.table
                RadialGradient(colors: [Color.white.opacity(Metric.size("surface.table.glow", 0.05)), .clear],
                               center: .init(x: 0.5, y: 0.35), startRadius: 0, endRadius: max(g.size.width, g.size.height) * 0.7)
                LinearGradient(colors: [.clear, Color.black.opacity(Metric.size("surface.table.shade", 0.28))], startPoint: .center, endPoint: .bottom)
            }
        }
        .ignoresSafeArea()
    }
}

enum Elevation {
    /// A row or tile lying on a panel.
    case row
    /// A panel standing on the table: the menu pane's cards, the side column's blocks.
    case panel
    /// Something floating over the game: a dialog, a popover.
    case floating
}

private struct Surface: ViewModifier {
    let level: Elevation
    let radius: CGFloat
    var lit = false

    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        content
            .background {
                switch level {
                case .row:
                    shape.fill(Theme.wash(lit ? .soft : .faint))
                case .panel:
                    shape.fill(LinearGradient(colors: [Theme.panel.opacity(0.98), Theme.panel.opacity(0.9)], startPoint: .top, endPoint: .bottom))
                        .shadow(color: Theme.shade(.medium), radius: Metric.size("surface.panel.shadow", 10), y: Metric.size("surface.panel.shadowY", 4))
                case .floating:
                    shape.fill(LinearGradient(colors: [Theme.panel, Theme.panel.opacity(0.96)], startPoint: .top, endPoint: .bottom))
                        .shadow(color: Theme.shade(.strong), radius: Metric.size("surface.floating.shadow", 30), y: Metric.size("surface.floating.shadowY", 12))
                }
            }
            // a lit top edge and a dark bottom one: the surface catches light from above
            .overlay(shape.strokeBorder(LinearGradient(colors: [Theme.wash(level == .row ? .soft : .medium), Theme.wash(.faint)],
                                                       startPoint: .top, endPoint: .bottom), lineWidth: Metric.border("surface.edge", 1)))
    }
}

extension View {
    func surface(_ level: Elevation, radius: CGFloat, lit: Bool = false) -> some View { modifier(Surface(level: level, radius: radius, lit: lit)) }
}

// MARK: - buttons

/// The app's button. `.primary` is the one action a screen is there for; the default is a quiet one beside it.
struct DemoButtonStyle: ButtonStyle {
    enum Kind { case secondary, primary }
    var kind: Kind = .secondary

    func makeBody(configuration: Configuration) -> some View { Face(kind: kind, configuration: configuration) }

    private struct Face: View {
        let kind: Kind
        let configuration: Configuration
        @Environment(\.isEnabled) private var enabled
        @Environment(\.controlSize) private var size
        @State private var hover = false

        var body: some View {
            let huge = size == .extraLarge
            let large = size == .large || huge, small = size == .small || size == .mini
            let height = huge ? Metric.size("button.huge.height", 46) : large ? Metric.size("button.large.height", 36) : small ? Metric.size("button.small.height", 22) : Metric.size("button.height", 28)
            let font = huge ? Metric.font("button.huge", 16) : large ? Metric.font("button.large", 14) : small ? Metric.font("button.small", 11) : Metric.font("button.regular", 13)
            let padX = large ? Metric.space("button.large.padX", 18) : small ? Metric.space("button.small.padX", 8) : Metric.space("button.padX", 12)
            let radius = huge ? Metric.radius("buttonHuge", 11) : Metric.radius("button", 7)
            let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
            let destructive = configuration.role == .destructive
            let pressed = configuration.isPressed
            configuration.label
                .font(.system(size: font, weight: kind == .primary ? .semibold : .medium))
                .lineLimit(1)
                .foregroundStyle(kind == .primary ? Theme.onAccent : destructive ? Theme.danger : Theme.ink)
                .padding(.horizontal, padX)
                .frame(minHeight: height)
                .background {
                    if kind == .primary {
                        shape.fill(LinearGradient(colors: [Theme.accent.opacity(hover ? 1 : 0.94), Theme.accent.opacity(hover ? 0.9 : 0.8)], startPoint: .top, endPoint: .bottom))
                            .shadow(color: Theme.accent.opacity(enabled ? 0.45 : 0), radius: hover ? 9 : 5, y: 2)
                    } else {
                        shape.fill(Theme.wash(hover ? .medium : .soft))
                    }
                }
                .overlay(shape.strokeBorder(LinearGradient(colors: [Theme.wash(kind == .primary ? .strong : .medium), Theme.wash(.faint)],
                                                           startPoint: .top, endPoint: .bottom), lineWidth: Metric.border("button.edge", 1)))
                .brightness(pressed ? -0.08 : 0)
                .scaleEffect(pressed ? 0.98 : 1)
                .opacity(enabled ? 1 : 0.4)
                .contentShape(shape)
                .onHover { hover = $0 && enabled }
                .animation(.easeOut(duration: Metric.time("button.hover", 0.12)), value: hover)
        }
    }
}

extension ButtonStyle where Self == DemoButtonStyle {
    /// The main action of a screen or dialog.
    static var primary: DemoButtonStyle { DemoButtonStyle(kind: .primary) }
    static var secondary: DemoButtonStyle { DemoButtonStyle() }
}

// MARK: - controls

/// A box that is ticked or not, with its label; `bare` leaves the label out (a grid of boxes under headings).
struct DemoToggleStyle: ToggleStyle {
    var bare = false

    func makeBody(configuration: Configuration) -> some View { Face(bare: bare, configuration: configuration) }

    private struct Face: View {
        let bare: Bool
        let configuration: Configuration
        @Environment(\.isEnabled) private var enabled

        var body: some View {
            let side = Metric.size("toggle.box", 16)
            let shape = RoundedRectangle(cornerRadius: Metric.radius("toggle.box", 4), style: .continuous)
            Button { configuration.isOn.toggle() } label: {
                HStack(spacing: Metric.space("toggle.gap", 8)) {
                    ZStack {
                        shape.fill(configuration.isOn ? AnyShapeStyle(Theme.accent) : AnyShapeStyle(Theme.wash(.soft)))
                        shape.strokeBorder(Theme.wash(.strong), lineWidth: Metric.border("toggle.edge", 1))
                        if configuration.isOn {
                            Image(systemName: "checkmark").font(.system(size: side * 0.6, weight: .heavy)).foregroundStyle(Theme.onAccent)
                        }
                    }
                    .frame(width: side, height: side)
                    if !bare { configuration.label.foregroundStyle(Theme.ink) }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .opacity(enabled ? 1 : 0.4)
            .accessibilityAddTraits(configuration.isOn ? .isSelected : [])
        }
    }
}

/// A choice of a few values side by side, in place of the stock segmented control.
struct Segmented<Value: Hashable>: View {
    @Binding var selection: Value
    let options: [(value: Value, label: String)]
    /// Segments share the width given, or are as wide as their words.
    var fill = false
    @Namespace private var space

    var body: some View {
        let radius = Metric.radius("segmented", 7)
        HStack(spacing: Metric.space("segmented.gap", 2)) {
            ForEach(Array(options.enumerated()), id: \.offset) { _, option in
                let on = option.value == selection
                Button { withAnimation(.easeOut(duration: Metric.time("segmented.move", 0.16))) { selection = option.value } } label: {
                    Text(option.label)
                        .font(.system(size: Metric.font("segmented", 12), weight: on ? .semibold : .medium))
                        .foregroundStyle(on ? Theme.onAccent : Theme.dim)
                        .lineLimit(1)
                        .padding(.horizontal, Metric.space("segmented.padX", 14))
                        .frame(maxWidth: fill ? .infinity : nil, minHeight: Metric.size("segmented.height", 24))
                        .background {
                            if on {
                                RoundedRectangle(cornerRadius: radius - 2, style: .continuous).fill(Theme.accent)
                                    .matchedGeometryEffect(id: "on", in: space)
                            }
                        }
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(Metric.space("segmented.inset", 2))
        .background(RoundedRectangle(cornerRadius: radius, style: .continuous).fill(Theme.well.opacity(0.7)))
        .overlay(RoundedRectangle(cornerRadius: radius, style: .continuous).strokeBorder(Theme.wash(.soft), lineWidth: Metric.border("segmented.edge", 1)))
    }
}

/// A pop-up menu with the app's look. The content is the Picker (or the buttons) the menu lists; `label` is what
/// shows while it is closed.
struct PopUp<Content: View>: View {
    let label: String
    var dimmed = false
    @ViewBuilder let content: () -> Content
    @Environment(\.isEnabled) private var enabled
    @State private var hover = false

    var body: some View {
        let radius = Metric.radius("popUp", 7)
        let height = Metric.size("popUp.height", 28)
        // the words and the arrows are drawn under the menu; the menu's own label is the whole face, so a click
        // anywhere on it opens the menu (a label of words is only clickable on the words)
        HStack(spacing: Metric.space("popUp.gap", 8)) {
            Text(label).font(.system(size: Metric.font("popUp", 13), weight: .medium)).foregroundStyle(dimmed ? Theme.dim : Theme.ink)
                .lineLimit(1).truncationMode(.tail)
            Spacer(minLength: 0)
            Image(systemName: "chevron.up.chevron.down").font(.system(size: Metric.font("popUpArrow", 10), weight: .semibold)).foregroundStyle(Theme.accentInk)
        }
        .padding(.horizontal, Metric.space("popUp.padX", 10))
        .frame(maxWidth: .infinity, minHeight: height, alignment: .leading)
        .accessibilityHidden(true)
        .background(RoundedRectangle(cornerRadius: radius, style: .continuous).fill(Theme.wash(hover ? .medium : .soft)))
        .overlay(RoundedRectangle(cornerRadius: radius, style: .continuous)
            .strokeBorder(LinearGradient(colors: [Theme.wash(.medium), Theme.wash(.faint)], startPoint: .top, endPoint: .bottom),
                          lineWidth: Metric.border("popUp.edge", 1)))
        .overlay {
            Menu {
                // a menu's items are toggles underneath: with the app's checkbox style they would draw its tick beside the menu's own
                content().pickerStyle(.inline).labelsHidden().toggleStyle(.automatic)
            } label: {
                Color.white.opacity(0.001).frame(maxWidth: .infinity, minHeight: height).contentShape(Rectangle())
            }
            .menuStyle(.button)
            .buttonStyle(.plain)
            .menuIndicator(.hidden)
            .accessibilityLabel(label)
        }
        .opacity(enabled ? 1 : 0.4)
        .onHover { hover = $0 && enabled }
    }
}

/// A text field on a dark well, in place of the stock bordered one.
struct DemoFieldStyle: TextFieldStyle {
    func _body(configuration: TextField<Self._Label>) -> some View {
        let shape = RoundedRectangle(cornerRadius: Metric.radius("field", 7), style: .continuous)
        configuration
            .textFieldStyle(.plain)
            .font(.system(size: Metric.font("field", 13)))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, Metric.space("field.padX", 10))
            .frame(minHeight: Metric.size("field.height", 28))
            .background(shape.fill(Theme.well.opacity(0.8)))
            .overlay(shape.strokeBorder(Theme.wash(.medium), lineWidth: Metric.border("field.edge", 1)))
    }
}

/// A number with a button to either side, in place of the stock stepper.
struct StepControl: View {
    @Binding var value: Int
    let range: ClosedRange<Int>
    var label = ""

    var body: some View {
        HStack(spacing: Metric.space("stepper.gap", 6)) {
            button("minus", value > range.lowerBound) { value -= 1 }
            Text("\(value)").font(.system(size: Metric.font("stepper.value", 13), weight: .semibold).monospacedDigit()).foregroundStyle(Theme.ink)
                .frame(minWidth: Metric.size("stepper.value", 22))
            button("plus", value < range.upperBound) { value += 1 }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label)
        .accessibilityValue("\(value)")
        .accessibilityAdjustableAction { direction in
            if direction == .increment, value < range.upperBound { value += 1 }
            if direction == .decrement, value > range.lowerBound { value -= 1 }
        }
    }

    private func button(_ icon: String, _ enabled: Bool, _ action: @escaping () -> Void) -> some View {
        let side = Metric.size("stepper.button", 20)
        return Button(action: action) {
            Image(systemName: icon).font(.system(size: Metric.font("stepper.icon", 10), weight: .bold)).foregroundStyle(Theme.ink)
                .frame(width: side, height: side)
                .background(Circle().fill(Theme.wash(.soft)))
                .overlay(Circle().strokeBorder(Theme.wash(.medium), lineWidth: Metric.border("stepper.edge", 1)))
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
        .opacity(enabled ? 1 : 0.35)
    }
}

/// A titled group of rows on a card: the settings of one thing.
struct GroupCard<Content: View>: View {
    var title = ""
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: Metric.space("group.title", 8)) {
            if !title.isEmpty {
                Text(title.uppercased()).font(.system(size: Metric.font("group.title", 11), weight: .semibold)).tracking(0.6).foregroundStyle(Theme.dim)
            }
            VStack(alignment: .leading, spacing: Metric.space("group.rows", 10)) { content }
                .padding(Metric.space("group.padding", 14))
                .frame(maxWidth: .infinity, alignment: .leading)
                .surface(.row, radius: Metric.radius("group", 12))
        }
    }
}

/// One setting: its name and a line about it to the left, its control to the right (or below, when `stacked`).
struct SettingRow<Control: View>: View {
    let title: String
    var help = ""
    var stacked = false
    @ViewBuilder var control: Control

    var body: some View {
        let words = VStack(alignment: .leading, spacing: Metric.space("setting.lines", 3)) {
            Text(title).font(.system(size: Metric.font("setting.title", 13), weight: .medium)).foregroundStyle(Theme.ink)
            if !help.isEmpty {
                Text(help).font(.system(size: Metric.font("setting.help", 11))).foregroundStyle(Theme.dim).fixedSize(horizontal: false, vertical: true)
            }
        }
        if stacked {
            VStack(alignment: .leading, spacing: Metric.space("setting.stack", 8)) { words; control }
        } else {
            HStack(alignment: .center, spacing: Metric.space("setting.gap", 16)) {
                words.frame(maxWidth: .infinity, alignment: .leading)
                control
            }
        }
    }
}

/// A seat at the table as a small round mark: you in the accent, the opponents numbered.
struct SeatBadge: View {
    let seat: Int
    var body: some View {
        let side = Metric.size("seatBadge", 26)
        ZStack {
            Circle().fill(seat == 0 ? AnyShapeStyle(Theme.accent) : AnyShapeStyle(Theme.wash(.soft)))
            if seat == 0 {
                Image(systemName: "person.fill").font(.system(size: side * 0.46, weight: .semibold)).foregroundStyle(Theme.onAccent)
            } else {
                Text("\(seat)").font(.system(size: side * 0.46, weight: .bold)).foregroundStyle(Theme.dim)
            }
        }
        .frame(width: side, height: side)
        .accessibilityHidden(true)
    }
}

/// A seat's deck as a picture: its commander's art, or the seat's mark while the deck is a random one.
struct SeatArt: View {
    let seat: Int
    let commander: String?
    @AppStorage("showCardImages") private var showImages = true

    var body: some View {
        let w = Metric.size("seatArt.width", 46), h = Metric.size("seatArt.height", 34)
        let shape = RoundedRectangle(cornerRadius: Metric.radius("seatArt", 8), style: .continuous)
        ZStack {
            shape.fill(Theme.wash(.faint))
            if let commander, showImages {
                PlaymatPicture(mat: .card(commander)).clipShape(shape)
            } else {
                SeatBadge(seat: seat)
            }
        }
        .frame(width: w, height: h)
        .overlay(shape.strokeBorder(seat == 0 ? AnyShapeStyle(Theme.accentInk.opacity(0.8)) : AnyShapeStyle(Theme.wash(.medium)), lineWidth: Metric.border("seatArt.edge", 1)))
        .help(commander ?? "")
        .accessibilityHidden(true)
    }
}

/// Nothing here yet: a mark and a line saying what would be, or how to get it.
struct EmptyState: View {
    let symbol: String
    let text: String

    var body: some View {
        VStack(spacing: Metric.space("empty.gap", 8)) {
            Image(systemName: symbol).font(.system(size: Metric.font("empty.symbol", 22), weight: .light)).foregroundStyle(Theme.accentInk.opacity(0.7))
            Text(text).font(.system(size: Metric.font("empty.text", 12))).foregroundStyle(Theme.dim).multilineTextAlignment(.center)
        }
        .accessibilityElement(children: .combine)
    }
}

/// A hairline between the rows of a group.
struct RowDivider: View {
    var body: some View { Rectangle().fill(Theme.wash(.soft)).frame(height: Metric.border("group.divider", 1)) }
}

/// An on/off switch, for a setting row whose name stands beside it.
struct SwitchToggleStyle: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        let w = Metric.size("switch.width", 36), h = Metric.size("switch.height", 20)
        return Button { withAnimation(.easeOut(duration: Metric.time("switch.move", 0.14))) { configuration.isOn.toggle() } } label: {
            Capsule().fill(configuration.isOn ? AnyShapeStyle(Theme.accent) : AnyShapeStyle(Theme.wash(.medium)))
                .frame(width: w, height: h)
                .overlay(alignment: configuration.isOn ? .trailing : .leading) {
                    Circle().fill(Color.white).padding(Metric.space("switch.inset", 2)).shadow(color: Theme.shade(.soft), radius: 1, y: 1)
                }
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityRepresentation { Toggle(isOn: configuration.$isOn) { configuration.label } }
    }
}

extension View {
    /// The app's styles for everything below: buttons, tick boxes, the tint of sliders and progress.
    func demonstrateStyle() -> some View {
        buttonStyle(DemoButtonStyle()).toggleStyle(DemoToggleStyle()).tint(Theme.accent)
    }
}
