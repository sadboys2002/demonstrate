#!/usr/bin/env python3
"""Scripted check of how the AI defends itself (docs/open-bugs.md, group C2), each on a fixed board with the real AI.
In the blocking boards I attack one opponent with named creatures and only look at the blocks it declares; the seat
matters: opponent 1 has its own turn next, opponent 3 has two more players' turns to live through first. In the
others opponent 1 takes a turn (what it leaves at home, what it spends its mana on) or answers my attack.
Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: defence_test.py [name ...]   (no names = all)"""
import os, re, sys, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/defence_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, fresh_game


def times(card, n): return ";".join([card] * n)
def named(player, name): return [c for c in player["battlefield"] if c["name"] == name]
def has(player, name): return bool(named(player, name))
def over(s): return s["gameOver"] or any(p["lost"] for p in s["players"])
def out(p): return "out" if p["lost"] else "in"


class Table(Bridge):
    """Keeps the combat lines of the log since the last board."""
    combat_log = []
    def pump(self, timeout):
        m = super().pump(timeout)
        if m and m["t"] == "state":
            for e in m["log"]:
                if e["type"] == "COMBAT": self.combat_log += [l for l in e["text"].split("\n") if l.strip()]
        return m


def my_turn(b, timeout=240):
    """Wait until a board can be set: I hold priority in a main phase of my own turn with an empty stack."""
    for _ in range(3):
        if b.state and over(b.state): fresh_game(b)
        b.wait(lambda s: over(s) or (s["activePlayer"] == s["me"] and s["phase"] in ("MAIN1", "MAIN2") and s["prompt"]["okEnabled"] and not s["stack"]),
               "a main phase of mine", timeout, idle_ok=True)
        if not over(b.state): return
    raise SystemExit("no game to set a board up in")


def board(b, bfs, hands=("", "", "", ""), lives=(40, 40, 40, 40), extra=(), think=False, active="p0", phase="MAIN1", turn=5, seed=None):
    my_turn(b)
    keys = {l.split("=")[0] for l in extra}
    lines = [f"turn={turn}", f"activeplayer={active}", f"activephase={phase}", "removesummoningsickness=true"]
    for i in range(4):
        lines += [f"p{i}life={lives[i]}", f"p{i}battlefield={bfs[i]}", f"p{i}hand={hands[i]}"]
    lines += [f"p{i}library={LIB}" for i in range(4) if f"p{i}library" not in keys] + list(extra)
    cmd = {"t": "setup", "lines": lines}
    if not think: cmd["ai"] = "rules"
    if seed is not None: cmd["seed"] = seed      # the board's dice: it plays the same way every time
    b.log = []; b.combat_log = []
    b.send(cmd)
    b.wait(lambda s: s["turn"] == turn and all(p["life"] == lives[i] for i, p in enumerate(s["players"])), "the new board", 30, idle_ok=False)
    b.settle(0.4)


def seat(b, i): return b.state["players"][i]


