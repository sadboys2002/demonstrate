#!/usr/bin/env python3
"""Why the players of deck_games.py's games died to life: one entry per death and counts per cause
(docs/ai-skill-todo.md, S1).

usage: death_stats.py [--seat N] [--all-seats] [--csv FILE] [--quiet] [--per-run] DIR [DIR ...]

Reads every gSEED.json and gSEED.log below each folder (all-AI games that ended). For each player who lost to life
it looks at the death's last round (from the end of the player's own last turn to its death) and says

  board    its creatures when the round began: how many, their power, how many were untapped ("home"), flyers, reach
  round    the life it began the round on and whether that was already "in danger" (a fifth of the starting life);
           the power the other players had in play then (one player's alone, and all together) against that life;
           who attacked it and what got through
  blocks   whether its untapped creatures that did not block could have blocked enough to keep it alive (each takes
           the largest unblocked attacker it may block; a flyer needs a flyer or reach), and whether the creatures
           tapped by its own attack could have
  mana     over its last three turns of its own: mana into creatures, answers (removal, counterspells), wipes, card
           draw, ramp, other spells and abilities, and the mana it left unused
  hand     what it still held at the end of its last own turn, and what of that the unused mana would have paid for
           (only in logs that carry BOARD lines)

Logs written since S1 carry BOARD lines (deck_games.py): every player's creatures, hand and untapped mana as the
bridge saw them. Older logs carry none; for those the board is rebuilt from the log (creature spells that resolved
and things seen attacking or blocking, minus what left the battlefield; tapped = attacked on its own last turn
without vigilance), which misses tokens that never fought and anything put into play without being cast, the unused
mana is an estimate (the most it ever made in a turn, capped by its lands, less what it made), and the hand is
unknown. Trample, menace and "can't block" are not read in either kind of log."""
import argparse, collections, csv, glob, json, os, pickle, re, statistics, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARDS = f"{ROOT}/vendor/forge/forge-gui/res/cardsfolder"
CACHE = f"{ROOT}/build/carddb4.pickle"
START_LIFE = 40
DANGER = START_LIFE // 5

# ------------------------------------------------------------------------------------------------ cards

ANSWER_APIS = {"Destroy", "DealDamage", "Sacrifice", "Counter", "Fight", "GainControl"}
WIPE_APIS = {"DestroyAll", "DamageAll", "SacrificeAll", "ChangeZoneAll", "PumpAll"}
DRAW_APIS = {"Draw", "Dig", "DigUntil", "Scry", "Surveil"}


def classify(types, script):
    """What a spell is for: creature, answer, wipe, fog, life, draw, ramp, other."""
    apis = re.findall(r"^A:(?:SP|AB)\$ (\w+)", script, re.M)
    spell = re.findall(r"^A:SP\$ (\w+)([^\n]*)", script, re.M)
    if "Creature" in types: return "creature"
    if "Land" in types: return "land"
    for api, rest in spell:
        if api == "Fog": return "fog"
        if api in WIPE_APIS and re.search(r"Creature|Permanent|Nonland", rest):
            if api == "PumpAll" and "-" not in rest: continue
            if api == "ChangeZoneAll" and "Origin$ Battlefield" not in rest: continue
            return "wipe"
        if api in ANSWER_APIS: return "answer"
        if api == "ChangeZone" and "Origin$ Battlefield" in rest: return "answer"
        if api == "Pump" and re.search(r"Num(Att|Def)\$ -", rest): return "answer"
    for api, rest in spell:
        if api == "ChangeZone" and re.search(r"ChangeType\$ [^|]*Land", rest): return "ramp"
        if api in DRAW_APIS: return "draw"
        if api == "GainLife": return "life"
        if api == "Token": return "creature"
    if "Artifact" in types and "Mana" in apis: return "ramp"
    if "Aura" in types and re.search(r"Add \{", script): return "ramp"
    return "other"


def carddb():
    if os.path.exists(CACHE):
        try: return pickle.load(open(CACHE, "rb"))
        except Exception: pass
    db = {}
    for p in glob.glob(f"{CARDS}/*/*.txt"):
        try: s = open(p, errors="replace").read()
        except OSError: continue
        face = s.split("\nALTERNATE\n")[0]
        m = re.search(r"^Name:(.*)$", face, re.M)
        if not m: continue
        types = (re.search(r"^Types:(.*)$", face, re.M) or [0, ""])[1].split()
        cost = (re.search(r"^ManaCost:(.*)$", face, re.M) or [0, ""])[1]
        cmc = sum(int(x) if x.isdigit() else (0 if x in ("X", "no") else 1) for x in cost.split())
        pt = re.search(r"^PT:(\S+)/(\S+)$", face, re.M)
        kw = set(k.split(":")[0].strip() for k in re.findall(r"^K:(.*)$", face, re.M))
        db[m[1].strip()] = {"types": types, "cmc": cmc, "p": pt[1] if pt else None, "t": pt[2] if pt else None,
                            "fly": "Flying" in kw, "reach": "Reach" in kw, "flash": "Flash" in kw, "vig": "Vigilance" in kw, "trample": "Trample" in kw, "menace": "Menace" in kw,
                            "kind": classify(types, face),
                            # S6a: can it be cast on another player's turn, and is it a counterspell (no help in combat)
                            "instant": "Instant" in types or "Flash" in kw, "counter": bool(re.search(r"^A:SP\$ Counter", face, re.M))}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    pickle.dump(db, open(CACHE, "wb"))
    return db


