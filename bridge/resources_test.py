#!/usr/bin/env python3
"""Scripted check of how the AI spends what it has (docs/open-bugs.md, group C4, and C2.6), each on a fixed board where
opponent 1, a real AI with three opponents, takes its turn and I only pass: a board wipe against boards that are not
the first opponent's, a commander recast for its tax into the attack that kills it, a kicker and an X worth waiting
for, a tutor cast turns before its card can be, energy spent on what the turn needs, and the card that grows the
attack cast before the attack.
Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: resources_test.py [name ...]   (no names = all)"""
import os, sys, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/resources_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check, start
from wins_test import GATES, Table, ai_turn, attacks, has, named, over, times

WALL = "Forest;Wall of Stone"
LIB30 = times("Island", 30)


def cast(b, o):
    """What opponent 1 put on the stack since the board, in order: the log's lines without its name in front."""
    pre = "STACK_ADD: " + o["name"] + " "
    return [l[len(pre):] for l in b.log if l.startswith(pre)]


def did(b, o, name): return any(name in c for c in cast(b, o))
def energy(p): return p["counters"].get("Energy", 0)
def libs(b): return [p["libraryCount"] for p in b.state["players"]]
def creatures(p): return [c["name"] for c in p["battlefield"] if "Creature" in (c.get("type") or "")]


def show(b, o, more=""):
    print(f"   it put on the stack: {[c[:70] for c in cast(b, o)][:10]}; life {o['life']}, hand {o['handCount']}{more}")


# ---- C2.6 the board wipe

NOLAND = "p1library=" + times("Craw Wurm", 30)      # nothing its Plains and Islands can cast, and no land drop
BIG = "Forest;Craw Wurm;Craw Wurm;Craw Wurm;Serra Angel"
MID = "Forest;Hill Giant;Hill Giant;Hill Giant"


def t_wipe(b, think=False):
    for seat in (0, 1, 2):
        bfs = [BIG, MID]; bfs.insert(seat, "Forest")
        print(f"== C2.6 Wrath of God in hand at 25 life, no creature of its own; opponent {seat + 1} of three has no creature, the other two have seven"
              + (" (look-ahead)" if think else ""))
        o = ai_turn(b, times("Plains", 4) + ";Island;Island", "Wrath of God;Divination;Mind Stone", think=think, life=25,
                    bfs=tuple(bfs), extra=[NOLAND], timeout=200)
        left = sum(len(creatures(p)) for p in b.state["players"])
        show(b, o, f"; creatures left: {left}")
        check(did(b, o, "Wrath of God") and left == 0, "Wrath of God was cast and the seven creatures are gone")


def t_wipe_spread(b, think=False):
    print("== C2.6 an Augury Owl of its own; each opponent has two Hill Giants: no one board is big, the three together are"
          + (" (look-ahead)" if think else ""))
    two = "Forest;Hill Giant;Hill Giant"
    o = ai_turn(b, times("Plains", 4) + ";Island;Island;Augury Owl", "Wrath of God;Divination;Mind Stone", think=think, life=22,
                bfs=(two, two, two), extra=[NOLAND], timeout=200)
    left = sum(len(creatures(p)) for p in b.state["players"])
    show(b, o, f"; creatures left: {left}")
    check(did(b, o, "Wrath of God") and left == 0, "Wrath of God was cast before the card draw")


def t_wipe_spread_think(b): t_wipe_spread(b, True)


def t_wipe_think(b): t_wipe(b, True)


def t_wipe_kept(b):
    print("== C2.6 the same hand with three Serra Angels of its own against three Hill Giants: the wipe stays in hand")
    o = ai_turn(b, times("Plains", 4) + ";Island;Island;" + times("Serra Angel", 3), "Wrath of God", life=40,
                bfs=("Forest", "Forest", MID), timeout=200)
    show(b, o)
    check(not did(b, o, "Wrath of God") and len(named(o, "Serra Angel")) == 3, "Wrath of God was not cast")


# ---- C2.6 the commander's tax

ELMINSTER = ["p1command=Elminster|IsCommander"]
LANDS9 = times("Plains", 5) + ";" + times("Island", 4)


