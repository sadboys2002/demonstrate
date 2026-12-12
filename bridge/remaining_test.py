#!/usr/bin/env python3
"""Scripted check of the bugs that were left after the full replay (docs/open-bugs.md, "Phase 8"), each on a fixed board
where opponent 1, a real AI with three opponents, takes its turn and I only pass (or attack it, for the combat board):
Transcendence beside Platinum Angel with Gideon in the same hand, and above the life its script allows; Platinum Angel
and Gideon's emblem with Transcendence already out; Maze's End kept untapped when Reshape the Earth brings the Gates;
Heroic Intervention after its own "no blocks"; Swords to Plowshares at a creature of a player near death; Skullclamp
(a token first, never twice on one creature, not on Plague Stinger) and Grafted Exoskeleton on a creature that already
poisons; a targeted X spell for a small X; a draw ability into a library it empties; Aether Refinery on the fixed
rules. Then the engine errors: the AI crashes (A13, A14, The Face of Boe of the precon check) and a forced attacker left out of a real declaration (A4).
Boards whose name ends in "_think" run with the look-ahead the opponents use in a real game.
usage: remaining_test.py [name ...]   (no names = all)"""
import os, sys, threading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERR = os.environ.setdefault("BRIDGE_STDERR", f"{ROOT}/bridge/build/remaining_test.stderr")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import check, start
from wins_test import GATES, MITE, Table, ai_turn, attacks, has, named, over, poison, times

SOLDIER = "T:w_1_1_soldier"


class Both(Table):
    """The attack declarations (wins_test) and every combat line (defence_test) since the last board."""
    combat_log = []
    def pump(self, timeout):
        m = super().pump(timeout)
        if m and m["t"] == "state":
            for e in m["log"]:
                if e["type"] == "COMBAT": self.combat_log += [l for l in e["text"].split("\n") if l.strip()]
        return m

MORE_GATES = ["Basilisk Gate", "Black Dragon Gate", "Citadel Gate", "Cliffgate", "Heap Gate", "Manor Gate", "Sea Gate",
              "Gond Gate", "Gateway Plaza", "Simic Guildgate", "Selesnya Guildgate"]


def cast(b, o):
    """What opponent 1 put on the stack since the board, in order: the log's lines without its name in front."""
    pre = "STACK_ADD: " + o["name"] + " "
    return [l[len(pre):] for l in b.log if l.startswith(pre)]


def did(b, o, name): return any(name in c for c in cast(b, o))
def creatures(p): return [c["name"] for c in p["battlefield"] if "Creature" in (c.get("type") or "")]
def errors():
    """Lines of this suite's engine log that name a Java error."""
    try: return [l.rstrip() for l in open(ERR, errors="replace") if "Error" in l or "Exception" in l]
    except OSError: return []


def show(b, o, more=""):
    print(f"   it put on the stack: {[c[:70] for c in cast(b, o)][:10]}; life {o['life']}, hand {o['handCount']}{more}")


# ---- C1.13, C1.2b Transcendence

def t_transcendence_life(b, think=False):
    print("== C1.13 cantlose g102: Transcendence in hand at 16 life, Erebos to pay life to: it stays in hand" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 5) + ";" + times("Swamp", 4) + ";Erebos, God of the Dead"
    o = ai_turn(b, bf, "Transcendence", think=think, life=16, timeout=200, extra=["p1library=" + times("Plains", 30)])
    show(b, o)
    check(not has(o, "Transcendence") and not did(b, o, "cast Transcendence") and not o["lost"], "Transcendence was not cast and it is still in the game")


def t_transcendence_life_think(b): t_transcendence_life(b, True)


def t_transcendence_gideon(b, think=False):
    print("== C1.2b cantlose g105: Platinum Angel in play at 3 life; Gideon of the Trials, Transcendence and Lich's Mastery in hand" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 8) + ";" + times("Swamp", 7) + ";Platinum Angel;Sun Titan"
    o = ai_turn(b, bf, "Gideon of the Trials;Transcendence;Lich's Mastery", think=think, life=3, timeout=240,
                extra=["p1library=" + times("Plains", 30)])
    show(b, o)
    check(not has(o, "Transcendence") and not did(b, o, "cast Transcendence"), "Transcendence stays in hand beside Platinum Angel")
    check(not b.state["gameOver"], "the game goes on")


