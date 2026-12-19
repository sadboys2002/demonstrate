#!/usr/bin/env python3
"""Scripted check of how the AI reads the table (docs/open-bugs.md, group C3), each on a fixed board where opponent 1,
a real AI with three opponents, takes its turn and I only pass: whom it attacks (the player whose poison, mill or
Gates are about to win; the player its own poison is closest to finishing; the lobby's pile-on dial), where its poison creatures go when the
defender has a planeswalker, whom it drains, whom Court of Cunning mills, whose creature Swords to Plowshares takes,
what a Clone copies, and what a land tutor fetches in a Maze's End deck.
Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: table_test.py [name ...]   (no names = all)"""
import os, sys, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/table_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check, start
from wins_test import GATES, MITE, Table, ai_turn, attacks, has, named, out, over, poison, times

# The opponent Forge's attack code picks by the size of the board; nothing in it blocks a flyer.
BIG = times("Forest", 6) + ";Sol Ring;Craw Wurm;Craw Wurm;Hill Giant;Hill Giant"
SMALL = "Forest;Forest;Hill Giant"
ANGELS = times("Plains", 5) + ";" + times("Serra Angel", 3)
JACE = "Jace Beleren|Counters:LOYALTY=3"
WURMS = times("Craw Wurm", 10)


def own_attack(b, o):
    """The first attack opponent 1 declared since the board, as the log wrote it without its own name in front."""
    for a in attacks(b):
        if a.startswith(o["name"] + " assigned "): return a[len(o["name"]):]
    return ""


def at(b, text):
    """Which seats (0 = me, 1..3) an attack line names."""
    return [i for i, p in enumerate(b.state["players"]) if p["name"] in text]


def table(b): return [(p["life"], poison(p), p["libraryCount"], out(p)) for p in b.state["players"]]


def attack_board(b, title, bfs, think=False, bf=ANGELS, lives=(40, 40, 40), extra=(), cmd_extra=None):
    print("== " + title + (" (look-ahead)" if think else ""))
    o = ai_turn(b, bf, "", think=think, bfs=bfs, lives=lives, extra=extra, timeout=200, cmd_extra=cmd_extra)
    a = own_attack(b, o)
    print(f"   its attack: {a[:200]!r}; table (life, poison, library): {table(b)}")
    return a


# ---- C3.1 whom the opponents attack

def t_attack_poison_deck(b, think=False):
    a = attack_board(b, "C3.1 at 7 poison, three Serra Angels: one opponent has the big board, another three infect creatures",
                     (BIG, SMALL, "Swamp;Swamp;Ichorclaw Myr;Blight Mamba;Rot Wolf"), think, extra=["p1counters=POISON=7"])
    check(at(b, a) == [3], "the Angels go at the player whose poison is three counters from putting it out")


def t_attack_poison_deck_think(b): t_attack_poison_deck(b, True)


def t_attack_mill_deck(b):
    lib = ["p1library=" + times("Forest", 9)]
    a = attack_board(b, "C3.1 with eight cards left in its library: one opponent has the big board, another Sphinx's Tutelage and Hedron Crab",
                     (BIG, SMALL, "Island;Island;Island;Sphinx's Tutelage;Hedron Crab"), extra=lib)
    check(at(b, a) == [3], "the Angels go at the player who is emptying its library")


def t_attack_gate_deck(b, think=False):
    a = attack_board(b, "C3.1 one opponent has the big board, another Maze's End and eight Gates with different names",
                     (BIG, ";".join(GATES[:8]) + ";Maze's End", SMALL), think)
    check(at(b, a) == [2], "the Angels go at the player two Gates from winning")


def t_attack_gate_deck_think(b): t_attack_gate_deck(b, True)


def t_attack_no_progress(b):
    a = attack_board(b, "C3.1 the same themes with nothing to show yet (no poison given, a full library, two Gates): the board decides as before",
                     (BIG, "Swamp;Swamp;Ichorclaw Myr", GATES[0] + ";" + GATES[1] + ";Maze's End"))
    check(at(b, a) == [0], "the Angels go at the big board")


def t_attack_poisoned(b):
    a = attack_board(b, "C3.1 its own three Plague Stingers (flying, infect): one opponent has the big board, another six poison counters",
                     (BIG, SMALL, SMALL), bf=times("Swamp", 4) + ";" + times("Plague Stinger", 3), extra=["p3counters=POISON=6"])
    check(at(b, a) == [3], "the Stingers go at the player its poison is closest to finishing")
    check(poison(b.opp(2)) == 9, f"who is at nine counters now ({poison(b.opp(2))})")


