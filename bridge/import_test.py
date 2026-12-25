#!/usr/bin/env python3
"""Deck import through the bridge (DeckImport.java): sample lists in each format a user is likely to paste, what is
recognized in each, the errors and warnings, saving, replacing, renaming, the "myDecks" reload, and a game started
with each saved deck in the human's seat (and once in an AI seat). "app" then drives the built app with its test
hooks: the import sheet's check of a list with errors, and a Moxfield list pasted, saved, listed under "My decks"
in the lobby and played, without a restart.

Saved decks go to a folder of the test's own (build/import_test/decks, by DEMONSTRATE_MY_DECKS), never to the user's.
usage: import_test.py [list names... | manage | app]   (default: all)
The app is app/.build/release/Demonstrate (./run.sh builds it), or DEMONSTRATE_APP."""
import json, os, shutil, subprocess, sys, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = f"{ROOT}/build/import_test"
os.makedirs(OUT, exist_ok=True)
os.environ.setdefault("BRIDGE_STDERR", f"{OUT}/bridge.stderr")
MY = os.environ.setdefault("DEMONSTRATE_MY_DECKS", f"{OUT}/decks")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge, check


def lines(*parts):
    return "\n".join(parts) + "\n"


# Each list: its text, the commanders it should come out with, the card count, the error and warning kinds
# expected (exactly), and the information kinds that must be there. "pick" chooses commanders when the list
# does not say. "play": start a game with it.
LISTS = {
    # Moxfield's text export: set codes, collector numbers, *F* foil and *E* etched, the commanders in a block
    # of their own at the end; Arcane Signet with a set code Forge does not have.
    "moxfield": dict(text=lines(
        "1 Sol Ring (C21) 263 *F*", "1 Command Tower (CMR) 350 *E*", "1 Arcane Signet (ZZZ) 999",
        "24 Forest (ZNR) 280", "24 Island (ZNR) 268", "24 Plains (ZNR) 266", "23 Swamp (ZNR) 272",
        "", "1 Thrasios, Triton Hero (C16) 46", "1 Tymna the Weaver (C16) 48 *F*"),
        commanders={"Thrasios, Triton Hero", "Tymna the Weaver"}, cards=100, errors=set(), warnings=set(),
        info={"printing"}, play=True),
    # Arena (and Moxfield's "for Arena"): About / Name, Commander / Companion / Deck headings; "any number" cards
    # are no duplicate
    "arena_companion": dict(text=lines(
        "About", "Name Anowon Even", "", "Commander", "1 Anowon, the Ruin Thief (ZNR) 214", "", "Companion", "1 Gyruda, Doom of Depths (IKO) 221", "",
        "Deck", "10 Persistent Petitioners (RNA) 44", "39 Island (ZNR) 268", "50 Swamp (ZNR) 272"),
        commanders={"Anowon, the Ruin Thief"}, companion={"Gyruda, Doom of Depths"}, cards=100, errors=set(),
        warnings=set(), info={"companion"}, name="Anowon Even", play=True),
    # Archidekt: "1x", lower-case set codes, categories in brackets, the commander and a Background as
    # [Commander{top}], a maybeboard card left out, tags between carets
    "archidekt_background": dict(text=lines(
        "1x Wilson, Refined Grizzly (clb) 254 [Commander{top}]", "1x Raised by Giants (clb) 250 [Commander{top}]",
        "1x Sol Ring (c21) 263 [Ramp]", "1x Cultivate (m21) 177 [Ramp,Land Fetch] ^Have,#37ff00^",
        "96x Forest (clb) 470 [Land]", "1x Doom Blade (m10) 92 [Maybeboard{noDeck}{noPrice}]"),
        commanders={"Wilson, Refined Grizzly", "Raised by Giants"}, cards=100, errors=set(), warnings=set(),
        info={"leftOut"}, play=True),
    # plain text with "1x" and a *CMDR* marker: a "Friends forever" pair
    "plain_friends": dict(text=lines(
        "1x Dustin, Gadget Genius *CMDR*", "1x Max, the Daredevil *CMDR*", "1x Sol Ring",
        "25x Plains", "25x Island", "24x Mountain", "23x Forest"),
        commanders={"Dustin, Gadget Genius", "Max, the Daredevil"}, cards=100, errors=set(), warnings=set(), play=True),
    # MTGO: the commanders in the sideboard; the Doctor and Doctor's companion
    "mtgo_doctor": dict(text=lines(
        "1 Sol Ring", "33 Island", "32 Mountain", "32 Plains", "", "SIDEBOARD:", "1 The Tenth Doctor", "1 Rose Tyler"),
        commanders={"The Tenth Doctor", "Rose Tyler"}, cards=100, errors=set(), warnings=set(), play=True),
    # no commander in the list: the user picks one. An MDFC by its full name and by its back face, a split card
    # with a single slash
    "mdfc_split": dict(text=lines(
        "1 Valki, God of Lies // Tibalt, Cosmic Impostor", "1 Agadeem, the Undercrypt", "1 Claim/Fame", "1 Sol Ring",
        "48 Swamp", "48 Mountain"),
        commanders=set(), cards=100, errors={"commander"}, warnings=set(), candidates={"Valki, God of Lies"},
        recognized={"Valki, God of Lies", "Agadeem's Awakening", "Claim // Fame"},
        pick=["Valki, God of Lies"], picked_cards=100, play=True),
    # everything wrong at once: two names Forge does not know (one a typo), a banned card, a duplicate, cards
    # outside the color identity (Fire // Ice as well), a Game Changer, 99 cards counted; a misspelt card with no
    # count is listed as skipped
    "errors": dict(text=lines("Lightning Blot",
        "1 Krenko, Mob Boss *CMDR*", "1 Totally Fake Card", "1 Lightnig Bolt", "2 Lightning Bolt", "1 Mana Crypt",
        "1 Counterspell", "1 Fire // Ice", "1 Ancient Tomb", "92 Mountain"),
        commanders={"Krenko, Mob Boss"}, cards=99, errors={"unknown"}, warnings={"count", "singleton", "identity", "banned", "gameChangers"},
        info={"ignored"}, unknown={"Totally Fake Card", "Lightnig Bolt"}, suggest={"Lightnig Bolt": "Lightning Bolt"},
        identity={"Counterspell", "Fire // Ice"}),
    "count_101": dict(text=lines("Commander", "1 Krenko, Mob Boss", "Deck", "100 Mountain"),
                      commanders={"Krenko, Mob Boss"}, cards=101, errors=set(), warnings={"count"}, play=True),
    "count_99": dict(text=lines("Commander", "1 Krenko, Mob Boss", "Deck", "98 Mountain"),
                     commanders={"Krenko, Mob Boss"}, cards=99, errors=set(), warnings={"count"}, play=True),
}


