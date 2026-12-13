#!/usr/bin/env python3
"""Writes docs/brand-guide.html from app/Resources/demonstrate.tokens.json.

The guide shows the choices the app's look is made of: the wordmark, the colors and what each means, the type
sizes, corner radii, surfaces and the shared controls. Every value is read from the token file, so run this again
after the tokens change:

    python3 design/brand-guide.py
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKENS = os.path.join(ROOT, "app/Resources/demonstrate.tokens.json")
OUT = os.path.join(ROOT, "docs/brand-guide.html")

D = json.load(open(TOKENS))["Demonstrate"]


def node(path):
    x = D
    for k in path.split("."):
        x = x[k]
    return x


def value(path):
    """A token's value with {references} followed."""
    v = node(path)["$value"]
    m = re.fullmatch(r"\{(.+)\}", v)
    return value(m.group(1)) if m else v


def num(path):
    return float(value(path))


def px(path):
    n = num(path)
    return f"{n:g}"


def color(name):
    return value("color." + name)[:7]


def swatch(name, label, meaning):
    c = value("color." + name)
    return (f'<div class="sw"><div class="chip" style="background:{c[:7]}"></div>'
            f'<div><b>{html.escape(label)}</b><code>{c}</code><p>{html.escape(meaning)}</p><small>color.{name}</small></div></div>')


def group(names):
    return "".join(f'<div class="dot" title="color.{g}.{k}"><i style="background:{color(g + "." + k)}"></i>{html.escape(label)}</div>'
                   for g, k, label in names)


accent, accent_ink, on_accent = color("base.accent"), color("base.accentInk"), color("base.onAccent")
table, panel, well = color("base.table"), color("base.panel"), color("base.well")
ink, dim = color("base.ink"), color("base.dim")

TYPE = [
    ("Wordmark", "font.menu.hero.title", 800, "Demonstrate"),
    ("Page title", "font.menu.pageTitle", 700, "Commander"),
    ("Main row", "font.menu.row.titleProminent", 600, "Play"),
    ("Action headline", "font.prompt.title", 700, "Your move"),
    ("Row title", "font.menu.row.title", 600, "Stats"),
    ("Body", "font.prompt.message", 500, "Choose up to two creatures to sacrifice"),
    ("Control", "font.button.regular", 500, "End Turn"),
    ("Detail", "font.menu.row.detail", 400, "A game of Commander or a booster draft"),
    ("Group heading", "font.group.title", 600, "OPPONENTS' PLAY"),
]
RADII = [("Controls", "radius.button"), ("Cards and groups", "radius.group"), ("Rows and seats", "radius.menu.row")]

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Demonstrate brand guide</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {{ --accent:{accent}; --accentInk:{accent_ink}; --onAccent:{on_accent}; --table:{table}; --panel:{panel}; --well:{well}; --ink:{ink}; --dim:{dim}; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:radial-gradient(1200px 700px at 50% 0, #1b2528, var(--table)); background-color:var(--table); color:var(--ink);
  font:14px/1.5 -apple-system, "SF Pro Text", "Helvetica Neue", Arial, sans-serif; }}
main {{ max-width:980px; margin:0 auto; padding:56px 28px 80px; }}
h1 {{ font-size:{px("font.menu.hero.title")}px; font-weight:800; letter-spacing:-0.03em; margin:0; }}
h2 {{ font-size:{px("font.menu.pageTitle")}px; letter-spacing:-0.01em; margin:56px 0 6px; }}
h3 {{ font-size:11px; letter-spacing:.06em; text-transform:uppercase; color:var(--dim); margin:28px 0 10px; }}
p {{ color:var(--dim); margin:4px 0; max-width:68ch; }}
code, small {{ font:11px ui-monospace, Menlo, monospace; color:var(--dim); }}
.card {{ background:linear-gradient(rgba(255,255,255,.07), rgba(255,255,255,.045)); border:1px solid rgba(255,255,255,.1); border-radius:{px("radius.group")}px; padding:18px; }}
.mark {{ display:flex; align-items:center; gap:14px; }}
.glyph {{ position:relative; width:36px; height:38px; }}
.glyph i {{ position:absolute; width:22px; height:31px; border-radius:5px; top:4px; }}
.glyph i:first-child {{ left:2px; background:var(--accent); opacity:.45; transform:rotate(-14deg); }}
.glyph i:last-child {{ left:10px; background:linear-gradient(135deg, var(--accentInk), var(--accent)); transform:rotate(8deg); box-shadow:0 2px 4px rgba(0,0,0,.35); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill, minmax(290px, 1fr)); gap:12px; }}
.sw {{ display:flex; gap:14px; align-items:flex-start; }}
.chip {{ width:56px; height:56px; border-radius:12px; border:1px solid rgba(255,255,255,.14); flex:none; }}
.sw b {{ display:block; }} .sw code {{ display:block; }} .sw p {{ font-size:12px; margin:2px 0; }}
.dots {{ display:flex; flex-wrap:wrap; gap:8px 16px; }}
.dot {{ display:flex; align-items:center; gap:7px; font-size:12px; color:var(--dim); }}
.dot i {{ width:18px; height:18px; border-radius:50%; border:1px solid rgba(255,255,255,.18); }}
.type div {{ display:grid; grid-template-columns:150px 70px 1fr; align-items:baseline; gap:12px; padding:10px 0; border-bottom:1px solid rgba(255,255,255,.07); }}
.type span {{ color:var(--dim); font-size:12px; }}
.row {{ display:flex; flex-wrap:wrap; gap:14px; align-items:center; }}
.btn {{ height:{px("size.button.large.height")}px; padding:0 {px("space.button.large.padX")}px; border-radius:{px("radius.button")}px; font:500 {px("font.button.large")}px -apple-system, sans-serif;
  color:var(--ink); background:rgba(255,255,255,.09); border:1px solid rgba(255,255,255,.14); }}
