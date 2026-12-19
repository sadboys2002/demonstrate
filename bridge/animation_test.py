#!/usr/bin/env python3
"""Game animations in the app (Animations.swift): drives the built app with DEMONSTRATE_SCRIPT on fixed boards and
checks which animations it played (and takes a picture while they play):
  life   the board set again with opponent 1 at 47 life, opponent 2 at 35, opponent 3 with 2 poison counters and
         The Eldest Reborn at chapter II on my side
  saga   I cast History of Benalia: chapter I
  meld   I activate Hanweir Battlements' meld ability with Hanweir Garrison out: Hanweir, the Writhing Township
  flip   I transform Concealing Curtains into Revealing Eye
Pictures and the lists go to build/animation_test. The engine does nothing for animations, so no bridge check.
usage: animation_test.py [life | saga | meld | flip]   (default: all)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP; BRIDGE_CLASSPATH runs another
bridge build."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/animation_test"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check

LIBRARIES = ["p%dlibrary=" % i + ";".join(["Forest"] * 30) for i in range(4)]
START = ["turn=5", "activeplayer=p0", "activephase=MAIN1"] + [f"p{i}life=40" for i in range(4)]
EMPTY = ["p1battlefield=", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="]


def run(name, steps):
    """Runs the app on these script steps; returns the animations played, as the "animations" step writes them."""
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)")
        return []
    dump = f"{OUT}/{name}.json"
    if os.path.exists(dump): os.remove(dump)
    with open(f"{OUT}/{name}.jsonl", "w") as f:
        f.write("\n".join(json.dumps(s) for s in steps + [{"sleep": 2.5}, {"animations": dump}, {"quit": True}]))
    env = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_EMOTES="off",
               DEMONSTRATE_SCRIPT=f"{OUT}/{name}.jsonl", DEMONSTRATE_PLAYMAT_OPPONENTS="none")
    if os.environ.get("BRIDGE_CLASSPATH"):
        with open(f"{OUT}/run.classpath", "w") as f: f.write(os.environ["BRIDGE_CLASSPATH"])
        env["DEMONSTRATE_CLASSPATH"] = f"{OUT}/run.classpath"
    try:
        subprocess.run([app], env=env, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("   the app did not finish its script")
    try:
        return json.load(open(dump))
    except (OSError, ValueError) as ex:
        print("   no animation list:", ex)
        return []


def t_life():
    print("== life: gained, lost, poison")
    board = START + ["p0battlefield=Forest", "p0hand="] + EMPTY + LIBRARIES
    again = [l.replace("p1life=40", "p1life=47").replace("p2life=40", "p2life=35") for l in board] + ["p3counters=POISON=2"]
    # and a Saga at chapter II (a card the first board did not have, so its lore counts from none)
    again = [l.replace("p0battlefield=Forest", "p0battlefield=Forest;The Eldest Reborn|Counters:LORE=2") for l in again]
    played = run("life", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"setup": again, "ai": "rules"}, {"sleep": 0.45},
                          {"snapshot": f"{OUT}/life.png"}])
    print("   animations:", played)
    check({"player": 1, "life": 7} in played, "opponent 1 gains 7")
    check({"player": 2, "life": -5} in played, "opponent 2 loses 5")
    check({"player": 3, "poison": 2} in played, "opponent 3 gets 2 poison counters")
    check(not any(a.get("player") == 0 for a in played[1:] if "life" in a), "nothing for me")
    check(any(a.get("chapter") == 2 and a.get("name") == "The Eldest Reborn" for a in played), "chapter II on The Eldest Reborn")


def t_saga():
    print("== saga: History of Benalia comes in at chapter I")
    board = START + ["p0battlefield=Plains;Plains;Plains", "p0hand=History of Benalia"] + EMPTY + LIBRARIES
    played = run("saga", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"card": "History of Benalia"}, {"sleep": 1.5},
                          {"until": "MAIN1"}, {"sleep": 0.5}, {"snapshot": f"{OUT}/saga.png"}])
    print("   animations:", played)
    check(any(a.get("chapter") == 1 and a.get("name") == "History of Benalia" for a in played), "chapter I on History of Benalia")


def t_meld():
    print("== meld: Hanweir Battlements and Hanweir Garrison")
    board = START + ["p0battlefield=Hanweir Battlements;Hanweir Garrison;Mountain;Mountain;Mountain;Mountain;Mountain",
                     "p0hand="] + EMPTY + LIBRARIES
    played = run("meld", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"manual": True}, {"card": "Hanweir Battlements"},
                          {"sleep": 1.5}, {"answer": "meld"}, {"sleep": 1.5}, {"until": "MAIN1"}, {"sleep": 0.6},
                          {"snapshot": f"{OUT}/meld.png"}])
    print("   animations:", played)
    melds = [a for a in played if "meld" in a]
    check(len(melds) == 1 and sorted(melds[0]["meld"]) == ["Hanweir Battlements", "Hanweir Garrison"]
          and melds[0]["name"] == "Hanweir, the Writhing Township", f"one meld into Hanweir, the Writhing Township ({melds})")
    check(not any(a.get("flip") for a in played), "no flip besides the meld")


def t_flip():
    print("== flip: Concealing Curtains transforms into Revealing Eye")
    board = START + ["p0battlefield=Concealing Curtains;Swamp;Swamp;Swamp", "p0hand="] + EMPTY + LIBRARIES
    played = run("flip", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"card": "Concealing Curtains"}, {"sleep": 1.5},
                          {"until": "MAIN1"}, {"sleep": 0.3}, {"snapshot": f"{OUT}/flip.png"}])
    print("   animations:", played)
    check(any(a.get("flip") and a.get("name") == "Revealing Eye" for a in played), "Revealing Eye turns over")
    check(not any("meld" in a for a in played), "no meld")


TESTS = {"life": t_life, "saga": t_saga, "meld": t_meld, "flip": t_flip}
if __name__ == "__main__":
    for name in sys.argv[1:] or list(TESTS):
        TESTS[name]()
    print(f"{check.failed} failed")
    sys.exit(1 if check.failed else 0)