def num(x, d=0):
    try: return int(x)
    except (TypeError, ValueError): return d


# ------------------------------------------------------------------------------------------------ one game

class P:
    def __init__(self, name):
        self.name = name; self.life = START_LIFE; self.crea = []; self.lands = 0; self.mana = None
        self.turns = []          # its own turns
        self.hand = None; self.out = None; self.events = []; self.round = None


def split_names(text, names):
    """"A, B and C" where a name may itself hold ", " or " and "."""
    out = []
    for x in re.split(r", | and ", text):
        if out and (out[-1] + ", " + x) in names: out[-1] = out[-1] + ", " + x
        elif out and (out[-1] + " and " + x) in names: out[-1] = out[-1] + " and " + x
        else: out.append(x)
    return out


def copy(cs): return [dict(c) for c in cs]


def game(path, db):
    res = json.load(open(path)); res["_path"] = path
    if res.get("mode") != "ai" or res.get("end") != "over": return [], None
    names = [p["name"] for p in res["players"]]
    pl = {n: P(n) for n in names}
    known = set(db) | set(names)
    entries = []                       # (turn, kind, [lines])
    for line in open(path[:-5] + ".log", errors="replace").read().split("\n"):
        m = re.match(r"\d+ T(\d+) (\w+): (.*)", line)
        if m: entries.append((int(m[1]), m[2], [m[3]]))
        elif entries: entries[-1][2].append(line)
    exact = any(k == "BOARD" for _, k, _ in entries)
    active = None; turn = 0; mana_buf = 0; pending = {}; cur = None; deaths = []
    stats = {"exact": exact, "turns": res["turn"], "players": {n: {"danger_rounds": 0, "danger_lost": 0, "attacked": 0, "home_when_attacked": 0,
             "crea_when_attacked": 0, "board_mana": 0, "mana": 0, "unspent": 0, "own_turns": 0, "lost_turn": None, "reason": None,
             "life_lost": 0, "attacks": 0, "attackers": 0, "combat_dealt": 0, "kills": 0} for n in names}}

    def find(p, card): return next((c for c in p.crea if c["name"] == card), None)

    def seen(owner, card, power=None, attacked=False):
        """Old logs: a creature seen fighting that the rebuilt board lacks (a token, or something put into play)."""
        if exact: return
        c = find(owner, card)
        if c is None:
            d = db.get(card, {})
            c = {"name": card, "p": num(d.get("p"), 1 if power is None else power), "t": num(d.get("t"), 1),
                 "fly": d.get("fly", False), "reach": d.get("reach", False), "vig": d.get("vig", False), "tapped": False, "guess": d == {},
                 "trample": d.get("trample", False), "menace": d.get("menace", False)}
            owner.crea.append(c)
        if power is not None and c.get("guess"): c["p"] = power
        if attacked and not c.get("vig"): c["tapped"] = True

    def end_turn():
        """The active player's turn is over: what it left unused, and the table as the round against it begins."""
        if active is None or cur is None or active.out is not None: return
        cur["hand_end"] = active.hand; cur["unspent"] = active.mana if exact else None
        if active.life <= DANGER: stats["players"][active.name]["danger_rounds"] += 1
        active.round = {"life": active.life, "board": copy(active.crea),
                        "opp": {o.name: copy(o.crea) for o in pl.values() if o is not active and o.out is None}}
        active.events = []

    for turn_no, kind, lines in entries:
        text = lines[0]
        if kind == "TURN":
            m = re.match(r"Turn (\d+) \((.*)\)$", text)
            if m and m[2] in pl:
                end_turn()
                active = pl[m[2]]; turn = int(m[1])
                if not exact:
                    for c in active.crea: c["tapped"] = False
                cur = {"turn": turn, "spent": collections.Counter(), "made": 0, "life": active.life, "cast": [], "hand_end": None, "unspent": None}
                active.turns.append(cur)
                for o in pl.values():
                    if o is not active and o.out is None: o.events.append(("turn", active.name, turn))
        elif kind == "BOARD":
            # PHASE || NAME | creatures A 2/3 f t; B 1/1 | hand X; Y (2) | lands 5 untapped 2 mana 3 || ...
            for part in text.split(" || ")[1:]:
                f = part.split(" | ")
                if f[0] not in pl or len(f) < 4: continue
                p = pl[f[0]]; p.crea = []
                for c in filter(None, f[1][len("creatures "):].split("; ")):
                    m = re.match(r"(.*) (-?\d+)/(-?\d+)((?: [a-z])*)$", c)
                    if m:
                        fl = m[4].split()
                        p.crea.append({"name": m[1], "p": int(m[2]), "t": int(m[3]), "fly": "f" in fl, "reach": "r" in fl,
                                       "vig": "v" in fl, "tapped": "t" in fl, "def": "d" in fl,
                                       "trample": "x" in fl or db.get(m[1], {}).get("trample", False), "menace": "n" in fl or db.get(m[1], {}).get("menace", False)})
                        p.crea[-1]["fly"] |= db.get(m[1], {}).get("fly", False); p.crea[-1]["reach"] |= db.get(m[1], {}).get("reach", False)
                h = re.sub(r" \(\d+\)$", "", f[2][len("hand "):])
                p.hand = None if h == "?" else [x for x in h.split("; ") if x]
                m = re.match(r"lands (\d+) untapped (\d+) mana (\d+)", f[3])
                if m: p.lands = int(m[1]); p.mana = int(m[3])
        elif kind == "LAND":
            for p in pl.values():
                if text.startswith(p.name + " played ") and not exact: p.lands += 1
        elif kind == "MANA":
            mana_buf += max(1, len(re.findall(r"\{[^T}]+\}", text.split("Add", 1)[-1].split(".")[0])))
        elif kind == "STACK_ADD":
            m = None
            for p in pl.values():
                if text.startswith(p.name + " "):
                    m = re.match(r"(cast|activated|triggered) (.*?)(?: targeting .*)?$", text[len(p.name) + 1:]); break
            if m and m[1] != "triggered":
                card = m[2]; d = db.get(card, {})
                k = d.get("kind", "other") if m[1] == "cast" else "ability"
                if p.turns:
                    t = p.turns[-1]
                    if p is active: t["spent"][k] += mana_buf; t["made"] += mana_buf; t["cast"].append((card, k, mana_buf))
                    else: t["spent"]["on other turns"] += mana_buf
                if m[1] == "cast": pending[card] = p
                mana_buf = 0
            elif m is None: mana_buf = 0
        elif kind == "STACK_RESOLVE":
            m = re.match(r"(.*) - Creature (-?\d+) / (-?\d+)$", text)
            if m and m[1] in pending and not exact:
                d = db.get(m[1], {}); p = pending.pop(m[1])
                old = find(p, m[1])
                if old is not None and m[1] in names: p.crea.remove(old)     # a commander cast again: it left unseen
                p.crea.append({"name": m[1], "p": int(m[2]), "t": int(m[3]), "fly": d.get("fly", False), "reach": d.get("reach", False),
                               "vig": d.get("vig", False), "tapped": False,
                               "trample": d.get("trample", False), "menace": d.get("menace", False)})
        elif kind == "ZONE_CHANGE":
            m = re.match(r"(.*) was put into \w+ from Battlefield\.$", text)
            if m and not exact:
                for p in pl.values():
                    c = find(p, m[1])
                    if c: p.crea.remove(c); break
        elif kind == "COMBAT":
            for l in lines:
                l = l.strip()
                m = re.match(r"(.*) assigned (.*) to attack (.*)\.$", l)
                if m and m[1] in pl:
                    a = pl[m[1]]; cards = split_names(m[2], known)
                    stats["players"][a.name]["attacks"] += 1; stats["players"][a.name]["attackers"] += len(cards)
                    for c in cards: seen(a, c, attacked=True)
                    if m[3] in pl:
                        v = pl[m[3]]
                        att = [dict(find(a, c) or {"name": c, "p": 1, "t": 1, "fly": False, "reach": False}) for c in cards]
                        v.events.append(("attack", a.name, att, copy(v.crea), v.life))
                        s = stats["players"][v.name]; s["attacked"] += 1; s["crea_when_attacked"] += len(v.crea)
                        s["home_when_attacked"] += sum(1 for c in v.crea if not c.get("tapped"))
                    continue
                m = re.match(r"(.*) assigned (.*) to block (.*)\.$", l)
                if m and m[1] in pl:
                    bl = split_names(m[2], known)
                    for c in bl: seen(pl[m[1]], c)
                    pl[m[1]].events.append(("block", m[3], bl))
        elif kind == "DAMAGE":
            m = re.match(r"(.*) deals (\d+) (combat|non-combat) damage to (.*)\.$", text)
            if m and m[4] in pl:
                pl[m[4]].events.append(("damage", m[1], int(m[2]), m[3], active.name if active else "?"))
                if m[3] == "combat" and active and active.name != m[4]: stats["players"][active.name]["combat_dealt"] += int(m[2])
                if m[3] == "combat" and active: seen(active, m[1], int(m[2]))
        elif kind == "LIFE":
            for p in pl.values():
                m = re.match(r"Life: " + re.escape(p.name) + r" (-?\d+) > (-?\d+)$", text)
                if m:
                    a, b = int(m[1]), int(m[2])
                    p.events.append(("life", a, b, active.name if active else "?"))
                    s = stats["players"][p.name]
                    if b < a:
                        s["life_lost"] += a - b
                        if p.round and p.round["life"] <= DANGER: s["danger_lost"] += a - b
                    p.life = b
        elif kind == "TABLE":
            for part in text.split(" || "):
                f = part.split(" | ")
                if f[0] in pl and len(f) > 1:
                    m = re.match(r"life (-?\d+)", f[1])
                    if m:
                        q = pl[f[0]]; new = int(m[1])
                        if new != q.life and q.out is None:      # a change the log gave no "Life:" line for (life paid, life set)
                            q.events.append(("life", q.life, new, active.name if active else "?"))
                            if new < q.life: stats["players"][q.name]["life_lost"] += q.life - new
                        q.life = new
                    if f[1].endswith(" out") and pl[f[0]].out is None:
                        p = pl[f[0]]; p.out = turn
                        rp = res["players"][names.index(p.name)]
                        s = stats["players"][p.name]; s["lost_turn"] = turn; s["reason"] = rp.get("lossReason")
                        if active is not None and active is not p: stats["players"][active.name]["kills"] += 1
                        if rp.get("lossReason") == "life":
                            deaths.append(death(res, names.index(p.name) + 1, p, turn, pl, db, exact))
    for n, p in pl.items():
        s = stats["players"][n]; s["own_turns"] = len(p.turns); s["won"] = res["players"][names.index(n)]["won"]
        for t in p.turns:
            s["board_mana"] += t["spent"].get("creature", 0); s["mana"] += t["made"]; s["unspent"] += t["unspent"] or 0
    stats["seed"] = res["seed"]; stats["names"] = names
    return deaths, stats


