#!/usr/bin/env python3
"""Takes a 2x picture of every screen of the app, for the Reference page in Penpot (design/screens-upload.py).

It runs the app with its test hooks (DEMONSTRATE_SNAPSHOT, _SCRIPT, _MENU, _IMPORT, _PLANECHASE, _DRAFT, _DRAFT_TOURNAMENT); the
app's behaviour doesn't change. Each picture goes to build/screens/<name>.png, and build/screens/screens.json lists
them with a title, in order, with the build's version and the date.

usage: design/snap-screens.py [--app <binary>] [name ...]
  --app   the app to run (default app/.build/release/Demonstrate; build it first with `swift build -c release`)
  names   only these screens (default all); see SCREENS below
Takes about fifteen minutes for all of them. A picture is never of the loading screen: the app waits for the card pool. Test runs leave your settings and decks alone (Prefs.testRun)."""
import datetime, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build/screens")

# a fixed board: my turn 5, main phase, a few creatures each, cards in hand
BOARD = {"setup": [
    "turn=5", "activeplayer=p0", "activephase=MAIN1", "p0life=40", "p1life=31", "p2life=40", "p3life=12",
    "p0battlefield=Forest;Island;Plains;Swamp;Mountain;Command Tower;Sol Ring;Llanowar Elves;Serra Angel;"
    "Shivan Dragon;Sengir Vampire;Bloodbraid Elf",
    "p0hand=Swords to Plowshares;Dark Ritual;Giant Growth;Opt;Shock;Wrath of God;Cultivate",
    "p1battlefield=Island;Island;Grizzly Bears;Air Elemental", "p1hand=",
    "p2battlefield=Swamp;Mountain;Hill Giant", "p2hand=",
    "p3battlefield=Plains;Savannah Lions", "p3hand=",
    "p0library=" + ";".join(["Forest"] * 20), "p1library=" + ";".join(["Island"] * 20),
    "p2library=" + ";".join(["Swamp"] * 20), "p3library=" + ";".join(["Plains"] * 20)]}


def board(**changed):
    """The fixed board with some of its lines changed: board(p1life="1", p0hand="Flame Rift"). A board is always given
    whole: Forge can't apply one without the turn and the active player."""
    lines = dict(l.split("=", 1) for l in BOARD["setup"])
    lines.update(changed)
    return {"setup": [f"{k}={v}" for k, v in lines.items()]}


def game(*steps, tiles="art", start=BOARD):
    return [{"tiles": tiles}, start, {"sleep": 4}, *steps, {"quit": True}]


def snap(name):
    return {"snapshot": f"@{name}"}


# name, title, how: ("window", hooks, seconds) | ("script", hooks, steps) ; "@name" in a script is a picture's path
SCREENS = [
    ("menu", "Main menu", ("window", {"DEMONSTRATE_MENU": "main"}, 20)),
    ("menu-play", "Menu: Play", ("window", {"DEMONSTRATE_MENU": "play"}, 20)),
    ("lobby", "Menu: Play > Commander", ("window", {"DEMONSTRATE_MENU": "commander"}, 20)),
    ("menu-stats", "Menu: Stats", ("window", {"DEMONSTRATE_MENU": "stats"}, 20)),
    ("menu-manage", "Menu: Manage", ("window", {"DEMONSTRATE_MENU": "manage"}, 20)),
    ("my-decks", "Menu: Manage > Decks", ("window", {"DEMONSTRATE_MENU": "decks"}, 20)),
    ("menu-cubes", "Menu: Manage > Cubes", ("window", {"DEMONSTRATE_MENU": "cubes"}, 20)),
    ("menu-playmats", "Menu: Manage > Playmats", ("window", {"DEMONSTRATE_MENU": "playmats"}, 20)),
    ("menu-settings", "Menu: Settings", ("window", {"DEMONSTRATE_MENU": "settings"}, 20)),
    ("import", "Deck import", ("window", {"DEMONSTRATE_IMPORT": "@deck"}, 20)),
    ("import-warnings", "Deck import: warnings", ("window", {"DEMONSTRATE_IMPORT": "@warnings"}, 20)),
    ("game", "Game: main phase (illustrated cards)", ("script", {}, game(snap("game")))),
    ("game-scan", "Game: card scans", ("script", {}, game(snap("game-scan"), tiles="scan"))),
    ("game-text", "Game: text-only cards", ("script", {}, game(snap("game-text"), tiles="text"))),
    ("inspector", "Inspector and a hovered card", ("script", {}, game({"inspect": "Shivan Dragon", "of": 0},
                                                                      {"sleep": 1.5}, snap("inspector")))),
    ("combat", "Combat: declaring attackers", ("script", {}, game(
        {"ok": True}, {"sleep": 2}, {"card": "Serra Angel", "of": 0}, {"card": "Shivan Dragon", "of": 0},
        {"sleep": 1.5}, snap("combat")))),
    ("stack", "The stack: a spell waiting to resolve", ("script", {}, game(
        {"card": "Shock", "of": 0}, {"sleep": 1}, {"player": 3}, {"sleep": 1}, {"ok": True}, {"sleep": 1.5}, snap("stack"),
        {"ok": True}, {"sleep": 0.7}, snap("animation"), {"emote": "👋"}, {"sleep": 1}, snap("emote")))),
    ("animation", "Animation: life lost", None),     # taken by "stack"
    ("emote", "Emote", None),                        # taken by "stack"
    *[(f"ask-{k}", f"Question: {k}", ("script", {}, game({"ask": k}, {"sleep": 1.5}, snap(f"ask-{k}"))))
      for k in ("choose", "distribute", "order", "confirm", "input")],
    # I win: one spell takes the three opponents' last life
    ("game-over", "Game over", ("script", {}, game(
        {"card": "Flame Rift", "of": 0}, {"sleep": 1}, {"ok": True}, {"sleep": 1}, {"ok": True}, {"sleep": 3}, snap("game-over"),
        start=board(p1life="1", p2life="1", p3life="1", p0hand="Flame Rift")))),
    # I concede; the opponents have nothing to attack with, so their game is still going when the picture is taken
    ("eliminated", "Out of the game", ("script", {}, game(
        {"send": {"t": "concede"}}, {"sleep": 1.5}, snap("eliminated"),
        start=board(p1battlefield="Island;Island", p2battlefield="Swamp;Mountain", p3battlefield="Plains",
                    p1library=";".join(["Island"] * 60), p2library=";".join(["Swamp"] * 60), p3library=";".join(["Plains"] * 60))))),
    ("engine-error", "The engine hit an error", ("script", {}, game({"send": {"t": "crashTest"}}, {"sleep": 2}, snap("engine-error")))),
    ("planechase", "Planechase", ("script", {"DEMONSTRATE_PLANECHASE": "1"}, [{"sleep": 4}, snap("planechase"), {"quit": True}])),
    ("draft-lobby", "Menu: Play > Draft", ("window", {"DEMONSTRATE_DRAFT": "chooser"}, 28)),
    ("draft-pick", "Booster Draft: picking, four picks in", ("window", {
        "DEMONSTRATE_DRAFT": "set:DOM", "DEMONSTRATE_DRAFT_SEED": "11", "DEMONSTRATE_DRAFT_PICKS": "4"}, 40)),
    ("draft-deck", "Booster Draft: deck builder", ("window", {
        "DEMONSTRATE_DRAFT": "set:DOM", "DEMONSTRATE_DRAFT_SEED": "11", "DEMONSTRATE_DRAFT_PICKS": "all"}, 60)),
    ("tournament", "Booster Draft: tournament, round 1", ("window", {
        "DEMONSTRATE_DRAFT": "set:DOM", "DEMONSTRATE_DRAFT_SEED": "11", "DEMONSTRATE_DRAFT_PICKS": "all",
        "DEMONSTRATE_DRAFT_TOURNAMENT": "start"}, 75)),
    ("tournament-over", "Booster Draft: tournament, over", ("window", {
        "DEMONSTRATE_DRAFT": "set:DOM", "DEMONSTRATE_DRAFT_SEED": "11", "DEMONSTRATE_DRAFT_PICKS": "all",
        "DEMONSTRATE_DRAFT_TOURNAMENT": "all"}, 150)),
]


