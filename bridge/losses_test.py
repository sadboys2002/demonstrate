#!/usr/bin/env python3
"""Scripted check of the rarer ways to go out, through the bridge, on fixed boards: poison (infect, toxic, proliferate,
the tenth counter), infect damage to a creature as -1/-1 counters, an empty library (in until the next draw, then out
for decking: an opponent, and me), Maze's End winning for me and for an AI, and Door to Nothingness used by me and by
an AI on me, each time with whose card it was; and the log naming the cards of a "reveal until a land" mill. usage: losses_test.py [name ...]   (no names = all)"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, board, hand, mine, theirs, msg, click, pay, resolve, pass_until_empty, attack, fresh_game, fate
from altwin_test import everyone_lost_to, game_over

GATES = ["Azorius Guildgate", "Boros Guildgate", "Dimir Guildgate", "Golgari Guildgate", "Gruul Guildgate",
         "Izzet Guildgate", "Orzhov Guildgate", "Rakdos Guildgate", "Selesnya Guildgate", "Simic Guildgate"]
TEN_COLORS = ";".join(["Plains", "Island", "Swamp", "Mountain", "Forest"] * 2)


def poison(p): return p["counters"].get("Poison", 0)


def t_infect(b):
    print("== infect: -1/-1 counters on a creature instead of damage, poison instead of life; toxic: both")
    board(b, "Glistener Elf;Plague Stinger;Bilious Skulldweller;Forest;Forest;Forest;Swamp", "Rabid Bite", "Hill Giant")
    giant = theirs(b, 0, "Hill Giant")
    click(b, hand(b, "Rabid Bite")); click(b, mine(b, "Glistener Elf")); click(b, giant); pay(b); pass_until_empty(b)
    giant = theirs(b, 0, "Hill Giant")
    print("   Hill Giant:", giant["power"], "/", giant["toughness"], "damage", giant["damage"], "counters", giant["counters"])
    check(giant["counters"] == {"-1/-1": 1} and giant["damage"] == 0, "a 1/1 infect creature's bite leaves one -1/-1 counter and no damage")
    check((giant["power"], giant["toughness"]) == (2, 2), "the Hill Giant is a 2/2 now")
    attack(b, [mine(b, "Plague Stinger"), mine(b, "Bilious Skulldweller")])
    p1 = b.opp(0)
    print("   opponent 1:", p1["life"], "life,", p1["counters"])
    check(poison(p1) == 2 and p1["life"] == 39, f"infect gave a poison counter and no damage, toxic 1 gave damage and a counter ({p1['life']} life, {p1['counters']})")
    check(all(poison(p) == 0 for p in b.state["players"] if p["id"] != p1["id"]), "nobody else has poison counters")


def t_proliferate_tenth(b):
    print("== proliferate takes an opponent from 8 to 9, an infect attack to 10: out, for poison")
    board(b, "Contagion Clasp;Glistener Elf;Forest;Forest;Forest;Forest", "", extra=["p1counters=POISON=8", "p2counters=POISON=3", "p0counters=POISON=2"])
    check([poison(p) for p in b.state["players"]] == [2, 8, 3, 0], f"every player's poison counters are in the state ({[poison(p) for p in b.state['players']]})")
    click(b, mine(b, "Contagion Clasp")); pay(b, auto=True)
    s = b.wait(lambda s: "proliferate" in s["prompt"]["message"].lower() and s["prompt"]["selectablePlayers"], "the proliferate choice", 15, idle_ok=True)
    offered = s["prompt"]["selectablePlayers"]
    print("   proliferate offers players", offered, "and cards", s["prompt"]["selectableCards"])
    check(sorted(offered) == sorted(p["id"] for p in s["players"] if poison(p)), "proliferate offers the three players who have counters, not the fourth")
    for p in (b.opp(0), b.opp(1)):
        b.send({"t": "player", "id": p["id"]}); b.settle(0.4)
    check(sorted(b.state["prompt"]["chosenPlayers"]) == sorted([b.opp(0)["id"], b.opp(1)["id"]]), "the two opponents I clicked are marked as chosen")
    b.send({"t": "ok"}); pass_until_empty(b)
    counts = [poison(p) for p in b.state["players"]]
    print("   after proliferate:", counts)
    check(counts[1] == 9 and counts[2] == 4, f"the opponents I chose have one more ({counts})")
    check(counts[0] == 2 and counts[3] == 0, "I was not given one, and a player without counters got none")
    attack(b, [mine(b, "Glistener Elf")])
    p1 = b.opp(0)
    check(p1["lost"] and p1.get("lossReason") == "poison" and poison(p1) == 10 and p1["life"] == 40, f"the tenth counter: out, reason poison ({fate(p1)}, {p1['counters']})")
    check(not b.state["gameOver"], "the game goes on")
    fresh_game(b)


def turns(b):
    """The turns the log has seen, as "6 (Name)"."""
    return [l.split("Turn ", 1)[1] for l in b.log if l.startswith("TURN: ")]


def t_empty_library_opponent(b):
    print("== an opponent with no library is in until their draw step, then out for decking")
    board(b, "Forest;Grizzly Bears", "", extra=["p1library=", "p2library=Forest"])
    p1, p2 = b.opp(0), b.opp(1)
    check(p1["libraryCount"] == 0 and not p1["lost"], "opponent 1 has no cards in library and is still in, on my turn")
    check(p2["libraryCount"] == 1, "opponent 2 has one card left")
    before = len(turns(b))
    b.send({"t": "ok"}); b.settle(0.5)
    check(not b.opp(0)["lost"], "still in after I pass priority: an empty library alone does not lose")
    s = b.wait(lambda s: s["players"][1]["lost"] or s["gameOver"], "opponent 1 to draw", 60, idle_ok=True)
    p1 = b.opp(0)
    print("   turns:", turns(b)[-3:], "|", fate(p1))
    check(p1.get("lossReason") == "decking" and p1["life"] == 40, f"out, reason decking ({fate(p1)})")
    after_mine = [t for t in turns(b)[before:] if not t.endswith("(You)")]
    check(after_mine[0].endswith(f"({p1['name']})"), f"their turn came right after mine: they went out at their own draw ({after_mine[0]})")
    s = b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" or s["gameOver"], "my next turn", 60, idle_ok=True)
    p2 = b.opp(1)
    check(not s["gameOver"] and p2["libraryCount"] == 0 and not p2["lost"], f"opponent 2 drew their last card and is still in ({p2['libraryCount']} cards, {fate(p2)})")
    fresh_game(b)


def t_empty_library_me(b):
    print("== my own library is empty: I am in for the rest of the turn cycle and out at my next draw")
    board(b, "Forest;Grizzly Bears", "", extra=["p0library="])
    me = b.me()
    check(me["libraryCount"] == 0 and not me["lost"], "no cards in my library, still in")
    before = len(turns(b))
    s = b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"] or s["gameOver"], "my next draw", 90, idle_ok=True)
    me = b.me()
    since = turns(b)[before:]
    print("   turns since:", since, "|", s["phase"], fate(me))
    mine = [i for i, t in enumerate(since) if t.endswith("(You)")]
    check(mine == [3], "three opponents' turns went by, and I was out in the first turn of my own after that")
    check(me.get("lossReason") == "decking" and me["life"] == 40, f"out, reason decking ({fate(me)})")
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"] if p["id"] != s["me"]), "the other three play on")
    fresh_game(b)


def t_reveal_until_log(b):
    print("== Mind Grind: the cards each opponent turned over are in the log; an ordinary mill is still said once")
    def lib(*top): return ";".join(top) + ";" + LIB
    board(b, "Island;Swamp;Island;Island;Island", "Mind Grind;Mind Sculpt",
          extra=["p1library=" + lib("Opt", "Shock", "Forest"), "p2library=" + lib("Forest"), "p3library=" + lib("Grizzly Bears", "Forest")])
    def x_is_one(m):
        if m["kind"] == "input": return "1"
        if m["kind"] == "choose":
            labels = [i["label"] for i in m["items"]]
            return [labels.index("1")] if "1" in labels else NotImplemented
        return NotImplemented
    b.ask_handler = x_is_one
    start = len(b.log)
    click(b, hand(b, "Mind Grind"), 1.0); pay(b); pass_until_empty(b)
    b.ask_handler = None
    lines = [l for l in b.log[start:] if "from library into graveyard" in l]
    for l in lines: print("   ", l)
    counts = [len(p["graveyard"]) for p in (b.opp(0), b.opp(1), b.opp(2))]
    check(counts == [3, 1, 2], f"for X = 1 the opponents put 3, 1 and 2 cards into their graveyards ({counts})")
    check(len(lines) == 3, f"one log line for each of them ({len(lines)})")
    check(any(b.opp(0)["name"] + " put 3 cards" in l and "Opt, Shock, Forest" in l for l in lines), "the first names Opt, Shock and Forest, in the order they came")
    check(all(l.startswith("ZONE_CHANGE: Mind Grind: ") for l in lines), "each says it was Mind Grind")
    start = len(b.log)
    click(b, hand(b, "Mind Sculpt")); b.send({"t": "player", "id": b.opp(1)["id"]}); b.settle(0.5); pay(b); pass_until_empty(b)
    after = [l for l in b.log[start:] if " milled " in l or "from library into graveyard" in l]
    for l in after: print("   ", l)
    check(len(b.opp(1)["graveyard"]) == 8 and len(after) == 1 and " milled " in after[0], "Mind Sculpt's seven cards are said once, by Forge's own \"milled\" line")


def search_ability(m):
    """Maze's End has two abilities: take the one that searches; then take the Gate offered."""
    if m["kind"] == "choose":
        items = [str(i) for i in m.get("items", [])]
        hit = [i for i, t in enumerate(items) if "Search" in t or "Guildgate" in t]
        if hit: return hit[:1]
    return NotImplemented


