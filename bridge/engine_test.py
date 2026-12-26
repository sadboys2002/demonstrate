#!/usr/bin/env python3
"""Scripted check of engine bugs fixed in Forge (docs/open-bugs.md, section A), each on a fixed board where an AI
opponent takes one turn and I only pass: two "you may" triggers that answer each other (A1), one that copies its own
card (A18), Guardian Archon's "protection from the chosen player" in the AI's pump check (A2), a token copy of Sewer
Nemesis in the look-ahead's copy of the game (A3), goaded creatures in the AI's attack (A4), a board full of Slivers
with their triggers on the stack (A5), Mind Grind's "X can't be 0" (A6) and Eon Frolicker's protection from one player
while another attacks (A17), and combats paid for without end (A19). Besides the board, each test reads what the engine wrote to its log during the turn.
usage: engine_test.py [name ...] (no names = all)"""
import os, re, sys, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/engine_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, fresh_game, hand, click, pay, pass_until_empty


def err_mark(): return os.path.getsize(ERR)
def err_since(mark):
    with open(ERR, errors="replace") as f:
        f.seek(mark); return f.read()


def counters(c): return (c.get("counters") or {}).get("+1/+1", 0)
def named(player, name): return [c for c in player["battlefield"] if c["name"] == name]


def my_main(b, timeout=180):
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"],
           "my main phase", timeout, idle_ok=True)


def ai_turn(b, p1bf, p1hand="", think=False, extra=(), p0bf="Forest", others="", timeout=120, turns=1, pass_all=False):
    """Opponent 1 gets this board at its upkeep and plays `turns` turns; I only pass. With `think` the opponents look
    ahead as they do in a real game, otherwise they follow Forge's fixed rules. Returns (opponent 1, seconds, what the
    engine logged)."""
    my_main(b)
    keys = {l.split("=")[0] for l in extra}
    lines = ["turn=6", "activeplayer=p1", "activephase=UPKEEP", "removesummoningsickness=true",
             "p0life=40", "p1life=39", "p2life=40", "p3life=40", f"p0battlefield={p0bf}", "p0hand=",
             f"p1battlefield={p1bf}", f"p1hand={p1hand}", f"p2battlefield={others}", "p2hand=", f"p3battlefield={others}", "p3hand="]
    lines += [f"p{i}library={LIB}" for i in range(4) if f"p{i}library" not in keys] + list(extra)
    mark = err_mark(); t0 = time.time()
    cmd = {"t": "setup", "lines": lines}
    if not think: cmd["ai"] = "rules"
    b.send(cmd)
    one = b.opp(0)["id"]
    b.wait(lambda s: s["activePlayer"] == one and b.opp(0)["life"] == 39, "the new board", 30, idle_ok=True)
    if pass_all: b.send({"t": "endTurn"})   # "pass until end of turn": the script's own pauses are not part of what is timed
    for n in range(turns):
        b.wait(lambda s: s["gameOver"] or b.me()["lost"] or s["activePlayer"] != one, "opponent 1's turn to end", timeout, idle_ok=True)
        if n + 1 < turns:
            b.wait(lambda s: s["gameOver"] or b.me()["lost"] or s["activePlayer"] == one, "opponent 1's next turn", timeout * 3, idle_ok=True)
    return b.opp(0), time.time() - t0, err_since(mark)


def t_optional_loop(b):
    print("== A1: two Enduring Scalelords answer each other's 'you may put a counter': the AI stops by itself")
    lands = ";".join(["Forest"] * 4)
    o, secs, err = ai_turn(b, f"{lands};Enduring Scalelord;Enduring Scalelord;Good-Fortune Unicorn", "Grizzly Bears", timeout=90)
    got = [counters(c) for c in named(o, "Enduring Scalelord")]
    print(f"   opponent 1's turn took {secs:.0f} s; counters on the Scalelords: {got}; Bears in play: {len(named(o, 'Grizzly Bears'))}")
    check(not b.state["gameOver"], "the game goes on (no draw)")
    check(len(got) == 2 and min(got) >= 1, "the loop was used: both Scalelords got counters")
    check(len(got) == 2 and max(got) <= 40, f"and it ended after a few rounds ({got})")


