#!/usr/bin/env python3
"""Scripted check of AI misplays that lose a won game or throw the AI out (docs/open-bugs.md, group C1), each on a
fixed board where opponent 1, a real AI, takes its turn and I only pass: Lich's Mastery exiling itself, Transcendence
beside a "can't lose" card, Maze's End with the tenth Gate in the library, Abyssal Persecutor with opponents at 0,
lethal poison (creatures that can't block, a player the AI was not looking at, two players at once), a library its
own draw triggers would empty, Angel's Grace under a lethal attack, Enchanter's Bane at lethal, Treasures beside
Revel in Riches, Angel of Destiny far below its life, Door to Nothingness when the strongest opponent can't be
targeted. Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: wins_test.py [name ...]   (no names = all)"""
import os, sys, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/wins_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, fresh_game

MITE = "T:c_1_1_a_phyrexian_mite_toxic_noblock"
TREASURE = "T:c_a_treasure_sac"
GATES = ["Azorius Guildgate", "Boros Guildgate", "Dimir Guildgate", "Golgari Guildgate", "Gruul Guildgate",
         "Izzet Guildgate", "Orzhov Guildgate", "Rakdos Guildgate", "Selesnya Guildgate", "Simic Guildgate"]


def times(card, n): return ";".join([card] * n)
def named(player, name): return [c for c in player["battlefield"] if c["name"] == name]
def has(player, name): return bool(named(player, name))
def poison(p): return p["counters"].get("Poison", 0)
def over(s): return s["gameOver"] or any(p["lost"] for p in s["players"])


def my_main(b, timeout=180):
    for _ in range(3):
        if b.state and over(b.state): fresh_game(b)
        # an AI may still win on the way there with what the last board left it
        b.wait(lambda s: over(s) or (s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]),
               "my main phase", timeout, idle_ok=True)
        if not over(b.state): return
    raise SystemExit("no game to set a board up in")


def ai_turn(b, p1bf, p1hand="", think=False, life=39, lives=(40, 40, 40), bfs=("Forest", "", ""), extra=(), timeout=120,
            turns=1, active="p0", phase="MAIN2", casts=None, cmd_extra=None):
    """Opponent 1 gets this board. The turn before its own is ending (mine, unless `active` says otherwise), so it has
    a whole turn with its upkeep and draw; then it plays `turns` turns and I only pass. With `think` the opponents
    look ahead as they do in a real game, otherwise they follow Forge's fixed rules. Returns opponent 1."""
    my_main(b)
    keys = {l.split("=")[0] for l in extra}
    lines = ["turn=5", f"activeplayer={active}", f"activephase={phase}", "removesummoningsickness=true",
             f"p0life={lives[0]}", f"p1life={life}", f"p2life={lives[1]}", f"p3life={lives[2]}",
             f"p0battlefield={bfs[0]}", "p0hand=", f"p1battlefield={p1bf}", f"p1hand={p1hand}",
             f"p2battlefield={bfs[1]}", "p2hand=", f"p3battlefield={bfs[2]}", "p3hand="]
    lines += [f"p{i}library={LIB}" for i in range(4) if f"p{i}library" not in keys] + list(extra)
    cmd = {"t": "setup", "lines": lines}
    if not think: cmd["ai"] = "rules"
    if casts: cmd["casts"] = casts      # how often a player's commander has been cast before, e.g. {"p1": 2}
    if cmd_extra: cmd.update(cmd_extra)  # more of the setup command's keys, e.g. {"pileOn": 0}
    b.log = []; b.seen = []
    b.send(cmd)
    one = b.opp(0)["id"]
    b.wait(lambda s: b.opp(0)["life"] == life and s["turn"] == 5, "the new board", 30, idle_ok=True)
    first = 5 if active == "p0" else 4      # the turn counter when opponent 1's turn begins is one more
    t0 = time.time()
    b.wait(lambda s: over(s) or s["turn"] > first + 1 + 4 * (turns - 1), "opponent 1's turn to end", timeout * turns, idle_ok=True)
    b.settle(0.5)
    ai_turn.secs = time.time() - t0
    return b.opp(0)


