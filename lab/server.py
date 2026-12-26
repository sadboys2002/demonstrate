#!/usr/bin/env python3
"""AI lab: plays AI-only Commander games, four at a table or one on one, in Forge and serves a dashboard to run and read them.

    lab/lab.sh                      then open http://127.0.0.1:8765

Each game is played by a worker JVM (bridge/src/demonstrate/bridge/SimWorker.java) that boots Forge once and then
plays game after game. An "agent" is one AI configuration: a Forge AI profile, a search mode and the engine build
(a fingerprint of the forge-ai/game/core jars), so a rebuilt engine or an edited profile shows up as a new agent and
the dashboard can track strength across versions. Results go to lab/run/lab.db (SQLite).

Experiments are played in deals: one random precon per seat, then as many games as seats in which the lineup is
rotated one seat at a time, so every agent plays every deck of the deal once. A lineup of two seats is a one-on-one
experiment: two precons, two games, the decks swapped. Strength is a Plackett-Luce rating (winner-only, the natural
Elo for multiplayer), shown in Elo-like points relative to an anchor agent; four-player and one-on-one games are
fitted apart, since an AI's strength in one says little about the other.
Standard library only.
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import signal
import sqlite3
import sys
import subprocess
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAB = os.path.join(ROOT, "lab")
RUN = os.path.join(LAB, "run")
PROFILES_DIR = os.path.join(LAB, "profiles")
MERGED_AI_DIR = os.path.join(RUN, "ai")
LOG_DIR = os.path.join(RUN, "logs")
WORKER_LOG_DIR = os.path.join(RUN, "workers")
FORGE = os.path.join(ROOT, "vendor", "forge")
FORGE_AI_DIR = os.path.join(FORGE, "forge-gui", "res", "ai")
AIPROPS_JAVA = os.path.join(FORGE, "forge-ai", "src", "main", "java", "forge", "ai", "AiProps.java")
JAVA = os.path.join(ROOT, "tools", "jdk", "Contents", "Home", "bin", "java")
CLASSPATH_FILE = os.path.join(ROOT, "bridge", "build", "run.classpath")
DASHBOARD = os.path.join(LAB, "dashboard.html")
# Deck pools by Commander bracket: lab/run/decks/b2, b3, b4 hold .dck files, sources.json says where each came from
# ("table": a commander Ethan plays against, "edhrec": a most-played commander, "precon", "test", "own").
DECKS_DIR = os.path.join(RUN, "decks")
BRACKETS = ("b2", "b3", "b4")
PRECON_DIR = os.path.join(FORGE, "forge-gui", "res", "quest", "commanderprecons")
GAMECHANGERS = os.path.join(FORGE, "forge-gui", "res", "lists", "gamechangers.txt")

SEARCH_MODES = {
    "max": "Desktop max: what the app uses on a Mac (every profile raised to Forge's largest look-ahead)",
    "maxruleattack": "Desktop max, but the attack is left to Forge's rules (to measure the attack search)",
    "broad": "The app's Normal: the profile's look-ahead sizes, plus the attack search and broad discovery",
    "profile": "The look-ahead sizes written in the profile (the app's Normal until 2026-12-24)",
    "off": "No look-ahead: Forge's plain rule-of-thumb AI",
}
ANCHOR = ("Default", "max")  # rating 0 = the AI the app ships with
TABLES = (4, 2)  # seats at a table: four-player games and one on one


def seats_of(exp):
    lineup = exp["lineup"]
    return len(json.loads(lineup) if isinstance(lineup, str) else lineup)


def now():
    return time.time()


def sha(data):
    return hashlib.sha1(data if isinstance(data, bytes) else data.encode()).hexdigest()


# ----------------------------------------------------------------------------------------------- engine & profiles

_jar_cache = {}


def engine_fingerprint():
    """Hash of the class files in the AI-relevant jars, by content (zip CRCs), so rebuilding unchanged code keeps it."""
    try:
        cp = open(CLASSPATH_FILE).read().strip().split(":")
    except OSError:
        return None
    jars = sorted(p for p in cp if re.search(r"forge-(ai|game|core)-[^/]*\.jar$", p))
    h = hashlib.sha1()
    for jar in jars:
        st = os.stat(jar)
        key = (jar, st.st_mtime, st.st_size)
        if key not in _jar_cache:
            with zipfile.ZipFile(jar) as z:
                _jar_cache[key] = sha("\n".join(f"{i.filename}:{i.CRC}" for i in sorted(z.infolist(), key=lambda i: i.filename)
                                                if i.filename.endswith(".class")))
        h.update(_jar_cache[key].encode())
    return h.hexdigest()[:10]


def forge_revision():
    try:
        rev = subprocess.run(["git", "-C", FORGE, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        diff = subprocess.run(["git", "-C", FORGE, "diff", "--stat", "--", "forge-ai", "forge-game", "forge-core"],
                              capture_output=True, text=True).stdout.strip().splitlines()
        return f"{rev}" + (f" + local changes ({diff[-1].strip()})" if diff else "")
    except OSError:
        return "?"


def parse_profile(text):
    """KEY=VALUE pairs of an .ai file, in order."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def profile_hash(text):
    return sha("\n".join(f"{k}={v}" for k, v in sorted(parse_profile(text).items())))[:8]


def builtin_profiles():
    return sorted(f[:-3] for f in os.listdir(FORGE_AI_DIR) if f.endswith(".ai"))


def lab_profiles():
    if not os.path.isdir(PROFILES_DIR):
        return []
    return sorted(f[:-3] for f in os.listdir(PROFILES_DIR) if f.endswith(".ai"))


def profile_path(name):
    p = os.path.join(PROFILES_DIR, name + ".ai")
    return p if os.path.exists(p) else os.path.join(FORGE_AI_DIR, name + ".ai")


def profile_meta(text):
    meta = {}
    for line in text.splitlines():
        m = re.match(r"#\s*lab-(\w+):\s*(.*)", line)
        if m:
            meta[m.group(1)] = m.group(2).strip()
    return meta


# ------------------------------------------------------------------------------------------------------------ decks