def t_optional_loop_thinking(b):
    print("== A1: the same board with the look-ahead on")
    lands = ";".join(["Forest"] * 4)
    o, secs, err = ai_turn(b, f"{lands};Enduring Scalelord;Enduring Scalelord;Good-Fortune Unicorn", "Grizzly Bears", think=True, timeout=150)
    got = [counters(c) for c in named(o, "Enduring Scalelord")]
    print(f"   opponent 1's turn took {secs:.0f} s; counters on the Scalelords: {got}")
    check(not b.state["gameOver"] and len(got) == 2 and max(got) <= 40, f"the turn ended, the counters are bounded ({got})")


def t_token_loop(b):
    # with every permanent an enchantment, each token copy of the Spiritdancer sees itself enter and copies itself; "only
    # once each turn" is no brake, since each token is a new object with a turn's use of its own
    for think in (False, True):
        print(f"== A18: Ondu Spiritdancer copies itself while everything is an enchantment ({'look-ahead' if think else 'fixed rules'})")
        lands = ";".join(["Plains"] * 5)
        o, secs, err = ai_turn(b, f"{lands};Enchanted Evening", "Ondu Spiritdancer", think=think, timeout=90)
        n = len(named(o, "Ondu Spiritdancer"))
        print(f"   opponent 1's turn took {secs:.0f} s; Spiritdancers in play: {n}")
        check(not b.state["gameOver"], "the game goes on (no draw)")
        check(2 <= n <= 25, f"the loop was used and ended after a few rounds ({n})")


def t_combat_loop(b):
    print("== A19: Lightning Runner pays for one more combat for ever while nobody can lose the game")
    # the Runner and three Miners make the eight energy again in every combat; the Angels are tapped, so nothing blocks
    angel = "Platinum Angel|Tapped"
    o, secs, err = ai_turn(b, ";".join(["Lightning Runner"] + ["Aethergeode Miner"] * 3), p0bf=f"Forest;{angel}", others=angel,
                           extra=["p1counters=ENERGY=8"], timeout=240, pass_all=True)
    lives = [p["life"] for p in b.state["players"]]
    print(f"   opponent 1's turn took {secs:.0f} s; life totals {lives}")
    check(not b.state["gameOver"], "the turn ended and the game goes on")
    check(min(lives) < 0, "the loop was used: someone is far below 0")


def t_rad_counters(b):
    print("== A20: the look-ahead while players have rad counters")
    # the copy of the game made a second Radiation effect for each of them, with no original, and most look-aheads were lost
    lands = ";".join(["Forest"] * 5)
    o, secs, err = ai_turn(b, f"{lands};Hill Giant", "Grizzly Bears;Craw Wurm;Giant Spider", think=True, turns=2, timeout=120,
                           extra=["p0counters=RAD=2", "p1counters=RAD=2", "p2counters=RAD=2"])
    bad = [l for l in err.splitlines() if "rollout failed" in l]
    print(f"   two turns took {secs:.0f} s; opponent 1 has {len(o['battlefield'])} permanents")
    check(any(l.startswith("LIFE") or "mill" in l.lower() for l in b.log), "the rad counters did their work")
    check(not bad, f"no rollout was lost ({len(bad)}{': ' + bad[0][:150] if bad else ''})")


