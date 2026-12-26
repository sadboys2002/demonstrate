#!/usr/bin/env python3
"""Scripted check of "you can't lose" and "you can't win" cards through the bridge, on fixed boards: a player at 0 or
less life kept in by Platinum Angel (me and an opponent), with the card named in the state; the loss, with its real
reason, the moment the protection leaves; 21 commander damage and ten poison counters against Platinum Angel; an
alternate win stopped by it (an opponent's and mine); Phyrexian Unlife turning damage into poison; Angel's Grace
running out at end of turn; Worship; Exquisite Archangel; Lich's Mastery leaving; Abyssal Persecutor keeping three
opponents at 0 in and me from winning; and a board where nobody can win or lose.
usage: cantlose_test.py [name ...]   (no names = all)"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import (LIB, board, hand, mine, theirs, msg, click, pay, resolve, pass_until_empty, fresh_game, fate,
                       attack, cmd_damage, commander_ids)
from altwin_test import TREASURE, everyone_lost_to, game_over


def shields(p, kind=None):
    """The cards keeping `p` in the game (or, kind "cantWin", from winning), as the bridge names them."""
    return [x["source"] for x in p.get("shields", []) if kind is None or x["kind"] == kind]


def my_main(b):
    """Wait for my own main phase before replacing the board: a setup in the middle of an AI's turn races with it."""
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my main phase", 120, idle_ok=True)
    b.settle(0.4)


def show(b, *players):
    print(f"   turn {b.state['turn']} {b.state['phase']}, active {next(p['name'] for p in b.state['players'] if p['id'] == b.state['activePlayer'])}")
    for p in players or b.state["players"]:
        print(f"   {p['name']}: life {p['life']}, {fate(p)} {p.get('lossSource') or ''}| counters {p['counters']} | shields {p.get('shields')}")


def kill(b, spell, card):
    """Cast a removal spell from my hand on `card` and let it resolve."""
    click(b, hand(b, spell)); click(b, card); pay(b)
    b.wait(lambda s: s["gameOver"] or (not s["stack"] and s["prompt"]["okEnabled"]) or next(p for p in s["players"] if p["id"] == s["me"])["lost"],
           "the removal to resolve", 20, idle_ok=True)
    return b.settle(0.6)


def t_me_at_zero(b):
    print("== me at -5 life behind my own Platinum Angel; then the Angel dies")
    board(b, "Platinum Angel;Swamp;Swamp;Swamp", "Murder", "Grizzly Bears", life=-5)
    me = b.me(); show(b, me)
    check(me["life"] == -5 and not me["lost"] and "lossReason" not in me, "I am at -5 life and still in the game")
    check(shields(me, "cantLose") == ["Platinum Angel"], f"the state names Platinum Angel as what keeps me in ({me.get('shields')})")
    check(b.state["prompt"]["okEnabled"], "I hold priority")
    check(not any(shields(p, "cantLose") for p in b.state["players"] if p["id"] != me["id"]), "nobody else is marked as protected")
    check(all(shields(p, "cantWin") == ["Platinum Angel"] for p in b.state["players"] if p["id"] != me["id"]), "each opponent is marked as unable to win because of it")
    kill(b, "Murder", mine(b, "Platinum Angel"))
    me = b.me(); show(b, me)
    check(me["lost"] and me.get("lossReason") == "life", f"the Angel is gone: I am out at once, for life ({fate(me)})")
    check(not shields(me), "and nothing is named as protecting me any more")
    check(not b.state["gameOver"] and not b.state["prompt"]["okEnabled"], "the others play on and I am not prompted")
    fresh_game(b)


def t_opponent_at_zero(b):
    print("== an opponent at -3 behind Platinum Angel, with ten poison counters; then I exile the Angel")
    board(b, "Plains;Grizzly Bears", "Path to Exile", "Platinum Angel", extra=["p1life=-3", "p1counters=POISON=10"])
    p1 = b.opp(0); show(b, p1)
    check(p1["life"] == -3 and not p1["lost"], "opponent 1 is at -3 life with ten poison counters and still in")
    check(shields(p1, "cantLose") == ["Platinum Angel"], f"their state names Platinum Angel ({p1.get('shields')})")
    kill(b, "Path to Exile", theirs(b, 0, "Platinum Angel"))
    p1 = b.opp(0); show(b, p1)
    check(p1["lost"] and p1.get("lossReason") == "life", f"opponent 1 is out as the Angel leaves, for life ({fate(p1)})")
    check(not b.state["gameOver"], "the game goes on")
    fresh_game(b)


