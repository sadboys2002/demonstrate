#!/usr/bin/env python3
""""Report a problem" (GameJournal.swift in the app, bridge/report_replay.py):
  app     drives the built app through a seeded game's first turn, opens the report sheet (a picture of it), saves a
          report with a note and checks the folder has every part: the seed, the four decks, the difficulty and
          pile-on, the app's version, the note, the game log with its TABLE and BOARD lines, the last state, the
          engine's log and a picture of the window; and that nothing went to the player's own reports folder
  replay  report_replay.py plays that report again on its seed: the same opening hand
  board   report_replay.py --board: the report's last board goes into a game through the "setup" hook
Everything goes to build/report_test. usage: report_test.py [app | replay | board]   (default: all, in that order;
replay and board need the report app left there)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP; BRIDGE_CLASSPATH runs another
bridge build."""
import json, os, shutil, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/report_test"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check
SEED = 4242
NOTE = "The attack went at me with a bigger board next door. (report_test)"
MINE = os.path.expanduser("~/Library/Application Support/Demonstrate/reports")


def listing(folder):
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def the_report():
    names = [n for n in listing(f"{OUT}/records/reports") if os.path.isfile(f"{OUT}/records/reports/{n}/report.json")]
    return f"{OUT}/records/reports/{names[-1]}" if names else None