def call(b, msg, reply, timeout=60):
    """Send a command and pump until the reply of that type comes."""
    b.send(msg)
    end = time.time() + timeout
    while time.time() < end:
        m = b.pump(0.5)
        if m and m["t"] == reply:
            return m
    raise SystemExit(f"no {reply} for {msg['t']}")


def after(b, reply, timeout=30):
    """The next message of that type (one sent unasked after another reply)."""
    end = time.time() + timeout
    while time.time() < end:
        m = b.pump(0.5)
        if m and m["t"] == reply:
            return m
    raise SystemExit(f"no {reply}")


def kinds(m, key):
    return {c["kind"] for c in m[key]}


def card_names(entries):
    """"2 Lightning Bolt" -> "Lightning Bolt" """
    out = set()
    for e in entries:
        head, _, rest = e.partition(" ")
        out.add(rest if head.isdigit() else e)
    return out


def all_listed(m):
    l = m["list"]
    return card_names(l["commanders"]) | card_names(l["main"]) | card_names(l["companion"])


def t_list(b, name, spec):
    print(f"== {name}")
    m = call(b, {"t": "importCheck", "id": 1, "text": spec["text"]}, "deckCheck")
    for k in ("errors", "warnings", "info"):
        for c in m[k]:
            print(f"   {k[:4]} {c['kind']}: {c['text'][:100]} {c['cards'][:5]}")
    check(set(m["commanders"]) == spec["commanders"], f"commanders {sorted(m['commanders'])}")
    check(m["cards"] == spec["cards"], f"{m['cards']} cards counted (with the commanders), {spec['cards']} expected")
    check(kinds(m, "errors") == spec["errors"], f"errors {sorted(kinds(m, 'errors'))}, expected {sorted(spec['errors'])}")
    check(kinds(m, "warnings") == spec["warnings"], f"warnings {sorted(kinds(m, 'warnings'))}, expected {sorted(spec['warnings'])}")
    for k in spec.get("info", ()):
        check(k in kinds(m, "info"), f"information says {k}")
    if "name" in spec:
        check(m["name"] == spec["name"], f"the deck's name from the list: {m['name']!r}")
    if "companion" in spec:
        check(set(m["list"]["companion"]) == spec["companion"], f"companion {m['list']['companion']}")
    if "recognized" in spec:
        check(spec["recognized"] <= all_listed(m), f"recognized {sorted(spec['recognized'] - all_listed(m)) or 'all of'} {sorted(spec['recognized'])}")
    if "unknown" in spec:
        u = next(c for c in m["errors"] if c["kind"] == "unknown")
        check(card_names(u["cards"]) == spec["unknown"], f"unknown names {u['cards']}")
        check("Forge's card database" in u["text"], "the unknown names are put down to Forge's card database first")
        for wrong, right in spec.get("suggest", {}).items():
            check(right in u["suggestions"].get(wrong, []), f"{wrong!r}: suggested {u['suggestions'].get(wrong)}")
    if "identity" in spec:
        w = next(c for c in m["warnings"] if c["kind"] == "identity")
        check({c.split(" (")[0] for c in w["cards"]} == spec["identity"], f"outside the identity: {w['cards']}")
    if "candidates" in spec:
        check(spec["candidates"] <= set(m["candidates"]), f"commander candidates {sorted(m['candidates'])}")
    commanders = None
    if "pick" in spec:
        m = call(b, {"t": "importCheck", "id": 2, "text": spec["text"], "commanders": spec["pick"]}, "deckCheck")
        check(m["commanders"] == spec["pick"] and not m["errors"] and m["cards"] == spec["picked_cards"],
              f"with {spec['pick']} picked: commanders {m['commanders']}, errors {sorted(kinds(m, 'errors'))}, {m['cards']} cards")
        commanders = spec["pick"]

    deck_name = f"Import test {name}"
    msg = {"t": "importSave", "text": spec["text"], "name": deck_name, "replace": True}
    if commanders:
        msg["commanders"] = commanders
    s = call(b, msg, "deckSaved")
    if m["errors"]:
        check(not s["ok"], f"saving is refused while there are errors ({s.get('message')})")
        return None
    check(s["ok"] and os.path.isfile(s.get("path", "")), f"saved as {s.get('path')}")
    mine = after(b, "myDecks")["decks"]
    check(any(d["path"] == s["path"] for d in mine), "the saved deck is in the My decks list at once")
    return s["path"] if spec.get("play") else None


