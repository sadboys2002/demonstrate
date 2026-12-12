#!/usr/bin/env python3
"""Scripted check of the AI's attack against the round it has to live through afterwards (docs/ai-skill-todo.md, S2a),
and of the attack profile read from the deck, aggro or not (S2b; its two "danger" boards record a known gap as it is).
Opponent 1 gets a board at the end of my turn and plays its turn; then the other two opponents play theirs. I only
pass. Every board is set with a seed: the AI's attack dice are drawn from the seed, the turn and the player
(AttackDice), so one board gives the same attack every time, on the fixed rules and with the look-ahead.
Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: skill_test.py [name ...]   (no names = all)"""
import os, sys, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/skill_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check, start
from play_test import LIB, fresh_game
from defence_test import Table, my_turn, seat, over, out

GIANT = "Hill Giant"          # 3/3
# my side in most boards: nothing untapped to block with, and nothing that attacks on my own turn (which also comes
# before opponent 1 untaps)
MINE = "Forest;" + ";".join(["Wall of Stone|Tapped"] * 3)
SEED = 1


def times(card, n): return ";".join([card] * n)


def board(b, bfs, lives, think=False, seed=SEED, deck=None):
    """The board at the end of my turn 5; opponent 1's turn is next. deck: opponent 1 reads its attack profile from
    this deck (a file in decks/), as at the start of a game; otherwise from the deck the game started with."""
    my_turn(b)
    lines = ["turn=5", "activeplayer=p0", "activephase=MAIN2", "removesummoningsickness=true"]
    for i in range(4):
        lines += [f"p{i}life={lives[i]}", f"p{i}battlefield={bfs[i]}", f"p{i}hand=", f"p{i}library={LIB}"]
    cmd = {"t": "setup", "lines": lines, "seed": seed}
    if not think: cmd["ai"] = "rules"
    if deck: cmd["decks"] = {"p1": f"{ROOT}/decks/{deck}.dck"}
    b.log = []; b.combat_log = []
    b.send(cmd)
    b.wait(lambda s: s["turn"] == 5 and all(p["life"] == lives[i] for i, p in enumerate(s["players"])), "the new board", 30)
    b.settle(0.4)


def round_of(b, bfs, lives, think=False, seed=SEED, until=9, timeout=400, deck=None):
    """Sets the board and lets opponents 1, 2 and 3 take their turns. Returns the attack lines of the round: the first
    is opponent 1's own (or "" when it did not attack), the rest are the others'."""
    board(b, bfs, lives, think, seed, deck)
    if deck: print(f"   {deck}: plays as {'non-aggro' if 'p1' in getattr(b, 'non_aggro', []) else 'aggro'}")
    me = seat(b, 1)["name"]
    b.wait(lambda s: over(s) or s["turn"] >= until, "the round to end", timeout, idle_ok=True)
    b.settle(0.5)
    attacks = [l for l in b.combat_log if "to attack" in l]
    own = [l for l in attacks if l.startswith(me)]
    for l in attacks: print(f"   {l[:210]}")
    if over(b.state) and not b.state["gameOver"]:
        pass                        # a player is out: the next board starts a fresh game (my_turn)
    return own, [l for l in attacks if not l.startswith(me)]


def sent(own, name): return sum(l.count(name) for l in own)


# ---- the dice

def t_same_dice(b):
    print("== the attack's own dice: two opponents equally worth attacking, the same seed three times, then other seeds")
    bfs = ["Forest", f"Forest;{times(GIANT, 2)}", "Forest;Grizzly Bears|Tapped", "Forest;Grizzly Bears|Tapped"]
    seen = []
    for _ in range(3):
        own, _ = round_of(b, bfs, [40, 40, 40, 40], until=7)
        seen.append(own[0] if own else "")
    check(len(set(seen)) == 1 and seen[0], "the same seed gives the same attack three times")
    others = set()
    for seed in range(2, 10):
        own, _ = round_of(b, bfs, [40, 40, 40, 40], seed=seed, until=7)
        others.add(own[0].split(" to attack ")[-1] if own else "")
    print(f"   defenders on seeds 2-9: {sorted(others)}")
    check(len(others) > 1, "other seeds roll differently: more than one defender over eight seeds")


# ---- a single opponent's kill on the board

def t_single(b, think=False):
    print("== Ramirez g102, Eshki at 8 life: the next player has 27 power in ten attackers, lethal past three blockers, not past four"
          + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, [
        "Swamp;Eternal Witness;Avatar of Woe|Tapped;Troll Ascetic;Grizzly Bears;Memnite",
        "Forest;Grizzly Bears;Glorybringer;Stormshriek Feral;Scourge of the Throne",
        "Swamp;Gigantosaurus|Tapped;Phantom Monster|Tapped;Rumbling Baloth;Hill Giant;Grizzly Bears;Memnite;Memnite;Memnite;Storm Crow|Tapped;Storm Crow|Tapped",
        "Forest"], [18, 8, 40, 40], think, until=8)
    o = seat(b, 1)
    print(f"   after the next player's turn: {o['life']} life, {out(o)}")
    check(not own or "Scourge of the Throne" not in own[-1] or not rest, "the Scourge of the Throne is not tapped when the counter-attack comes")
    check(not o["lost"], "it is still in the game")