def t_transcendence_gideon_think(b): t_transcendence_gideon(b, True)


def t_angel_after_transcendence(b, think=False):
    print("== C1.2 the other order: Transcendence in play at 6 life, Platinum Angel and Gideon of the Trials in hand" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 10) + ";Transcendence"
    o = ai_turn(b, bf, "Platinum Angel;Gideon of the Trials", think=think, life=6, timeout=240, extra=["p1library=" + times("Plains", 30)])
    show(b, o)
    check(not has(o, "Platinum Angel"), "Platinum Angel stays in hand")
    check(not any("emblem" in c.lower() or "can't lose" in c for c in cast(b, o)) and "activated Gideon of the Trials" not in cast(b, o),  # the emblem has no target; the +1 names one
          "no emblem from Gideon either")


def t_angel_after_transcendence_think(b): t_angel_after_transcendence(b, True)


# ---- C1.3b Maze's End and Reshape the Earth

def reshape(b, think, spare):
    """Eight Gate names, Maze's End and Reshape the Earth in hand. `spare` lands beside the nine the spell costs."""
    bf = ";".join(GATES[:8]) + ";Maze's End;Forest" + (";" + times("Forest", spare) if spare else "")
    lib = ["p1library=" + ";".join(["Swamp"] * 10 + MORE_GATES + ["Swamp"] * 10)]
    hand = "Reshape the Earth;Hill Giant;Divination;Grizzly Bears"
    return bf, lib, hand


def t_reshape_wins(b, think=False):
    print("== C1.3b mazesend g307: eight Gates, Maze's End, Reshape the Earth in hand, twelve other lands: Reshape, then Maze's End wins" + (" (look-ahead)" if think else ""))
    bf, lib, hand = reshape(b, think, 3)
    o = ai_turn(b, bf, hand, think=think, extra=lib, bfs=("Forest", "Hill Giant", "Hill Giant"), timeout=300)
    s = b.state
    show(b, o, f"; game over: {s['gameOver']}; won: {o.get('won')} with {o.get('winSource')}")
    check(s["gameOver"] and o.get("won") is True and o.get("winSource") == "Maze's End", "it cast Reshape the Earth with the other lands, activated Maze's End and won")


def t_reshape_wins_think(b): t_reshape_wins(b, True)


def t_reshape_short(b, think=False):
    print("== C1.3b the same with nine other lands: Reshape needs them all, so it is cast now and Maze's End wins on the next turn" + (" (look-ahead)" if think else ""))
    bf, lib, hand = reshape(b, think, 0)
    o = ai_turn(b, bf, hand, think=think, extra=lib, bfs=("Forest", "", ""), timeout=300, turns=2)
    s = b.state
    show(b, o, f"; game over: {s['gameOver']}; won: {o.get('won')} with {o.get('winSource')}")
    check(did(b, o, "cast Reshape the Earth"), "Reshape the Earth was cast on the first turn")
    if not (s["gameOver"] and o.get("won") is True):
        for l in b.log[-70:]: print("       " + l[:200])
        print("   its lands:", [(c["name"], "tapped" if c.get("tapped") else "") for c in b.opp(0)["battlefield"] if c.get("land")], "| hand", b.opp(0)["handCount"])
    check(s["gameOver"] and o.get("won") is True and o.get("winSource") == "Maze's End", "Maze's End won on the second")


def t_reshape_short_think(b): t_reshape_short(b, True)


# ---- C2.5b Heroic Intervention

def heroic(b, think, life, attackers):
    from defence_test import attack
    r = attack(b, 1, attackers, "Forest;Forest;Swamp;Grizzly Bears", life=life, ai_hand="Heroic Intervention", think=think)
    hi = any("Heroic Intervention" in l for l in b.log if l.startswith("STACK_ADD"))
    print(f"   blocks: {r['blocks']}; Heroic Intervention cast: {hi}; defender: {r['life']} life, lost: {r['lost']}")
    return r, hi


