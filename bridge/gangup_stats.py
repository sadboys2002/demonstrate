#!/usr/bin/env python3
"""How hard the table gangs up, and how healthy the games were, in two sets of deck_games.py games on the same seeds
(docs/ai-skill-todo.md, "Ordinary games: the precon check").

usage: gangup_stats.py BEFORE_DIR NOW_DIR

Reads every gSEED.json, gSEED.log and gSEED.stderr in both folders and keeps the seeds both have. For each measure it
prints the mean a game on each side, the mean of the differences game by game (same seed, same four decks) and the
noise of that difference: twice its standard error. A difference larger than the noise is marked with *.

  attacks at the closest to losing   of the attacks with two or more living opponents that are not equally close
                                     (table_stats.py's count), the share that went at the closest
  all three attacked one player      of the spans between two own turns of a player with three living opponents, the
                                     share in which all three attacked that player; "two or more" likewise
  first, second player out           the turn (Forge's count, one a player turn) on which they lost
  life of the others                 the mean life of the three others when the first player went out
  from 20 life to out                for the first player out, if it lost to life: turns from its life first being
                                     20 or less to its loss
  wipes, counterspells, tutors cast  spells cast by any player, by the card's script: death_stats.py's "wipe"; a spell
                                     with the Counter effect; a spell that puts a card other than a land from the
                                     library into the hand. Commander casts: a player casting the card it is named for
  health                             seconds a game, AI thinking limits (TimeoutException in the engine log), engine
                                     errors and look-ahead errors as deck_games.py counted them, games without a winner
"""
import glob, json, os, re, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from table_stats import close, parse_table
import death_stats

_KINDS = None


def kinds():
    """name -> set of "wipe", "counter", "tutor" for every card script."""
    global _KINDS
    if _KINDS is None:
        _KINDS = {}
        db = death_stats.carddb()
        for p in glob.glob(f"{death_stats.CARDS}/*/*.txt"):
            face = open(p, errors="replace").read().split("\nALTERNATE\n")[0]
            m = re.search(r"^Name:(.*)$", face, re.M)
            if not m: continue
            name = m[1].strip(); k = set()
            if db.get(name, {}).get("kind") == "wipe": k.add("wipe")
            for api, rest in re.findall(r"^A:SP\$ (\w+)([^\n]*)", face, re.M):
                if api == "Counter": k.add("counter")
                if api == "ChangeZone" and "Origin$ Library" in rest and "Destination$ Hand" in rest and not re.search(r"ChangeType\$ [^|]*Land", rest): k.add("tutor")
            if k: _KINDS[name] = k
    return _KINDS


