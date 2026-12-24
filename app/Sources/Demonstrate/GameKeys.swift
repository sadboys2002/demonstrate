import AppKit
import SwiftUI

/// The keys of a game, beside Return (OK) and Escape (Cancel), which belong to the prompt's buttons:
/// Space is OK too, Z undoes, Shift-Return passes until the end of the turn, A attacks with everything, the left and
/// right arrows walk my hand and Return then plays the card walked to, ? lists them all. They work while the prompt
/// has the keys (no dialog, popover or sheet on top) and nothing is being typed.
final class GameKeys {
    static let shared = GameKeys()
    private var monitor: Any?

    /// What the list (?) shows, in its order.
    static let list: [(keys: String, does: String)] = [
        ("Return or Space", "OK: pass, confirm, the prompt's main button"),
        ("Escape", "Cancel, the prompt's second button"),
        ("⇧ Return", "Pass until the end of the turn (also ⌘E)"),
        ("Z", "Undo the last action"),
        ("A", "Attack with everything, while you declare attackers"),
        ("← →", "Walk your hand; Return plays the card, Escape lets go"),
        ("1 – 9", "Pick that row in a list of choices"),
        ("Shift", "Held: show the card under the pointer at once"),
        ("?", "This list"),
    ]

    func attach(_ engine: Engine) {
        guard monitor == nil else { return }
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .leftMouseDown]) { [weak engine] e in
            guard let engine else { return e }
            if e.type == .leftMouseDown {
                if engine.handCursor != nil { engine.handCursor = nil }
                return e
            }
            return Self.handle(e, engine) ? nil : e
        }
    }

    /// True when the key was one of ours and has been used.
    static func handle(_ e: NSEvent, _ engine: Engine) -> Bool {
        guard engine.status == .playing, let window = e.window, window.title == "Demonstrate", window.attachedSheet == nil,
              !(window.firstResponder is NSText),
              e.modifierFlags.intersection([.command, .control, .option]).isEmpty else { return false }
        if engine.showingKeys {
            engine.showingKeys = false
            return true
        }
        let shift = e.modifierFlags.contains(.shift)
        let chars = e.charactersIgnoringModifiers?.lowercased() ?? ""
        if chars == "?" || (shift && chars == "/") {
            guard engine.asks.isEmpty else { return false }
            engine.showingKeys = true
            return true
        }
        guard engine.promptHasKeys, let state = engine.state, let me = state.mePlayer, !me.lost else { return false }
        let cursor = engine.handCursor.flatMap { id in me.hand.firstIndex { $0.id == id } }
        switch e.keyCode {
        case 123, 124:   // left, right
            guard !me.hand.isEmpty else { return true }
            let next = cursor.map { min(max($0 + (e.keyCode == 124 ? 1 : -1), 0), me.hand.count - 1) } ?? (e.keyCode == 124 ? 0 : me.hand.count - 1)
            engine.handCursor = me.hand[next].id
            return true
        case 36, 76:   // Return, Enter
            if shift {
                engine.handCursor = nil
                engine.endTurn()
                return true
            }
            guard let cursor else { return false }   // the prompt's OK button has it
            let card = me.hand[cursor]
            engine.handCursor = nil
            engine.inspected = card
            engine.click(card: card)
            return true
        case 53:   // Escape
            guard cursor != nil else { return false }
            engine.handCursor = nil
            return true
        case 49:   // Space
            guard !shift else { return false }
            if state.prompt.okEnabled { engine.ok() }
            return true
        default: break
        }
        guard !shift else { return false }
        switch chars {
        case "z":
            engine.undo()
            return true
        case "a":
            guard state.declaringAttackers else { return false }
            engine.attackAll()
            return true
        default:
            return false
        }
    }
}

extension GameKeys {
    /// A key by name, as if pressed in the game's window (the script step "key"): "space", "return", "shift-return",
    /// "escape", "left", "right", or a character. True when the game used it.
    @discardableResult static func press(_ name: String, _ engine: Engine) -> Bool {
        let shift = name.hasPrefix("shift-")
        let key = shift ? String(name.dropFirst(6)) : name
        let codes: [String: (UInt16, String)] = ["space": (49, " "), "return": (36, "\r"), "escape": (53, "\u{1b}"),
                                                 "left": (123, ""), "right": (124, "")]
        let (code, chars) = codes[key] ?? (0, key)
        guard let window = NSApp.windows.first(where: { $0.title == "Demonstrate" }),
              let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: shift || key == "?" ? .shift : [], timestamp: 0,
                                       windowNumber: window.windowNumber, context: nil, characters: chars,
                                       charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code) else { return false }
        return handle(e, engine)
    }
}

/// The list of keys, over the table; any key or a click closes it.
struct KeysOverlay: View {
    @EnvironmentObject var engine: Engine

    var body: some View {
        ZStack {
            Theme.shade(.medium).ignoresSafeArea()
            VStack(alignment: .leading, spacing: Metric.space("keys.rows", 8)) {
                Text("Keys").font(.system(size: Metric.font("dialog.title", 15), weight: .semibold)).foregroundStyle(Theme.ink)
                Grid(alignment: .leading, horizontalSpacing: Metric.space("keys.columns", 16), verticalSpacing: Metric.space("keys.gridRows", 7)) {
                    ForEach(GameKeys.list, id: \.keys) { row in
                        GridRow {
                            KeyCap(row.keys)
                            Text(row.does).font(.system(size: Metric.font("keys.does", 13))).foregroundStyle(Theme.ink)
                        }
                    }
                }
                Text("Any key or a click closes this.").font(.system(size: Metric.font("help", 11))).foregroundStyle(Theme.dim)
            }
            .padding(Metric.space("dialog.padding", 18))
            .background(RoundedRectangle(cornerRadius: Metric.radius("dialog.corner", 14)).fill(Theme.panel))
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("dialog.corner", 14)).strokeBorder(Theme.panelEdge))
            .shadow(radius: Metric.size("dialog.shadow", 30))
        }
        .contentShape(Rectangle())
        .onTapGesture { engine.showingKeys = false }
    }
}

/// A key's name drawn as a key.
struct KeyCap: View {
    let text: String
    init(_ text: String) { self.text = text }

    var body: some View {
        Text(text)
            .font(.system(size: Metric.font("keys.cap", 11), weight: .semibold, design: .rounded))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, Metric.space("keys.capX", 6)).padding(.vertical, Metric.space("keys.capY", 2))
            .background(RoundedRectangle(cornerRadius: Metric.radius("keys.cap", 4)).fill(Theme.wash(.soft)))
            .overlay(RoundedRectangle(cornerRadius: Metric.radius("keys.cap", 4)).strokeBorder(Theme.wash(.medium), lineWidth: Metric.border("panelEdge", 1)))
            .fixedSize()
    }
}

/// Whether Option is held: a dialog over the table fades while it is, so the table it asks about can be seen.
final class HeldKeys: ObservableObject {
    static let shared = HeldKeys()
    @Published private(set) var option = false
    private var monitor: Any?

    private init() {
        monitor = NSEvent.addLocalMonitorForEvents(matching: .flagsChanged) { [weak self] e in
            let now = e.modifierFlags.contains(.option)
            if self?.option != now { self?.option = now }
            return e
        }
        // let go while another app was in front: no key-up arrives here
        NotificationCenter.default.addObserver(forName: NSApplication.didResignActiveNotification, object: nil, queue: .main) { [weak self] _ in
            if self?.option == true { self?.option = false }
        }
    }
}