def t_single_think(b): t_single(b, True)


# ---- only the opponents together can kill

def t_together(b, think=False):
    print("== at 10 life with three Hill Giants; my Walls are tapped; the other two have two Hill Giants each: 6 and 6"
          + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, [MINE, f"Forest;{times(GIANT, 3)}",
                             f"Forest;{times(GIANT, 2)}", f"Forest;{times(GIANT, 2)}"], [30, 10, 40, 40], think)
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; it sent {sent(own, GIANT)} of 3")
    check(sent(own, GIANT) <= 2, "at least one Giant stays at home")
    check(not o["lost"], "it is still in the game")
    return own


def t_together_think(b): t_together(b, True)


def t_together_narrow(b):
    print("== the same with five Giants: one at home is enough (9 of the 12 get through), four go")
    own, rest = round_of(b, [MINE, f"Forest;{times(GIANT, 5)}",
                             f"Forest;{times(GIANT, 2)}", f"Forest;{times(GIANT, 2)}"], [30, 10, 40, 40])
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; it sent {sent(own, GIANT)} of 5")
    check(sent(own, GIANT) == 4, "four of the five attack")
    check(not o["lost"], "it is still in the game")


ANOWON = ["Island;Ramirez DePietro, Pillager|Tapped;Shambling Ghast|Tapped;Sailor of Means|Tapped;Soaring Thought-Thief|Tapped",
          "Island;Slither Blade|Counters:P1P1=1;Anowon, the Ruin Thief;Oona's Blackguard;Marang River Prowler|Counters:P1P1=3;"
          "Marsh Flitter|Counters:P1P1=1;Hill Giant;Hill Giant",
          "Forest;Lathril, Blade of the Elves|Tapped;" + times("Elvish Warrior|Counters:P1P1=1", 4),
          "Plains;Eowyn, Shieldmaiden|Tapped;Hill Giant;Grizzly Bears;Grizzly Bears|Tapped;Grizzly Bears|Tapped"]


def t_together_anowon_think(b):
    print("== Ramirez g101, Anowon at 8 life with seven creatures: 16 power in five attackers, then 14 in five (look-ahead)")
    own, rest = round_of(b, ANOWON, [26, 8, 43, 40], True)
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}")
    check(not o["lost"], "it is still in the game")


# ---- controls: these attacks must go on

def t_wins(b, think=False):
    print("== control: six Hill Giants at 5 life, every opponent at 3 life with two Craw Wurms tapped: the attack wins the game"
          + (" (look-ahead)" if think else ""))
    wurms = "Forest;" + times("Craw Wurm|Tapped", 2)
    own, rest = round_of(b, [wurms, f"Forest;{times(GIANT, 6)}", wurms, wurms], [3, 5, 3, 3], think, until=7)
    s = b.state
    lost = [p["lost"] for p in s["players"]]
    print(f"   it sent {sent(own, GIANT)} of 6; out: {lost}; game over: {s['gameOver']}")
    check(lost == [True, False, True, True], "all three opponents are out and it is not")


def t_wins_think(b): t_wins(b, True)


def t_kill(b):
    print("== control: at 9 life with three Hill Giants; one opponent at 6 life with two Craw Wurms tapped, another with two Hill Giants:")
    print("   the Wurms and the Giants together would kill it, but the attack takes the Wurms' player out")
    own, rest = round_of(b, ["Forest", f"Forest;{times(GIANT, 3)}", "Forest;" + times("Craw Wurm|Tapped", 2),
                             f"Forest;{times(GIANT, 2)}"], [40, 9, 6, 40])
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; the Wurms' player: {out(seat(b, 2))}")
    check(seat(b, 2)["lost"], "the player at 6 life is out")
    check(not o["lost"], "and it is still in the game")


def t_not_needed(b, think=False):
    print("== control: at 10 life with three Hill Giants and two Walls of Stone; 6 and 6 against it: the Walls are enough, the Giants go"
          + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, [MINE, f"Forest;{times(GIANT, 3)};{times('Wall of Stone', 2)}",
                             f"Forest;{times(GIANT, 2)}", f"Forest;{times(GIANT, 2)}"], [30, 10, 40, 40], think)
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; it sent {sent(own, GIANT)} of 3")
    check(sent(own, GIANT) == 3, "all three Giants attack")
    check(not o["lost"], "it is still in the game")


