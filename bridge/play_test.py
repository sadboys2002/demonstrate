#!/usr/bin/env python3
"""Scripted check of the non-combat human actions through the bridge, on fixed boards:
targeted spells, mana payment, X costs, the stack as a target, commander casting and tax,
activated abilities, equipment, scry, modal spells, undo, discard to hand size, pass-until-end-of-turn,
commander damage, the reason a player is out, and starting a second game. usage: play_test.py [name ...]   (no names = all)"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, SKIP, check, start

LIB = ";".join(["Forest"] * 30)


def board(b, p0bf="", p0hand="", p1bf="", extra=(), life=40):
    """Replace the board; it is my first main phase afterwards and I hold priority."""
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
             f"p0life={life}", "p1life=40", "p2life=40", "p3life=40",
             f"p0battlefield={p0bf}", f"p0hand={p0hand}", f"p1battlefield={p1bf}", "p1hand=",
             "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)] + list(extra)
    b.marker = getattr(b, "marker", 0) + 1
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    first = (p0hand or p0bf).split(";")[-1].split("|")[0]
    def ready(s):
        me = next(p for p in s["players"] if p["id"] == s["me"])
        names = [c["name"] for c in me["hand"] + me["battlefield"]]
        return (not first or first in names) and s["prompt"]["okEnabled"] and s["phase"] == "MAIN1" and not s["stack"]
    b.wait(ready, "board to be set up", 20)
    return b.settle(0.4)


def hand(b, name): return next(c for c in b.me()["hand"] if c["name"] == name)
def mine(b, name, n=0): return [c for c in b.me()["battlefield"] if c["name"] == name][n]
def theirs(b, i, name, n=0): return [c for c in b.opp(i)["battlefield"] if c["name"] == name][n]
def msg(b): return b.state["prompt"]["message"].replace("\n", " ")


def click(b, card, settle=0.5):
    b.send({"t": "card", "id": card["id"]}); return b.settle(settle)


def pay(b, limit=12, auto=False):
    """Pay a cost by tapping whatever the prompt marks as usable (or with the Auto button), until the payment prompt goes away."""
    for _ in range(limit):
        s = b.settle(0.4); p = s["prompt"]
        if "pay" not in p["message"].lower(): return True
        if auto:
            check(p["okLabel"] == "Auto", "payment prompt offers Auto") if _ == 0 else None
            b.send({"t": "ok"}); continue
        srcs = [c for c in p["selectableCards"] + p["actionableCards"]]
        untapped = [c["id"] for c in b.me()["battlefield"] if not c["tapped"] and c["id"] in srcs]
        if not untapped:
            print("   pay: nothing left to tap; prompt:", msg(b)[:100], "| lands:", [(c["name"], c["id"], c["tapped"]) for c in b.me()["battlefield"]], "| selectable:", p["selectableCards"], "actionable:", p["actionableCards"], "pool:", b.me()["mana"])
            b.send({"t": "cancel"}); b.settle(0.5); return False
        b.send({"t": "card", "id": untapped[0]})
    return False


def resolve(b, timeout=15):
    """Pass priority until the stack is empty and I hold priority again."""
    return b.wait(lambda s: not s["stack"] and s["prompt"]["okEnabled"], "stack to resolve", timeout, idle_ok=True) and b.settle(0.4)


def pass_until_empty(b):
    end = time.time() + 15
    while time.time() < end:
        s = b.settle(0.5)
        if not s["stack"]: return s
        if s["prompt"]["okEnabled"]: b.send({"t": "ok"})
    raise SystemExit("stack never emptied")


# ---------------------------------------------------------------- scenarios

def t_setup_state(b):
    print("== a board set up by the test hook: the turn number and the playable cards are there before anything is done")
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2"], "theirs": []})
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=40", "p1life=40", "p2life=40", "p3life=40", "p0battlefield=Mountain;Mountain;Prodigal Pyromancer",
             "p0hand=Lightning Bolt;Forest;Craw Wurm", "p1battlefield=", "p1hand=", "p2battlefield=", "p2hand=",
             "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    def shown(s):   # the board, and the prompt worked out for it
        cards = next(p for p in s["players"] if p["id"] == s["me"])["hand"]
        return any(c["name"] == "Craw Wurm" for c in cards) and s["prompt"]["message"].startswith("Priority") and s["prompt"]["okEnabled"]
    b.wait(shown, "the new board", 10)
    s = b.settle(0.5)
    check(s["turn"] == 5, f"the state says turn 5, as the board does ({s['turn']})")
    check("Turn: 5" in msg(b), f"and so does the prompt ({msg(b)[:60]!r})")
    marked = set(s["prompt"]["actionableCards"])
    names = sorted(c["name"] for c in b.me()["hand"] + b.me()["battlefield"] if c["id"] in marked)
    print("   marked as playable:", names)
    check({"Lightning Bolt", "Forest"} <= set(names), "the Bolt and the land in my hand are marked as playable, with nothing done yet")
    check("Craw Wurm" not in names, "Craw Wurm, which two Mountains cannot pay for, is not")
    check("Prodigal Pyromancer" in names, "a creature with an ability I can pay for is marked too")
    lines[0] = "turn=9"
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    s = b.wait(lambda s: s["turn"] == 9, "the second board's turn number", 10)
    check(s["turn"] == 9, "a second board on turn 9 says turn 9")
    click(b, hand(b, "Forest"), 0.8)
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["phase"] != "MAIN1", "the next step", 15)
    check(s["turn"] == 9, f"and the turn goes on from there ({s['turn']} at {s['phase']})")
    seen = set()
    b.wait(lambda s: seen.add(s["turn"]) or s["turn"] >= 11 or s["gameOver"], "the turns after it", 60, idle_ok=True)
    turns_logged = [l for l in b.log if l.startswith("TURN: Turn 1")][-2:]
    check(any(l.startswith("TURN: Turn 10 ") for l in b.log), f"the next turn is 10 ({turns_logged})")
    fresh_game(b)


def t_you_wording(b):
    print("== stack text about the local player: \"You get\", not Forge's \"You gets\"")
    board(b, "Mountain;Mountain", "Harnessed Lightning", "Hill Giant")
    b.ask_handler = lambda m: 0 if m["kind"] == "confirm" else NotImplemented
    click(b, hand(b, "Harnessed Lightning")); click(b, theirs(b, 0, "Hill Giant")); pay(b)
    s = b.settle(0.5)
    text = s["stack"][0]["text"] if s["stack"] else ""
    print("   stack:", text)
    check("You get " in text and "You gets" not in text, "\"You get three energy counters\"")
    check("You chooses" not in text and "You pays" not in text, "and no other verb in the third person after \"You\"")
    start = len(b.log)
    pass_until_empty(b); b.ask_handler = None
    said = [l for l in b.log[start:] if "You gets" in l or "You chooses" in l]
    check(not said, f"nor in the log when it resolves ({said[:1]})")
    check(b.me()["counters"].get("Energy", 0) >= 0 and not b.state["stack"], "Harnessed Lightning resolved")


def t_target_creature(b):
    print("== Lightning Bolt a creature")
    board(b, "Mountain;Mountain", "Lightning Bolt", "Grizzly Bears;Hill Giant")
    bolt = hand(b, "Lightning Bolt"); bears = theirs(b, 0, "Grizzly Bears")
    s = click(b, bolt); p = s["prompt"]
    print("   prompt:", msg(b)[:110])
    check(bears["id"] in p["selectableCards"], "opposing creature is a legal target")
    check(len(p["selectablePlayers"]) == 4, f"all four players are legal targets ({p['selectablePlayers']})")
    click(b, bears)
    print("   prompt:", msg(b)[:110], "| ok:", b.state["prompt"]["okLabel"], "| cancel:", b.state["prompt"]["cancelLabel"])
    check(pay(b), "paid by tapping a Mountain")
    s = b.settle(0.5)
    check(len(s["stack"]) == 1 and s["stack"][0]["targetCards"] == [bears["id"]], "Bolt is on the stack aimed at the Bears")
    pass_until_empty(b)
    check(any(c["name"] == "Grizzly Bears" for c in b.opp(0)["graveyard"]), "Bears died")
    check(sum(1 for c in b.me()["battlefield"] if c["tapped"]) == 1, "exactly one land was tapped")


def t_target_player_cancel(b):
    print("== cancel a spell, then Bolt a player")
    board(b, "Mountain;Mountain", "Lightning Bolt")
    click(b, hand(b, "Lightning Bolt"))
    check(b.state["prompt"]["cancelEnabled"], "targeting can be cancelled")
    b.send({"t": "cancel"}); s = b.settle(0.6)
    check(any(c["name"] == "Lightning Bolt" for c in b.me()["hand"]) and not s["stack"], "after Cancel the Bolt is back in hand")
    click(b, hand(b, "Lightning Bolt"))
    b.send({"t": "player", "id": b.opp(1)["id"]}); b.settle(0.5)
    pay(b); pass_until_empty(b)
    check(b.opp(1)["life"] == 37, f"opponent 2 is at 37 ({b.opp(1)['life']})")


def t_x_spell(b):
    print("== X spell (Blaze)")
    board(b, "Mountain;Mountain;Mountain;Mountain;Mountain", "Blaze")
    seen = []
    def on_ask(m):
        seen.append(m)
        if m["kind"] == "input": return "3"
        if m["kind"] == "choose":
            labels = [i["label"] for i in m["items"]]
            return [labels.index("3")] if "3" in labels else NotImplemented
        return NotImplemented
    b.ask_handler = on_ask
    click(b, hand(b, "Blaze"), 1.0)
    print("   asks:", [(a["kind"], a.get("title"), a.get("message"), len(a.get("items") or [])) for a in seen], "| prompt:", msg(b)[:90])
    check(len(seen) >= 1, "the engine asked for X")
    if b.state["prompt"]["selectablePlayers"]:
        b.send({"t": "player", "id": b.opp(2)["id"]}); b.settle(0.5)
    pay(b); pass_until_empty(b)
    b.ask_handler = None
    check(b.opp(2)["life"] == 37, f"opponent 3 took 3 ({b.opp(2)['life']})")
    check(sum(1 for c in b.me()["battlefield"] if c["tapped"]) == 4, "four lands tapped for X=3")


def t_counter_own_spell(b):
    print("== a spell on the stack as a target (Counterspell)")
    board(b, "Mountain;Island;Island", "Lightning Bolt;Counterspell")
    click(b, hand(b, "Lightning Bolt"))
    b.send({"t": "player", "id": b.opp(0)["id"]}); b.settle(0.5)
    pay(b)
    s = b.settle(0.5)
    check(len(s["stack"]) == 1 and s["prompt"]["okEnabled"], "I get priority with Bolt on the stack")
    click(b, hand(b, "Counterspell"))
    p = b.state["prompt"]
    print("   prompt:", msg(b)[:100], "| selectableStack:", p["selectableStack"])
    check(p["selectableStack"] == [s["stack"][0]["id"]], "the Bolt on the stack is offered as a target")
    b.send({"t": "stack", "id": s["stack"][0]["id"]}); b.settle(0.5)
    pay(b); pass_until_empty(b)
    check(b.opp(0)["life"] == 40, "Bolt was countered")
    check(sorted(c["name"] for c in b.me()["graveyard"]) == ["Counterspell", "Lightning Bolt"], "both spells are in my graveyard")


def t_commander(b):
    print("== commander: cast from the command zone, dies, tax")
    board(b, "Plains;Plains;Plains;Plains;Swamp;Swamp;Swamp", "Murder", extra=["p0command=Isamaru, Hound of Konda|IsCommander"])
    me = b.me()
    print("   command zone:", [c["name"] for c in me["command"]], "| commanders:", me["commanders"])
    cmd = next((c for c in me["command"] if c["name"].startswith("Isamaru")), None)
    check(cmd is not None and cmd["commander"], "commander is in the command zone")
    if not cmd: return
    click(b, cmd); pay(b); pass_until_empty(b)
    check(any(c["name"].startswith("Isamaru") for c in b.me()["battlefield"]), "commander resolved onto the battlefield")
    check(sum(1 for c in b.me()["battlefield"] if c["tapped"]) == 1, "cost one mana the first time")
    seen = []
    def on_ask(m):
        seen.append(m)
        if m["kind"] == "confirm": return 0
        return NotImplemented
    b.ask_handler = on_ask
    click(b, hand(b, "Murder")); click(b, mine(b, "Isamaru, Hound of Konda")); pay(b, auto=True)
    s = b.wait(lambda s: "command zone" in s["prompt"]["message"], "the command-zone replacement prompt", 15, idle_ok=False) if False else None
    end = time.time() + 15
    while time.time() < end and "command zone" not in b.state["prompt"]["message"]:
        if b.state["stack"] and b.state["prompt"]["okEnabled"]: b.send({"t": "ok"})
        b.settle(0.5)
    p = b.state["prompt"]
    print("   prompt:", msg(b)[:60], "...| ok:", p["okLabel"], "| cancel:", p["cancelLabel"])
    check("command zone" in p["message"] and p["okLabel"] == "Yes", "asked whether the dead commander returns to the command zone")
    b.send({"t": "ok"}); b.settle(0.8)
    b.ask_handler = None
    print("   asks:", [(a["kind"], a.get("title"), (a.get("message") or "")[:70], a.get("options")) for a in seen])
    check(any(c["name"].startswith("Isamaru") for c in b.me()["command"]), "commander went back to the command zone")
    cmd = next(c for c in b.me()["command"] if c["name"].startswith("Isamaru"))
    before = sum(1 for c in b.me()["battlefield"] if c["tapped"])
    click(b, cmd); pay(b); pass_until_empty(b)
    after = sum(1 for c in b.me()["battlefield"] if c["tapped"])
    check(after - before == 3, f"second cast cost 3 with commander tax ({after - before})")
    check(b.me()["commanders"][0]["casts"] == 2, f"cast count is 2 ({b.me()['commanders']})")


def t_abilities(b):
    print("== activated abilities: ping, equip, choosing between abilities")
    board(b, "Prodigal Pyromancer;Bonesplitter;Grizzly Bears;Forest;Shivan Dragon;Mountain;Mountain", "", "Memnite")
    click(b, mine(b, "Prodigal Pyromancer"))
    print("   prompt:", msg(b)[:100])
    target = theirs(b, 0, "Memnite")
    check(target["id"] in b.state["prompt"]["selectableCards"], "tapping the Pyromancer asks for a target")
    click(b, target); pass_until_empty(b)
    check(not b.opp(0)["battlefield"] or all(c["name"] != "Memnite" for c in b.opp(0)["battlefield"]), "Memnite was pinged to death")
    check(mine(b, "Prodigal Pyromancer")["tapped"], "Pyromancer is tapped")
    click(b, mine(b, "Bonesplitter"))
    print("   prompt:", msg(b)[:100])
    click(b, mine(b, "Grizzly Bears")); pay(b); pass_until_empty(b)
    bears = mine(b, "Grizzly Bears"); axe = mine(b, "Bonesplitter")
    check(axe.get("attachedTo") == bears["id"] and bears["power"] == 4, f"Bonesplitter is on the Bears, now {bears['power']}/{bears['toughness']}")
    click(b, mine(b, "Shivan Dragon")); pay(b); pass_until_empty(b)
    check(mine(b, "Shivan Dragon")["power"] == 6, f"firebreathing pumped the Dragon ({mine(b, 'Shivan Dragon')['power']})")


def t_undo_mana(b):
    print("== cast a creature, undo it")
    board(b, "Forest", "Mountain;Grizzly Bears")
    click(b, hand(b, "Mountain"), 0.8)   # also gives undo a checkpoint made after the test board was set up
    check(any(c["name"] == "Mountain" for c in b.me()["battlefield"]), "Mountain was played")
    click(b, hand(b, "Grizzly Bears")); pay(b); s = b.settle(0.6)
    check(len(s["stack"]) == 1 and all(c["tapped"] for c in b.me()["battlefield"]), "Bears on the stack, both lands tapped")
    b.send({"t": "undo"}); s = b.settle(1.0)
    check(not s["stack"] and any(c["name"] == "Grizzly Bears" for c in b.me()["hand"]), "undo takes the Bears back to hand")
    check(all(not c["tapped"] for c in b.me()["battlefield"]) and len(b.me()["battlefield"]) == 2, "lands are untapped again, Mountain still in play")
    click(b, mine(b, "Forest"))
    check(b.me()["mana"].get("G") == 1 and mine(b, "Forest")["tapped"], f"tapping a Forest adds G to the pool ({b.me()['mana']})")


def t_scry_modal(b):
    print("== scry and a modal spell")
    board(b, "Island;Island;Mountain;Mountain", "Opt;Abrade", "Grizzly Bears;Sol Ring")
    seen = []
    def on_ask(m): seen.append(m); return NotImplemented
    b.ask_handler = on_ask
    n = len(b.me()["hand"])
    click(b, hand(b, "Opt")); pay(b)
    end = time.time() + 10; scry = None
    while time.time() < end and not scry and not seen:
        s = b.settle(0.4)
        if "top" in s["prompt"]["message"].lower() or "bottom" in s["prompt"]["message"].lower(): scry = dict(s["prompt"])
        elif s["stack"] and s["prompt"]["okEnabled"]: b.send({"t": "ok"})
    if scry: print("   scry prompt:", scry["message"].replace("\n", " ")[:110], "| ok:", scry["okLabel"], "| cancel:", scry["cancelLabel"])
    if scry: seen.append({"kind": "prompt"})
    check(bool(scry) and (scry.get("card") or {}).get("name") == "Forest", f"the scry prompt carries the card being looked at ({(scry or {}).get('card', {}).get('name')})")
    pass_until_empty(b)
    print("   asks:", [(a["kind"], a.get("title"), (a.get("message") or "")[:60], a.get("options"), len(a.get("items") or []), a.get("card", {}).get("name")) for a in seen])
    check(len(seen) >= 1, "scry asked where the card goes")
    check(len(b.me()["hand"]) == n, "Opt drew a card")
    seen.clear()
    def modes(m):
        seen.append(m)
        if m["kind"] == "choose":
            labels = [i["label"] for i in m["items"]]
            idx = [i for i, l in enumerate(labels) if "artifact" in l.lower()]
            if idx: return idx[:1]
        return NotImplemented
    b.ask_handler = modes
    click(b, hand(b, "Abrade"), 0.8)
    print("   asks:", [(a["kind"], a.get("title"), [i["label"][:40] for i in a.get("items") or []]) for a in seen], "| prompt:", msg(b)[:80])
    check(any(a["kind"] == "choose" and len(a["items"]) == 2 for a in seen), "Abrade offered its two modes")
    ring = theirs(b, 0, "Sol Ring")
    check(ring["id"] in b.state["prompt"]["selectableCards"], "the artifact mode targets Sol Ring")
    click(b, ring); pay(b); pass_until_empty(b)
    b.ask_handler = None
    check(all(c["name"] != "Sol Ring" for c in b.opp(0)["battlefield"]), "Sol Ring was destroyed")


def t_end_turn_discard(b):
    print("== pass until end of turn, discard down to seven")
    board(b, "Forest", ";".join(["Grizzly Bears"] * 9))
    turn = b.state["turn"]
    b.send({"t": "endTurn"})
    s = b.wait(lambda s: "discard" in s["prompt"]["message"].lower() or s["activePlayer"] != s["me"], "cleanup discard prompt", 20)
    p = s["prompt"]
    print("   prompt:", msg(b)[:110], "| min/max:", p.get("min"), p.get("max"), "| ok enabled:", p["okEnabled"])
    check("discard" in p["message"].lower() and len(p["selectableCards"]) == 9, "end of turn stopped for the discard, all nine cards selectable")
    check(not p["okEnabled"], "OK is disabled until enough cards are chosen")
    ids = p["selectableCards"][:2]
    for i in ids:
        b.send({"t": "card", "id": i}); b.settle(0.5)
        print("   after click:", {k: v for k, v in b.state["prompt"].items() if k in ("chosen", "okEnabled", "min", "max")}, "hand", len(b.me()["hand"]))
    s = b.wait(lambda s: len(next(p for p in s["players"] if p["id"] == s["me"])["graveyard"]) == 2, "the discard to happen", 10)
    check(True, "choosing the second card discards both without a further OK")
    s = b.wait(lambda s: s["turn"] > turn and s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"], "my next turn", 90, idle_ok=True)
    check(len(b.me()["hand"]) == 8, f"seven kept plus the draw for the new turn ({len(b.me()['hand'])})")
    check(s["turn"] > turn, "the game came back round to my main phase")


def t_concede_dialog(b):
    print("== concede while a dialog is open")
    board(b, "Swamp;Swamp;Swamp", "Demonic Tutor", "Hill Giant", extra=["p0library=Forest;Shivan Dragon;" + LIB])
    seen = []
    def on_ask(m):
        seen.append(m)
        if len(seen) == 1: b.send({"t": "concede"})
        return SKIP
    b.ask_handler = on_ask
    click(b, hand(b, "Demonic Tutor")); pay(b, auto=True)
    b.send({"t": "ok"})
    try:
        s = b.wait(lambda s: b.me()["lost"], "me to be out of the game", 15)
    except SystemExit as ex:
        print("  ", ex)
    b.ask_handler = None
    check(len(seen) >= 1, f"the search opened a dialog ({len(seen)})")
    check(b.me()["lost"] and not b.state["gameOver"], "conceding with the dialog still open takes me out of the game")
    check(len(seen) == 1, f"no further questions are put to me ({len(seen)})")
    t0 = b.state["turn"]
    try:
        b.wait(lambda s: s["turn"] > t0, "the AIs to play on", 40)
    except SystemExit:
        pass
    check(b.state["turn"] > t0, f"the three AIs play on (turn {t0} -> {b.state['turn']})")
    b.send({"t": "quitMatch"}); b.settle(1.0)
    b.state = None
    b.send({"t": "start", "human": b.decks[0], "ai": b.decks[1:4], "seed": 7})
    stale = 0; end = time.time() + 8
    while time.time() < end:
        m = b.pump(0.3)
        if m and m["t"] == "state" and (m["turn"] > 3 or any(p["lost"] for p in m["players"])): stale += 1
        if m and m["t"] == "gameOver": stale += 1
    check(stale == 0, f"the abandoned game (AIs were still playing) sends nothing more ({stale})")
    b.wait(lambda s: not s["gameOver"] and s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]
           and not b.me()["lost"], "my first main phase of a fresh game", 120, idle_ok=True)


def t_restart(b):
    print("== concede, back to lobby, second game")
    b.wait(lambda s: s["prompt"]["okEnabled"] and s["activePlayer"] == s["me"], "my priority", 60, idle_ok=True)
    old = {p["name"] for p in b.state["players"]} - {"You"}
    b.send({"t": "concede"})
    s = b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"], "me to be out of the game", 15)
    check(not s["gameOver"], "after conceding I am out and the game is not over")
    check(b.me().get("lossReason") == "conceded", f"the reason sent is that I conceded ({b.me().get('lossReason')})")
    t0 = s["turn"]
    try:
        s = b.wait(lambda s: s["turn"] > t0, "the AIs to play on", 40)
    except Exception:
        pass
    check(b.state["turn"] > t0, f"the three AIs play on without me (turn {t0} -> {b.state['turn']})")
    b.send({"t": "quitMatch"}); b.settle(1.0)
    b.state = None
    b.send({"t": "start", "human": b.decks[4], "ai": b.decks[5:8], "seed": 11})
    s = b.wait(lambda s: not s["gameOver"] and len(s["players"]) == 4 and next(p for p in s["players"] if p["id"] == s["me"])["handCount"] == 7
               and not ({p["name"] for p in s["players"]} & old), "a second game to deal hands", 40, idle_ok=True)
    check(all(p["life"] == 40 and not p["lost"] for p in s["players"]), "second game starts fresh at 40 life each")
    stale = 0; end = time.time() + 6
    while time.time() < end:
        m = b.pump(0.3)
        if m and m["t"] == "state" and ({p["name"] for p in m["players"]} & old): stale += 1
    check(stale == 0, f"no more updates arrive from the abandoned game ({stale})")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my first main phase of the new game", 120, idle_ok=True)


def show_asks(seen):
    print("   asks:", [(a["kind"], a.get("title"), (a.get("message") or "")[:60], a.get("options"), [i["label"][:34] for i in (a.get("items") or [])][:6]) for a in seen])


def record(b, pick=None):
    """Collect asks; pick(ask) may return an answer or NotImplemented for the default."""
    seen = []
    def on_ask(m):
        seen.append(m)
        return pick(m) if pick else NotImplemented
    b.ask_handler = on_ask
    return seen


def t_planeswalker(b):
    print("== planeswalker: loyalty abilities, and attacking an opponent's planeswalker")
    board(b, "Chandra, Torch of Defiance|Counters:LOYALTY=4;Hill Giant;Mountain", "", "Jace Beleren|Counters:LOYALTY=3;Island")
    ch = mine(b, "Chandra, Torch of Defiance"); jace = theirs(b, 0, "Jace Beleren")
    print("   loyalty mine/theirs:", ch.get("loyalty"), jace.get("loyalty"), "| counters:", ch["counters"])
    check(ch.get("loyalty") == "4", f"Chandra entered with 4 loyalty ({ch.get('loyalty')})")
    def pick(m):
        if m["kind"] == "choose":
            idx = [i for i, it in enumerate(m["items"]) if "2 damage to each opponent" in it["label"]]
            if idx: return idx[:1]
        return NotImplemented
    seen = record(b, pick)
    click(b, ch, 0.8); pass_until_empty(b)
    show_asks(seen)
    check(any(a["kind"] == "choose" and len(a["items"]) >= 3 for a in seen), "clicking Chandra lists her loyalty abilities")
    costs = [it.get("loyalty") for a in seen if a["kind"] == "choose" for it in a["items"]]
    check(costs[:4] == ["+1", "+1", "\u22123", "\u22127"], f"each ability comes with its loyalty cost ({costs})")
    why = [it.get("why") for a in seen if a["kind"] == "choose" for it in a["items"] if it.get("enabled") is False]
    check(why == ["Needs 7 loyalty, has 4"], f"the ultimate she cannot pay for says why ({why})")
    check(mine(b, "Chandra, Torch of Defiance").get("loyalty") == "5", f"+1 took her to 5 ({mine(b, 'Chandra, Torch of Defiance').get('loyalty')})")
    check([p["life"] for p in b.state["players"] if p["id"] != b.state["me"]] == [38, 38, 38], "each opponent took 2")
    seen.clear()
    click(b, mine(b, "Chandra, Torch of Defiance"), 0.8)
    show_asks(seen)
    check(not seen or all(it.get("enabled") is False for a in seen for it in a.get("items", [])) or b.state["stack"] == [], "a second activation this turn is refused")
    why = {it.get("why") for a in seen for it in a.get("items", [])}
    check(why == {"Already used an ability this turn"}, f"and every ability says it was used this turn ({why})")
    for a in list(seen): pass
    b.ask_handler = None
    if b.state["prompt"]["cancelEnabled"] and "priority" not in msg(b).lower(): b.send({"t": "cancel"}); b.settle(0.4)
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    click(b, jace)
    print("   prompt:", msg(b)[:90])
    click(b, mine(b, "Hill Giant"))
    entry = next((c for c in b.state["combat"] if c["attacker"] == mine(b, "Hill Giant")["id"]), {})
    check(entry.get("defenderCard") == jace["id"], "Hill Giant is attacking Jace, not a player")
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] in ("MAIN2", "END_OF_TURN") and s["prompt"]["okEnabled"], "combat to finish", 30, idle_ok=True)
    left = [c for c in b.opp(0)["battlefield"] if c["name"] == "Jace Beleren"]
    check(not left, f"Jace (3 loyalty) died to 3 combat damage ({[c.get('loyalty') for c in left]})")
    check(b.opp(0)["life"] == 38, "the planeswalker's controller took none of it")


def t_vehicle(b):
    print("== vehicle: crew, then attack with it")
    board(b, "Smuggler's Copter;Grizzly Bears;Memnite", "")
    copter = mine(b, "Smuggler's Copter")
    check(copter.get("power") == 3 and not copter.get("creature"), f"Copter shows 3/3 but is not a creature yet ({copter.get('power')}, creature={copter.get('creature')})")
    seen = record(b)
    click(b, copter, 0.8)
    p = b.state["prompt"]
    print("   prompt:", msg(b)[:110], "| selectable:", len(p["selectableCards"]), "min/max", p.get("min"), p.get("max")); show_asks(seen)
    crew = mine(b, "Memnite")
    check(crew["id"] in p["selectableCards"], "crewing asks which creatures to tap")
    click(b, crew)
    if b.state["prompt"]["okEnabled"] and "priority" not in msg(b).lower(): b.send({"t": "ok"})
    pass_until_empty(b); b.ask_handler = None
    copter = mine(b, "Smuggler's Copter")
    check(copter.get("creature") and mine(b, "Memnite")["tapped"], "Copter is a creature and Memnite is tapped")
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    check(copter["id"] in b.state["prompt"]["actionableCards"], "the crewed Copter is offered as an attacker")
    click(b, copter)
    seen = record(b)
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] in ("MAIN2", "END_OF_TURN") and s["prompt"]["okEnabled"], "combat to finish", 30, idle_ok=True)
    show_asks(seen); b.ask_handler = None
    check(b.opp(0)["life"] == 37, f"Copter hit for 3 ({b.opp(0)['life']})")
    check(any(c["name"] == "Forest" for c in b.me()["graveyard"]), "its loot trigger drew a card and made me discard one")


def t_respond(b):
    print("== respond on an opponent's turn")
    lines = ["turn=6", "activeplayer=p1", "activephase=UPKEEP", "removesummoningsickness=true",
             "p0life=40", "p1life=40", "p2life=40", "p3life=40",
             "p0battlefield=Island;Island;Island", "p0hand=Counterspell;Grizzly Bears",
             "p1battlefield=Forest;Forest;Forest;Forest;Forest;Forest", "p1hand=Craw Wurm;Craw Wurm",
             "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    # the prompt must be the new one for this stack, not the previous prompt still on screen for a moment
    s = b.wait(lambda s: s["stack"] and s["stack"][0]["controller"] != s["me"] and s["prompt"]["okEnabled"]
               and "Stack: Empty" not in s["prompt"]["message"] and s["prompt"]["actionableCards"]
               and any(c["name"] == "Counterspell" for c in next(p for p in s["players"] if p["id"] == s["me"])["hand"]),
               "an opponent's spell on the stack with me holding priority", 40, idle_ok=True)
    item = s["stack"][0]
    print("   stack:", item["sourceName"], "| prompt:", msg(b)[:90], "| ok:", s["prompt"]["okLabel"], "| cancel:", s["prompt"]["cancelLabel"])
    check(s["activePlayer"] != s["me"] and item["sourceName"] == "Craw Wurm", "I get priority while the opponent's Craw Wurm is on the stack")
    acts = s["prompt"]["actionableCards"]
    cs = hand(b, "Counterspell"); bears = hand(b, "Grizzly Bears")
    check(cs["id"] in acts and bears["id"] not in acts, "the instant is playable now, the creature is not")
    click(b, cs)
    check(b.state["prompt"]["selectableStack"] == [item["id"]], "their spell is a legal target")
    b.send({"t": "stack", "id": item["id"]}); b.settle(0.5); pay(b)
    s = b.settle(0.5)
    check(len(s["stack"]) == 2 and s["stack"][0]["sourceName"] == "Counterspell", "Counterspell sits on top of the stack")
    b.wait(lambda s: not s["stack"], "the stack to resolve", 20, idle_ok=True)
    check(any(c["name"] == "Craw Wurm" for c in b.opp(0)["graveyard"]) and all(c["name"] != "Craw Wurm" for c in b.opp(0)["battlefield"]), "Craw Wurm was countered")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next main phase", 90, idle_ok=True)


def t_tutor_aura_tokens(b):
    print("== library search, an aura, tokens")
    lines_extra = ["p0library=Forest;Shivan Dragon;Forest;Serra Angel;" + LIB]
    board(b, "Swamp;Swamp;Plains;Plains;Plains;Plains", "Demonic Tutor;Pacifism;Raise the Alarm", "Craw Wurm")
    b.send({"t": "setup", "lines": []}) if False else None
    def pick(m):
        if m["kind"] == "choose":
            idx = [i for i, it in enumerate(m["items"]) if it["label"].startswith("Forest") or (it.get("card") or {}).get("name") == "Forest"]
            if idx: return idx[:1]
        return NotImplemented
    seen = record(b, pick)
    n = len(b.me()["hand"])
    click(b, hand(b, "Demonic Tutor")); pay(b, auto=True); pass_until_empty(b)
    show_asks(seen)
    search = next((a for a in seen if a["kind"] == "choose" and len(a["items"]) > 5), None)
    check(search is not None and all(it.get("card") for it in search["items"]), "the library search is a list of real cards")
    check(any(c["name"] == "Forest" for c in b.me()["hand"]) and len(b.me()["hand"]) == n, "the chosen card is in my hand")
    b.ask_handler = None
    click(b, hand(b, "Pacifism"))
    wurm = theirs(b, 0, "Craw Wurm")
    check(wurm["id"] in b.state["prompt"]["selectableCards"], "Pacifism asks for a creature to enchant")
    click(b, wurm); pay(b, auto=True); pass_until_empty(b)
    aura = next((c for p in b.state["players"] for c in p["battlefield"] if c["name"] == "Pacifism"), None)
    check(aura is not None and aura.get("attachedTo") == wurm["id"], "Pacifism is attached to the Craw Wurm")
    click(b, hand(b, "Raise the Alarm")); pay(b, auto=True); pass_until_empty(b)
    toks = [c for c in b.me()["battlefield"] if c["token"]]
    check(len(toks) == 2 and all(c["power"] == 1 for c in toks), f"two 1/1 tokens ({[(c['name'], c['power']) for c in toks]})")


def t_graveyard_sacrifice(b):
    print("== flashback from the graveyard, sacrifice as a cost, legend rule")
    board(b, "Island;Island;Island;Viscera Seer;Memnite;Isamaru, Hound of Konda;Plains", "Isamaru, Hound of Konda",
          extra=["p0graveyard=Think Twice"])
    tt = next(c for c in b.me()["graveyard"] if c["name"] == "Think Twice")
    b.send({"t": "ok"}) if False else None
    n = len(b.me()["hand"])
    s = click(b, tt, 0.8)
    print("   prompt:", msg(b)[:90])
    pay(b); pass_until_empty(b)
    check(len(b.me()["hand"]) == n + 1 and any(c["name"] == "Think Twice" for c in b.me()["exile"]), "flashback drew a card and exiled Think Twice")
    seen = record(b)
    click(b, mine(b, "Viscera Seer"), 0.8)
    p = b.state["prompt"]
    print("   prompt:", msg(b)[:100], "| selectable:", len(p["selectableCards"])); show_asks(seen)
    mem = mine(b, "Memnite")
    check(mem["id"] in p["selectableCards"], "Viscera Seer asks what to sacrifice")
    click(b, mem)
    if b.state["prompt"]["okEnabled"] and "priority" not in msg(b).lower() and not b.state["stack"]: b.send({"t": "ok"})
    end = time.time() + 10
    while time.time() < end and (b.state["stack"] or "top" in msg(b).lower()):
        if b.state["prompt"]["okEnabled"]: b.send({"t": "ok"})
        b.settle(0.5)
    check(any(c["name"] == "Memnite" for c in b.me()["graveyard"]), "Memnite was sacrificed")
    seen.clear()
    click(b, hand(b, "Isamaru, Hound of Konda")); pay(b, auto=True); pass_until_empty(b)
    show_asks(seen); print("   prompt:", msg(b)[:100])
    b.ask_handler = None
    p = b.state["prompt"]
    check("legendary" in p["message"] and len(p["selectableCards"]) == 2, "the legend rule asks which one stays")
    if p["selectableCards"]: b.send({"t": "card", "id": p["selectableCards"][0]})
    b.settle(0.8)
    dogs = [c for c in b.me()["battlefield"] if c["name"].startswith("Isamaru")]
    check(len(dogs) == 1 and any(c["name"].startswith("Isamaru") for c in b.me()["graveyard"]), f"legend rule left one Isamaru ({len(dogs)})")


def attack(b, attackers, defender=None):
    """From my main phase: declare these creatures as attackers (at `defender`, else the first opponent) and play combat out."""
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    if defender is not None:
        b.send({"t": "player", "id": defender["id"]}); b.settle(0.4)
    for c in attackers: click(b, c, 0.4)
    declared = {c["attacker"]: c.get("defenderPlayer") for c in b.state["combat"]}
    b.send({"t": "ok"})
    b.wait(lambda s: s["gameOver"] or (s["phase"] in ("MAIN2", "END_OF_TURN") and s["prompt"]["okEnabled"]), "combat to finish", 30, idle_ok=True)
    b.settle(0.5)
    return declared


def cmd_damage(p): return {int(k): v for k, v in p["commanderDamage"].items()}
def commander_ids(p): return [c["id"] for c in p["commanders"]]
def fate(p): return ("lost" if p["lost"] else "in") + "/" + str(p.get("lossReason"))


def t_commander_21(b):
    print("== commander damage: 21 from one commander")
    board(b, "Isamaru, Hound of Konda|IsCommander|Counters:P1P1=19;Forest")
    dog = mine(b, "Isamaru, Hound of Konda")
    check(dog["power"] == 21 and dog["id"] in commander_ids(b.me()), f"my commander is a 21/21 ({dog['power']})")
    check(all("lossReason" not in p and "won" not in p for p in b.state["players"]), "nobody has a loss reason while everyone is playing")
    attack(b, [dog])
    p1 = b.opp(0)
    print("   opponent 1:", p1["life"], "life,", fate(p1), "| commander damage:", p1["commanderDamage"])
    check(cmd_damage(p1) == {dog["id"]: 21}, "opponent 1 took 21 commander damage, recorded under my commander's card id")
    check(p1["life"] == 19 and p1["lost"], f"opponent 1 is out of the game at {p1['life']} life")
    check(p1.get("lossReason") == "commanderDamage", f"the reason sent is commander damage ({p1.get('lossReason')})")
    check(not b.state["gameOver"] and not any(p["lost"] for p in b.state["players"] if p["id"] != p1["id"]), "everyone else is still in")
    fresh_game(b)


def t_commander_20_plus_1(b):
    print("== commander damage: 20 from one commander and 1 from another")
    board(b, "Isamaru, Hound of Konda|IsCommander|Counters:P1P1=18;Mountain;Mountain;Mountain", "Act of Treason",
          extra=["p2battlefield=Rhys the Redeemed|IsCommander"])
    dog = mine(b, "Isamaru, Hound of Konda"); rhys = theirs(b, 1, "Rhys the Redeemed")
    check(rhys["id"] in commander_ids(b.opp(1)) and rhys["power"] == 1, "opponent 2's commander is a 1/1")
    click(b, hand(b, "Act of Treason")); click(b, rhys); pay(b); pass_until_empty(b)
    rhys = mine(b, "Rhys the Redeemed")
    attack(b, [dog, rhys])
    p1 = b.opp(0)
    print("   opponent 1:", p1["life"], "life,", fate(p1), "| commander damage:", p1["commanderDamage"])
    check(cmd_damage(p1) == {dog["id"]: 20, rhys["id"]: 1}, "20 from my commander and 1 from the other are kept apart")
    check(p1["life"] == 19 and not p1["lost"] and "lossReason" not in p1, f"21 in total from two commanders does not end their game ({p1['life']} life)")


def t_commander_noncombat(b):
    print("== commander damage: damage outside combat does not count")
    board(b, "Kamahl, Pit Fighter|IsCommander;Mountain")
    kamahl = mine(b, "Kamahl, Pit Fighter")
    check(kamahl["id"] in commander_ids(b.me()), "Kamahl is my commander")
    click(b, kamahl)
    b.send({"t": "player", "id": b.opp(0)["id"]}); b.settle(0.5)
    pay(b); pass_until_empty(b)
    p1 = b.opp(0)
    print("   opponent 1:", p1["life"], "life | commander damage:", p1["commanderDamage"])
    check(p1["life"] == 37, f"Kamahl's ability dealt 3 to opponent 1 ({p1['life']})")
    check(p1["commanderDamage"] == {}, "and none of it is commander damage")
    board(b, "Kamahl, Pit Fighter|IsCommander;Mountain")
    kamahl = mine(b, "Kamahl, Pit Fighter")
    attack(b, [kamahl])
    p1 = b.opp(0)
    check(p1["life"] == 34 and cmd_damage(p1) == {kamahl["id"]: 6}, f"the same commander attacking for 6 does count ({p1['life']} life, {p1['commanderDamage']})")


def t_commander_control(b):
    print("== commander damage: the count stays with the commander when someone else controls it")
    board(b, "Rhys the Redeemed|IsCommander;Mountain;Mountain;Mountain", "Act of Treason",
          "Isamaru, Hound of Konda|IsCommander|Counters:P1P1=9")
    dog = theirs(b, 0, "Isamaru, Hound of Konda"); p1, p2 = b.opp(0), b.opp(1)
    check(commander_ids(p1) == [dog["id"]] and dog["id"] not in commander_ids(b.me()), "the 11/11 is opponent 1's commander, not mine")
    click(b, hand(b, "Act of Treason")); click(b, dog); pay(b); pass_until_empty(b)
    dog = mine(b, "Isamaru, Hound of Konda")
    check(dog["controller"] == b.state["me"] and dog["owner"] == p1["id"], "I control it for the turn; opponent 1 still owns it")
    attack(b, [dog], defender=p2)
    p2 = b.opp(1)
    print("   opponent 2:", p2["life"], "life | commander damage:", p2["commanderDamage"], "| my commanders:", commander_ids(b.me()))
    check(cmd_damage(p2) == {dog["id"]: 11}, "opponent 2's 11 is recorded under opponent 1's commander")
    check(commander_ids(b.opp(0)) == [dog["id"]] and len(b.me()["commanders"]) == 1, "it is still listed as opponent 1's commander, and mine is unchanged")
    b.send({"t": "endTurn"})
    def back(s):
        o1 = [p for p in s["players"] if p["id"] != s["me"]][0]
        return any(c["id"] == dog["id"] and c["controller"] == o1["id"] for c in o1["battlefield"])
    b.wait(back, "the commander to go back to opponent 1", 40, idle_ok=True)
    p2 = b.opp(1)
    check(cmd_damage(p2).get(dog["id"], 0) >= 11 and len(p2["commanderDamage"]) == 1,
          f"after control went back, opponent 2 still has that damage from it ({p2['commanderDamage']})")
    b.wait(lambda s: s["gameOver"] or (s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]),
           "my next main phase", 120, idle_ok=True)
    # opponent 1 may finish opponent 2 with its commander on its own turn (11 more makes 22); the next board needs all four
    if b.state["gameOver"] or any(p["lost"] for p in b.state["players"]):
        print("   (opponent 1's commander went on to put opponent 2 out; starting a fresh game)")
        fresh_game(b)


def t_commander_partners(b):
    print("== commander damage: partners are counted separately")
    board(b, "Thrasios, Triton Hero|IsCommander|Counters:P1P1=19;Tymna the Weaver|IsCommander|Counters:P1P1=18;Forest", extra=["p1life=100"])
    thrasios = mine(b, "Thrasios, Triton Hero"); tymna = mine(b, "Tymna the Weaver")
    check(sorted(commander_ids(b.me())) == sorted([thrasios["id"], tymna["id"]]), "both partners are my commanders")
    check(thrasios["power"] == 20 and tymna["power"] == 20, "each has 20 power")
    attack(b, [thrasios, tymna])
    p1 = b.opp(0)
    print("   opponent 1:", p1["life"], "life,", fate(p1), "| commander damage:", p1["commanderDamage"])
    check(cmd_damage(p1) == {thrasios["id"]: 20, tymna["id"]: 20}, "20 from each partner, under two card ids")
    check(p1["life"] == 60 and not p1["lost"], f"40 commander damage from one player's two commanders does not end their game ({p1['life']} life)")
    b.wait(lambda s: s["phase"] in ("MAIN2", "END_OF_TURN") and s["prompt"]["okEnabled"] and not s["stack"], "Tymna's trigger to be done", 20, idle_ok=True)


def fresh_game(b):
    """The board cannot be replaced once a player is out (the setup wants all four), so start another game."""
    b.send({"t": "quitMatch"}); b.settle(1.0)
    b.state = None
    b.send({"t": "start", "human": b.decks[0], "ai": b.decks[1:4], "seed": 7})
    b.wait(lambda s: not s["gameOver"] and s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]
           and not any(p["lost"] for p in s["players"]), "my first main phase of a fresh game", 120, idle_ok=True)


def t_loss_reasons(b):
    print("== why a player is out: an empty library, poison, another player winning")
    board(b, "Glistener Elf;Island;Island;Island;Island", "Thassa's Oracle;Words of Wisdom",
          extra=["p1counters=POISON=9", "p2library=", "p0library=Forest;Forest;Forest"])
    check(list(b.opp(0)["counters"].values()) == [9], f"opponent 1 starts with nine poison counters ({b.opp(0)['counters']})")
    click(b, hand(b, "Words of Wisdom"))
    b.send({"t": "player", "id": b.state["me"]}); b.settle(0.5)
    pay(b); pass_until_empty(b)
    p2 = b.opp(1)
    check(p2["lost"] and p2.get("lossReason") == "decking" and p2["life"] == 40, f"made to draw from an empty library: out, reason decking ({fate(p2)})")
    attack(b, [mine(b, "Glistener Elf")])
    p1 = b.opp(0)
    check(p1["lost"] and p1.get("lossReason") == "poison" and p1["life"] == 40, f"a tenth poison counter: out, reason poison ({fate(p1)})")
    check(not b.state["gameOver"], "two players are out and the game goes on")
    click(b, hand(b, "Thassa's Oracle")); pay(b)
    b.wait(lambda s: s["gameOver"], "the game to end", 30, idle_ok=True)
    b.settle(0.5)
    me, p3 = b.me(), b.opp(2)
    print("   me:", {k: me.get(k) for k in ("lost", "won", "winSource")}, "| opponent 3:", fate(p3), p3.get("lossSource"))
    check(me.get("won") is True and me.get("winSource") == "Thassa's Oracle" and not me["lost"], "I won, and the state names the card that did it")
    check(p3["lost"] and p3.get("lossReason") == "opponentWon" and p3.get("lossSource") == "Thassa's Oracle", "the last opponent lost because I won, with the card named")
    check(b.opp(0).get("lossReason") == "poison" and b.opp(1).get("lossReason") == "decking", "the earlier losses keep their own reasons")
    fresh_game(b)


def defend(b, p0bf, p1bf, life=4):
    """Opponent 1's turn with a board that makes the AI attack me; returns at my declare-blockers prompt."""
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             f"p0life={life}", "p1life=40", "p2life=40", "p3life=40", f"p0battlefield={p0bf}", "p0hand=",
             f"p1battlefield={p1bf}", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    first = p0bf.split(";")[0]
    # let the setup finish before pressing anything: it is applied on another engine thread
    b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["life"] == life and any(c["name"] == first for c in next(p for p in s["players"] if p["id"] == s["me"])["battlefield"]), "defence board", 20)
    b.settle(1.0)
    return b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_BLOCKERS" and s["combat"] and "block" in s["prompt"]["message"].lower()
                  and any(c["name"] == first for c in next(p for p in s["players"] if p["id"] == s["me"])["battlefield"]),
                  "declare-blockers prompt", 40, idle_ok=True)