def t_commander_and_poison(b):
    print("== 21 commander damage and a tenth poison counter against a Platinum Angel player")
    board(b, "Isamaru, Hound of Konda|IsCommander|Counters:P1P1=19;Glistener Elf;Swamp;Swamp;Swamp", "Murder", "Platinum Angel|Tapped",
          extra=["p1counters=POISON=9"])
    dog = mine(b, "Isamaru, Hound of Konda")
    attack(b, [dog, mine(b, "Glistener Elf")])
    p1 = b.opp(0); show(b, p1)
    check(cmd_damage(p1) == {dog["id"]: 21} and p1["counters"].get("Poison") == 10, f"21 commander damage and ten poison counters landed ({p1['commanderDamage']}, {p1['counters']})")
    check(not p1["lost"] and "lossReason" not in p1 and p1["life"] == 19, f"opponent 1 is still in, at {p1['life']} life")
    check(shields(p1, "cantLose") == ["Platinum Angel"], "Platinum Angel is named")
    kill(b, "Murder", theirs(b, 0, "Platinum Angel"))
    p1 = b.opp(0); show(b, p1)
    check(p1["lost"] and p1.get("lossReason") in ("poison", "commanderDamage"), f"with the Angel dead they are out, for poison or commander damage ({fate(p1)})")
    fresh_game(b)


def t_altwin_stopped(b):
    print("== an opponent's Revel in Riches with ten Treasures does not win while I have Platinum Angel")
    board(b, "Platinum Angel;Forest", "", "Revel in Riches;" + ";".join([TREASURE] * 10))
    check(shields(b.opp(0), "cantWin") == ["Platinum Angel"], f"opponent 1's state says they can't win, and why ({b.opp(0).get('shields')})")
    turn = b.state["turn"]
    # the turn number, not "opponent 2 is active": an AI turn with an empty board can go by between two state messages
    s = b.wait(lambda s: s["gameOver"] or s["turn"] > turn + 1, "the turn after opponent 1's", 60, idle_ok=True)
    check(not s["gameOver"] and not any(p["lost"] or p.get("won") for p in s["players"]), "their upkeep passed: nobody won, nobody is out")
    log = [e["text"] for e in s["log"] if "Revel" in e["text"]]
    print("   log:", log[-2:])


def t_my_altwin_stopped(b):
    print("== my own Thassa's Oracle does not win while an opponent has Platinum Angel; it does once the Angel is gone")
    board(b, "Island;Island;Island;Island;Swamp;Swamp;Swamp", "Thassa's Oracle;Murder", "Platinum Angel", extra=["p0library=Forest"])
    check(shields(b.me(), "cantWin") == ["Platinum Angel"], f"my own state says I can't win, and why ({b.me().get('shields')})")
    click(b, hand(b, "Thassa's Oracle")); pay(b); resolve(b)
    check(not b.state["gameOver"] and not b.me().get("won"), "the Oracle's trigger resolved and I did not win")
    check(not any(p["lost"] for p in b.state["players"]), "nobody is out")
    fresh_game(b)


def t_unlife(b):
    print("== Phyrexian Unlife: at 0 or less I stay in, and damage comes as poison")
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=2", "p1life=40", "p2life=40", "p3life=40", "p0battlefield=Phyrexian Unlife;Forest", "p0hand=",
             "p1battlefield=Hill Giant;Hill Giant", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    my_main(b)
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["life"] == 2, "the board", 20)
    check(shields(b.me(), "zeroLife") == ["Phyrexian Unlife"], f"Unlife is named as covering 0 life only ({b.me().get('shields')})")
    def me_now(s): return next(p for p in s["players"] if p["id"] == s["me"])
    b.wait(lambda s: me_now(s)["life"] <= 0 or me_now(s)["lost"], "opponent 1's first attack", 60, idle_ok=True)
    b.settle(0.6); me = b.me(); show(b, me)
    check(not me["lost"] and me["life"] == -4 and not me["counters"], f"two Hill Giants took me from 2 to {me['life']}, as ordinary damage, and I am still in")
    b.wait(lambda s: me_now(s)["counters"] or me_now(s)["lost"], "opponent 1's second attack", 120, idle_ok=True)
    b.settle(0.6); me = b.me(); show(b, me)
    check(me["counters"].get("Poison") == 6 and me["life"] == -4 and not me["lost"], f"at 0 or less the next attack gave six poison counters instead ({me['counters']}, life {me['life']})")
    b.wait(lambda s: me_now(s)["lost"], "opponent 1's third attack", 120, idle_ok=True)
    b.settle(0.6); me = b.me(); show(b, me)
    check(me.get("lossReason") == "poison" and me["counters"].get("Poison") == 12, f"twelve poison counters: out, for poison, Unlife or not ({fate(me)}, {me['counters']})")
    fresh_game(b)


