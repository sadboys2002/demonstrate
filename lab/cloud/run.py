#!/usr/bin/env python3
"""The AI lab without its dashboard, for machines that come and go (GitHub Actions, a cloud container).

    run.py plan REQUEST.json                    the shards of a request, as a GitHub Actions matrix
    run.py play REQUEST.json NAME SHARD -o DIR  play one shard; writes DIR/NAME-SHARD.json
    run.py report FILE.json ...                 add the shards up

A request is {"experiments": [{"name", "lineup": ["Default:broad", "Default:max"], "games", "shards", "pool", "seed",
"timeScale", "timeout"}]}. Two seats play one on one, four a full table. "pool" is "b3" (the stopgap bracket 3 pool that
can be rebuilt from this repository: the B3 decks in decks/ and the precons with one to three Game Changers), "precons"
or "all". Each shard has its own seed and plays whole deals, one game at a time: the AI's look-ahead is limited by the
clock, so games that share a machine think less. "timeScale" multiplies those limits, to give a slower machine as many
look-ahead samples a turn as the Mac. "deals" names a file in lab/cloud/deals with the decks and seed of every deal, to
play an earlier experiment's deals again; the shards share them out in order. With "dealPerGame": true every game has a deal of
its own there instead of one deal for each rotation: for a lineup of the same AI in every seat, where the decks are compared.
A deal's "test" is the seat whose deck is followed; the report counts its wins. Results of different time scales or machines are not added up."""
import argparse, glob, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server

ENDED = ("ok", "draw", "timeout", "error", "crash")


def experiments(path):
    out = {}
    for e in json.load(open(path))["experiments"]:
        e = {"shards": 1, "pool": "b3", "seed": 1, "timeScale": 1, "timeout": 900, **e}
        if e["name"] in out or not e["name"].replace("-", "").isalnum():
            raise SystemExit(f"experiment names are unique, letters, digits and -: {e['name']}")
        seats = len(e["lineup"])
        if e["games"] % (seats * e["shards"]):
            raise SystemExit(f"{e['name']}: games must divide into whole deals of {seats} in {e['shards']} shards")
        out[e["name"]] = e
    return out


def pool(name):
    precons = sorted(f[:-4] for f in os.listdir(server.PRECON_DIR) if f.endswith(".dck"))
    b3 = sorted(glob.glob(os.path.join(server.ROOT, "decks", "*[[]B3[]].dck")))
    if name == "b3":
        return b3 + [p for p in precons if 1 <= len(server.game_changers(p)) <= 3]
    if name == "precons":
        return precons
    if name == "all":
        return sorted(glob.glob(os.path.join(server.ROOT, "decks", "*.dck"))) + precons
    raise SystemExit(f"unknown pool {name}")


def listed(e):
    return json.load(open(os.path.join(server.LAB, "cloud", "deals", e["deals"])))


class DealtLab(server.Lab):
    """Plays the deals it is given instead of drawing them."""
    dealt = None
    per_game = False
    slot = 0

    def next_game(self):
        g = super().next_game()
        if g:
            self.slot = g[1]
        return g

    def deal(self, exp, deal, n):
        if self.dealt is None:
            return super().deal(exp, deal, n)
        d = self.dealt[self.slot if self.per_game else deal]
        local = os.path.join(server.ROOT, "decks", "{}.dck")
        return [local.format(x) if os.path.exists(local.format(x)) else x for x in d["decks"]], d["seed"]


def play(e, shard, out):
    os.makedirs(server.RUN, exist_ok=True)
    lab = DealtLab(server.DB(os.path.join(server.RUN, f"cloud-{e['name']}-{shard}.db")), 2560, float(e["timeScale"]))
    lineup = [dict(zip(("profile", "search"), s.split(":"))) for s in e["lineup"]]
    deals = e["games"] // len(lineup) // e["shards"]
    if "deals" in e:
        lab.per_game = bool(e.get("dealPerGame"))
        n = deals * len(lineup) if lab.per_game else deals
        lab.dealt = listed(e)[shard * n:(shard + 1) * n]
        if len(lab.dealt) != n:
            raise SystemExit(f"{e['deals']} has too few deals for {e['games']} games")
    if not lab.db.one("SELECT id FROM experiments"):   # else carry on where a stopped run left off
        lab.create_experiment({"name": e["name"], "lineup": lineup, "deals": deals, "seed": e["seed"] * 1000 + shard,
                               "timeout": e["timeout"], "decks": pool(e["pool"])})
    lab.set_target(1)
    said = 0
    try:
        while True:
            time.sleep(2)
            games = lab.db.q("SELECT * FROM games WHERE status!='running' ORDER BY slot")
            for g in games[said:]:
                print(f"game {len(games)}/{deals * len(lineup)}: {g['status']}, {g['turns']} turns, {(g['ms'] or 0) / 1000:.0f} s", flush=True)
            if len(games) != said:
                rows = write(e, shard, games, out)
                for r in rows[said:]:   # the whole result in the log too, where it can be read without the artifact
                    print("RESULT " + json.dumps({"exp": e["name"], **r}), flush=True)
                    if r["status"] != "ok":   # how it ended, to look into: a rerun of the seed plays differently
                        log = os.path.join(server.LOG_DIR, f"{next(g['id'] for g in games if g['slot'] == r['slot'])}.log")
                        if os.path.exists(log):
                            print("".join(open(log, encoding="utf-8").readlines()[-60:]), flush=True)
                said = len(games)
            if lab.db.one("SELECT id FROM experiments WHERE status='done'"):
                print(report([os.path.join(out, f"{e['name']}-{shard}.json")]), flush=True)
                return
            if lab.alert:
                raise SystemExit(lab.alert)
    finally:
        with lab.lock:
            for w in lab.workers.values():
                w.retire = True
                w.kill()


