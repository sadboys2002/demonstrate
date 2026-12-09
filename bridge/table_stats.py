#!/usr/bin/env python3
"""Whom the players attacked in games played by deck_games.py, against how far each player was from losing
(docs/open-bugs.md, group C3).

usage: table_stats.py [--seat N] [--theme poison|mill|gates] DIR [DIR ...]

Reads every gSEED.json and gSEED.log in each folder. The log has a TABLE line whenever a player's life, poison
counters, library size, Gate count or commander damage changes; an attack is judged by the last TABLE line before it.
An attack is one line of the log: one player sending creatures at one other player (attacks on planeswalkers are
counted apart). "Close to losing" is the same number Forge's AI uses (TableRead.closeToLosing): the furthest along of
life lost of 40, poison of 10, library cards missing below 30, commander damage of 21, from 0 to 100.

It prints, per folder:
  1. every attack with two or more living opponents to choose from: how many went at the opponent closest to losing,
     against what an even pick among the living opponents would give;
  2. with --theme, the attacks of the other three players by how far the deck in seat N (default 1) had come with its
     own way of winning as the attacker saw it: how many went at that deck, against an even pick.
       poison: the attacker's own poison counters      mill: the cards left in the attacker's library
       gates:  the differently named Gates the deck controls"""
import argparse, glob, json, os, re, sys

BUCKETS = {
    "poison": [("0 poison", lambda v: v == 0), ("1-3", lambda v: 1 <= v <= 3), ("4-6", lambda v: 4 <= v <= 6), ("7 or more", lambda v: v >= 7)],
    "mill": [("30 or more cards", lambda v: v >= 30), ("15-29", lambda v: 15 <= v < 30), ("under 15", lambda v: v < 15)],
    "gates": [("0-3 Gates", lambda v: v <= 3), ("4-6", lambda v: 4 <= v <= 6), ("7 or more", lambda v: v >= 7)],
}


def close(p):
    return max(0, min(100, max((40 - p["life"]) * 100 // 40, p["poison"] * 10, (30 - p["library"]) * 100 // 30, p["cmd"] * 100 // 21)))


def parse_table(text):
    players = {}
    for part in text.split(" || "):
        name, _, facts = part.rpartition(" | ")
        m = re.match(r"life (-?\d+) poison (\d+) library (\d+) gates (\d+)(\+?) cmd (\d+)( out)?", facts)
        if not m: continue
        players[name] = {"life": int(m.group(1)), "poison": int(m.group(2)), "library": int(m.group(3)), "gates": int(m.group(4)),
                         "maze": bool(m.group(5)), "cmd": int(m.group(6)), "out": bool(m.group(7))}
    return players


def attacks(path):
    """(attacker, target or None for a planeswalker, table) for every attack line of one game."""
    table = None
    for line in open(path, errors="replace"):
        m = re.match(r"\d+ T\d+ TABLE: (.*)", line)
        if m: table = parse_table(m.group(1).strip()); continue
        if " to attack " not in line or " assigned " not in line or table is None: continue
        text = re.sub(r"^\d+ T\d+ COMBAT: ", "", line.strip())
        who = next((n for n in sorted(table, key=len, reverse=True) if text.startswith(n + " assigned ")), None)
        if not who: continue
        tail = text.rsplit(" to attack ", 1)[1].rstrip(".")
        target = next((n for n in table if n == tail), None)
        yield who, target, table


def folder(d, seat, theme, want):
    top = [0, 0, 0.0]            # attacks with a choice, at the closest to losing, even-pick expectation
    byrank = {}
    walkers = 0
    rows = {label: [0, 0, 0.0] for label, _ in BUCKETS.get(theme, [])}
    games = 0
    for p in sorted(glob.glob(os.path.join(d, "g*.json"))):
        if want is not None and int(os.path.basename(p)[1:-5]) not in want: continue
        res = json.load(open(p))
        if len(res.get("players", [])) < seat: continue
        deck = res["players"][seat - 1]["name"]; games += 1
        for who, target, table in attacks(p[:-5] + ".log"):
            if target is None: walkers += 1; continue
            opps = [n for n in table if n != who and not table[n]["out"]]
            if target not in opps or len(opps) < 2: continue
            scores = {n: close(table[n]) for n in opps}
            best = max(scores.values())
            if len(set(scores.values())) > 1:
                top[0] += 1; top[1] += scores[target] == best
                top[2] += sum(1 for v in scores.values() if v == best) / len(opps)
            if theme and who != deck and deck in opps:
                v = {"poison": table[who]["poison"], "mill": table[who]["library"], "gates": table[deck]["gates"]}[theme]
                for label, test in BUCKETS[theme]:
                    if test(v):
                        r = rows[label]; r[0] += 1; r[1] += target == deck; r[2] += 1 / len(opps)
    print(f"{d}: {games} games")
    if top[0]:
        print(f"   attacks with a choice: {top[0]}; at the opponent closest to losing: {top[1]} ({100 * top[1] // top[0]}%), an even pick would give {top[2]:.0f} ({100 * top[2] / top[0]:.0f}%)")
    print(f"   attacks at planeswalkers: {walkers}")
    for label, r in rows.items():
        if r[0]: print(f"   other players' attacks, {label:17}: {r[1]:3} of {r[0]:3} at the deck ({100 * r[1] // r[0]:2}%), an even pick would give {r[2]:.0f} ({100 * r[2] / r[0]:.0f}%)")
        else: print(f"   other players' attacks, {label:17}: none")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+"); ap.add_argument("--seat", type=int, default=1)
    ap.add_argument("--theme", choices=list(BUCKETS)); ap.add_argument("--seeds", default="")
    a = ap.parse_args()
    want = None
    if a.seeds:
        lo, _, hi = a.seeds.partition("-"); want = range(int(lo), int(hi or lo) + 1)
    for d in a.dirs: folder(d, a.seat, a.theme, want)


if __name__ == "__main__":
    main()
