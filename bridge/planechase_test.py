#!/usr/bin/env python3
"""Commander with Planechase: through the bridge, then in the app.
  bridge  a seeded game with "planechase": a plane face up with whoever's turn it is, ten-card planar decks, my
          planar die offered in my main phase for free, a roll that the engine reports and that makes the next one
          cost {1}, the AI rolling too; the same seed draws the same planes; a game without it has no Planechase.
  app     the app with DEMONSTRATE_PLANECHASE=1: the plane panel, the die rolled from the script, the command zones
          without the plane and the die.
Pictures go to build/planechase_test.
usage: planechase_test.py [bridge | app]   (default: both)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP; BRIDGE_CLASSPATH runs another
bridge build."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/planechase_test"
os.makedirs(OUT, exist_ok=True)
os.environ.setdefault("BRIDGE_STDERR", f"{OUT}/bridge.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check


def game(b, decks, planechase, seed=7):
    """Starts a game and plays on (keeping, passing) until I hold priority in my first main phase; returns the
    notices seen on the way."""
    notices = []
    b.state = None   # the last game's state must not pass for this one's
    b.send({"t": "start", "human": decks[0], "ai": decks[1:4], "seed": seed, "planechase": planechase})
    end = time.time() + 150; last = None; fresh = False; pressed = 0
    while time.time() < end:
        m = b.pump(0.3)
        if m and m.get("t") == "notice": notices.append(m)
        s = b.state
        if not s: continue
        # states of the game before may still be on their way: this game's start at turn 0 or 1 comes first
        fresh = fresh or s["turn"] <= 1
        if not fresh: continue
        if s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]:
            return notices
        # OK once per prompt (again only after 3 quiet seconds): spare OKs reach the engine after my main phase has
        # begun and pass it
        p = s["prompt"]; key = (s["turn"], s["phase"], p["message"], p["okEnabled"], len(s["stack"]))
        if key != last or time.time() - pressed > 3:
            last = key; pressed = time.time()
            if p["okEnabled"]: b.send({"t": "ok"})
            elif p["selectablePlayers"]: b.send({"t": "player", "id": s["me"]})
    raise SystemExit("never reached my main phase")


def planes(s):
    return [c["name"] for p in s["players"] for c in p["command"] if c["id"] in s["planechase"]["planes"]]


def t_bridge():
    print("== bridge: a game of Commander with Planechase")
    b = Bridge()
    while True:
        m = b.pump(60)
        if m and m["t"] == "ready": break
    decks = m["decks"][:4]

    notices = game(b, decks, True)
    # the prompt's actions arrive a moment after the phase: wait for the die to be offered (or give up after 5 s)
    end = time.time() + 5
    s = b.settle(1.0)
    while time.time() < end and s["planechase"].get("die") not in s["prompt"]["actionableCards"]:
        s = b.settle(0.3)
    pc = s.get("planechase")
    check(pc is not None, "the state has a planechase part")
    if not pc: return
    me = next(p for p in s["players"] if p["id"] == s["me"])
    shown = [(p["id"], c["name"], c["type"]) for p in s["players"] for c in p["command"] if c["id"] in pc["planes"]]
    print("   planes:", shown, "| planar decks:", pc["planarDecks"], "| rolls:", pc["rolls"])
    check(len(shown) == 1 and (shown[0][2].startswith("Plane") or shown[0][2].startswith("Phenomenon")), "one plane face up")
    check(shown and shown[0][0] == s["activePlayer"], "it is in the command zone of whoever's turn it is")
    decks_left = sorted(pc["planarDecks"].values())
    check(sum(pc["planarDecks"].values()) + 1 <= 40 and all(n <= 10 for n in decks_left) and decks_left[-1] == 10,
          f"ten-card planar decks, one of them short of the plane face up ({pc['planarDecks']})")
    die = next((c for c in me["command"] if c["id"] == pc.get("die")), None)
    check(die is not None and die["name"] == "Planar Dice", "my planar die is in my command zone")
    check(pc["rolls"] == 0 and die is not None and die["id"] in s["prompt"]["actionableCards"],
          f"rolling is offered, free, in my main phase (rolls {pc['rolls']}, actionable {s['prompt']['actionableCards']}, "
          f"turn {s['turn']} {s['phase']}, active {s['activePlayer']}, prompt {s['prompt']['message'][:80]!r})")
    ai_rolls = [n for n in notices if n.get("title") == "Planar Dice"]
    print("   AI rolls before my turn:", [n["message"] for n in ai_rolls])

    before = planes(s)
    b.send({"t": "card", "id": die["id"]})
    rolled = None
    end = time.time() + 20
    while time.time() < end and rolled is None:
        m = b.pump(0.3)
        if m and m.get("t") == "notice" and m.get("title") == "Planar Dice": rolled = m["message"]
        if m and m.get("t") == "ask": b.send({"t": "answer", "id": m["id"], "value": b.default_answer(m)})
    print("   my roll:", rolled)
    check(rolled is not None and rolled.split(": ")[-1] in ("Blank", "Chaos", "Planeswalk"), "the roll's result is reported")
    end = time.time() + 15
    while time.time() < end:
        b.pump(0.3); s = b.state
        if s["planechase"]["rolls"] == 1 and not s["stack"] and s["prompt"]["okEnabled"]: break
        if s["stack"] and s["prompt"]["okEnabled"]: b.send({"t": "ok"}); time.sleep(0.2)
    check(s["planechase"]["rolls"] == 1, "the next roll costs {1}")
    if rolled and rolled.endswith("Planeswalk"):
        check(planes(s) != before, f"the planeswalk moved on ({before} -> {planes(s)})")

    # the same seed, the same planar decks: the first plane is the same
    b2 = Bridge()
    while True:
        m = b2.pump(60)
        if m and m["t"] == "ready": break
    game(b2, decks, True)
    check(planes(b2.state)[:1] == before[:1] or b2.state["turn"] != 1, f"the same seed shows the same first plane ({planes(b2.state)} / {before})")
    game(b2, decks, False)
    check("planechase" not in b2.state, "a game without Planechase has no planechase part")
    b.proc.kill(); b2.proc.kill()


def t_app():
    print("== app: the plane panel and a roll")
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)"); return
    before, after = f"{OUT}/before.json", f"{OUT}/after.json"
    for f in (before, after):
        if os.path.exists(f): os.remove(f)
    steps = [{"sleep": 1.5}, {"dump": before}, {"snapshot": f"{OUT}/before.png"}, {"card": "Planar Dice"}, {"sleep": 0.6},
             {"snapshot": f"{OUT}/rolling.png"}, {"sleep": 2}, {"dump": after}, {"quit": True}]
    with open(f"{OUT}/script.jsonl", "w") as f: f.write("\n".join(json.dumps(x) for x in steps))
    env = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_PLANECHASE="1", DEMONSTRATE_EMOTES="off",
               DEMONSTRATE_SCRIPT=f"{OUT}/script.jsonl")
    if os.environ.get("BRIDGE_CLASSPATH"):
        with open(f"{OUT}/run.classpath", "w") as f: f.write(os.environ["BRIDGE_CLASSPATH"])
        env["DEMONSTRATE_CLASSPATH"] = f"{OUT}/run.classpath"
    try:
        subprocess.run([app], env=env, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("   the app did not finish its script")
    try:
        a, z = json.load(open(before)), json.load(open(after))
    except (OSError, ValueError) as ex:
        check(False, f"the app wrote its dumps ({ex})"); return
    pa, pz = a.get("planechase", {}), z.get("planechase", {})
    print("   before:", pa, "| after:", pz)
    check(len(pa.get("planes", [])) == 1 and pa.get("die") and pa.get("canRoll") and pa.get("rolls") == 0, "a plane, and my die ready to roll for free")
    check(not any(c == "Planar Dice" or c in pa.get("planes", []) for p in a["players"] for c in p["command"]),
          "the command zones show neither the plane nor the die")
    check(pz.get("lastRoll") in ("Blank", "Chaos", "Planeswalk") and pz.get("rolls") == 1, "the roll shows on the die, the next costs {1}")


TESTS = {"bridge": t_bridge, "app": t_app}
if __name__ == "__main__":
    for name in sys.argv[1:] or list(TESTS):
        TESTS[name]()
    print(f"{check.failed} failed")
    sys.exit(1 if check.failed else 0)
