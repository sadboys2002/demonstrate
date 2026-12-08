#!/usr/bin/env python3
"""Scripted check of lifegain decks through the bridge, on fixed boards: six creatures entering beside three Soul
Wardens and an Ajani's Pridemate (no question about the order of eighteen identical triggers, the whole stack resolved
with one command, a log that stays short), two different "whenever you gain life" triggers (asked once, remembered
after that), lifelink combat damage before the triggers it causes, Sanguine Bond, and the Felidar Sovereign and Test of
Endurance wins at my upkeep. usage: lifegain_test.py [name ...]   (no names = all)"""
import os, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import LIB, board, hand, mine, msg, click, pay, resolve, fresh_game, attack
from altwin_test import everyone_lost_to, game_over

ORDER = "simultaneous abilities"


def record(b, pick=None):
    seen = []
    def on_ask(m):
        seen.append(m)
        return pick(m) if pick else NotImplemented
    b.ask_handler = on_ask
    return seen


def counters(c): return (c.get("counters") or {}).get("+1/+1", 0)


def resolve_all(b, timeout=40):
    """The app's "Resolve all": one command, then no input until the stack is empty and I hold priority."""
    start_at = time.time()
    b.send({"t": "resolveStack"})
    b.wait(lambda s: not s["stack"] and s["prompt"]["okEnabled"], "the stack to empty by itself", timeout)
    return time.time() - start_at