.btn.primary {{ color:var(--onAccent); font-weight:600; background:linear-gradient(var(--accent), color-mix(in srgb, var(--accent) 82%, black)); border-color:rgba(255,255,255,.3);
  box-shadow:0 2px 8px color-mix(in srgb, var(--accent) 45%, transparent); }}
.btn.danger {{ color:{color("base.danger")}; }}
.seg {{ display:inline-flex; padding:2px; gap:2px; background:var(--well); border:1px solid rgba(255,255,255,.1); border-radius:{px("radius.segmented")}px; }}
.seg span {{ padding:4px 14px; border-radius:{num("radius.segmented") - 2:g}px; font-size:{px("font.segmented")}px; color:var(--dim); }}
.seg .on {{ background:var(--accent); color:var(--onAccent); font-weight:600; }}
.switch {{ width:{px("size.switch.width")}px; height:{px("size.switch.height")}px; border-radius:99px; background:var(--accent); position:relative; }}
.switch::after {{ content:""; position:absolute; right:2px; top:2px; width:{num("size.switch.height") - 4:g}px; height:{num("size.switch.height") - 4:g}px; border-radius:50%; background:#fff; }}
.pop {{ display:inline-flex; justify-content:space-between; align-items:center; width:240px; height:{px("size.popUp.height")}px; padding:0 10px; border-radius:{px("radius.popUp")}px;
  background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.14); font-size:{px("font.popUp")}px; }}
.pop i {{ color:var(--accentInk); font-style:normal; font-size:10px; }}
.radius {{ width:120px; height:72px; background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.14); display:grid; place-items:center; font-size:12px; color:var(--dim); text-align:center; }}
.surf {{ width:180px; height:92px; display:grid; place-items:center; font-size:12px; color:var(--dim); border:1px solid rgba(255,255,255,.12); border-radius:{px("radius.group")}px; }}
ul {{ color:var(--dim); padding-left:18px; max-width:70ch; }} li {{ margin:4px 0; }} li b {{ color:var(--ink); }}
</style></head><body><main>

<div class="mark"><div class="glyph"><i></i><i></i></div><h1>Demonstrate</h1></div>
<p>Brand guide. Clean and modern: one bold accent on dark, calm surfaces, with the card art left to carry the color.
Built from <code>app/Resources/demonstrate.tokens.json</code> by <code>design/brand-guide.py</code>.</p>

<h2>Wordmark</h2>
<p>The name in the system face at heavy weight, tightly tracked, with two tilted cards in the accent to its left. Keep clear
space of one card-width around it. On pictures, place it over the darkened lower third. Don't recolor the name, stretch it, or use the cards without the name at small sizes.</p>

