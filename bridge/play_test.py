#!/usr/bin/env python3
"""Scripted check of the non-combat human actions through the bridge, on fixed boards:
targeted spells, mana payment, X costs, the stack as a target, commander casting and tax,
activated abilities, equipment, scry, modal spells, undo, discard to hand size, pass-until-end-of-turn,
and starting a second game. usage: play_test.py [name ...]   (no names = all)"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start

LIB = ";".join(["Forest"] * 30)


def board(b, p0bf="", p0hand="", p1bf="", extra=(), life=40):
    """Replace the board; it is my first main phase afterwards and I hold priority."""
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
             f"p0life={life}", "p1life=40", "p2life=40", "p3life=40",
             f"p0battlefield={p0bf}", f"p0hand={p0hand}", f"p1battlefield={p1bf}", "p1hand=",
             "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)] + list(extra)
    b.marker = getattr(b, "marker", 0) + 1
    b.send({"t": "setup", "lines": lines})
    first = (p0hand or p0bf).split(";")[0].split("|")[0]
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


def t_restart(b):
    print("== concede, back to lobby, second game")
    b.wait(lambda s: s["prompt"]["okEnabled"] and s["activePlayer"] == s["me"], "my priority", 60, idle_ok=True)
    old = {p["name"] for p in b.state["players"]} - {"You"}
    b.send({"t": "concede"})
    s = b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"], "me to be out of the game", 15)
    check(not s["gameOver"], "after conceding I am out, and the three AIs play on")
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


TESTS = {f.__name__[2:]: f for f in [t_target_creature, t_target_player_cancel, t_x_spell, t_counter_own_spell, t_commander,
                                     t_abilities, t_undo_mana, t_scry_modal, t_end_turn_discard, t_restart]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(420, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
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