def t_guardian_archon(b):
    print("== A2: Guardian Archon's 'protection from the chosen player' in the AI's pump check")
    lands = ";".join(["Plains"] * 7)
    o, secs, err = ai_turn(b, f"{lands};Serra Angel", "Guardian Archon", p0bf="Forest;Grizzly Bears;Giant Spider", others="Hill Giant", turns=2, timeout=120)
    print(f"   Guardian Archon in play: {len(named(o, 'Guardian Archon'))}; two turns took {secs:.0f} s")
    check(len(named(o, "Guardian Archon")) == 1, "the AI cast Guardian Archon")
    bad = [l for l in err.splitlines() if "NumberFormatException" in l or "ChosenPlayerUID" in l]
    check(not bad, f"no error about the chosen player in the engine log ({len(bad)} lines{': ' + bad[0][:120] if bad else ''})")


def t_sewer_nemesis_copy(b):
    print("== A3: a token copy of Sewer Nemesis in the look-ahead's copy of the game")
    grave = ["p%dgraveyard=Forest;Forest;Forest" % i for i in range(4)]
    b.notices = []
    lands = ";".join(["Swamp"] * 5 + ["Mountain"] * 3)
    # Flameshadow Conjuring copies the Nemesis when it enters; the token is there for the rest of the turn
    o, secs, err = ai_turn(b, f"{lands};Flameshadow Conjuring", "Sewer Nemesis;Grizzly Bears;Forest", think=True, extra=grave, timeout=150)
    n = named(o, "Sewer Nemesis")
    tokens = [c for c in n if c.get("token")]
    print(f"   Sewer Nemesis in play: {len(n)} (tokens seen at the end of the turn: {len(tokens)}); the turn took {secs:.0f} s")
    made = len([n for n in getattr(b, "notices", []) if n.get("title") == "Sewer Nemesis"]) >= 2 or tokens   # one "picked" per Nemesis
    check(len(n) >= 1, "the AI cast Sewer Nemesis")
    check(bool(made), "and paid for the token copy")
    bad = [l for l in err.splitlines() if "rollout failed" in l or "Error in Keyword" in l]
    check(not bad, f"no rollout was lost ({len(bad)}{': ' + bad[0][:150] if bad else ''})")


def t_forced_attackers(b):
    print("== A4: goaded creatures are in the attack the AI declares, without a repair")
    for think in (False, True):
        my_main(b)
        lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
                 "p0life=40", "p1life=40", "p2life=40", "p3life=40",
                 "p0battlefield=Mountain;Mountain;Mountain;Mountain;Wall of Stone", "p0hand=Disrupt Decorum",
                 "p1battlefield=Forest;Forest;Craw Wurm;Hill Giant;Grizzly Bears;Serra Angel", "p1hand=",
                 "p2battlefield=Wall of Stone;Hill Giant", "p2hand=", "p3battlefield=Wall of Stone", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
        cmd = {"t": "setup", "lines": lines}
        if not think: cmd["ai"] = "rules"
        b.send(cmd)
        b.wait(lambda s: any(c["name"] == "Disrupt Decorum" for c in b.me()["hand"]) and s["prompt"]["okEnabled"], "the board", 20)
        b.settle(0.4)
        b.log.clear(); mark = err_mark()
        click(b, hand(b, "Disrupt Decorum")); pay(b, auto=True); pass_until_empty(b)
        goaded = "goaded" in " ".join(c["text"] for c in b.opp(0)["battlefield"] if c["name"] == "Craw Wurm").lower()
        b.send({"t": "endTurn"})
        one = b.opp(0)["id"]
        b.wait(lambda s: s["activePlayer"] == one, "opponent 1's turn", 60, idle_ok=True)
        b.wait(lambda s: s["activePlayer"] != one, "opponent 1's turn to end", 150, idle_ok=True)
        b.settle(0.5)
        err = err_since(mark)
        attacks = [l for l in b.log if l.startswith("COMBAT") and "to attack" in l and "Craw Wurm" in l]
        first = attacks[0] if attacks else ""
        repaired = [l for l in err.splitlines() if l.startswith("AI Attack declaration")]
        print(f"   {'look-ahead' if think else 'fixed rules'}: {first[:170]!r}; repairs: {len(repaired)}")
        for l in repaired[:4]: print("      ", l[:220])
        check(goaded, "Disrupt Decorum resolved: the Wurm is goaded")
        check("Craw Wurm" in first and "Hill Giant" in first, "the goaded creatures attacked")
        check(bool(first) and "attack You" not in first, "and none of them attacked me")
        check(not repaired, f"the declaration needed no repair ({len(repaired)})")