def death(res, seat, p, turn, pl, db, exact):
    rnd = p.round or {"life": START_LIFE, "board": [], "opp": {}}
    life0 = rnd["life"]; board = rnd["board"]
    attacks = []; by_turn = collections.Counter(); combat = noncombat = fly_dmg = 0; cur_att = None
    for e in p.events:
        if e[0] == "attack":
            # the board as it stood when this attack was declared, not when the round began: things die in between
            cur_att = {"by": e[1], "att": e[2], "dmg": [], "home": [c for c in e[3] if not c.get("tapped")],
                       "away": [c for c in e[3] if c.get("tapped")], "all": e[3]}
            attacks.append(cur_att)
        elif e[0] == "block" and cur_att:
            for n in e[2]:
                for free in (cur_att["home"], cur_att["away"]):
                    c = next((x for x in free if x["name"] == n), None)
                    if c: free.remove(c); break
        elif e[0] == "damage":
            if e[3] == "combat":
                combat += e[2]
                a = next((x for x in cur_att["att"] if x["name"] == e[1]), None) if cur_att else None
                if a and a["fly"]: fly_dmg += e[2]
                if cur_att: cur_att["dmg"].append((e[2], bool(a and a["fly"]), e[1], bool(a and a.get("trample")), bool(a and a.get("menace"))))
            else: noncombat += e[2]
        elif e[0] == "life" and e[2] < e[1]: by_turn[e[3]] += e[1] - e[2]
    if attacks: board = attacks[-1]["all"]          # what it had when the attack that killed it came
    home = [c for c in board if not c.get("tapped")]
    prevented_home = prevented_all = 0; idle = []
    for a in attacks:                       # what the creatures that did not block could have stopped
        for amt, fly, src, trample, menace in sorted(a["dmg"], reverse=True):
            for pool, is_home in ((a["home"], True), (a["away"], False)):
                can = [x for x in pool if (not fly or x["fly"] or x["reach"])]
                need = 2 if menace else 1
                if len(can) < need: continue
                can.sort(key=lambda x: -x["t"] if trample else x["p"])      # the least creature chumps; the toughest soaks a trampler
                used = can[:need]
                stop = min(amt, sum(max(0, x["t"]) for x in used)) if trample else amt
                if stop <= 0: continue
                for x in used: pool.remove(x)
                prevented_all += stop
                if is_home:
                    prevented_home += stop; idle.append(f"{' + '.join(x['name'] or '?' for x in used)} could have stopped {stop} of {src}'s {amt}")
                break
    total = sum(by_turn.values()); other = max(0, total - combat)
    attackers = [x for a in attacks for x in a["att"]]
    att_power = sum(max(0, x["p"]) for x in attackers)
    opp_power = {n: sum(max(0, c["p"]) for c in cs) for n, cs in rnd["opp"].items()}
    one = max(opp_power.values(), default=0); allp = sum(opp_power.values())
    readable = "one player's creatures" if one >= life0 else ("only all players' creatures together" if allp >= life0 else "not on the board yet")
    blocks_save = combat > 0 and life0 - total + prevented_home > 0
    tapped_save = combat > 0 and not blocks_save and life0 - total + prevented_all > 0
    can_stop_fly = any(c["fly"] or c["reach"] for c in home)
    if total and other * 2 >= total: cause = "not combat (burn, drain, loss of life)"
    elif blocks_save: cause = "untapped creatures that did not block could have saved it"
    elif tapped_save: cause = "creatures tapped by its own attack could have saved it"
    elif not board: cause = "no creature in play"
    elif fly_dmg and not can_stop_fly and total - fly_dmg < life0: cause = "flyers, and nothing with flying or reach"
    elif len(board) <= 2: cause = "one or two creatures in play"
    else: cause = "three or more creatures, overrun all the same"
    last3 = p.turns[-3:]
    spent = collections.Counter()
    for t in last3: spent.update(t["spent"])
    made = sum(t["made"] for t in last3)
    if exact: unspent = sum(t["unspent"] or 0 for t in last3)
    else:
        most = max([t["made"] for t in p.turns] + [0])
        unspent = sum(max(min(most, p.lands), t["made"]) - t["made"] for t in last3)
    own = p.turns[-1] if p.turns else None
    hand = own["hand_end"] if own else None
    left = (own["unspent"] or 0) if own else 0
    held = collections.Counter(); could = collections.Counter(); instead = collections.Counter(); names_instead = []
    turn_mana = left + (own["made"] if own else 0)       # everything it could pay with on its last own turn
    # ... and what of that did not go into creatures or answers (card draw, ramp, other spells, abilities)
    loose = left + sum(n for _, k, n in (own["cast"] if own else []) if k not in ("creature", "answer", "wipe", "fog"))
    if hand is not None:
        for c in hand:
            d = db.get(c, {}); k = d.get("kind", "other")
            if k in ("answer", "wipe", "fog", "life", "creature"):
                held[k] += 1
                if d.get("cmc", 99) <= left: could[k] += 1; names_instead.append(f"{c} ({k} {d.get('cmc')}, unused mana)")
                elif d.get("cmc", 99) <= (loose if k == "creature" else turn_mana): instead[k] += 1; names_instead.append(f"{c} ({k} {d.get('cmc')})")
            if k == "creature" and d.get("flash"): held["flash creature"] += 1
    # S6a of docs/ai-skill-todo.md: the instants among those answers, which only help when cast on the attacker's turn.
    # "open": the mana left unused on its own last turn paid for it, so it could have been cast as things stood;
    # "held back": only with mana that turn spent on something else. Would it have saved the player (an estimate, the
    # most it could do): a fog or an instant wipe takes the whole of the attack that killed, removal its biggest hitter.
    killing = next((a for a in reversed(attacks) if a["dmg"]), None)
    hit_all = sum(d[0] for d in killing["dmg"]) if killing else 0
    hit_top = max((d[0] for d in killing["dmg"]), default=0) if killing else 0
    inst_open = []; inst_held = []; inst_saves = []
    for c in hand or []:
        d = db.get(c, {}); k = d.get("kind")
        if k not in ("answer", "wipe", "fog") or not d.get("instant") or d.get("counter") or d.get("cmc", 99) > turn_mana: continue
        (inst_open if d.get("cmc", 99) <= left else inst_held).append(c)
        if combat > 0 and life0 - total + (hit_top if k == "answer" else hit_all) > 0: inst_saves.append(c)
    return {"dir": "", "seed": res["seed"], "seat": seat, "name": p.name, "turn": turn, "exact": exact,
            "inst_open": "; ".join(inst_open), "inst_held": "; ".join(inst_held), "inst_saves": "; ".join(inst_saves),
            "life0": life0, "danger0": life0 <= DANGER, "creatures": len(board), "home": len(home), "power": sum(max(0, c["p"]) for c in board),
            "stops_fly": can_stop_fly,
            "board": ", ".join(f"{c['name']} {c['p']}/{c['t']}" + ("f" if c["fly"] else "") + ("r" if c["reach"] else "") + ("(tapped)" if c.get("tapped") else "") for c in board),
            "attacks": len(attacks), "attackers": len(attackers), "att_power": att_power, "fly_attackers": sum(1 for x in attackers if x["fly"]),
            "opponents": len(set(a["by"] for a in attacks)), "alive": len(rnd["opp"]),
            "opp_one": one, "opp_all": allp, "readable": readable,
            "killers": sum(1 for v in by_turn.values() if v > 0), "biggest": max(by_turn.values(), default=0),
            "combat": combat, "fly_dmg": fly_dmg, "other": other, "total": total,
            "blocks_save": blocks_save, "tapped_save": tapped_save, "cause": cause, "idle": "; ".join(idle),
            "spent": dict(spent), "made": made, "unspent": unspent, "lands": p.lands,
            "cast": "; ".join(f"T{t['turn']}: " + (", ".join(f"{c} ({k} {n})" for c, k, n in t["cast"]) or "nothing") +
                              (f" [{t['unspent']} unused]" if t["unspent"] is not None else "") for t in last3),
            "hand": hand, "left": left, "held": dict(held), "could": dict(could), "instead": dict(instead),
            "payable": ", ".join(names_instead), "turn_mana": turn_mana}


