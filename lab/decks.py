#!/usr/bin/env python3
"""Turns decklists exported by hand (Moxfield, Archidekt, EDHREC, MTGO, Arena or plain text) into the lab's bracket
pools. EDHREC's and Archidekt's terms bar scripted fetching, so nothing here fetches: Ethan saves each list from the
site's own export button into a folder per bracket, and this checks it and writes a .dck into lab/run/decks/b2, b3
or b4.

    lab/decks.py                       reads ~/Documents/Demonstrate decklists/b2, b3, b4
    lab/decks.py INBOX [--out DIR]     another inbox; --out writes the pools elsewhere (for a trial)
    lab/decks.py --again               imports lists again that are already in a pool

In the inbox, one list per file (.txt, .dck, .dek), named as the deck should be. A first line that is a web address
is kept as the deck's source and left out of the list.

Each list goes through the app's importer (DeckImport, through the bridge: commander, 100 cards, colour identity,
singleton, banned cards, Game Changers), and is refused when:
  - the importer reports an error (no commander, a card Forge doesn't know), or a warning other than Game Changers
    (count, identity, singleton, banned, partners): the AI plays decks as built, never a patched copy;
  - its Game Changers don't fit the bracket: none in bracket 2, at most three in bracket 3.
A deck whose commander is one Ethan plays against is marked "table" in lab/run/decks/sources.json, any other
"edhrec"; lab/run/decks/provenance.json keeps each deck's source address, file, date and Game Changers.
"""
import argparse, json, os, sys, time
LAB = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(LAB)
sys.path.insert(0, os.path.join(ROOT, "bridge"))

INBOX = os.path.expanduser("~/Documents/Demonstrate decklists")
BRACKETS = {"b2": 0, "b3": 3, "b4": None}  # the most Game Changers a bracket allows (None: any)
# The commanders Ethan plays against (2026-12-20). A double-faced commander matches by its front face.
TABLE = ["Karazikar, the Eye Tyrant", "Minn, Wily Illusionist", "Xanathar, Guild Kingpin", "Volo, Guide to Monsters",
         "Miles Morales", "Fire Lord Zuko", "Avatar Aang", "The Wise Mothman", "Ezio Auditore da Firenze",
         "Atraxa, Praetors' Voice", "Pantlaza, Sun-Favored", "Tyvar, the Pummeler", "Sephiroth, Fabled SOLDIER"]
ALLOWED_WARNINGS = {"gameChangers"}


def front(name):
    return name.split(" // ")[0].strip().lower()


def call(b, msg, reply, timeout=120):
    b.send(msg)
    end = time.time() + timeout
    while time.time() < end:
        m = b.pump(0.5)
        if m and m["t"] == reply:
            return m
    raise SystemExit(f"the bridge sent no {reply} for {msg['t']}")


def read_list(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    lines = text.splitlines()
    source = ""
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and lines[0].strip().lower().startswith(("http://", "https://")):
        source = lines.pop(0).strip()
    return "\n".join(lines) + "\n", source


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inbox", nargs="?", default=INBOX)
    ap.add_argument("--out", default=os.path.join(LAB, "run", "decks"))
    ap.add_argument("--again", action="store_true")
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    table = {front(n) for n in TABLE}
    sources_file, prov_file = os.path.join(out, "sources.json"), os.path.join(out, "provenance.json")
    sources = json.load(open(sources_file)) if os.path.exists(sources_file) else {}
    prov = json.load(open(prov_file)) if os.path.exists(prov_file) else {}
    os.makedirs(os.path.join(out, "_bridge"), exist_ok=True)
    os.environ.setdefault("BRIDGE_STDERR", os.path.join(out, "_bridge", "bridge.stderr"))
    from combat_test import Bridge  # the bridge test helper: starts demonstrate.bridge.Main and reads its replies

    accepted, refused = [], []
    for bracket, most in BRACKETS.items():
        folder = os.path.join(args.inbox, bracket)
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith((".txt", ".dck", ".dek"))) if os.path.isdir(folder) else []
        if not files:
            continue
        dest = os.path.join(out, bracket)
        os.makedirs(dest, exist_ok=True)
        os.environ["DEMONSTRATE_MY_DECKS"] = dest  # where importSave writes, for this bracket's bridge
        b = Bridge()
        try:
            for f in files:
                name = os.path.splitext(f)[0]
                if not args.again and os.path.exists(os.path.join(dest, name + ".dck")):
                    print(f"  {bracket} {name}: already in the pool (--again to import it again)")
                    continue
                text, source = read_list(os.path.join(folder, f))
                m = call(b, {"t": "importCheck", "id": 1, "text": text}, "deckCheck")
                why = [f"{c['kind']}: {c['text']} {', '.join(c['cards'][:4])}" for c in m["errors"]]
                why += [f"{c['kind']}: {c['text']} {', '.join(c['cards'][:4])}" for c in m["warnings"] if c["kind"] not in ALLOWED_WARNINGS]
                gc = next((c["cards"] for c in m["warnings"] if c["kind"] == "gameChangers"), [])
                if most is not None and len(gc) > most:
                    why.append(f"{len(gc)} Game Changers, bracket {bracket[1]} allows {most}: {', '.join(gc)}")
                if why:
                    refused.append((bracket, name, why))
                    continue
                s = call(b, {"t": "importSave", "text": text, "name": name, "replace": True}, "deckSaved")
                if not s.get("ok"):
                    refused.append((bracket, name, [s.get("message", "could not save")]))
                    continue
                file = os.path.basename(s["path"])
                commanders = m["commanders"]
                sources[file] = "table" if any(front(c) in table for c in commanders) else "edhrec"
                prov[file] = {"bracket": int(bracket[1]), "from": f, "source": source, "commanders": commanders,
                              "gameChangers": gc, "imported": time.strftime("%Y-%m-%d"),
                              "aiWarnings": next((c["cards"] for c in m["info"] if c["kind"] == "ai"), [])}
                accepted.append((bracket, file, sources[file], len(gc)))
        finally:
            b.send({"t": "quit"})
            try:
                b.proc.wait(timeout=10)
            except Exception:
                b.proc.kill()
    json.dump(sources, open(sources_file, "w"), indent=1, sort_keys=True)
    json.dump(prov, open(prov_file, "w"), indent=1, sort_keys=True)
    for bracket, file, src, n in accepted:
        print(f"  added  {bracket} {file} ({src}, {n} Game Changers)")
    for bracket, name, why in refused:
        print(f"  REFUSED {bracket} {name}")
        for w in why:
            print(f"           {w[:160]}")
    print(f"{len(accepted)} added, {len(refused)} refused")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