def t_attack_low_life(b):
    a = attack_board(b, "C3.1 one opponent has the big board at 40 life, another a small one at 9",
                     (BIG, SMALL, SMALL), lives=(40, 40, 9))
    check(at(b, a) == [3], "the Angels go at the player at 9 life")


def pile_on(b, life, pile):
    return at(b, attack_board(b, f"S3a the lobby's pile-on dial at {pile}%: a big board, and a player at {life} life with a small "
                                 "one (out of the Angels' reach this turn)", (BIG, SMALL, SMALL), lives=(40, 40, life),
                              cmd_extra={"pileOn": pile}))


def t_pile_on_off(b): check(pile_on(b, 15, 0) == [0], "off: the Angels go at the big board")
def t_pile_on_standard(b): check(pile_on(b, 15, 100) == [3], "standard: the Angels go at the player at 15 life")
def t_pile_on_standard_20(b): check(pile_on(b, 20, 100) == [0], "standard: at 20 life the big board draws the attack")
def t_pile_on_double(b): check(pile_on(b, 20, 200) == [3], "double: the Angels go at the player at 20 life")


# ---- C3.5 poison creatures and planeswalkers

def t_poison_walkers(b, think=False):
    print("== C3.5 three Plague Stingers; every opponent has a Jace Beleren and no flyer" + (" (look-ahead)" if think else ""))
    side = "Forest;Hill Giant;" + JACE
    o = ai_turn(b, times("Swamp", 4) + ";" + times("Plague Stinger", 3), "", think=think, bfs=(side, side, side), timeout=200)
    a = own_attack(b, o)
    got = sorted(poison(p) for p in b.state["players"])
    print(f"   its attack: {a[:200]!r}; poison at the table: {got}")
    check(a and "Jace Beleren" not in a, "no Stinger attacks a planeswalker")
    check(sum(got) == 3, "three poison counters were given")


def t_poison_walkers_think(b): t_poison_walkers(b, True)


def t_walkers_mixed(b):
    print("== C3.5 two Mites (toxic 1) beside two Serra Angels: the Angels may go at Jace, the Mites go at the player")
    side = "Forest;" + JACE
    o = ai_turn(b, times("Plains", 5) + ";Serra Angel;Serra Angel;" + times(MITE, 2), "", bfs=(side, side, side), timeout=200)
    a = own_attack(b, o)
    got = sorted(poison(p) for p in b.state["players"])
    print(f"   its attack: {a[:240]!r}; poison at the table: {got}")
    check(sum(got) == 2, "both Mites gave their counter")


# ---- C3.2 drains and mills

WALL = "Forest;Wall of Stone"


def drain(b, source, lives, think=False, bfs=(WALL, WALL, WALL), extra=()):
    o = ai_turn(b, times("Swamp", 4) + ";" + source + ";" + times("Fountain of Renewal", 3), "", think=think, life=30, lives=lives,
                bfs=bfs, timeout=200, extra=extra)
    now = [p["life"] for p in b.state["players"]]
    print(f"   life before {(lives[0], 30, lives[1], lives[2])}, after {tuple(now)}")
    return o["life"] - 30      # how many drains of 1 there were


def t_drain(b, think=False):
    print("== C3.2 Sanguine Bond and Fountains of Renewal (drains of 1 in its upkeep); opponents at 40, 40 and 12" + (" (look-ahead)" if think else ""))
    n = drain(b, "Sanguine Bond", (40, 40, 12), think)
    check(n >= 2 and b.opp(2)["life"] == 12 - n and b.me()["life"] == 40 and b.opp(1)["life"] == 40, f"all {n} went at the player at 12")
    print("== C3.2 Vito with opponents at 40, 40 and 2: the drains kill")
    drain(b, "Vito, Thorn of the Dusk Rose|Tapped", (40, 40, 2), think)
    check(b.opp(2)["lost"], "the player at 2 is out")
    print("== C3.2 Sanguine Bond with opponents at 12, 40 and 40: the player at 12 is in another seat")
    n = drain(b, "Sanguine Bond", (12, 40, 40), think)
    check(n >= 2 and b.me()["life"] == 12 - n and b.opp(1)["life"] == 40 and b.opp(2)["life"] == 40, f"all {n} went at the player at 12")