def attack(b, target, attackers, ai_bf, life=40, my_bf="", ai_hand="", others=("", ""), other_lives=(40, 40), my_life=40,
           extra=(), think=False, at=None):
    """I attack the player in seat `target` (1 or 3) with the named creatures of mine; the other two opponents get
    `others`. `at` names a planeswalker of the defender's to send them at. Returns what the defender did:
    {"blocks": {attacker name: [blocker names]}, "life": .., "lost": .., "player": ..}."""
    mine = ";".join(x for x in ["Forest", my_bf, ";".join(attackers)] if x)
    rest = [i for i in (1, 2, 3) if i != target]
    bfs = [mine, "", "", ""]; lives = [my_life, 40, 40, 40]; hands = ["", "", "", ""]
    bfs[target] = ai_bf; lives[target] = life; hands[target] = ai_hand
    for i, bf, l in zip(rest, others, other_lives): bfs[i] = bf; lives[i] = l
    board(b, bfs, hands, lives, extra, think)
    me = b.me(); them = seat(b, target)
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare-attackers prompt", 30)
    if at:
        b.send({"t": "card", "id": named(them, at)[0]["id"]})
    else:
        b.send({"t": "player", "id": them["id"]})
    b.settle(0.3)
    count = {}
    for name in attackers:
        name = name.split("|")[0]
        k = count.get(name, 0); count[name] = k + 1
        b.send({"t": "card", "id": named(me, name)[k]["id"]}); b.settle(0.2)
    declared = len(b.state["combat"])
    if declared != len(attackers): print(f"   (declared {declared} of {len(attackers)} attackers)")
    b.send({"t": "ok"})
    def answer(m):   # my damage assignment: the default
        return NotImplemented
    b.wait(lambda s: over(s) or s["phase"] in ("MAIN2", "END_OF_TURN") or s["activePlayer"] != s["me"], "combat to end", 120, idle_ok=True)
    b.settle(0.4)
    names = {c["name"] for c in them["battlefield"]}
    them = seat(b, target)
    blocks = {}
    for l in b.combat_log:
        m = re.match(r".* assigned (.*) to block (.*)\.$", l)
        if m: blocks.setdefault(m.group(2), []).extend(split_names(m.group(1), names))
    return {"blocks": blocks, "life": them["life"], "lost": them["lost"], "player": them, "log": list(b.combat_log)}


def split_names(text, names):
    """'A, B and C' as the log writes it, where a name may hold a comma itself (Ixhel, Scion of Atraxa)."""
    found = []
    for n in sorted(names, key=len, reverse=True):
        while n in text:
            found.append(n); text = text.replace(n, "", 1)
    return found


def show(r, life):
    b = "; ".join(f"{a} <- {'+'.join(x)}" for a, x in r["blocks"].items()) or "none"
    print(f"   blocks: {b} | life {life} -> {r['life']}, {'out' if r['lost'] else 'in'}")


def blockers(r): return [x for v in r["blocks"].values() for x in v]


# ---- C2.1

def t_lethal_trample(b, think=False):
    print("== C2.1 mill g304: at 5 life, Yidris (5/4 trample) and Sangromancer (3/3 flying) attack; Nemesis of Reason (3/7) is untapped" + (" (look-ahead)" if think else ""))
    r = attack(b, 1, ["Yidris, Maelstrom Wielder", "Sangromancer"], times("Island", 4) + ";Nemesis of Reason", life=5, think=think)
    show(r, 5)
    check("Nemesis of Reason" in blockers(r) and not r["lost"], "the Nemesis blocks Yidris and its controller lives")


def t_lethal_trample_think(b): t_lethal_trample(b, True)


def t_trade_at_40(b):
    print("== C2.1 at 40 life a Craw Wurm (6/4) attacks two Giant Spiders (2/4): the double block kills it for one Spider")
    r = attack(b, 1, ["Craw Wurm"], "Forest;Giant Spider;Giant Spider", life=40)
    show(r, 40)
    check(len(blockers(r)) == 2 and r["life"] == 40, "both Spiders block the Wurm")


def t_half_life(b):
    print("== C2.1 poison g302: at 24 life, 4/4, 4/4, 2/2 and 1/1 attack five untapped creatures (11 damage)")
    r = attack(b, 3, ["Hill Giant|Counters:P1P1=1", "Hill Giant|Counters:P1P1=1", "Grizzly Bears", "Memnite"],
               "Forest;Ixhel, Scion of Atraxa;Grizzly Bears;Grizzly Bears;Hill Giant;Memnite", life=24,
               others=("Forest;Craw Wurm;Craw Wurm", "Forest;Craw Wurm;Craw Wurm"))
    show(r, 24)
    check(len(r["blocks"]) >= 2, f"at least two attackers are blocked ({len(r['blocks'])})")
    check(r["life"] >= 20, f"it loses four life or less ({24 - r['life']})")