def t_commander_tax(b, think=False):
    print("== C2.6 Elminster (loyalty 5, +2) in the command zone, cast once before, nine lands; one opponent has three Craw Wurms and it has no blocker"
          + (" (look-ahead)" if think else ""))
    o = ai_turn(b, LANDS9, "", think=think, bfs=("Forest", BIG, "Forest"), extra=ELMINSTER + [NOLAND], casts={"p1": 1}, timeout=200)
    show(b, o)
    check(not did(b, o, "cast Elminster") and not has(o, "Elminster"), "Elminster stays in the command zone")


def t_commander_tax_think(b): t_commander_tax(b, True)


def t_commander_recast(b):
    print("== C2.6 the same with no creature against it: Elminster is cast again for seven")
    o = ai_turn(b, LANDS9, "", bfs=("Forest", "Forest", "Forest"), extra=ELMINSTER + [NOLAND], casts={"p1": 1}, timeout=200)
    show(b, o)
    check(has(o, "Elminster"), "Elminster was cast")
    print("== C2.6 and the first cast, with no tax, is made into the Wurms as before")
    o = ai_turn(b, LANDS9, "", bfs=("Forest", BIG, "Forest"), extra=ELMINSTER + [NOLAND], timeout=200)
    show(b, o)
    check(did(b, o, "cast Elminster"), "Elminster was cast")


# ---- C4.1 kicker and X

def t_kicker(b, think=False):
    print("== C4.1 Maddening Cacophony (kicker {3}{U}: half of each library) with six Islands, Mind Stone and Preordain in hand"
          + (" (look-ahead)" if think else ""))
    extra = [f"p{i}library={LIB30}" for i in (0, 2, 3)]
    o = ai_turn(b, times("Island", 6), "Maddening Cacophony;Mind Stone;Preordain", think=think, bfs=(WALL, WALL, WALL), extra=extra + [NOLAND], timeout=200)
    show(b, o, f"; libraries {libs(b)}")
    check(did(b, o, "Maddening Cacophony") and max(libs(b)[0], libs(b)[2], libs(b)[3]) <= 16, "it was kicked: every opponent's library is at half")


def t_kicker_think(b): t_kicker(b, True)


def t_kicker_short(b):
    print("== C4.1 the same spell with three Islands: the kicker is three turns away, so it is cast as it is")
    extra = [f"p{i}library={LIB30}" for i in (0, 2, 3)]
    o = ai_turn(b, times("Island", 3), "Maddening Cacophony", bfs=(WALL, WALL, WALL), extra=extra + [NOLAND], timeout=200)
    show(b, o, f"; libraries {libs(b)}")
    check(did(b, o, "Maddening Cacophony"), "it was cast without the kicker")