def t_mazes_end_mine(b):
    print("== Maze's End: my tenth Gate wins the game")
    board(b, "Maze's End;" + ";".join(GATES[:9]) + ";Forest;Forest;Forest", "", extra=["p0library=Simic Guildgate;" + LIB])
    b.ask_handler = search_ability
    click(b, mine(b, "Maze's End"))
    print("   prompt:", msg(b)[:120])
    pay(b, auto=True)
    game_over(b, 30)
    b.ask_handler = None
    gates = [c["name"] for c in b.me()["battlefield"] if "Gate" in c["type"]]
    check(len(set(gates)) == 10, f"ten Gates with different names ({len(set(gates))})")
    everyone_lost_to(b, b.me(), "Maze's End")
    fresh_game(b)


def t_mazes_end_theirs(b):
    print("== Maze's End: an AI with nine Gates and the mana fetches the tenth and wins")
    board(b, "Forest;Grizzly Bears", "", "Maze's End;" + ";".join(GATES[:9]) + ";Forest;Forest;Forest", extra=["p1library=Simic Guildgate;" + LIB])
    game_over(b, 90)
    s = b.state
    print("   ended on turn", s["turn"], s["phase"], "| active:", next(p["name"] for p in s["players"] if p["id"] == s["activePlayer"]))
    me = b.me()
    check(me["lost"] and me.get("lossReason") == "opponentWon" and me.get("lossSource") == "Maze's End", f"I lost because Maze's End won ({fate(me)}, {me.get('lossSource')})")
    check(all(p.get("lossSourceController") == b.opp(0)["id"] for p in b.state["players"] if p["lost"]), "and every loser is told whose Maze's End it was")
    everyone_lost_to(b, b.opp(0), "Maze's End")
    fresh_game(b)


