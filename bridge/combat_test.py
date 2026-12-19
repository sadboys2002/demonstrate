#!/usr/bin/env python3
"""Scripted combat check for the bridge: sets up fixed boards with the "setup" test hook and
plays the human side of an attack (choosing defenders, undeclaring, assigning trample damage)
and of a block. usage: combat_test.py [attack|block|all]"""
import json, os, queue, subprocess, sys, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERBOSE = bool(os.environ.get("VERBOSE"))


SKIP = object()   # an ask handler returns this to leave the question unanswered


class Bridge:
    def __init__(self):
        cp = os.environ.get("BRIDGE_CLASSPATH") or open(f"{ROOT}/bridge/build/run.classpath").read().strip()
        self.proc = subprocess.Popen(
            [f"{ROOT}/tools/jdk/Contents/Home/bin/java", "-Xmx4g", "-cp", cp, "demonstrate.bridge.Main", "--assets", f"{ROOT}/engine/"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(os.environ.get("BRIDGE_STDERR", f"{ROOT}/bridge/build/combat.stderr"), "w"), text=True, bufsize=1)
        self.q = queue.Queue()
        self.state = None
        self.asks = []          # every ask seen, for assertions
        self.ask_handler = None  # callable(ask) -> value, or None for defaults
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.q.put(json.loads(line))
        self.q.put({"t": "eof"})

    def send(self, o):
        if VERBOSE: print("   >>", o)
        self.proc.stdin.write(json.dumps(o) + "\n"); self.proc.stdin.flush()
        if o.get("t") == "setup":
            # the board is replaced on another engine thread: nothing may be sent until it says it has finished
            self.setup_done = False
            end = time.time() + 30
            while not self.setup_done and time.time() < end:
                self.pump(0.3)
            if not self.setup_done:
                raise SystemExit("setup never finished")

    def default_answer(self, m):
        k = m["kind"]
        if k == "choose": return list(range(max(0, m["min"])))
        if k == "confirm": return m["default"]
        if k in ("order", "arrange"): return list(range(len(m["items"])))
        if k == "input": return m.get("initial")
        return None

    def pump(self, timeout):
        """Handle one message; returns it (or None on timeout)."""
        try:
            m = self.q.get(timeout=timeout)
        except queue.Empty:
            return None
        t = m["t"]
        if t == "setupDone":
            self.setup_done = True
            self.non_aggro = m.get("nonAggro", [])
        elif t == "state":
            self.state = m
            self.log = (getattr(self, "log", []) + [e["type"] + ": " + e["text"][:160].replace("\n", " ") for e in m["log"]])[-600:]
        elif t == "ask":
            self.asks.append(m)
            v = self.ask_handler(m) if self.ask_handler else NotImplemented
            if v is SKIP:
                print(f"   ask {m['kind']}: {m.get('title')!r} left unanswered"); return m
            if v is NotImplemented: v = self.default_answer(m)
            print(f"   ask {m['kind']}: {m.get('title')!r} {(m.get('message') or '')[:80]!r} -> {v}")
            self.send({"t": "answer", "id": m["id"], "value": v})
        elif t in ("error", "notice") and m.get("kind") != "flash":
            print("  ", t, m)
            self.notices = getattr(self, "notices", []) + [m]
        elif t == "crash":
            print("   ENGINE CRASH:", m["message"]); check.failed += 1    # the whole stack trace: its top lines alone rarely say whose fault it was
        elif t == "gameOver":
            print("   GAME OVER:", m)
            for l in self.log[-14:]: print("      ", l)
        elif t == "eof":
            raise SystemExit("engine exited")
        return m

    def wait(self, pred, what, timeout=60, idle_ok=False):
        """Pump until pred(state) holds. With idle_ok, press OK whenever the prompt allows (to pass priority)."""
        end = time.time() + timeout; last_ok = 0
        while time.time() < end:
            s = self.state
            if s and pred(s): return s
            m = self.pump(0.3)
            s = self.state
            if idle_ok and s and not pred(s) and s["prompt"]["okEnabled"] and time.time() - last_ok > 0.6 and self.q.empty():
                last_ok = time.time(); self.send({"t": "ok"})
            elif idle_ok and s and not pred(s) and s["me"] in s["prompt"]["selectablePlayers"] and time.time() - last_ok > 0.6 and self.q.empty():
                last_ok = time.time(); self.send({"t": "player", "id": s["me"]})  # "who goes first?"
            elif idle_ok and s and not pred(s) and not s["prompt"]["okEnabled"] and (s["prompt"].get("min") or 0) >= 1 and time.time() - last_ok > 0.6 and self.q.empty():
                todo = [c for c in s["prompt"]["selectableCards"] if c not in s["prompt"]["chosen"]]
                if todo: last_ok = time.time(); self.send({"t": "card", "id": todo[0]})  # a forced choice, e.g. discard
        s = self.state
        if s:
            print("   stuck at turn", s["turn"], s["phase"], "active", s["activePlayer"], "gameOver", s["gameOver"],
                  [(p["name"], p["life"], "lost" if p["lost"] else "", "lib", p["libraryCount"], "prio" if p["hasPriority"] else "") for p in s["players"]])
            print("   prompt:", {k: v for k, v in s["prompt"].items() if v not in ([], "", False, 0)}, "| last log:", [e["text"][:90] for e in s["log"][-3:]])
        raise SystemExit(f"TIMEOUT waiting for {what}")

    def settle(self, secs=0.6):
        end = time.time() + secs
        while time.time() < end: self.pump(0.1)
        return self.state

    # lookups
    def me(self): return next(p for p in self.state["players"] if p["id"] == self.state["me"])
    def opp(self, i): return [p for p in self.state["players"] if p["id"] != self.state["me"]][i]
    def card(self, player, name, n=0):
        return [c for c in player["battlefield"] if c["name"] == name][n]


def check(cond, label):
    print(("  PASS " if cond else "  FAIL ") + label)
    if not cond: check.failed += 1
check.failed = 0


def start(b):
    m = b.wait(lambda s: False, "", 0) if False else None
    while True:
        m = b.pump(60)
        if m and m["t"] == "ready": break
    b.decks = m["decks"]
    decks = m["decks"][:4]
    b.send({"t": "start", "human": decks[0], "ai": decks[1:4], "seed": 7})
    # play on (keeping the opening hand, passing) until I hold priority in my own first main phase
    def my_main(s): return s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]
    end = time.time() + 120; last = None
    while time.time() < end:
        b.pump(0.3); s = b.state
        if not s: continue
        if my_main(s): return
        p = s["prompt"]; key = (s["turn"], s["phase"], p["message"], p["okEnabled"], len(s["stack"]))
        if key != last or b.q.empty():
            last = key
            if p["okEnabled"]: b.send({"t": "ok"}); time.sleep(0.15)
            elif p["selectablePlayers"]: b.send({"t": "player", "id": s["me"]}); time.sleep(0.15)
    raise SystemExit("never reached my main phase")