class Table(Bridge):
    """Keeps every attack declaration since the last board: a whole game can go by between two looks at the log."""
    seen = []
    def pump(self, timeout):
        m = super().pump(timeout)
        if m and m["t"] == "state":
            self.seen += [e["text"].replace("\n", " ") for e in m["log"] if e["type"] == "COMBAT" and "to attack" in e["text"]]
        return m


def attacks(b): return b.seen


STRONG = "Forest;Forest;Forest;Forest;Forest;Forest;Sol Ring;Craw Wurm;Serra Angel;Hill Giant"   # the opponent Forge's attack code looks at first


def out(p): return "out" if p["lost"] else "in"
def table(b): return [(p["life"], poison(p), out(p)) for p in b.state["players"]]


# ---- C1.1

def t_lich(b, think=False):
    print("== C1.1 Lich's Mastery: eight life lost at its upkeep, eight cards to exile; the Mastery is not one of them" + (" (look-ahead)" if think else ""))
    bf = times("Swamp", 6) + ";Lich's Mastery;Grizzly Bears;Hill Giant;Sol Ring"
    grave = ["p1graveyard=Forest;Forest;Forest;Grizzly Bears"]
    o = ai_turn(b, bf, "Hill Giant;Swamp", think=think, life=22, bfs=("Forest;" + times("Sulfuric Vortex", 4), "", ""), extra=grave)
    kept = has(o, "Lich's Mastery")
    print(f"   opponent 1: {o['life']} life, {out(o)}; Lich's Mastery in play: {kept}; permanents left: {len(o['battlefield'])}, hand {o['handCount']}")
    check(o["life"] == 14, f"it lost eight life ({o['life']})")
    check(not o["lost"] and has(o, "Lich's Mastery"), "Lich's Mastery is still there and its controller is in the game")
    # the Vortexes would go on until nothing is left to exile: take them away before the next board
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1"] + [f"p{i}life=40" for i in range(4)] + [f"p{i}battlefield=" for i in range(4)] \
        + [f"p{i}hand=" for i in range(4)] + [f"p{i}library={LIB}" for i in range(4)]
    if not over(b.state): b.send({"t": "setup", "lines": lines, "ai": "rules"})


def t_lich_think(b): t_lich(b, True)


# ---- C1.2

def t_transcendence(b):
    print("== C1.2 Transcendence stays in hand beside a card that says 'you can't lose the game'")
    lands = times("Plains", 7)
    o = ai_turn(b, lands, "Transcendence", life=4)
    check(has(o, "Transcendence"), "alone at 4 life it is cast (the card's own hint: not above 5 life)")
    o = ai_turn(b, lands + ";Platinum Angel", "Transcendence", life=4)
    check(not has(o, "Transcendence") and o["handCount"] >= 1, "beside Platinum Angel it stays in hand")
    o = ai_turn(b, lands + ";Herald of Eternal Dawn", "Transcendence", life=4, think=True)
    check(not has(o, "Transcendence") and o["handCount"] >= 1, "beside Herald of Eternal Dawn too, with the look-ahead on")


# ---- C1.3

