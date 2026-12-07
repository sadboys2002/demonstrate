#!/usr/bin/env python3
"""Scripted check of energy ({E}) through the bridge, on fixed boards: the counts the app shows for me and for an
opponent, "you get {E}{E}" triggers, energy as an activation cost (and its refusal when there is too little), "pay any
amount of {E}", Aether Hub while paying for a spell, and Satya's "sacrifice unless you pay {E}" at the end step.
usage: energy_test.py [name ...]   (no names = all)"""
import os, sys, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check, start
from play_test import board, hand, mine, theirs, msg, click, pay, resolve

LANDS = "Island;Island;Island;Island;Mountain;Mountain;Plains;Plains"


def energy(p): return p["counters"].get("Energy", 0)
def actionable(b, card): return card["id"] in b.state["prompt"]["actionableCards"]


def t_counts_and_gain(b):
    print("== energy counts for me and an opponent; a trigger that gives {E}{E}")
    board(b, LANDS, "Thriving Turtle", "Grizzly Bears", extra=["p0counters=ENERGY=3", "p1counters=ENERGY=5,POISON=2"])
    check(energy(b.me()) == 3, f"my energy is in the state (3): {b.me()['counters']}")
    check(energy(b.opp(0)) == 5 and b.opp(0)["counters"].get("Poison") == 2, f"so are an opponent's energy and poison: {b.opp(0)['counters']}")
    check(energy(b.opp(1)) == 0 and "Energy" not in b.opp(1)["counters"], "a player without energy has no energy entry")
    click(b, hand(b, "Thriving Turtle")); pay(b)
    b.send({"t": "ok"})   # the Turtle resolves, its trigger goes on the stack
    s = b.wait(lambda s: any("you get {E}{E}" in x.get("text", "") for x in s["stack"]), "the Turtle's trigger on the stack", 10)
    b.settle(0.5)
    check(energy(b.me()) == 3, "no energy yet while the trigger is on the stack")
    b.send({"t": "ok"})
    s = b.wait(lambda s: not s["stack"], "the trigger to resolve", 10)
    check(energy(b.me()) == 5, f"the first state with an empty stack already shows 5 energy ({energy(b.me())})")


def t_pay_cost(b):
    print("== energy as an activation cost: the question, the count afterwards, refusal with too little")
    board(b, LANDS + ";Whirler Virtuoso;Dr. Madison Li;Aetherworks Marvel", "", "Grizzly Bears", extra=["p0counters=ENERGY=5"])
    click(b, mine(b, "Whirler Virtuoso"))
    print("   prompt:", msg(b))
    check("Pay {E}{E}{E}?" in msg(b) and "You have 5 {E}" in msg(b), "the question names the cost and what I have")
    check(b.state["prompt"]["okLabel"] == "Yes" and b.state["prompt"]["cancelLabel"] == "No", "it is a Yes / No question")
    b.send({"t": "cancel"}); b.settle(0.5)
    check(energy(b.me()) == 5 and not b.state["stack"], "No pays nothing and activates nothing")
    check(actionable(b, mine(b, "Whirler Virtuoso")), "Whirler Virtuoso is offered with 5 energy")
    check(not actionable(b, mine(b, "Aetherworks Marvel")), "Aetherworks Marvel ({T}, pay six {E}) is not")
    click(b, mine(b, "Whirler Virtuoso")); b.send({"t": "ok"}); b.settle(0.8); resolve(b)
    check(energy(b.me()) == 2, f"Yes spends three ({energy(b.me())} left)")
    check(any(c["token"] for c in b.me()["battlefield"]), f"and makes a Thopter ({[c['name'] for c in b.me()['battlefield'] if c['token']]})")
    check(not actionable(b, mine(b, "Whirler Virtuoso")), "with 2 energy the Virtuoso is no longer offered")
    click(b, mine(b, "Whirler Virtuoso"))
    check(energy(b.me()) == 2 and not b.state["stack"] and "Pay" not in msg(b), "clicking it anyway does nothing")
    seen = []
    def on_ask(m): seen.append(m); return []
    b.ask_handler = on_ask
    click(b, mine(b, "Dr. Madison Li")); b.settle(0.5)
    b.ask_handler = None
    items = seen[-1]["items"] if seen else []
    for i in items: print("   ", "x" if not i["enabled"] else " ", i["label"][:70])
    check([i["enabled"] for i in items] == [True, False, False], "of Dr. Madison Li's abilities only the one that costs {E} can be chosen with 2 energy")
    check(energy(b.me()) == 2, "choosing nothing spends nothing")


def t_any_amount(b):
    print("== Harnessed Lightning: get {E}{E}{E}, then pay any amount, never more than I have")
    board(b, LANDS, "Harnessed Lightning", "Hill Giant", extra=["p0counters=ENERGY=1"])
    click(b, hand(b, "Harnessed Lightning")); click(b, theirs(b, 0, "Hill Giant")); pay(b)
    seen = []
    def on_ask(m):
        seen.append(m)
        return [3] if "energy" in (m.get("title") or "") else NotImplemented
    b.ask_handler = on_ask
    b.send({"t": "ok"})
    s = b.wait(lambda s: s["prompt"]["okLabel"] == "Yes" or not s["stack"], "the energy question", 10)
    b.ask_handler = None
    labels = [i["label"] for i in seen[0]["items"]] if seen else []
    check(labels == ["0", "1", "2", "3", "4"], f"the amounts offered stop at what I have after the three I just got: {labels}")
    print("   prompt:", msg(b))
    check("Pay {E}{E}{E}?" in msg(b) and "You have 4 {E}" in msg(b), "the confirmation names the cost and what I have")
    b.send({"t": "ok"}); b.settle(0.8); resolve(b)
    check(energy(b.me()) == 1, f"three of four energy are spent ({energy(b.me())} left)")
    check(all(c["name"] != "Hill Giant" for c in b.opp(0)["battlefield"]), "Hill Giant (3/3) took 3 and died")