def t_drain_think(b): t_drain(b, True)


def t_court_of_cunning(b):
    print("== C3.2 mill g302: Court of Cunning's upkeep trigger takes any number of players")
    o = ai_turn(b, "Island;Island;Island;Court of Cunning", "", bfs=("Forest", "Forest", "Forest"))
    libs = [p["libraryCount"] for p in b.state["players"]]
    print(f"   libraries after its turn (30 before; it drew one, and so has the next player by now): {libs}")
    check(libs[0] <= 28 and libs[2] <= 28 and libs[3] <= 28, "every opponent was milled two")
    check(libs[1] == 29, "and it did not mill itself")


# ---- C3.3 removal that gives life

def swords(b, lives):
    o = ai_turn(b, "Plains;Plains", "Swords to Plowshares", lives=lives, bfs=("Forest;Hill Giant", "Forest;Craw Wurm", "Forest;Hill Giant"), timeout=200,
                extra=["p1library=" + times("Plains", 20)])
    cast = [l[:110] for l in b.log if l.startswith("STACK_ADD") and "Swords" in l]
    print(f"   life after {[p['life'] for p in b.state['players']]}; cast: {cast}")
    return cast


def t_swords(b):
    print("== C3.3 Swords to Plowshares in hand; the best creature (a Craw Wurm) belongs to a player at 40 life: it takes the Wurm")
    swords(b, (40, 40, 40))
    check(b.opp(1)["life"] == 46 and not has(b.opp(1), "Craw Wurm"), "the Wurm is exiled and its controller is at 46")
    print("== C3.3 lifegain g100: the same with the Wurm's controller at 5 life")
    swords(b, (40, 5, 40))
    check(b.opp(1)["life"] <= 5, "the player at 5 was given no life")


def t_swords_only_target(b):
    print("== C3.3 the only creature at the table belongs to the player at 5 life: Swords stays in hand")
    o = ai_turn(b, "Plains;Plains", "Swords to Plowshares", lives=(40, 5, 40), bfs=("Forest", "Forest;Craw Wurm", "Forest"), timeout=200,
                extra=["p1library=" + times("Plains", 20)])
    print(f"   life after {[p['life'] for p in b.state['players']]}; Wurm in play: {has(b.opp(1), 'Craw Wurm')}")
    check(b.opp(1)["life"] <= 5 and has(b.opp(1), "Craw Wurm"), "the player at 5 was given no life")


# ---- C3.4 what a Clone copies

def clone(b, bf, hand, think=False, lib=None):
    o = ai_turn(b, bf, hand, think=think, bfs=("Forest;Craw Wurm", "Forest;Hill Giant", "Forest;Shivan Dragon"), timeout=240,
                extra=["p1library=" + (lib or times("Island", 20))])
    if os.environ.get("VERBOSE_LOG"): print("\n".join("      " + l for l in b.log[-40:]))
    print(f"   its creatures after the turn: {[c['name'] for c in o['battlefield'] if 'Creature' in c.get('type', '')]}, hand {o['handCount']}")
    return o


def t_clone_copies(b, think=False):
    print("== C3.4 Clone in hand, Biovisionary in play, a Shivan Dragon across the table: the Clone copies Biovisionary" + (" (look-ahead)" if think else ""))
    o = clone(b, times("Island", 4) + ";Forest;Biovisionary", "Clone", think)
    # with every suite running at once the board is looked at a turn or two later, and by then one of the two had
    # died in a double block: the one in the graveyard counts too
    dead = sum(1 for c in o.get("graveyard", []) if c["name"] in ("Biovisionary", "Clone"))
    check(len(named(o, "Biovisionary")) + dead == 2, f"two creatures named Biovisionary ({dead} of them dead since)")


def t_clone_copies_think(b): t_clone_copies(b, True)


