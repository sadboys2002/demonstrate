#!/usr/bin/env python3
"""Booster draft through the bridge (Draft.java, docs/draft-mode-plan.md phase 1).
  sets    the list: sets with boosters newest first, no Conspiracy or Commander Legends-style sets, cubes
  draft   a seeded draft of a set to the end, taking the first card each time: three packs, the pack one card
          smaller after every pick, numbers that add up, every pick in the pool at the end, seven AI drafters with
          40-card decks in at most three colors, the draft saved in Forge's draft folder (removed again afterwards)
  seed    the same seed opens the same packs and the AI builds the same decks; another seed opens other packs
  deck    my deck from the pool: Forge's suggestion (40 cards in two or three colors, all from my pool but the basic
          lands), saved and read back from the draft's file; a 39-card deck, a card I did not draft and a card more
          often than I drafted it are refused
  game    a draft game: my saved deck against an AI drafter's, 1v1 at 20 life with 40-card libraries and no
          commanders, played on for a few turns; a draft whose deck was never saved is refused
  tournament  three Swiss rounds after a draft: none until started, refused while my deck isn't saved, the first
          round across the table, my games against the opponent paired with me (one conceded, one played out by
          an AI in my seat, one won by an attack at an opponent left at 1 life), the AI's matches decided at once, no rematches, players with the same record paired;
          kept over a restart of the engine, over at the end with consistent standings; the saved drafts list and
          a saved draft opened again with my deck
  cube    a cube drafted to the end
  mycube  a cube of one's own (Manage > Cubes): a list of names imported, the name Forge doesn't know left out and
          listed, the cube listed as mine with its file, the same name refused, a list too short refused, Forge's
          Name|SET lines read, and the cube drafted to the end
  errors  a pick with no draft going on, a set Forge has no boosters for
  app     the app (DEMONSTRATE_DRAFT): the lobby's Booster Draft list, the pick screen four picks in, a draft to
          the end into the deck builder, which opens on Forge's suggestion and saves it; Play against a drafter,
          concede, back to the deck; a whole tournament to its end screen, the lobby's Your drafts, and the draft
          opened again; pictures go to build/draft_test/
usage: draft_test.py [part ...]   (default: all)   BRIDGE_CLASSPATH runs another bridge build; the app is
app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP."""
import json, os, shutil, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/draft_test"
os.makedirs(OUT, exist_ok=True)
os.environ.setdefault("BRIDGE_STDERR", f"{OUT}/bridge.stderr")
# imported cubes go to a folder of the test's own, never to the user's
MY_CUBES = os.environ.setdefault("DEMONSTRATE_MY_CUBES", f"{OUT}/cubes")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check

SET = "DOM"