# ------------------------------------------------------------------------------------------------ report

def share(n, d): return f"{n} of {d}" + (f" ({100 * n // d}%)" if d else "")


def summary(rows, title):
    n = len(rows)
    if not n: print(f"\n== {title}: no deaths to life =="); return
    mean = lambda k: sum(r[k] for r in rows) / n
    print(f"\n== {title}: {n} deaths to life ==")
    print("cause (the first that fits):")
    for c, k in collections.Counter(r["cause"] for r in rows).most_common(): print(f"   {k:3}  {c}")
    cr = collections.Counter(min(r["creatures"], 4) for r in rows); hm = collections.Counter(min(r["home"], 4) for r in rows)
    print("creatures when the last round began: " + ", ".join(f"{k if k < 4 else '4+'}: {cr[k]}" for k in sorted(cr)) +
          "; untapped: " + ", ".join(f"{k if k < 4 else '4+'}: {hm[k]}" for k in sorted(hm)))
    print(f"   mean {mean('creatures'):.1f} creatures ({mean('home'):.1f} untapped) with power {mean('power'):.1f}, against "
          f"{mean('attackers'):.1f} attackers with power {mean('att_power'):.1f}")
    fl = [r for r in rows if r["fly_dmg"] > 0]
    print(f"flyers dealt damage in the last round: {share(len(fl), n)}; the kill needed that damage: "
          f"{sum(1 for r in fl if r['total'] - r['fly_dmg'] < r['life0'])}; of those, nothing untapped with flying or reach: "
          f"{sum(1 for r in fl if r['total'] - r['fly_dmg'] < r['life0'] and not r['stops_fly'])}")
    print(f"life when the last round began: mean {mean('life0'):.1f}, median {statistics.median(r['life0'] for r in rows)}; "
          f"already in danger (<= {DANGER}): {share(sum(r['danger0'] for r in rows), n)}")
    nd = [r for r in rows if not r["danger0"]]
    rd = collections.Counter(r["readable"] for r in nd)
    print(f"   the {len(nd)} not in danger, power in play against it when the round began was enough to kill: " + ", ".join(f"{k}: {v}" for k, v in rd.most_common()))
    kl = collections.Counter(r["killers"] for r in nd)
    print("   players whose turns took life from those: " + ", ".join(f"{k}: {kl[k]}" for k in sorted(kl)) +
          f"; one turn took all of it: {sum(1 for r in nd if r['biggest'] >= r['life0'])}")
    op = collections.Counter(r["opponents"] for r in rows)
    print("opponents that attacked it in the last round: " + ", ".join(f"{k}: {op[k]}" for k in sorted(op)) +
          "; opponents alive: " + ", ".join(f"{k}: {v}" for k, v in sorted(collections.Counter(r['alive'] for r in rows).items())))
    print(f"untapped creatures could have blocked enough: {share(sum(r['blocks_save'] for r in rows), n)}; "
          f"the ones tapped by its own attack could have: {share(sum(r['tapped_save'] for r in rows), n)}")
    tot = collections.Counter(); made = unspent = 0
    for r in rows: tot.update(r["spent"]); made += r["made"]; unspent += r["unspent"]
    allm = max(made + unspent, 1)
    print(f"mana over the last three own turns: {made / n:.1f} used, {unspent / n:.1f} unused a death" + ("" if rows[0]["exact"] else " (unused is an estimate)"))
    print("   " + ", ".join(f"{k} {v / n:.1f} ({100 * v // allm}%)" for k, v in tot.most_common()) + f", unused {unspent / n:.1f} ({100 * unspent // allm}%)")
    print(f"   no mana into creatures in those turns: {share(sum(1 for r in rows if not r['spent'].get('creature')), n)}; "
          f"half or more unused: {share(sum(1 for r in rows if r['unspent'] * 2 >= r['made'] + r['unspent'] > 0), n)}")
    hd = [r for r in rows if r["hand"] is not None]
    if hd:
        ks = ("creature", "flash creature", "answer", "wipe", "fog", "life")
        print(f"hand at the end of its last own turn ({len(hd)} deaths): mean {sum(len(r['hand']) for r in hd) / len(hd):.1f} cards, "
              f"{sum(r['left'] for r in hd) / len(hd):.1f} mana unused; held " + ", ".join(f"{k}: {sum(1 for r in hd if r['held'].get(k))}" for k in ks))
        print("   and the unused mana would have paid for one: " + ", ".join(f"{k}: {sum(1 for r in hd if r['could'].get(k))}" for k in ks if k != "flash creature") +
              f"; any of them: {sum(1 for r in hd if r['could'])}")
        print("   not with the unused mana, but instead of what it cast that turn (a creature instead of card draw, ramp, other spells\n"
              "   and abilities; an answer instead of anything): " + ", ".join(
            f"{k}: {sum(1 for r in hd if r['instead'].get(k))}" for k in ks if k != "flash creature") +
              f"; any of them: {sum(1 for r in hd if r['instead'])}; either way: {sum(1 for r in hd if r['instead'] or r['could'])}")
        io = [r for r in hd if r["inst_open"]]; ih = [r for r in hd if r["inst_held"] and not r["inst_open"]]
        sv = lambda rs: sum(1 for r in rs if r["inst_saves"])
        print(f"   S6a, instants among those answers (removal, wipes and fogs; no counterspells): {len(io) + len(ih)} deaths held one it could pay for: "
              f"{len(io)} with the mana it left open ({sv(io)} of them would have lived, at best), "
              f"{len(ih)} only with mana it spent on its own turn ({sv(ih)} would have lived)")
        names = collections.Counter(c for r in hd if r["inst_saves"] for c in r["inst_saves"].split("; "))
        if names: print("      the instants that would have saved a player: " + ", ".join(f"{c} x{n}" if n > 1 else c for c, n in names.most_common(12)))