def maze(b, think, kenrith=False, phase="MAIN2"):
    bf = ";".join(GATES[:9]) + ";Maze's End;Forest;Forest;Forest" + (";Kenrith, the Returned King" if kenrith else "")
    lib = ["p1library=" + ";".join(["Forest"] * 12 + [GATES[9]] + ["Forest"] * 12)]
    # a hand to spend the mana on: in the games Maze's End was tapped for mana on the turns it would have won
    spells = "Craw Wurm;Hill Giant;Serra Angel;Divination;Lightning Bolt;Giant Growth;Grizzly Bears"
    o = ai_turn(b, bf, spells, think=think, extra=lib, bfs=("Forest", "Hill Giant", "Hill Giant"), timeout=240, phase=phase)
    s = b.state
    print(f"   after its turn ({ai_turn.secs:.0f} s): game over: {s['gameOver']}; opponent 1 won: {o.get('won')} with {o.get('winSource')}; Gates: {sum(1 for c in o['battlefield'] if 'Gate' in c['name'])}")
    check(s["gameOver"] and o.get("won") is True and o.get("winSource") == "Maze's End", "it activated Maze's End and won")


def t_mazes_end(b):
    print("== C1.3 Maze's End with nine Gates and the tenth in the library: the activation wins")
    maze(b, False)


def t_mazes_end_think(b):
    print("== C1.3 the same with the look-ahead on and Kenrith to spend mana on")
    maze(b, True, kenrith=True)


def t_mazes_end_own_turn(b):
    print("== C1.3 the board arrives in its own upkeep (no end step before it): it still activates, before it spends the mana")
    for think in (False, True):
        my_main(b)
        bf = ";".join(GATES[:9]) + ";Maze's End;Forest;Forest;Forest;Kenrith, the Returned King"
        lines = ["turn=6", "activeplayer=p1", "activephase=UPKEEP", "removesummoningsickness=true", "p0life=40", "p1life=39", "p2life=40", "p3life=40",
                 "p0battlefield=Forest", "p0hand=", f"p1battlefield={bf}", "p1hand=Craw Wurm;Hill Giant;Serra Angel;Divination;Lightning Bolt;Giant Growth;Grizzly Bears",
                 "p2battlefield=Hill Giant", "p2hand=", "p3battlefield=Hill Giant", "p3hand=",
                 "p1library=" + ";".join(["Forest"] * 12 + [GATES[9]] + ["Forest"] * 12)] + [f"p{i}library={LIB}" for i in (0, 2, 3)]
        cmd = {"t": "setup", "lines": lines}
        if not think: cmd["ai"] = "rules"
        b.log = []
        b.send(cmd)
        b.wait(lambda s: over(s) or s["turn"] > 6, "opponent 1's turn to end", 240, idle_ok=True)
        b.settle(0.5)
        o = b.opp(0); s = b.state
        print(f"   {'look-ahead' if think else 'fixed rules'}: game over: {s['gameOver']}; won: {o.get('won')} with {o.get('winSource')}; cast instead: {[l[:60] for l in b.log if l.startswith('STACK_ADD')][:6]}")
        check(s["gameOver"] and o.get("won") is True and o.get("winSource") == "Maze's End", "it activated Maze's End and won")


def t_mazes_end_eight(b):
    print("== C1.3 with eight Gates the activation does not win: Maze's End is not returned in the main phase")
    bf = ";".join(GATES[:8]) + ";Maze's End;Forest;Forest;Forest"
    lib = ["p1library=" + ";".join(["Forest"] * 12 + [GATES[9]] + ["Forest"] * 12)]
    o = ai_turn(b, bf, "", extra=lib)
    check(not b.state["gameOver"], "nobody has won")
    check(sum(1 for c in o["battlefield"] if "Guildgate" in c["name"]) <= 9, "at most one more Gate")


# ---- C1.4

def t_persecutor(b):
    print("== C1.4 Abyssal Persecutor, every opponent at 0 or less, Viscera Seer beside it: it is sacrificed")
    o = ai_turn(b, times("Swamp", 4) + ";Abyssal Persecutor;Viscera Seer", "", lives=(0, -3, 0))
    end = time.time() + 5   # the opponents go out one after another: a snapshot can fall between two of them
    while not b.state["gameOver"] and time.time() < end: b.pump(0.3)
    s = b.state; o = b.opp(0)
    print(f"   table (life, poison, in/out): {table(b)}; Persecutor in play: {has(o, 'Abyssal Persecutor')}")
    check(not has(o, "Abyssal Persecutor"), "the Persecutor is gone")
    check(s["gameOver"] and o.get("won") is True, "and its controller has won")