def t_round_chump_big(b):
    print("== C2.1 three opponents: at 10 life with one Grizzly Bears, my Craw Wurm attacks and the next player has two Bears: chump the Wurm now")
    r = attack(b, 3, ["Craw Wurm"], "Forest;Grizzly Bears", life=10, others=("Forest;Grizzly Bears;Grizzly Bears", "Forest"))
    show(r, 10)
    check(r["blocks"].get("Craw Wurm") == ["Grizzly Bears"] and r["life"] == 10, "the Bears block the Wurm")


def t_round_keep_blocker(b):
    print("== C2.1 three opponents: at 5 life with one Grizzly Bears, my Grizzly Bears attack and the next player has a Craw Wurm: the blocker is kept for the Wurm")
    r = attack(b, 3, ["Grizzly Bears"], "Forest;Grizzly Bears", life=5, others=("Forest;Craw Wurm", "Forest"))
    show(r, 5)
    check(not r["blocks"] and r["life"] == 3, "no block: 3 life and a blocker for the Wurm, not 5 life and none")
    print("   the same attack when its own turn is next (nobody else attacks before it untaps)")
    r = attack(b, 1, ["Grizzly Bears"], "Forest;Grizzly Bears", life=5, others=("Forest;Craw Wurm", "Forest"))
    show(r, 5)
    check(r["blocks"].get("Grizzly Bears") == ["Grizzly Bears"], "there it blocks")


def t_poison_block(b):
    print("== C2.1 poison: at 7 poison two Plague Stingers (1/1 flying, infect) attack two Giant Spiders (2/4 reach)")
    r = attack(b, 3, ["Plague Stinger", "Plague Stinger"], "Forest;Giant Spider;Giant Spider", life=40, extra=["p3counters=POISON=7"])
    show(r, 40)
    print("   log:", r["log"])
    check(len(blockers(r)) == 2 and r["player"]["counters"].get("Poison", 0) == 7, "both are blocked and no poison is added")


# ---- C2.2

def ai_turn(b, bf, hand="", life=40, bfs=("Forest", "", ""), lives=(40, 40, 40), think=False, extra=(), timeout=150, seed=None):
    """Opponent 1 gets this board at the end of my turn and plays one turn; I only pass. Returns opponent 1, and the
    attack it declared in b.combat_log."""
    board(b, [bfs[0], bf, bfs[1], bfs[2]], ["", hand, "", ""], [lives[0], life, lives[1], lives[2]], extra, think, phase="MAIN2", seed=seed)
    b.wait(lambda s: over(s) or s["turn"] > 6, "opponent 1's turn to end", timeout, idle_ok=True)
    b.settle(0.5)
    return seat(b, 1)


def attack_line(b): return next((l for l in b.combat_log if "to attack" in l), "")


def t_stay_home(b, think=False):
    print("== C2.2 Maze's End g304: at 17 life, Kenrith and a Hill Giant; the next player has 18 power in four attackers" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, "Plains;Forest;Kenrith, the Returned King;Hill Giant", life=17, think=think,
                bfs=("Forest", "Forest;Craw Wurm;Craw Wurm;Hill Giant;Hill Giant", "Forest;Gigantosaurus"))
    print(f"   attack: {attack_line(b)[:160]!r}")
    b.wait(lambda s: over(s) or s["turn"] > 7, "the next player's turn to end", 150, idle_ok=True)
    o = seat(b, 1)
    print(f"   after the next player's turn: {o['life']} life, {out(o)}; blocks: {[l[:90] for l in b.combat_log if 'to block' in l]}")
    check(not o["lost"], "it is still in the game after the counter-attack")


def t_stay_home_think(b): t_stay_home(b, True)


def t_all_in(b, think=False):
    print("== C2.2 a kill on one opponent (5 life, no blockers) with three Hill Giants; another has 12 power and it is at 9 life" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, "Forest;Hill Giant;Hill Giant;Hill Giant", life=9, think=think, lives=(40, 5, 40),
                bfs=("Forest", "Forest", "Forest;Craw Wurm;Craw Wurm"))
    line = attack_line(b); me = seat(b, 1)["name"]
    print(f"   attack: {line[:200]!r}; seat 3 (5 life): {out(seat(b, 2))}")
    check(line.startswith(me) and seat(b, 2)["lost"], "it attacked the opponent at 5 life, who is out")
    check(line.count("Hill Giant") == 2, f"with two of the three Giants ({line.count('Hill Giant')})")
    b.wait(lambda s: s["gameOver"] or seat(b, 1)["lost"] or s["turn"] > 8, "the last opponent's turn to end", 200, idle_ok=True)
    o = seat(b, 1)
    print(f"   after the Wurms' turn: {o['life']} life, {out(o)}")
    check(not o["lost"], "and it survives the Wurms' counter-attack")


