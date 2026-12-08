#!/usr/bin/env python3
"""Scripted check of floating (unspent) mana through the bridge, on fixed boards: every player's pool in the state,
colorless included; the pool emptying at the end of a step; Upwelling keeping everybody's mana from step to step and
turn to turn; Kruphix and Horizon Stone turning it colorless; Omnath keeping green only; mana that stays until end of
turn; what the state says about each of those (manaStays); paying from the pool before any land is tapped; Auto left
off, with the reason, for a cost it cannot finish; undo and cancel putting floating mana back; an AI spending mana it
carried over; and an AI's pool holding still while it tries payments out.
usage: manapool_test.py [name ...]   (no names = all)"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import board, hand, mine, theirs, msg, click, resolve

ALL = ["UPKEEP", "DRAW", "MAIN1", "COMBAT_BEGIN", "COMBAT_DECLARE_ATTACKERS", "COMBAT_DECLARE_BLOCKERS", "COMBAT_DAMAGE",
       "COMBAT_END", "MAIN2", "END_OF_TURN"]


def pool(p): return dict(p["mana"])
def stays(p): return [(x["kind"], x["types"], x["source"], x.get("count", 0)) for x in p.get("manaStays", [])]
def tapped(b): return sorted(c["name"] for c in b.me()["battlefield"] if c["tapped"])
def in_hand(b, name): return any(c["name"] == name for c in b.me()["hand"])


def step(b, n=1):
    """Pass priority until the game has moved to another step and waits for me again."""
    for _ in range(n):
        key = (b.state["turn"], b.state["phase"], b.state["activePlayer"])
        b.send({"t": "ok"})
        b.wait(lambda s: (s["turn"], s["phase"], s["activePlayer"]) != key and s["prompt"]["okEnabled"], "the next step", 30, idle_ok=True)
        b.settle(0.3)


def to_next_turn(b):
    """Step until an opponent's turn has begun."""
    for _ in range(14):
        if b.state["activePlayer"] != b.state["me"]: return
        step(b)
    raise SystemExit("the turn never ended")


def fresh(b, bf, cards="", p1bf="", extra=()):
    """A board, then a land drop: undo may not reach back past a board that was swapped in."""
    board(b, bf, (cards + ";" if cards else "") + "Wastes", p1bf, extra=extra)
    click(b, hand(b, "Wastes"), 0.8)


def t_plain(b):
    print("== no card that keeps mana: every pool is in the state, colorless too, and empties with the step")
    fresh(b, "Forest;Island;Sol Ring", "", extra=["p1manapool=R R", "p2manapool=B"])
    click(b, mine(b, "Forest")); click(b, mine(b, "Island")); click(b, mine(b, "Sol Ring"))
    check(pool(b.me()) == {"G": 1, "U": 1, "C": 2}, f"my pool after a Forest, an Island and Sol Ring: {pool(b.me())}")
    check(pool(b.opp(0)) == {"R": 2} and pool(b.opp(1)) == {"B": 1} and pool(b.opp(2)) == {}, f"the opponents' pools: {[pool(b.opp(i)) for i in range(3)]}")
    check(all(not stays(p) for p in b.state["players"]), "nobody's mana is marked as staying")
    step(b)
    check(all(pool(p) == {} for p in b.state["players"]), f"at the next step every pool is empty ({b.state['phase']})")


def t_upwelling(b):
    print("== Upwelling: every player's mana stays, step after step and into the next turn")
    fresh(b, "Forest;Island;Upwelling", "", extra=["p1manapool=R R", "p2manapool=B"])
    click(b, mine(b, "Forest")); click(b, mine(b, "Island"))
    want = [{"G": 1, "U": 1}, {"R": 2}, {"B": 1}, {}]
    def pools(): return [pool(b.me())] + [pool(b.opp(i)) for i in range(3)]
    check(pools() == want, f"pools at the start: {pools()}")
    check(all(stays(p) == [("keep", "WUBRGC", "Upwelling", 0)] for p in b.state["players"]), f"all four players are told their mana stays, by Upwelling: {stays(b.opp(2))}")
    seen = []
    while b.state["activePlayer"] == b.state["me"]:
        step(b); seen.append(b.state["phase"])
        if pools()[0] != want[0] or pools()[2] != want[2]: break
    print("   steps:", " ".join(seen))
    check(b.state["activePlayer"] != b.state["me"], "the turn passed to an opponent")
    check(pools()[0] == want[0], f"my mana is still there in their turn: {pools()[0]}")
    check(pools()[2] == want[2], f"so is that of a player who has not had a turn: {pools()[2]}")
    check(pools()[1].get("R", 0) >= 2, f"and that of the player whose turn it now is: {pools()[1]}")
    step(b, 2)
    check(pools()[0] == want[0], f"two steps into their turn mine is unchanged: {pools()[0]} ({b.state['phase']})")