def block(b, attacker_name, blocker, n=0):
    att = [c for c in b.opp(0)["battlefield"] if c["name"] == attacker_name and c["attacking"]][n]
    b.send({"t": "card", "id": att["id"]}); b.settle(0.4)
    b.send({"t": "card", "id": blocker["id"]}); b.settle(0.4)
    return att


def after_combat(b):
    return b.wait(lambda s: s["gameOver"] or s["phase"] in ("MAIN2", "END_OF_TURN", "CLEANUP") or not s["combat"], "combat to finish", 30, idle_ok=True) and b.settle(0.5)


def t_first_strike_deathtouch(b):
    print("== blocking with first strike and with deathtouch")
    s = defend(b, "White Knight;Typhoid Rats;Wall of Stone;Wall of Stone", "Grizzly Bears;Craw Wurm;Hill Giant;Hill Giant;Hill Giant", life=4)
    names = [c["name"] for c in b.opp(0)["battlefield"] if c["attacking"]]
    print("   attackers:", names)
    if "Grizzly Bears" not in names or "Craw Wurm" not in names:
        check(False, "the AI attacked with both the Bears and the Wurm (needed for this scenario)"); b.send({"t": "ok"}); after_combat(b); return
    block(b, "Grizzly Bears", mine(b, "White Knight")); block(b, "Craw Wurm", mine(b, "Typhoid Rats"))
    block(b, "Hill Giant", mine(b, "Wall of Stone", 0), 0); block(b, "Hill Giant", mine(b, "Wall of Stone", 1), 1)
    phases = set()
    b.send({"t": "ok"})
    end = time.time() + 30
    while time.time() < end:
        s = b.settle(0.2); phases.add(s["phase"])
        if s["phase"] in ("MAIN2", "END_OF_TURN", "CLEANUP") or s["activePlayer"] != b.opp(0)["id"]: break
        if s["prompt"]["okEnabled"] and b.q.empty(): b.send({"t": "ok"})
    b.settle(0.5)
    check(any(c["name"] == "White Knight" for c in b.me()["battlefield"]) and any(c["name"] == "Grizzly Bears" for c in b.opp(0)["graveyard"]),
          "White Knight killed the Bears first and survived")
    check(any(c["name"] == "Craw Wurm" for c in b.opp(0)["graveyard"]) and any(c["name"] == "Typhoid Rats" for c in b.me()["graveyard"]),
          "Typhoid Rats traded with the Craw Wurm through deathtouch")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next main phase", 120, idle_ok=True)


