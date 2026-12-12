#!/usr/bin/env python3
"""Booster draft through the bridge (Draft.java, docs/draft-mode-plan.md phase 1).
  sets    the list: sets with boosters newest first, no Conspiracy or Commander Legends-style sets, cubes
  draft   a seeded draft of a set to the end, taking the first card each time: three packs, the pack one card
          smaller after every pick, numbers that add up, every pick in the pool at the end, seven AI drafters with
          40-card decks in at most three colors, the draft saved in Forge's draft folder (removed again afterwards)
  seed    the same seed opens the same packs and the AI builds the same decks; another seed opens other packs
  cube    a cube drafted to the end
  errors  a pick with no draft going on, a set Forge has no boosters for
usage: draft_test.py [part ...]   (default: all)   BRIDGE_CLASSPATH runs another bridge build."""
import os, shutil, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/draft_test"
os.makedirs(OUT, exist_ok=True)
os.environ.setdefault("BRIDGE_STDERR", f"{OUT}/bridge.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check

SET = "DOM"


def reply(b, kinds, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        m = b.pump(0.5)
        if m and m["t"] in kinds: return m
    raise SystemExit(f"no {kinds} within {timeout} s")


def draft(b, did, seed, choose=lambda pack: 0):
    """Drafts to the end; returns (the packs as shown, the picks made, draftDone)."""
    b.send({"t": "draftStart", "id": did, "seed": seed})
    m = reply(b, ("draftPack", "draftDone", "draftError"))
    packs, picks = [], []
    while m["t"] == "draftPack":
        packs.append(m)
        i = choose(m)
        picks.append(m["cards"][i])
        b.send({"t": "draftPick", "card": i})
        m = reply(b, ("draftPack", "draftDone", "draftError"))
    if m["t"] == "draftError": raise SystemExit(f"draft error: {m['message']}")
    return packs, picks, m


def names(cards): return [c["name"] for c in cards]


def forget(done):
    """Removes a draft the test saved from Forge's draft folder."""
    f = done.get("file")
    if f and os.path.isdir(f): shutil.rmtree(f)
    elif f and os.path.isfile(f): os.remove(f)


def main(parts):
    b = Bridge()
    reply(b, ("ready",), 120)
    t0 = time.time()

    b.send({"t": "draftSets"})
    lst = reply(b, ("draftSets",))
    sets, cubes = lst["sets"], lst["cubes"]
    codes = [s["code"] for s in sets]
    if "sets" in parts:
        print("sets")
        dates = [s["date"] for s in sets]
        check(len(sets) > 100 and dates == sorted(dates, reverse=True), f"{len(sets)} sets with boosters, newest first ({sets[0]['name']} {sets[0]['date']})")
        check(SET in codes and "CMR" not in codes and "CLB" not in codes and "CNS" not in codes,
              "Dominaria is there; Commander Legends, Baldur's Gate and Conspiracy are not")
        check(all(s["packs"] >= 3 for s in sets), "every set drafts three packs or more")
        check(len(cubes) > 50 and all(c["packs"] >= 1 and c["packSize"] > 0 for c in cubes), f"{len(cubes)} cubes")
        print("   ranked by Forge's pick rankings:", sum(s["ranked"] for s in sets), "of", len(sets))

    if "draft" in parts or "seed" in parts:
        print("draft")
        packs, picks, done = draft(b, f"set:{SET}", 11)
        saved = bool(done["file"]) and os.path.exists(done["file"])
        print("   saved as", done["file"])
        forget(done)
        size = len(packs[0]["cards"])
        print(f"   {len(packs)} picks from packs of {size}; first pack: {names(packs[0]['cards'])[:6]}...")
        check(packs[0]["pack"] == 1 and packs[0]["pick"] == 1 and packs[0]["packs"] == 3 and packs[0]["players"] == 8,
              "pack 1, pick 1 of a three-pack draft for eight")
        check(len(packs) == 3 * size, f"{3 * size} picks in all ({len(packs)})")
        check(all(len(p["cards"]) == size - (p["pick"] - 1) for p in packs), "every pick leaves the pack one card smaller")
        check([(p["pack"], p["pick"]) for p in packs] == [(k, j) for k in (1, 2, 3) for j in range(1, size + 1)],
              "pack and pick numbers count up, 1 to 3 and 1 to the pack's size")
        check(all(names(p["picks"]) == names(picks[:i]) for i, p in enumerate(packs)), "each pack comes with my picks so far")
        check(names(done["pool"]) == names(picks), "the pool at the end is every pick, in order")
        c = packs[0]["cards"][0]
        check(all(k in c for k in ("name", "set", "number", "rarity", "type", "cost", "cmc", "colors", "text")), f"cards are described ({c['name']}, {c['set']} {c['number']}, {c['rarity']}, {c['cost']})")
        dr = done["drafters"]
        check(len(dr) == 7 and len({d["name"] for d in dr}) == 7, f"seven AI drafters with names ({', '.join(d['name'] for d in dr)})")
        check(all(len(d["deck"]) >= 40 for d in dr), f"each built a deck of 40 or more ({[len(d['deck']) for d in dr]})")
        lands = [sum(c["land"] for c in d["deck"]) for d in dr]
        check(all(15 <= n <= 20 for n in lands), f"with 15 to 20 lands ({lands})")
        check(all(1 <= len(d["colors"]) <= 3 for d in dr), f"in one to three colors ({[d['colors'] for d in dr]})")
        # what each AI drafted is not sent; its spells must at least come from the packs, its basic lands may not
        spells = [c for d in dr for c in d["deck"] if not c["land"]]
        check(all(c["set"] == SET for c in spells), "the AI decks' spells all come from the set drafted")
        check(saved and not os.path.exists(done["file"]), f"the draft was saved in Forge's draft folder (and is removed again)")

        if "seed" in parts:
            print("seed")
            packs2, _, done2 = draft(b, f"set:{SET}", 11)
            forget(done2)
            check(names(packs2[0]["cards"]) == names(packs[0]["cards"]) and names(packs2[-1]["cards"]) == names(packs[-1]["cards"]),
                  "the same seed opens the same packs and passes the same cards")
            check([names(d["deck"]) for d in done2["drafters"]] == [names(d["deck"]) for d in dr], "and the AI builds the same decks")
            b.send({"t": "draftStart", "id": f"set:{SET}", "seed": 12})
            other = reply(b, ("draftPack",))
            check(names(other["cards"]) != names(packs[0]["cards"]), "another seed opens another first pack")

    if "cube" in parts:
        print("cube")
        cube = next((c for c in cubes if "Pauper" in c["name"]), cubes[0])
        packs, picks, done = draft(b, cube["id"], 5)
        forget(done)
        check(len(packs) == cube["packs"] * cube["packSize"] and len(done["pool"]) == len(packs),
              f"{cube['name']}: {len(packs)} picks, {cube['packs']} packs of {cube['packSize']}")
        check(len(done["drafters"]) == cube["players"] - 1 and all(len(d["deck"]) >= 40 for d in done["drafters"]),
              f"{len(done['drafters'])} AI decks of 40 or more")
        check(len(set(names(done["pool"]))) == len(done["pool"]) or not cube.get("singleton", True), "a singleton cube gives no card twice")

    if "errors" in parts:
        print("errors")
        b2 = Bridge()
        reply(b2, ("ready",), 120)
        b2.send({"t": "draftPick", "card": 0})
        m = reply(b2, ("draftError", "draftPack", "draftDone"))
        check(m["t"] == "draftError", f"a pick with no draft going on is refused ({m.get('message')!r})")
        b2.send({"t": "draftStart", "id": "set:CMR"})
        m = reply(b2, ("draftError", "draftPack"))
        check(m["t"] == "draftError", f"a set left out is refused ({m.get('message')!r})")
        b2.send({"t": "quit"})

    b.send({"t": "quit"})
    print(f"{check.failed} failed  ({time.time() - t0:.0f} s)")
    sys.exit(1 if check.failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:] or ["sets", "draft", "seed", "cube", "errors"])