def t_kruphix(b):
    print("== Kruphix: unspent mana becomes colorless at the end of the step, and stays")
    fresh(b, "Forest;Island;Sol Ring;Kruphix, God of Horizons", "Grizzly Bears", extra=["p1manapool=R R"])
    click(b, mine(b, "Forest")); click(b, mine(b, "Island")); click(b, mine(b, "Sol Ring"))
    check(pool(b.me()) == {"G": 1, "U": 1, "C": 2}, f"before the step ends the mana has its colours: {pool(b.me())}")
    check(stays(b.me()) == [("convert", "C", "Kruphix, God of Horizons", 0)], f"the state says it will become colorless, by Kruphix: {stays(b.me())}")
    check(stays(b.opp(0)) == [], "an opponent is not covered by my Kruphix")
    lines = []
    def said(): return sum("lose unspent mana" in l for l in lines)
    step(b); lines += [e["text"] for e in b.state["log"]]
    check(pool(b.me()) == {"C": 4}, f"one step later it is four colorless: {pool(b.me())}")
    check(pool(b.opp(0)) == {}, "the opponent's red mana is gone")
    for _ in range(3): step(b); lines += [e["text"] for e in b.state["log"]]
    check(pool(b.me()) == {"C": 4}, f"three more steps: still four, no more and no less: {pool(b.me())} ({b.state['phase']})")
    check(said() <= 1, f"the log says \"that mana becomes colorless\" once, not at every step ({said()} times)")
    check(b.state["phase"] == "MAIN2", f"it is my second main phase ({b.state['phase']})")
    click(b, hand(b, "Grizzly Bears"))
    check("Pay Mana Cost: {1}{G}" in msg(b), f"Grizzly Bears asks for {{1}}{{G}}: {msg(b)[-22:]!r}")
    p = b.state["prompt"]
    check(p["okLabel"] == "Auto" and not p["okEnabled"], "Auto is off: {G} cannot be paid with what was green before the step ended")
    check("{1}{G}" in p.get("autoWhy", "") and "can't pay" in p.get("autoWhy", ""), f"and the prompt says why: {p.get('autoWhy')!r}")
    b.send({"t": "ok"}); b.settle(0.8)
    check("Pay Mana Cost: {1}{G}" in msg(b) and not b.state["stack"], f"pressed all the same, Auto takes nothing off the cost: {msg(b)[-22:]!r}")
    check(pool(b.me()) == {"C": 4} and tapped(b) == ["Forest", "Island", "Sol Ring"], f"and nothing out of the pool: {pool(b.me())}")
    b.send({"t": "mana", "color": "C"}); b.settle(0.5)
    check("Pay Mana Cost: {G}" in msg(b) and pool(b.me()) == {"C": 3}, f"paying {{1}} by hand still works: {msg(b)[-22:]!r}, pool {pool(b.me())}")
    check("{G}" in b.state["prompt"].get("autoWhy", "{1}") and "{1}" not in b.state["prompt"].get("autoWhy", "{1}"), f"and the reason follows the cost that is left: {b.state['prompt'].get('autoWhy')!r}")
    b.send({"t": "cancel"}); b.settle(0.8)
    check(in_hand(b, "Grizzly Bears") and pool(b.me()) == {"C": 4}, f"Cancel puts the colorless back: {pool(b.me())}")
    to_next_turn(b)
    check(pool(b.me()) == {"C": 4}, f"the colorless mana is still mine in the next player's turn: {pool(b.me())}")