def t_angels_grace(b):
    print("== Angel's Grace: below 0 for the rest of the turn, then out when it wears off")
    board(b, "Plains;Swamp;Swamp;Swamp;Swamp;Swamp", "Angel's Grace;Sign in Blood", life=1)
    click(b, hand(b, "Angel's Grace")); pay(b); resolve(b)
    check(shields(b.me(), "cantLose") == ["Angel's Grace"], f"Angel's Grace is named while it lasts ({b.me().get('shields')})")
    click(b, hand(b, "Sign in Blood")); b.send({"t": "player", "id": b.state["me"]}); b.settle(0.4); pay(b); resolve(b)
    me = b.me(); show(b, me)
    check(me["life"] == -1 and not me["lost"], f"Sign in Blood took me to {me['life']} and I am still in")
    turn = b.state["turn"]
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2", "END_OF_TURN"], "theirs": []})
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["phase"] == "END_OF_TURN" and s["prompt"]["okEnabled"] or next(p for p in s["players"] if p["id"] == s["me"])["lost"], "my end step", 30, idle_ok=True)
    me = b.me(); show(b, me)
    check(not me["lost"] and s["turn"] == turn, "I am still in at my own end step")
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2"], "theirs": []})
    b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"] or s["turn"] > turn + 1, "the turn to end", 60, idle_ok=True)
    s = b.settle(0.6); me = b.me(); show(b, me)
    check(me["lost"] and me.get("lossReason") == "life" and not shields(me), f"when the turn ended I was out, for life ({fate(me)})")
    fresh_game(b)


def t_worship(b):
    print("== Worship: damage stops at 1 life while I control a creature")
    lines = ["turn=9", "activeplayer=p1", "activephase=MAIN1", "removesummoningsickness=true",
             "p0life=5", "p1life=40", "p2life=40", "p3life=40", "p0battlefield=Worship;Darksteel Myr|Tapped;Forest", "p0hand=",
             "p1battlefield=Craw Wurm;Craw Wurm", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    my_main(b)
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["life"] == 5, "the board", 20)
    b.settle(0.6)
    check(shields(b.me(), "lifeFloor") == ["Worship"], f"Worship is named as holding my life at 1 ({b.me().get('shields')})")
    # the turn number, not "opponent 2 is active": an AI turn with an empty board can go by between two state messages
    b.wait(lambda s: s["turn"] > 9 or next(p for p in s["players"] if p["id"] == s["me"])["lost"], "opponent 1's turn to pass", 60, idle_ok=True)
    me = b.me(); show(b, me)
    check(not me["lost"] and me["life"] in (1, 5), f"after their combat I am at {me['life']} (1 if they attacked) and in the game")


def t_archangel(b):
    print("== Exquisite Archangel: the loss is replaced once, life goes back to 40")
    board(b, "Exquisite Archangel;Swamp;Swamp;Swamp;Swamp", "Sign in Blood", life=1)
    check(shields(b.me(), "rescue") == ["Exquisite Archangel"], f"the Archangel is named as a one-time rescue ({b.me().get('shields')})")
    click(b, hand(b, "Sign in Blood")); b.send({"t": "player", "id": b.state["me"]}); b.settle(0.4); pay(b); resolve(b)
    me = b.me(); show(b, me)
    check(not me["lost"] and me["life"] == 40, f"I am back at 40 life ({me['life']})")
    check(any(c["name"] == "Exquisite Archangel" for c in me["exile"]) and not shields(me), "the Archangel is exiled and no longer named")


def t_lichs_mastery(b):
    print("== Lich's Mastery: in at -4; when it leaves I lose to the card, not to life")
    board(b, "Lich's Mastery;Plains;Plains;Plains;Forest;Forest", "Disenchant;Cleansing Nova", life=-4)
    me = b.me(); show(b, me)
    check(not me["lost"] and shields(me, "cantLose") == ["Lich's Mastery"], f"I am in at -4 and Lich's Mastery is named ({me.get('shields')})")
    check(mine(b, "Lich's Mastery")["id"] not in [x for x in b.state["prompt"]["selectableCards"]], "(hexproof: nothing of mine can target it)")
    b.ask_handler = lambda m: ([i for i, it in enumerate(m["items"]) if "artifacts and enchantments" in it["label"].lower()][:1] or NotImplemented) if m["kind"] == "choose" else NotImplemented
    click(b, hand(b, "Cleansing Nova")); b.settle(0.6); pay(b)
    b.wait(lambda s: next(p for p in s["players"] if p["id"] == s["me"])["lost"] or (not s["stack"] and s["prompt"]["okEnabled"]), "Cleansing Nova", 20, idle_ok=True)
    b.settle(0.6); b.ask_handler = None
    me = b.me(); show(b, me)
    check(me["lost"], "Cleansing Nova destroyed it and I am out")
    print("   reason sent:", me.get("lossReason"), me.get("lossSource"))
    check(me.get("lossReason") in ("life", "effect"), "the reason is life (the state check comes first) or the card's own trigger")
    fresh_game(b)