def setup(b, lines, pred, what):
    # setup clears every zone, so give each player something to draw
    lines = lines + [f"p{i}library=" + ";".join(["Forest"] * 30) for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    return b.wait(pred, what, 20)


def test_attack(b):
    print("== attack: choose defenders, undeclare, trample damage")
    s = setup(b, [
        "turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
        "p0life=40", "p1life=5", "p2life=40", "p3life=40",
        "p0battlefield=Colossal Dreadmaw;Grizzly Bears;Serra Angel;Forest", "p0hand=",
        "p1battlefield=Memnite;Memnite", "p1hand=",
        "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand=",
    ], lambda s: any(c["name"] == "Colossal Dreadmaw" for c in next(p for p in s["players"] if p["id"] == s["me"])["battlefield"]), "attack board")
    me, o1, o2, o3 = b.me(), b.opp(0), b.opp(1), b.opp(2)
    maw, bears, angel = b.card(me, "Colossal Dreadmaw"), b.card(me, "Grizzly Bears"), b.card(me, "Serra Angel")
    # keyword icons, as Forge's own card views pick them (StateWriter.abilityIcons)
    def icons(c): return [i[0] for i in c.get("icons", [])]
    check(icons(angel) == ["flying", "vigilance"] and icons(maw) == ["trample"] and icons(bears) == [],
          f"keyword icons: Serra Angel {icons(angel)}, Dreadmaw {icons(maw)}, Bears {icons(bears)}")
    check(all(len(i) == 3 and isinstance(i[1], int) for i in angel.get("icons", [])), "each icon carries its place in the sprite")
    b.send({"t": "ok"})  # leave main phase
    s = b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare-attackers prompt", 20)
    p = s["prompt"]
    print("   prompt:", p["message"].replace("\n", " ")[:110], "| ok:", p["okLabel"], "| cancel:", p["cancelLabel"])
    check(set(p["actionableCards"]) >= {maw["id"], bears["id"], angel["id"]}, "all three creatures are offered as attackers")
    check(p.get("chosenPlayers") == [o1["id"]], f"first opponent is the default defender ({p.get('chosenPlayers')})")

    def combat(): return {c["attacker"]: c for c in b.settle()["combat"]}
    b.send({"t": "card", "id": maw["id"]})
    check(combat().get(maw["id"], {}).get("defenderPlayer") == o1["id"], "Dreadmaw attacks opponent 1")
    b.send({"t": "player", "id": o2["id"]})
    check(b.settle()["prompt"].get("chosenPlayers") == [o2["id"]], "clicking opponent 2 makes them the defender")
    b.send({"t": "card", "id": bears["id"]}); b.send({"t": "card", "id": angel["id"]})
    c = combat()
    check(c.get(bears["id"], {}).get("defenderPlayer") == o2["id"] and c.get(angel["id"], {}).get("defenderPlayer") == o2["id"], "Bears and Angel attack opponent 2")
    b.send({"t": "card", "id": bears["id"], "button": 3})
    check(bears["id"] not in combat(), "secondary click takes Bears out of combat")
    b.send({"t": "player", "id": o3["id"]}); b.send({"t": "card", "id": bears["id"]})
    check(combat().get(bears["id"], {}).get("defenderPlayer") == o3["id"], "Bears re-declared against opponent 3")
    check(b.state["prompt"]["cancelLabel"] and "back" in b.state["prompt"]["cancelLabel"].lower(), f"cancel button reads {b.state['prompt']['cancelLabel']!r} once attackers exist")
    tiles = {c["id"]: c for c in b.me()["battlefield"]}
    check(tiles[maw["id"]]["attacking"] and tiles[bears["id"]]["attacking"], "attackers are flagged attacking in the card state")

    seen = {}
    def on_ask(m):
        if m["kind"] != "distribute": return NotImplemented
        seen["ask"] = m
        # lethal to each blocker, the rest tramples over
        out, left = [], m["total"]
        for it in m["items"]:
            n = left if it.get("defender") else min(left, it.get("lethal", 0))
            out.append(n); left -= n
        return out
    b.ask_handler = on_ask
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["phase"] in ("MAIN2", "END_OF_TURN", "CLEANUP") or s["activePlayer"] != s["me"], "combat to finish", 30, idle_ok=True)
    b.ask_handler = None
    lives = {p["id"]: p["life"] for p in s["players"]}
    print("   lives after combat:", lives)
    check(lives[o3["id"]] == 38, "opponent 3 took 2 from Bears")
    check(lives[o2["id"]] == 36, "opponent 2 took 4 from Serra Angel")
    if "ask" in seen:
        a = seen["ask"]
        print("   damage ask:", a["title"], [(i["label"], i.get("lethal"), i.get("defender")) for i in a["items"]], "rule:", a.get("rule"))
        check(a["items"][-1].get("defender") and a.get("rule") == "defenderLast", "trample damage ask offers the defender last")
        blockers = len(a["items"]) - 1
        check(lives[o1["id"]] == 5 - (6 - blockers), f"opponent 1 took {6 - blockers} trample damage past {blockers} blocker(s)")
    else:
        print("   (opponent 1 did not block, so no damage-assignment question)")
        check(lives[o1["id"]] == -1, "opponent 1 took 6 unblocked")
    angel_now = next(c for c in b.me()["battlefield"] if c["id"] == angel["id"])
    check(not angel_now["tapped"], "Serra Angel (vigilance) stayed untapped")