def t_horizon_stone(b):
    print("== Horizon Stone does the same; with Omnath green stays green")
    fresh(b, "Forest;Island;Horizon Stone", "")
    click(b, mine(b, "Forest")); click(b, mine(b, "Island")); step(b)
    check(pool(b.me()) == {"C": 2} and stays(b.me()) == [("convert", "C", "Horizon Stone", 0)], f"Horizon Stone: {pool(b.me())} {stays(b.me())}")
    fresh(b, "Forest;Forest;Island;Omnath, Locus of Mana", "")
    click(b, mine(b, "Forest")); click(b, mine(b, "Forest", 1)); click(b, mine(b, "Island"))
    check(stays(b.me()) == [("keep", "G", "Omnath, Locus of Mana", 0)], f"Omnath alone keeps green only: {stays(b.me())}")
    omnath = mine(b, "Omnath, Locus of Mana")
    check((omnath["power"], omnath["toughness"]) == (3, 3), f"Omnath is 3/3 with two green floating ({omnath['power']}/{omnath['toughness']})")
    step(b)
    check(pool(b.me()) == {"G": 2}, f"the green stays, the blue is lost: {pool(b.me())}")
    fresh(b, "Forest;Forest;Island;Omnath, Locus of Mana;Kruphix, God of Horizons", "")
    click(b, mine(b, "Forest")); click(b, mine(b, "Forest", 1)); click(b, mine(b, "Island")); step(b)
    check(pool(b.me()) == {"G": 2, "C": 1}, f"with Kruphix beside Omnath green stays green and blue becomes colorless: {pool(b.me())}")
    check(sorted(k for k, *_ in stays(b.me())) == ["convert", "keep"], f"and the state names both cards: {stays(b.me())}")


def t_until_end_of_turn(b):
    print("== mana that stays until end of turn (Shizuko, Karn, Tanuki Transplanter)")
    fresh(b, "Forest", "", extra=["p0persistentmana=G G G"])
    click(b, mine(b, "Forest"))
    check(pool(b.me()) == {"G": 4}, f"three such mana and one from a Forest: {pool(b.me())}")
    check(stays(b.me()) == [("turn", "G", "", 3)], f"the state says three of the four stay this turn: {stays(b.me())}")
    step(b)
    check(pool(b.me()) == {"G": 3}, f"a step later the Forest's mana is gone and the three remain: {pool(b.me())}")
    to_next_turn(b)
    check(pool(b.me()) == {}, f"in the next turn they are gone too: {pool(b.me())}")


def t_pay(b):
    print("== paying: floating mana goes first, and Auto taps no land while the pool can pay")
    fresh(b, "Forest;Forest;Forest;Upwelling", "Grizzly Bears;Centaur Courser;Ornithopter", extra=["p0manapool=G G"])
    click(b, hand(b, "Grizzly Bears"))
    check("Pay Mana Cost: {1}{G}" in msg(b) and b.state["prompt"]["okLabel"] == "Auto", f"the payment prompt: {msg(b)[-30:]!r}")
    b.send({"t": "ok"}); b.settle(0.6)
    check(len(b.state["stack"]) == 1 and pool(b.me()) == {} and tapped(b) == [], f"Auto paid Grizzly Bears from the pool and tapped nothing (pool {pool(b.me())}, tapped {tapped(b)})")
    b.send({"t": "undo"}); b.settle(1.0)
    check(not b.state["stack"] and in_hand(b, "Grizzly Bears") and pool(b.me()) == {"G": 2}, f"undo: the Bears are back in hand and the two green float again ({pool(b.me())})")
    click(b, hand(b, "Centaur Courser"))
    b.send({"t": "mana", "color": "G"}); b.settle(0.5)
    check("Pay Mana Cost: {2}" in msg(b) and pool(b.me()) == {"G": 1}, f"clicking the green in my pool pays {{G}} of {{2}}{{G}}: {msg(b)[-22:]!r}, pool {pool(b.me())}")
    b.send({"t": "ok"}); b.settle(0.6)
    check(len(b.state["stack"]) == 1 and pool(b.me()) == {} and len(tapped(b)) == 1, f"Auto then uses the other floating green and taps one land for the rest (tapped {tapped(b)})")
    b.send({"t": "undo"}); b.settle(1.0)
    check(pool(b.me()) == {"G": 2} and tapped(b) == [] and in_hand(b, "Centaur Courser"), f"undo: both green float again and the land is untapped ({pool(b.me())}, {tapped(b)})")

    print("== colorless from the pool")
    fresh(b, "Forest;Sol Ring;Upwelling", "Centaur Courser", extra=["p0manapool=C C"])
    click(b, hand(b, "Centaur Courser"))
    b.send({"t": "mana", "color": "C"}); b.settle(0.5)
    check("Pay Mana Cost: {1}{G}" in msg(b) and pool(b.me()) == {"C": 1}, f"clicking the colorless in my pool pays {{1}}: {msg(b)[-22:]!r}, pool {pool(b.me())}")
    b.send({"t": "ok"}); b.settle(0.6)
    check(len(b.state["stack"]) == 1 and pool(b.me()) == {} and tapped(b) == ["Forest"], f"Auto pays the rest with the other colorless and the Forest, leaving Sol Ring (tapped {tapped(b)})")
    b.send({"t": "ok"}); resolve(b)
    check(any(c["name"] == "Centaur Courser" for c in b.me()["battlefield"]), "Centaur Courser resolves")


