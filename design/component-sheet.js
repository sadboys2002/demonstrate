// The component sheet: the app's parts drawn in Penpot with every color, size, radius, line width and type size bound
// to a token, so a token edit in Penpot's Tokens panel shows here at once, the same way it shows in the app (through
// design/tokens-pull.sh). Not a pixel copy of the app: the Reference page has the real screens. This is where tokens
// are tried out side by side.
//
// Run: design/penpot-mcp.py code design/component-sheet.js   (the plugin connected in the file)
// It owns the "Components" page and redraws it from scratch each time.

const PAGE = "Components";
const set = penpot.library.local.tokens.sets.find(s => s.name === "Demonstrate");
if (!set) throw new Error("No Demonstrate token set: run design/tokens-push.sh first");
const T = new Map(set.tokens.map(t => [t.name, t]));
const value = name => {   // a token's number, following aliases
  let v = T.get(name).value;
  for (let i = 0; i < 16 && /^\{.*\}$/.test(v); i++) v = T.get(v.slice(1, -1)).value;
  return parseFloat(v);
};
const RADIUS = ["borderRadiusTopLeft", "borderRadiusTopRight", "borderRadiusBottomRight", "borderRadiusBottomLeft"];
function bind(shape, name, props) {
  const t = T.get(name);
  if (!t) throw new Error("No token " + name);
  shape.applyToken(t, props);
}

// the page, emptied
let page = penpot.currentFile.pages.find(p => p.name === PAGE) ||
  penpot.currentFile.pages.find(p => p.name === "Page 1" && p.root.children.length === 0);
if (!page) page = penpot.createPage();
page.name = PAGE;
await penpot.openPage(page);
[...page.root.children].forEach(s => s.remove());

// --- small builders; positions are absolute, `at` places a shape relative to a parent board
function at(shape, parent, x, y) {
  if (parent) { parent.appendChild(shape); shape.x = parent.x + x; shape.y = parent.y + y; }
  else { shape.x = x; shape.y = y; }
  return shape;
}
function rect(parent, x, y, w, h, o = {}) {
  const r = penpot.createRectangle();
  r.resize(w, h);
  r.fills = o.fill ? [{ fillColor: o.fill, fillOpacity: o.opacity ?? 1 }] : [];
  r.strokes = [];
  at(r, parent, x, y);
  if (o.name) r.name = o.name;
  if (o.fillToken) bind(r, o.fillToken, ["fill"]);
  if (o.w) bind(r, o.w, ["width"]);
  if (o.h) bind(r, o.h, ["height"]);
  if (o.radius) bind(r, o.radius, RADIUS);
  if (o.stroke) {
    r.strokes = [{ strokeColor: o.strokeColor || "#000000", strokeOpacity: o.strokeOpacity ?? 1, strokeWidth: 1, strokeAlignment: "inner" }];
    if (o.stroke !== true) bind(r, o.stroke, ["strokeColor"]);
    if (o.strokeWidth) bind(r, o.strokeWidth, ["strokeWidth"]);
  }
  return r;
}
function circle(parent, x, y, d, o = {}) {
  const e = penpot.createEllipse();
  e.resize(d, d);
  e.fills = [{ fillColor: o.fill || "#888888", fillOpacity: o.opacity ?? 1 }];
  at(e, parent, x, y);
  if (o.fillToken) bind(e, o.fillToken, ["fill"]);
  if (o.size) bind(e, o.size, ["width", "height"]);
  return e;
}
function text(parent, x, y, s, o = {}) {
  const t = penpot.createText(s);
  t.fontFamily = "sourcesanspro";
  t.fontWeight = String(o.weight || 400);
  t.fontSize = String(o.size || 12);
  t.fills = [{ fillColor: o.fill || "#EBEDE6", fillOpacity: o.opacity ?? 1 }];
  t.growType = "auto-width";
  at(t, parent, x, y);
  if (o.font) bind(t, o.font, ["fontSize"]);
  if (o.fillToken) bind(t, o.fillToken, ["fill"]);
  return t;
}
function board(parent, x, y, w, h, name, o = {}) {
  const b = penpot.createBoard();
  b.name = name;
  b.resize(w, h);
  b.fills = o.fill ? [{ fillColor: o.fill, fillOpacity: 1 }] : [];
  b.clipContent = o.clip ?? true;
  at(b, parent, x, y);
  if (o.fillToken) bind(b, o.fillToken, ["fill"]);
  if (o.radius) bind(b, o.radius, RADIUS);
  if (o.w) bind(b, o.w, ["width"]);
  if (o.h) bind(b, o.h, ["height"]);
  if (o.stroke) {
    b.strokes = [{ strokeColor: "#000000", strokeOpacity: o.strokeOpacity ?? 1, strokeWidth: 1, strokeAlignment: "inner" }];
    if (o.stroke !== true) bind(b, o.stroke, ["strokeColor"]);
    if (o.strokeWidth) bind(b, o.strokeWidth, ["strokeWidth"]);
  }
  return b;
}
function section(x, y, w, h, title, note) {
  const s = board(null, x, y, w, h, title, { fillToken: "color.base.table", clip: false });
  text(s, 24, 18, title, { size: 18, weight: 700, fillToken: "color.base.ink" });
  if (note) text(s, 24, 44, note, { size: 11, fillToken: "color.base.dim" });
  return s;
}