def t_persecutor_think(b):
    print("== C1.4 the same with the look-ahead on, one opponent at 0: that one goes")
    o = ai_turn(b, times("Swamp", 4) + ";Abyssal Persecutor;Viscera Seer", "", lives=(40, -3, 40), think=True, timeout=200)
    print(f"   table: {table(b)}; Persecutor in play: {has(o, 'Abyssal Persecutor')}")
    check(b.opp(1)["lost"], "the opponent at -3 is out")


def t_persecutor_kept(b):
    print("== C1.4 with nobody at 0 the Persecutor stays")
    o = ai_turn(b, times("Swamp", 4) + ";Abyssal Persecutor;Viscera Seer", "", lives=(40, 12, 40))
    check(has(o, "Abyssal Persecutor"), "it is not sacrificed")


# ---- C1.5

def t_poison_mites(b, think=False):
    print("== C1.5 six Mites that can't block, an opponent at 7 poison with three blockers: the attack is lethal" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Plains", 4) + ";" + times(MITE, 6), "", think=think, bfs=(STRONG, "Forest;" + times("Grizzly Bears", 3), STRONG),
                extra=["p2counters=POISON=7"], timeout=200)
    first = (attacks(b) or [""])[0]
    print(f"   table: {table(b)}; first attack: {first[:150]!r}")
    check(b.opp(1)["name"] in first and b.opp(1)["lost"], "the Mites went at the opponent at 7 poison, who is out")


def t_poison_mites_think(b): t_poison_mites(b, True)


def t_poison_rex(b, think=False):
    print("== C1.5 Tyrranax Rex (toxic 4, trample), one opponent at 8 poison with a chump blocker: it goes at that one" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Forest", 7) + ";Tyrranax Rex", "", think=think, bfs=(STRONG, STRONG, "Forest;Grizzly Bears"),
                lives=(40, 40, 60), extra=["p3counters=POISON=8"], timeout=200)
    first = (attacks(b) or [""])[0]
    print(f"   table: {table(b)}; first attack: {first[:150]!r}")
    check(b.opp(2)["name"] in first and b.opp(2)["lost"], "the Rex went at the opponent at 8 poison, who is out")


def t_poison_rex_think(b): t_poison_rex(b, True)


def t_poison_split(b, think=False):
    print("== C1.5 ten Mites, one opponent at 7 poison and one at 8, no blockers: the attack is split and both go" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Plains", 4) + ";" + times(MITE, 10), "", think=think, bfs=("Forest;Wall of Stone", "Forest", "Forest"),
                extra=["p2counters=POISON=7", "p3counters=POISON=8"], timeout=200)
    first = (attacks(b) or [""])[0]
    print(f"   table: {table(b)}; first attack: {first[:260]!r}")
    check(b.opp(1)["name"] in first and b.opp(2)["name"] in first, "the first attack went at both poisoned opponents")
    check(b.opp(1)["lost"] and b.opp(2)["lost"], "and both are out")


def t_poison_split_think(b): t_poison_split(b, True)


# ---- C1.6

def t_decking(b, think=False):
    print("== C1.6 two cards left in the library, Beast Whisperer and Guardian Project out: no creature is cast into them" + (" (look-ahead)" if think else ""))
    bf = times("Forest", 8) + ";Beast Whisperer;Guardian Project"
    o = ai_turn(b, bf, "Grizzly Bears;Craw Wurm", think=think, extra=["p1library=Forest;Forest;Forest"], timeout=200)
    print(f"   opponent 1: {out(o)}, library {o['libraryCount']}, hand {o['handCount']}, creatures: {[c['name'] for c in o['battlefield'] if c['name'] in ('Grizzly Bears', 'Craw Wurm')]}")
    check(not o["lost"], "it did not draw from an empty library")
    check(o["libraryCount"] >= 1, f"and its library is not empty ({o['libraryCount']})")
    o = ai_turn(b, bf, "Grizzly Bears;Craw Wurm", think=think, timeout=200)
    check(has(o, "Craw Wurm") or has(o, "Grizzly Bears"), "with thirty cards in the library the creatures are cast as before")