def t_small_x(b, think=False):
    print("== C4.1 Secure the Wastes in hand with three Plains at 39 life, nothing attacking it: no Secure the Wastes for X of 2"
          + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Plains", 3), "Secure the Wastes", think=think, bfs=(WALL, WALL, WALL), extra=[NOLAND], timeout=200, turns=1)
    n = len(named(o, "Warrior Token")) + len(named(o, "Warrior"))
    show(b, o, f"; Warrior tokens {n}")
    check(n == 0 or n >= 4, f"no Secure the Wastes for a small X ({n} tokens)")


def t_small_x_think(b): t_small_x(b, True)


def t_big_x(b):
    print("== C4.1 Secure the Wastes alone in hand with seven Plains: cast for six")
    o = ai_turn(b, times("Plains", 7), "Secure the Wastes", bfs=(WALL, WALL, WALL), timeout=200, turns=2)
    n = len(named(o, "Warrior Token")) + len(named(o, "Warrior"))
    show(b, o, f"; Warrior tokens {n}")
    check(n >= 5, f"it was cast for a big X ({n} tokens)")


# ---- C4.2 tutors

APPROACH_LIB = "p1library=" + times("Island", 10) + ";Approach of the Second Sun;" + times("Island", 10)


def t_tutor_early(b, think=False):
    print("== C4.2 Mystical Tutor and Ponder with two Islands; the deck's seven-mana win is in the library" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, "Island;Island", "Mystical Tutor;Ponder", think=think, bfs=(WALL, WALL, WALL), extra=[APPROACH_LIB], timeout=200)
    show(b, o)
    check(not did(b, o, "Mystical Tutor"), "Mystical Tutor stays in hand")
    print("== C4.2 Solve the Equation with three Islands")
    o = ai_turn(b, times("Island", 3), "Solve the Equation", think=think, bfs=(WALL, WALL, WALL), extra=[APPROACH_LIB], timeout=200)
    show(b, o)
    check(not did(b, o, "Solve the Equation"), "Solve the Equation stays in hand")


def t_tutor_early_think(b): t_tutor_early(b, True)


def t_tutor_late(b):
    print("== C4.2 Solve the Equation with six lands: the card it finds can be cast next turn, so it is cast")
    o = ai_turn(b, times("Island", 3) + ";" + times("Plains", 3), "Solve the Equation", bfs=(WALL, WALL, WALL), extra=[APPROACH_LIB], timeout=200)
    show(b, o)
    check(did(b, o, "Solve the Equation"), "Solve the Equation was cast")
    print("== C4.2 Mystical Tutor with two Islands and only cheap spells to find: cast")
    lib = "p1library=" + times("Island", 10) + ";Counterspell;Divination;" + times("Island", 10)
    o = ai_turn(b, "Island;Island", "Mystical Tutor", bfs=(WALL, WALL, WALL), extra=[lib], timeout=200, turns=2)
    show(b, o)
    check(did(b, o, "Mystical Tutor"), "Mystical Tutor was cast")


# ---- C4.3 energy

def t_energy_refinery(b, think=False):
    print("== C4.3 Aether Refinery and two Voltstorm Angels (each: pay two energy at combat), ten energy" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Plains", 5) + ";Aether Refinery;Voltstorm Angel;Voltstorm Angel", "", think=think,
                bfs=(WALL, WALL, WALL), extra=["p1counters=ENERGY=10", NOLAND], timeout=200)
    tok = sorted(int(c.get("power") or 0) for c in o["battlefield"] if "Aetherborn" in c["name"])
    used = sum(1 for c in cast(b, o) if "activated Aether Refinery" in c)
    # each use of the Refinery gives two (one, doubled); what is neither left nor in a token went to the Angels
    angels = 10 + 2 * used - sum(tok) - energy(o)
    show(b, o, f"; energy left {energy(o)}; Refinery used {used} times, Aetherborn tokens {tok}; energy paid to the Angels {angels}")
    # (since phase 8 the fixed rules activate the Refinery too, so the turn has energy for a third trigger)
    check(angels >= 4, f"both Voltstorm Angels were paid their two energy ({angels} paid)")
    if think:
        check(bool(tok) and tok[-1] >= 6, f"the Refinery's token took what the Angels did not need ({tok})")


def t_energy_refinery_think(b): t_energy_refinery(b, True)


def t_energy_hoard(b):
    print("== C4.3 Sphinx of the Revelation ({W}{U}{U}, {T}, pay X energy: draw X) with 36 energy and six lands, an empty hand")
    o = ai_turn(b, times("Plains", 3) + ";" + times("Island", 3) + ";Sphinx of the Revelation", "", bfs=(WALL, WALL, WALL),
                extra=["p1counters=ENERGY=36"], timeout=200, turns=2)
    show(b, o, f"; energy left {energy(o)}")
    check(did(b, o, "activated Sphinx of the Revelation") and o["handCount"] >= 6, f"it drew with the energy (hand {o['handCount']})")


# ---- C4.6 before or after combat

def t_before_combat(b, think=False):
    print("== C4.6 Elspeth, Sun's Champion in hand beside Soul Warden, Archangel of Thune and Serra Angel (8 power); a player at 12 with no blocker"
          + (" (look-ahead)" if think else ""))
    # Elspeth's three Soldiers enter before combat: three life from the Warden, three rounds of the Archangel's
    # counters, 17 power. After combat they change nothing.
    o = ai_turn(b, times("Plains", 6) + ";Soul Warden;Archangel of Thune;Serra Angel", "Elspeth, Sun's Champion", think=think,
                lives=(40, 40, 12), bfs=("Forest", "Forest", "Forest"), timeout=200)
    show(b, o, f"; table {[(p['life'], 'out' if p['lost'] else 'in') for p in b.state['players']]}")
    check(b.opp(2)["lost"], "Elspeth came before the attack and the player at 12 is out")


def t_before_combat_think(b): t_before_combat(b, True)


def t_warden_first(b):
    print("== C4.6 Soul Warden and two Grizzly Bears in hand, five lands: the Warden is cast first and sees both Bears enter")
    o = ai_turn(b, times("Plains", 2) + ";" + times("Forest", 3), "Grizzly Bears;Soul Warden;Grizzly Bears", life=30, bfs=(WALL, WALL, WALL), timeout=200)
    show(b, o)
    check(o["life"] == 32, f"it gained two life ({o['life'] - 30})")


# ---- C4.7 the mill deck's own creatures

def t_phenax(b, think=False):
    print("== C4.7 Phenax, God of Deception (4/7, '{T}: target player mills seven') with devotion seven and nobody blocking: it mills"
          + (" (look-ahead)" if think else ""))
    extra = [f"p{i}library=" + times("Forest", 40) for i in (0, 2, 3)] + [NOLAND]
    o = ai_turn(b, times("Island", 3) + ";" + times("Swamp", 3) + ";Phenax, God of Deception;Leyline of the Void;Leyline of Anticipation;Propaganda", "",
                think=think, bfs=("Forest", "Forest", "Forest"), extra=extra, timeout=200)
    sent = [a for a in attacks(b) if a.startswith(o["name"] + " assigned ")]
    show(b, o, f"; its attacks: {[a[:80] for a in sent]}; libraries {libs(b)}")
    check(not sent, "Phenax did not attack")
    check(min(libs(b)[0], libs(b)[2], libs(b)[3]) <= 33, "a player was milled for seven")


def t_phenax_think(b): t_phenax(b, True)


# ---- C4.8 counterspells

def next_turn(b, n=7):
    b.wait(lambda s: over(s) or s["turn"] > n, "the next player's turn to end", 120, idle_ok=True)
    b.settle(0.5)
    return b.opp(0)


def t_counter(b, think=False):
    print("== C4.8 Negate and four Islands; the next player casts Rampant Growth: Negate stays in hand" + (" (look-ahead)" if think else ""))
    lib = "p2library=" + times("Forest", 30)
    o = ai_turn(b, times("Island", 4), "Negate", think=think, bfs=("Forest", times("Forest", 5), "Forest"), extra=[NOLAND, lib, "p2hand=Rampant Growth"], timeout=200)
    o = next_turn(b)
    grown = any("cast Rampant Growth" in l for l in b.log)
    show(b, o, f"; Rampant Growth cast: {grown}; that player's lands: {len(b.opp(1)['battlefield'])}")
    check(grown and len(b.opp(1)["battlefield"]) >= 7 and not did(b, o, "Negate"), "Rampant Growth resolved and Negate was not cast")
    print("== C4.8 the next player casts Gilded Lotus (five mana): Negate is cast")
    o = ai_turn(b, times("Island", 4), "Negate", think=think, bfs=("Forest", times("Forest", 5), "Forest"), extra=[NOLAND, lib, "p2hand=Gilded Lotus"], timeout=200)
    o = next_turn(b)
    show(b, o, f"; Gilded Lotus in play: {has(b.opp(1), 'Gilded Lotus')}")
    check(did(b, o, "Negate") and not has(b.opp(1), "Gilded Lotus"), "Gilded Lotus was countered")


def t_counter_think(b): t_counter(b, True)


# ---- C4.9 the cards the game logs never showed being cast: each on a board where it has something to do

ANGELS30 = "p1library=" + times("Serra Angel", 30)


def t_never_cast(b):
    print("== C4.9 cards not seen cast in the first runs, each alone in hand with the mana for it")
    boards = [("Drowned Secrets", "Island;Island", [NOLAND], 1),
              ("Psychic Corrosion", times("Island", 3), [NOLAND], 1),
              ("Mind Funeral", "Island;Swamp;Swamp", [NOLAND], 1),
              ("Syr Konrad, the Grim", times("Swamp", 5), [ANGELS30], 1),
              ("Rise of the Dark Realms", times("Swamp", 9), [ANGELS30, "p0graveyard=Craw Wurm;Craw Wurm;Hill Giant"], 1),
              ("Guild Summit", "Island;Azorius Guildgate;Dimir Guildgate", [NOLAND], 1),
              # two turns: Forge's AI for "return all" spells casts on four tries in five (ChangeZoneAllAi) and looks at
              # the card twice a turn, and with the game's fixed seed the boards before this one decide the roll
              ("Splendid Reclamation", times("Forest", 4), [ANGELS30, "p1graveyard=Forest;Forest;Forest;Island"], 2),
              ("Life from the Loam", "Forest;Forest", [ANGELS30, "p1graveyard=Forest;Forest;Forest"], 1)]
    for card, lands, extra, turns in boards:
        o = ai_turn(b, lands, card, bfs=(WALL, WALL, WALL), extra=extra, timeout=200, turns=turns)
        check(did(b, o, "cast " + card), f"{card} was cast ({[c[:40] for c in cast(b, o)][:3]})")
    print("== C4.9 Nephalia Drownyard ({1}{U}{B}, {T}: target player mills three) with four other lands and an empty hand, over two turns")
    extra = [f"p{i}library=" + times("Forest", 40) for i in (0, 2, 3)] + [NOLAND]
    o = ai_turn(b, "Nephalia Drownyard;Island;Island;Swamp;Swamp", "", bfs=(WALL, WALL, WALL), extra=extra, timeout=200, turns=2)
    check(did(b, o, "activated Nephalia Drownyard"), f"the Drownyard was used ({[c[:50] for c in cast(b, o)][:3]}; libraries {libs(b)})")
    print("== C4.9 Constant Mists with two Forests at 6 life; the next player attacks with three Craw Wurms")
    o = ai_turn(b, "Forest;Forest", "Constant Mists", life=6, bfs=("Forest", times("Forest", 6) + ";" + times("Craw Wurm", 3), "Forest"), extra=[ANGELS30], timeout=200)
    o = next_turn(b)
    show(b, o)
    check(did(b, o, "Constant Mists") and not o["lost"], "Constant Mists was cast and it is still in the game")


# ---- C3, still open: effects that picked an opponent by life total alone

GATE_DECK = ";".join(GATES[:8]) + ";Maze's End"


def t_burn_face(b, think=False):
    print("== C3 Lava Axe (5 damage to target player), everyone at 40; the third opponent has Maze's End and eight Gates" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Mountain", 5), "Lava Axe", think=think, bfs=(WALL, WALL, GATE_DECK), extra=[NOLAND], timeout=200)
    lives = [p["life"] for p in b.state["players"]]
    show(b, o, f"; life totals {lives}")
    check(did(b, o, "Lava Axe") and b.opp(2)["life"] == 35, "Lava Axe went at the player two Gates from winning")


def t_burn_face_think(b): t_burn_face(b, True)


def t_discard(b):
    print("== C3 Mind Rot (target player discards two); one opponent holds two cards, another seven")
    o = ai_turn(b, times("Swamp", 3), "Mind Rot", bfs=(WALL, WALL, WALL), extra=[NOLAND, "p2hand=" + times("Craw Wurm", 2), "p3hand=" + times("Craw Wurm", 7)], timeout=200)
    hands = [p["handCount"] for p in b.state["players"]]
    show(b, o, f"; hands {hands}")
    check(did(b, o, "Mind Rot") and b.opp(1)["handCount"] >= 2, "Mind Rot did not go at the hand of two")


def t_door_gates(b):
    print("== C3 Door to Nothingness; one opponent has a Wurm and an Angel, another Maze's End and eight Gates")
    lands = ";".join(["Plains", "Plains", "Island", "Island", "Swamp", "Swamp", "Mountain", "Mountain", "Forest", "Forest"])
    o = ai_turn(b, lands + ";Door to Nothingness", "", bfs=("Forest", "Forest;Craw Wurm;Serra Angel", GATE_DECK), extra=[NOLAND], timeout=200)
    lost = [i for i, p in enumerate(b.state["players"]) if p["lost"]]
    show(b, o, f"; out: seats {lost}")
    check(lost == [3], "the player two Gates from winning lost to the Door")


TESTS = {f.__name__[2:]: f for f in [t_wipe, t_wipe_think, t_wipe_spread, t_wipe_spread_think, t_wipe_kept,
                                     t_commander_tax, t_commander_tax_think, t_commander_recast, t_kicker, t_kicker_think, t_kicker_short, t_small_x, t_small_x_think,
                                     t_big_x, t_tutor_early, t_tutor_early_think, t_tutor_late, t_energy_refinery, t_energy_refinery_think,
                                     t_energy_hoard, t_before_combat, t_before_combat_think, t_warden_first,
                                     t_phenax, t_phenax_think, t_counter, t_counter_think, t_never_cast,
                                     t_burn_face, t_burn_face_think, t_discard, t_door_gates]}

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
