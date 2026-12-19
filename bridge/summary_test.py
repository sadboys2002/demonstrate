#!/usr/bin/env python3
"""The per-game summary of the player's deck (GameSummary.swift): drives the built app and checks the summary it
saves against the game's own log, taken from a report of the same game (GameJournal.swift).
  lost   a whole seeded game (seed 7001, Easy), the player's seat played by the script's autoplay (it plays what the
         hand allows and never attacks, so it loses): the summary is shown on Game over (a picture) and saved as JSON
         with a page beside it; its turn, result, spells and commander casts, lands played, final life and damage
         taken are counted again from the log, and its sums add up. About ten minutes.
  won    a fixed board where one spell ends the game for the three opponents: the summary says won, with that spell,
         its mana and the damage it dealt. About a minute.
Everything goes to build/summary_test; nothing goes to the player's own summaries or reports.
usage: summary_test.py [lost | won]   (default: both)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP; BRIDGE_CLASSPATH runs another
bridge build."""
import json, os, re, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/summary_test"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check
SUPPORT = os.path.expanduser("~/Library/Application Support/Demonstrate")
SEED = 7001


def listing(folder):
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def run(name, steps, timeout, **env):
    """Runs the app on these script steps with its records in build/summary_test/<name>; returns (dump, summary,
    report folder), each None where it is missing."""
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)")
        return None, None, None
    folder = f"{OUT}/{name}"
    shutil.rmtree(folder, ignore_errors=True); os.makedirs(folder)
    before = listing(f"{SUPPORT}/summaries"), listing(f"{SUPPORT}/reports")
    with open(f"{folder}/script.jsonl", "w") as f: f.write("\n".join(json.dumps(s) for s in steps))
    e = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_SEED=str(SEED), DEMONSTRATE_DIFFICULTY="easy",
             DEMONSTRATE_REPORTS=f"{folder}/records", DEMONSTRATE_SCRIPT=f"{folder}/script.jsonl", DEMONSTRATE_EMOTES="off", **env)
    if os.environ.get("BRIDGE_CLASSPATH"):
        with open(f"{folder}/run.classpath", "w") as f: f.write(os.environ["BRIDGE_CLASSPATH"])
        e["DEMONSTRATE_CLASSPATH"] = f"{folder}/run.classpath"
    try:
        subprocess.run([app], env=e, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("   the app did not finish its script")
    check((listing(f"{SUPPORT}/summaries"), listing(f"{SUPPORT}/reports")) == before, "nothing was added to the player's own summaries or reports")
    try: dump = json.load(open(f"{folder}/dump.json"))
    except (OSError, ValueError): dump = {}
    files = listing(f"{folder}/records/summaries")
    check(len(files) == 2 and files[0].endswith(".html") and files[1].endswith(".json") and files[0][:-5] == files[1][:-5],
          f"one summary was saved, as JSON with a page beside it: {files}")
    summary = None
    if dump.get("summary") and os.path.isfile(dump["summary"]):
        summary = json.load(open(dump["summary"]))
        page = open(dump["summary"][:-5] + ".html").read()
        check(page.startswith("<!DOCTYPE html>") and "<svg" in page and "Life over the game" in page and page.rstrip().endswith("</html>"),
              f"the page is a whole page with the life chart ({len(page)} characters)")
    report = dump.get("report") if dump.get("report") and os.path.isdir(dump.get("report")) else None
    return dump, summary, report


def log_lines(report):
    out = []
    for line in open(f"{report}/game.log", errors="replace"):
        m = re.match(r"(\d+) T(-?\d+) (\w+): (.*)", line.rstrip("\n"))
        if m: out.append((int(m.group(2)), m.group(3), m.group(4)))
    return out


def sums(s):
    """What must hold inside any summary."""
    check(s["manaSpent"] == sum(x["mana"] for x in s["spells"]) == sum(k["mana"] for k in s["kinds"]) == sum(t["spent"] for t in s["mana"]),
          f"mana spent adds up three ways: {s['manaSpent']} over the spells, the kinds and the turns")
    check(sum(k["spells"] for k in s["kinds"]) == len(s["spells"]) == sum(t["spells"] for t in s["mana"]), f"so do the spells: {len(s['spells'])}")
    check(all(len(p["life"]) == len(s["players"]) for p in s["life"]) and [p["turn"] for p in s["life"]] == sorted({p["turn"] for p in s["life"]}),
          f"life is there for every player on each of {len(s['life'])} turns, in order")


def t_lost():
    print("== lost: a whole seeded game, its summary against its log")
    then = [{"sleep": 1}, {"snapshot": f"{OUT}/lost.png"}, {"report": "summary_test: the game that was summed up"}, {"sleep": 1},
            {"dump": f"{OUT}/lost/dump.json"}]
    dump, s, report = run("lost", [{"autoplay": f"{OUT}/lost/pictures", "every": 1000, "then": then}], 1500)
    check(os.path.isfile(f"{OUT}/lost.png"), "a picture of Game over with the summary: build/summary_test/lost.png")
    if not s or not report:
        check(False, "the game ended with a summary and a report of it"); return
    log = log_lines(report)
    me = next(p for p in s["players"] if p["me"])
    print(f"   {s['deck']}: {s['result']} on turn {s['turns']}, {s['myTurns']} turns of my own; {s['outcome']}")
    print(f"   {len(s['spells'])} spells for {s['manaSpent']} mana: " + ", ".join(f"{k['spells']} {k['kind']} ({k['mana']})" for k in s["kinds"]))
    print(f"   never played: {[c['name'] for c in s['neverPlayed']]}; damage taken: {[(d['name'], d['amount']) for d in s['damageTakenByPlayer']]}")
    check(s["seed"] == SEED and s["mode"] == "commander" and s["difficulty"] == "easy" and s["pileOn"] == 100 and s["finished"],
          "the game's seed, mode, difficulty and pile-on")
    check(s["turns"] == max(t for t, _, _ in log) == dump.get("turn"), f"the turn it ended on: {s['turns']}, the log's last turn")
    check(s["result"] == "lost" and me["outOnTurn"] is not None and not me["won"] and s["outcome"],
          f"I lost, out on turn {me.get('outOnTurn')}: {s['outcome']!r}")
    winner = dump.get("winner")
    check([p["name"] for p in s["players"] if p["won"]] == [winner], f"the winner is the game's: {winner}")
    casts = [text for _, kind, text in log if kind == "STACK_ADD" and text.startswith("You cast ")]
    check(len(s["spells"]) == len(casts) and all(any(c.startswith("You cast " + x["name"]) for c in casts) for x in s["spells"]),
          f"spells cast: {len(s['spells'])}, the log's \"You cast\" lines: {len(casts)}")
    for c in s["commanders"]:
        n = sum(1 for x in casts if x[len("You cast "):].startswith(c["name"]))
        check(c["casts"] == n, f"{c['name']} cast {c['casts']} times, the log's: {n}")
        mine = [x["mana"] for x in s["spells"] if x["commander"] and x["name"] == c["name"]]
        check(mine == [mine[0] + 2 * i for i in range(len(mine))] if mine else True, f"its cost rises by two each time: {mine}")
    lands = sum(1 for _, kind, text in log if kind == "LAND" and text.startswith("You played "))
    check(s["landsPlayed"] == lands, f"lands played: {s['landsPlayed']}, the log's: {lands}")
    table = [text for _, kind, text in log if kind == "TABLE"][-1]
    life = int(re.search(r"(?:^|\|\| )You \| life (-?\d+)", table).group(1))
    check(me["finalLife"] == life == s["life"][-1]["life"][s["players"].index(me)], f"my final life: {me['finalLife']}, the log's last table: {life}")
    taken = sum(int(m.group(1)) for _, kind, text in log if kind == "DAMAGE" for m in [re.match(r".+ deals (\d+) (?:combat|non-combat) damage to You\.?$", text)] if m)
    check(sum(d["amount"] for d in s["damageTakenByPlayer"]) == taken, f"damage I took: {taken}, the log's DAMAGE lines to me")
    hands = [m.group(1).split("; ") for _, kind, text in log if kind == "BOARD" for m in [re.search(r"(?:^|\|\| )You \| creatures [^|]*\| hand ([^|]*) \(\d+\)", text)] if m and m.group(1) != "?"]
    seen = {c for h in hands for c in h}
    check(all(c["name"] in seen for c in s["neverPlayed"]) and sorted(c["name"] for c in s["neverPlayed"] if c["inHand"]) == sorted(c for c in hands[-1] if c),
          f"the never-played cards were in my hand in the log; those still in hand are its last hand: {hands[-1]}")
    sums(s)


def t_won():
    print("== won: a board where one spell ends the game")
    board = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "p0life=40", "p1life=1", "p2life=1", "p3life=1",
             "p0battlefield=Mountain;Mountain", "p0hand=Flame Rift", "p1battlefield=", "p1hand=", "p2battlefield=", "p2hand=",
             "p3battlefield=", "p3hand="] + ["p%dlibrary=" % i + ";".join(["Mountain"] * 30) for i in range(4)]
    steps = [{"setup": board, "ai": "rules"}, {"sleep": 1}, {"card": "Flame Rift"}, {"sleep": 2}, {"ok": True}, {"sleep": 2}, {"ok": True},
             {"sleep": 4}, {"snapshot": f"{OUT}/won.png"}, {"report": "summary_test: the board that was won"}, {"sleep": 1},
             {"dump": f"{OUT}/won/dump.json"}, {"quit": True}]
    dump, s, report = run("won", steps, 240)
    check(dump is not None and dump.get("gameOver") is True, "the game is over")
    check(os.path.isfile(f"{OUT}/won.png"), "a picture of Game over with the summary: build/summary_test/won.png")
    if not s:
        check(False, "the game ended with a summary"); return
    print(f"   {s['result']} on turn {s['turns']}: {s['outcome']}; spells {[(x['name'], x['kind'], x['mana']) for x in s['spells']]}; "
          f"dealt {[(d['name'], d['amount']) for d in s['damageDealt']]}; took {[(d['name'], d['amount']) for d in s['damageTakenByPlayer']]}")
    me = next(p for p in s["players"] if p["me"])
    check(s["result"] == "won" and me["won"] and me.get("outOnTurn") is None, "I won")
    check(all(p.get("outOnTurn") == s["turns"] and p["lossReason"] == "life" for p in s["players"] if not p["me"]), "the three opponents went out on that turn, to life")
    flame = [x for x in s["spells"] if x["name"] == "Flame Rift"]
    check(len(flame) == 1 and flame[0]["kind"] == "sorcery" and flame[0]["mana"] == 2, "Flame Rift is there once: a sorcery for 2 mana")
    check(sorted(d["amount"] for d in s["damageDealt"]) == [4, 4, 4], "it dealt 4 to each opponent")
    check(s["damageTakenByPlayer"] == [{"name": "your own cards", "amount": 4}] and me["finalLife"] == 36, "and 4 to me, from my own card: 36 life left")
    sums(s)


TESTS = {"lost": t_lost, "won": t_won}
if __name__ == "__main__":
    for name in sys.argv[1:] or list(TESTS):
        TESTS[name]()
    print(f"{check.failed} failed")
    sys.exit(1 if check.failed else 0)
