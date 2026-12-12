#!/usr/bin/env python3
"""Scripted check of "you win the game" cards through the bridge, on fixed boards: Approach of the Second Sun cast
twice by me (seventh from the top, then the win), a win while other spells are on the stack, a win in the middle of
combat, an opponent's upkeep and end-step wins that I lose to (Revel in Riches, Mechanized Production, Simic
Ascendancy, Biovisionary), and a card that knocks only me out. usage: altwin_test.py [name ...]   (no names = all)"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, board, hand, mine, msg, click, pay, resolve, fresh_game, fate

TREASURE = "T:c_a_treasure_sac"


def outcome(b):
    return [(p["name"], "won" if p.get("won") else fate(p), p.get("winSource") or p.get("lossSource")) for p in b.state["players"]]


def everyone_lost_to(b, winner, card):
    """The game is over, `winner` won with `card`, and each other player lost to that card."""
    s = b.state
    print("   outcome:", outcome(b))
    check(s["gameOver"], "the game is over")
    check(winner.get("won") is True and winner.get("winSource") == card and not winner["lost"], f"the winner's state names {card}")
    others = [p for p in s["players"] if p["id"] != winner["id"]]
    check(all(p["lost"] and p.get("lossReason") == "opponentWon" and p.get("lossSource") == card for p in others),
          f"each of the other three lost because {card} won")
    check(not s["prompt"]["okEnabled"] and not s["prompt"]["selectableCards"] and not s["prompt"]["actionableCards"],
          "nothing is being asked of me after the end")


def game_over(b, timeout=40, idle_ok=True):
    b.wait(lambda s: s["gameOver"], "the game to end", timeout, idle_ok=idle_ok)
    return b.settle(0.6)


def t_approach(b):
    print("== Approach of the Second Sun: first cast, drawn again as the seventh card, second cast wins")
    lands = ";".join(["Plains"] * 4 + ["Island"] * 20)
    board(b, lands, "Tidings;Jace's Ingenuity;Approach of the Second Sun")
    lib = b.me()["libraryCount"]
    click(b, hand(b, "Approach of the Second Sun")); pay(b, auto=True); resolve(b)
    me = b.me()
    check(me["life"] == 47, f"the first cast gains 7 life ({me['life']})")
    check(me["libraryCount"] == lib + 1 and not any(c["name"].startswith("Approach") for c in me["graveyard"] + me["hand"]),
          f"and goes into my library, not the graveyard ({lib} -> {me['libraryCount']} cards)")
    check(not b.state["gameOver"], "the game goes on")
    click(b, hand(b, "Tidings")); pay(b, auto=True); resolve(b)
    names = [c["name"] for c in b.me()["hand"]]
    check("Approach of the Second Sun" not in names and names.count("Forest") == 4, f"four draws do not reach it ({names})")
    click(b, hand(b, "Jace's Ingenuity")); pay(b, auto=True); resolve(b)
    names = [c["name"] for c in b.me()["hand"]]
    check(names.count("Forest") == 6 and names.count("Approach of the Second Sun") == 1, f"it is the seventh card drawn ({names})")
    click(b, hand(b, "Approach of the Second Sun")); pay(b, auto=True)
    game_over(b)
    check(b.me()["life"] == 47, f"the second cast wins instead of gaining life ({b.me()['life']})")
    everyone_lost_to(b, b.me(), "Approach of the Second Sun")
    fresh_game(b)


def t_approach_not_from_hand(b):
    print("== Approach of the Second Sun: a second cast that is not from my hand does not win")
    lands = ";".join(["Mountain"] * 16 + ["Plains"] * 4)
    board(b, lands, "Past in Flames;Approach of the Second Sun", extra=["p0graveyard=Approach of the Second Sun"])
    click(b, hand(b, "Approach of the Second Sun")); pay(b, auto=True); resolve(b)
    check(b.me()["life"] == 47 and not b.state["gameOver"], "first cast from my hand: 7 life")
    click(b, hand(b, "Past in Flames")); pay(b, auto=True); resolve(b)
    yard = [c for c in b.me()["graveyard"] if c["name"] == "Approach of the Second Sun"]
    castable = [c for c in yard if c["id"] in b.state["prompt"]["actionableCards"]]
    check(bool(castable), "Past in Flames lets me cast the Approach in my graveyard")
    if not castable:
        print("   prompt:", msg(b)); return
    click(b, castable[0]); pay(b, auto=True); resolve(b)
    check(not b.state["gameOver"] and b.me()["life"] == 54, f"cast from the graveyard it gains 7 again and nobody wins (life {b.me()['life']}, over {b.state['gameOver']})")


def t_win_on_stack(b):
    print("== a win while my own spells are still on the stack (Laboratory Maniac, a draw in response)")
    board(b, "Island;Island;Island;Island;Island;Island;Laboratory Maniac", "Divination;Opt", extra=["p0library="])
    click(b, hand(b, "Divination")); pay(b)
    b.settle(0.5)
    check(len(b.state["stack"]) == 1 and b.state["prompt"]["okEnabled"], "Divination is on the stack and I hold priority")
    click(b, hand(b, "Opt")); pay(b)
    b.settle(0.5)
    check(len(b.state["stack"]) == 2, f"Opt is on the stack above it ({[x.get('name') for x in b.state['stack']]})")
    b.send({"t": "ok"})
    game_over(b, idle_ok=False)
    print("   stack at the end:", [x.get("name") for x in b.state["stack"]], "| phase:", b.state["phase"])
    everyone_lost_to(b, b.me(), "Laboratory Maniac")
    fresh_game(b)


def t_win_in_combat(b):
    print("== a win in the middle of combat (a draw with Laboratory Maniac after attackers are declared)")
    board(b, "Island;Island;Laboratory Maniac;Grizzly Bears", "Opt", "Hill Giant", extra=["p0library="])
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    click(b, mine(b, "Grizzly Bears"), 0.4)
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2", "COMBAT_DECLARE_BLOCKERS"], "theirs": []})   # the app's Stops button
    b.send({"t": "ok"})
    opt = hand(b, "Opt")
    s = b.wait(lambda s: s["combat"] and s["prompt"]["okEnabled"] and opt["id"] in s["prompt"]["actionableCards"]
               and "attack with" not in s["prompt"]["message"].lower(), "priority during combat", 20)
    print("   priority in", s["phase"], "with", len(s["combat"]), "attacker declared")
    check(s["phase"].startswith("COMBAT"), "I hold priority inside combat")
    click(b, opt); pay(b)
    b.send({"t": "ok"})
    game_over(b, idle_ok=False)
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2"], "theirs": []})
    print("   phase at the end:", b.state["phase"], "| combat:", len(b.state["combat"]))
    check(b.state["phase"].startswith("COMBAT"), "the game ended inside the combat phase")
    everyone_lost_to(b, b.me(), "Laboratory Maniac")
    fresh_game(b)


def opponent_wins(b, title, p1bf, card, my_turn_ends=False, extra=()):
    """Opponent 1 has a board that wins at their upkeep (or at the next end step); I only pass."""
    print("==", title)
    board(b, "Forest;Grizzly Bears", "", p1bf, extra=list(extra))
    turn = b.state["turn"]
    game_over(b, 60)
    s = b.state
    print("   ended on turn", s["turn"], s["phase"], "| active:", next(p["name"] for p in s["players"] if p["id"] == s["activePlayer"]))
    if my_turn_ends:
        check(s["turn"] == turn and s["activePlayer"] == s["me"], "it ended on my own turn")
    else:
        check(s["activePlayer"] == b.opp(0)["id"] and s["phase"] == "UPKEEP", "it ended in the opponent's upkeep")
    me = b.me()
    check(me["lost"] and me.get("lossReason") == "opponentWon" and me.get("lossSource") == card, f"I lost because {card} won ({fate(me)}, {me.get('lossSource')})")
    everyone_lost_to(b, b.opp(0), card)
    fresh_game(b)


def t_lose_to_revel(b):
    opponent_wins(b, "an opponent's Revel in Riches with ten Treasures wins at their upkeep",
                  "Revel in Riches;" + ";".join([TREASURE] * 10), "Revel in Riches")


def t_revel_nine(b):
    print("== Revel in Riches with nine Treasures does not win")
    board(b, "Forest;Grizzly Bears", "", "Revel in Riches;" + ";".join([TREASURE] * 9))
    turn = b.state["turn"]
    # the turn number, not "opponent 2 is active": an AI turn with an empty board can go by between two state messages
    s = b.wait(lambda s: s["gameOver"] or s["turn"] > turn + 1, "the turn after opponent 1's", 60, idle_ok=True)
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"]), "nobody has won or lost after that upkeep")
    fresh_game(b)


def t_lose_to_production(b):
    opponent_wins(b, "an opponent's Mechanized Production on a Treasure: the copy makes eight, and wins",
                  "Mechanized Production|Id:901|AttachedTo:902;" + TREASURE + "|Id:902;" + ";".join([TREASURE] * 6), "Mechanized Production")


def t_lose_to_ascendancy(b):
    opponent_wins(b, "an opponent's Simic Ascendancy with twenty growth counters wins at their upkeep",
                  "Simic Ascendancy|Counters:GROWTH=20", "Simic Ascendancy")


def t_lose_to_biovisionary(b):
    opponent_wins(b, "an opponent's four Biovisionaries win at the end step of my own turn",
                  "Biovisionary;Biovisionary;Biovisionary;Biovisionary", "Biovisionary", my_turn_ends=True)


def t_knocked_out(b):
    print("== a card that makes only me lose, in combat (Phage the Untouchable; the others sit behind Propaganda): out, with the card named, and the game goes on")
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=5", "p1life=40", "p2life=40", "p3life=40", "p0battlefield=Forest", "p0hand=",
             "p1battlefield=Phage the Untouchable", "p1hand=", "p2battlefield=Propaganda", "p2hand=", "p3battlefield=Propaganda", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    s = b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"], "me to be out", 40, idle_ok=True)
    me = b.me()
    print("   me:", fate(me), me.get("lossSource"), "| life", me["life"], "| gameOver", s["gameOver"], "| phase", s["phase"], "| others:", [fate(p) for p in s["players"] if p["id"] != s["me"]])
    check(me.get("lossReason") == "effect" and me.get("lossSource") == "Phage the Untouchable" and me["life"] > 0,
          "I am out to the card's effect, not to life, and the card is named")
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"] if p["id"] != s["me"]), "the other three are still playing")
    t = s["turn"]
    s = b.wait(lambda s: s["turn"] >= t + 1 or s["gameOver"], "the AIs to keep taking turns", 60)
    check(not s["prompt"]["okEnabled"], "I am not being prompted any more")
    fresh_game(b)


TESTS = {f.__name__[2:]: f for f in [t_approach_not_from_hand, t_revel_nine, t_approach, t_win_on_stack, t_win_in_combat, t_lose_to_revel,
                                     t_lose_to_production, t_lose_to_ascendancy, t_lose_to_biovisionary, t_knocked_out]}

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
