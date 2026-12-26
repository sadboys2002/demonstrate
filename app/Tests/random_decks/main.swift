// Checks RandomDecks without the app or the engine:
//   swiftc app/Sources/Demonstrate/RandomDecks.swift app/Tests/random_decks/main.swift -o /tmp/random_decks && /tmp/random_decks
import Foundation

let precons = (1...40).map { "Precon \($0)" }
let strong = Array(precons.prefix(8))
var failed = 0

func check(_ ok: Bool, _ what: String) {
    print("\(ok ? "ok  " : "FAIL") \(what)")
    if !ok { failed += 1 }
}

func games(human: String? = nil, ai: [String?] = [nil, nil, nil], strong: [String] = strong, hard: Bool) -> [(human: String, ai: [String])] {
    (0..<2000).map { _ in RandomDecks.fill(human: human, ai: ai, precons: precons, strong: strong, hard: hard) }
}

let hard = games(hard: true)
check(hard.allSatisfy { $0.ai.allSatisfy(strong.contains) }, "Hard: every random opponent has a strong deck")
check(Set(hard.flatMap(\.ai)).count == strong.count, "Hard: every strong deck turns up")
check(Set(hard.map(\.human)).count == precons.count, "Hard: my own random deck comes from all precons")
check(hard.allSatisfy { Set([$0.human] + $0.ai).count == 4 }, "Hard: no deck twice at a table")

let normal = games(hard: false)
check(Set(normal.flatMap(\.ai)).count == precons.count, "other levels: the opponents draw from all precons")
check(normal.allSatisfy { Set([$0.human] + $0.ai).count == 4 }, "other levels: no deck twice at a table")

let picked = games(human: "Precon 1", ai: ["/decks/mine.dck", nil, "Precon 40"], hard: true)
check(picked.allSatisfy { $0.human == "Precon 1" && $0.ai[0] == "/decks/mine.dck" && $0.ai[2] == "Precon 40" }, "decks picked by hand stay")
check(picked.allSatisfy { strong.contains($0.ai[1]) && $0.ai[1] != "Precon 1" }, "the random seat beside them gets a strong deck nobody has")

check(games(strong: [], hard: true).allSatisfy { Set([$0.human] + $0.ai).count == 4 && !$0.ai.contains("") }, "without a list Hard draws from all")
check(games(strong: ["Precon 1"], hard: true).allSatisfy { Set($0.ai).count == 3 }, "a list that runs out is filled from all")
exit(failed == 0 ? 0 : 1)