def t_clone_waits(b, think=False):
    print("== C3.4 Clone and Biovisionary in hand, mana for one of them: Biovisionary is cast and the Clone waits for it" + (" (look-ahead)" if think else ""))
    o = clone(b, times("Island", 3) + ";Forest", "Clone;Biovisionary", think)
    check(has(o, "Biovisionary") and not has(o, "Shivan Dragon") and not has(o, "Craw Wurm"), "Biovisionary is out, nothing else was copied")
    print("== C3.4 with mana for both: Biovisionary first, then the Clone as a second one")
    o = clone(b, times("Island", 5) + ";Forest;Forest", "Clone;Biovisionary", think)
    # with every suite running at once the board is looked at a turn or two later, and by then one of the two had
    # died in a double block: the one in the graveyard counts too
    dead = sum(1 for c in o.get("graveyard", []) if c["name"] in ("Biovisionary", "Clone"))
    check(len(named(o, "Biovisionary")) + dead == 2, f"two creatures named Biovisionary ({dead} of them dead since)")


def t_clone_waits_think(b): t_clone_waits(b, True)


def t_clone_free(b):
    print("== C3.4 no Biovisionary in hand or in play: the Clone copies the best creature as before")
    o = clone(b, times("Island", 4) + ";Forest", "Clone")
    check(has(o, "Shivan Dragon"), "it is a Shivan Dragon")


# ---- C3.6 what a land tutor fetches

def tutor(b, bf, hand, lands, think=False, turns=1):
    """The library holds `lands` between Craw Wurms, so the land it plays is the one it fetched."""
    o = ai_turn(b, bf, hand, think=think, extra=["p1library=" + WURMS + ";" + lands + ";" + WURMS], timeout=200, turns=turns,
                bfs=("Forest;Wall of Stone", "Forest;Wall of Stone", "Forest;Wall of Stone"))
    print(f"   its lands after: {[c['name'] for c in o['battlefield'] if 'Land' in c.get('type', '')]}, hand {o['handCount']}")
    return o


def t_tutor_any_land(b, think=False):
    print("== C3.6 Expedition Map in a deck with Maze's End in the library and two Gates out: it fetches Maze's End" + (" (look-ahead)" if think else ""))
    o = tutor(b, times("Forest", 3) + ";" + GATES[0] + ";" + GATES[1] + ";Expedition Map", "", "Command Tower;Maze's End;Reliquary Tower;Forest", think, turns=2)
    check(has(o, "Maze's End"), "Maze's End is in play")


def t_tutor_any_land_think(b): t_tutor_any_land(b, True)


def t_tutor_gate(b, think=False):
    print("== C3.6 Open the Gates (a basic land or a Gate) with Maze's End in hand (where it is after every use) and one Gate out: a Gate with a new name, not a Plains" + (" (look-ahead)" if think else ""))
    o = tutor(b, times("Forest", 3) + ";Simic Guildgate", "Open the Gates;Maze's End", "Forest;Plains;Simic Guildgate;" + GATES[8] + ";Island", think, turns=2)
    check(has(o, GATES[8]), GATES[8] + " is in play")


def t_tutor_gate_think(b): t_tutor_gate(b, True)


def t_tutor_new_gate(b):
    print("== C3.6 Expedition Map with Maze's End already out: a Gate with a new name, not a second copy of one it has")
    o = tutor(b, times("Forest", 3) + ";Maze's End;" + GATES[0] + ";Expedition Map", "", "Command Tower;" + GATES[0] + ";" + GATES[9] + ";Reliquary Tower", turns=2)
    check(has(o, GATES[9]), GATES[9] + " is in play")


def t_tutor_no_maze(b):
    print("== C3.6 Open the Gates in a deck without Maze's End: a basic land as before")
    o = tutor(b, times("Forest", 3) + ";" + GATES[0], "Open the Gates;Serra Angel", "Plains;" + GATES[8] + ";Island")
    check(not has(o, GATES[8]) and (has(o, "Plains") or has(o, "Island")), "it took a basic")


# ---- S4 wins of other shapes (docs/ai-skill-todo.md): the table reads them as it reads Gates and Treasures

# six artifacts of one name, the first of them enchanted: two short of Mechanized Production's eight
PRODUCTION = "Island;Island;Mechanized Production|Id:901|AttachedTo:902;Fountain of Renewal|Id:902;" + times("Fountain of Renewal", 5)
ASCENDANCY = "Forest;Island;Simic Ascendancy|Counters:GROWTH=16"


def t_threat_production(b, think=False):
    a = attack_board(b, "S4 one opponent has the big board, another Mechanized Production and six artifacts of one name (it wins at eight)",
                     (BIG, PRODUCTION, SMALL), think)
    check(at(b, a) == [2], "the Angels go at the player two artifacts from winning")