_gc_cache = {}


def game_changer_names():
    if "names" not in _gc_cache:
        try:
            _gc_cache["names"] = {l.strip().lower() for l in open(GAMECHANGERS, encoding="utf-8") if l.strip() and not l.startswith("#")}
        except OSError:
            _gc_cache["names"] = set()
    return _gc_cache["names"]


def deck_file(d):
    """The .dck file of a deck: a pool file by absolute path, or a precon by name."""
    return d if os.path.isabs(d) else os.path.join(PRECON_DIR, d + ".dck")


def deck_name(d):
    return os.path.basename(d)[:-4] if os.path.isabs(d) and d.endswith(".dck") else d


def game_changers(d):
    """The Game Changers in a deck, from Forge's list (res/lists/gamechangers.txt)."""
    key = ("gc", d)
    if key not in _gc_cache:
        names = game_changer_names()
        found = []
        try:
            for line in open(deck_file(d), encoding="utf-8", errors="ignore"):
                m = re.match(r"\s*\d+\s+([^|\[]+)", line)
                if m and m.group(1).strip().lower() in names:
                    found.append(m.group(1).strip())
        except OSError:
            pass
        _gc_cache[key] = found
    return _gc_cache[key]


def deck_sources():
    try:
        return json.load(open(os.path.join(DECKS_DIR, "sources.json")))
    except (OSError, ValueError):
        return {}


def deck_info(d, sources=None):
    """Name, bracket and source of a deck. A pool deck's bracket is its folder (b2, b3, b4); a precon's comes from its
    Game Changers alone (none: 2, one to three: 3, more: 4), which is only approximate."""
    gc = game_changers(d)
    info = {"deck": d, "name": deck_name(d), "gameChangers": len(gc)}
    folder = os.path.basename(os.path.dirname(d)) if os.path.isabs(d) else None
    if folder in BRACKETS:
        info["bracket"], info["approx"] = int(folder[1]), False
        info["source"] = (sources if sources is not None else deck_sources()).get(os.path.basename(d), "")
    else:
        info["bracket"], info["approx"] = (2 if not gc else 3 if len(gc) <= 3 else 4), True
        info["source"] = "precon" if not os.path.isabs(d) else ""
    return info


def deck_pools():
    """{"b3": [absolute paths of the .dck files in lab/run/decks/b3], ...}"""
    out = {}
    for b in BRACKETS:
        folder = os.path.join(DECKS_DIR, b)
        out[b] = sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".dck")) if os.path.isdir(folder) else []
    return out


# The look-ahead's time limits (ms per decision and per turn): the profile's setting, what "max" raises it to
# (MAX_DECISION_MS_DESKTOP and MAX_TURN_MS_DESKTOP in FlatMonteCarloPicker), and the most Forge accepts.
TIME_LIMITS = {"FLAT_MC_DECISION_BUDGET_MS": (1500, 10000), "FLAT_MC_TURN_BUDGET_MS": (6000, 60000)}


def scaled_name(profile, search):
    return f"{profile}__{search}"


def scaled_profile(text, search, scale):
    """A profile whose look-ahead may think `scale` times as long in this search mode. Nothing else changes."""
    values = parse_profile(text)
    limits = {}
    for key, (desktop, most) in TIME_LIMITS.items():
        base = int(values.get(key, 0))
        if search.startswith("max"):
            base = max(base, desktop)
        limits[key] = min(most, round(base * scale))
    lines = [l for l in text.splitlines() if l.split("=", 1)[0].strip() not in limits]
    return "\n".join(lines + [f"{k}={v}" for k, v in limits.items()]) + "\n"


def merge_profiles(time_scale=1.0):
    """Forge's profiles plus the lab's, in one folder for the workers. Returns {name: hash}. With a time scale, also a
    copy of each profile per search mode with its look-ahead's time limits multiplied."""
    os.makedirs(MERGED_AI_DIR, exist_ok=True)
    for f in os.listdir(MERGED_AI_DIR):
        os.remove(os.path.join(MERGED_AI_DIR, f))
    hashes = {}
    for name in builtin_profiles() + lab_profiles():
        src = profile_path(name)
        shutil.copy(src, os.path.join(MERGED_AI_DIR, name + ".ai"))
        text = open(src).read()
        hashes[name] = profile_hash(text)
        if time_scale != 1:
            for search in SEARCH_MODES:
                with open(os.path.join(MERGED_AI_DIR, scaled_name(name, search) + ".ai"), "w") as f:
                    f.write(scaled_profile(text, search, time_scale))
    return hashes


def profile_keys():
    """Every AiProps key with its value in Default.ai and the comment above it there."""
    names = []
    try:
        src = open(AIPROPS_JAVA).read()
        names = re.findall(r"^\s+([A-Z][A-Z0-9_]+)\s*\(", src, re.M)
    except OSError:
        pass
    docs, defaults, comment = {}, {}, []
    for line in open(os.path.join(FORGE_AI_DIR, "Default.ai")).read().splitlines():
        s = line.strip()
        if s.startswith("#"):
            comment.append(s.lstrip("# ").strip())
        elif "=" in s:
            k, v = s.split("=", 1)
            defaults[k] = v
            docs[k] = " ".join(comment)
            comment = []
        else:
            comment = []
    keys = names or list(defaults)
    return [{"key": k, "default": defaults.get(k), "doc": docs.get(k, "")} for k in keys]


# ------------------------------------------------------------------------------------------------------- database

SCHEMA = """
CREATE TABLE IF NOT EXISTS engines(hash TEXT PRIMARY KEY, label TEXT, forge_rev TEXT, first_seen REAL);
CREATE TABLE IF NOT EXISTS agents(id INTEGER PRIMARY KEY, profile TEXT, profile_hash TEXT, search TEXT, engine TEXT,
    UNIQUE(profile, profile_hash, search, engine));
CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY, name TEXT, notes TEXT, lineup TEXT, deals INTEGER,
    seed INTEGER, timeout INTEGER, decks TEXT, status TEXT, created REAL, finished REAL);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, exp INTEGER, slot INTEGER, deal INTEGER, rot INTEGER,
    seed INTEGER, decks TEXT, agents TEXT, status TEXT, winner INTEGER, turns INTEGER, ms INTEGER, started REAL,
    finished REAL, worker INTEGER, detail TEXT, UNIQUE(exp, slot));
"""


