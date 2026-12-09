#!/usr/bin/env python3
"""How a deck defended itself in games played by deck_games.py: attackers it faced, how many of them it blocked, and
the combat damage it took (docs/open-bugs.md, group C2).

usage: block_stats.py [--seat N] DIR [DIR ...]

Reads every gSEED.json and gSEED.log in each folder and prints one line per game for the player in seat N (default 1,
the seat the deck under test sits in for all-AI games; 2 for the games where a script passes in seat 1), then a
total per folder. A line of the log names one attacker and whether it was blocked, so attackers are counted from
those lines; attackers sent at the player's planeswalkers are included."""
import argparse, glob, json, os, re, sys


def game(path, seat):
    res = json.load(open(path))
    if len(res.get("players", [])) < seat: return None
    me = res["players"][seat - 1]; name = me["name"]
    faced = blocked = damage = lost = 0
    in_combat = False
    for line in open(path[:-5] + ".log", errors="replace"):
        m = re.match(r"\d+ T\d+ (\w+): (.*)", line)
        if m:
            kind, text = m.groups(); in_combat = kind == "COMBAT"
        elif in_combat: text = line      # the log entry goes on: one line per attacker
        else: continue
        text = text.strip()
        if in_combat and text.startswith(name + " didn't block "): faced += 1
        elif in_combat and text.startswith(name + " assigned ") and " to block " in text: faced += 1; blocked += 1
        elif m and kind == "DAMAGE":
            d = re.match(r".* deals (\d+) combat damage to " + re.escape(name) + r"\.$", text)
            if d: damage += int(d.group(1))
        elif m and kind == "LIFE":
            d = re.match(r"Life: " + re.escape(name) + r" (-?\d+) > (-?\d+)$", text)
            if d and int(d.group(2)) < int(d.group(1)): lost += int(d.group(1)) - int(d.group(2))
    how = "won" if me["won"] else ("lost: " + str(me["lossReason"]) + f" T{me['lostOnTurn']}" if me["lost"] or me["lossReason"] else "in")
    return {"seed": res["seed"], "name": name, "faced": faced, "blocked": blocked, "damage": damage, "lost": lost,
            "turns": res["turn"], "how": how, "end": res["end"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+"); ap.add_argument("--seat", type=int, default=1); ap.add_argument("--seeds", default="")
    ap.add_argument("--quiet", action="store_true", help="totals only")
    a = ap.parse_args()
    want = None
    if a.seeds:
        lo, _, hi = a.seeds.partition("-"); want = range(int(lo), int(hi or lo) + 1)
    for d in a.dirs:
        rows = []
        for p in sorted(glob.glob(os.path.join(d, "g*.json"))):
            if want is not None and int(os.path.basename(p)[1:-5]) not in want: continue
            r = game(p, a.seat)
            if r: rows.append(r)
        if not rows: print(f"{d}: no games"); continue
        if not a.quiet:
            for r in rows:
                print(f"   g{r['seed']} {r['name'][:28]:28} blocked {r['blocked']:3} of {r['faced']:3} attackers, combat damage {r['damage']:3}, "
                      f"life lost {r['lost']:3}, {r['turns']:3} turns, {r['how']}" + ("" if r["end"] == "over" else f" [{r['end']}]"))
        n = len(rows); f = sum(r["faced"] for r in rows); bl = sum(r["blocked"] for r in rows)
        print(f"{d}: {n} games, blocked {bl} of {f} attackers ({100 * bl // max(f, 1)}%), combat damage {sum(r['damage'] for r in rows) / n:.1f} a game, "
              f"life lost {sum(r['lost'] for r in rows) / n:.1f} a game, {sum(r['turns'] for r in rows) / n:.0f} turns a game, "
              f"won {sum(1 for r in rows if r['how'] == 'won')}, lost to life {sum(1 for r in rows if r['how'].startswith('lost: life'))}")


if __name__ == "__main__":
    main()