def test_block(b):
    print("== block: pick an attacker, assign blockers, double-block")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next main phase", 120, idle_ok=True)
    s = setup(b, [
        "turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
        "p0life=4", "p1life=40", "p2life=40", "p3life=40",
        "p0battlefield=Grizzly Bears;Grizzly Bears;Wall of Stone", "p0hand=",
        "p1battlefield=Craw Wurm;Hill Giant;Craw Wurm;Craw Wurm;Hill Giant", "p1hand=",
        "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand=",
    ], lambda s: any(c["name"] == "Wall of Stone" for c in next(p for p in s["players"] if p["id"] == s["me"])["battlefield"]), "block board")
    me, o1 = b.me(), b.opp(0)
    s = b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_BLOCKERS" and s["combat"] and "block" in s["prompt"]["message"].lower(), "declare-blockers prompt", 40, idle_ok=True)
    p = s["prompt"]
    print("   prompt:", p["message"].replace("\n", " ")[:120])
    attackers = [c["attacker"] for c in s["combat"]]
    names = {c["id"]: c["name"] for c in b.opp(0)["battlefield"]}
    print("   attackers:", [names.get(a) for a in attackers], "-> me:", [c.get("defenderPlayer") == s["me"] for c in s["combat"]])
    check(len(attackers) >= 1 and all(c.get("defenderPlayer") == s["me"] for c in s["combat"]), "the AI attacked me")
    check(len(p["chosen"]) == 1 and p["chosen"][0] in attackers, "one attacker is pre-selected as the block target")
    bears1, bears2, wall = b.card(me, "Grizzly Bears", 0), b.card(me, "Grizzly Bears", 1), b.card(me, "Wall of Stone")
    check({bears1["id"], bears2["id"], wall["id"]} <= set(p["actionableCards"]), "my creatures are offered as blockers")

    def blocks(): return {c["attacker"]: c["blockers"] for c in b.settle()["combat"]}
    first = attackers[0]
    b.send({"t": "card", "id": first})
    check(b.settle()["prompt"]["chosen"] == [first], "clicking an attacker selects it")
    b.send({"t": "card", "id": wall["id"]})
    print("   combat now:", b.settle()["combat"], "wall", wall["id"], [(c["name"], c["blocking"]) for c in b.me()["battlefield"]])
    check(blocks()[first] == [wall["id"]], "Wall of Stone blocks it")
    b.send({"t": "card", "id": wall["id"]})
    check(blocks()[first] == [], "clicking the blocker again removes the block")
    b.send({"t": "card", "id": wall["id"]})
    if len(attackers) > 1:
        second = attackers[1]
        b.send({"t": "card", "id": second})
        b.send({"t": "card", "id": bears1["id"]}); b.send({"t": "card", "id": bears2["id"]})
        check(sorted(blocks()[second]) == sorted([bears1["id"], bears2["id"]]), "both Bears double-block the second attacker")
    mine = {c["id"]: c for c in b.me()["battlefield"]}
    check(mine[wall["id"]]["blocking"], "blocker is flagged blocking in the card state")
    power = {c["id"]: c["power"] for c in b.opp(0)["battlefield"]}
    unblocked = sum(power[c["attacker"]] for c in b.state["combat"] if not c["blockers"])
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["gameOver"] or s["phase"] in ("MAIN2", "END_OF_TURN", "CLEANUP") or s["activePlayer"] != o1["id"], "combat to finish", 30, idle_ok=True)
    print("   my life after combat:", b.me()["life"], "| my creatures:", [c["name"] for c in b.me()["battlefield"]], "| theirs:", [c["name"] for c in b.opp(0)["battlefield"]])
    check(b.me()["life"] == 4 - unblocked, f"only the {unblocked} unblocked damage got through")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    threading.Timer(300, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Bridge()
    try:
        start(b)
        if which in ("attack", "all"): test_attack(b)
        if which in ("block", "all"): test_block(b)
        code = 1 if check.failed else 0
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code)