def reply(b, kinds, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        m = b.pump(0.5)
        if m and m["t"] in kinds: return m
    raise SystemExit(f"no {kinds} within {timeout} s")


def draft(b, did, seed, choose=lambda pack: 0):
    """Drafts to the end; returns (the packs as shown, the picks made, draftDone)."""
    b.send({"t": "draftStart", "id": did, "seed": seed})
    m = reply(b, ("draftPack", "draftDone", "draftError"))
    packs, picks = [], []
    while m["t"] == "draftPack":
        packs.append(m)
        i = choose(m)
        picks.append(m["cards"][i])
        b.send({"t": "draftPick", "card": i})
        m = reply(b, ("draftPack", "draftDone", "draftError"))
    if m["t"] == "draftError": raise SystemExit(f"draft error: {m['message']}")
    return packs, picks, m


def names(cards): return [c["name"] for c in cards]


def forget(done):
    """Removes a draft the test saved from Forge's draft folder."""
    f = done.get("file")
    if f and os.path.isdir(f): shutil.rmtree(f)
    elif f and os.path.isfile(f): os.remove(f)


def main(parts):
    b = Bridge()
    reply(b, ("ready",), 120)
    t0 = time.time()

    b.send({"t": "draftSets"})
    lst = reply(b, ("draftSets",))
    sets, cubes = lst["sets"], lst["cubes"]
    codes = [s["code"] for s in sets]
    if "sets" in parts:
        print("sets")
        dates = [s["date"] for s in sets]
        check(len(sets) > 100 and dates == sorted(dates, reverse=True), f"{len(sets)} sets with boosters, newest first ({sets[0]['name']} {sets[0]['date']})")
        check(SET in codes and "CMR" not in codes and "CLB" not in codes and "CNS" not in codes,
              "Dominaria is there; Commander Legends, Baldur's Gate and Conspiracy are not")
        check(all(s["packs"] >= 3 for s in sets), "every set drafts three packs or more")
        check(len(cubes) > 50 and all(c["packs"] >= 1 and c["packSize"] > 0 for c in cubes), f"{len(cubes)} cubes")
        print("   ranked by Forge's pick rankings:", sum(s["ranked"] for s in sets), "of", len(sets))

    if "draft" in parts or "seed" in parts:
        print("draft")
        packs, picks, done = draft(b, f"set:{SET}", 11)
        saved = bool(done["file"]) and os.path.exists(done["file"])
        print("   saved as", done["file"])
        forget(done)
        size = len(packs[0]["cards"])
        print(f"   {len(packs)} picks from packs of {size}; first pack: {names(packs[0]['cards'])[:6]}...")
        check(packs[0]["pack"] == 1 and packs[0]["pick"] == 1 and packs[0]["packs"] == 3 and packs[0]["players"] == 8,
              "pack 1, pick 1 of a three-pack draft for eight")
        check(len(packs) == 3 * size, f"{3 * size} picks in all ({len(packs)})")
        check(all(len(p["cards"]) == size - (p["pick"] - 1) for p in packs), "every pick leaves the pack one card smaller")
        check([(p["pack"], p["pick"]) for p in packs] == [(k, j) for k in (1, 2, 3) for j in range(1, size + 1)],
              "pack and pick numbers count up, 1 to 3 and 1 to the pack's size")
        check(all(names(p["picks"]) == names(picks[:i]) for i, p in enumerate(packs)), "each pack comes with my picks so far")
        check(names(done["pool"]) == names(picks), "the pool at the end is every pick, in order")
        c = packs[0]["cards"][0]
        check(all(k in c for k in ("name", "set", "number", "rarity", "type", "cost", "cmc", "colors", "text")), f"cards are described ({c['name']}, {c['set']} {c['number']}, {c['rarity']}, {c['cost']})")
        dr = done["drafters"]
        check(len(dr) == 7 and len({d["name"] for d in dr}) == 7, f"seven AI drafters with names ({', '.join(d['name'] for d in dr)})")
        check(all(len(d["deck"]) >= 40 for d in dr), f"each built a deck of 40 or more ({[len(d['deck']) for d in dr]})")
        lands = [sum(c["land"] for c in d["deck"]) for d in dr]
        check(all(15 <= n <= 20 for n in lands), f"with 15 to 20 lands ({lands})")
        check(all(1 <= len(d["colors"]) <= 3 for d in dr), f"in one to three colors ({[d['colors'] for d in dr]})")
        # what each AI drafted is not sent; its spells must at least come from the packs, its basic lands may not
        spells = [c for d in dr for c in d["deck"] if not c["land"]]
        check(all(c["set"] == SET for c in spells), "the AI decks' spells all come from the set drafted")
        check(saved and not os.path.exists(done["file"]), f"the draft was saved in Forge's draft folder (and is removed again)")

        if "seed" in parts:
            print("seed")
            packs2, _, done2 = draft(b, f"set:{SET}", 11)
            forget(done2)
            check(names(packs2[0]["cards"]) == names(packs[0]["cards"]) and names(packs2[-1]["cards"]) == names(packs[-1]["cards"]),
                  "the same seed opens the same packs and passes the same cards")
            check([names(d["deck"]) for d in done2["drafters"]] == [names(d["deck"]) for d in dr], "and the AI builds the same decks")
            b.send({"t": "draftStart", "id": f"set:{SET}", "seed": 12})
            other = reply(b, ("draftPack",))
            check(names(other["cards"]) != names(packs[0]["cards"]), "another seed opens another first pack")

    if "deck" in parts:
        print("deck")
        packs, picks, done = draft(b, f"set:{SET}", 11)
        try:
            deck_part(b, done)
        finally:
            forget(done)

    if "game" in parts:
        print("game")
        packs, picks, done = draft(b, f"set:{SET}", 11)
        try:
            game_part(b, done)
        finally:
            forget(done)
        b.send({"t": "quit"})
        b = Bridge()
        reply(b, ("ready",), 120)

    if "tournament" in parts:
        print("tournament")
        packs, picks, done = draft(b, f"set:{SET}", 11)
        try:
            b = tournament_part(b, done)
        finally:
            forget(done)

    if "cube" in parts:
        print("cube")
        cube = next((c for c in cubes if "Pauper" in c["name"]), cubes[0])
        packs, picks, done = draft(b, cube["id"], 5)
        forget(done)
        check(len(packs) == cube["packs"] * cube["packSize"] and len(done["pool"]) == len(packs),
              f"{cube['name']}: {len(packs)} picks, {cube['packs']} packs of {cube['packSize']}")
        check(len(done["drafters"]) == cube["players"] - 1 and all(len(d["deck"]) >= 40 for d in done["drafters"]),
              f"{len(done['drafters'])} AI decks of 40 or more")
        check(len(set(names(done["pool"]))) == len(done["pool"]) or not cube.get("singleton", True), "a singleton cube gives no card twice")

    if "mycube" in parts:
        print("mycube")
        shutil.rmtree(MY_CUBES, ignore_errors=True)
        src = next(f for f in sorted(os.listdir(f"{ROOT}/engine/res/cube")) if "Pauper" in f)
        lines = [l.strip() for l in open(f"{ROOT}/engine/res/cube/{src}") if l[:1].isdigit()]
        plain = "\n".join(l.split("|")[0].split(" ", 1)[1] for l in lines)   # a name a line, as CubeCobra exports
        b.send({"t": "cubeImport", "text": plain + "\nNot A Real Card\n", "name": "Draft test cube"})
        m = reply(b, ("cubeSaved",))
        check(m["ok"] and m["cards"] == len(lines) and m["unknown"] == ["Not A Real Card"],
              f"a list of {len(lines)} names is saved; the unknown name is left out and listed")
        mine = [c for c in reply(b, ("draftSets",))["cubes"] if c.get("mine")]
        check(len(mine) == 1 and mine[0]["name"] == "Draft test cube" and os.path.isfile(mine[0]["path"]) and mine[0]["cards"] == len(lines),
              "the list comes again with the cube marked as mine, with its file")
        b.send({"t": "cubeImport", "text": plain, "name": "Draft test cube"})
        m = reply(b, ("cubeSaved",))
        check(not m["ok"] and m.get("exists"), f"the same name again is refused: {m.get('message')}")
        b.send({"t": "cubeImport", "text": plain, "name": "Draft test cube", "replace": True})
        m = reply(b, ("cubeSaved",)); reply(b, ("draftSets",))
        check(m["ok"], "and saved when told to replace it")
        b.send({"t": "cubeImport", "text": "\n".join(plain.split("\n")[:100]), "name": "Small"})
        m = reply(b, ("cubeSaved",))
        check(not m["ok"] and not os.path.exists(f"{MY_CUBES}/Small.cube.txt"), f"100 cards are refused: {m.get('message')}")
        b.send({"t": "cubeImport", "text": "\n".join(lines), "name": "Forge style"})
        m = reply(b, ("cubeSaved",)); reply(b, ("draftSets",))
        check(m["ok"] and m["cards"] == len(lines), "Forge's Name|SET lines are read")
        packs, picks, done = draft(b, mine[0]["id"], 5)
        forget(done)
        check(len(packs) == 45 and len(done["pool"]) == 45, "the cube drafts to the end: 45 picks")
        shutil.rmtree(MY_CUBES, ignore_errors=True)

    if "errors" in parts:
        print("errors")
        b2 = Bridge()
        reply(b2, ("ready",), 120)
        b2.send({"t": "draftPick", "card": 0})
        m = reply(b2, ("draftError", "draftPack", "draftDone"))
        check(m["t"] == "draftError", f"a pick with no draft going on is refused ({m.get('message')!r})")
        b2.send({"t": "draftStart", "id": "set:CMR"})
        m = reply(b2, ("draftError", "draftPack"))
        check(m["t"] == "draftError", f"a set left out is refused ({m.get('message')!r})")
        b2.send({"t": "quit"})

    b.send({"t": "quit"})
    if "app" in parts: app()
    print(f"{check.failed} failed  ({time.time() - t0:.0f} s)")
    sys.exit(1 if check.failed else 0)


def deck_part(b, done):
    name, pool = done["name"], done["pool"]
    check(done.get("landSet"), f"the draft names its basic lands' set ({done.get('landSet')})")
    b.send({"t": "draftSuggest", "name": name, "landSet": done["landSet"]})
    sug = reply(b, ("draftSuggested", "draftError"))
    check(sug["t"] == "draftSuggested", f"Forge suggests a deck ({sug.get('message', '')})")
    main, basics = sug["main"], sug["basics"]
    print(f"   suggested: {len(main)} cards + basics {basics}, colors {sug['colors']}")
    check(len(main) + sum(basics.values()) == 40, "40 cards, basic lands counted apart")
    left = names(pool)
    ok = True
    for c in names(main):
        if c in left: left.remove(c)
        else: ok = False
    check(ok, "every card but the basic lands comes from my pool")
    check(2 <= len(sug["colors"]) <= 3 and 15 <= sum(basics.values()) + sum(c["land"] for c in main) <= 18,
          f"two or three colors, 15 to 18 lands ({sug['colors']}, {sum(basics.values()) + sum(c['land'] for c in main)})")
    ref = lambda c: {"name": c["name"], "set": c["set"], "number": c["number"]}

    def save(cards, bas):
        b.send({"t": "draftSave", "name": name, "main": [ref(c) for c in cards], "basics": bas, "landSet": done["landSet"]})
        return reply(b, ("draftSaved",))

    r = save(main, basics)
    check(r["ok"] and r["cards"] == 40, f"the suggestion saves ({r['message']})")
    human = os.path.join(done["file"], "human.dck")   # Forge's DeckGroupSerializer: human.dck, ai-1.dck...
    text = open(human).read() if os.path.exists(human) else ""
    lines = text.splitlines()
    start = lines.index("[Main]") + 1 if "[Main]" in lines else len(lines)
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
    mains = "\n".join(lines[start:end])
    n = sum(int(l.split(" ", 1)[0]) for l in mains.splitlines() if l.strip() and l.split(" ", 1)[0].isdigit())
    check(n == 40 and all(c["name"] in mains for c in main), f"the draft's human.dck holds the deck ({n} cards in [Main])")
    fewer = dict(basics); k = max(fewer, key=fewer.get); fewer[k] -= 1
    r = save(main, fewer)
    check(not r["ok"] and r["cards"] == 39, f"a 39-card deck is refused ({r['message']!r})")
    r = save(main + [{"name": "Black Lotus", "set": "LEA", "number": "232"}], basics)
    check(not r["ok"] and "not in your pool" in r["message"], f"a card I did not draft is refused ({r['message']!r})")
    single = next(c for c in pool if names(pool).count(c["name"]) == 1 and not c["land"])
    r = save([single, single] + [c for c in main if c["name"] != single["name"]], basics)
    check(not r["ok"] and "that many times" in r["message"], f"a card more often than I drafted it is refused ({r['message']!r})")


def game_part(b, done):
    name = done["name"]
    b.notices = []
    b.send({"t": "start", "draft": {"name": name, "opponent": 2}, "seed": 3})
    err = reply(b, ("error", "state"), 60)
    check(err["t"] == "error" and "Build and save it first" in err.get("message", ""),
          f"a draft whose deck was never saved is refused ({err.get('message')!r})")
    b.send({"t": "draftSuggest", "name": name, "landSet": done["landSet"]})
    sug = reply(b, ("draftSuggested",))
    ref = lambda c: {"name": c["name"], "set": c["set"], "number": c["number"]}
    b.send({"t": "draftSave", "name": name, "main": [ref(c) for c in sug["main"]], "basics": sug["basics"], "landSet": done["landSet"]})
    check(reply(b, ("draftSaved",))["ok"], "my deck saved")
    b.state = None
    b.send({"t": "start", "draft": {"name": name, "opponent": 2}, "seed": 3})
    s = b.wait(lambda s: s["turn"] >= 1 and len(s["players"]) == 2, "the draft game to begin", 90, idle_ok=True)
    me, opp = b.me(), b.opp(0)
    drafter = done["drafters"][1]["name"]
    print(f"   me {me['life']} life, hand {len(me['hand'])}, library {me['libraryCount']}; {opp['name']} {opp['life']} life, library {opp['libraryCount']}")
    check(len(s["players"]) == 2 and opp["name"] == drafter, f"one opponent: the drafter in seat 2 ({opp['name']})")
    check(me["life"] == 20 and opp["life"] == 20, "both at 20 life")
    check(len(me["hand"]) + me["libraryCount"] + len(me["battlefield"]) + len(me["graveyard"]) + len(me.get("exile", [])) >= 39
          and not me["commanders"] and not opp["commanders"], "40-card decks and no commanders")
    s = b.wait(lambda s: s["turn"] >= 6 or s["gameOver"], "turn 6", 240, idle_ok=True)
    check(s["turn"] >= 6 or s["gameOver"], f"the game plays on to turn {s['turn']} (life {[p['life'] for p in s['players']]})")
    print("   their board:", [c["name"] for c in b.opp(0)["battlefield"]], "| last log:", [l[:70] for l in b.log[-6:]])
    b.send({"t": "concede"})


def standings(b, name, **extra):
    b.send({"t": "draftTournament", "name": name, **extra})
    return reply(b, ("draftStandings", "draftError"))


def win_now(b):
    """Plays on to my first main phase, then leaves my opponent at 1 life (the board setup hook) and attacks."""
    def my_main(s): return s["activePlayer"] == s["me"] and s["phase"] == "MAIN1" and s["prompt"]["okEnabled"] and not s["stack"]
    end, last = time.time() + 120, None
    while time.time() < end:
        b.pump(0.3); s = b.state
        if not s: continue
        if my_main(s): break
        p = s["prompt"]; key = (s["turn"], s["phase"], p["message"], p["okEnabled"], len(s["stack"]))
        if key != last or b.q.empty():
            last = key
            if p["okEnabled"]: b.send({"t": "ok"}); time.sleep(0.15)
    else:
        raise SystemExit("never reached my main phase")
    # at 0 life the game would end inside Forge's board setup, which then trips over the player who left:
    # one life and an attack instead
    lines = [f"turn={s['turn']}", "activeplayer=p0", "activephase=MAIN1", "removesummoningsickness=true", "p0life=20", "p1life=1",
             "p0battlefield=Grizzly Bears;Forest", "p1battlefield=Forest", "p0hand=", "p1hand="] + [f"p{i}library=" + ";".join(["Forest"] * 20) for i in range(2)]
    b.send({"t": "setup", "lines": lines, "ai": "rules"})
    s = b.wait(lambda s: any(c["name"] == "Grizzly Bears" for c in b.me()["battlefield"]) and s["prompt"]["okEnabled"], "the board", 20)
    bears = next(c for c in b.me()["battlefield"] if c["name"] == "Grizzly Bears")
    b.send({"t": "ok"})
    b.wait(lambda s: s["phase"] == "COMBAT_DECLARE_ATTACKERS" and "attack" in s["prompt"]["message"].lower(), "declare attackers", 20)
    b.send({"t": "card", "id": bears["id"]}); time.sleep(0.4)
    b.send({"t": "ok"})


def tournament_game(b, name, expect, human_ai=False, win=False):
    """Plays my match of the round (conceded at the start, won by an attack at an opponent left at 1 life, or played out by
    an AI in my seat); returns the standings the engine sends by itself afterwards, and the game's winner."""
    b.state = None
    msg = {"t": "start", "draft": {"name": name, "tournament": True}, "seed": 5}
    if human_ai: msg["humanAi"] = True
    b.send(msg)
    b.wait(lambda s: s["turn"] >= 1 and len(s["players"]) == 2, "the tournament game to begin", 90,
           idle_ok=not human_ai)   # in a game only watched, OK is the Pause button
    players = [p["name"] for p in b.state["players"]]
    check(expect in players, f"   my opponent is the one paired with me ({' vs '.join(players)})")
    if win: win_now(b)
    elif not human_ai: b.send({"t": "concede"})
    winner, st = None, None
    end = time.time() + (600 if human_ai else 60)
    while time.time() < end and st is None:
        m = b.pump(0.5)
        if not m: continue
        if m["t"] == "gameOver": winner = m.get("winner")
        if m["t"] == "draftStandings": st = m["tournament"]
    if st is None:
        s = b.state
        print(f"   stuck at turn {s['turn']} {s['phase']}, over: {s['gameOver']}, stack {[i.get('text', '')[:120] for i in s['stack']]}, prompt {s['prompt']['message'][:120]!r},",
              [(p["name"], p["life"], f"library {p['libraryCount']}", f"{len(p['battlefield'])} permanents") for p in s["players"]])
        print("   last log:", *(l[:160] for l in b.log[-15:]), sep="\n      ")
        raise SystemExit("no standings after the tournament game")
    return st, winner


def restart(b):
    b.send({"t": "quit"})
    b = Bridge()
    reply(b, ("ready",), 120)
    return b


def tournament_part(b, done):
    name, dr = done["name"], done["drafters"]
    t = standings(b, name)
    check(t["t"] == "draftStandings" and t["tournament"] is None, "a draft has no tournament until one is started")
    t = standings(b, name, start=True)
    check(t["t"] == "draftError" and "Build and save it first" in t["message"], f"none while my deck isn't saved ({t.get('message')!r})")
    b.send({"t": "draftSuggest", "name": name, "landSet": done["landSet"]})
    sug = reply(b, ("draftSuggested",))
    ref = lambda c: {"name": c["name"], "set": c["set"], "number": c["number"]}
    b.send({"t": "draftSave", "name": name, "main": [ref(c) for c in sug["main"]], "basics": sug["basics"], "landSet": done["landSet"]})
    check(reply(b, ("draftSaved",))["ok"], "my deck saved")

    t = standings(b, name, start=True, seed=7)["tournament"]
    r1 = t["matches"][0]
    check(t["rounds"] == 3 and t["round"] == 1 and not t["finished"], "three rounds, the first one up")
    check(sorted((m["a"], m["b"]) for m in r1) == [(0, 4), (1, 5), (2, 6), (3, 7)] and all(m["winner"] is None for m in r1),
          "the first round pairs across the table, nothing played yet")
    check(t["next"]["seat"] == 4 and t["next"]["name"] == dr[3]["name"] and t["next"]["colors"] == dr[3]["colors"],
          f"my first opponent: {t['next']['name']} ({t['next']['colors']})")
    again = standings(b, name, start=True)["tournament"]
    check(again == t, "starting it again changes nothing")

    def table(t): return {p["seat"]: p for p in t["standings"]}
    def met(t): return [tuple(sorted((m["a"], m["b"]))) for r in t["matches"] for m in r if m["b"] is not None]
    def report(t): print("   " + ", ".join(f"{p['place']}. {p['name']} {p['wins']}-{p['losses']}" for p in t["standings"]))

    t, _ = tournament_game(b, name, t["next"]["name"])
    report(t)
    tb = table(t)
    check(t["round"] == 2 and all(m["winner"] is not None for m in t["matches"][0]), "round 1 over: my game and the AI's matches decided")
    check(t["me"]["losses"] == 1 and t["me"]["wins"] == 0, f"my concession counts as a loss ({t['me']})")
    check(sum(p["wins"] for p in t["standings"]) == 4 == sum(p["losses"] for p in t["standings"]), "four wins and four losses in all")
    check(all(tb[m["a"]]["points"] == tb[m["b"]]["points"] for m in t["matches"][1]), "round 2 pairs players with the same record")
    check(len(set(met(t))) == len(met(t)), "no rematches")

    b = restart(b)
    t2 = standings(b, name)["tournament"]
    check(t2 == t, "after a restart of the engine the tournament is where it was")

    nxt = t["next"]["name"]
    t, winner = tournament_game(b, name, nxt, human_ai=True)
    report(t)
    i_won = winner is not None and winner != nxt
    check(t["round"] == 3 and t["me"]["wins"] + t["me"]["losses"] + t["me"]["draws"] == 2,
          f"round 2 played out (won by {winner}): round 3 up")
    check(t["me"]["wins"] == (1 if i_won else 0) and (winner is not None or t["me"]["draws"] == 1), f"and recorded as it went ({t['me']})")
    check(len(set(met(t))) == len(met(t)), "still no rematches")

    b = restart(b)
    before = t["me"]["wins"]
    t, winner = tournament_game(b, name, t["next"]["name"], win=True)
    report(t)
    check(t["me"]["wins"] == before + 1, f"a won game counts as a win ({winner} won, {t['me']})")
    check(t["finished"] and t["next"] is None and t["round"] == 3, "after round 3 the tournament is over")
    st = t["standings"]
    check(all(p["wins"] + p["losses"] + p["draws"] == 3 for p in st), "everyone played three matches")
    check(sum(p["wins"] for p in st) == sum(p["losses"] for p in st), "wins and losses add up")
    check([p["place"] for p in st] == list(range(1, 9)) and [p["points"] for p in st] == sorted((p["points"] for p in st), reverse=True),
          "places 1 to 8 by points")
    check(len(set(met(t))) == len(met(t)) == 12, "twelve matches, no rematches")
    me = table(t)[0]
    check(t["me"]["place"] == me["place"], f"my place: {me['place']} with {me['wins']}-{me['losses']}")

    b.state = None
    b.send({"t": "start", "draft": {"name": name, "tournament": True}})
    err = reply(b, ("error", "state"), 60)
    check(err["t"] == "error" and "over" in err.get("message", ""), f"no more games once it's over ({err.get('message')!r})")

    b.send({"t": "draftList"})
    lst = reply(b, ("draftList",))["drafts"]
    mine = next((d for d in lst if d["name"] == name), None)
    check(mine is not None and mine["saved"] and mine["set"] == "Dominaria" and mine["tournament"]["finished"]
          and mine["tournament"]["place"] == me["place"], f"the saved drafts list has it, finished ({mine and mine['tournament']})")
    check(lst and lst[0]["name"] == name, "newest first")
    b.send({"t": "draftOpen", "name": name})
    o = reply(b, ("draftDone", "draftError"))
    deck = o.get("deck") or {}
    check(o["t"] == "draftDone" and o["landSet"] == done["landSet"] and len(o["drafters"]) == 7, "a saved draft opens again")
    check(len(deck.get("main", [])) + sum(deck.get("basics", {}).values()) == 40 and sorted(names(deck.get("main", []))) == sorted(names(sug["main"])),
          f"with my saved deck ({len(deck.get('main', []))} spells, basics {deck.get('basics')})")
    check(sorted(names(o["pool"])) == sorted(names(done["pool"])), "and the pool as drafted (no basic lands added by the deck)")
    return b


def run_app(name, after, **hooks):
    """Runs the app with draft hooks until its picture is taken; returns the draft dump."""
    exe = os.environ.get("DEMONSTRATE_APP") or f"{ROOT}/app/.build/release/Demonstrate"
    dump, png = f"{OUT}/{name}.json", f"{OUT}/{name}.png"
    for f in (dump, png):
        if os.path.exists(f): os.remove(f)
    env = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_DRAFT_DUMP=dump, DEMONSTRATE_SNAPSHOT=png,
               DEMONSTRATE_SNAPSHOT_AFTER=str(after), **hooks)
    if os.environ.get("BRIDGE_CLASSPATH"):
        cp = f"{OUT}/run.classpath"
        open(cp, "w").write(os.environ["BRIDGE_CLASSPATH"])
        env["DEMONSTRATE_CLASSPATH"] = cp
    subprocess.run([exe], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=after + 60)
    check(os.path.exists(png), f"a picture: build/draft_test/{name}.png")
    return json.load(open(dump)) if os.path.exists(dump) else {}


