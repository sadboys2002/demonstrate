#!/usr/bin/env python3
"""Records the app's short animations, which a still picture can't show: life lost and gained, poison, a Saga's
chapter, a card turning over, a meld, and the planar die's two glows.

Each is a run of pictures taken by the app's own test step ({"frames": ...} in DEMONSTRATE_SCRIPT) while a scripted
game makes the thing happen, put together as build/motion/<name>.gif; the pictures stay in build/motion/<name>/.

usage: design/snap-motion.py [--app <binary>] [name ...]      (default: all; see CLIPS)
Takes about four minutes. Test runs leave your settings and decks alone (Prefs.testRun)."""
import glob, importlib.util, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "build/motion")
spec = importlib.util.spec_from_file_location("snap_screens", os.path.join(HERE, "snap-screens.py"))
screens = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screens)
board, game = screens.board, screens.game

LANDS = "Forest;Forest;Island;Island;Plains;Plains;Swamp;Mountain;Mountain"


def frames(name, count=18, on="animation"):
    step = {"frames": f"@{name}", "count": count, "every": 0.1}   # a picture takes about 0.15 s itself: four a second
    if on: step.update(on=on, wait=40)
    return step


def cast(card, *more):
    """Click a card of mine, then OK twice (to pay, then to let it resolve), with whatever comes between."""
    return [{"card": card, "of": 0}, {"sleep": 1}, *more, {"ok": True}, {"sleep": 1}, {"ok": True}, {"sleep": 3}]


# name, title, hooks, steps; "@name" is where that clip's pictures go
CLIPS = [
    ("life-loss", "Life lost", {}, game(
        frames("life-loss"), *cast("Shock", {"player": 3}, {"sleep": 1}),
        start=board(p0battlefield=LANDS, p0hand="Shock"))),
    ("life-gain", "Life gained", {}, game(
        frames("life-gain"), *cast("Chaplain's Blessing"),
        start=board(p0battlefield=LANDS, p0hand="Chaplain's Blessing"))),
    ("poison", "Poison counters", {}, game(
        frames("poison"), *cast("Prologue to Phyresis"),
        start=board(p0battlefield=LANDS, p0hand="Prologue to Phyresis"))),
    ("chapter", "A Saga's chapter", {}, game(
        frames("chapter"), *cast("History of Benalia"),
        start=board(p0battlefield=LANDS, p0hand="History of Benalia"))),
    ("flip", "A card turning over", {}, game(
        frames("flip", count=12), *cast("Kessig Prowler"),
        start=board(p0battlefield=LANDS + ";Kessig Prowler", p0hand=""))),
    ("meld", "A meld", {}, game(
        frames("meld", count=14), {"until": "MAIN2"}, *[s for _ in range(4) for s in ({"ok": True}, {"sleep": 1.5})], {"sleep": 3},
        # the opponents have nothing to attack with: their turns go by after the meld, and nobody's life should move
        start=board(p0battlefield=LANDS + ";Gisela, the Broken Blade;Bruna, the Fading Light", p0hand="",
                    p1battlefield="Island;Island", p2battlefield="Swamp;Mountain", p3battlefield="Plains"))),
    ("die-chaos", "Planar die: chaos", {"DEMONSTRATE_PLANECHASE": "1"}, [
        {"sleep": 4}, frames("die-chaos", count=14, on=None), {"roll": "Chaos"}, {"sleep": 3}, {"quit": True}]),
    ("die-walk", "Planar die: planeswalk", {"DEMONSTRATE_PLANECHASE": "1"}, [
        {"sleep": 4}, frames("die-walk", count=14, on=None), {"roll": "Planeswalk"}, {"sleep": 3}, {"quit": True}]),
]


def main():
    args = sys.argv[1:]
    app = os.path.join(ROOT, "app/.build/release/Demonstrate")
    if args[:1] == ["--app"]:
        app, args = os.path.abspath(args[1]), args[2:]
    want = set(args)
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="motion-")
    gif = os.path.join(tmp, "gif")
    subprocess.run(["swiftc", "-O", "-o", gif, os.path.join(HERE, "gif.swift")], check=True)
    base = {k: v for k, v in os.environ.items() if not k.startswith("DEMONSTRATE_")}
    base["DEMONSTRATE_ROOT"] = ROOT
    made = []
    for name, title, hooks, steps in CLIPS:
        if want and name not in want:
            continue
        folder = os.path.join(OUT, name)
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        steps = [dict(s) for s in steps]
        for s in steps:
            if str(s.get("frames", "")).startswith("@"):
                s["frames"] = os.path.join(folder, s["frames"][1:])
        script = os.path.join(tmp, name + ".jsonl")
        open(script, "w").write("\n".join(json.dumps(s, ensure_ascii=False) for s in steps))
        env = dict(base, DEMONSTRATE_AUTOSTART="1", DEMONSTRATE_SCRIPT=script, **hooks)
        print(f"{name:11} ", end="", flush=True)
        try:
            subprocess.run([app], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        except subprocess.TimeoutExpired:
            print("(timed out) ", end="")
        pictures = sorted(glob.glob(os.path.join(folder, "*.png")))
        if pictures:
            subprocess.run([gif, os.path.join(OUT, name + ".gif"), "0.25", "1280", *pictures], check=True)
            made.append({"name": name, "title": title, "file": f"build/motion/{name}.gif", "frames": len(pictures)})
        print(f"{len(pictures)} pictures" if pictures else "NOTHING HAPPENED")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{len(made)} clips in build/motion/")


if __name__ == "__main__":
    main()
