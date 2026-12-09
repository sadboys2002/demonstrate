#!/usr/bin/env python3
"""Scripted check of the "setup" test hook itself (docs/open-bugs.md, A12): one board after another in one game, as
the AI suites set them up, each sent the moment my main phase shows and with an "ok" hard on its heels or just before
it. When "setupDone" arrives the last snapshot must already be the new board's, with its turn, phase and prompt, and
the opponent's turn must follow from there.
usage: setup_test.py [boards]   (default 60)"""
import os, sys, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/setup_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check, start
from play_test import LIB
from wins_test import Table, my_main, over, times

BOARDS = [(times("Plains", 3), "Secure the Wastes"), (times("Island", 6), "Maddening Cacophony;Preordain"),
          (times("Swamp", 3), "Mind Rot"), (times("Mountain", 5), "Lava Axe")]


def t_boards(b, n):
    print(f"== {n} boards in one game: turn 5, my second main phase, opponent 1 at 30 + the board's number")
    wrong = []; late = []; lost = []
    for i in range(n):
        my_main(b)
        bf, hand = BOARDS[i % len(BOARDS)]
        life = 30 + i % 9
        lines = ["turn=5", "activeplayer=p0", "activephase=MAIN2", "removesummoningsickness=true",
                 "p0life=40", f"p1life={life}", "p2life=40", "p3life=40",
                 "p0battlefield=Forest", "p0hand=", f"p1battlefield={bf}", f"p1hand={hand}",
                 "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{k}library={LIB}" for k in range(4)]
        if i % 3 == 1: b.send({"t": "ok"})     # a press that is still on its way when the setup is read
        b.send({"t": "setup", "lines": lines, "ai": "rules"})
        s = b.state; p = s["prompt"]
        if not (s["turn"] == 5 and s["phase"] == "MAIN2" and s["activePlayer"] == s["me"] and b.opp(0)["life"] == life
                and p["okEnabled"] and "Turn: 5" in p["message"] and b.opp(0)["handCount"] == len(hand.split(";"))):
            wrong.append((i, s["turn"], s["phase"], b.opp(0)["life"], p["message"].replace("\n", " ")[:60]))
        try:
            b.wait(lambda s: over(s) or s["turn"] > 6, "opponent 1's turn to end", 60, idle_ok=True)
        except SystemExit as ex:
            lost.append((i, str(ex)))
        if b.state["turn"] > 9: late.append((i, b.state["turn"]))
    check(not wrong, f"at \"setupDone\" the last snapshot was the new board with its prompt, every time ({wrong[:3]})")
    check(not lost, f"opponent 1's turn came and went after every board ({lost[:3]})")
    check(not late, f"the game did not run on past the board ({late[:3]})")
    notes = [n for n in getattr(b, "notices", []) if n.get("t") == "error"]
    check(not notes, f"no setup was refused ({notes[:2]})")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    threading.Timer(1800, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Table()
    code = 0
    try:
        start(b)
        t_boards(b, n)
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code or (1 if check.failed else 0))