def t_undo(b):
    print("== undo and cancel put floating mana back where it was")
    fresh(b, "Forest;Forest;Forest;Upwelling", "Grizzly Bears;Centaur Courser")
    click(b, mine(b, "Forest")); click(b, mine(b, "Forest", 1))
    check(pool(b.me()) == {"G": 2} and len(tapped(b)) == 2, f"two Forests tapped for mana: {pool(b.me())}")
    click(b, hand(b, "Grizzly Bears")); b.send({"t": "ok"}); b.settle(0.6)
    check(len(b.state["stack"]) == 1 and pool(b.me()) == {}, "Grizzly Bears cast with it")
    b.send({"t": "undo"}); b.settle(1.0)
    check(in_hand(b, "Grizzly Bears") and pool(b.me()) == {"G": 2} and len(tapped(b)) == 2, f"undo the spell: the mana floats again, the Forests stay tapped ({pool(b.me())}, {len(tapped(b))} tapped)")
    b.send({"t": "undo"}); b.settle(1.0)
    check(pool(b.me()) == {"G": 1} and len(tapped(b)) == 1, f"undo again: one Forest untaps and its mana leaves the pool ({pool(b.me())}, {len(tapped(b))} tapped)")
    b.send({"t": "undo"}); b.settle(1.0)
    check(pool(b.me()) == {} and tapped(b) == [], f"and again: the pool is empty and nothing is tapped ({pool(b.me())})")
    click(b, mine(b, "Forest"))
    click(b, hand(b, "Centaur Courser")); b.send({"t": "mana", "color": "G"}); b.settle(0.5)
    click(b, mine(b, "Forest", 1))
    check("Pay Mana Cost: {1}" in msg(b) and pool(b.me()) == {}, f"Centaur Courser partly paid, from the pool and from a land: {msg(b)[-22:]!r}")
    b.send({"t": "cancel"}); b.settle(0.8)
    check(in_hand(b, "Centaur Courser") and pool(b.me()) == {"G": 1} and len(tapped(b)) == 1,
          f"Cancel: the floating green is back, the land tapped for the payment is untapped ({pool(b.me())}, {len(tapped(b))} tapped)")


def t_ai(b):
    print("== an AI under Upwelling spends mana it carried into its turn")
    board(b, "Forest;Upwelling", "", "Mountain;Mountain", extra=["p1manapool=R R", "p1hand=Hill Giant"])
    check(pool(b.opp(0)) == {"R": 2}, f"the AI starts with two red floating and two Mountains: {pool(b.opp(0))}")
    b.send({"t": "stops", "mine": ["MAIN1"], "theirs": ["UPKEEP", "END_OF_TURN"]})
    step(b)
    print(f"   at its upkeep: pool {pool(b.opp(0))}, tapped {[c['name'] for c in b.opp(0)['battlefield'] if c['tapped']]}")
    check(sum(pool(b.opp(0)).values()) >= 2, "the mana is still there at its upkeep")
    for _ in range(8):   # I am also given priority when it casts something
        step(b)
        if b.state["phase"] == "END_OF_TURN" or b.state["activePlayer"] == b.state["me"]: break
        print(f"   {b.state['phase']}: pool {pool(b.opp(0))}, stack {[x.get('text', '')[:30] for x in b.state['stack']]}")
    names = [c["name"] for c in b.opp(0)["battlefield"]]
    check("Hill Giant" in names, f"by its end step it has cast Hill Giant ({{3}}{{R}}) with two lands and the floating mana: {names}")
    check(b.state["phase"] == "END_OF_TURN" and b.state["activePlayer"] != b.state["me"], f"(seen at its end step: {b.state['phase']})")