def t_aether_hub(b):
    print("== Aether Hub while paying for a spell: coloured mana costs {E}, and is refused without any")
    def cast(n):
        """Cast Shock with only an Aether Hub and n energy; returns the Hub's abilities as they were offered."""
        board(b, "Aether Hub", "Shock", "Grizzly Bears", extra=[f"p0counters=ENERGY={n}"] if n else [])
        click(b, hand(b, "Shock"))
        if "target" not in msg(b): return None
        click(b, theirs(b, 0, "Grizzly Bears"))
        seen = []
        def on_ask(m):
            seen.append(m)
            if len(seen) > 1: return NotImplemented   # which colour: {R} is all Shock needs, so Forge may not ask
            return [i for i, item in enumerate(m["items"]) if "{E}" in item["label"] and item["enabled"]][:1]
        b.ask_handler = on_ask
        click(b, mine(b, "Aether Hub")); b.settle(0.8)
        asked.append(msg(b))
        if "{E}?" in msg(b): b.send({"t": "ok"}); b.settle(0.8)
        b.ask_handler = None
        if "Pay Mana Cost" in msg(b): b.send({"t": "cancel"}); b.settle(0.5)
        else: resolve(b)
        return [(i["label"], i["enabled"]) for i in seen[0]["items"]] if seen else []
    asked = []
    offered = cast(1)
    print("   offered:", offered, "| then:", asked)
    check(bool(asked) and "Pay {E}?" in asked[0] and "You have 1 {E}" in asked[0], "choosing it asks \"Pay {E}? (You have 1 {E})\"")
    check(offered is not None and any("{E}" in l and on for l, on in offered), "with 1 energy the Hub offers \"{T}, Pay {E}: Add one mana of any color\"")
    check(energy(b.me()) == 0, f"the Hub spent my one energy for the red mana ({energy(b.me())} left)")
    check(all(c["name"] != "Grizzly Bears" for c in b.opp(0)["battlefield"]), "Shock resolved")
    offered = cast(0)
    print("   offered:", offered)
    check(not offered or not any("{E}" in l and on for l, on in offered), "with no energy the Hub's coloured mana is not on offer")
    check(any(c["name"] == "Grizzly Bears" for c in b.opp(0)["battlefield"]) and any(c["name"] == "Shock" for c in b.me()["hand"]), "and Shock stays in my hand")


def satya_attack(b, n, answer):
    """Attack with Satya, copy Solemn Simulacrum, and answer the end-step question; returns the question asked (or None)."""
    board(b, "Satya, Aetherflux Genius;Solemn Simulacrum;Mountain", "", "", extra=[f"p0counters=ENERGY={n}"])
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and s["activePlayer"] == s["me"] and "attack" in s["prompt"]["message"], "my attack", 20, idle_ok=True)
    click(b, mine(b, "Satya, Aetherflux Genius")); b.send({"t": "ok"})
    asked = None
    for _ in range(60):
        s = b.settle(0.5); p = s["prompt"]; m = msg(b)
        if s["phase"] == "CLEANUP" or s["activePlayer"] != s["me"]: break
        if "up to one other target" in m and p["selectableCards"]: b.send({"t": "card", "id": mine(b, "Solemn Simulacrum")["id"]})
        elif "Choose which defender" in m: b.send({"t": "player", "id": p["selectablePlayers"][0]})
        elif "{E}" in m and p["okLabel"] == "Yes":
            asked = m; b.send({"t": answer})
            b.settle(1.0); break
        elif p["okLabel"] == "Yes": b.send({"t": "cancel"})   # Solemn Simulacrum's own "may" triggers
        elif s["phase"] == "END_OF_TURN" and not s["stack"] and p["okEnabled"]: break
        elif p["okEnabled"]: b.send({"t": "ok"})
    return asked


def t_satya(b):
    print("== Satya: {E}{E} on attack, then pay the copy's mana value at the end step or lose it")
    def tokens(): return [c for c in b.me()["battlefield"] if c["token"]]
    q = satya_attack(b, 4, "ok")
    print("   prompt:", q)
    check(q is not None and "Pay {E}{E}{E}{E}?" in q and "You have 6 {E}" in q, "the end-step question names the cost (4) and what I have (4 + 2)")
    check(q is not None and "sacrifice that token unless" in q, "and says what it is for")
    check(energy(b.me()) == 2 and len(tokens()) == 1, f"Yes: 2 energy left and the copy stays ({energy(b.me())}, {len(tokens())} token)")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next turn", 120, idle_ok=True)
    q = satya_attack(b, 4, "cancel")
    check(q is not None and energy(b.me()) == 6 and not tokens(), f"No: the energy stays and the copy is sacrificed ({energy(b.me())}, {len(tokens())} token)")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next turn", 120, idle_ok=True)
    q = satya_attack(b, 1, "ok")
    check(q is None and energy(b.me()) == 3 and not tokens(), f"with 3 energy for a cost of 4 nothing is asked and the copy is sacrificed ({energy(b.me())}, {len(tokens())} token)")
    b.wait(lambda s: s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"], "my next turn", 120, idle_ok=True)


TESTS = {f.__name__[2:]: f for f in [t_counts_and_gain, t_pay_cost, t_any_amount, t_aether_hub, t_satya]}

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