def write(e, shard, games, out):
    rows = []
    for g in games:
        d = json.loads(g["detail"] or "{}")
        n = len(e["lineup"])
        specs = [e["lineup"][(s + g["rot"]) % n] for s in range(n)]
        rows.append({"shard": shard, "slot": g["slot"], "seed": g["seed"], "decks": [server.deck_name(x) for x in json.loads(g["decks"])],
                     "specs": specs, "status": g["status"], "winner": g["winner"], "turns": g["turns"], "ms": g["ms"],
                     "error": d.get("error"), "mcFailures": d.get("mcFailures"), "seats": d.get("seats") or []})
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "part.tmp")
    with open(tmp, "w") as f:
        json.dump({"experiment": e, "shard": shard, "engine": server.engine_fingerprint(), "games": rows}, f)
    os.replace(tmp, os.path.join(out, f"{e['name']}-{shard}.json"))
    return rows


def report(files):
    """One line per experiment and AI, then every game that did not end normally."""
    groups = {}
    for f in files:
        d = json.load(open(f))
        groups.setdefault((d["experiment"]["name"], d["engine"]), (d["experiment"], []))[1].extend(d["games"])
    lines = []
    for (name, engine), (e, games) in sorted(groups.items()):
        count = {s: sum(g["status"] == s for g in games) for s in ENDED}
        ok = [g for g in games if g["status"] == "ok"]
        lines.append(f"{name}: {len(games)} of {e['games']} games, " + ", ".join(f"{n} {s}" for s, n in count.items() if n)
                     + f"; time scale {e['timeScale']}, engine {engine}"
                     + (f"; {sum(g['turns'] for g in ok) / len(ok):.0f} turns, {sum(g['ms'] for g in ok) / len(ok) / 1000:.0f} s a game, "
                        f"{sum(x['rollouts'] for g in ok for x in g['seats']) / sum(g['turns'] for g in ok):.1f} samples a turn" if ok else ""))
        for spec in dict.fromkeys(e["lineup"]):
            seats = [(g, i) for g in ok for i, s in enumerate(g["specs"]) if s == spec]
            wins = sum(g["winner"] == i for g, i in seats)
            own = sum(g["seats"][i]["ownTurns"] for g, i in seats)
            if not own:
                continue
            lo, hi = server.wilson(wins, len(seats))
            lines.append(f"  {spec}: won {wins} of {len(seats)} ({wins / len(seats):.0%}, 95% range {lo:.0%} to {hi:.0%}; even is {1 / len(e['lineup']):.0%}), "
                         f"{sum(g['seats'][i]['turnMs'] for g, i in seats) / own / 1000:.2f} s and "
                         f"{sum(g['seats'][i]['rollouts'] for g, i in seats) / own:.1f} samples an own turn")
        tested = {d["seed"]: d["test"] for d in listed(e) if "test" in d} if "deals" in e else {}
        followed = [g for g in ok if g["seed"] in tested]
        if followed:
            wins = sum(g["winner"] == tested[g["seed"]] for g in followed)
            lo, hi = server.wilson(wins, len(followed))
            lines.append(f"  the deck followed: won {wins} of {len(followed)} ({wins / len(followed):.0%}, 95% range {lo:.0%} to {hi:.0%})")
        for g in games:
            if g["status"] not in ("ok", "draw"):
                lines.append(f"  {g['status'].upper()} shard {g['shard']} game {g['slot']} seed {g['seed']}, turn {g['turns']}, {' / '.join(g['decks'])}: {g['error'] or ''}")
        failures = sum(g["mcFailures"] or 0 for g in games)
        if failures:
            lines.append(f"  look-ahead errors: {failures}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan").add_argument("request")
    p = sub.add_parser("play")
    p.add_argument("request"); p.add_argument("name"); p.add_argument("shard", type=int); p.add_argument("-o", "--out", default=os.path.join(server.RUN, "cloud"))
    sub.add_parser("report").add_argument("files", nargs="+")
    a = ap.parse_args()
    if a.cmd == "plan":
        print(json.dumps({"include": [{"name": e["name"], "shard": s} for e in experiments(a.request).values() for s in range(e["shards"])]}))
    elif a.cmd == "play":
        play(experiments(a.request)[a.name], a.shard, a.out)
    else:
        print(report(a.files))


if __name__ == "__main__":
    main()