def t_all_in_think(b): t_all_in(b, True)


GIDEON = "Gideon of the Trials|Counters:LOYALTY=3|ExecuteScript:3"


def t_emblem_walker(b):
    print("== C2.2 can't-lose g106: at -7 life behind Gideon's emblem, a Hill Giant attacks Gideon (3 loyalty); Grizzly Bears can block")
    r = attack(b, 1, ["Hill Giant"], "Plains;Grizzly Bears;" + GIDEON, life=-7, at="Gideon of the Trials")
    o = r["player"]
    show(r, -7)
    print(f"   Gideon in play: {has(o, 'Gideon of the Trials')}")
    check(not r["lost"] and has(o, "Gideon of the Trials"), "Gideon is still there and so is its controller")


def t_emblem_walker_home(b):
    print("== C2.2 at -7 life behind Gideon's emblem with one Grizzly Bears; an opponent has a Hill Giant: the Bears stay at home")
    o = ai_turn(b, "Plains;Grizzly Bears;" + GIDEON, life=-7, bfs=("Forest", "Forest;Hill Giant", "Forest"))
    print(f"   attack: {attack_line(b)[:160]!r}")
    b.wait(lambda s: over(s) or s["turn"] > 7, "the next player's turn to end", 150, idle_ok=True)
    o = seat(b, 1)
    print(f"   after the next player's turn: {out(o)}; Gideon in play: {has(o, 'Gideon of the Trials')}; {[l[:100] for l in b.combat_log]}")
    check(not o["lost"], "it is still in the game")


# ---- C2.3

def t_angel_block(b):
    print("== C2.3 can't-lose g101: at 3 life with Platinum Angel (4/4), an Air Elemental (4/4 flying) attacks")
    r = attack(b, 1, ["Air Elemental"], "Plains;Platinum Angel", life=3)
    show(r, 3)
    check("Platinum Angel" not in blockers(r) and has(r["player"], "Platinum Angel") and not r["lost"], "the Angel does not block and is still in play")
    print("   with a Wall of Stone beside it, attacked by a Rumbling Baloth (4/4): the Wall blocks, not the Angel")
    r = attack(b, 1, ["Rumbling Baloth"], "Plains;Platinum Angel;Wall of Stone", life=3)
    show(r, 3)
    check(blockers(r) == ["Wall of Stone"], "the Wall blocks alone")
    print("   a Grizzly Bears attacks: the Angel can block that safely")
    r = attack(b, 1, ["Grizzly Bears"], "Plains;Platinum Angel", life=3)
    show(r, 3)
    check(has(r["player"], "Platinum Angel"), "the Angel is still in play")


# ---- C2.4

