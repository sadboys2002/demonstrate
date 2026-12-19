#!/usr/bin/env python3
"""Plays the game of a report again, or prints its last board ("Report a problem" in the app, GameJournal.swift).

usage: report_replay.py REPORT [--turns N] [--out DIR]     play it again on its seed, a human who only passes
       report_replay.py REPORT --board                     the last board as lines for the bridge's "setup" hook
       report_replay.py REPORT --info                      what the report says, and nothing else

REPORT is a report's folder (~/Library/Application Support/Demonstrate/reports/<date-time>), or "latest".

Playing it again sends the report's own start message (seed, difficulty, pile-on, Planechase) with the decks read
from the report's copies, so the deal and the engine's dice are the game's. The human seat only passes, so the game
follows the reported one for as long as the player had done nothing but pass (the opening hands always match, and
this script says so); from the player's first play on it is the same deal and another game. It stops after turn N
(default: the turn of the report) and leaves replay.log (the game log, as deck_games.py writes one), replay.stderr
(the engine's log) and replay.json in DIR (default build/report_replay/<report's name>).

--board prints the last state as a board for the "setup" test hook (README, "Test hooks"): each player's life,
battlefield (tapped, counters), hand where the report could see it, graveyard, exile and command zone, the turn and
whose it is. It is a starting point, not the game: tokens, attachments, what was on the stack, library order and
anything a card remembered are left out, and the lines say what was dropped. Draft games have no replay here."""
import argparse, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.expanduser("~/Library/Application Support/Demonstrate/reports")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def load(folder):
    if folder == "latest":
        names = sorted(n for n in os.listdir(REPORTS) if os.path.isfile(f"{REPORTS}/{n}/report.json")) if os.path.isdir(REPORTS) else []
        if not names: raise SystemExit(f"no reports in {REPORTS}")
        folder = f"{REPORTS}/{names[-1]}"
    folder = os.path.abspath(folder)
    try:
        return folder, json.load(open(f"{folder}/report.json"))
    except (OSError, ValueError) as ex:
        raise SystemExit(f"not a report: {folder} ({ex})")


def info(folder, r):
    print(f"report {folder}")
    print(f"  app {r.get('app')}{' (standalone app)' if r.get('packaged') else ''}, saved {r.get('date')}")
    print(f"  {r.get('mode')} game, seed {r.get('seed')}, difficulty {r.get('difficulty') or 'not set'}, pile-on {r.get('pileOn')}%"
          + (", Planechase" if r.get("planechase") else ""))
    for d in r.get("decks", []):
        print(f"  seat {d['seat']}: {d['name']}" + ("" if d.get("file") else "  (no copy of the deck in the report)"))
    print(f"  turn {r.get('turn')} {r.get('phase')}, prompt {r.get('prompt')!r}" + (", game over" if r.get("gameOver") else ""))
    for q in r.get("questions", []): print(f"  question up: {q['kind']} {q['title']!r} {q['message'][:100]!r}")
    if r.get("crash"): print("  engine error:", r["crash"].replace("\n", " | ")[:300])
    print("  note:", r.get("note") or "(none)")


def start_command(folder, r):
    """The report's start message, with each deck read from the report's own copy where it has one."""
    cmd = dict(r.get("start") or {})
    if "human" not in cmd: raise SystemExit("this report's game was not a Commander game: nothing to play again here")
    decks = [d for d in sorted(r.get("decks", []), key=lambda d: d["seat"])]
    paths = [f"{folder}/{d['file']}" if d.get("file") else d["sent"] for d in decks]
    if len(paths) == 4: cmd["human"], cmd["ai"] = paths[0], paths[1:]
    return cmd


def first_hand(log_lines, name):
    """The player's first full hand in a game log's BOARD lines."""
    for line in log_lines:
        m = re.search(r" BOARD: .*?\|\| " + re.escape(name) + r" \| creatures [^|]*\| hand ([^|]*) \(7\)", line)
        if m: return sorted(m.group(1).split("; "))
    return None