def t_heroic_lethal(b, think=False):
    print("== C2.5b poison g305: at 2 life, four attackers, one blocker that dies in its block, Heroic Intervention in hand: it is not cast" + (" (look-ahead)" if think else ""))
    r, hi = heroic(b, think, 2, ["Hill Giant", "Hill Giant", "Craw Wurm", "Hill Giant"])
    check(bool(r["blocks"]), "it blocked one attacker (the board is the game's)")
    check(not hi, "Heroic Intervention was not cast: the blocker lives and its controller is dead all the same")
    from play_test import fresh_game
    if over(b.state): fresh_game(b)


def t_heroic_lethal_think(b): t_heroic_lethal(b, True)


def t_heroic_saves(b, think=False):
    print("== C2.5b the other side of it: at 4 life one Hill Giant attacks, the Bears block and would die: there it is cast" + (" (look-ahead)" if think else ""))
    r, hi = heroic(b, think, 4, ["Hill Giant"])
    if r["blocks"]:
        check(hi and not r["lost"], "Heroic Intervention saved the blocker")
    else:
        print("   (no block was made, nothing to save)")
        check(not hi, "no block, no Heroic Intervention")


def t_heroic_saves_think(b): t_heroic_saves(b, True)


# ---- C3.3b Swords to Plowshares

def t_swords_dying(b, think=False):
    print("== C3.3b lifegain g106: Swords to Plowshares and Resplendent Angel in hand at 37 life; a 6/6 flyer of a player at 10 life" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 4) + ";Talisman of Hierarchy;Soul Warden"
    o = ai_turn(b, bf, "Swords to Plowshares;Resplendent Angel", think=think, life=37, lives=(47, 10, 10), timeout=240,
                bfs=("Forest;Grizzly Bears", "Forest;Scourge of Nel Toth", "Forest"), extra=["p1library=" + times("Plains", 30)])
    lives = [p["life"] for p in b.state["players"]]
    show(b, o, f"; lives {lives}")
    check(b.opp(1)["life"] <= 10, "the player at 10 life was given no life")
    check(has(b.opp(1), "Scourge of Nel Toth") or b.opp(1)["lost"], "the Scourge was not exiled")


def t_swords_dying_think(b): t_swords_dying(b, True)


# ---- C4.4 equipment

def equips(b, o, name="Skullclamp"):
    return [c.split("targeting ")[-1].strip("[]") for c in cast(b, o) if c.startswith("activated " + name)]


def t_clamp_token(b, think=False):
    print("== C4.4 lifegain: Skullclamp in play, two Soldier tokens and an Ajani's Pridemate, four lands: it goes on a token" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 4) + ";Skullclamp;Ajani's Pridemate;" + times(SOLDIER, 2)
    o = ai_turn(b, bf, "", think=think, timeout=240, bfs=("Forest;Craw Wurm", "Forest;Craw Wurm", "Forest;Craw Wurm"),
                extra=["p1library=" + times("Plains", 30)])
    eq = equips(b, o)
    show(b, o, f"; equipped: {eq}")
    check(any("Soldier" in e for e in eq), "Skullclamp was put on a Soldier token")
    first = next((i for i, e in enumerate(eq) if "Pridemate" in e), len(eq))
    check(sum("Soldier" in e for e in eq[:first]) == 2, "both tokens before Ajani's Pridemate (which lives with it, a 3/1)")
    check(o["handCount"] >= 3, f"it drew for the token ({o['handCount']} cards in hand)")


def t_clamp_token_think(b): t_clamp_token(b, True)


def t_clamp_once(b, think=False):
    print("== C4.4 lifegain g102: Skullclamp on Ajani's Pridemate (a 4/3 with it), no other creature, six lands: it is not equipped again" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 6) + ";Ajani's Pridemate|Id:902|Counters:P1P1=2;Skullclamp|Id:901|AttachedTo:902"
    o = ai_turn(b, bf, "", think=think, timeout=240, bfs=("Forest", "Forest", "Forest"), extra=["p1library=" + times("Plains", 30)])
    eq = equips(b, o)
    show(b, o, f"; equipped: {eq}")
    check(not eq, f"no equip to the creature that already carries it ({len(eq)})")


def t_clamp_once_think(b): t_clamp_once(b, True)