def game(path):
    res = json.load(open(path))
    names = [p["name"] for p in res["players"]]
    table, window, life20 = None, {}, {}
    cast = {"wipe": 0, "counter": 0, "tutor": 0, "commander": 0}
    choice = top = spans = all3 = two = 0
    turn = 0
    for line in open(path[:-5] + ".log", errors="replace"):
        m = re.match(r"\d+ T(\d+) (\w+): (.*)", line)
        if not m: continue
        turn, kind, text = int(m.group(1)), m.group(2), m.group(3).strip()
        if kind == "TABLE":
            table = parse_table(text)
            for n, p in table.items():
                if p["life"] <= 20 and n not in life20: life20[n] = turn
        elif kind == "STACK_ADD" and " cast " in text:
            who = next((n for n in sorted(names, key=len, reverse=True) if text.startswith(n + " cast ")), None)
            if who is None: continue
            card = text[len(who) + 6:].split(" targeting ")[0].strip()
            cast["commander"] += card == who
            for k in kinds().get(card, ()): cast[k] += 1
        elif kind == "TURN" and table:
            who = next((n for n in names if text.endswith("(" + n + ")")), None)
            if who is None: continue
            if who in window:
                spans += 1; all3 += len(window[who]) == 3; two += len(window[who]) >= 2
            if sum(1 for n in table if n != who and not table[n]["out"]) == 3: window[who] = set()
            else: window.pop(who, None)
        elif kind == "COMBAT" and table and " assigned " in text and " to attack " in text:
            who = next((n for n in sorted(table, key=len, reverse=True) if text.startswith(n + " assigned ")), None)
            target = text.rsplit(" to attack ", 1)[1].rstrip(".")
            if who is None or target not in table: continue
            if target in window: window[target].add(who)
            opps = [n for n in table if n != who and not table[n]["out"]]
            if target in opps and len(opps) >= 2:
                scores = {n: close(table[n]) for n in opps}
                if len(set(scores.values())) > 1:
                    choice += 1; top += scores[target] == max(scores.values())
    out = sorted((p["lostOnTurn"], p["name"], p["lossReason"]) for p in res["players"] if p.get("lostOnTurn"))
    err = open(path[:-5] + ".stderr", errors="replace").read() if os.path.exists(path[:-5] + ".stderr") else ""
    engine = {k: v for k, v in (res.get("engineErrors") or {}).items() if "TimeoutException" not in k}
    v = {
        "attacks at the closest to losing (share)": top / choice if choice else None,
        "attacks with a choice": choice,
        "all three attacked one player (share of spans)": all3 / spans if spans else None,
        "two or more attacked one player (share of spans)": two / spans if spans else None,
        "first player out, turn": out[0][0] if out else None,
        "second player out, turn": out[1][0] if len(out) > 1 else None,
        "turns from first to second out": out[1][0] - out[0][0] if len(out) > 1 else None,
        "game length in turns": res.get("turn"),
        "life of the others when the first went out": None,
        "first out: turns from 20 life to out": None,
        "wipes cast": cast["wipe"], "counterspells cast": cast["counter"], "tutors cast": cast["tutor"],
        "commander casts": cast["commander"],
        "seconds a game": res.get("seconds"),
        "AI thinking limits": err.count("TimeoutException"),
        "engine errors": sum(engine.values()),
        "look-ahead errors": sum((res.get("lookahead") or {}).values()),
        "games without a winner": 0 if res.get("winner") else 1,
    }
    if out:
        t, first, reason = out[0]
        if reason == "life" and first in life20: v["first out: turns from 20 life to out"] = t - life20[first]
        last = None
        for line in open(path[:-5] + ".log", errors="replace"):
            m = re.match(r"\d+ T(\d+) TABLE: (.*)", line)
            if m and int(m.group(1)) <= t: last = parse_table(m.group(2).strip())
        if last:
            others = [p["life"] for n, p in last.items() if n != first and not p["out"]]
            if len(others) == 3: v["life of the others when the first went out"] = sum(others) / 3
    return v


def main():
    a, b = sys.argv[1], sys.argv[2]
    seeds = sorted(set(os.path.basename(p) for p in glob.glob(os.path.join(a, "g*.json")))
                   & set(os.path.basename(p) for p in glob.glob(os.path.join(b, "g*.json"))))
    A = [game(os.path.join(a, s)) for s in seeds]; B = [game(os.path.join(b, s)) for s in seeds]
    print(f"{len(seeds)} seeds on both sides")
    print(f"{'':52}{'before':>9}{'now':>9}{'difference':>12}{'noise':>8}{'games':>7}")
    for k in A[0]:
        pairs = [(x[k], y[k]) for x, y in zip(A, B) if x[k] is not None and y[k] is not None]
        if len(pairs) < 2: continue
        d = [y - x for x, y in pairs]
        noise = 2 * statistics.stdev(d) / len(d) ** 0.5
        diff = statistics.mean(d)
        print(f"{k:52}{statistics.mean(x for x, _ in pairs):9.2f}{statistics.mean(y for _, y in pairs):9.2f}{diff:+12.2f}{noise:8.2f}{len(pairs):7}"
              + (" *" if abs(diff) > noise else ""))


if __name__ == "__main__":
    main()