<h2>Color</h2>
<p>One accent belongs to the app. The other strong colors each mean one thing in a game and are not used for decoration.</p>
<h3>The app</h3>
<div class="grid">
{swatch("base.accent", "Accent", "The main button of a screen, a chosen segment, a switch that is on, whose turn it is.")}
{swatch("base.accentInk", "Accent ink", "The accent as text or a glyph on a dark surface: links, icons, turn lines in the log.")}
{swatch("base.table", "Table", "The window's background, lighter toward the top middle.")}
{swatch("base.panel", "Panel", "Cards, panes and dialogs standing on the table.")}
{swatch("base.well", "Well", "The darkest surface: text fields and the track of a segmented choice.")}
{swatch("base.ink", "Ink", "Main text.")}
{swatch("base.dim", "Dim", "Secondary text, notes, headings of groups.")}
</div>
<h3>In a game</h3>
<div class="grid">
{swatch("base.actionable", "Playable", "A card you can play or use now; a good result.")}
{swatch("base.selectable", "Selectable", "Something a question lets you choose; who has priority.")}
{swatch("base.chosen", "Chosen", "What you have picked; blockers.")}
{swatch("base.danger", "Danger", "Attackers, damage, losses, deleting.")}
{swatch("base.warning", "Warning", "A note that doesn't block: deck import warnings, chaos on the planar die.")}
</div>
<h3>Magic's own colors</h3>
<div class="card"><div class="dots">
{group([("mana", c, "Mana " + c) for c in "WUBRGC"])}
</div><div class="dots" style="margin-top:12px">
{group([("frame", c, "Frame " + c) for c in ["W", "U", "B", "R", "G", "multi", "colorless", "land"]])}
</div><div class="dots" style="margin-top:12px">
{group([("rarity", c, c.capitalize()) for c in ["common", "uncommon", "rare", "mythic", "special"]])}
</div><div class="dots" style="margin-top:12px">
{group([("effect", c, label) for c, label in [("lifeGain", "Life gained"), ("lifeLoss", "Life lost"), ("poison", "Poison"), ("chapter", "Saga chapter"), ("meld", "Meld")]])}
</div><div class="dots" style="margin-top:12px">
{group([("cardBack", c, "Card back " + c) for c in ["top", "bottom", "trim"]])}
</div></div>
<h3>One palette</h3>
<div class="card"><p>Every color comes from one neutral family and six hues: red, orange, gold, green, blue and violet.
A state, an effect, a rarity, a frame and a mana symbol of the same hue are lighter or darker steps of it, not separate
colors. The neutrals lean faintly toward the accent. White and black over a surface come in fixed steps only:
washes at 5, 9, 15 and 25 percent (90 over pictures), shades at 25, 45, 60 and 85 percent.</p></div>

<h2>Type</h2>
<p>One family: the system face (SF Pro on a Mac). Hierarchy comes from size and weight, not from a second typeface.
Titles are heavy and slightly tight; nothing a player has to read is smaller than 11 points. Numbers that change use tabular figures; life totals use the rounded design.</p>
<div class="type card">
{"".join(f'<div><span>{html.escape(n)}</span><code>{px(r)} / {w}</code><b style="font-size:{px(r)}px;font-weight:{w};line-height:1.15;letter-spacing:{"-0.02em" if num(r) >= 20 else "0.05em" if n == "Group heading" else "0"}">{html.escape(s)}</b></div>' for n, r, w, s in TYPE)}
</div>

<h2>Shape and depth</h2>
<p>Corners are continuous (squircle) curves in three sizes. Surfaces are lit from above: a lighter top edge, a soft shadow below. Three levels only.</p>
<div class="row" style="margin-top:14px">
{"".join(f'<div class="radius" style="border-radius:{px(r)}px">{html.escape(n)}<br>{px(r)} pt</div>' for n, r in RADII)}
</div>
<div class="row" style="margin-top:14px">
<div class="surf" style="background:rgba(255,255,255,.055)">Row<br>a tile on a panel</div>
<div class="surf" style="background:var(--panel); box-shadow:0 4px 10px rgba(0,0,0,.35)">Panel<br>stands on the table</div>
<div class="surf" style="background:var(--panel); box-shadow:0 12px 30px rgba(0,0,0,.55)">Floating<br>dialogs, popovers</div>
</div>

<h2>Controls</h2>
<p>Every screen has at most one filled accent button: the thing the screen is there for. Everything beside it is quiet.</p>
<div class="card"><div class="row">
<button class="btn primary">Start game</button><button class="btn">Cancel</button><button class="btn danger">Delete…</button>
<div class="seg"><span>Easy</span><span class="on">Normal</span><span>Hard</span></div>
<div class="switch"></div>
<div class="pop"><span>Random precon</span><i>▲<br>▼</i></div>
</div></div>

<h2>Voice</h2>
<ul>
<li><b>Plain words.</b> Say what a thing does: "Start game", "Move to Trash", "Your move".</li>
<li><b>Sentence case</b> for titles and buttons; capitals only for the small group headings.</li>
<li><b>Say why</b> when something is unavailable ("Save the deck to play it").</li>
<li><b>No exclamation marks</b>, no jokes at the player's expense, no jargon the rules don't use.</li>
</ul>

<h2>Do and don't</h2>
<ul>
<li><b>Do</b> let card art and playmats carry the color; keep the app's own surfaces neutral.</li>
<li><b>Do</b> use the accent for one main action per screen and for "this is on / this is yours".</li>
<li><b>Don't</b> use green, gold, blue or red for decoration: in a game they mean playable, selectable, chosen and danger.</li>
<li><b>Don't</b> add a second typeface, or text under 11 points outside the card tiles.</li>
<li><b>Don't</b> put stock macOS buttons or pop-ups on the app's surfaces; use the shared styles in <code>Style.swift</code>.</li>
</ul>
</main></body></html>
"""

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as f:
    f.write(page)
print("wrote", os.path.relpath(OUT, ROOT))