class DB:
    # Errors that mean the open file handle went stale, e.g. the external disk was unmounted and mounted again while
    # the Mac slept: the file itself is fine, a fresh connection reads it again.
    STALE = ("malformed", "disk i/o error", "unable to open", "readonly database")

    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.connect()
        self.conn.executescript(SCHEMA)

    def connect(self):
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row

    def run(self, fn):
        with self.lock:
            try:
                return fn()
            except sqlite3.DatabaseError as e:
                if not any(s in str(e).lower() for s in self.STALE):
                    raise
                print(f"[lab] database error ({e}); reopening {self.path}", file=sys.stderr, flush=True)
                try:
                    self.conn.close()
                except sqlite3.Error:
                    pass
                self.connect()
                return fn()

    def q(self, sql, args=()):
        return self.run(lambda: [dict(r) for r in self.conn.execute(sql, args).fetchall()])

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    def x(self, sql, args=()):
        return self.run(lambda: self.conn.execute(sql, args).lastrowid)


# -------------------------------------------------------------------------------------------------------- workers

class Worker:
    def __init__(self, lab, idx, engine, profiles):
        self.lab, self.idx = lab, idx
        self.state = "booting"
        self.game = None
        self.game_meta = None
        self.turn = 0
        self.since = now()
        self.last_seen = now()
        self.engine = engine
        self.profiles = profiles
        self.loaded = set()
        self.retire = False
        os.makedirs(WORKER_LOG_DIR, exist_ok=True)
        cp = open(CLASSPATH_FILE).read().strip()
        self.log = open(os.path.join(WORKER_LOG_DIR, f"worker-{idx}.log"), "a")
        self.log.write(f"\n==== started {time.ctime()} engine {engine}\n")
        self.log.flush()
        self.proc = subprocess.Popen(
            [JAVA, f"-Xmx{lab.heap_mb}m", "-cp", cp,
             "demonstrate.bridge.SimWorker", "--assets", os.path.join(ROOT, "engine") + "/", "--profiles", MERGED_AI_DIR],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, bufsize=1, cwd=ROOT)
        threading.Thread(target=self.read, daemon=True, name=f"worker-{idx}").start()

    def send(self, obj):
        try:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def read(self):
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            self.last_seen = now()
            self.lab.on_message(self, msg)
        self.proc.wait()
        self.lab.on_exit(self)

    def kill(self):
        try:
            self.proc.kill()
        except OSError:
            pass

    def view(self):
        return {"idx": self.idx, "state": "retiring" if self.retire and self.state != "dead" else self.state,
                "game": self.game, "turn": self.turn, "since": self.since, "engine": self.engine,
                "meta": self.game_meta}