def t_decking_think(b): t_decking(b, True)


def t_genesis_wave(b):
    print("== C1.6 Genesis Wave with twelve cards in the library and eighteen mana: X leaves a library")
    bf = times("Forest", 21)
    lib = ["p1library=" + ";".join(["Forest", "Grizzly Bears", "Craw Wurm"] * 4)]
    o = ai_turn(b, bf, "Genesis Wave", extra=lib)
    print(f"   opponent 1: {out(o)}, library {o['libraryCount']}, graveyard {o.get('graveyardCount')}")
    check(not o["lost"] and o["libraryCount"] >= 4, f"at least four cards are left ({o['libraryCount']})")


# ---- C1.7

def t_angels_grace(b, think=False):
    print("== C1.7 Angel's Grace: cast when my attack would kill" + (" (look-ahead)" if think else ""))
    my_main(b)
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=40", "p1life=3", "p2life=40", "p3life=40", "p0battlefield=Forest;Craw Wurm", "p0hand=",
             "p1battlefield=Plains;Plains;Plains", "p1hand=Angel's Grace", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="]
    b.log = []
    cmd = {"t": "setup", "lines": lines + [f"p{i}library={LIB}" for i in range(4)]}
    if not think: cmd["ai"] = "rules"
    b.send(cmd)
    b.wait(lambda s: has(b.me(), "Craw Wurm") and s["prompt"]["okEnabled"] and s["phase"] == "MAIN1", "the board", 20)
    b.settle(0.4)
    wurm = named(b.me(), "Craw Wurm")[0]; one = b.opp(0)["id"]
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare-attackers prompt", 20)
    b.send({"t": "player", "id": one}); b.settle(0.3)
    b.send({"t": "card", "id": wurm["id"]}); b.settle(0.4)
    b.send({"t": "ok"})
    b.wait(lambda s: over(s) or s["phase"] in ("MAIN2", "END_OF_TURN") or s["activePlayer"] != s["me"], "combat to end", 60, idle_ok=True)
    b.settle(0.5)
    o = b.opp(0)
    cast = any("Angel's Grace" in l for l in b.log)
    print(f"   opponent 1: {o['life']} life, {out(o)}; Angel's Grace cast: {cast}")
    check(cast and not o["lost"] and o["life"] == 1, "it cast Angel's Grace and is at 1 life")


def t_angels_grace_think(b): t_angels_grace(b, True)


# ---- C1.8

def t_enchanters_bane(b):
    print("== C1.8 Enchanter's Bane on Sanguine Bond: at 5 life the Bond is sacrificed, at 40 the damage is taken")
    for life, want in ((5, False), (40, True)):
        o = ai_turn(b, times("Swamp", 5) + ";Sanguine Bond", "", life=life, bfs=("Forest", "Mountain;Mountain;Enchanter's Bane", ""),
                    active="p3", phase="MAIN2", turns=1)
        # p3's turn ends, then mine, then opponent 1's, then opponent 2's with the Bane's end step
        b.wait(lambda s: over(s) or s["turn"] > 8, "opponent 2's end step", 200, idle_ok=True)
        o = b.opp(0)
        print(f"   at {life} life: now {o['life']}, {out(o)}; Sanguine Bond in play: {has(o, 'Sanguine Bond')}")
        if want: check(has(o, "Sanguine Bond") and o["life"] == life - 5, "at 40 life it keeps the Bond and takes 5")
        else: check(not o["lost"] and not has(o, "Sanguine Bond"), "at 5 life it sacrifices the Bond and lives")