def t_door_mine(b):
    print("== Door to Nothingness: I make opponent 2 lose; the game goes on")
    board(b, "Door to Nothingness;" + TEN_COLORS)
    p2 = b.opp(1)
    click(b, mine(b, "Door to Nothingness"))
    print("   prompt:", msg(b)[:120])
    b.send({"t": "player", "id": p2["id"]}); b.settle(0.5)
    pay(b, auto=True)
    check(msg(b).startswith("Sacrifice Door to Nothingness?"), f"the sacrifice is asked for last ({msg(b)[:40]})")
    b.send({"t": "ok"}); b.settle(0.5); pass_until_empty(b)
    p2 = b.opp(1)
    print("   opponent 2:", fate(p2), p2.get("lossSource"), "| life", p2["life"])
    check(p2["lost"] and p2.get("lossReason") == "effect" and p2.get("lossSource") == "Door to Nothingness" and p2["life"] == 40,
          "out to the card's effect at 40 life, with the card named")
    check(p2.get("lossSourceController") == b.me()["id"], f"and whose it was: mine ({p2.get('lossSourceController')})")
    check(not b.state["gameOver"] and not any(p["lost"] for p in b.state["players"] if p["id"] != p2["id"]), "everyone else is still in")
    check(not any(c["name"] == "Door to Nothingness" for c in b.me()["battlefield"]), "the Door was sacrificed")
    fresh_game(b)


def t_door_theirs(b):
    print("== Door to Nothingness: an AI with the ten mana uses it on me, the player it rates strongest")
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=60", "p1life=40", "p2life=20", "p3life=20", "p0battlefield=Forest;Colossal Dreadmaw;Colossal Dreadmaw", "p0hand=",
             "p1battlefield=Door to Nothingness;" + TEN_COLORS, "p1hand=", "p2battlefield=", "p2hand=",
             "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    s = b.wait(lambda s: any(p["lost"] for p in s["players"]) or s["turn"] >= 14, "someone to be out", 90, idle_ok=True)
    me = b.me()
    print("   me:", fate(me), me.get("lossSource"), "| life", me["life"], "| turn", s["turn"], "| others:", [fate(p) for p in s["players"] if p["id"] != s["me"]])
    check(me.get("lossReason") == "effect" and me.get("lossSource") == "Door to Nothingness" and me["life"] == 60,
          "I am out to the card's effect at 60 life, and the card is named")
    check(me.get("lossSourceController") == b.opp(0)["id"], f"and whose it was: {b.opp(0)['name']}'s ({me.get('lossSourceController')})")
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"] if p["id"] != s["me"]), "the other three are still playing")
    fresh_game(b)


TESTS = {f.__name__[2:]: f for f in [t_infect, t_reveal_until_log, t_proliferate_tenth, t_empty_library_opponent, t_empty_library_me,
                                     t_mazes_end_mine, t_mazes_end_theirs, t_door_mine, t_door_theirs]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(1200, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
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