MEASURES = ["deaths to life", "turn of death", "life lost", "life lost a round in danger", "rounds lived in danger", "creatures when attacked",
            "untapped when attacked", "share of mana into creatures", "unused mana a turn",
            "deaths: own attack tapped the blockers", "deaths: untapped creatures idle", "deaths: held a payable answer",
            "deaths: held a payable creature", "deaths: held a payable instant answer", "deaths: an instant answer would have saved it", "wins", "combat damage dealt to players", "combat damage dealt an own turn",
            "attackers sent an own turn", "own turns with an attack", "players put out on its own turn", "game length in turns"]


def game_measures(g, rows, who):
    """One game's value of every measure, over all four players or the deck in seat 1; None where the game has none."""
    ps = [s for i, s in enumerate(g["players"].values()) if who == "all" or i == 0]
    rs = [r for r in rows if who == "all" or r["seat"] == 1]
    dead = [s for s in ps if s["reason"] == "life"]
    div = lambda a, b: a / b if b else None
    att = sum(s["attacked"] for s in ps)
    return {
        "deaths to life": len(dead),
        "turn of death": div(sum(s["lost_turn"] for s in dead), len(dead)),
        "life lost": sum(s["life_lost"] for s in ps) / len(ps),
        "life lost a round in danger": div(sum(s["danger_lost"] for s in ps), sum(s["danger_rounds"] for s in ps)),
        "rounds lived in danger": div(sum(s["danger_rounds"] for s in dead), len(dead)),
        "creatures when attacked": div(sum(s["crea_when_attacked"] for s in ps), att),
        "untapped when attacked": div(sum(s["home_when_attacked"] for s in ps), att),
        "share of mana into creatures": div(sum(s["board_mana"] for s in ps), sum(s["mana"] for s in ps)),
        "unused mana a turn": div(sum(s["unspent"] for s in ps), sum(s["own_turns"] for s in ps)),
        "deaths: own attack tapped the blockers": sum(1 for r in rs if r["tapped_save"]),
        "deaths: untapped creatures idle": sum(1 for r in rs if r["blocks_save"]),
        "deaths: held a payable answer": sum(1 for r in rs if any(r[k].get(x) for k in ("could", "instead") for x in ("answer", "wipe", "fog"))),
        "deaths: held a payable creature": sum(1 for r in rs if any(r[k].get("creature") for k in ("could", "instead"))),
        "deaths: held a payable instant answer": sum(1 for r in rs if r["inst_open"] or r["inst_held"]),
        "deaths: an instant answer would have saved it": sum(1 for r in rs if r["inst_saves"]),
        "wins": sum(1 for s in ps if s.get("won")),
        # what an attack held back costs (S2a): what the players deal and send, how many go out, how long it takes
        "combat damage dealt to players": sum(s["combat_dealt"] for s in ps) / len(ps),
        "combat damage dealt an own turn": div(sum(s["combat_dealt"] for s in ps), sum(s["own_turns"] for s in ps)),
        "attackers sent an own turn": div(sum(s["attackers"] for s in ps), sum(s["own_turns"] for s in ps)),
        "own turns with an attack": div(sum(s["attacks"] for s in ps), sum(s["own_turns"] for s in ps)),
        "players put out on its own turn": sum(s["kills"] for s in ps) / len(ps),
        "game length in turns": g["turns"] if who == "all" else None,
    }


