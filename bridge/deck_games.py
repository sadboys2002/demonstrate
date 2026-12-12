#!/usr/bin/env python3
"""Plays whole Commander games through the bridge with chosen decks and reports on each one.

usage: deck_games.py [-n GAMES] [--mode ai|pass] [--seed S] [--jobs J] [--out DIR] [--timeout SEC] [DECK ...]

  DECK    up to four decks, first seat first: a file in decks/ (with or without ".dck"), a path to a .dck,
          the name of a bundled precon, or "random". Seats left over get random precons, picked by the seed.
  --mode  ai    four AIs play, nobody is asked anything (default)
          pass  the first seat is the human of the app, played by a script that only passes and takes
                the default answer to every question: this is the path the app itself uses
  -n      how many games; game k uses seed S+k (default 1 game, seed 1)
  --jobs  games run at once, each in its own engine (about 4 GB each; default 1)

For every game it prints the winner, the turn count, how each player went out (Forge's own loss reason, and
the card when a card won or lost the game), the AI look-ahead errors in that game's engine log, and anything
the bridge or the script could not answer. It also prints the tags of every deck at the table (see
Classifier.java). Each game leaves gSEED.json (the same facts), gSEED.log (the game log) and gSEED.stderr
(the engine log, what the app writes to engine/bridge.log) in the output folder."""
import argparse, collections, json, os, queue, random, re, subprocess, sys, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG_ORDER = ["alt-win", "self-loss", "cant-lose", "opponents-cant-win", "cant-win", "opponents-cant-lose",
             "poison", "energy", "mana-doesnt-empty", "infinite-combo"]
REASONS = {"life": "life reached 0", "poison": "ten poison counters", "commanderDamage": "21 commander damage",
           "decking": "drew from an empty library", "conceded": "conceded", "effect": "a card said so",
           "opponentWon": "an opponent won by a card", "draw": "draw"}


def resolve(name):
    """A deck argument as the bridge wants it: an absolute path, or a precon's name."""
    if name == "random": return None
    for p in (name, name + ".dck", f"{ROOT}/decks/{name}", f"{ROOT}/decks/{name}.dck"):
        if os.path.isfile(p): return os.path.abspath(p)
    return name[:-4] if name.endswith(".dck") else name


# ---------------------------------------------------------------------------------------------- one game

def default_answer(m):
    k = m["kind"]
    if k == "choose": return list(range(max(0, m["min"])))
    if k == "confirm": return m["default"]
    if k in ("order", "arrange"): return list(range(len(m["items"])))
    if k == "input": return m.get("initial")
    return None


def table_line(players):
    """One player after another, in seat order: name, life, poison counters, cards in library, differently named
    Gates with a "+" when Maze's End is in play, the most commander damage taken from one commander, "out" if lost."""
    parts = []
    for p in players:
        bf = p["battlefield"]
        gates = len({c["name"] for c in bf if "Gate" in (c.get("type") or "").split("—")[-1].split()})
        maze = "+" if any(c["name"] == "Maze's End" for c in bf) else ""
        cmd = max(list((p.get("commanderDamage") or {}).values()) + [0])
        parts.append(f"{p['name']} | life {p['life']} poison {(p.get('counters') or {}).get('Poison', 0)} library {p['libraryCount']} "
                     f"gates {gates}{maze} cmd {cmd}" + (" out" if p["lost"] else ""))
    return " || ".join(parts)


def has_kw(c, kw):
    return bool(re.search(r"(^|\n|, )" + kw + r"(,|\n|$| \(| [A-Z{0-9])", c.get("text") or "", re.I))


def board_line(m):
    """The phase, then one player after another: creatures (power/toughness, then f flying, r reach, v vigilance,
    d defender, x trample, n menace, t tapped, a attacking), the hand where the bridge may see it ("?" where not, then the count), and
    lands, untapped lands and untapped permanents that make mana. For death_stats.py."""
    parts = [str(m["phase"])]
    for p in m["players"]:
        if p["lost"]: continue
        bf = p["battlefield"]; cr = []
        for c in bf:
            if not c.get("creature"): continue
            fl = "".join(" " + k for k, on in (("f", has_kw(c, "Flying")), ("r", has_kw(c, "Reach")), ("v", has_kw(c, "Vigilance")),
                                               ("d", has_kw(c, "Defender")), ("x", has_kw(c, "Trample")), ("n", has_kw(c, "Menace")),
                                               ("t", c["tapped"]), ("a", c.get("attacking"))) if on)
            cr.append(f"{c['name']} {c.get('power', 0)}/{c.get('toughness', 0)}{fl}")
        hand = "; ".join(c["name"] for c in p["hand"]) if len(p["hand"]) == p["handCount"] else "?"
        lands = [c for c in bf if c.get("land")]
        mana = sum(1 for c in bf if not c["tapped"] and (c.get("land") or re.search(r"\{T\}[^\n]*: Add ", c.get("text") or ""))
                   and not (c.get("creature") and c.get("sick")))
        parts.append(f"{p['name']} | creatures {'; '.join(cr)} | hand {hand} ({p['handCount']}) | lands {len(lands)} untapped "
                     f"{sum(1 for c in lands if not c['tapped'])} mana {mana}")
    return " || ".join(parts)