def t_split_block_damage(b):
    print("== one blocker, two attackers: I split its damage")
    s = defend(b, "Palace Guard;Bonesplitter|AttachedTo:1", "Memnite;Memnite;Craw Wurm;Craw Wurm;Craw Wurm", life=3) if False else \
        defend(b, "Avatar of Hope;Wall of Stone;Wall of Stone", "Grizzly Bears;Grizzly Bears;Hill Giant;Hill Giant;Hill Giant", life=4)
    guard = mine(b, "Avatar of Hope")
    bears = [c for c in b.opp(0)["battlefield"] if c["name"] == "Grizzly Bears" and c["attacking"]]
    print("   attackers:", [c["name"] for c in b.opp(0)["battlefield"] if c["attacking"]])
    if len(bears) < 2:
        check(False, "the AI attacked with both Bears (needed for this scenario)"); b.send({"t": "ok"}); after_combat(b); return
    for a in bears:
        b.send({"t": "card", "id": a["id"]}); b.settle(0.4); b.send({"t": "card", "id": guard["id"]}); b.settle(0.4)
    both = [c for c in b.state["combat"] if guard["id"] in c["blockers"]]
    check(len(both) == 2, "Avatar of Hope blocks both Bears")
    def pick(m):
        if m["kind"] != "distribute": return NotImplemented
        return [2, 2] if len(m["items"]) == 2 else NotImplemented
    block(b, "Hill Giant", mine(b, "Wall of Stone", 0), 0); block(b, "Hill Giant", mine(b, "Wall of Stone", 1), 1)
    seen = record(b, pick)
    b.send({"t": "ok"}); after_combat(b); b.ask_handler = None
    d = next((a for a in seen if a["kind"] == "distribute"), None)
    if d: print("   damage ask:", d["title"], [(i["label"], i.get("lethal")) for i in d["items"]], "rule:", d.get("rule"), "total", d["total"])
    check(d is not None and d["total"] == 4 and len(d["items"]) == 2, "I was asked to split the blocker's 4 damage between the two attackers")
    check(sum(1 for c in b.opp(0)["graveyard"] if c["name"] == "Grizzly Bears") == 2, "both Bears died to my 2/2 split")
    check(not b.me()["lost"] and b.me()["life"] == 1, f"I survived at 1 ({b.me()['life']})")
    b.wait(lambda s: s["gameOver"] or (s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]), "my next main phase", 120, idle_ok=True)