def t_threat_production_think(b): t_threat_production(b, True)


def t_threat_counters(b):
    a = attack_board(b, "S4 one opponent has the big board, another Simic Ascendancy with 16 growth counters (it wins at twenty)",
                     (BIG, SMALL, ASCENDANCY))
    check(at(b, a) == [3], "the Angels go at the player four counters from winning")
    a = attack_board(b, "S4 the same with Darksteel Reactor at 17 charge counters (the twenty is an SVar of the card)",
                     (BIG, "Forest;Darksteel Reactor|Counters:CHARGE=17", SMALL))
    check(at(b, a) == [2], "the Angels go at the player three counters from winning")
    a = attack_board(b, "S4 the same with Twenty-Toed Toad, a 3/3 carrying 17 charge counters (it wins when it attacks with twenty)",
                     (BIG, SMALL, "Forest;Island;Twenty-Toed Toad|Counters:CHARGE=17|Tapped"))
    check(at(b, a) == [3], "the Angels go at the player three counters from winning")


def t_threat_angel_of_destiny(b):
    a = attack_board(b, "S4 one opponent has the big board, another Angel of Destiny (tapped) at 52 life: at 55 the players it attacks lose",
                     (BIG, "Plains;Plains;Angel of Destiny|Tapped", SMALL), lives=(40, 52, 40))
    check(at(b, a) == [2], "the Angels go at the player three life from that")


def t_threat_empty_library(b):
    print("== S4 Sanguine Bond and Fountains of Renewal; every opponent at 40, the third with Jace, Wielder of Mysteries and five cards in its library")
    n = drain(b, "Sanguine Bond", (40, 40, 40), bfs=(WALL, WALL, WALL + ";Jace, Wielder of Mysteries|Counters:LOYALTY=4"),
              extra=["p3library=" + times("Island", 5)])
    check(n >= 2 and b.opp(2)["life"] == 40 - n and b.me()["life"] == 40 and b.opp(1)["life"] == 40, f"all {n} went at the player whose empty library wins")


def t_threat_approach(b, think=False):
    print("== S4 Approach of the Second Sun: opponent 3 casts it for the first time, then opponent 1 attacks" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, ANGELS, "", think=think, bfs=(BIG, SMALL, times("Plains", 7)), active="p3", phase="MAIN1", timeout=200,
                extra=["p3hand=Approach of the Second Sun", "p3library=" + times("Plains", 20)])
    b.wait(lambda s: over(s) or s["turn"] > 7, "opponent 1's turn to end", 200, idle_ok=True)
    b.settle(0.5)
    cast = [l[:90] for l in b.log if l.startswith("STACK_ADD") and "Approach" in l]
    a = own_attack(b, o)
    print(f"   cast: {cast}; its attack: {a[:200]!r}; table (life, poison, library): {table(b)}")
    check(bool(cast), "opponent 3 cast the Approach")
    check(at(b, a) == [3], "the Angels go at the player who has cast it once")


def t_threat_approach_think(b): t_threat_approach(b, True)


def t_threat_nothing_yet(b):
    a = attack_board(b, "S4 the same cards with nothing to show yet (3 growth counters, two artifacts of one name, the Angel at 40 life): the board decides as before",
                     (BIG, "Forest;Simic Ascendancy|Counters:GROWTH=3;Mechanized Production|Id:901|AttachedTo:902;Fountain of Renewal|Id:902;Fountain of Renewal",
                      "Plains;Angel of Destiny|Tapped"))
    check(at(b, a) == [0], "the Angels go at the big board")


def t_threat_drain(b):
    print("== S4 Sanguine Bond and Fountains of Renewal; every opponent at 40, the third with Simic Ascendancy at 16 counters")
    n = drain(b, "Sanguine Bond", (40, 40, 40), bfs=(WALL, WALL, WALL + ";" + ASCENDANCY))
    check(n >= 2 and b.opp(2)["life"] == 40 - n and b.me()["life"] == 40 and b.opp(1)["life"] == 40, f"all {n} went at the player close to winning")


# ---- S4 removal goes at the card that is about to win (docs/ai-skill-todo.md)

MEMORIAL = "Forest;Akroma's Memorial"      # the most expensive artifact at the table: what a Disenchant took before