const FRAMES = ["W", "U", "B", "R", "G", "multi", "land", "colorless"];
const NAMES = { W: "Savannah Lions", U: "Air Elemental", B: "Sengir Vampire", R: "Shivan Dragon", G: "Llanowar Elves",
  multi: "Bloodbraid Elf", land: "Command Tower", colorless: "Sol Ring" };

// --- 1. colors
{
  const colors = set.tokens.filter(t => t.type === "color").sort((a, b) => a.name.localeCompare(b.name));
  const s = section(0, 0, 1240, 120 + Math.ceil(colors.length / 8) * 84, "Colors", "Every color token, bound: Theme in the app");
  colors.forEach((t, i) => {
    const x = 24 + (i % 8) * 150, y = 80 + Math.floor(i / 8) * 84;
    rect(s, x, y, 136, 40, { fill: "#888888", fillToken: t.name, radius: "radius.tile.corner", stroke: true, strokeOpacity: 0.15 });
    text(s, x, y + 46, t.name.replace(/^color\./, ""), { size: 10, fillToken: "color.base.dim" });
  });
}

// --- 2. card tiles: illustrated, on the battlefield, in each state
function artTile(parent, x, y, frame, state) {
  const w = value("size.tile.width"), h = value("size.tile.height"), bar = value("size.tile.nameBar");
  const lit = state !== "plain";
  const strokeToken = { actionable: "color.base.actionable", selectable: "color.base.selectable", chosen: "color.base.chosen",
    attacked: "color.base.danger" }[state];
  const tile = board(parent, x, y, w, h, `Tile – ${state}`, { radius: "radius.tile.corner", w: "size.tile.width", h: "size.tile.height" });
  rect(tile, 0, bar, w, h - bar, { fill: "#888888", opacity: 0.8, fillToken: `color.frame.${frame}`, w: "size.tile.width", name: "art" });
  rect(tile, 0, 0, w, bar, { fill: "#888888", fillToken: `color.frame.${frame}`, w: "size.tile.width", h: "size.tile.nameBar", name: "name bar" });
  text(tile, value("space.tile.nameBar"), 1, NAMES[frame], { size: 9.5, weight: 600, fill: "#000000", opacity: 0.9, font: "font.tile.artName" });
  const box = rect(tile, w - 30, h - 18, 26, 15, { fill: "#FFFFFF", opacity: 0.92, radius: "radius.tile.strength", name: "strength" });
  text(tile, w - 27, h - 18, "4/4", { size: 11, weight: 700, fill: "#000000", opacity: 0.9, font: "font.tile.strength" });
  // the edge is a shape of its own, on top, so the art never covers it
  rect(tile, 0, 0, w, h, { radius: "radius.tile.corner", w: "size.tile.width", h: "size.tile.height", name: "edge",
    stroke: strokeToken || true, strokeOpacity: lit ? 1 : 0.5, strokeWidth: lit ? "border.tile.lit" : "border.tile.plain" });
  return tile;
}
{
  const states = ["plain", "actionable", "selectable", "chosen", "attacked"];
  const s = section(0, 400, 1240, 300, "Card tiles", "Illustrated style on the battlefield: size.tile.*, radius.tile.corner, border.tile.*, font.tile.artName, font.tile.strength");
  states.forEach((st, i) => {
    const x = 24 + i * 160;
    artTile(s, x, 90, ["G", "W", "U", "R", "B"][i], st);
    text(s, x, 170, st, { size: 11, fillToken: "color.base.dim" });
  });
  // the badges a tile carries
  const bx = 24, by = 210;
  const atk = circle(s, bx, by, 18, { fill: "#C0392B", fillToken: "color.base.danger" });
  text(s, bx + 5, by + 2, "⚡", { size: 10, font: "font.tile.combatIcon", fill: "#FFFFFF" });
  text(s, bx + 26, by + 2, "attacking", { size: 11, fillToken: "color.base.dim" });
  const blk = circle(s, bx + 110, by, 18, { fill: "#2E86DE", fillToken: "color.base.chosen" });
  text(s, bx + 136, by + 2, "blocking", { size: 11, fillToken: "color.base.dim" });
  circle(s, bx + 220, by, 16, { fill: "#000000", opacity: 0.75 });
  text(s, bx + 224, by + 1, "↻", { size: 9, font: "font.tile.tappedIcon", fill: "#FFFFFF" });
  text(s, bx + 244, by + 2, "tapped", { size: 11, fillToken: "color.base.dim" });
  const pill = rect(s, bx + 330, by + 1, 82, 15, { fill: "#C0392B", opacity: 0.9, fillToken: "color.base.danger", radius: "radius.tile.pill" });
  text(s, bx + 334, by + 1, "→ Estrid", { size: 8.5, weight: 700, font: "font.tile.pill", fill: "#FFFFFF" });
  rect(s, bx + 430, by + 1, 92, 15, { fill: "#000000", opacity: 0.72, radius: "radius.tile.pill" });
  text(s, bx + 434, by + 1, "+1/+1 ×2", { size: 8.5, weight: 600, font: "font.tile.pill", fill: "#FFFFFF" });
}