def t_deathtouch_trample(b):
    print("== attacking with deathtouch and trample")
    board(b, "Bow of Nylea;Colossal Dreadmaw;Forest", "", "Craw Wurm", extra=["p1life=6"])
    b.send({"t": "setup", "lines": []}) if False else None
    maw = mine(b, "Colossal Dreadmaw")
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    click(b, maw)
    def pick(m):
        if m["kind"] != "distribute": return NotImplemented
        out, left = [], m["total"]
        for it in m["items"]:
            n = left if it.get("defender") else min(left, it.get("lethal", 0))
            out.append(n); left -= n
        return out
    seen = record(b, pick)
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] in ("MAIN2", "END_OF_TURN") and s["prompt"]["okEnabled"], "combat to finish", 30, idle_ok=True)
    b.ask_handler = None
    d = next((a for a in seen if a["kind"] == "distribute"), None)
    print("   p1 life before 6, now", b.opp(0)["life"], "lost" if b.opp(0)["lost"] else "")
    if not d:
        print("   (the AI did not block, so there was no split to make)"); check(b.opp(0)["life"] == 0, "unblocked Dreadmaw was lethal"); return
    print("   damage ask:", [(i["label"], i.get("lethal"), i.get("defender")) for i in d["items"]], "rule:", d.get("rule"))
    check(d["items"][0].get("lethal") == 1, "with deathtouch, 1 damage counts as lethal to the blocker")
    check(b.opp(0)["life"] == 1, f"1 to the Wurm, 5 trampled over ({b.opp(0)['life']})")
    check(any(c["name"] == "Craw Wurm" for c in b.opp(0)["graveyard"]), "the Wurm died to 1 deathtouch damage")