def app():
    print("app")
    d = run_app("chooser", 28, DEMONSTRATE_DRAFT="chooser")
    check(d.get("status") == "lobby" and d.get("sets", 0) > 100 and d.get("cubes", 0) > 50,
          f"the lobby's Booster Draft list: {d.get('sets')} sets, {d.get('cubes')} cubes")
    check(d.get("choice") and d.get("choice") == d.get("firstSet"), f"the newest set is chosen to begin with ({d.get('choice')})")
    d = run_app("pick", 40, DEMONSTRATE_DRAFT=f"set:{SET}", DEMONSTRATE_DRAFT_SEED="11", DEMONSTRATE_DRAFT_PICKS="4")
    p = d.get("pack", {})
    check(d.get("status") == "drafting" and p.get("pack") == 1 and p.get("pick") == 5 and len(p.get("cards", [])) == 11 and len(p.get("picks", [])) == 4,
          f"the pick screen four picks in: pack {p.get('pack')}, pick {p.get('pick')}, {len(p.get('cards', []))} cards, picks {p.get('picks')}")
    d = run_app("deck", 60, DEMONSTRATE_DRAFT=f"set:{SET}", DEMONSTRATE_DRAFT_SEED="11", DEMONSTRATE_DRAFT_PICKS="all",
                DEMONSTRATE_DRAFT_SAVE="1")
    done = d.get("done", {})
    forget(done)
    check(len(done.get("pool", [])) == 45 and len(done.get("drafters", [])) == 7 and all(x["cards"] >= 40 for x in done.get("drafters", [])),
          f"a draft to the end: {len(done.get('pool', []))} picks, {len(done.get('drafters', []))} AI decks ({done.get('name')})")
    sug, saved = d.get("suggestion", {}), d.get("saved", {})
    check(len(sug.get("main", [])) + sum(sug.get("basics", {}).values()) == 40,
          f"the deck builder opens on Forge's suggestion ({sug.get('colors')}, basics {sug.get('basics')})")
    check(saved.get("ok") and saved.get("cards") == 40, f"and saves it from the screen ({saved.get('message')!r})")

    # a draft game from the deck builder: one opponent at 20 life, conceded, back to the deck
    script = f"{OUT}/game.jsonl"
    state = f"{OUT}/game-state.json"
    if os.path.exists(state): os.remove(state)
    open(script, "w").write("\n".join(json.dumps(x) for x in [
        {"dump": state}, {"snapshot": f"{OUT}/game.png"}, {"send": {"t": "concede"}}, {"sleep": 3},
        {"snapshot": f"{OUT}/game-over.png"}, {"back": True}, {"sleep": 3}]) + "\n")
    d = run_app("back-to-deck", 85, DEMONSTRATE_DRAFT=f"set:{SET}", DEMONSTRATE_DRAFT_SEED="11", DEMONSTRATE_DRAFT_PICKS="all",
                DEMONSTRATE_DRAFT_PLAY="2", DEMONSTRATE_SCRIPT=script)
    forget(d.get("done", {}))
    g = json.load(open(state)) if os.path.exists(state) else {}
    players = g.get("players", [])
    drafter = (d.get("done", {}).get("drafters") or [{}, {}])[1].get("name")
    # the picture is taken a few plays in (the AI may have gained life by then); exactly 20 is checked in "game"
    check(len(players) == 2 and all(15 <= p["life"] <= 25 for p in players) and players[1]["name"] == drafter,
          f"Play starts a game against the drafter in seat 2, at about 20 life ({[(p['name'], p['life']) for p in players]})")
    check(os.path.exists(f"{OUT}/game.png") and os.path.exists(f"{OUT}/game-over.png"), "pictures of the game and its end")
    check(d.get("status") == "drafting" and d.get("saved", {}).get("ok"), f"after the game: back at the deck, still saved ({d.get('status')})")

    # a whole tournament from the deck builder (each game conceded), then the lobby's saved drafts and the draft again
    d = run_app("tournament", 120, DEMONSTRATE_DRAFT=f"set:{SET}", DEMONSTRATE_DRAFT_SEED="11", DEMONSTRATE_DRAFT_PICKS="all",
                DEMONSTRATE_DRAFT_TOURNAMENT="all")
    t, played = d.get("tournament", {}), d.get("done", {})
    check(d.get("status") == "drafting" and d.get("screen") == "tournament" and t.get("finished") and t.get("round") == 3
          and len(t.get("standings", [])) == 8, f"three rounds played to the end screen ({t.get('standings')})")
    check(t.get("me", {}).get("losses") == 3 and t.get("me", {}).get("place") == 8, f"three conceded games: last ({t.get('me')})")
    try:
        d = run_app("your-drafts", 25, DEMONSTRATE_DRAFT="chooser", DEMONSTRATE_DRAFT_TAB="saved")
        drafts = d.get("drafts", [])
        check(drafts and drafts[0]["name"] == played.get("name") and "Tournament over: 8th place" in drafts[0]["status"],
              f"the lobby lists it under Your drafts ({drafts[:1]})")
        d = run_app("reopened", 30, DEMONSTRATE_DRAFT="open:latest")
        check(d.get("status") == "drafting" and d.get("screen") == "tournament" and d.get("tournament", {}).get("finished")
              and d.get("openedDeck") == 40 and d.get("build", {}).get("saved"),
              f"opened again: its results, and my deck as saved ({d.get('openedDeck')} cards)")
    finally:
        forget(played)


if __name__ == "__main__":
    main(sys.argv[1:] or ["sets", "draft", "seed", "deck", "game", "tournament", "cube", "mycube", "errors", "app"])