def t_kenrith_life(b, think=False):
    print("== C2.4 Maze's End g401: at 5 life with Kenrith out and a hand to spend the mana on: it gains life" + (" (look-ahead)" if think else ""))
    lands = "Plains;Plains;Forest;Forest;Island;Swamp;Mountain;Forest"
    print("   Kenrith in hand with eight lands (the game): Kenrith and three mana for five life, or Kenrith and a Tireless Tracker")
    # Each board is set with a seed. How the fixed rules spend the mana hangs on coin flips Forge makes by design
    # (a counter on Kenrith in combat or not, a spell now or held), and without a seed the board got whatever the
    # games before it had left of the stream: at 30 life it sometimes put three counters on Kenrith, cast the Map
    # and used it up, and the check found nothing new in play (docs/open-bugs.md).
    o = ai_turn(b, lands, "Kenrith, the Returned King;Tireless Tracker;Expedition Map", life=5, think=think,
                bfs=("Forest;Thermo-Alchemist", "Forest", "Forest"), seed=1)
    print(f"   after its turn: {o['life']} life; in play: {[c['name'] for c in o['battlefield'] if c['name'] not in lands]}")
    check(o["life"] >= 9, f"it gained life with Kenrith ({o['life']})")
    print("   Kenrith already out")
    o = ai_turn(b, lands + ";Kenrith, the Returned King", "Tireless Tracker;Expedition Map;Grizzly Bears", life=5, think=think,
                bfs=("Forest;Thermo-Alchemist", "Forest", "Forest"), seed=1)
    gained = [l for l in b.log if l.startswith("LIFE") and "Kenrith" not in l]
    print(f"   after its turn: {o['life']} life; in play: {[c['name'] for c in o['battlefield'] if c['name'] not in lands]}")
    check(o["life"] >= 9, f"it gained life with Kenrith ({o['life']})")
    print("   at 30 life nothing is held back for the lifegain")
    o = ai_turn(b, lands + ";Kenrith, the Returned King", "Tireless Tracker;Expedition Map;Grizzly Bears", life=30, think=think, seed=1)
    cast = [n for n in ("Tireless Tracker", "Expedition Map", "Grizzly Bears") if any(l.startswith("STACK_ADD") and f"cast {n}" in l for l in b.log)]
    print(f"   after its turn: {o['life']} life; in play: {[c['name'] for c in o['battlefield'] if c['name'] not in lands]}; cast: {cast}")
    check(any(has(o, n) for n in ("Tireless Tracker", "Expedition Map", "Grizzly Bears")), "it casts from its hand as before")
    check(bool(cast), "and the log has the cast")


def t_kenrith_life_think(b): t_kenrith_life(b, True)


# ---- C2.5

def t_heroic(b, think=False):
    print("== C2.5 poison g305: Heroic Intervention in hand, a Hill Giant attacks, nothing blocks: it is not cast" + (" (look-ahead)" if think else ""))
    r = attack(b, 1, ["Hill Giant"], "Forest;Forest;Grizzly Bears;Memnite", life=26, ai_hand="Heroic Intervention", think=think)
    o = r["player"]
    show(r, 26)
    cast = any("Heroic Intervention" in l for l in b.log)
    print(f"   Heroic Intervention cast: {cast}; hand {o['handCount']}")
    check(not cast and o["handCount"] == 1, "Heroic Intervention is still in hand")


def t_heroic_think(b): t_heroic(b, True)


def t_heroic_used(b):
    print("== C2.5 Heroic Intervention is still cast when Wrath of God is on the stack")
    from play_test import click, hand, pay
    board(b, ["Plains;Plains;Plains;Plains", "Forest;Forest;Grizzly Bears;Hill Giant", "", ""], ["Wrath of God", "Heroic Intervention", "", ""])
    click(b, hand(b, "Wrath of God")); pay(b, auto=True)
    b.settle(0.5)
    b.wait(lambda s: not s["stack"] and s["prompt"]["okEnabled"], "the Wrath to resolve", 60, idle_ok=True)
    o = seat(b, 1)
    cast = any("Heroic Intervention" in l for l in b.log)
    print(f"   Heroic Intervention cast: {cast}; creatures left: {[c['name'] for c in o['battlefield'] if c['name'] != 'Forest']}")
    check(cast and has(o, "Hill Giant"), "it was cast and the creatures lived")


TESTS = {f.__name__[2:]: f for f in [t_lethal_trample, t_lethal_trample_think, t_trade_at_40, t_half_life, t_round_chump_big, t_round_keep_blocker,
                                     t_poison_block, t_stay_home, t_stay_home_think, t_all_in, t_all_in_think, t_emblem_walker, t_emblem_walker_home,
                                     t_angel_block, t_kenrith_life, t_kenrith_life_think, t_heroic, t_heroic_think, t_heroic_used]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(3600, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Table()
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