def t_persecutor(b):
    print("== Abyssal Persecutor: three opponents at 0 or less stay in and I can't win; sacrificing it ends the game")
    board(b, "Abyssal Persecutor;Viscera Seer;Swamp", "", "Grizzly Bears", extra=["p1life=0", "p2life=-7", "p3life=-1"])
    s = b.state
    show(b)
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"]), "all three opponents are at 0 or less and still in; the game is not over")
    check(all(shields(p, "cantLose") == ["Abyssal Persecutor"] for p in s["players"] if p["id"] != s["me"]), "each of them is marked as kept in by Abyssal Persecutor")
    check(shields(b.me(), "cantWin") == ["Abyssal Persecutor"], f"I am marked as unable to win because of it ({b.me().get('shields')})")
    check(s["prompt"]["okEnabled"], "I still hold priority: the game has not stopped")
    click(b, mine(b, "Viscera Seer"), 0.6)
    if b.state["prompt"]["selectableCards"]:
        click(b, mine(b, "Abyssal Persecutor"), 0.6)
    game_over(b)
    show(b)
    me = b.me()
    check(me.get("won") is True and not me["lost"], "with the Persecutor sacrificed I won")
    check(all(p["lost"] and p.get("lossReason") == "life" for p in b.state["players"] if p["id"] != me["id"]), "all three opponents lost for life, at the same moment")
    fresh_game(b)


def t_persecutor_theirs(b):
    print("== an opponent's Abyssal Persecutor: I stay in at -2, the others too")
    board(b, "Forest", "", "Abyssal Persecutor", life=-2)
    me = b.me(); show(b, me)
    check(not me["lost"] and shields(me, "cantLose") == ["Abyssal Persecutor"], f"I am in at -2 and the Persecutor is named ({me.get('shields')})")
    check(shields(b.opp(0), "cantWin") == ["Abyssal Persecutor"] and not shields(b.opp(0), "cantLose"), "its controller can't win and is not protected")


def t_nobody(b):
    print("== nobody can win or lose: Platinum Angels and Transcendence at 40 life (a loop the rules call a draw)")
    board(b, "Platinum Angel;Transcendence;Forest", "", "Platinum Angel", extra=["p1life=-2", "p2battlefield=Platinum Angel", "p3battlefield=Platinum Angel",
                                                                                 "p2life=0", "p3life=0", "p0library=", "p1library="])
    s = b.state; show(b)
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"]), "everyone is in")
    t0 = time.time(); presses = 0; told = None
    while not b.state["gameOver"] and time.time() - t0 < 90:
        # Every snapshot is read: the note is missing from those between two repeats, which a slow machine shows for longer.
        # Once the bridge has said that it passes for me, it must do the rest alone.
        end = time.time() + 0.4
        while time.time() < end:
            b.pump(0.1)
            if "Passing for you" in b.state["prompt"]["message"]: told = b.state["prompt"]["message"]
        s = b.state
        if told is None and s["prompt"]["okEnabled"] and not s["gameOver"]: b.send({"t": "ok"}); presses += 1
    s = b.settle(0.6)
    print(f"   that took {time.time() - t0:.1f} s and {presses} presses of OK | told: {told}")
    show(b)
    check(s["gameOver"], "Forge ended the game: no hang")
    check(presses <= 4 and told is not None, f"I pressed OK {presses} times, then the bridge passed for me and said so")
    if s["gameOver"]:
        check(all(p.get("lossReason") == "draw" and not p.get("won") for p in s["players"]), "it ended as a draw for all four: Transcendence's trigger can never finish")
    else:
        check(not any(p["lost"] for p in s["players"]), "and still nobody is out")
    fresh_game(b)


TESTS = {f.__name__[2:]: f for f in [t_altwin_stopped, t_worship, t_archangel, t_persecutor_theirs, t_me_at_zero, t_opponent_at_zero,
                                     t_commander_and_poison, t_my_altwin_stopped, t_unlife, t_angels_grace, t_lichs_mastery,
                                     t_persecutor, t_nobody]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(1500, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Bridge()
    code = 0
    try:
        start(b)
        for n in names:
            try:
                my_main(b)
                TESTS[n](b)
            except SystemExit as ex:
                print("  FAIL", n, "aborted:", ex); check.failed += 1
                b.ask_handler = None
                try: fresh_game(b)
                except SystemExit: pass
            except Exception as ex:
                import traceback; traceback.print_exc()
                print("  FAIL", n, "crashed:", repr(ex)); check.failed += 1
                b.ask_handler = None
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code or (1 if check.failed else 0))
