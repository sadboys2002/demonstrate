#!/usr/bin/env python3
"""How a deck spent what it had in games played by deck_games.py (docs/open-bugs.md, group C4).

usage: resource_stats.py [--seat N] [--cards NAME;NAME...] [--count LABEL=REGEX ...] DIR [DIR ...]

For the player in seat N (default 1) of every gSEED.json and gSEED.log in each folder it prints, per folder: games
won and how the others were lost; the X of every X spell that player cast (how many, how many for 2 or less); how
often it cast its commander; for each card of --cards the table turns on which it was cast; and for each --count the
number of log lines of that player's that match the regular expression ("{me}" stands for the player's name)."""
import argparse, collections, glob, json, os, re, sys


def folder(path, seat, cards, counts):
    games = won = 0; lost = collections.Counter(); xs = []; commander = 0
    turns = {c: [] for c in cards}; hits = collections.Counter()
    for res_path in sorted(glob.glob(os.path.join(path, "g*.json"))):
        res = json.load(open(res_path))
        if len(res.get("players", [])) < seat: continue
        me = res["players"][seat - 1]; name = me["name"]
        games += 1
        if me["won"]: won += 1
        else: lost[me.get("lossReason") or "none"] += 1
        mine = None      # the X spell of this player that is on the stack
        for line in open(res_path[:-5] + ".log", errors="replace"):
            m = re.match(r"\d+ T(\d+) (\w+): (.*)", line)
            if not m: continue
            turn, kind, text = int(m.group(1)), m.group(2), m.group(3).strip()
            if kind == "STACK_ADD":
                c = re.match(re.escape(name) + r" cast (.*?)( targeting .*)?$", text)
                mine = c.group(1) if c else (mine if not re.match(r".* cast ", text) else None)
                if c:
                    if c.group(1) == name.split(" (")[0]: commander += 1
                    if c.group(1) in turns: turns[c.group(1)].append(turn)
            elif kind == "STACK_RESOLVE" and mine and text.startswith(mine + " - "):
                x = re.search(r"\(X=(-?\d+)\)", text)
                if x: xs.append((int(x.group(1)), mine))
                mine = None
            for label, rx in counts:
                if re.search(rx.replace("{me}", re.escape(name)), text): hits[label] += 1
    print(f"{path}: {games} games, {won} won; lost: {dict(lost) or 'none'}")
    small = [f"{c} {x}" for x, c in xs if x <= 2]
    print(f"   X spells cast: {len(xs)}, for X of 2 or less: {len(small)}" + (f" ({', '.join(small[:8])})" if small else ""))
    print(f"   commander cast {commander} times")
    for c in cards: print(f"   {c}: cast on table turns {turns[c] or '-'}")
    for label, _ in counts: print(f"   {label}: {hits[label]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+"); ap.add_argument("--seat", type=int, default=1)
    ap.add_argument("--cards", default=""); ap.add_argument("--count", action="append", default=[])
    a = ap.parse_args()
    cards = [c for c in a.cards.split(";") if c]
    counts = [tuple(c.split("=", 1)) for c in a.count]
    for d in a.dirs: folder(d, a.seat, cards, counts)


if __name__ == "__main__":
    main()