def play(b, human, ai, expect_mine, seat=0):
    """Start a game and wait until it is under way: the deck's commanders in its player's command zone."""
    b.state = None
    b.send({"t": "start", "human": human, "ai": ai, "seed": 7})
    def going(s):
        if not any(p["id"] == s["me"] for p in s["players"]): return False   # the first snapshot can come before the players
        p = b.me() if seat == 0 else b.opp(seat - 1)
        return s["turn"] >= 1 and {c["name"] for c in p["commanders"]} == expect_mine
    try:
        b.wait(going, "the game to begin with the deck", 120, idle_ok=True)
        return True
    except SystemExit as ex:
        print("  ", ex)
        return False


def t_manage(b):
    print("== replace, rename, view, delete")
    base = LISTS["count_99"]["text"]
    s = call(b, {"t": "importSave", "text": base, "name": "Manage test"}, "deckSaved")
    check(s["ok"], "saved a new deck")
    after(b, "myDecks")
    again = call(b, {"t": "importSave", "text": base, "name": "Manage test"}, "deckSaved")
    check(not again["ok"] and "already" in again.get("message", ""), f"the same name again is refused without replace ({again.get('message')})")
    changed = base.replace("98 Mountain", "96 Mountain") + "1 Goblin Guide\n1 Shock\n"
    m = call(b, {"t": "importCheck", "id": 3, "text": changed, "name": "Manage test"}, "deckCheck")
    ch = m.get("changes") or {}
    check(m.get("exists") == s["path"], "the check says a deck by that name is saved")
    check(sorted(ch.get("added", [])) == ["Goblin Guide", "Shock"] and ch.get("removed") == ["2 Mountain"],
          f"what changes: added {ch.get('added')}, removed {ch.get('removed')}")
    r = call(b, {"t": "importSave", "text": changed, "name": "Manage test", "replace": True}, "deckSaved")
    check(r["ok"] and r.get("replaced") and r["changes"]["removed"] == ["2 Mountain"], "replacing says what changed")
    after(b, "myDecks")
    v = call(b, {"t": "deckView", "id": 4, "path": r["path"]}, "deckCheck")
    check("Goblin Guide" in v["list"]["main"] and v["commanders"] == ["Krenko, Mob Boss"] and v["cards"] == 99,
          f"viewing the saved deck: {v['cards']} cards, commanders {v['commanders']}")
    check(kinds(v, "warnings") == {"count"}, f"viewing shows its warnings ({sorted(kinds(v, 'warnings'))})")
    n = call(b, {"t": "deckRename", "path": r["path"], "name": "Manage test renamed"}, "deckSaved")
    check(n["ok"] and os.path.isfile(n["path"]) and not os.path.exists(r["path"]), f"renamed to {os.path.basename(n.get('path', ''))}")
    names = [d["name"] for d in after(b, "myDecks")["decks"]]
    check("Manage test renamed" in names and "Manage test" not in names, "the list has the new name only")
    clash = call(b, {"t": "deckRename", "path": n["path"], "name": "Import test count_101"}, "deckSaved")
    check(not clash["ok"], f"renaming onto another saved deck is refused ({clash.get('message')})")
    os.remove(n["path"])   # the app moves it to the Trash, then asks for the list again
    names = [d["name"] for d in call(b, {"t": "myDecks"}, "myDecks")["decks"]]
    check("Manage test renamed" not in names, "after a delete the list reloads without it")