# ---- C1.9

def t_revel_in_hand(b):
    print("== C1.9 Revel in Riches in hand, five Swamps, ten Treasures: the Treasures are not spent on other spells")
    o = ai_turn(b, times("Swamp", 5) + ";" + times(TREASURE, 10), "Revel in Riches;Sengir Vampire;Bog Imp")
    n = sum(1 for c in o["battlefield"] if c["name"].startswith("Treasure"))
    print(f"   Revel in play: {has(o, 'Revel in Riches')}; Treasures left: {n}; also cast: {[c['name'] for c in o['battlefield'] if c['name'] in ('Sengir Vampire', 'Bog Imp')]}")
    check(has(o, "Revel in Riches"), "Revel in Riches was cast")
    check(n == 10, f"all ten Treasures are still there ({n})")


def t_revel_sacrifice(b):
    print("== C1.9 Revel in Riches out with ten Treasures: neither Deadly Dispute nor Ruthless Knave sacrifices one")
    o = ai_turn(b, times("Swamp", 5) + ";Revel in Riches;Ruthless Knave;" + times(TREASURE, 10), "Deadly Dispute")
    n = sum(1 for c in o["battlefield"] if c["name"].startswith("Treasure"))
    print(f"   Treasures left: {n}; Knave in play: {has(o, 'Ruthless Knave')}; hand {o['handCount']}; game over: {b.state['gameOver']}")
    check(n >= 10, f"ten or more Treasures are still there ({n})")


# ---- C1.10

def t_angel_of_destiny(b):
    print("== C1.10 Angel of Destiny (wins at 55 life) stays in hand at 13 life and is cast at 45")
    lands = times("Plains", 7)
    o = ai_turn(b, lands + ";Serra Angel", "Angel of Destiny", life=13)
    check(not has(o, "Angel of Destiny") and o["handCount"] >= 1, "at 13 life it stays in hand")
    o = ai_turn(b, lands + ";Serra Angel", "Angel of Destiny", life=45)
    check(has(o, "Angel of Destiny"), "at 45 life it is cast")


# ---- C1.12

def t_door(b, think=False):
    print("== C1.12 Door to Nothingness: the opponent with the most life has Leyline of Sanctity, so it goes at another" + (" (look-ahead)" if think else ""))
    lands = ";".join(["Plains", "Plains", "Island", "Island", "Swamp", "Swamp", "Mountain", "Mountain", "Forest", "Forest"])
    o = ai_turn(b, lands + ";Door to Nothingness", "", think=think, lives=(40, 60, 30), bfs=("Forest", "Forest;Leyline of Sanctity", "Forest;Craw Wurm;Serra Angel"), timeout=200)
    print(f"   table: {table(b)}; Door in play: {has(o, 'Door to Nothingness')}")
    lost = [p for p in b.state["players"] if p["lost"]]
    check(len(lost) == 1 and lost[0]["id"] != b.opp(1)["id"] and lost[0]["id"] != o["id"], "one other opponent lost to the Door")
    check(b.opp(2)["lost"], "the one with the board (a Wurm and an Angel), not the one with a single Forest")


def t_door_think(b): t_door(b, True)


TESTS = {f.__name__[2:]: f for f in [t_lich, t_lich_think, t_transcendence, t_mazes_end, t_mazes_end_think, t_mazes_end_own_turn, t_mazes_end_eight,
                                     t_persecutor, t_persecutor_think, t_persecutor_kept,
                                     t_poison_mites, t_poison_mites_think, t_poison_rex, t_poison_rex_think, t_poison_split, t_poison_split_think,
                                     t_decking, t_decking_think, t_genesis_wave, t_angels_grace, t_angels_grace_think, t_enchanters_bane,
                                     t_revel_in_hand, t_revel_sacrifice, t_angel_of_destiny, t_door, t_door_think]}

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
