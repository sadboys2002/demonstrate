#!/usr/bin/env python3
"""Drives the bridge with a dumb auto-player: starts a 1v3 Commander game, presses OK on
every prompt and gives the default answer to every question. Proves the protocol end to end.
usage: smoke.py [max_turn] [seed]"""
import json, subprocess, sys, time, os, threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_TURN = int(sys.argv[1]) if len(sys.argv) > 1 else 6
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 7
cp = open(f"{ROOT}/bridge/build/run.classpath").read().strip()
proc = subprocess.Popen(
    [f"{ROOT}/tools/jdk/Contents/Home/bin/java", "-Xmx4g", "-cp", cp, "demonstrate.bridge.Main", "--assets", f"{ROOT}/engine/"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(f"{ROOT}/bridge/build/smoke.stderr", "w"), text=True, bufsize=1)

def send(o):
    proc.stdin.write(json.dumps(o) + "\n"); proc.stdin.flush()

threading.Timer(int(os.environ.get("SMOKE_TIMEOUT","600")), lambda: (print("TIMEOUT"), proc.kill())).start()
last_state = [None, 0.0]
def watchdog():
    while True:
        time.sleep(0.5)
        st, ts = last_state
        if st and st['prompt']['okEnabled'] and time.time() - ts > 2:
            print('   (idle 2s on same prompt; pressing OK again)', st['turn'], st['phase']); last_state[1] = time.time(); send({'t': 'ok'})
threading.Thread(target=watchdog, daemon=True).start()
tried = set(); t0 = time.time(); counts = {}; last_prompt = None; last_turn = 0; states = 0
for line in proc.stdout:
    m = json.loads(line); t = m["t"]; counts[t] = counts.get(t, 0) + 1
    if t == "ready":
        decks = m["decks"]
        print(f"ready in {time.time()-t0:.1f}s, {len(decks)} precons")
        pick = decks[:4] if len(sys.argv) <= 3 else sys.argv[3:7]
        print("decks:", pick)
        send({"t": "start", "human": pick[0], "ai": pick[1:4], "seed": SEED})
    elif t == "state":
        states += 1; last_state[0] = m; last_state[1] = time.time()
        if m["turn"] != last_turn:
            last_turn = m["turn"]
            ps = ", ".join(f'{p["name"]}:{p["life"]} (hand {p["handCount"]}, bf {len(p["battlefield"])})' for p in m["players"])
            print(f"turn {m['turn']} [{time.time()-t0:.0f}s] {ps}")
            if states and m["turn"] == 2:
                me = next(p for p in m["players"] if p["id"] == m["me"])
                print("  my hand:", [c["name"] for c in me["hand"]], "| commanders:", [c["name"] for c in me["commanders"]])
        for e in m["log"]:
            if e["type"] in ("STACK_ADD", "LAND", "COMBAT", "GAME_OUTCOME") and (m["turn"] <= 3 or (os.environ.get("SMOKE_PLAY") and e["text"].startswith("You"))):
                print("   log:", e["text"][:140].replace("\n", " "))
        if m["turn"] > MAX_TURN:
            print("reached max turn; conceding"); send({"t": "concede"}); MAX_TURN = 10**9
        if os.environ.get('SMOKE_DEBUG'): print('   state', m['turn'], m['phase'], 'active', m['activePlayer'], 'prompt', {k:v for k,v in m['prompt'].items() if v not in ([],'')}, 'stack', [x['sourceName'] for x in m['stack']], 'lastlog', [e['text'][:70] for e in m['log'][-2:]])
        p = m["prompt"]
        key = (m["turn"], m["phase"], p["message"], p["okEnabled"], len(m["stack"]), m["logSize"], tuple(p["chosen"]), tuple(p["selectableCards"]))
        if key != last_prompt:
            last_prompt = key
            me_p = next((x for x in m["players"] if x["id"] == m["me"]), None)
            playable = [c for c in (me_p["hand"] + me_p["command"] if me_p else []) if c["id"] in p["actionableCards"] and (m["turn"], c["id"]) not in tried]
            if os.environ.get("SMOKE_PLAY") and playable and m["activePlayer"] == m["me"] and not m["stack"]:
                c = playable[0]; tried.add((m["turn"], c["id"])); print(f"   >> turn {m['turn']} {m['phase']}: I play {c['name']}"); send({"t": "card", "id": c["id"]})
            elif p["okEnabled"]: send({"t": "ok"})
            elif p["selectablePlayers"]: send({"t": "player", "id": m["me"] if m["me"] in p["selectablePlayers"] else p["selectablePlayers"][0]})
            elif [c for c in p["selectableCards"] if c not in p["chosen"]]: send({"t": "card", "id": [c for c in p["selectableCards"] if c not in p["chosen"]][0]})
            elif p["cancelEnabled"] and p["message"]: send({"t": "cancel"})
    elif t == "ask":
        k = m["kind"]
        if states < 400: print(f"   ask {k}: {m.get('title')!r} {m.get('message','')!r} items={len(m.get('items',[]))} opts={m.get('options')}")
        if k == "choose": v = list(range(max(0, m["min"])))
        elif k == "confirm": v = m["default"]
        elif k in ("order", "arrange"): v = list(range(len(m["items"])))
        elif k == "input": v = m.get("initial")
        else: v = None
        send({"t": "answer", "id": m["id"], "value": v})
    elif t == "gameOver":
        print("GAME OVER, winner:", m["winner"]); send({"t": "quit"}); break
    elif t in ("error", "notice"):
        print("  ", t, m)
print("message counts:", counts, f"elapsed {time.time()-t0:.0f}s")
sys.stdout.flush(); proc.kill(); os._exit(0)