SLIVERS = ["Sliver Gravemother", "Gemhide Sliver", "Hatchery Sliver", "Taunting Sliver", "Harmonic Sliver", "Two-Headed Sliver",
           "Hibernation Sliver", "Striking Sliver", "Winged Sliver", "Crystalline Sliver", "Bonescythe Sliver", "Synapse Sliver",
           "Crypt Sliver", "Sinew Sliver", "Quick Sliver", "Shifting Sliver", "Blur Sliver", "Might Sliver", "Sentinel Sliver",
           "Cloudshredder Sliver", "Realmwalker"]


def t_sliver_turn(b):
    print("== A5: a board of Slivers that all tap for mana, encore from the graveyard, goad triggers on the stack")
    lands = ";".join(["Forest", "Island", "Swamp", "Mountain", "Plains", "Forest", "Island", "Swamp"])
    bf = lands + ";" + ";".join(SLIVERS)
    grave = ["p1graveyard=Taunting Sliver;Hatchery Sliver;Harmonic Sliver;Two-Headed Sliver;Striking Sliver;Winged Sliver;Taunting Sliver"]
    others = "Forest;Hill Giant;Craw Wurm;Grizzly Bears;Sol Ring;Land Tax;Serra Angel"
    o, secs, err = ai_turn(b, bf, "Sliver Hivelord;Taunting Sliver", think=True, extra=grave, p0bf="Forest;Wall of Stone;Sol Ring", others=others, timeout=400, pass_all=True)
    timeouts = err.count("AI eval thread at timeout")
    made = sum(1 for c in o["battlefield"] if c.get("token"))
    goads = sum(1 for l in b.log if "goad target creature" in l)
    print(f"   opponent 1's turn took {secs:.0f} s with {timeouts} AI timeouts; goad triggers resolved: {goads}; tokens left: {made}")
    check(timeouts <= 2, f"the AI did not run into its time limit at every priority ({timeouts} timeouts)")
    check(goads >= 3, f"Taunting Sliver's triggers were on the stack and resolved ({goads})")
    check(secs < 240, f"the turn took less than four minutes ({secs:.0f} s; it did not end before the fix)")


def t_mind_grind(b):
    print("== A6: the AI casts Mind Grind for X of at least 1, or not at all")
    lands = ";".join(["Island"] * 4 + ["Swamp"] * 4)
    six = ";".join(["Island"] * 3 + ["Swamp"] * 3)
    grave = ["p%dgraveyard=Forest;Forest;Forest" % i for i in range(4)]
    # the last two are the board of mill g302: a second spell in hand that takes four of the six mana
    for think, bf, hand_, label in ((False, lands, "Mind Grind", "eight lands, fixed rules"), (True, lands, "Mind Grind", "eight lands, look-ahead"),
                                    (True, six, "Mind Grind;Sewer Nemesis", "six lands and Sewer Nemesis in hand, look-ahead"),
                                    (False, six, "Mind Grind;Sewer Nemesis", "six lands and Sewer Nemesis in hand, fixed rules"),
                                    (True, "Island;Swamp", "Mind Grind", "two lands and no land to draw, look-ahead"),
                                    (False, "Island;Swamp", "Mind Grind", "two lands and no land to draw, fixed rules")):
        my_main(b); b.settle(0.3)
        b.log.clear()
        nolands = ["p1library=" + ";".join(["Grizzly Bears"] * 30)] if bf == "Island;Swamp" else []
        o, secs, err = ai_turn(b, bf, hand_, think=think, extra=grave + nolands, timeout=150)
        b.settle(0.5)
        cast = any("cast Mind Grind" in l for l in b.log)
        lines = [l for l in b.log if l.startswith("STACK_RESOLVE: Mind Grind")]
        x = [int(m.group(1)) for l in lines for m in [re.search(r"X=(\d+)", l)] if m]
        print(f"   {label}: cast: {cast}; X: {x}; libraries: {[p['libraryCount'] for p in b.state['players']]}")
        for l in lines: print("      ", l[:200])
        check(not cast or (len(x) == 1 and x[0] >= 1), "Mind Grind was not cast for X = 0")
        if bf == lands: check(cast, "with eight lands it was cast")