def t_monarch_vote(b):
    print("== monarch and voting")
    # (eight lands: with six, Thorn's {3}{B} left a Swamp and a Plains, and Council's Judgment's {1}{W}{W} was only
    # ever "paid" by pressing the disabled Auto twice, which the bridge used to carry out)
    board(b, "Swamp;Swamp;Swamp;Plains;Plains;Plains;Plains;Plains", "Thorn of the Black Rose;Council's Judgment", "Craw Wurm;Sol Ring",
          extra=["p2battlefield=Hill Giant"])
    click(b, hand(b, "Thorn of the Black Rose")); pay(b, auto=True); pass_until_empty(b)
    # the enters trigger goes on the stack after the creature resolves
    end = time.time() + 8
    while time.time() < end and not any("monarch" in c["name"].lower() for c in b.me()["command"]):
        s = b.settle(0.4)
        if s["stack"] and s["prompt"]["okEnabled"]: b.send({"t": "ok"})
    print("   my command zone:", [c["name"] for c in b.me()["command"]], "| battlefield:", [c["name"] for c in b.me()["battlefield"] if not c.get("land")], "| log:", [l[:110] for l in b.log][-7:])
    check(any("monarch" in c["name"].lower() for c in b.me()["command"]), "becoming the monarch shows as a marker in my command zone")
    def pick(m):
        if m["kind"] == "choose":
            idx = [i for i, it in enumerate(m["items"]) if "Sol Ring" in it["label"]]
            if idx: return idx[:1]
        return NotImplemented
    seen = record(b, pick)
    click(b, hand(b, "Council's Judgment")); pay(b, auto=True)
    end = time.time() + 15
    while time.time() < end and (b.state["stack"] or not b.state["prompt"]["okEnabled"]):
        s = b.settle(0.4); p = s["prompt"]
        todo = [c for c in p["selectableCards"] if c not in p["chosen"]]
        ring = [c["id"] for c in b.opp(0)["battlefield"] if c["name"] == "Sol Ring"]
        if todo and not s["prompt"]["okEnabled"]: b.send({"t": "card", "id": ring[0] if ring and ring[0] in todo else todo[0]})
        elif p["okEnabled"]: b.send({"t": "ok"})
    b.ask_handler = None
    show_asks(seen); print("   prompt:", msg(b)[:80], "| exiled:", [c["name"] for p in b.state["players"] for c in p["exile"]], "| log:", [l for l in b.log if "vote" in l.lower()][-4:])
    exiled = [c["name"] for p in b.state["players"] for c in p["exile"]]
    check(len(exiled) >= 1, f"the vote resolved and exiled something ({exiled})")
    votes = [n["message"] for n in getattr(b, "notices", []) if "Votes so far" in (n.get("message") or "")]
    check(len(votes) == 3, f"each opponent's vote is announced ({len(votes)})")
    check(votes and votes[-1].endswith("Votes so far: Sol Ring 4") and " voted for Sol Ring\n" in votes[-1],
          f"in plain words with a tally ({votes[-1] if votes else None!r})")
    check(not any("(" in v or "{" in v for v in votes), "without Forge's internal ids or brackets")
    check(any("vote" in l.lower() for l in b.log), "the log records the votes")
    n = b.me()["handCount"]
    # "End turn" is Forge's pass-until-end-of-turn yield, and Forge ends that yield when an opponent casts a spell,
    # attacks or reveals something (its "interrupt" settings); the person then presses End turn again. Once, with
    # twelve suites running, the turn stood at my priority with an empty stack after the first press (A12's open
    # part, not reproduced since): the press is repeated when the game waits for me again, and the count is printed.
    presses = 0
    end = time.time() + 60
    while time.time() < end and b.state["activePlayer"] == b.state["me"]:
        b.send({"t": "endTurn"}); presses += 1
        try: b.wait(lambda s: s["activePlayer"] != s["me"], "my turn to end", 10, idle_ok=False)
        except SystemExit as e:  # Bridge.wait's timeout
            p = b.state["prompt"]
            print(f"   end turn press {presses} did not end the turn: phase {b.state['phase']}, stack {len(b.state['stack'])}, ok {p['okEnabled']}, prompt {msg(b)[:60]!r} ({type(e).__name__})")
            if b.state["stack"] and p["okEnabled"]: b.send({"t": "ok"})
    print(f"   end turn pressed {presses} time(s)")
    check(b.state["activePlayer"] != b.state["me"], "my turn ended")
    check(b.me()["handCount"] == n + 1, f"the monarch drew a card at end of turn ({n} -> {b.me()['handCount']})")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next main phase", 120, idle_ok=True)