def t_many_triggers(b):
    print("== six Warriors enter beside three Soul Wardens and an Ajani's Pridemate: 18 + 18 triggers")
    board(b, ";".join(["Plains"] * 7 + ["Soul Warden"] * 3 + ["Ajani's Pridemate"]), "Secure the Wastes")
    def pick(m):
        if m["kind"] == "choose" and "Choose X" in (m.get("title") or ""):
            return [[i["label"] for i in m["items"]].index("6")]
        return NotImplemented
    seen = record(b, pick)
    log_from = len(b.log)
    click(b, hand(b, "Secure the Wastes"), 1.0); pay(b)
    b.send({"t": "ok"})   # pass priority once: the spell resolves, the triggers go on the stack
    s = b.wait(lambda s: len(s["stack"]) >= 18 and s["prompt"]["okEnabled"], "18 triggers on the stack", 20)
    orders = [a for a in seen if a["kind"] == "order"]
    check(len(s["stack"]) == 18, f"18 Soul Warden triggers are on the stack ({len(s['stack'])})")
    check(not orders, f"I was not asked to order them ({len(orders)} order questions)")
    secs = resolve_all(b)
    b.settle(0.5); b.ask_handler = None
    me = b.me(); s = b.state
    check(me["life"] == 58, f"18 life gained ({me['life']})")
    check(counters(mine(b, "Ajani's Pridemate")) == 18, f"Ajani's Pridemate has 18 counters ({counters(mine(b, "Ajani's Pridemate"))})")
    check(s["phase"] == "MAIN1" and s["activePlayer"] == s["me"], f"I am still in my main phase with priority ({s['phase']})")
    lines = b.log[log_from:]
    print(f"   36 triggers resolved in {secs:.1f} s with one command; the log got {len(lines)} lines:")
    for l in lines: print("      ", l)
    check(len(lines) <= 24, f"the log stays short ({len(lines)} lines for 36 triggers)")
    check(any("15 more times" in l for l in lines), "the lines left out are counted")
    check(any(l.endswith("43 > 58") or l.endswith("> 58") for l in lines if "Life: " in l), "the last life line ends at 58")


def t_order_remembered(b):
    print("== two different lifegain triggers (Karlov, Ajani's Pridemate): asked once, with 'remember', then not again")
    board(b, "Plains;Plains;Karlov of the Ghost Council;Ajani's Pridemate", "Chaplain's Blessing;Chaplain's Blessing")
    def pick(m):
        if m["kind"] == "order":
            return {"order": list(reversed(range(len(m["items"])))), "remember": True}
        return NotImplemented
    seen = record(b, pick)
    for n in (1, 2):
        click(b, hand(b, "Chaplain's Blessing")); pay(b)
        b.send({"t": "ok"})
        b.wait(lambda s: len(s["stack"]) == 2 and s["prompt"]["okEnabled"], "both triggers on the stack", 20)
        if n == 1:
            top = b.state["stack"][0]
            print("   stack, top first:", [x.get("sourceName") for x in b.state["stack"]])
        else:
            check([x.get("sourceName") for x in b.state["stack"]][0] == top.get("sourceName"), "the second time they are in the order I chose")
        resolve_all(b); b.settle(0.4)
    b.ask_handler = None
    orders = [a for a in seen if a["kind"] == "order"]
    check(len(orders) == 1, f"one order question for two casts ({len(orders)})")
    if orders:
        o = orders[0]
        check(o.get("canRemember") is True and len(o["items"]) == 2, f"it has two rows and offers to remember ({[i['label'][:50] for i in o['items']]})")
    check(b.me()["life"] == 50 and counters(mine(b, "Karlov of the Ghost Council")) == 4 and counters(mine(b, "Ajani's Pridemate")) == 2,
          f"10 life, four counters on Karlov, two on the Pridemate ({b.me()['life']}, {counters(mine(b, 'Karlov of the Ghost Council'))}, {counters(mine(b, "Ajani's Pridemate"))})")


def t_may_always_yes(b):
    print("== six creatures enter beside Suture Priest ('you may gain 1 life'): one 'Always yes', no more questions")
    board(b, ";".join(["Plains"] * 5 + ["Suture Priest"]), "Conqueror's Pledge")
    seen = record(b)
    click(b, hand(b, "Conqueror's Pledge"), 1.0); pay(b)
    b.send({"t": "ok"})
    b.wait(lambda s: len(s["stack"]) == 6 and s["prompt"]["okEnabled"], "six triggers on the stack", 20)
    check(not [a for a in seen if a["kind"] == "order"], "no order question for six identical triggers")
    b.send({"t": "resolveStack"})
    s = b.wait(lambda s: s["prompt"].get("optionalTrigger"), "the first 'may' question", 20)
    print("   prompt:", msg(b)[:90], "|", s["prompt"]["okLabel"], "/", s["prompt"]["cancelLabel"])
    check(s["prompt"]["okEnabled"] and len(s["stack"]) == 6 and b.me()["life"] == 40, "the question stops the resolving, nothing has been gained yet")
    b.send({"t": "alwaysYes"})
    s = b.wait(lambda s: not s["stack"] and s["prompt"]["okEnabled"] and s["prompt"]["message"].startswith("Priority"), "the stack to empty with no further input", 30)
    b.settle(0.4); b.ask_handler = None
    check(b.me()["life"] == 46, f"all six were used: 6 life ({b.me()['life']})")
    check(b.state["prompt"].get("autoAnswers") == 1, f"the state says one answer is being given for me ({b.state['prompt'].get('autoAnswers')})")
    b.send({"t": "askAgain"}); b.settle(0.5)
    check(not b.state["prompt"].get("autoAnswers"), "'ask again' forgets it")


def t_always_yes_loop(b):
    print("== A9: two Enduring Scalelords set each other off; 'Always yes' asks again after ten repeats")
    board(b, ";".join(["Forest"] * 4 + ["Enduring Scalelord"] * 2 + ["Good-Fortune Unicorn"]), "Grizzly Bears;Grizzly Bears")
    scalelords = lambda: sorted(counters(c) for c in b.me()["battlefield"] if c["name"] == "Enduring Scalelord")
    def until_asked_again():
        """Resolve everything, 'Always yes' to each first question; returns the state when the bridge asks by itself."""
        said = 0
        end = time.time() + 60
        while time.time() < end:
            s = b.wait(lambda s: s["prompt"].get("optionalTrigger") or s["prompt"].get("repeats") or (not s["stack"] and s["prompt"]["okEnabled"]),
                       "a question or an empty stack", 30)
            if s["prompt"].get("repeats"): return s, said
            if not s["stack"]: raise SystemExit("FAIL: the stack emptied without the question coming back")
            b.send({"t": "alwaysYes"}); said += 1; b.settle(0.3)
        raise SystemExit("FAIL: 'Always yes' was still answering after 60 s")
    for n in (1, 2):
        before = scalelords()
        click(b, hand(b, "Grizzly Bears"), 0.6); pay(b)
        b.send({"t": "ok"})   # the Bears resolve, the Unicorn's trigger goes on the stack
        b.wait(lambda s: s["stack"] and s["prompt"]["okEnabled"], "the Unicorn's trigger", 20)
        b.send({"t": "resolveStack"})
        s, said = until_asked_again()
        p = s["prompt"]; got = scalelords()
        print(f"   Bears {n}: 'Always yes' said {said} time(s); asked again with counters at {got}: {msg(b)[-70:]} | {p['okLabel']} / {p['cancelLabel']}")
        check((said >= 1) == (n == 1), "the first time I am asked and say 'Always yes'" if n == 1 else "the second time 'Always yes' still holds: no question until the loop")
        check(p.get("repeats") == 10 and "This has repeated 10 times" in p["message"], f"the question is back after ten repeats and says why ({p.get('repeats')})")
        check(not p.get("optionalTrigger") and p["okEnabled"] and p["cancelEnabled"], "it offers Yes and No, not 'Always yes'")
        check(sum(got) - sum(before) <= 12, f"the Scalelords got ten counters, not thousands ({before} > {got})")
        check(p.get("autoAnswers", 0) >= 1, "the state still says answers are being given for me")
        # under the loop is the other Scalelord's first trigger, a second way in: it asks too instead of starting over
        nos = 0
        while b.state["stack"] and nos < 5:
            check(b.state["prompt"].get("repeats") == 10, "the question says why") if nos else None
            b.send({"t": "cancel"}); nos += 1
            b.wait(lambda s: s["prompt"]["okEnabled"] and (not s["stack"] or s["prompt"].get("repeats") or s["prompt"].get("optionalTrigger")), "the next question or an empty stack", 30)
            b.settle(0.4)
        check(not b.state["stack"] and nos == 2 and sum(scalelords()) == sum(got), f"two Nos end it, one for each Scalelord's trigger still on the stack: no more counters ({nos}, {scalelords()})")
    b.send({"t": "askAgain"}); b.settle(0.5)
    check(not b.state["prompt"].get("autoAnswers"), "'ask again' forgets it")


def t_lifelink_combat(b):
    print("== lifelink combat damage, then the 'whenever you gain life' triggers (Ajani's Pridemate, Sanguine Bond)")
    board(b, "Plains;Vampire Nighthawk;Ajani's Pridemate;Sanguine Bond", "")
    target = b.opp(0)
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2", "COMBAT_DAMAGE"], "theirs": []})
    seen = record(b)
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    b.send({"t": "player", "id": target["id"]}); b.settle(0.4)
    click(b, mine(b, "Vampire Nighthawk"), 0.4)
    b.send({"t": "ok"})
    def bond_target(s):   # Sanguine Bond wants a target as it goes on the stack: the first opponent
        if target["id"] in s["prompt"]["selectablePlayers"]: b.send({"t": "player", "id": target["id"]}); time.sleep(0.3)
        return s["phase"] == "COMBAT_DAMAGE" and len(s["stack"]) == 2 and s["prompt"]["okEnabled"]
    s = b.wait(bond_target, "priority after combat damage with both triggers on the stack", 30)
    b.settle(0.4)
    me, opp = b.me(), b.opp(0)
    print("   after damage: me", me["life"], "| opponent", opp["life"], "| stack:", [x.get("sourceName") for x in b.state["stack"]])
    check(opp["life"] == 38 and me["life"] == 42, "damage and the lifelink gain happen together, before any trigger")
    check(counters(mine(b, "Ajani's Pridemate")) == 0, "the Pridemate has no counter while its trigger is on the stack")
    check(sorted(x.get("sourceName") for x in b.state["stack"]) == ["Ajani's Pridemate", "Sanguine Bond"], "both triggers are on the stack")
    resolve_all(b); b.settle(0.4)
    b.ask_handler = None
    b.send({"t": "stops", "mine": ["MAIN1", "MAIN2"], "theirs": []})
    check(counters(mine(b, "Ajani's Pridemate")) == 1, "then the Pridemate gets its counter")
    check(b.opp(0)["life"] == 36 and b.me()["life"] == 42, f"and Sanguine Bond takes 2 more from the opponent, once ({b.opp(0)['life']}, me {b.me()['life']})")
    print("   order questions:", [(a.get("title"), [i["label"][:40] for i in a["items"]]) for a in seen if a["kind"] == "order"])


def upkeep(b, p0bf, life, extra=()):
    """The last opponent's turn is ending; my upkeep is next."""
    lines = ["turn=8", "activeplayer=p3", "activephase=MAIN2", "removesummoningsickness=true",
             f"p0life={life}", "p1life=40", "p2life=40", "p3life=40", f"p0battlefield={p0bf}", "p0hand=",
             "p1battlefield=", "p1hand=", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)] + list(extra)
    b.send({"t": "setup", "lines": lines, "ai": "rules"})


def t_felidar_39(b):
    print("== Felidar Sovereign at 39 life does not win")
    upkeep(b, "Plains;Felidar Sovereign", 39)
    s = b.wait(lambda s: s["gameOver"] or (s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"]), "my main phase", 40, idle_ok=True)
    check(not s["gameOver"] and not any(p["lost"] for p in s["players"]), "nobody has won or lost after my upkeep")


def t_felidar(b):
    print("== Felidar Sovereign at 40 life wins at my upkeep")
    upkeep(b, "Plains;Felidar Sovereign", 40)
    game_over(b, 40)
    s = b.state
    check(s["activePlayer"] == s["me"] and s["phase"] == "UPKEEP", f"it ended in my upkeep ({s['phase']})")
    everyone_lost_to(b, b.me(), "Felidar Sovereign")
    fresh_game(b)


def t_test_of_endurance(b):
    print("== Test of Endurance at 50 life wins at my upkeep (and 1000 life is sent as it is)")
    upkeep(b, "Plains;Test of Endurance", 1000)
    game_over(b, 40)
    check(b.me()["life"] == 1000, f"life 1000 ({b.me()['life']})")
    everyone_lost_to(b, b.me(), "Test of Endurance")
    fresh_game(b)


def ai_turn(b, p1bf, p1hand, p1life, mylife=40, p0bf="Forest"):
    """Opponent 1 (an AI on Forge's fixed rules) gets this board and plays one turn of its own; I only pass."""
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my main phase", 120, idle_ok=True)
    lines = ["turn=6", "activeplayer=p1", "activephase=UPKEEP", "removesummoningsickness=true",
             f"p0life={mylife}", f"p1life={p1life}", "p2life=40", "p3life=40", f"p0battlefield={p0bf}", "p0hand=",
             f"p1battlefield={p1bf}", f"p1hand={p1hand}", "p2battlefield=", "p2hand=", "p3battlefield=", "p3hand="] + [f"p{i}library={LIB}" for i in range(4)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    b.wait(lambda s: s["activePlayer"] == b.opp(0)["id"] and b.opp(0)["life"] == p1life, "the new board", 30, idle_ok=True)
    # the turn number, not "opponent 2 is active": an AI turn with an empty board can go by between two state messages
    b.wait(lambda s: s["gameOver"] or b.me()["lost"] or s["turn"] > 6, "opponent 1's turn to end", 90, idle_ok=True)
    return b.opp(0)


def has(player, name): return any(c["name"] == name for c in player["battlefield"])


def t_ai_win_cards(b):
    print("== the AI holds a 'win at N life' card until the life is there (patches/forge-ai-lifegain.patch)")
    lands = ";".join(["Plains"] * 7)
    o = ai_turn(b, lands, "Felidar Sovereign", 39)
    check(not has(o, "Felidar Sovereign") and o["handCount"] >= 1, "Felidar Sovereign at 39 life stays in hand")
    o = ai_turn(b, lands, "Felidar Sovereign", 25)
    check(has(o, "Felidar Sovereign"), "at 25 life it is cast for its body")
    o = ai_turn(b, lands, "Test of Endurance", 49)
    check(not has(o, "Test of Endurance"), "Test of Endurance at 49 life stays in hand")
    o = ai_turn(b, lands, "Felidar Sovereign", 40)
    check(has(o, "Felidar Sovereign"), "Felidar Sovereign at 40 life is cast")
    fresh_game(b)   # it wins at the next upkeep


def t_ai_karlov(b):
    print("== the AI keeps Karlov's counters while they are lethal, and spends them otherwise")
    karlov = "Plains;Swamp;Plains;Swamp;Karlov of the Ghost Council|Counters:P1P1=20"
    o = ai_turn(b, karlov, "", 40, p0bf="Forest;Serra Angel")
    k = next(c for c in o["battlefield"] if c["name"] == "Karlov of the Ghost Council")
    print("   nobody in reach of a 22/22: counters", counters(k), "| my Serra Angel:", has(b.me(), "Serra Angel"))
    check(counters(k) < 20, "with nobody at 22 life or less, the exile is used as before")
    o = ai_turn(b, karlov, "", 40, mylife=20, p0bf="Forest;Serra Angel")
    me = b.me()
    kept = [counters(c) for c in o["battlefield"] if c["name"] == "Karlov of the Ghost Council"]
    print("   me at 20 life: Karlov's counters", kept, "| my life", me["life"], "| my Serra Angel:", has(me, "Serra Angel"))
    # whether it then attacks into the Angel is the attack code's business; the counters must still be there for it
    check(kept == [20] or me["life"] <= 0, "with me at 20 life the counters are kept: the same exile is not used")
    if me["lost"] or b.state["gameOver"]:
        fresh_game(b)


TESTS = {f.__name__[2:]: f for f in [t_many_triggers, t_order_remembered, t_may_always_yes, t_always_yes_loop, t_lifelink_combat, t_felidar_39, t_felidar,
                                     t_test_of_endurance, t_ai_win_cards, t_ai_karlov]}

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