// --- 3. text-only tiles in every frame color
{
  const s = section(0, 760, 1240, 200, "Frames", "Text-only tiles: color.frame.*, font.tile.name, font.tile.badges");
  FRAMES.forEach((f, i) => {
    const x = 24 + i * 150, w = value("size.tile.width"), h = value("size.tile.height");
    const tile = board(s, x, 80, w, h, `Frame – ${f}`, { fill: "#888888", fillToken: `color.frame.${f}`, radius: "radius.tile.corner",
      w: "size.tile.width", h: "size.tile.height", stroke: true, strokeOpacity: 0.5, strokeWidth: "border.tile.plain" });
    text(tile, 5, 4, NAMES[f], { size: 10, weight: 600, fill: "#000000", opacity: 0.88, font: "font.tile.name" });
    if (f !== "land") text(tile, 5, h - 16, "Flying", { size: 9, weight: 400, fill: "#000000", opacity: 0.7, font: "font.tile.badges" });
    text(s, x, 80 + h + 8, f, { size: 11, fillToken: "color.base.dim" });
  });
}

// --- 4. mana
{
  const s = section(0, 1020, 600, 150, "Mana", "color.mana.*, size.mana.*");
  ["W", "U", "B", "R", "G", "C"].forEach((m, i) => {
    const x = 24 + i * 40;
    circle(s, x, 80, 20, { fillToken: `color.mana.${m}`, size: "size.mana.textHand" });
    text(s, x + 6, 82, m, { size: 9, weight: 700, fill: "#000000", opacity: 0.85 });
  });
  ["W", "U", "B", "R", "G", "C"].forEach((m, i) => {
    circle(s, 300 + i * 30, 82, 14, { fillToken: `color.mana.${m}`, size: "size.mana.pool" });
  });
}