def main():
    args = sys.argv[1:]
    app = os.path.join(ROOT, "app/.build/release/Demonstrate")
    if args[:1] == ["--app"]:
        app, args = os.path.abspath(args[1]), args[2:]
    want = set(args)
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="screens-")
    decks = sorted(f for f in os.listdir(os.path.join(ROOT, "decks")) if f.endswith(".dck"))
    sub = {"@deck": os.path.join(ROOT, "decks", decks[0]), "@warnings": os.path.join(ROOT, "design/fixtures/import-warnings.txt")}
    base = dict(os.environ, DEMONSTRATE_ROOT=ROOT)
    for k in [k for k in base if k.startswith("DEMONSTRATE_") and k != "DEMONSTRATE_ROOT"]:
        del base[k]

    def path(name):
        return os.path.join(OUT, name + ".png")

    for name, title, how in SCREENS:
        if how is None or (want and name not in want):
            continue
        kind, hooks, extra = how
        env = dict(base, **{k: sub.get(v, v) for k, v in hooks.items()})
        dump = None
        if kind == "window":
            for f in (path(name), path(name)[:-4] + ".sheet.png"):
                if os.path.exists(f): os.remove(f)
            env.update(DEMONSTRATE_SNAPSHOT=path(name), DEMONSTRATE_SNAPSHOT_AFTER=str(extra))
            if "DEMONSTRATE_DRAFT" in hooks:
                dump = os.path.join(tmp, name + ".json")
                env["DEMONSTRATE_DRAFT_DUMP"] = dump
            timeout = extra + 60
        else:
            steps = [dict(s) for s in extra]
            for s in steps:
                if str(s.get("snapshot", "")).startswith("@"):
                    s["snapshot"] = path(s["snapshot"][1:])
                    if os.path.exists(s["snapshot"]): os.remove(s["snapshot"])
            script = os.path.join(tmp, name + ".jsonl")
            open(script, "w").write("\n".join(json.dumps(s, ensure_ascii=False) for s in steps))
            env.update(DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_SCRIPT=script)
            timeout = 180
        print(f"{name:13} ", end="", flush=True)
        try:
            subprocess.run([app], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            print("(timed out) ", end="")
        if dump and os.path.exists(dump):   # a draft run to the end is saved in Forge's draft folder: take it away
            f = json.load(open(dump)).get("done", {}).get("file")
            if f and os.path.isdir(f): shutil.rmtree(f)
            elif f and os.path.isfile(f): os.remove(f)
        print("ok" if os.path.exists(path(name)) else "NO PICTURE")

    # the list, in SCREENS order; a sheet (My Decks, import) is listed instead of the window behind it
    version = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    listed = []
    for name, title, _ in SCREENS:
        sheet = path(name)[:-4] + ".sheet.png"
        f = sheet if os.path.exists(sheet) else path(name)
        if os.path.exists(f):
            listed.append({"name": name, "title": title, "file": os.path.relpath(f, ROOT),
                           "taken": datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime("%Y-%m-%d")})
    json.dump({"version": version, "screens": listed}, open(os.path.join(OUT, "screens.json"), "w"), indent=2)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{len(listed)} pictures in {os.path.relpath(OUT, ROOT)}/ (screens.json lists them)")


if __name__ == "__main__":
    main()