def t_clamp_cast(b, think=False):
    print("== C4.4 lifegain g102: Skullclamp in hand at 56 life, Ajani's Pridemate with counters and Auriok Champion, eight lands: at most one equip per creature" + (" (look-ahead)" if think else ""))
    bf = times("Plains", 8) + ";Ajani's Pridemate|Counters:P1P1=4;Auriok Champion"
    o = ai_turn(b, bf, "Skullclamp", think=think, life=56, timeout=240, bfs=("Forest;Hill Giant", "Forest;Hill Giant", "Forest"),
                extra=["p1library=" + times("Plains", 30)])
    eq = equips(b, o)
    show(b, o, f"; equipped: {eq}")
    check(len(eq) == len(set(eq)), f"no creature was equipped twice ({eq})")
    check(has(o, "Auriok Champion"), "Auriok Champion (a card, not a token) was not clamped to death")


def t_clamp_cast_think(b): t_clamp_cast(b, True)


def t_clamp_stinger(b, think=False):
    print("== C4.4 poison: Skullclamp in play, Plague Stinger its only creature, opponents open to a flyer: the Stinger is not clamped" + (" (look-ahead)" if think else ""))
    bf = times("Swamp", 4) + ";Skullclamp;Plague Stinger"
    o = ai_turn(b, bf, "", think=think, timeout=240, bfs=("Forest;Hill Giant", "Forest;Hill Giant", "Forest;Hill Giant"),
                extra=["p1library=" + times("Swamp", 30)])
    eq = equips(b, o)
    show(b, o, f"; equipped: {eq}; Stinger in play: {has(o, 'Plague Stinger')}")
    check(has(o, "Plague Stinger"), "Plague Stinger is still in play")


def t_clamp_stinger_think(b): t_clamp_stinger(b, True)


def t_exoskeleton(b, think=False):
    print("== C4.4 poison: Grafted Exoskeleton on a Hill Giant, Tyrranax Rex beside it: it is not moved (the Giant would be sacrificed)" + (" (look-ahead)" if think else ""))
    bf = times("Forest", 6) + ";Hill Giant|Id:902;Grafted Exoskeleton|Id:901|AttachedTo:902;Tyrranax Rex"
    o = ai_turn(b, bf, "", think=think, timeout=240, bfs=("Forest", "Forest", "Forest"), extra=["p1library=" + times("Forest", 30)])
    eq = equips(b, o, "Grafted Exoskeleton")
    show(b, o, f"; equipped: {eq}; Hill Giant in play: {has(o, 'Hill Giant')}")
    check(not eq and has(o, "Hill Giant"), "the Exoskeleton stayed where it was")


def t_exoskeleton_think(b): t_exoskeleton(b, True)


# ---- the optional three: X for a small X, a draw that empties the library, Aether Refinery on the fixed rules

WURMS = "p1library=" + times("Craw Wurm", 30)    # nothing blue and black lands can cast, and no land drop


def t_mind_grind(b, think=False):
    print("== C4.1 mill: Mind Grind ({X}{U}{B}) with four lands is X = 2: it waits" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, "Island;Island;Swamp;Swamp", "Mind Grind", think=think, timeout=200, extra=[WURMS])
    show(b, o)
    check(not did(b, o, "cast Mind Grind"), "Mind Grind was not cast for two")
    print("   the same with nine lands (X = 7)")
    # (Forge's rule for "reveal until" looks for the card type in the AI's own library, so a land goes at the bottom)
    o = ai_turn(b, times("Island", 5) + ";" + times("Swamp", 4), "Mind Grind", think=think, timeout=200, extra=[WURMS + ";Island"])
    show(b, o, f"; libraries {[p['libraryCount'] for p in b.state['players']]}")
    check(did(b, o, "cast Mind Grind"), "with nine lands it is cast")


def t_mind_grind_think(b): t_mind_grind(b, True)


