#!/usr/bin/env python3
"""Where the attacks went while a win S4 reads was on the table (docs/ai-skill-todo.md, S4).

usage: threat_stats.py DIR [DIR ...]

Reads every gSEED.json, gSEED.log and gSEED.stderr below each folder: all-AI games of deck_games.py played with
TABLE_TRACE=1, which has TableRead write a line to the engine log each time an AI picks whom to attack while an
opponent has such a win in sight (counters on the card itself, a win at the end of a trigger's chain, Angel of
Destiny's life, a library that wins when empty, Approach of the Second Sun cast once). The same lines are written by
a build that does not use those readings, so two builds can be compared. For each folder it prints

  games with a reading      games in which any AI saw one at all, and games in which one reached NEAR (60 of 100)
  attacks, threat in sight  attack declarations by a player while an opponent stood at 60 or more by S4's reading alone
                            (their older reading below 60) and the attacker had another opponent to choose
  at that player            how many of those attacks named the player close to winning
  wins by a card            games a card won, by card, and the games the decks with these cards won at all
  plays at a win card       spells and abilities of another player than the first seat (whose deck carries the card)
                            that targeted a card with a win written on it, by card
"""
import collections, glob, json, os, re, sys

NEAR = 60
TRACE = re.compile(r"TABLE_TRACE T(\d+) (.+) looks at (.+): win by a card (\d+), by S4's reading (\d+), threat (\d+), reach (\d+)")
ATTACK = re.compile(r"^\d+ T(\d+) COMBAT: (.*)$")
WIN_CARDS = ["Simic Ascendancy", "Darksteel Reactor", "Chance Encounter", "Helix Pinnacle", "Mechanized Production",
             "Gallifrey Stands", "Twenty-Toed Toad", "Angel of Destiny", "Jace, Wielder of Mysteries", "Felidar Sovereign",
             "Test of Endurance", "Revel in Riches", "Biovisionary", "Hellkite Tyrant", "Maze's End"]
AIMED = re.compile(r"STACK_ADD: (.+?) (?:cast|activated) .* targeting \[(.*)\]")


def game(path):
    res = json.load(open(path))
    base = path[:-5]
    names = [p["name"] for p in res["players"]]
    seen = collections.defaultdict(dict)        # (turn, attacker) -> {opponent: (old, new)}
    for line in open(base + ".stderr", errors="replace"):
        m = TRACE.search(line)
        if m:
            key = (int(m[1]), m[2]); old, new = int(m[4]), int(m[5])
            was = seen[key].get(m[3], (0, 0))
            seen[key][m[3]] = (max(was[0], old), max(was[1], new))
    out_on = {p["name"]: p.get("lostOnTurn") for p in res["players"]}
    attacks = collections.defaultdict(str)      # (turn, attacker) -> everything it declared that turn
    for line in open(base + ".log", errors="replace"):
        m = ATTACK.match(line.rstrip("\n"))
        if not m or " to attack " not in m[2]: continue
        for sentence in re.split(r"(?<=\.) (?=\S.* assigned )", m[2]):
            who = next((n for n in names if sentence.startswith(n + " assigned ")), None)
            if who: attacks[(int(m[1]), who)] += " " + sentence.split(" to attack ", 1)[1]
    decisions = []
    for (turn, who), opps in seen.items():
        hot = [o for o, (old, new) in opps.items() if new >= NEAR and old < NEAR]
        alive = [n for n in names if n != who and (out_on[n] is None or out_on[n] >= turn)]
        if not hot or len(alive) < 2 or (turn, who) not in attacks: continue
        decisions.append((turn, who, hot, any(o in attacks[(turn, who)] for o in hot)))
    top = max((new for opps in seen.values() for _, new in opps.values()), default=0)
    aimed = []
    for line in open(base + ".log", errors="replace"):
        m = AIMED.search(line)
        if m and m[1] != names[0]:
            aimed += [c for c in WIN_CARDS if c in m[2]]
    return res, top, decisions, aimed


def main(dirs):
    for d in dirs:
        paths = sorted(glob.glob(f"{d}/**/g*.json", recursive=True))
        any_reading = near = n_att = n_hit = 0
        wins = collections.Counter(); plays = collections.Counter(); per_deck = collections.defaultdict(lambda: [0, 0, 0]); lines = []
        for p in paths:
            try: res, top, decisions, aimed = game(p)
            except (OSError, ValueError): continue
            any_reading += top > 0; near += top >= NEAR; plays.update(aimed)
            n_att += len(decisions); n_hit += sum(1 for x in decisions if x[3])
            deck = os.path.basename(os.path.dirname(p))
            per_deck[deck][0] += 1; per_deck[deck][1] += top >= NEAR
            first = res["players"][0]
            per_deck[deck][2] += bool(first.get("won"))
            for pl in res["players"]:
                if pl.get("won") and pl.get("winSource"): wins[pl["winSource"]] += 1
            for turn, who, hot, hit in decisions:
                lines.append(f"      g{res['seed']} T{turn} {who} -> {'at' if hit else 'not at'} {', '.join(hot)}")
        print(f"== {d}: {len(paths)} games")
        print(f"   games with a reading: {any_reading}; with one at {NEAR} or more: {near}")
        print(f"   attacks with such a threat in sight and a choice: {n_att}; at that player: {n_hit}" + (f" ({100 * n_hit // n_att}%)" if n_att else ""))
        print("   wins by a card: " + (", ".join(f"{c} {n}" for c, n in wins.most_common()) or "none"))
        print(f"   plays of another player at a win card: {sum(plays.values())}" + (" (" + ", ".join(f"{c} {n}" for c, n in plays.most_common()) + ")" if plays else ""))
        print("   by set (games, with a threat at 60+, won by the first seat): " + ", ".join(f"{k} {v[0]}/{v[1]}/{v[2]}" for k, v in sorted(per_deck.items())))
        if os.environ.get("VERBOSE"): print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    main(sys.argv[1:])