// --- 5. a seat panel
{
  const s = section(640, 1020, 600, 290, "Seat", "An opponent's panel: color.base.panel, radius.seat.panel, border.panelEdge, font.seat.*");
  const p = board(s, 24, 80, 420, 180, "Seat panel", { fillToken: "color.base.panel", radius: "radius.seat.panel",
    stroke: "color.base.panelEdge", strokeWidth: "border.panelEdge" });
  text(p, 14, 10, "40", { size: 22, weight: 700, font: "font.seat.life", fillToken: "color.base.ink" });
  text(p, 60, 10, "Estrid, the Masked", { size: 13, weight: 600, font: "font.seat.name", fillToken: "color.base.ink" });
  const b = rect(p, 200, 12, 50, 14, { fillToken: "color.base.danger", radius: "radius.tile.pill" });
  text(p, 204, 12, "ATTACKING", { size: 9, weight: 700, font: "font.seat.badge", fill: "#FFFFFF" });
  text(p, 60, 30, "7 in hand · 92 in library · 0 poison", { size: 10.5, font: "font.seat.counts", fillToken: "color.base.dim" });
  artTile(p, 14, 60, "G", "plain");
}

// --- 6. a question dialog
{
  const s = section(0, 1370, 1240, 420, "Question dialog", "AskView: radius.dialog.*, size.dialog.width, font.dialog.*, border.dialog.chosen, font.help");
  const w = value("size.dialog.width");
  const d = board(s, 24, 80, w, 300, "Dialog", { fillToken: "color.base.panel", radius: "radius.dialog.corner", w: "size.dialog.width",
    stroke: "color.base.panelEdge", strokeWidth: "border.panelEdge" });
  text(d, 18, 16, "Choose up to two creatures to sacrifice", { size: 15, weight: 600, font: "font.dialog.title", fillToken: "color.base.ink" });
  text(d, 18, 42, "Choose 0 to 2", { size: 11, font: "font.help", fillToken: "color.base.dim" });
  ["Llanowar Elves", "Serra Angel", "Sengir Vampire"].forEach((n, i) => {
    const chosen = i === 0;
    const row = rect(d, 18, 66 + i * 60, w - 36, 54, { fill: "#FFFFFF", opacity: chosen ? 0.0 : 0.04, radius: "radius.dialog.row",
      stroke: chosen ? "color.base.selectable" : undefined, strokeWidth: chosen ? "border.dialog.chosen" : undefined });
    if (chosen) row.fills = [{ fillColor: "#3A6EA5", fillOpacity: 0.35 }];
    text(d, 30, 84 + i * 60, n, { size: 12.5, font: "font.dialog.item", fillToken: "color.base.ink" });
  });
  const ok = rect(d, w - 96, 254, 78, 26, { fill: "#FFFFFF", opacity: 0.12, radius: "radius.dialog.row" });
  text(d, w - 80, 258, "Confirm", { size: 13, fillToken: "color.base.ink" });
}

// --- 7. the type scale: every step, how many roles use it
{
  const steps = set.tokens.filter(t => t.name.startsWith("scale.font.")).sort((a, b) => parseFloat(a.value) - parseFloat(b.value));
  const users = {};
  set.tokens.forEach(t => { const m = /^\{(scale\.font\.[^}]+)\}$/.exec(t.value); if (m) (users[m[1]] = users[m[1]] || []).push(t.name); });
  const s = section(1300, 0, 700, 140 + steps.length * 42, "Type scale",
    `${steps.length} sizes in use. Re-point a font.* role at another step to tighten the scale`);
  let y = 80;
  steps.forEach(t => {
    text(s, 24, y, `${t.value}`, { size: 11, fillToken: "color.base.dim" });
    text(s, 70, y, "Shivan Dragon", { size: parseFloat(t.value), weight: 600, font: t.name, fillToken: "color.base.ink" });
    const u = users[t.name] || [];
    text(s, 330, y, `${u.length} role${u.length === 1 ? "" : "s"}: ${u.slice(0, 3).map(n => n.replace(/^font\./, "")).join(", ")}${u.length > 3 ? " …" : ""}`,
      { size: 10, fillToken: "color.base.dim" });
    y += Math.max(42, parseFloat(t.value) + 14);
  });
  s.resize(700, y + 30);
}

return { page: page.name, shapes: page.root.children.length };