def play(seed, mode, decks, out, timeout):
    err = f"{out}/g{seed}.stderr"
    cp = os.environ.get("BRIDGE_CLASSPATH") or open(f"{ROOT}/bridge/build/run.classpath").read().strip()
    proc = subprocess.Popen(
        [f"{ROOT}/tools/jdk/Contents/Home/bin/java", "-Xmx4g", "-cp", cp, "demonstrate.bridge.Main", "--assets", f"{ROOT}/engine/"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(err, "w"), text=True, bufsize=1, cwd=f"{ROOT}/engine")
    q = queue.Queue()

    def read():
        for line in proc.stdout: q.put(json.loads(line))
        q.put({"t": "eof"})
    threading.Thread(target=read, daemon=True).start()

    def send(o):
        proc.stdin.write(json.dumps(o) + "\n"); proc.stdin.flush()

    def get(wait):
        try: return q.get(timeout=wait)
        except queue.Empty: return None

    res = {"seed": seed, "mode": mode, "end": None, "winner": None, "turn": 0, "players": [], "problems": [],
           "asks": 0, "tags": {}, "outcomeLog": []}
    problems = res["problems"]
    try:
        m = None
        while not (m and m["t"] == "ready"):
            m = get(180)
            if m is None or m["t"] == "eof": raise RuntimeError("the engine did not start; see " + err)
        rnd = random.Random(seed)
        decks = [d if d else rnd.choice(m["decks"]) for d in decks + [None] * (4 - len(decks))]
        res["decks"] = decks
        send({"t": "classify", "decks": decks})
        send({"t": "start", "human": decks[0], "ai": decks[1:4], "seed": seed, "humanAi": mode == "ai"})

        logf = open(f"{out}/g{seed}.log", "w", buffering=1)
        t0 = time.time(); last_msg = t0; last_act = 0; state = None; lost_turn = {}; last_pools = {}; last_phase = None; last_table = None; last_board = None
        quiet = 60 if mode == "pass" else 240   # an AI may think for a while with nothing to report
        while True:
            if time.time() - t0 > timeout:
                res["end"] = "TIMEOUT"; break
            m = get(0.3)
            if m is None:
                if time.time() - last_msg > quiet:
                    res["end"] = "STALL"
                    if state:
                        p = state["prompt"]
                        problems.append("stalled at turn %d %s, priority %s, prompt %r (ok %s, cancel %s), stack %s" % (
                            state["turn"], state["phase"], [x["name"] for x in state["players"] if x["hasPriority"]],
                            p["message"][:200], p["okEnabled"], p["cancelEnabled"], [str(x)[:80] for x in state["stack"]][:3]))
                    break
            else:
                last_msg = time.time(); t = m["t"]
                if t == "eof":
                    res["end"] = "ENGINE EXITED"; break
                if t == "tags":
                    for d in m["decks"]: res["tags"][d["deck"]] = d
                elif t == "state":
                    state = m; res["turn"] = max(res["turn"], m["turn"])
                    for e in m["log"]: logf.write(f"{int(time.time() - t0)} T{m['turn']} {e['type']}: {e['text']}\n")
                    pools = {x["name"]: x["mana"] for x in m["players"] if x.get("mana")}
                    if pools != last_pools or (pools and m["phase"] != last_phase):   # floating mana, as each step sees it
                        logf.write(f"{int(time.time() - t0)} T{m['turn']} POOL: {m['phase']}: " + ("; ".join(
                            n + " " + "".join(f"{{{c}}}x{k}" for c, k in v.items()) for n, v in pools.items()) or "empty") + "\n")
                    last_pools = pools; last_phase = m["phase"]
                    table = table_line(m["players"])      # how far each player is from losing, for table_stats.py
                    if table != last_table: logf.write(f"{int(time.time() - t0)} T{m['turn']} TABLE: {table}\n")
                    last_table = table
                    board = board_line(m)                 # who had what in play and in hand, for death_stats.py
                    if board != last_board: logf.write(f"{int(time.time() - t0)} T{m['turn']} BOARD: {board}\n")
                    last_board = board
                    res["outcomeLog"] += [e["text"] for e in m["log"] if e["type"] == "GAME_OUTCOME"]
                    for p in m["players"]:
                        if p["lost"]: lost_turn.setdefault(p["id"], m["turn"])
                elif t == "ask":
                    res["asks"] += 1
                    if mode == "ai":   # nobody is playing: a question here has nobody to answer it
                        problems.append("asked with no human in the game: %s %r %r" % (m["kind"], m.get("title"), (m.get("message") or "")[:120]))
                    send({"t": "answer", "id": m["id"], "value": default_answer(m)})
                elif t == "crash":
                    problems.append("engine crash: " + m["message"].replace("\n", " | ")[:400])
                elif t == "error" or (t == "notice" and m.get("kind") == "error"):
                    problems.append("engine error: " + str(m.get("message"))[:300])
                elif t == "gameOver":
                    res["end"] = "over"; res["winner"] = m.get("winner")
                    end = time.time() + 1.5   # the last snapshot, with everybody's outcome, may follow the event
                    while time.time() < end:
                        x = get(0.2)
                        # (after a draw an all-AI match goes straight on to another game: keep to the one that ended)
                        if x and x["t"] == "state" and x["gameOver"]: state = x
                    break
            if mode == "pass" and state and time.time() - last_act > 0.25 and q.empty():
                p = state["prompt"]; act = None
                if p["okEnabled"]: act = {"t": "ok"}
                elif p["selectablePlayers"]: act = {"t": "player", "id": state["me"]}
                else:
                    ids = [i for i in p["selectableCards"] if i not in p["chosen"]]
                    if ids: act = {"t": "card", "id": ids[0]}
                    elif p["cancelEnabled"] and not p["selectableStack"] and "pay" in p["message"].lower(): act = {"t": "cancel"}
                if act: send(act); last_act = time.time()
        logf.close()
        res["seconds"] = int(time.time() - t0)
        if state:
            for i, p in enumerate(state["players"]):
                res["players"].append({
                    "name": p["name"], "deck": None, "life": p["life"], "counters": p.get("counters"),
                    "won": bool(p.get("won")), "winSource": p.get("winSource"), "lost": p["lost"],
                    "lossReason": p.get("lossReason"), "lossSource": p.get("lossSource"), "lostOnTurn": lost_turn.get(p["id"])})
    except Exception as ex:
        res["end"] = res["end"] or "RUNNER ERROR"; problems.append(f"{type(ex).__name__}: {ex}")
    finally:
        proc.kill()
    res.update(scan_engine_log(err))
    with open(f"{out}/g{seed}.json", "w") as f: json.dump(res, f, indent=1)
    return res


def scan_engine_log(path):
    """Counts what the engine log says went wrong. The AI's look-ahead copies the game and plays ahead on the copy;
    "Couldn't map" is a card it could not copy, "rollout failed" a simulated turn that threw."""
    kinds = collections.Counter(); samples = {}; unknown = []
    try: lines = open(path, errors="replace").read().split("\n")
    except OSError: return {"lookahead": {}, "engineErrors": {}}
    for i, l in enumerate(lines):
        key = None
        if "rollout failed" in l: key = "lookahead: rollout failed: " + re.sub(r"\d+", "N", l.split("instead:")[-1].strip())[:140]
        elif "Couldn't map" in l: key = "lookahead: couldn't map " + re.sub(r"[\d/()]+", "", l.split("Couldn't map")[-1]).strip()[:80]
        elif l.startswith("[forge bug report]"): key = "bug report: " + (lines[i + 1] if i + 1 < len(lines) else "")[:160]
        elif l.startswith("Uncaught exception"): key = "uncaught: " + (lines[i + 1] if i + 1 < len(lines) else "")[:160]
        elif l.startswith("[bridge]"): key = l[:160]
        elif l.startswith("AI Attack declaration repaired"): key = "the AI left out a creature that had to attack (Forge added it to the AI's attack)"
        elif l.startswith("AI Attack declaration invalid"): key = "the AI declared an attack the rules do not allow (Forge fell back to another)"
        elif re.match(r"^(Exception in thread|[\w.]+(Exception|Error)\b)", l): key = "exception: " + re.sub(r"\d+", "N", l)[:160]
        if key: kinds[key] += 1
    look = {k: v for k, v in kinds.items() if k.startswith("lookahead")}
    other = {k: v for k, v in kinds.items() if not k.startswith("lookahead")}
    return {"lookahead": look, "engineErrors": other}


# ---------------------------------------------------------------------------------------------- report

def deck_label(d):
    return os.path.basename(d)[:-4] if d.endswith(".dck") else d


def report(res, out=sys.stdout):
    w = lambda s="": print(s, file=out)
    w(f"game {res['seed']} ({res['mode']}): {res['end']}, " + (f"winner {res['winner']}" if res["winner"] else "no winner")
      + f", {res['turn']} turns, {res.get('seconds', '?')}s")
    decks = res.get("decks") or []
    for i, p in enumerate(res["players"]):
        deck = deck_label(decks[i]) if i < len(decks) else "?"
        if p["won"]: how = "WON" + (f" by {p['winSource']}" if p["winSource"] else " as the last player left")
        elif p["lossReason"] == "draw": how = "draw"
        elif p["lost"] or p["lossReason"]:
            how = "lost on turn %s: %s" % (p["lostOnTurn"] or "?", REASONS.get(p["lossReason"], p["lossReason"] or "no reason given"))
            if p["lossSource"]: how += f" ({p['lossSource']})"
        else: how = "still in the game"
        extra = ", ".join(f"{k} {v}" for k, v in (p["counters"] or {}).items()) if isinstance(p["counters"], dict) else ""
        w(f"   seat {i + 1} {p['name']} [{deck}] life {p['life']}{', ' + extra if extra else ''}: {how}")
    if any(not p["won"] and not p["lossReason"] for p in res["players"]) or not res["players"]:
        for l in res.get("outcomeLog", []): w("   log: " + l)   # the snapshot gave no reason: Forge's own words
    look = res.get("lookahead") or {}
    w("   AI look-ahead errors: " + (str(sum(look.values())) if look else "none"))
    for k, v in sorted(look.items(), key=lambda kv: -kv[1])[:6]: w(f"      {v:5d} x {k}")
    other = res.get("engineErrors") or {}
    if other:
        w(f"   other engine errors: {sum(other.values())}")
        for k, v in sorted(other.items(), key=lambda kv: -kv[1])[:6]: w(f"      {v:5d} x {k}")
    w("   unanswered or failed: " + ("none" if not res["problems"] else ""))
    for p in res["problems"][:8]: w("      " + p)
    if res["mode"] == "pass": w(f"   questions answered with the default: {res['asks']}")


def report_tags(results, out=sys.stdout):
    seen = {}
    for r in results:
        for d, t in r.get("tags", {}).items(): seen.setdefault(d, t)
    print("deck tags", file=out)
    for d, t in seen.items():
        print(f"   {deck_label(d)} ({', '.join(t['commanders'])}; {t['cards']} cards)" + ("" if t["tags"] else ": none"), file=out)
        for tag in TAG_ORDER:
            if tag in t["tags"]: print(f"      {tag}: {', '.join(t['tags'][tag])}", file=out)
        for c in t.get("combos", []): print(f"      combo in the deck: {' + '.join(c)}", file=out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decks", nargs="*"); ap.add_argument("-n", type=int, default=1)
    ap.add_argument("--mode", choices=["ai", "pass"], default="ai"); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=1); ap.add_argument("--out", default=f"{ROOT}/build/deck_games")
    ap.add_argument("--timeout", type=int, default=2400); ap.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if len(a.decks) > 4: ap.error("at most four decks")
    os.makedirs(a.out, exist_ok=True)
    decks = [resolve(d) for d in a.decks]
    if a.one:
        play(a.seed, a.mode, decks, a.out, a.timeout); os._exit(0)

    seeds = list(range(a.seed, a.seed + a.n)); results = {}; lock = threading.Lock(); todo = list(seeds)

    def worker():
        while True:
            with lock:
                if not todo: return
                s = todo.pop(0)
            subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--one", "--seed", str(s), "--mode", a.mode,
                            "--out", a.out, "--timeout", str(a.timeout)] + a.decks)
            try: r = json.load(open(f"{a.out}/g{s}.json"))
            except OSError: r = {"seed": s, "mode": a.mode, "end": "RUNNER DIED", "winner": None, "turn": 0, "players": [], "problems": ["no result file"], "asks": 0}
            with lock:
                results[s] = r; report(r); sys.stdout.flush()
    threads = [threading.Thread(target=worker) for _ in range(max(1, a.jobs))]
    for t in threads: t.start()
    for t in threads: t.join()

    done = [results[s] for s in seeds]
    report_tags(done)
    wins = collections.Counter(r["winner"] or r["end"] for r in done)
    print(f"{len(done)} games: " + ", ".join(f"{k} {v}" for k, v in wins.most_common())
          + f" | look-ahead errors {sum(sum((r.get('lookahead') or {}).values()) for r in done)}"
          + f" | games with problems {sum(1 for r in done if r['problems'] or r['end'] != 'over')}")
    with open(f"{a.out}/summary.txt", "w") as f:
        for r in done: report(r, f)
        report_tags(done, f)
    print(f"details in {a.out}")


if __name__ == "__main__":
    main()