def t_stroke(b, think=False):
    print("== C4.1 a targeted X: Stroke of Genius ({X}{2}{U}, target player draws X) with five Islands is X = 2: it waits" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Island", 5), "Stroke of Genius", think=think, timeout=200, extra=[WURMS], turns=2)
    show(b, o)
    check(not did(b, o, "cast Stroke of Genius"), "Stroke of Genius was not cast for two")


def t_stroke_think(b): t_stroke(b, True)


def t_last_card(b, think=False):
    print("== C1.6 Archivist ({T}: draw a card), Deep Analysis (target player draws two) and three cards in the library: the last one is not drawn" + (" (look-ahead)" if think else ""))
    o = ai_turn(b, times("Island", 6) + ";Archivist", "Deep Analysis", think=think, timeout=200,
                extra=["p1library=Craw Wurm;Craw Wurm;Craw Wurm"])
    show(b, o, f"; library {o['libraryCount']}; lost: {o['lost']}")
    check(o["libraryCount"] >= 1 and not o["lost"], f"it kept a card in its library ({o['libraryCount']})")
    check(not any("Deep Analysis" in c and o["name"] in c.split("targeting")[-1] for c in cast(b, o)), "Deep Analysis was not aimed at itself")


def t_last_card_think(b): t_last_card(b, True)


def t_refinery_rules(b):
    print("== C4.3 Aether Refinery ({T}: you get {E}, then may pay energy for a token) on the fixed rules, four energy")
    o = ai_turn(b, times("Plains", 3) + ";Aether Refinery", "", timeout=200, turns=2, bfs=("Forest;Wall of Stone", "Forest;Wall of Stone", "Forest;Wall of Stone"),
                extra=["p1counters=ENERGY=4", "p1library=" + times("Craw Wurm", 30)])
    used = sum(1 for c in cast(b, o) if "activated Aether Refinery" in c)
    tok = sorted(int(c.get("power") or 0) for c in o["battlefield"] if "Aetherborn" in c["name"])
    show(b, o, f"; Refinery used {used} times, Aetherborn tokens {tok}, energy left {o['counters'].get('Energy', 0)}")
    check(used >= 1, "the fixed rules activated Aether Refinery")
    check(bool(tok), f"and paid energy for a token ({tok})")


# ---- engine errors

def new_errors(before, *words):
    return [l for l in errors()[len(before):] if any(w in l for w in words)]


def t_lich_recursion(b):
    print("== A13 energy g22: Havengul Lich in play and another in its graveyard: listing its plays does not overflow the stack")
    before = errors()
    bf = times("Island", 3) + ";" + times("Swamp", 3) + ";Havengul Lich"
    o = ai_turn(b, bf, "", think=True, timeout=240, bfs=("Forest", "Forest", "Forest"),
                extra=["p1graveyard=Havengul Lich;Grizzly Bears;Hill Giant", "p1library=" + times("Island", 30)])
    bad = new_errors(before, "StackOverflowError")
    show(b, o, f"; StackOverflowError lines: {len(bad)}")
    check(not bad, "no StackOverflowError in the engine log")


def t_copy_morph(b):
    print("== A14 mazesend g303: I cast a creature face down; an opponent with Strionic Resonator looks at copying it: no NullPointerException")
    from defence_test import board
    from play_test import click, hand, pay
    before = errors()
    board(b, ["Island;Island;Island", times("Plains", 4) + ";Strionic Resonator", "", ""], ["Willbender", "", "", ""], think=True)
    def face_down(m):
        items = [str(i) for i in (m.get("items") or [])]
        for k, it in enumerate(items):
            if "face" in it.lower() or "morph" in it.lower(): return [k] if m["kind"] == "choose" else k
        return NotImplemented
    b.ask_handler = face_down
    click(b, hand(b, "Willbender")); pay(b, auto=True)
    b.ask_handler = None
    b.wait(lambda s: not s["stack"] and s["prompt"]["okEnabled"], "the face-down spell to resolve", 120, idle_ok=True)
    down = [c for c in b.me()["battlefield"] if c.get("faceDown") or c["name"] in ("", "Morph", "Face-down card") or "2/2" == f"{c.get('power')}/{c.get('toughness')}"]
    bad = new_errors(before, "NullPointerException")
    print(f"   my battlefield: {[c['name'] for c in b.me()['battlefield']]}; NullPointerException lines: {len(bad)}")
    check(bool(down), "the creature is in play face down")
    check(not bad, "no NullPointerException in the engine log")


def t_face_of_boe(b, think=False):
    print("== precon check g662: The Face of Boe ({T}: cast a spell with suspend from your hand, its suspend cost) and a suspend card in hand: "
          "the AI's look at the ability throws no NullPointerException" + (" (look-ahead)" if think else ""))
    before = errors()
    bf = times("Island", 4) + ";" + times("Forest", 3) + ";The Face of Boe"
    o = ai_turn(b, bf, "Ancestral Vision;Hill Giant", think=think, timeout=200, bfs=("Forest", "Forest", "Forest"),
                extra=["p1library=" + times("Island", 30)])
    bad = new_errors(before, "NullPointerException")
    show(b, o, f"; NullPointerException lines: {len(bad)}; it activated The Face of Boe: {any('The Face of Boe' in c for c in cast(b, o))}")
    check(not bad, "no NullPointerException in the engine log")


def t_face_of_boe_think(b): t_face_of_boe(b, True)


def repairs(before):
    """Repairs of a real attack declaration (not one in a look-ahead copy) since `before`."""
    return [l for l in open(ERR, errors="replace").read().splitlines()[before:] if "AI Attack declaration" in l and "look-ahead copy" not in l]


def loglen():
    return len(open(ERR, errors="replace").read().splitlines())


def t_encore_attack(b, think=False):
    print("== A4 atraxa g8: Angel of Indemnity's encore, three tokens that each have to attack one opponent: declared without a repair" + (" (look-ahead)" if think else ""))
    n = loglen()
    o = ai_turn(b, times("Plains", 8), "", think=think, timeout=240, bfs=("Forest", "Forest;Craw Wurm", "Forest;Serra Angel"),
                extra=["p1graveyard=Angel of Indemnity", "p1library=" + times("Plains", 30)])
    mine = [a for a in attacks(b) if a.startswith(o["name"] + " assigned")]
    rep = repairs(n)
    show(b, o, f"; attacks: {[a[len(o['name']):] for a in mine]}")
    for l in rep: print("   " + l[:230])
    check(did(b, o, "activated Angel of Indemnity"), "it used the encore")
    import re
    at = re.findall(r"assigned Angel of Indemnity to attack ([^.]+)\.", " ".join(mine))  # one log line for the whole declaration
    check(len(at) == 3 and len(set(at)) == 3, f"a token attacked each of the three opponents ({at})")
    check(not rep, "the declaration needed no repair")


def t_encore_attack_think(b): t_encore_attack(b, True)


def t_must_attack(b, think=False):
    print("== A4 poison g301: my Seeker of Slaanesh (each opponent must attack with a creature if able); opponent 1 has Grizzly Bears and every board has a Craw Wurm" + (" (look-ahead)" if think else ""))
    n = loglen()
    o = ai_turn(b, times("Forest", 3) + ";Grizzly Bears;Hill Giant", "", think=think, timeout=240,
                bfs=("Forest;Seeker of Slaanesh;Craw Wurm;Craw Wurm", "Forest;Craw Wurm;Craw Wurm", "Forest;Craw Wurm;Craw Wurm"),
                extra=["p1library=" + times("Forest", 30)])
    mine = [a for a in attacks(b) if a.startswith(o["name"] + " assigned")]
    rep = repairs(n)
    show(b, o, f"; attacks: {[a[len(o['name']):][:70] for a in mine]}")
    for l in rep: print("   " + l[:230])
    check(len(mine) >= 1, "it attacked with a creature, as it has to")
    check(not rep, "the declaration needed no repair")


def t_must_attack_think(b): t_must_attack(b, True)


TESTS = {f.__name__[2:]: f for f in [t_transcendence_life, t_transcendence_life_think, t_transcendence_gideon, t_transcendence_gideon_think,
                                     t_angel_after_transcendence, t_angel_after_transcendence_think,
                                     t_reshape_wins, t_reshape_wins_think, t_reshape_short, t_reshape_short_think,
                                     t_heroic_lethal, t_heroic_lethal_think, t_heroic_saves, t_heroic_saves_think,
                                     t_swords_dying, t_swords_dying_think,
                                     t_clamp_token, t_clamp_token_think, t_clamp_once, t_clamp_once_think, t_clamp_cast, t_clamp_cast_think,
                                     t_clamp_stinger, t_clamp_stinger_think, t_exoskeleton, t_exoskeleton_think,
                                     t_mind_grind, t_mind_grind_think, t_stroke, t_stroke_think, t_last_card, t_last_card_think, t_refinery_rules,
                                     t_lich_recursion, t_copy_morph, t_face_of_boe, t_face_of_boe_think, t_encore_attack, t_encore_attack_think, t_must_attack, t_must_attack_think]}

if __name__ == "__main__":
    names = sys.argv[1:] or list(TESTS)
    threading.Timer(3600, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    b = Both()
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