def run_app(name, env, timeout=150):
    """Runs the app once with test hooks; returns its lobby dump (DEMONSTRATE_LOBBY_DUMP)."""
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    folder = f"{OUT}/app"
    dump = f"{folder}/{name}.json"
    if os.path.exists(dump): os.remove(dump)
    e = dict(os.environ, DEMONSTRATE_ROOT=ROOT, DEMONSTRATE_MY_DECKS=f"{folder}/decks", DEMONSTRATE_LOBBY_DUMP=dump,
             DEMONSTRATE_SNAPSHOT=f"{folder}/{name}.png", **env)
    if os.environ.get("BRIDGE_CLASSPATH"):   # the same bridge build as the rest of the test
        with open(f"{folder}/run.classpath", "w") as f: f.write(os.environ["BRIDGE_CLASSPATH"])
        e["DEMONSTRATE_CLASSPATH"] = f"{folder}/run.classpath"
    try:
        subprocess.run([app], env=e, timeout=timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        print("   the app did not quit after its snapshot")
    try:
        return json.load(open(dump))
    except (OSError, ValueError) as ex:
        print("   no lobby dump:", ex)
        return {}


def t_app():
    print("== the app: the import sheet, the My decks group, a game with the deck")
    app = os.environ.get("DEMONSTRATE_APP", f"{ROOT}/app/.build/release/Demonstrate")
    if not os.path.isfile(app):
        check(False, f"the app is built ({app}; ./run.sh builds it)"); return
    folder = f"{OUT}/app"
    shutil.rmtree(folder, ignore_errors=True); os.makedirs(f"{folder}/decks")
    with open(f"{folder}/errors.txt", "w") as f: f.write(LISTS["errors"]["text"])
    with open(f"{folder}/moxfield.txt", "w") as f: f.write(LISTS["moxfield"]["text"])

    # a list with errors: the sheet shows them and does not save
    d = run_app("errors", {"DEMONSTRATE_IMPORT": f"{folder}/errors.txt", "DEMONSTRATE_IMPORT_SAVE": "1", "DEMONSTRATE_SNAPSHOT_AFTER": "35"})
    c = d.get("check", {})
    check({e["kind"] for e in c.get("errors", [])} == {"unknown"} and {w["kind"] for w in c.get("warnings", [])} == LISTS["errors"]["warnings"],
          f"the import sheet's check: errors {[e['kind'] for e in c.get('errors', [])]}, warnings {[w['kind'] for w in c.get('warnings', [])]}")
    check("saved" not in d and not os.listdir(f"{folder}/decks"), "a list with errors is not saved")
    check(os.path.isfile(f"{folder}/errors.sheet.png"), "a picture of the import sheet: build/import_test/app/errors.sheet.png")

    # a clean Moxfield list: saved, in the lobby's first group at once, played in my seat
    d = run_app("moxfield", {"DEMONSTRATE_IMPORT": f"{folder}/moxfield.txt", "DEMONSTRATE_IMPORT_SAVE": "2", "DEMONSTRATE_SNAPSHOT_AFTER": "60"})
    groups = d.get("groups", [])
    check([g["title"] for g in groups] == ["My decks", "Test decks", "Precons"], f"the lobby's groups: {[g['title'] for g in groups]}")
    name = d.get("saved", {}).get("name")
    check(d.get("saved", {}).get("ok") and groups and name in groups[0]["decks"][0], f"saved as {name!r} and listed under My decks")
    mine = set(d.get("game", {}).get("myCommanders", []))
    check(mine == LISTS["moxfield"]["commanders"], f"a game began with the deck in my seat (my commanders: {sorted(mine)})")

    # opened again: the deck is still there, and the My decks sheet shows its list
    d = run_app("mydecks", {"DEMONSTRATE_MY_DECKS_SHEET": "1", "DEMONSTRATE_SNAPSHOT_AFTER": "30"})
    groups = d.get("groups", [])
    check(groups and groups[0]["title"] == "My decks" and len(groups[0]["decks"]) == 1, "the next start lists the deck under My decks")
    v = d.get("view", {})
    check(v.get("name") == name and v.get("cards") == 100 and v.get("warnings") == [], f"the My decks sheet shows it: {v}")


if __name__ == "__main__":
    want = sys.argv[1:] or list(LISTS) + ["manage", "app"]
    if want == ["app"]:
        t_app()
        print(f"{check.failed} failed")
        sys.exit(1 if check.failed else 0)
    threading.Timer(3600, lambda: (print("GLOBAL TIMEOUT"), sys.stdout.flush(), os._exit(2))).start()
    shutil.rmtree(MY, ignore_errors=True)
    os.makedirs(MY)
    b = Bridge()
    code = 0
    try:
        while True:
            m = b.pump(120)
            if m and m["t"] == "ready": break
        precons = m["decks"]
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "strong-precons.txt"), encoding="utf-8") as f:
            strong = [l.strip() for l in f if not l.startswith("#")]
        check(len(strong) >= 40 and m.get("strong") == strong and set(strong) <= set(precons),
              f"ready lists the strongest precons, every one a bundled deck ({len(m.get('strong') or [])} of {len(strong)})")
        check(m.get("mine") == [] and m.get("myDecksDir") == MY, "ready lists My decks, empty in the test's folder")
        saved = {}
        for name, spec in LISTS.items():
            if name in want:
                path = t_list(b, name, spec)
                if path: saved[name] = path
        for name, path in saved.items():
            spec = LISTS[name]
            mine = set(spec["pick"]) if "pick" in spec else spec["commanders"]
            check(play(b, path, precons[:3], mine), f"{name}: a game begins with the deck in my seat")
        if saved:
            name, path = next(iter(saved.items()))
            spec = LISTS[name]
            check(play(b, precons[0], [path] + precons[1:3], spec["commanders"], seat=1), f"{name}: a game begins with the deck in an AI seat")
        if "manage" in want:
            t_manage(b)
        b.proc.kill()
        if "app" in want:
            t_app()
    except SystemExit as ex:
        print(ex); code = 2
    print(f"{check.failed} failed"); sys.stdout.flush()
    b.proc.kill()
    os._exit(code or (1 if check.failed else 0))