def removal(b, title, lands, hand, bfs, think=False, lives=(40, 40, 40)):
    print("== " + title + (" (look-ahead)" if think else ""))
    ai_turn(b, lands, hand, think=think, bfs=bfs, lives=lives, timeout=200, extra=["p1library=" + times("Plains", 20)])
    cast = [l[:120] for l in b.log if l.startswith("STACK_ADD") and hand in l]
    print(f"   cast: {cast}")
    return cast


def t_removal_production(b, think=False):
    removal(b, "S4 Disenchant in hand; one opponent has Akroma's Memorial, another Mechanized Production and six artifacts of one name",
            "Plains;Plains", "Disenchant", (MEMORIAL, PRODUCTION, SMALL), think)
    check(not has(b.opp(1), "Mechanized Production") and has(b.me(), "Akroma's Memorial"), "Mechanized Production is gone, the Memorial is not")


def t_removal_production_think(b): t_removal_production(b, True)


def t_removal_counters(b, think=False):
    removal(b, "S4 Disenchant in hand; one opponent has Akroma's Memorial, another Simic Ascendancy with 16 growth counters",
            "Plains;Plains", "Disenchant", (MEMORIAL, SMALL, ASCENDANCY), think)
    check(not has(b.opp(2), "Simic Ascendancy") and has(b.me(), "Akroma's Memorial"), "Simic Ascendancy is gone, the Memorial is not")


def t_removal_counters_think(b): t_removal_counters(b, True)


def t_removal_exile(b):
    removal(b, "S4 Utter End in hand; one opponent has Akroma's Memorial, another Darksteel Reactor (indestructible) at 17 charge counters",
            "Plains;Plains;Swamp;Swamp", "Utter End", (MEMORIAL, "Forest;Darksteel Reactor|Counters:CHARGE=17", SMALL))
    check(not has(b.opp(1), "Darksteel Reactor") and has(b.me(), "Akroma's Memorial"), "Darksteel Reactor is exiled, the Memorial is not")


def t_removal_creature(b, think=False):
    removal(b, "S4 Murder in hand; one opponent has a Colossal Dreadmaw, another Angel of Destiny (tapped) at 52 life",
            "Swamp;Swamp;Swamp", "Murder", ("Forest;Colossal Dreadmaw", "Plains;Plains;Angel of Destiny|Tapped", SMALL), think, lives=(40, 52, 40))
    check(not has(b.opp(1), "Angel of Destiny") and has(b.me(), "Colossal Dreadmaw"), "Angel of Destiny is gone, the Dreadmaw is not")


def t_removal_creature_think(b): t_removal_creature(b, True)


def t_removal_nothing_yet(b):
    removal(b, "S4 Disenchant in hand; Akroma's Memorial across, and Simic Ascendancy with 3 growth counters: nothing to show yet",
            "Plains;Plains", "Disenchant", (MEMORIAL, SMALL, "Forest;Island;Simic Ascendancy|Counters:GROWTH=3"))
    check(has(b.opp(2), "Simic Ascendancy"), "Simic Ascendancy is left alone")


TESTS = {f.__name__[2:]: f for f in [t_attack_poison_deck, t_attack_poison_deck_think, t_attack_mill_deck, t_attack_gate_deck, t_attack_gate_deck_think,
                                     t_attack_no_progress, t_attack_poisoned, t_attack_low_life,
                                     t_poison_walkers, t_poison_walkers_think, t_walkers_mixed,
                                     t_drain, t_drain_think, t_court_of_cunning, t_swords, t_swords_only_target,
                                     t_clone_copies, t_clone_copies_think, t_clone_waits, t_clone_waits_think, t_clone_free,
                                     t_tutor_any_land, t_tutor_any_land_think, t_tutor_gate, t_tutor_gate_think, t_tutor_new_gate, t_tutor_no_maze,
    t_pile_on_off, t_pile_on_standard, t_pile_on_standard_20, t_pile_on_double,
    t_threat_production, t_threat_production_think, t_threat_counters, t_threat_angel_of_destiny, t_threat_empty_library,
    t_threat_approach, t_threat_approach_think, t_threat_nothing_yet, t_threat_drain,
    t_removal_production, t_removal_production_think, t_removal_counters, t_removal_counters_think, t_removal_exile,
    t_removal_creature, t_removal_creature_think, t_removal_nothing_yet]}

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