def t_player_protection(b):
    print("== A17: Eon Frolicker gives me protection from opponent 1; the other opponents attack")
    for think in (False, True):
        my_main(b)
        lines = ["turn=5", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true",
                 "p0life=40", "p1life=40", "p2life=40", "p3life=40",
                 "p0battlefield=Island;Island;Island;Island", "p0hand=Eon Frolicker",
                 "p1battlefield=Forest;Hill Giant", "p1hand=", "p2battlefield=Forest;Craw Wurm;Hill Giant", "p2hand=",
                 "p3battlefield=Forest;Craw Wurm", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
        cmd = {"t": "setup", "lines": lines}
        if not think: cmd["ai"] = "rules"
        b.send(cmd)
        b.wait(lambda s: any(c["name"] == "Eon Frolicker" for c in b.me()["hand"]) and s["prompt"]["okEnabled"], "the board", 20)
        b.settle(0.4)
        b.log.clear(); mark = err_mark(); crashes = check.failed
        me, one, two = b.state["me"], b.opp(0)["id"], b.opp(1)["id"]
        click(b, hand(b, "Eon Frolicker")); pay(b, auto=True)
        b.wait(lambda s: one in s["prompt"]["selectablePlayers"], "the trigger's target", 20, idle_ok=True)
        b.send({"t": "player", "id": one}); b.settle(0.5)
        pass_until_empty(b)
        check(len(named(b.me(), "Eon Frolicker")) == 1, "Eon Frolicker is in play, its trigger aimed at opponent 1")
        b.send({"t": "endTurn"})
        turns = []   # whose turns were played, in order
        def back(s):
            if not turns or turns[-1] != (s["turn"], s["activePlayer"]): turns.append((s["turn"], s["activePlayer"]))
            return s["gameOver"] or check.failed > crashes or (s["activePlayer"] == me and s["turn"] > 5)
        b.wait(back, "my next turn", 120, idle_ok=True)
        b.settle(0.5)
        bad = [l for l in err_since(mark).splitlines() if "NullPointerException" in l]
        order = [p for _, p in turns if p != me]
        attacks = [l for l in b.log if l.startswith("COMBAT") and "to attack" in l]
        print(f"   {'look-ahead' if think else 'fixed rules'}:", *(l[:120] for l in attacks), sep="\n      ")
        check(not bad, f"no error in the engine log ({len(bad)}{': ' + bad[0][:150] if bad else ''})")
        check(order.count(one) == 2 and two in order and b.state["activePlayer"] == me, "opponent 1 had the extra turn, and the round came back to me")
        check(any(l.startswith(f"COMBAT: {b.opp(1)['name']} ") for l in attacks), "opponent 2, who is not the one named, attacked")


TESTS = {f.__name__[2:]: f for f in [t_optional_loop, t_optional_loop_thinking, t_token_loop, t_combat_loop, t_rad_counters, t_guardian_archon, t_sewer_nemesis_copy, t_forced_attackers,
                                     t_mind_grind, t_player_protection, t_sliver_turn]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(2400, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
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
            if b.state and (b.state["gameOver"] or any(p["lost"] for p in b.state["players"])):
                fresh_game(b)
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code or (1 if check.failed else 0))