def t_goad(b):
    print("== goad")
    board(b, "Mountain;Mountain;Mountain;Mountain;Wall of Stone", "Disrupt Decorum", "Craw Wurm;Hill Giant")
    click(b, hand(b, "Disrupt Decorum")); pay(b, auto=True); pass_until_empty(b)
    wurm = theirs(b, 0, "Craw Wurm")
    print("   Wurm text after goad:", wurm["text"].replace("\r\n", " | ")[-110:])
    b.send({"t": "endTurn"})
    # Read opponent 1's first attack after the goad from the log. (A combat snapshot can go by between two
    # state messages, and a later attack does not count: the goad ends at my next turn, after which those
    # creatures may attack me again.)
    def first_attack():
        cast = max((i for i, l in enumerate(b.log) if "goad Craw Wurm" in l or "goads Craw Wurm" in l), default=None)   # "You goad", "Estrid goads"
        if cast is None: return None
        return next((l for l in b.log[cast:] if l.startswith("COMBAT") and "to attack" in l), None)
    end = time.time() + 60
    while first_attack() is None and time.time() < end:
        b.pump(0.3); s = b.state
        if s and s["prompt"]["okEnabled"] and b.q.empty(): b.send({"t": "ok"}); b.settle(0.3)
    attack = first_attack() or ""
    print("   opponent 1's first attack after the goad:", attack[:170])
    check("Craw Wurm" in attack and "Hill Giant" in attack, "both goaded creatures attacked")
    check(bool(attack) and "attack You" not in attack, "and neither attacked me")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next main phase", 120, idle_ok=True)


