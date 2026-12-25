#!/usr/bin/env python3
"""Rates the bundled precons by the lab's one-on-one precon games and writes the strongest quarter to
bridge/data/strong-precons.txt, which the Hard opponents' random decks are drawn from.

usage: lab/precon_strength.py [LAB.DB] [--check]

The rating is Bradley-Terry: how often a deck beat the decks it met, weighed by how strong those were. It uses every
finished one-on-one game between two precons, whichever AI levels played. --check only prints how often the top quarter
beats the rest on deals that were left out of the rating. Run it again when a new set brings precons, after lab games
with them: a precon without games is never on the list."""
import argparse, collections, json, math, os, random, sqlite3, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "bridge", "data", "strong-precons.txt")


def games(db):
    out = []
    for decks, winner, seed in sqlite3.connect(db).execute("SELECT decks, winner, seed FROM games WHERE status='ok'"):
        decks = json.loads(decks)
        if len(decks) == 2 and not any(d.endswith(".dck") for d in decks):
            out.append((decks[winner], decks[1 - winner], seed))
    return out


def fit(played):
    rating = collections.defaultdict(float)
    for _ in range(300):
        slope, weight = collections.defaultdict(float), collections.defaultdict(float)
        for won, lost, _seed in played:
            p = 1 / (1 + math.exp(rating[lost] - rating[won]))
            slope[won] += 1 - p
            slope[lost] -= 1 - p
            weight[won] += p * (1 - p)
            weight[lost] += p * (1 - p)
        for d in slope:   # the rating itself in the slope pulls decks with few games to the middle
            rating[d] += 0.5 * (slope[d] - rating[d]) / (weight[d] + 1)
    return rating


def top_quarter(rating):
    order = sorted(rating, key=lambda d: (-rating[d], d))
    return order[:len(order) // 4]


def check(played):
    """The share of games the top quarter wins against the rest, rated on half of the deals and counted on the others."""
    rng = random.Random(1)
    seeds = sorted({g[2] for g in played})
    won = met = 0
    for _ in range(6):
        half = set(rng.sample(seeds, len(seeds) // 2))
        top = set(top_quarter(fit([g for g in played if g[2] in half])))
        for winner, loser, seed in played:
            if seed not in half and (winner in top) != (loser in top):
                won += winner in top
                met += 1
    return won / met


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("db", nargs="?", default=os.path.join(ROOT, "lab", "run", "lab.db"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    played = games(a.db)
    if a.check:
        print(f"the top quarter beats the rest in {check(played):.0%} of the games left out of the rating")
        raise SystemExit
    rating = fit(played)
    top = top_quarter(rating)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# The strongest quarter of the bundled precons, strongest first: Hard opponents with a random deck get one of these.\n"
                f"# Written by lab/precon_strength.py from {len(played)} one-on-one lab games, {time.strftime('%Y-%m-%d')}; do not edit.\n")
        f.writelines(d + "\n" for d in top)
    print(f"{len(top)} of {len(rating)} precons written to {OUT}")