def replay(folder, r, turns, out):
    from combat_test import Bridge
    from deck_games import board_line, table_line, default_answer
    os.makedirs(out, exist_ok=True)
    os.environ["BRIDGE_STDERR"] = f"{out}/replay.stderr"
    cmd = start_command(folder, r)
    b = Bridge()
    b.ask_handler = default_answer
    res = {"seed": r.get("seed"), "end": None, "turn": 0, "winner": None}
    try:
        while True:
            m = b.pump(180)
            if m is None or m["t"] == "eof": raise SystemExit(f"the engine did not start; see {out}/replay.stderr")
            if m["t"] == "ready": break
        b.send(cmd)
        t0 = time.time(); last_msg = t0; last_act = 0; last_table = last_board = None; lines = []
        with open(f"{out}/replay.log", "w", buffering=1) as logf:
            def w(turn, text):
                lines.append(f"{int(time.time() - t0)} T{turn} {text}"); logf.write(lines[-1] + "\n")
            while True:
                m = b.pump(0.3)
                s = b.state
                if m is None:
                    if time.time() - last_msg > 120: res["end"] = "STALL"; break
                else:
                    last_msg = time.time()
                    if m["t"] == "eof": res["end"] = "ENGINE EXITED"; break
                    if m["t"] == "state":
                        res["turn"] = max(res["turn"], m["turn"])
                        for e in m["log"]: w(m["turn"], f"{e['type']}: " + e["text"].replace("\n", " "))
                        table = table_line(m["players"])
                        if table != last_table: w(m["turn"], "TABLE: " + table)
                        last_table = table
                        board = board_line(m)
                        if board != last_board: w(m["turn"], "BOARD: " + board)
                        last_board = board
                        if m["turn"] > turns: res["end"] = f"stopped after turn {turns}"; break
                    elif m["t"] == "gameOver":
                        res["end"] = "over"; res["winner"] = m.get("winner"); break
                if s and time.time() - last_act > 0.25 and b.q.empty():
                    p = s["prompt"]; act = None
                    if p["okEnabled"]: act = {"t": "ok"}
                    elif p["selectablePlayers"]: act = {"t": "player", "id": s["me"]}
                    else:
                        ids = [i for i in p["selectableCards"] if i not in p["chosen"]]
                        if ids: act = {"t": "card", "id": ids[0]}
                        elif p["cancelEnabled"] and not p["selectableStack"] and "pay" in p["message"].lower(): act = {"t": "cancel"}
                    if act: b.send(act); last_act = time.time()
    finally:
        b.proc.kill()
    me = next((p["name"] for p in r.get("players", []) if p.get("me")), None)
    try: theirs = first_hand(open(f"{folder}/game.log", errors="replace"), me) if me else None
    except OSError: theirs = None
    mine = first_hand(lines, me) if me else None
    res["sameOpeningHand"] = bool(mine) and mine == theirs
    json.dump(res, open(f"{out}/replay.json", "w"), indent=1)
    print(f"played again on seed {r.get('seed')}: {res['end']}, turn {res['turn']}" + (f", winner {res['winner']}" if res["winner"] else ""))
    print("  opening hand: " + ("the same as in the report" if res["sameOpeningHand"] else f"NOT the report's (report {theirs}, now {mine})"))
    print(f"  {out}/replay.log, replay.stderr, replay.json")
    return res


def board(folder, r):
    """The last state as "setup" lines, and what could not be carried over."""
    try: s = json.load(open(f"{folder}/state.json"))
    except (OSError, ValueError) as ex: raise SystemExit(f"no last state in the report ({ex})")
    dropped = []
    def cards(i, zone, cs, flags=False):
        out = []
        for c in cs:
            if c.get("token"): dropped.append(f"p{i} {zone}: token {c['name']}"); continue
            if c.get("faceDown"): dropped.append(f"p{i} {zone}: a face-down card"); continue
            name = c["name"].split(" // ")[0] if zone != "battlefield" else c["name"]
            if flags:
                if c.get("tapped"): name += "|Tapped"
                if c.get("sick"): name += "|SummonSick"
                if c.get("counters"): name += "|Counters:" + ",".join(f"{k.upper().replace(' ', '_')}={v}" for k, v in c["counters"].items())
                if c.get("attachedTo") is not None: dropped.append(f"p{i} battlefield: {c['name']} was attached to another permanent")
            out.append(name)
        return ";".join(out)
    order = [p for p in s["players"] if p["id"] == s.get("me")] + [p for p in s["players"] if p["id"] != s.get("me")]
    index = {p["id"]: i for i, p in enumerate(order)}
    lines = [f"turn={s['turn']}", f"activeplayer=p{index.get(s.get('activePlayer'), 0)}", f"activephase={s.get('phase') or 'MAIN1'}"]
    for i, p in enumerate(order):
        lines.append(f"p{i}life={p['life']}")
        lines.append(f"p{i}battlefield=" + cards(i, "battlefield", p["battlefield"], flags=True))
        if len(p["hand"]) == p["handCount"]: lines.append(f"p{i}hand=" + cards(i, "hand", p["hand"]))
        else:
            lines.append(f"p{i}hand="); dropped.append(f"p{i} hand: {p['handCount']} cards the report could not see")
        lines.append(f"p{i}graveyard=" + cards(i, "graveyard", p["graveyard"]))
        lines.append(f"p{i}exile=" + cards(i, "exile", p["exile"]))
        commanders = {c["name"] for c in p.get("commanders", [])}
        lines.append(f"p{i}command=" + ";".join(c["name"] for c in p["command"] if c["name"] in commanders))
        if p.get("counters", {}).get("Poison"): lines.append(f"p{i}counters=POISON={p['counters']['Poison']}")
        if p["lost"]: dropped.append(f"p{i} ({p['name']}) was already out of the game")
        lines.append(f"p{i}library=" + ";".join(["Wastes"] * 30))
        dropped.append(f"p{i} library: {p['libraryCount']} cards, replaced by 30 Wastes")
    if s.get("stack"): dropped.append(f"the stack: {len(s['stack'])} item(s), top first: " + "; ".join(str(x.get('sourceName')) for x in s["stack"]))
    return lines, dropped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report"); ap.add_argument("--turns", type=int); ap.add_argument("--out")
    ap.add_argument("--board", action="store_true"); ap.add_argument("--info", action="store_true")
    a = ap.parse_args()
    folder, r = load(a.report)
    if a.board:
        lines, dropped = board(folder, r)
        print(json.dumps({"t": "setup", "lines": lines, "seed": r.get("seed"), "pileOn": r.get("pileOn", 100)}))
        for d in dropped: print("left out:", d, file=sys.stderr)
        return
    info(folder, r)
    if a.info: return
    replay(folder, r, a.turns if a.turns is not None else int(r.get("turn") or 0),
           a.out or f"{ROOT}/build/report_replay/{os.path.basename(folder)}")


if __name__ == "__main__":
    main()