def t_killed(b):
    print("== being killed by combat damage")
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=3", "p1life=40", "p2life=40", "p3life=40", "p0battlefield=Forest", "p0hand=",
             "p1battlefield=Craw Wurm;Craw Wurm;Hill Giant", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    s = b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"], "me to die", 40, idle_ok=True)
    print("   my life:", b.me()["life"], "| gameOver:", s["gameOver"], "| prompt:", {k: v for k, v in s["prompt"].items() if v not in ([], "", False, 0, None)})
    check(b.me()["life"] <= 0 and not s["gameOver"], "I am dead and the game goes on without me")
    check(b.me().get("lossReason") == "life", f"the reason sent is my life total ({b.me().get('lossReason')})")
    t = s["turn"]
    s = b.wait(lambda s: s["turn"] >= t + 2 or s["gameOver"], "the AIs to keep taking turns", 60, idle_ok=False)
    check(True, f"the AIs kept playing with no input from me (turn {s['turn']})")
    check(not s["prompt"]["okEnabled"] and not s["prompt"]["selectableCards"], "I am not being prompted any more")


def t_mulligan(b):
    print("== mulligan to six")
    old = {p["name"] for p in b.state["players"]} - {"You"}
    b.send({"t": "quitMatch"}); b.settle(1.0); b.state = None
    b.send({"t": "start", "human": b.decks[8], "ai": b.decks[9:12], "seed": 5})
    taken = 0; bottomed = 0; seen_prompts = []; last = None
    end = time.time() + 60
    while time.time() < end:
        b.pump(0.3); s = b.state
        if not s or ({p["name"] for p in s["players"]} & old) or not b.q.empty(): continue
        p = s["prompt"]; m = p["message"].lower(); labels = ((p["okLabel"] or "") + "/" + (p["cancelLabel"] or "")).lower()
        key = (p["message"], tuple(p["chosen"]))
        if key == last: continue
        last = key
        if s["me"] in p["selectablePlayers"]:
            b.send({"t": "player", "id": s["me"]})
        elif "mulligan" in labels:
            seen_prompts.append((p["message"].replace("\n", " ")[-50:], p["okLabel"], p["cancelLabel"], b.me()["handCount"]))
            keep = taken >= 2
            if not keep: taken += 1
            b.send({"t": ("ok" if keep else "cancel") if "mulligan" in (p["cancelLabel"] or "").lower() else ("cancel" if keep else "ok")})
        elif "bottom" in m:
            seen_prompts.append((p["message"].replace("\n", " ")[:50], p["okLabel"], p["cancelLabel"], len(p["selectableCards"]), p.get("min"), p.get("max")))
            todo = [c for c in p["selectableCards"] if c not in p["chosen"]]
            if not p["okEnabled"] and todo:
                bottomed += 1; b.send({"t": "card", "id": todo[0]})
            elif p["okEnabled"]:
                b.send({"t": "ok"})
        elif s["phase"] and s["turn"] >= 1 and "keep" not in m:
            break
    for sp in seen_prompts: print("   prompt:", sp)
    s = b.settle(0.5)
    drew = 1 if s["activePlayer"] == s["me"] and s["phase"] not in ("UNTAP", "UPKEEP") else 0
    print("   mulligans taken:", taken, "| cards put on the bottom:", bottomed, "| hand:", b.me()["handCount"], "| turn", s["turn"], s["phase"], "active", s["activePlayer"])
    check(taken == 2, "took two mulligans")
    check(bottomed == 1, "the second mulligan (the first is free in Commander) made me put one card on the bottom")
    check(b.me()["handCount"] - drew == 6, f"I start with six cards ({b.me()['handCount']}, drew {drew})")


TESTS = {f.__name__[2:]: f for f in [t_setup_state, t_you_wording, t_target_creature, t_target_player_cancel, t_x_spell, t_counter_own_spell, t_commander,
                                     t_abilities, t_undo_mana, t_scry_modal, t_end_turn_discard, t_planeswalker, t_vehicle, t_respond, t_tutor_aura_tokens,
                                     t_graveyard_sacrifice, t_first_strike_deathtouch, t_split_block_damage, t_deathtouch_trample,
                                     t_commander_20_plus_1, t_commander_noncombat, t_commander_control, t_commander_partners,
                                     t_commander_21, t_loss_reasons, t_monarch_vote, t_goad, t_concede_dialog, t_restart, t_killed, t_mulligan]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(900, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Bridge()
    code = 0
    try:
        start(b)
        for n in names:
            try:
                TESTS[n](b)
            except SystemExit as ex:
                print("  FAIL", n, "aborted:", ex); check.failed += 1
                b.ask_handler = None
            except Exception as ex:
                import traceback; traceback.print_exc()
                print("  FAIL", n, "crashed:", repr(ex)); check.failed += 1
                b.ask_handler = None
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code or (1 if check.failed else 0))
