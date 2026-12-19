#!/usr/bin/env python3
"""Emotes in the app (Emotes.swift): drives the built app with DEMONSTRATE_SCRIPT on fixed boards, the opponents set
to react to every trigger at once (DEMONSTRATE_EMOTES=always), and checks who showed what:
  wave   I wave; one opponent waves back. Then a board where opponent 1 is at 20 life instead of 40: it reacts.
  wrath  I cast Wrath of God over five creatures of opponents 1 and 2: both are upset, opponent 3 (no creatures)
         is impressed.
Pictures and the emote lists go to build/emote_test. The engine does nothing for emotes, so no bridge check.
usage: emote_test.py [wave | wrath]   (default: both)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP; BRIDGE_CLASSPATH runs another
bridge build."""
import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/emote_test"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check

LIBRARIES = ["p%dlibrary=" % i + ";".join(["Forest"] * 30) for i in range(4)]
START = ["turn=5", "activeplayer=p0", "activephase=MAIN1"] + [f"p{i}life=40" for i in range(4)]


def run(name, steps):
    """Runs the app on these script steps; returns the emotes shown, [[player id, emoji], ...] (0 is me)."""
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)")
        return []
    dump = f"{OUT}/{name}.json"
    if os.path.exists(dump): os.remove(dump)
    with open(f"{OUT}/{name}.jsonl", "w") as f:
        f.write("\n".join(json.dumps(s, ensure_ascii=False) for s in steps + [{"emotes": dump}, {"quit": True}]))
    env = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_EMOTES="always",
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
        print("   no emote list:", ex)
        return []


def t_wave():
    print("== wave: an opponent answers my emote; a big hit gets a reaction")
    board = START + ["p0battlefield=Serra Angel;Forest", "p0hand=", "p1battlefield=Grizzly Bears", "p1hand=",
                     "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + LIBRARIES
    hit = [l.replace("p1life=40", "p1life=20") for l in board]
    shown = run("wave", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"emote": "👋"}, {"sleep": 1},
                         {"snapshot": f"{OUT}/wave.png"}, {"sleep": 4}, {"setup": hit, "ai": "rules"}, {"sleep": 1},
                         {"snapshot": f"{OUT}/hit.png"}])
    print("   emotes:", shown)
    check(shown[:1] == [[0, "👋"]], "my wave is shown")
    check(len(shown) > 1 and shown[1][0] in (1, 2, 3) and shown[1][1] == "👋", "one opponent waves back")
    check(not any(e == "👋" for _, e in shown[2:]), "only one answers")
    check([1, "😱"] in shown or [1, "😵"] in shown or [1, "🤯"] in shown, "opponent 1 reacts to losing 20 life")


def t_wrath():
    print("== wrath: a board wipe upsets the ones who lost creatures and impresses the others")
    board = START + ["p0battlefield=Plains;Plains;Plains;Plains", "p0hand=Wrath of God",
                     "p1battlefield=Grizzly Bears;Hill Giant;Craw Wurm", "p1hand=", "p2battlefield=Memnite;Memnite",
                     "p2hand=", "p3battlefield=Island", "p3hand="] + LIBRARIES
    shown = run("wrath", [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"card": "Wrath of God"}, {"sleep": 2},
                          {"ok": True}, {"sleep": 2}, {"ok": True}, {"sleep": 1.5}, {"snapshot": f"{OUT}/wrath.png"}])
    print("   emotes:", shown)
    who = dict((p, e) for p, e in shown)
    check(who.get(1) in ("😭", "🤯", "😡") and who.get(2) in ("😭", "🤯", "😡"), "opponents 1 and 2 are upset")
    check(who.get(3) in ("😮", "😳"), "opponent 3 is impressed")
    check(0 not in who, "I showed nothing")


TESTS = {"wave": t_wave, "wrath": t_wrath}
if __name__ == "__main__":
    for name in sys.argv[1:] or list(TESTS):
        TESTS[name]()
    print(f"{check.failed} failed")
    sys.exit(1 if check.failed else 0)