def t_ai_steady(b):
    print("== an AI's floating mana does not flicker while it thinks: its trial payments are not sent")
    board(b, "Forest;Upwelling", "", "Upwelling", extra=["p1manapool=" + " ".join(["G"] * 40 + ["R"] * 20),
          "p1hand=Craw Wurm;Hill Giant;Grizzly Bears;Stonecoil Serpent;Colossal Dreadmaw;Enormous Baloth;Vastwood Gorger"])
    check(pool(b.opp(0)) == {"G": 40, "R": 20}, f"the AI starts with 60 mana floating and no land: {pool(b.opp(0))}")
    seen = []
    pump = b.pump
    def recording(timeout):
        m = pump(timeout)
        if m and m["t"] == "state":
            n = sum(next(p for p in m["players"] if p["id"] == b.opp(0)["id"])["mana"].values())
            if not seen or seen[-1] != n: seen.append(n)
        return m
    b.pump = recording
    try:
        ai_turn(b)
    finally:
        b.pump = pump
    print("   its pool, as the states showed it:", seen)
    check(len(seen) >= 2 and seen[-1] < 60, f"it spent some of it ({seen[-1]} left)")
    check(all(x >= y for x, y in zip(seen, seen[1:])), "with nothing to make mana with, the count only ever went down")
    cast = [c["name"] for c in b.opp(0)["battlefield"] + b.opp(0)["graveyard"] if c["name"] != "Upwelling"]
    print("   it cast:", cast)


def ai_turn(b):
    """Let the first opponent play its turn; I stand at its end step afterwards."""
    b.send({"t": "stops", "mine": ["MAIN1", "END_OF_TURN"], "theirs": ["END_OF_TURN"]})
    for _ in range(12):
        step(b)
        if b.state["phase"] == "END_OF_TURN" and b.state["activePlayer"] == b.opp(0)["id"]: return
    raise SystemExit("the AI's end step never came")


def t_ai_pinnacle(b):
    print("== an AI goes on feeding Helix Pinnacle past ten counters, with no more than it still needs (forge-ai-manapool.patch)")
    board(b, "Forest", "", "Upwelling;Helix Pinnacle|Counters:TOWER=60", extra=["p1manapool=" + " ".join(["G"] * 30)])
    tower = lambda: next(c for c in b.opp(0)["battlefield"] if c["name"] == "Helix Pinnacle")["counters"].get("tower", 0)
    check(tower() == 60 and pool(b.opp(0)) == {"G": 30}, f"Helix Pinnacle starts with 60 counters and the AI with 30 green floating ({tower()}, {pool(b.opp(0))})")
    ai_turn(b)
    check(tower() == 90, f"after a turn round all 30 are on it: {tower()} counters")
    # the game ends here, so this is the last scenario
    board(b, "Forest", "", "Upwelling;Helix Pinnacle|Counters:TOWER=95", extra=["p1manapool=" + " ".join(["G"] * 30)])
    b.send({"t": "stops", "mine": ["MAIN1"], "theirs": []})
    b.send({"t": "ok"})
    b.wait(lambda s: s["gameOver"], "the game to end", 60, idle_ok=True); b.settle(1.0)
    o = b.opp(0)
    check(tower() == 100 and pool(o).get("G", 0) >= 25, f"from 95 it adds the five it needs and keeps the rest: {tower()} counters, pool {pool(o)}")
    check(o.get("won") and o.get("winSource") == "Helix Pinnacle", f"and wins at its upkeep by Helix Pinnacle ({o.get('winSource')})")


def t_ai_small_x(b):
    print("== an AI with Kruphix keeps an X spell rather than cast it for X=2 from leftover mana (forge-ai-manapool.patch)")
    lands = ";".join(["Forest|Tapped"] * 4 + ["Island|Tapped"] * 3)
    def after(bf):
        board(b, "Forest", "", bf, extra=["p1hand=Craw Wurm;Stonecoil Serpent"])
        ai_turn(b)
        return [c["name"] for c in b.opp(0)["battlefield"] if c["name"] not in ("Forest", "Island")], b.opp(0)["handCount"]
    names, left = after(lands)
    print("   without Kruphix:", names)
    check("Stonecoil Serpent" in names, "without Kruphix it casts Stonecoil Serpent that turn")
    names, left = after(lands + ";Kruphix, God of Horizons")
    print("   with Kruphix:", names, "| cards in hand:", left)
    check("Craw Wurm" in names and "Stonecoil Serpent" not in names and left == 1, "with Kruphix it casts Craw Wurm and keeps the Serpent for a bigger X")


TESTS = {f.__name__[2:]: f for f in [t_plain, t_upwelling, t_kruphix, t_horizon_stone, t_until_end_of_turn, t_pay, t_undo, t_ai, t_ai_steady,
                                     t_ai_small_x, t_ai_pinnacle]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(900, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Bridge()
    code = 0
    try:
        start(b)
        for n in names:
            b.send({"t": "stops", "mine": ALL, "theirs": ALL})   # wait for me at every step, so each one can be looked at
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