def spread(per, rows_by_game):
    """Each measure per run (a folder), the spread between runs, the spread from game to game, and from that how far
    two sets of n games must differ before the difference is more than chance (twice the standard error of a
    difference of two means, about 19 in 20)."""
    for who in ("all", "seat1"):
        print(f"\n== measures a game, {'every player' if who == 'all' else 'the deck in seat 1'} ==")
        vals = {d: [game_measures(g, rows_by_game[g["path"]], who) for g in gs] for d, gs in per.items() if gs}
        names = [os.path.basename(d.rstrip("/"))[:9] for d in vals]
        print(f"{'':40}" + "".join(f"{n:>10}" for n in names) + "   between runs   a game   needs: n=24   n=48   n=96")
        for k in MEASURES:
            means = []; allv = []
            for d in vals:
                v = [x[k] for x in vals[d] if x[k] is not None]; allv += v
                means.append(statistics.mean(v) if v else float("nan"))
            if not allv: continue
            sd_runs = statistics.stdev(means) if len(means) > 1 else 0
            sd_game = statistics.stdev(allv) if len(allv) > 1 else 0
            need = lambda n: 2 * sd_game * (2 / n) ** 0.5
            print(f"{k:40}" + "".join(f"{m:10.2f}" for m in means) + f"{sd_runs:15.2f}{sd_game:9.2f}{need(24):14.2f}{need(48):7.2f}{need(96):7.2f}")
        print(f"games: " + ", ".join(f"{n} {len(v)}" for n, v in zip(names, vals.values())))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+"); ap.add_argument("--seat", type=int, default=1)
    ap.add_argument("--all-seats", action="store_true"); ap.add_argument("--csv"); ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--per-run", action="store_true", help="the baseline measures for each folder given, side by side")
    a = ap.parse_args()
    db = carddb(); rows = []; games = []; per = {}; by_game = {}
    for d in a.dirs:
        per[d] = []
        for p in sorted(glob.glob(os.path.join(d, "**", "g*.json"), recursive=True)):
            try: rs, st = game(p, db)
            except Exception as ex:
                print(f"{p}: {type(ex).__name__}: {ex}", file=sys.stderr); continue
            if st is None: continue
            st["path"] = p; games.append(st); per[d].append(st); by_game[p] = rs
            for r in rs: r["dir"] = os.path.relpath(os.path.dirname(p), ROOT + "/build/deck_games")
            rows += rs
    if not a.quiet:
        for r in rows:
            if not a.all_seats and r["seat"] != a.seat: continue
            print(f"{r['dir']} g{r['seed']} seat {r['seat']} {r['name'][:26]:26} T{r['turn']:3} life {r['life0']:3}, {r['creatures']} creatures "
                  f"({r['home']} untapped, power {r['power']}); opponents' power {r['opp_one']} / {r['opp_all']}; {r['attackers']} attackers "
                  f"(power {r['att_power']}, {r['fly_attackers']} fly) from {r['opponents']} of {r['alive']}; lost {r['total']} (combat {r['combat']}, "
                  f"flyers {r['fly_dmg']}, other {r['other']}), biggest turn {r['biggest']}; {r['cause']}")
            print(f"      board: {r['board'] or '-'}\n      cast: {r['cast']}\n" + (f"      idle: {r['idle']}\n" if r['idle'] else "") + f"      mana: used {r['made']}, unused {r['unspent']}, {r['spent']}" +
                  (f"\n      hand ({r['left']} mana unused of {r['turn_mana']}): {'; '.join(r['hand']) or '-'}" if r["hand"] is not None else "") +
                  (f"\n      could have paid for: {r['payable']}" if r.get("payable") else ""))
    print(f"\n{len(games)} all-AI games read")
    summary([r for r in rows if r["seat"] == a.seat], f"seat {a.seat} (the deck under test)")
    summary(rows, "all four seats")
    if a.per_run: spread(per, by_game)
    if a.csv and rows:
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