class Lab:
    def __init__(self, db, heap_mb, time_scale=1.0):
        self.time_scale = time_scale
        self.db = db
        self.heap_mb = heap_mb
        self.lock = threading.RLock()
        self.workers = {}
        self.target = 0
        self.next_idx = 1
        self.decks = []
        self.exits = []
        self.alert = None
        self.profiles = merge_profiles(time_scale)
        self._analysis = (None, None)
        # games that were running when the lab stopped are played again
        db.x("DELETE FROM games WHERE status='running'")
        threading.Thread(target=self.watchdog, daemon=True).start()

    # ---- pool
    def set_target(self, n):
        with self.lock:
            self.target = max(0, min(int(n), 12))
            self.alert = None
            self.exits.clear()
            self.reconcile()

    def reconcile(self):
        with self.lock:
            live = [w for w in self.workers.values() if not w.retire and w.state != "dead"]
            while len(live) < self.target:
                engine = engine_fingerprint()
                if not engine:
                    self.alert = "The bridge is not built: run bridge/build.sh"
                    return
                self.note_engine(engine)
                w = Worker(self, self.next_idx, engine, dict(self.profiles))
                self.workers[w.idx] = w
                self.next_idx += 1
                live.append(w)
            extra = len(live) - self.target
            # retire idle or booting workers first
            for w in sorted(live, key=lambda w: w.state == "playing"):
                if extra <= 0:
                    break
                w.retire = True
                extra -= 1
                if w.state != "playing":
                    w.send({"t": "quit"})

    def note_engine(self, engine):
        if not self.db.one("SELECT hash FROM engines WHERE hash=?", (engine,)):
            n = self.db.one("SELECT COUNT(*) n FROM engines")["n"]
            self.db.x("INSERT INTO engines(hash,label,forge_rev,first_seen) VALUES(?,?,?,?)",
                      (engine, f"Build {n + 1}", forge_revision(), now()))

    def profiles_changed(self):
        with self.lock:
            self.profiles = merge_profiles(self.time_scale)
            self.kick()

    def kick(self):
        with self.lock:
            for w in list(self.workers.values()):
                if w.state == "idle":
                    self.dispatch(w)

    def stale(self, w):
        return w.engine != engine_fingerprint() or w.profiles != self.profiles

    # ---- messages from workers
    def on_message(self, w, m):
        with self.lock:
            t = m.get("t")
            if t == "ready":
                w.loaded = set(m.get("profiles", []))
                self.decks = m.get("decks", self.decks)
                w.state = "idle"
                self.dispatch(w)
            elif t == "progress" and m.get("id") == w.game:
                w.turn = m.get("turn", 0)
            elif t == "result":
                self.record(w, m)
                w.game, w.game_meta, w.turn = None, None, 0
                w.state = "idle"
                w.since = now()
                if m.get("status") != "timeout":  # after a timeout the worker exits by itself
                    self.dispatch(w)

    def on_exit(self, w):
        with self.lock:
            if w.game is not None:
                self.db.x("UPDATE games SET status='crash', finished=?, ms=? WHERE id=? AND status='running'",
                          (now(), int((now() - w.since) * 1000), w.game))
                self.check_done()
            booted = w.state != "booting"
            w.state = "dead"
            self.workers.pop(w.idx, None)
            if not w.retire and not booted:
                self.exits.append(now())
                self.exits = [t for t in self.exits if now() - t < 120]
                if len(self.exits) >= 3:
                    self.alert = f"Workers keep dying while starting; stopped. See {WORKER_LOG_DIR}/worker-{w.idx}.log"
                    self.target = 0
            self.reconcile()

    def dispatch(self, w):
        if w.retire:
            w.send({"t": "quit"})
            return
        if self.stale(w):
            w.retire = True
            w.send({"t": "quit"})
            self.reconcile()  # a fresh worker picks up the new engine build or profiles
            return
        g = self.next_game()
        if g is None:
            w.state = "idle"
            return
        exp, slot = g
        lineup = json.loads(exp["lineup"])
        if any(s["profile"] not in w.loaded for s in lineup):
            self.db.x("UPDATE experiments SET status='paused', notes=notes||? WHERE id=?",
                      (f"\n[paused: profile missing: {', '.join(s['profile'] for s in lineup if s['profile'] not in w.loaded)}]", exp["id"]))
            return self.dispatch(w)
        n = len(lineup)
        deal, rot = divmod(slot, n)
        decks, seed = self.deal(exp, deal, n)
        specs = [lineup[(s + rot) % n] for s in range(n)]
        agents = [self.agent_id(sp["profile"], w.profiles.get(sp["profile"], "?"), sp["search"], w.engine) for sp in specs]
        gid = self.db.x("INSERT INTO games(exp,slot,deal,rot,seed,decks,agents,status,started,worker) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (exp["id"], slot, deal, rot, seed, json.dumps(decks), json.dumps(agents), "running", now(), w.idx))
        os.makedirs(LOG_DIR, exist_ok=True)
        w.game, w.turn, w.since, w.state = gid, 0, now(), "playing"
        w.game_meta = {"exp": exp["id"], "expName": exp["name"], "decks": decks,
                       "seats": [f"{s['profile']}·{s['search']}" for s in specs]}
        w.send({"t": "play", "id": gid, "seed": seed, "timeout": exp["timeout"], "log": os.path.join(LOG_DIR, f"{gid}.log"),
                "timeScale": self.time_scale,
                "seats": [{"deck": d, "profile": s["profile"] if self.time_scale == 1 else scaled_name(s["profile"], s["search"]),
                           "search": s["search"]} for d, s in zip(decks, specs)]})

    def deal(self, exp, deal, n):
        """The decks of a deal, first seat first, and the seed of its games."""
        pool = json.loads(exp["decks"] or "[]") or self.decks
        return random.Random(f"{exp['seed']}:{deal}").sample(pool, n), (exp["seed"] * 1000003 + deal) % (2 ** 31)

    def next_game(self):
        for exp in self.db.q("SELECT * FROM experiments WHERE status='queued' ORDER BY id"):
            taken = {r["slot"] for r in self.db.q("SELECT slot FROM games WHERE exp=?", (exp["id"],))}
            for slot in range(exp["deals"] * seats_of(exp)):
                if slot not in taken:
                    return exp, slot
        return None

    def agent_id(self, profile, phash, search, engine):
        r = self.db.one("SELECT id FROM agents WHERE profile=? AND profile_hash=? AND search=? AND engine=?",
                        (profile, phash, search, engine))
        if r:
            return r["id"]
        return self.db.x("INSERT INTO agents(profile,profile_hash,search,engine) VALUES(?,?,?,?)", (profile, phash, search, engine))

    def record(self, w, m):
        self.db.x("UPDATE games SET status=?, winner=?, turns=?, ms=?, finished=?, detail=? WHERE id=?",
                  (m.get("status"), m.get("winner", -1), m.get("turns"), m.get("ms"), now(), json.dumps(m), m.get("id")))
        self.check_done()

    def check_done(self):
        for exp in self.db.q("SELECT id, deals, lineup FROM experiments WHERE status IN ('queued','paused')"):
            n = self.db.one("SELECT COUNT(*) n FROM games WHERE exp=? AND status!='running'", (exp["id"],))["n"]
            if n >= exp["deals"] * seats_of(exp):
                self.db.x("UPDATE experiments SET status='done', finished=? WHERE id=?", (now(), exp["id"]))

    def watchdog(self):
        while True:
            time.sleep(10)
            with self.lock:
                for w in list(self.workers.values()):
                    if w.state == "playing" and w.game_meta:
                        exp = self.db.one("SELECT timeout FROM experiments WHERE id=?", (w.game_meta["exp"],))
                        if exp and now() - w.since > exp["timeout"] + 120:
                            w.kill()
                    elif w.state == "booting" and now() - w.since > 300:
                        w.kill()

    # ---- experiments
    def create_experiment(self, body):
        lineup = body.get("lineup") or []
        if len(lineup) not in TABLES:
            raise ValueError("a lineup needs four seats, or two for one on one")
        known = set(builtin_profiles() + lab_profiles())
        for s in lineup:
            if s.get("profile") not in known:
                raise ValueError(f"unknown profile {s.get('profile')}")
            if s.get("search") not in SEARCH_MODES:
                raise ValueError(f"unknown search mode {s.get('search')}")
        deals = max(1, min(int(body.get("deals", 25)), 2000))
        timeout = max(60, min(int(body.get("timeout", 900)), 7200))
        decks = [d for d in (body.get("decks") or []) if d]
        if decks and len(decks) < len(lineup):
            raise ValueError("a deck pool needs at least one deck per seat")
        # checked against the files themselves, so it holds before any worker has said which precons it knows
        unknown = [d for d in decks if not (d.endswith(".dck") if os.path.isabs(d) else d not in ("", ".", "..") and "/" not in d)
                   or not os.path.isfile(deck_file(d))]
        if unknown:
            raise ValueError(f"unknown decks: {', '.join(unknown[:3])}")
        seed = int(body.get("seed") or random.randrange(1, 2 ** 31))
        eid = self.db.x("INSERT INTO experiments(name,notes,lineup,deals,seed,timeout,decks,status,created) VALUES(?,?,?,?,?,?,?,?,?)",
                        (body.get("name") or "Experiment", body.get("notes") or "",
                         json.dumps([{"profile": s["profile"], "search": s["search"]} for s in lineup]),
                         deals, seed, timeout, json.dumps(decks), "queued", now()))
        self.kick()
        return eid

    def experiment_action(self, eid, action):
        exp = self.db.one("SELECT * FROM experiments WHERE id=?", (eid,))
        if not exp:
            raise ValueError("no such experiment")
        if action == "pause" and exp["status"] == "queued":
            self.db.x("UPDATE experiments SET status='paused' WHERE id=?", (eid,))
        elif action == "resume" and exp["status"] in ("paused", "cancelled"):
            self.db.x("UPDATE experiments SET status='queued' WHERE id=?", (eid,))
            self.check_done()
            self.kick()
        elif action == "stop":
            self.db.x("UPDATE experiments SET status='cancelled', finished=? WHERE id=?", (now(), eid))
        elif action == "extend":
            self.db.x("UPDATE experiments SET deals=deals+?, status='queued' WHERE id=?", (25, eid))
            self.kick()
        elif action == "delete":
            if any(w.game_meta and w.game_meta["exp"] == eid for w in self.workers.values()):
                raise ValueError("stop it and wait for its running games first")
            self.db.x("DELETE FROM games WHERE exp=?", (eid,))
            self.db.x("DELETE FROM experiments WHERE id=?", (eid,))
        else:
            raise ValueError(f"cannot {action} a {exp['status']} experiment")

    # ---- views
    def state(self):
        with self.lock:
            workers = [w.view() for w in sorted(self.workers.values(), key=lambda w: w.idx)]
        engine = engine_fingerprint()
        exps = self.db.q("""SELECT e.*, (SELECT COUNT(*) FROM games g WHERE g.exp=e.id AND g.status!='running') done,
                            (SELECT COUNT(*) FROM games g WHERE g.exp=e.id AND g.status='running') running
                            FROM experiments e ORDER BY e.id DESC""")
        recent = self.db.q("SELECT ms, finished FROM games WHERE status IN ('ok','draw','timeout') AND finished>? ORDER BY finished DESC",
                           (now() - 3600,))
        total = self.db.one("SELECT COUNT(*) n FROM games WHERE status!='running'")["n"]
        remaining = sum(e["deals"] * seats_of(e) - e["done"] for e in exps if e["status"] == "queued")
        active = sum(1 for w in workers if w["state"] in ("playing", "idle", "booting"))
        avg_ms = (sum(r["ms"] or 0 for r in recent[:40]) / len(recent[:40])) if recent else None
        eta = remaining * avg_ms / 1000 / max(1, active) if (avg_ms and active) else None
        pools, sources = deck_pools(), deck_sources()
        for e in exps:
            e["lineup"] = json.loads(e["lineup"])
            e["seats"] = len(e["lineup"])
            e["decks"] = json.loads(e["decks"] or "[]")
        return {
            "now": now(), "target": self.target, "workers": workers, "alert": self.alert,
            "engine": self.db.one("SELECT * FROM engines WHERE hash=?", (engine,)) or {"hash": engine, "label": "(not used yet)"},
            "experiments": exps, "gamesTotal": total, "gamesLastHour": len(recent), "avgGameSec": avg_ms / 1000 if avg_ms else None,
            "remaining": remaining, "etaSec": eta, "decks": self.decks, "profiles": self.profile_list(),
            "searchModes": SEARCH_MODES, "heapMb": self.heap_mb, "cores": os.cpu_count(),
            "pools": pools, "poolInfo": {d: deck_info(d, sources) for b in pools.values() for d in b},
        }

    def profile_list(self):
        out = []
        for name in builtin_profiles() + lab_profiles():
            text = open(profile_path(name)).read()
            builtin = name in builtin_profiles()
            meta = profile_meta(text)
            item = {"name": name, "builtin": builtin, "hash": profile_hash(text), "base": meta.get("base"),
                    "note": meta.get("note", "")}
            base = item["base"] if not builtin else ("Default" if name != "Default" else None)
            if base:
                b = parse_profile(open(profile_path(base)).read())
                p = parse_profile(text)
                item["diffBase"] = base
                item["diff"] = [{"key": k, "base": b.get(k), "value": v} for k, v in p.items() if b.get(k) != v] + \
                               [{"key": k, "base": v, "value": None} for k, v in b.items() if k not in p]
            out.append(item)
        return out

    def save_profile(self, body):
        name = (body.get("name") or "").strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{1,39}", name):
            raise ValueError("name: letters, digits, - and _, starting with a letter")
        if name in builtin_profiles():
            raise ValueError("that is one of Forge's own profiles; pick another name")
        base = body.get("base") or "Default"
        if base not in builtin_profiles() + lab_profiles():
            raise ValueError("unknown base profile")
        keys = {k["key"] for k in profile_keys()}
        overrides = {}
        for line in (body.get("overrides") or "").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise ValueError(f"not KEY=VALUE: {line}")
            k, v = (s.strip() for s in line.split("=", 1))
            if k not in keys:
                raise ValueError(f"unknown setting {k}")
            overrides[k] = v
        base_text = open(profile_path(base)).read()
        lines, seen = [], set()
        for line in base_text.splitlines():
            if re.match(r"#\s*lab-", line):
                continue
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k = s.split("=", 1)[0].strip()
                if k in overrides:
                    line = f"{k}={overrides[k]}"
                    seen.add(k)
            lines.append(line)
        extra = [f"{k}={v}" for k, v in overrides.items() if k not in seen]
        note = (body.get("note") or "").replace("\n", " ").strip()
        header = [f"# lab-base: {base}", f"# lab-note: {note}", f"# lab-created: {time.strftime('%Y-%m-%d %H:%M')}"]
        os.makedirs(PROFILES_DIR, exist_ok=True)
        with open(os.path.join(PROFILES_DIR, name + ".ai"), "w") as f:
            f.write("\n".join(header + lines + (["", "# lab overrides"] + extra if extra else [])) + "\n")
        self.profiles_changed()

    def delete_profile(self, name):
        p = os.path.join(PROFILES_DIR, name + ".ai")
        if not os.path.exists(p):
            raise ValueError("only lab profiles can be deleted")
        used = [e["name"] for e in self.db.q("SELECT name, lineup FROM experiments WHERE status IN ('queued','paused')")
                if any(s["profile"] == name for s in json.loads(e["lineup"]))]
        if used:
            raise ValueError(f"used by an unfinished experiment: {used[0]}")
        os.remove(p)
        self.profiles_changed()

    def experiment(self, eid):
        exp = self.db.one("SELECT * FROM experiments WHERE id=?", (eid,))
        if not exp:
            raise ValueError("no such experiment")
        exp["lineup"] = json.loads(exp["lineup"])
        exp["seats"] = n_seats = len(exp["lineup"])
        exp["decks"] = json.loads(exp["decks"] or "[]")
        agents = {a["id"]: a for a in self.db.q("SELECT * FROM agents")}
        games = self.db.q("SELECT id,slot,deal,rot,decks,agents,status,winner,turns,ms,started,finished,worker,detail FROM games WHERE exp=? ORDER BY finished", (eid,))
        specs = []
        for s in exp["lineup"]:
            k = f"{s['profile']}·{s['search']}"
            if k not in specs:
                specs.append(k)
        stats = {k: {"spec": k, "seats": sum(1 for s in exp["lineup"] if f"{s['profile']}·{s['search']}" == k),
                     "games": 0, "wins": 0, "turnMs": 0, "ownTurns": 0, "engines": set()} for k in specs}
        series = {k: [] for k in specs}
        counts = {"ok": 0, "draw": 0, "timeout": 0, "error": 0, "crash": 0, "running": 0}
        n_done = 0
        turns, minutes = [], []
        for g in games:
            counts[g["status"]] = counts.get(g["status"], 0) + 1
            g["decks"] = json.loads(g["decks"])
            g["agents"] = json.loads(g["agents"])
            d = json.loads(g["detail"]) if g["detail"] else {}
            g["seatInfo"] = d.get("seats")
            g["error"] = d.get("error")
            g["winCondition"] = d.get("winCondition")
            g["mcFailures"] = d.get("mcFailures")
            g["seatSpecs"] = [f"{agents[a]['profile']}·{agents[a]['search']}" for a in g["agents"]]
            del g["detail"]
            if g["status"] != "ok":
                continue
            n_done += 1
            turns.append(g["turns"] or 0)
            minutes.append((g["ms"] or 0) / 60000)
            for seat, a in enumerate(g["agents"]):
                k = g["seatSpecs"][seat]
                st = stats[k]
                st["games"] += 1
                st["engines"].add(agents[a]["engine"])
                if g["winner"] == seat:
                    st["wins"] += 1
                si = (g["seatInfo"] or [{}] * n_seats)[seat]
                st["turnMs"] += si.get("turnMs", 0)
                st["ownTurns"] += si.get("ownTurns", 0)
            for k in specs:
                st = stats[k]
                lo, hi = wilson(st["wins"], st["games"])
                series[k].append({"n": n_done, "p": st["wins"] / st["games"] if st["games"] else None, "lo": lo, "hi": hi})
        for st in stats.values():
            st["engines"] = sorted(st["engines"])
            st["share"] = st["wins"] / st["games"] if st["games"] else None
            st["lo"], st["hi"] = wilson(st["wins"], st["games"])
            st["secPerTurn"] = st["turnMs"] / st["ownTurns"] / 1000 if st["ownTurns"] else None
        # thin long series for the chart
        for k, s in series.items():
            if len(s) > 240:
                step = len(s) / 240
                series[k] = [s[int(i * step)] for i in range(240)] + [s[-1]]
        verdict = None
        # one AI against a table of another; one on one, the first seat of the lineup is the candidate
        once = [k for k in specs if stats[k]["seats"] == 1]
        if len(specs) == 2 and (len(once) == 1 or n_seats == 2):
            cand = specs[0] if n_seats == 2 else once[0]
            c = stats[cand]
            other = [k for k in specs if k != cand][0]
            verdict = {"candidate": cand, "field": other, **challenge_verdict(c["wins"], c["games"], n_seats)}
        games.reverse()
        return {"experiment": exp, "stats": [stats[k] for k in specs], "series": series, "counts": counts,
                "avgTurns": sum(turns) / len(turns) if turns else None,
                "avgMinutes": sum(minutes) / len(minutes) if minutes else None,
                "verdict": verdict, "games": games[:300]}

    def analysis(self, seats=4):
        key = self.db.one("SELECT COUNT(*) n, MAX(finished) f FROM games WHERE status!='running'")
        key = (key["n"], key["f"])
        if self._analysis[0] != key:
            self._analysis = (key, {})
        cache = self._analysis[1]
        if seats not in cache:
            cache[seats] = analyse(self.db, seats)
        return cache[seats]


# -------------------------------------------------------------------------------------------------------- statistics

def wilson(k, n, z=1.96):
    if not n:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def challenge_verdict(wins, games, seats=4):
    """One agent against a table of copies of another: is its win share different from the 1 in `seats` an equal AI
    gets (25% of four-player tables, 50% one on one)?"""
    even = 1 / seats
    unit = "tables" if seats > 2 else "games"
    if not games:
        return {"state": "waiting", "text": "No finished games yet."}
    lo, hi = wilson(wins, games)
    p = wins / games
    if lo > even:
        return {"state": "better", "text": f"Stronger: wins {p:.0%} of {unit} (95% range {lo:.0%}–{hi:.0%}); an equal AI wins {even:.0%}."}
    if hi < even:
        return {"state": "worse", "text": f"Weaker: wins {p:.0%} of {unit} (95% range {lo:.0%}–{hi:.0%}); an equal AI wins {even:.0%}."}
    # rough number of games until a difference this large would be clear
    need = None
    if abs(p - even) >= 0.01:
        need = int(math.ceil(1.96 ** 2 * p * (1 - p) / (p - even) ** 2))
    more = f" At this rate, about {need} games would settle it." if need and need > games else ""
    return {"state": "unclear", "text": f"Not clear yet: {p:.0%} of {unit} (95% range {lo:.0%}–{hi:.0%}) includes the {even:.0%} of an equal AI.{more}"}


def fit_ratings(games, agent_ids, seats=4, iters=300):
    """Plackett-Luce, winner only: P(seat wins) = s_winner / sum(s at the table). Each agent also gets one virtual
    deal against a table of reference players of strength 1 (as many games as seats, one of them won), which keeps agents with few
    games near average instead of at infinity. Returns {agent: (log strength, standard error)}."""
    s = {a: 1.0 for a in agent_ids}
    wins = {a: 1.0 for a in agent_ids}  # the virtual win
    for g in games:
        wins[g["agents"][g["winner"]]] += 1
    for _ in range(iters):
        denom = {a: seats / (s[a] + seats - 1.0) for a in agent_ids}  # the virtual deal: a and seats-1 references
        for g in games:
            tot = sum(s[a] for a in g["agents"])
            for a in set(g["agents"]):
                denom[a] += g["agents"].count(a) / tot
        new = {a: wins[a] / denom[a] for a in agent_ids}
        delta = max(abs(math.log(new[a] / s[a])) for a in agent_ids) if agent_ids else 0
        s = new
        if delta < 1e-7:
            break
    info = {a: seats * (s[a] / (s[a] + seats - 1)) * (1 - s[a] / (s[a] + seats - 1)) for a in agent_ids}
    for g in games:
        tot = sum(s[a] for a in g["agents"])
        for a in set(g["agents"]):
            p = g["agents"].count(a) * s[a] / tot
            info[a] += p * (1 - p)
    return {a: (math.log(s[a]), 1 / math.sqrt(info[a])) for a in agent_ids}


def analyse(db, seats=4):
    """Ratings and tables from the finished games with `seats` players at the table."""
    agents = {a["id"]: a for a in db.q("SELECT * FROM agents")}
    engines = db.q("SELECT * FROM engines ORDER BY first_seen")
    eng_order = {e["hash"]: i for i, e in enumerate(engines)}
    eng_label = {e["hash"]: e["label"] for e in engines}
    rows = db.q("SELECT id, agents, winner, turns, ms, status, decks, detail, finished FROM games WHERE status!='running'")
    games, all_games = [], []
    for r in rows:
        r["agents"] = json.loads(r["agents"])
        if len(r["agents"]) != seats:
            continue
        r["decks"] = json.loads(r["decks"])
        r["detail"] = json.loads(r["detail"]) if r["detail"] else {}
        all_games.append(r)
        if r["status"] == "ok" and r["winner"] is not None and r["winner"] >= 0:
            games.append(r)
    played = sorted({a for g in games for a in g["agents"]})
    fit = fit_ratings(games, played, seats) if played else {}

    # anchor: the app's AI (Default, desktop max) on the newest engine that has played, else the busiest agent
    seat_games = {a: 0 for a in played}
    win_count = {a: 0 for a in played}
    turn_ms = {a: 0 for a in played}
    own_turns = {a: 0 for a in played}
    for g in games:
        for seat, a in enumerate(g["agents"]):
            seat_games[a] += 1
            si = (g["detail"].get("seats") or [{}] * seats)[seat]
            turn_ms[a] += si.get("turnMs", 0)
            own_turns[a] += si.get("ownTurns", 0)
        win_count[g["agents"][g["winner"]]] += 1
    anchors = [a for a in played if (agents[a]["profile"], agents[a]["search"]) == ANCHOR]
    anchor = max(anchors, key=lambda a: (eng_order.get(agents[a]["engine"], -1), seat_games[a])) if anchors else \
        (max(played, key=lambda a: seat_games[a]) if played else None)
    k = 400 / math.log(10)
    board = []
    for a in played:
        ag = agents[a]
        lg, se = fit[a]
        rel = lg - fit[anchor][0]
        sa = math.exp(lg)
        sb = math.exp(fit[anchor][0])
        board.append({
            "id": a, "profile": ag["profile"], "search": ag["search"], "engine": ag["engine"],
            "engineLabel": eng_label.get(ag["engine"], ag["engine"]), "profileHash": ag["profile_hash"],
            "rating": rel * k, "ci": 1.96 * se * k,
            "tableWin": sa / (sa + (seats - 1) * sb),
            "seatGames": seat_games[a], "wins": win_count[a],
            "secPerTurn": turn_ms[a] / own_turns[a] / 1000 if own_turns[a] else None,
            "anchor": a == anchor,
        })
    board.sort(key=lambda b: -b["rating"])

    # matrix: modelled share of tables won by the row agent against three copies of the column agent
    top = [b for b in board if b["seatGames"] >= 8][:8] or board[:8]
    matrix = {"agents": [b["id"] for b in top], "cells": []}
    for r in top:
        row = []
        for c in top:
            sr, sc = math.exp(fit[r["id"]][0]), math.exp(fit[c["id"]][0])
            row.append(sr / (sr + (seats - 1) * sc))
        matrix["cells"].append(row)

    # progress across engine builds: one line per profile·search
    lines = {}
    for b in board:
        lines.setdefault(f"{b['profile']}·{b['search']}", []).append(b)
    timeline = {"engines": [{"hash": e["hash"], "label": e["label"], "first_seen": e["first_seen"]} for e in engines
                            if any(b["engine"] == e["hash"] for b in board)],
                "series": []}
    for name, bs in sorted(lines.items(), key=lambda kv: -sum(b["seatGames"] for b in kv[1])):
        best = {}
        for b in bs:
            if b["engine"] not in best or b["seatGames"] > best[b["engine"]]["seatGames"]:
                best[b["engine"]] = b
        timeline["series"].append({"name": name, "points": [{"engine": e, "rating": b["rating"], "ci": b["ci"], "games": b["seatGames"]}
                                                            for e, b in sorted(best.items(), key=lambda kv: eng_order.get(kv[0], 0))]})

    # decks
    deck = {}
    for g in games:
        for seat, d in enumerate(g["decks"]):
            e = deck.setdefault(d, {"deck": d, "games": 0, "wins": 0})
            e["games"] += 1
            e["wins"] += g["winner"] == seat
    sources = deck_sources()
    for e in deck.values():
        e.update(deck_info(e["deck"], sources))
    decks = sorted(deck.values(), key=lambda e: (-(e["wins"] / e["games"]), -e["games"]))

    # how players lose and how games are won
    loss, wincond = {}, {}
    for g in games:
        for si in g["detail"].get("seats") or []:
            if si.get("lossReason"):
                loss[si["lossReason"]] = loss.get(si["lossReason"], 0) + 1
        wc = g["detail"].get("winCondition") or "?"
        wincond[wc] = wincond.get(wc, 0) + 1

    # health per engine build
    health = {}
    for g in all_games:
        eng = agents[g["agents"][0]]["engine"] if g["agents"] else "?"
        h = health.setdefault(eng, {"engine": eng, "label": eng_label.get(eng, eng), "games": 0, "ok": 0, "draw": 0,
                                    "timeout": 0, "error": 0, "crash": 0, "mcFailures": 0, "minutes": 0.0, "turns": 0})
        h["games"] += 1
        h[g["status"]] = h.get(g["status"], 0) + 1
        h["mcFailures"] += g["detail"].get("mcFailures") or 0
        if g["status"] == "ok":
            h["minutes"] += (g["ms"] or 0) / 60000
            h["turns"] += g["turns"] or 0
    for h in health.values():
        h["avgMinutes"] = h["minutes"] / h["ok"] if h["ok"] else None
        h["avgTurns"] = h["turns"] / h["ok"] if h["ok"] else None
    health = sorted(health.values(), key=lambda h: eng_order.get(h["engine"], 0))

    return {"board": board, "anchor": anchor, "matrix": matrix, "timeline": timeline, "decks": decks,
            "loss": sorted(loss.items(), key=lambda kv: -kv[1]), "winConditions": sorted(wincond.items(), key=lambda kv: -kv[1]),
            "health": health, "games": len(games), "engines": engines, "seats": seats}


# ------------------------------------------------------------------------------------------------------------ http

class Handler(BaseHTTPRequestHandler):
    lab = None

    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def guarded(self, fn):
        try:
            fn()
        except ValueError as ex:
            self.reply(400, {"error": str(ex)})
        except Exception as ex:  # keep serving
            import traceback
            traceback.print_exc()
            self.reply(500, {"error": repr(ex)})

    def do_GET(self):
        self.guarded(self.get)

    def do_POST(self):
        # only the dashboard itself may change things (no cross-site form posts)
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(415, {"error": "JSON only"})
        self.guarded(self.post)

    def do_DELETE(self):
        self.guarded(self.delete)

    def get(self):
        u = urlparse(self.path)
        p = u.path
        lab = self.lab
        if p == "/":
            return self.reply(200, open(DASHBOARD, "rb").read(), "text/html")
        if p == "/api/state":
            return self.reply(200, lab.state())
        if p == "/api/analysis":
            seats = int((parse_qs(u.query).get("seats") or ["4"])[0])
            if seats not in TABLES:
                raise ValueError("seats: 4 or 2")
            return self.reply(200, lab.analysis(seats))
        if p == "/api/profile-keys":
            return self.reply(200, profile_keys())
        m = re.fullmatch(r"/api/experiments/(\d+)", p)
        if m:
            return self.reply(200, lab.experiment(int(m.group(1))))
        m = re.fullmatch(r"/api/games/(\d+)/log", p)
        if m:
            f = os.path.join(LOG_DIR, f"{int(m.group(1))}.log")
            return self.reply(200, open(f).read() if os.path.exists(f) else "(no log)", "text/plain")
        m = re.fullmatch(r"/api/profiles/([A-Za-z0-9_-]+)", p)
        if m:
            name = m.group(1)
            if name not in builtin_profiles() + lab_profiles():
                raise ValueError("no such profile")
            return self.reply(200, open(profile_path(name)).read(), "text/plain")
        self.reply(404, {"error": "not found"})

    def post(self):
        p = urlparse(self.path).path
        b = self.body()
        lab = self.lab
        if p == "/api/workers":
            lab.set_target(b.get("count", 0))
            return self.reply(200, {"ok": True})
        if p == "/api/experiments":
            return self.reply(200, {"id": lab.create_experiment(b)})
        m = re.fullmatch(r"/api/experiments/(\d+)/(\w+)", p)
        if m:
            lab.experiment_action(int(m.group(1)), m.group(2))
            return self.reply(200, {"ok": True})
        if p == "/api/profiles":
            lab.save_profile(b)
            return self.reply(200, {"ok": True})
        if p == "/api/engine-label":
            lab.db.x("UPDATE engines SET label=? WHERE hash=?", ((b.get("label") or "").strip()[:60] or "Build", b.get("hash")))
            lab._analysis = (None, None)
            return self.reply(200, {"ok": True})
        self.reply(404, {"error": "not found"})

    def delete(self):
        m = re.fullmatch(r"/api/profiles/([A-Za-z0-9_-]+)", urlparse(self.path).path)
        if m:
            self.lab.delete_profile(m.group(1))
            return self.reply(200, {"ok": True})
        self.reply(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--workers", type=int, default=0, help="games to play at once from the start (default 0: start them from the dashboard)")
    ap.add_argument("--heap", type=int, default=2560, help="memory per worker JVM in MB")
    args = ap.parse_args()
    os.makedirs(RUN, exist_ok=True)
    lab = Lab(DB(os.path.join(RUN, "lab.db")), args.heap)
    Handler.lab = lab
    if args.workers:
        lab.set_target(args.workers)
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"AI lab on http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with lab.lock:
            for w in lab.workers.values():
                w.retire = True
                w.kill()


if __name__ == "__main__":
    main()