def t_cant_kill(b, think=False):
    print("== control: the same three Giants at 30 life: 6 and 6 cannot kill, all three attack" + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, [MINE, f"Forest;{times(GIANT, 3)}",
                             f"Forest;{times(GIANT, 2)}", f"Forest;{times(GIANT, 2)}"], [30, 30, 40, 40], think)
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; it sent {sent(own, GIANT)} of 3")
    check(sent(own, GIANT) == 3, "all three Giants attack")


def t_dead_anyway(b):
    print("== control: at 4 life with three Hill Giants against 12 and 12: nothing kept home saves it, so it attacks as before")
    own, rest = round_of(b, [f"Forest;{times(GIANT + '|Tapped', 3)}", f"Forest;{times(GIANT, 3)}",
                             f"Forest;{times('Craw Wurm', 2)}", f"Forest;{times('Craw Wurm', 2)}"], [30, 4, 40, 40])
    print(f"   it sent {sent(own, GIANT)} of 3")
    check(sent(own, GIANT) >= 1, "it still attacks")


# ---- the attack profile read from the deck (S2b)

KENRITH = "Kenrith Maze's End [B3]"   # wins by Maze's End; 17 creatures, average mana value 3.52
EZURI = "Ezuri Simic Ascendancy [B3]"  # 32 creatures, average 2.84


def danger_board(): return [MINE, f"Forest;{times(GIANT, 3)}", f"Forest;{times(GIANT + '|Tapped', 3)}", "Forest"]


def t_danger(b, think=False):
    # A known gap, recorded as it is (S2b in docs/ai-skill-todo.md): a deck that does not win by combat should keep two
    # Giants home and end the round at 9, but today's rule (average mana value, cut to a whole number, above 3) plays
    # Kenrith's deck as aggro, which sends all three. A creature-share rule fixed this board but changed nothing
    # measurable in 96 precon games, so it was not kept. If this check fails, the attack here has changed: see S2b.
    print("== known gap: Kenrith's deck at 12 life with three Hill Giants; the next player has three Hill Giants (tapped,"
          " so they do not block), the last nothing: sending all three leaves it at 3 after the counter-attack"
          + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, danger_board(), [30, 12, 40, 40], think, deck=KENRITH)
    o = seat(b, 1)
    print(f"   after the round: {o['life']} life, {out(o)}; it sent {sent(own, GIANT)} of 3")
    check("p1" not in getattr(b, "non_aggro", []), "today's rule plays Kenrith's deck as aggro")
    check(sent(own, GIANT) == 3, "as today: all three Giants attack (keeping two home would be right)")
    check(o["life"] < 8, "as today: it ends the round below the danger line (8 life)")


def t_danger_think(b): t_danger(b, True)


def t_creature_deck(b):
    print("== profile control: Ezuri's creature deck on the same board attacks as an aggro deck, all three Giants")
    own, rest = round_of(b, danger_board(), [30, 12, 40, 40], deck=EZURI)
    print(f"   it sent {sent(own, GIANT)} of 3")
    check("p1" not in getattr(b, "non_aggro", []), "Ezuri's deck plays as aggro")
    check(sent(own, GIANT) == 3, "all three Giants attack")


def t_safe(b, think=False):
    print("== control: Kenrith's deck at 30 life with three Hill Giants against two Grizzly Bears: the counter-attack"
          " takes less than the Giants deal, all three attack" + (" (look-ahead)" if think else ""))
    own, rest = round_of(b, [MINE, f"Forest;{times(GIANT, 3)}", f"Forest;{times('Grizzly Bears', 2)}", "Forest"],
                         [30, 30, 40, 40], think, deck=KENRITH)
    print(f"   it sent {sent(own, GIANT)} of 3")
    check(sent(own, GIANT) == 3, "all three Giants attack")


def t_safe_think(b): t_safe(b, True)


def t_kenrith_wins(b):
    print("== control: Kenrith's deck with six Hill Giants, every opponent at 3 life: the attack wins the game")
    wurms = "Forest;" + times("Craw Wurm|Tapped", 2)
    own, rest = round_of(b, [wurms, f"Forest;{times(GIANT, 6)}", wurms, wurms], [3, 5, 3, 3], until=7, deck=KENRITH)
    lost = [p["lost"] for p in b.state["players"]]
    print(f"   it sent {sent(own, GIANT)} of 6; out: {lost}")
    check(lost == [True, False, True, True], "all three opponents are out and it is not")


TESTS = {f.__name__[2:]: f for f in [t_same_dice, t_single, t_single_think, t_together, t_together_think, t_together_narrow,
                                     t_together_anowon_think, t_wins, t_wins_think, t_kill, t_not_needed, t_cant_kill, t_dead_anyway,
                                     t_danger, t_danger_think, t_creature_deck, t_safe, t_safe_think, t_kenrith_wins]}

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
            sys.stdout.flush()
        print(f"\n{check.failed} failed")
        code = 1 if check.failed else 0
    finally:
        os._exit(code)
