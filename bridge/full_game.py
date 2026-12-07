#!/usr/bin/env python3
"""Plays one whole real game through the bridge: four random precons picked by the seed, a human who only
passes, three AIs that play it out. usage: full_game.py SEED OUTDIR
Writes OUTDIR/gSEED.result (one line), .log (the game log) and .stderr (the engine log; count
"rollout failed" and "Couldn't map" there to see whether the AI's look-ahead broke)."""
import sys, os, time, random
seed = int(sys.argv[1]); out = sys.argv[2]
os.environ["BRIDGE_STDERR"] = f"{out}/g{seed}.stderr"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from combat_test import Bridge
b = Bridge()
while True:
    m = b.pump(90)
    if m and m["t"] == "ready": break
d = random.Random(seed).sample(m["decks"], 4)
b.send({"t": "start", "human": d[0], "ai": d[1:4], "seed": seed})
logf = open(f"{out}/g{seed}.log", "w")
t0 = time.time(); last = 0; over = None; turn = 0; lastmsg = time.time(); stall = None
while time.time() - t0 < 900:
    m = b.pump(0.3)
    if m: lastmsg = time.time()
    elif time.time() - lastmsg > 45 and b.state:
        import json
        s = b.state; stall = json.dumps({'prompt': s['prompt'], 'stack': s['stack'], 'phase': s['phase'], 'active': s['activePlayer'], 'me': s['me'], 'prio': [p['name'] for p in s['players'] if p['hasPriority']], 'asks': b.asks[-2:]})[:3000]; break
    if m and m["t"] == "state":
        for e in m["log"]: logf.write(f"{int(time.time()-t0)} {m['turn']} {e['type']}: {e['text']}\n")
    if m and m["t"] == "gameOver": over = m; break
    if m and m["t"] == "crash": logf.write("CRASH " + m["message"][:2000] + "\n")
    s = b.state
    if not s: continue
    turn = s["turn"]; p = s["prompt"]
    if time.time() - last < 0.25: continue
    if p["okEnabled"]:
        b.send({"t": "ok"}); last = time.time()
    elif p["selectablePlayers"]:
        b.send({"t": "player", "id": s["me"]}); last = time.time()
    else:
        ids = [i for i in p["selectableCards"] if i not in p["chosen"]]
        if ids: b.send({"t": "card", "id": ids[0]}); last = time.time()
        elif p["cancelEnabled"] and not s["prompt"]["selectableStack"] and "pay" in p["message"].lower(): b.send({"t": "cancel"}); last = time.time()
logf.close()
with open(f"{out}/g{seed}.result", "w") as f:
    f.write(f"seed {seed} | {'over' if over else ('STALL ' + stall if stall else 'TIMEOUT')} winner {over and over.get('winner')} | turn {turn} | {int(time.time()-t0)}s | decks {d}\n")
b.proc.kill(); os._exit(0)