def t_app():
    print("== the app: the report sheet, and a saved report with every part")
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)"); return
    shutil.rmtree(f"{OUT}/records", ignore_errors=True)
    for f in ("sheet.png", "sheet.sheet.png", "saved.png", "dump.json"):
        if os.path.exists(f"{OUT}/{f}"): os.remove(f"{OUT}/{f}")
    before = listing(MINE)
    steps = [{"sleep": 1}, {"report": "", "sheet": True}, {"sleep": 1.5}, {"snapshot": f"{OUT}/sheet.png"},
             {"report": NOTE}, {"sleep": 1.5}, {"snapshot": f"{OUT}/saved.png"}, {"dump": f"{OUT}/dump.json"}, {"quit": True}]
    with open(f"{OUT}/app.jsonl", "w") as f: f.write("\n".join(json.dumps(s) for s in steps))
    env = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_SEED=str(SEED),
               DEMONSTRATE_REPORTS=f"{OUT}/records", DEMONSTRATE_SCRIPT=f"{OUT}/app.jsonl", DEMONSTRATE_EMOTES="off")
    if os.environ.get("BRIDGE_CLASSPATH"):
        with open(f"{OUT}/run.classpath", "w") as f: f.write(os.environ["BRIDGE_CLASSPATH"])
        env["DEMONSTRATE_CLASSPATH"] = f"{OUT}/run.classpath"
    try:
        subprocess.run([app], env=env, timeout=240, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("   the app did not finish its script")
    try: dump = json.load(open(f"{OUT}/dump.json"))
    except (OSError, ValueError): dump = {}
    check(os.path.isfile(f"{OUT}/sheet.sheet.png"), "a picture of the report sheet: build/report_test/sheet.sheet.png")
    folder = the_report()
    check(folder is not None and dump.get("report") == folder, f"a report was saved where the test said: {folder}")
    check(listing(MINE) == before, "nothing was added to the player's own reports folder")
    if not folder: return
    parts = listing(folder)
    print("   the report's files:", parts, "| decks:", listing(f"{folder}/decks"))
    want = ["bridge.log", "decks", "game.log", "note.txt", "report.json", "state.json", "window.png"]
    check(parts == want, f"the report has every part ({', '.join(want)})")
    r = json.load(open(f"{folder}/report.json"))
    check(r.get("seed") == SEED and dump.get("seed") == SEED, f"the game's seed: {r.get('seed')}")
    check(r.get("note") == NOTE and open(f"{folder}/note.txt").read().strip() == NOTE, "the note, in report.json and note.txt")
    check(bool(r.get("app")) and r["app"] != "unknown" and len(r["app"].split()[0]) >= 7, f"the app's version: {r.get('app')!r}")
    check(r.get("mode") == "commander" and r.get("pileOn") == 100 and "difficulty" in r,
          f"the mode, difficulty and pile-on: {r.get('mode')}, {r.get('difficulty')!r}, {r.get('pileOn')}%")
    decks = r.get("decks", [])
    check(len(decks) == 4 and all(d.get("file") and os.path.getsize(f"{folder}/{d['file']}") > 200 for d in decks),
          f"the four decks, each with its file: {[d['name'] for d in decks]}")
    check(r.get("start", {}).get("seed") == SEED and r["start"].get("t") == "start" and len(r["start"].get("ai", [])) == 3,
          "the start message as it was sent")
    state = json.load(open(f"{folder}/state.json"))
    check(state.get("t") == "state" and state.get("turn") == r.get("turn") and len(state.get("players", [])) == 4,
          f"the last state: turn {state.get('turn')} {state.get('phase')}, as report.json says (turn {r.get('turn')} {r.get('phase')})")
    log = open(f"{folder}/game.log", errors="replace").read().splitlines()
    kinds = {l.split(" ", 3)[2].rstrip(":") for l in log if len(l.split(" ", 3)) > 3}
    check({"TURN", "MULLIGAN", "TABLE", "BOARD"} <= kinds and all(l.split(" ")[1].startswith("T") for l in log),
          f"the game log, {len(log)} lines in deck_games.py's format, with TABLE and BOARD lines: {sorted(kinds)}")
    me = next((p["name"] for p in r.get("players", []) if p.get("me")), "")
    check(any(f"|| {me} | creatures" in l and "(7)" in l.split(f"|| {me} |")[1].split("||")[0] for l in log if " BOARD: " in l),
          "a BOARD line shows my opening hand of seven")
    check(os.path.getsize(f"{folder}/bridge.log") > 0, "the engine's log")
    check(os.path.getsize(f"{folder}/window.png") > 20000, "a picture of the window")


def t_replay():
    print("== report_replay.py: the report's game again on its seed")
    folder = the_report()
    if not folder:
        check(False, "there is a report to play again (run the app part first)"); return
    shutil.rmtree(f"{OUT}/replay", ignore_errors=True)
    p = subprocess.run([sys.executable, "-I", "-u", f"{ROOT}/bridge/report_replay.py", folder, "--turns", "1", "--out", f"{OUT}/replay"],
                       capture_output=True, text=True, timeout=600)
    print("   " + p.stdout.strip().replace("\n", "\n   "))
    if p.returncode: print("   " + p.stderr.strip()[-600:])
    try: res = json.load(open(f"{OUT}/replay/replay.json"))
    except (OSError, ValueError): res = {}
    check(p.returncode == 0 and res.get("seed") == SEED and res.get("turn", 0) >= 1, f"it played again: {res.get('end')}")
    check(res.get("sameOpeningHand") is True, "the same opening hand as in the report")


def t_board():
    print("== report_replay.py --board: the report's last board, set up in a game")
    folder = the_report()
    if not folder:
        check(False, "there is a report to take the board from (run the app part first)"); return
    p = subprocess.run([sys.executable, "-I", f"{ROOT}/bridge/report_replay.py", folder, "--board"], capture_output=True, text=True, timeout=60)
    try: setup = json.loads(p.stdout)
    except ValueError: setup = {}
    lines = setup.get("lines", [])
    check(setup.get("t") == "setup" and any(l.startswith("p3life=") for l in lines), f"{len(lines)} setup lines for four players")
    print("   left out:", len(p.stderr.strip().splitlines()), "things, such as:", p.stderr.strip().splitlines()[:1])
    state = json.load(open(f"{folder}/state.json"))
    me = next(pl for pl in state["players"] if pl["id"] == state["me"])
    want = sorted(c["name"] for c in me["battlefield"] if not c.get("token")), sorted(c["name"].split(" // ")[0] for c in me["hand"])
    r = json.load(open(f"{folder}/report.json"))
    os.environ.setdefault("BRIDGE_STDERR", f"{OUT}/board.stderr")
    b = Bridge()
    try:
        while True:
            m = b.pump(180)
            if m is None or m["t"] == "eof": check(False, "the engine started"); return
            if m["t"] == "ready": break
        decks = [d["sent"] for d in r["decks"]]
        b.send({"t": "start", "human": decks[0], "ai": decks[1:], "seed": SEED})
        end = time.time() + 120
        while time.time() < end:
            b.pump(0.3)
            s = b.state
            if s and s["prompt"]["okEnabled"] and s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and not s["stack"]: break
            if s and b.q.empty() and s["prompt"]["okEnabled"]: b.send({"t": "ok"}); time.sleep(0.2)
        b.send(setup)
        end = time.time() + 10
        while time.time() < end: b.pump(0.3)
        mine = next(pl for pl in b.state["players"] if pl["id"] == b.state["me"])
        got = sorted(c["name"] for c in mine["battlefield"]), sorted(c["name"].split(" // ")[0] for c in mine["hand"])
        print(f"   my board: {got[0]}; my hand: {len(got[1])} cards; turn {b.state['turn']}, life {[pl['life'] for pl in b.state['players']]}")
        check(got == want, "my battlefield and hand are the report's")
        check(b.state["turn"] == state["turn"] and [pl["life"] for pl in b.state["players"]] == [pl["life"] for pl in state["players"]],
              "the turn and every player's life are the report's")
    finally:
        b.proc.kill()


TESTS = {"app": t_app, "replay": t_replay, "board": t_board}
if __name__ == "__main__":
    for name in sys.argv[1:] or list(TESTS):
        TESTS[name]()
    print(f"{check.failed} failed")
    sys.stdout.flush()
    os._exit(1 if check.failed else 0)
