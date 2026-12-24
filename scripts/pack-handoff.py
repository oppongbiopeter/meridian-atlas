#!/usr/bin/env python3
"""Build meridian-preview.html and meridian-atlas.zip for developer handoff."""
from __future__ import annotations

import base64
import json
import os
import re
import zipfile
from pathlib import Path

ROOT = Path("/workspace")
OUT = Path("/workspace/artifacts")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

def parse_countries():
    text = (ROOT / "src/lib/atlas/countries.ts").read_text()
    return re.findall(r'\["(\d+)", "([A-Z]{3})", "([^"]+)", "(\w+)"', text)


def eval_js_object(ts_path: Path, const_name: str, end_marker: str) -> dict:
    src = ts_path.read_text()
    start = src.index(f"const {const_name}")
    end = src.index(end_marker, start)
    body = src[start:end]
    body = re.sub(r"/\*\*.*?\*/", "", body, flags=re.S)
    # strip TS type annotations on the const
    body = re.sub(rf"const {const_name}[^=]*=", f"globalThis.{const_name} =", body, count=1)
    import subprocess

    js = f"{body}\nprocess.stdout.write(JSON.stringify(globalThis.{const_name}))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(r.stderr)
    return json.loads(r.stdout)


def load_metrics_from_ts():
    text = (ROOT / "src/lib/atlas/metrics.ts").read_text()
    # Pull METRICS array by evaluating after light TS stripping
    start = text.index("export const METRICS")
    end = text.index("export const METRIC_BY_ID")
    body = text[start:end]
    body = body.replace("export const METRICS: MetricDef[] =", "globalThis.METRICS =")
    import subprocess

    r = subprocess.run(["node", "-e", body + "\nprocess.stdout.write(JSON.stringify(globalThis.METRICS))"], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("metrics eval failed\n" + r.stderr)
    return json.loads(r.stdout)


def picture_map():
    mapping = {
        "cattle": "cow.jpg",
        "chickens": "chicken.jpg",
        "pigs": "pig.jpg",
        "cereal": "grain.jpg",
        "rice": "rice.jpg",
        "bananas": "banana.jpg",
        "cocoa": "cocoa.jpg",
        "fish": "fish.jpg",
        "farms": "farm.jpg",
        "forest": "tree.jpg",
        "birds": "bird.jpg",
        "mammals": "mammal.jpg",
        "frogs": "frog.jpg",
        "pop": "people.jpg",
        "life": "years.jpg",
    }
    out = {}
    pic_dir = ROOT / "public/kids/pictures"
    for metric, name in mapping.items():
        raw = (pic_dir / name).read_bytes()
        out[metric] = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
    return out


def compact_snapshot():
    snap = json.loads((ROOT / "src/data/owid-snapshot.json").read_text())
    countries = []
    for cid, iso3, name, region in parse_countries():
        values = {}
        for mid, block in snap["metrics"].items():
            obs = (block.get("values") or {}).get(iso3)
            if obs and "v" in obs:
                values[mid] = obs["v"]
        years = {
            mid: (block.get("values") or {}).get(iso3, {}).get("y")
            for mid, block in snap["metrics"].items()
            if (block.get("values") or {}).get(iso3)
        }
        countries.append(
            {
                "id": cid,
                "iso3": iso3,
                "name": name,
                "region": region,
                "values": values,
                "years": {k: v for k, v in years.items() if v},
            }
        )
    sources = {
        mid: {
            "year": block.get("latestYear"),
            "short": block.get("citationShort"),
            "unit": block.get("unit"),
            "n": block.get("n"),
        }
        for mid, block in snap["metrics"].items()
    }
    return countries, sources, snap.get("attribution", "Our World in Data")


def kids_words():
    return eval_js_object(
        ROOT / "src/lib/atlas/kids-words.ts",
        "KIDS_WORDS",
        "export function kidsWordFor",
    )


def langs():
    lang = eval_js_object(ROOT / "src/lib/atlas/languages.ts", "LANG", "const ISO3_LANG")
    iso = eval_js_object(ROOT / "src/lib/atlas/languages.ts", "ISO3_LANG", "const FALLBACK")
    return lang, iso


def i18n():
    return eval_js_object(ROOT / "src/lib/atlas/word-i18n.ts", "I18N", "export function localWord")


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Meridian — preview</title>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet"/>
<script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
<script src="https://cdn.jsdelivr.net/npm/topojson-client@3"></script>
<script src="https://cdn.jsdelivr.net/npm/globe.gl@2.41.4"></script>
<style>
:root {
  --bg:#090b0e; --fg:#eceff3; --card:#12151a; --muted:#8b939e; --line:rgba(236,239,243,.1);
  --ocean:#0c1016; --empty:#1a1f27; --ch0:#1b3940; --ch1:#275c63; --ch2:#3b8880; --ch3:#7ebbae; --ch4:#d5f0e8;
  --kids0:#2a1a4a; --kids1:#5b2d8a; --kids2:#e07a3d; --kids3:#f0c14a; --kids4:#fff3b0;
  --primary:#c5cbd4; --radius:12px;
}
[data-mode="kids"] { --ch0:var(--kids0); --ch1:var(--kids1); --ch2:var(--kids2); --ch3:var(--kids3); --ch4:var(--kids4); }
* { box-sizing:border-box; }
html,body { margin:0; height:100%; background:var(--bg); color:var(--fg);
  font-family:"IBM Plex Sans",system-ui,sans-serif; }
button { font:inherit; color:inherit; cursor:pointer; }
.wrap { display:grid; grid-template-rows:auto 1fr; height:100%; }
header { display:flex; align-items:center; gap:10px; padding:10px 14px; border-bottom:1px solid var(--line); flex-wrap:wrap; }
.brand { font-family:Fraunces,serif; font-size:1.15rem; letter-spacing:-.02em; }
.brand small { display:block; font-family:"IBM Plex Sans",sans-serif; font-size:.62rem; letter-spacing:.16em; color:var(--muted); text-transform:uppercase; }
select, input { background:#191d24; color:var(--fg); border:1px solid var(--line); border-radius:8px; padding:7px 10px; }
input { min-width:12rem; flex:1; }
.btn { background:#191d24; border:1px solid var(--line); border-radius:8px; padding:7px 10px; }
.btn.on { background:var(--fg); color:var(--bg); }
.stage { display:grid; grid-template-columns:1fr minmax(280px, 22rem); min-height:0; }
@media (max-width:860px){ .stage { grid-template-columns:1fr; grid-template-rows:1fr auto; } aside { max-height:46vh; } }
.map { position:relative; background:var(--ocean); min-height:0; }
.globe-host { position:absolute; inset:0; z-index:0; }
svg { width:100%; height:100%; display:block; position:relative; z-index:0; }
.land { stroke:rgba(9,11,14,.45); stroke-width:.4; cursor:pointer; }
.land:hover { stroke:#fff; stroke-width:1.1; }
.land.sel { stroke:#fff; stroke-width:1.4; }
.land.pulse { animation:pulse 1.1s ease-in-out infinite; }
@keyframes pulse { 50% { fill:#fff3b0; } }
.graticule { fill:none; stroke:rgba(236,239,243,.055); }
.sphere { fill:none; stroke:rgba(236,239,243,.16); }
.rail { position:absolute; left:12px; right:12px; top:12px; display:flex; gap:6px; overflow:auto; pointer-events:none; z-index:8; }
.rail button { pointer-events:auto; white-space:nowrap; font-size:.72rem; }
.tip { position:absolute; left:12px; top:48px; max-width:18rem; background:var(--card); border-radius:12px; padding:10px 12px; box-shadow:0 0 0 1px var(--line); font-size:.8rem; z-index:8; }
.tip h4 { margin:0 0 4px; font-size:.72rem; letter-spacing:.14em; text-transform:uppercase; color:var(--muted); font-weight:500; }
.legend { position:absolute; right:12px; bottom:12px; background:var(--card); padding:8px 10px; border-radius:10px; font-size:.7rem; color:var(--muted); z-index:8; }
.swatches { display:flex; height:8px; width:140px; border-radius:99px; overflow:hidden; margin:6px 0; }
.swatches i { flex:1; }
.tt { position:fixed; pointer-events:none; background:#161a21; padding:6px 8px; border-radius:8px; font-size:.75rem; box-shadow:0 0 0 1px var(--line); z-index:20; }
aside { background:var(--card); border-left:1px solid var(--line); overflow:auto; padding:16px; }
h2 { font-family:Fraunces,serif; font-weight:500; margin:0 0 4px; font-size:1.45rem; }
.muted { color:var(--muted); font-size:.8rem; }
.stat { font-family:Fraunces,serif; font-size:1.8rem; margin:8px 0 2px; }
.row { display:flex; justify-content:space-between; gap:8px; padding:6px 0; border-bottom:1px solid var(--line); font-size:.82rem; }
.pics { display:grid; grid-template-columns:repeat(5,1fr); gap:6px; margin-top:10px; }
.pics img { width:100%; aspect-ratio:1; object-fit:cover; border-radius:8px; display:block; }
.pics button { padding:0; border:2px solid transparent; background:none; border-radius:10px; }
.pics button.on { border-color:var(--fg); }
.word { display:flex; gap:12px; align-items:center; margin-bottom:12px; }
.word img { width:80px; height:80px; object-fit:cover; border-radius:12px; }
.local { display:inline-flex; align-items:center; gap:6px; margin-top:6px; background:#191d24; border:1px solid var(--line); border-radius:8px; padding:4px 8px; font-size:.9rem; }
.search-list { position:absolute; top:52px; left:180px; z-index:30; background:#161a21; border-radius:10px; min-width:16rem; max-height:16rem; overflow:auto; box-shadow:0 0 0 1px var(--line); }
.search-list button { display:block; width:100%; text-align:left; background:none; border:0; padding:8px 10px; font-size:.82rem; }
.search-list button:hover { background:#1e242e; }
.quiz { position:absolute; left:12px; top:12px; width:min(22rem, calc(100% - 24px)); background:var(--card); border-radius:16px; padding:12px; z-index:15; box-shadow:0 18px 40px -24px #000; }
.quiz h3 { margin:0 0 8px; font-family:Fraunces,serif; font-weight:500; }
.hide { display:none !important; }
.lives { letter-spacing:.2em; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">Meridian<small id="modeTag">ATLAS</small></div>
    <select id="metricSelect" aria-label="Choose metric"></select>
    <input id="search" type="search" placeholder="Search metrics or places" autocomplete="off"/>
    <button class="btn" id="kidsBtn" type="button">Kids</button>
    <button class="btn" id="quizBtn" type="button">Quiz</button>
    <button class="btn" id="viewBtn" type="button">Globe</button>
  </header>
  <div class="stage">
    <div class="map" id="map">
      <div id="globeHost" class="globe-host hide"></div>
      <div class="rail" id="rail"></div>
      <div class="tip" id="tip"></div>
      <div class="legend" id="legend"></div>
      <div class="quiz hide" id="quiz"></div>
    </div>
    <aside id="panel"><p class="muted">Tap a country.</p></aside>
  </div>
</div>
<div class="tt hide" id="tt"></div>
<div class="search-list hide" id="results"></div>
<script>
const DATA = __DATA__;
const WORLD = __WORLD__;
const PICS = __PICS__;
const I18N = __I18N__;
const LANG = __LANG__;
const ISO3_LANG = __ISO3__;
const WORDS = __WORDS__;

const CHORO = ["#1b3940","#275c63","#3b8880","#7ebbae","#d5f0e8"];
const KIDS_CHORO = ["#312e81","#2563eb","#06b6d4","#84cc16","#fde047"];
function ramp() { return state.mode === "kids" ? KIDS_CHORO : CHORO; }
function emptyFill() { return state.mode === "kids" ? "#24306a" : "#1a1f27"; }
const KIDS_IDS = new Set(DATA.metrics.filter(m => m.kidsGroup).map(m => m.id));
const byId = new Map(DATA.countries.map(c => [c.id, c]));
const byIso = new Map(DATA.countries.map(c => [c.iso3, c]));

const state = {
  mode: "atlas",
  view: "map",
  metric: "gdp",
  selected: null,
  hover: null,
  stars: JSON.parse(localStorage.getItem("meridian.stars") || "[]"),
  recent: JSON.parse(localStorage.getItem("meridian.recent") || '["gdp","life","pop","forest","solar"]'),
  plus: localStorage.getItem("meridian.plus")==="on",
  quiz: null,
  rotation: [0, -10, 0],
  scale: 1,
};

function visibleMetrics() {
  return DATA.metrics.filter(m => {
    if (state.mode === "kids") return m.kidsGroup && !m.mature;
    return true;
  });
}
function metricDef(id) { return DATA.metrics.find(m => m.id === id) || DATA.metrics[0]; }
function copy(m) {
  if (state.mode !== "kids") return { label: m.label, short: m.short, hi: m.higherLabel, lo: m.lowerLabel };
  return { label: m.kidsLabel || m.label, short: m.kidsShort || m.short, hi: m.kidsHigher || m.higherLabel, lo: m.kidsLower || m.lowerLabel };
}
function fmt(n, m) {
  if (n == null) return "—";
  const abs = Math.abs(n);
  if (m.format === "currency") return "$" + Math.round(n).toLocaleString();
  if (m.format === "percent") return (m.decimals ? n.toFixed(m.decimals) : Math.round(n)) + "%";
  if (m.format === "years") return n.toFixed(m.decimals || 1) + " yr";
  if (abs >= 1e9) return (n/1e9).toFixed(1).replace(/\.0$/,"") + "B";
  if (abs >= 1e6) return (n/1e6).toFixed(1).replace(/\.0$/,"") + "M";
  if (abs >= 1e3) return (n/1e3).toFixed(1).replace(/\.0$/,"") + "K";
  return m.decimals ? n.toFixed(m.decimals) : String(Math.round(n));
}
function valuesFor(id) {
  return DATA.countries.map(c => c.values[id]).filter(v => v != null && isFinite(v));
}
function locked() {
  const m = metricDef(state.metric);
  return state.mode !== "kids" && m.tier === "plus" && !state.plus;
}
function colorOf(v, id) {
  if (locked()) return emptyFill();
  if (v == null) return emptyFill();
  const m = metricDef(id);
  const vals = valuesFor(id).slice().sort((a,b)=>a-b);
  if (!vals.length) return emptyFill();
  let x = v;
  const stops = ramp();
  if (m.scale === "log") {
    const pos = vals.filter(n => n > 0);
    if (!pos.length || v <= 0) return stops[0];
    const min = Math.log(pos[0]), max = Math.log(pos[pos.length-1]);
    x = (Math.log(v) - min) / (max - min || 1);
  } else {
    const min = vals[0], max = vals[vals.length-1];
    x = (v - min) / (max - min || 1);
  }
  const i = Math.max(0, Math.min(4, Math.floor(x * 4.999)));
  return stops[i];
}

function speak(text, locale, rate) {
  if (!window.speechSynthesis || !text) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = locale || "en-US";
  u.rate = rate || 0.86;
  const voices = speechSynthesis.getVoices();
  const want = (locale || "en").slice(0,2).toLowerCase();
  const v = voices.find(x => x.lang.toLowerCase().startsWith(want));
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}
function speechFor(iso3) {
  const key = ISO3_LANG[iso3] || "en";
  const row = LANG[key] || LANG.en;
  return { locale: row.locale, lang: key, language: row.language };
}
function localWord(metricId, iso3) {
  const info = speechFor(iso3);
  const table = I18N[metricId] || {};
  return table[info.lang] || table.en || null;
}

const svg = d3.select("#map").append("svg");
const g = svg.append("g");
svg.on("pointerdown", (ev) => {
  if (state.view !== "globe" || globe) return;
  dragSpin = { x: ev.clientX, y: ev.clientY, rot: spin.slice() };
});
svg.on("pointermove", (ev) => {
  if (!dragSpin) return;
  const dx = ev.clientX - dragSpin.x;
  const dy = ev.clientY - dragSpin.y;
  spin = [dragSpin.rot[0] + dx * 0.35, Math.max(-80, Math.min(80, dragSpin.rot[1] - dy * 0.3))];
  draw();
});
svg.on("pointerup pointerleave", () => { dragSpin = null; });
const path = d3.geoPath();
let features = [];
let globe = null;
let globeDrag = false;
let globeFailed = false;
let spin = [-20, -18];
let dragSpin = null;

function supportsWebGL() {
  try {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2", { failIfMajorPerformanceCaveat: false }) || c.getContext("webgl", { failIfMajorPerformanceCaveat: false });
    if (!gl) return false;
    const lose = gl.getExtension("WEBGL_lose_context");
    if (lose) lose.loseContext();
    return true;
  } catch (e) { return false; }
}

function oceanUrl() {
  const c = document.createElement("canvas");
  c.width = 1024; c.height = 512;
  const ctx = c.getContext("2d");
  const gr = ctx.createLinearGradient(0, 0, 0, 512);
  gr.addColorStop(0, "#14202c");
  gr.addColorStop(0.5, "#0c1016");
  gr.addColorStop(1, "#141820");
  ctx.fillStyle = gr;
  ctx.fillRect(0, 0, 1024, 512);
  return c.toDataURL("image/png");
}
function fillId(id) {
  if (state.quiz && state.quiz.phase === "play" && !state.quiz.verdict) return emptyFill();
  const rec = byId.get(id);
  return rec ? colorOf(rec.values[state.metric], state.metric) : emptyFill();
}
function mapSize() {
  const el = document.getElementById("map");
  return { width: el.clientWidth || 800, height: el.clientHeight || 500 };
}
function ensureGlobe() {
  if (globeFailed || !supportsWebGL() || typeof Globe !== "function") return null;
  if (globe) return globe;
  const host = document.getElementById("globeHost");
  try {
  globe = Globe()(host)
    .backgroundColor("rgba(0,0,0,0)")
    .globeImageUrl(oceanUrl())
    .atmosphereColor("#3b8880")
    .atmosphereAltitude(0.16)
    .polygonsData(features)
    .polygonGeoJsonGeometry(d => d.geometry)
    .polygonCapColor(d => fillId(d.id))
    .polygonSideColor(() => "rgba(12,16,22,0.9)")
    .polygonStrokeColor(() => "rgba(9,11,14,0.55)")
    .polygonAltitude(d => d.id === state.selected ? 0.016 : 0.006)
    .polygonsTransitionDuration(180)
    .onPolygonHover((d, ev) => {
      const tt = document.getElementById("tt");
      if (!d) { tt.classList.add("hide"); return; }
      const rec = byId.get(d.id);
      const name = rec ? rec.name : (d.properties && d.properties.name) || "";
      const showName = !(state.quiz && state.quiz.level && !state.quiz.level.showNames && state.quiz.phase==="play");
      const m = metricDef(state.metric);
      const val = rec ? rec.values[state.metric] : null;
      tt.classList.remove("hide");
      if (ev) { tt.style.left = (ev.clientX + 12) + "px"; tt.style.top = (ev.clientY + 12) + "px"; }
      tt.textContent = (showName ? name : "???") + (val == null || locked() ? "" : " · " + fmt(val, m));
    })
    .onPolygonClick(d => { if (!globeDrag) onCountry(d.id); });
  } catch (err) {
    globeFailed = true;
    globe = null;
    if (host) host.replaceChildren();
    return null;
  }
  host.addEventListener("pointerdown", () => { globeDrag = false; });
  host.addEventListener("pointermove", e => { if (e.buttons) globeDrag = true; });
  return globe;
}

function projection() {
  const {width, height} = mapSize();
  const proj = (state.view === "globe" && !globe)
    ? d3.geoOrthographic().rotate([spin[0], spin[1]]).clipAngle(90).precision(0.4)
    : d3.geoEqualEarth().precision(0.3);
  return proj.fitExtent([[16,28],[width-16,height-16]], {type:"Sphere"});
}

function draw() {
  const {width, height} = mapSize();
  const g3 = state.view === "globe" ? ensureGlobe() : null;
  document.getElementById("globeHost").classList.toggle("hide", !g3);
  svg.style("display", g3 ? "none" : "block");
  if (g3) {
    g3.width(width).height(height)
      .atmosphereColor(state.mode === "kids" ? "#f0c14a" : "#3b8880")
      .atmosphereAltitude(state.mode === "kids" ? 0.22 : 0.16)
      .polygonCapColor(d => {
        if (state.quiz && state.quiz.pulse === d.id) return state.quiz.verdict === "no" ? "#b4554a" : "#d5f0e8";
        return fillId(d.id);
      })
      .polygonAltitude(d => {
        if (state.quiz && state.quiz.pulse === d.id) return 0.028;
        if (d.id === state.selected) return 0.016;
        return 0.006;
      });
    return;
  }
  svg.attr("viewBox", `0 0 ${width} ${height}`);
  const proj = projection();
  path.projection(proj);
  g.selectAll("*").remove();
  g.append("path").datum(d3.geoGraticule10()).attr("d", path).attr("class","graticule");
  g.append("path").datum({type:"Sphere"}).attr("d", path).attr("class","sphere");
  g.selectAll("path.land").data(features).join("path")
    .attr("class", d => {
      let c = "land";
      if (state.selected && d.id === state.selected) c += " sel";
      if (state.quiz && state.quiz.pulse === d.id) c += " pulse";
      return c;
    })
    .attr("fill", d => fillId(d.id))
    .attr("d", path)
    .on("pointermove", (ev, d) => {
      const rec = byId.get(d.id);
      const name = rec ? rec.name : d.properties.name;
      const showName = !(state.quiz && state.quiz.level && !state.quiz.level.showNames && state.quiz.phase==="play");
      const m = metricDef(state.metric);
      const val = rec ? rec.values[state.metric] : null;
      const tt = document.getElementById("tt");
      tt.classList.remove("hide");
      tt.style.left = (ev.clientX + 12) + "px";
      tt.style.top = (ev.clientY + 12) + "px";
      tt.textContent = (showName ? name : "???") + (val == null || locked() ? "" : " · " + fmt(val, m));
    })
    .on("pointerleave", () => document.getElementById("tt").classList.add("hide"))
    .on("click", (ev, d) => onCountry(d.id));
}

function onCountry(id) {
  if (state.quiz && state.quiz.phase === "play") return quizTap(id);
  state.selected = id;
  const rec = byId.get(id);
  if (rec) rememberPlace(rec);
  renderPanel();
  draw();
}

function rememberMetric(id) {
  state.recent = [id, ...state.recent.filter(x => x !== id)].slice(0, 8);
  localStorage.setItem("meridian.recent", JSON.stringify(state.recent));
  renderRail();
}
function rememberPlace(rec) {
  /* rail stays metric-focused; panel shows place */
}

function setMetric(id) {
  const m = metricDef(id);
  if (state.mode === "kids" && !KIDS_IDS.has(id)) return;
  state.metric = id;
  rememberMetric(id);
  fillSelect();
  renderLegend();
  renderPanel();
  draw();
  if (state.mode === "kids" && WORDS[id]) speak(WORDS[id].speak, "en-US", 0.76);
}

function fillSelect() {
  const sel = document.getElementById("metricSelect");
  const groups = {};
  for (const m of visibleMetrics()) {
    const g = state.mode === "kids" ? (m.kidsGroup || "us") : m.group;
    (groups[g] ||= []).push(m);
  }
  sel.innerHTML = "";
  for (const [g, list] of Object.entries(groups)) {
    const og = document.createElement("optgroup");
    og.label = g;
    for (const m of list) {
      const o = document.createElement("option");
      o.value = m.id; o.textContent = copy(m).label;
      if (m.id === state.metric) o.selected = true;
      og.appendChild(o);
    }
    sel.appendChild(og);
  }
}

function renderLegend() {
  const m = metricDef(state.metric);
  const c = copy(m);
  const vals = valuesFor(state.metric).sort((a,b)=>a-b);
  const lo = vals[0], hi = vals[vals.length-1];
  document.getElementById("legend").innerHTML =
    `<div>${c.hi}</div><div class="swatches">${ramp().map(x=>`<i style="background:${x}"></i>`).join("")}</div>
     <div style="display:flex;justify-content:space-between"><span>${fmt(lo,m)}</span><span>${fmt(hi,m)}</span></div>
     <div>${c.lo}</div>`;
}

function renderRail() {
  const ids = [...new Set([...state.stars, ...state.recent])].filter(id =>
    state.mode !== "kids" || KIDS_IDS.has(id)
  ).slice(0, 8);
  const rec = byId.get(state.selected);
  document.getElementById("rail").innerHTML = ids.map(id => {
    const m = metricDef(id);
    let extra = "";
    if (rec && rec.values[id] != null) extra = " · " + rec.name.split(" ")[0] + " " + fmt(rec.values[id], m);
    else {
      const top = DATA.countries.filter(c => c.values[id] != null).sort((a,b)=>b.values[id]-a.values[id])[0];
      if (top) extra = " · " + top.name.split(" ")[0];
    }
    return `<button class="btn ${id===state.metric?"on":""}" data-m="${id}">${copy(m).short}${extra}</button>`;
  }).join("");
  document.querySelectorAll("#rail button").forEach(b => b.onclick = () => setMetric(b.dataset.m));
}

function renderPanel() {
  const rec = byId.get(state.selected);
  const m = metricDef(state.metric);
  const c = copy(m);
  const el = document.getElementById("panel");
  if (locked()) {
    el.innerHTML = `<h2>${c.label}</h2><p class="muted">${m.description}</p>
      <div class="tip" style="position:static;max-width:none;margin-top:12px">
        <h4>Meridian Plus</h4>
        <p>${c.label} is a Plus metric. Crime, conflict, prisons, and sport sit behind a paywall. Kids mode never shows mature series.</p>
        <button class="btn on" type="button" id="unlock">Unlock Plus (demo)</button>
      </div>`;
    document.getElementById("unlock").onclick = () => { state.plus = true; localStorage.setItem("meridian.plus","on"); renderPanel(); renderLegend(); draw(); };
    return;
  }
  if (!rec) {
    el.innerHTML = `<h2>${c.label}</h2><p class="muted">${m.description}</p><p class="muted">Tap a country.</p>`;
    if (state.mode === "kids") el.innerHTML = kidsStage(null) + el.innerHTML;
    return;
  }
  const v = rec.values[state.metric];
  const year = rec.years[state.metric] || DATA.sources[state.metric]?.year || "";
  let html = "";
  if (state.mode === "kids") html += kidsStage(rec);
  html += `<p class="muted" style="letter-spacing:.14em;text-transform:uppercase;font-size:.68rem">${rec.region}</p>
    <h2>${rec.name}</h2>
    <div class="muted">${rec.iso3} · ${year}</div>
    <div class="stat">${fmt(v, m)}</div>
    <div class="muted">${m.unit}</div>`;
  const ranked = DATA.countries.filter(x => x.values[state.metric] != null)
    .sort((a,b)=>b.values[state.metric]-a.values[state.metric]);
  const rank = ranked.findIndex(x => x.id === rec.id) + 1;
  if (rank) html += `<p class="muted">Rank ${rank} of ${ranked.length}</p>`;
  html += `<p class="muted" style="margin-top:12px">${DATA.attribution}</p>`;
  el.innerHTML = html;
  bindKids();
}

function kidsStage(rec) {
  const id = KIDS_IDS.has(state.metric) ? state.metric : "chickens";
  const word = WORDS[id] || { word: copy(metricDef(id)).short, phonics:"", hint:"", speak: id };
  const pic = PICS[id] || "";
  const local = rec ? localWord(id, rec.iso3) : null;
  const info = rec ? speechFor(rec.iso3) : null;
  const pics = DATA.metrics.filter(m => m.kidsGroup).map(m =>
    `<button type="button" data-pic="${m.id}" class="${m.id===id?"on":""}"><img src="${PICS[m.id]||""}" alt="${copy(m).short}"/></button>`
  ).join("");
  return `<div class="word">
    <img src="${pic}" alt="" id="wordPic" data-speak="${word.speak||word.word}"/>
    <div>
      <div style="font-family:Fraunces,serif;font-size:1.6rem">${word.word}</div>
      <div class="muted">${word.phonics||""}</div>
      ${local && rec ? `<button class="local" type="button" id="localSpeak">${local} · ${(info.lang||"").toUpperCase()}
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
      </button>` : `<div class="muted">Tap a country to hear this word in that language.</div>`}
      <div class="muted" style="margin-top:6px">${word.hint||""}</div>
    </div>
  </div>
  <div class="pics">${pics}</div>`;
}
function bindKids() {
  const pic = document.getElementById("wordPic");
  if (pic) pic.onclick = () => speak(pic.dataset.speak, "en-US", 0.76);
  const loc = document.getElementById("localSpeak");
  if (loc) loc.onclick = () => {
    const rec = byId.get(state.selected);
    if (!rec) return;
    const w = localWord(state.metric, rec.iso3);
    const info = speechFor(rec.iso3);
    speak(w || WORDS[state.metric]?.speak, info.locale, 0.78);
  };
  document.querySelectorAll("[data-pic]").forEach(b => b.onclick = () => setMetric(b.dataset.pic));
}

function renderTip() {
  const key = "meridian.tip." + new Date().toISOString().slice(0,10);
  if (localStorage.getItem(key) === "off") { document.getElementById("tip").classList.add("hide"); return; }
  const tips = DATA.tips.filter(t => state.mode !== "kids" || t.kids);
  const day = Math.floor(Date.now()/86400000);
  const t = tips[Math.abs(day) % tips.length];
  document.getElementById("tip").classList.remove("hide");
  document.getElementById("tip").innerHTML =
    `<h4>Today</h4><strong>${t.title}</strong><p class="muted" style="margin:4px 0 8px">${t.body}</p>
     <button class="btn" type="button" id="tipX">Dismiss</button>`;
  document.getElementById("tipX").onclick = () => {
    localStorage.setItem(key, "off");
    document.getElementById("tip").classList.add("hide");
  };
}

document.getElementById("metricSelect").onchange = e => setMetric(e.target.value);
document.getElementById("kidsBtn").onclick = () => {
  state.mode = state.mode === "kids" ? "atlas" : "kids";
  document.body.dataset.mode = state.mode;
  document.getElementById("modeTag").textContent = state.mode === "kids" ? "ATLAS · KIDS" : "ATLAS";
  document.getElementById("kidsBtn").classList.toggle("on", state.mode==="kids");
  document.getElementById("quizBtn").style.display = state.mode==="kids" ? "" : "none";
  if (state.mode === "kids" && !KIDS_IDS.has(state.metric)) state.metric = "chickens";
  if (state.mode !== "kids") closeQuiz();
  fillSelect(); renderLegend(); renderRail(); renderPanel(); renderTip(); draw();
};
document.getElementById("viewBtn").onclick = () => {
  state.view = state.view === "globe" ? "map" : "globe";
  document.getElementById("viewBtn").textContent = state.view === "globe" ? "Flat map" : "Globe";
  document.getElementById("viewBtn").classList.toggle("on", state.view==="globe");
  draw();
};
document.getElementById("quizBtn").onclick = () => {
  if (state.mode !== "kids") return;
  state.view = "globe";
  document.getElementById("viewBtn").textContent = "Flat map";
  startQuizPick();
};

const search = document.getElementById("search");
const results = document.getElementById("results");
search.addEventListener("input", () => {
  const q = search.value.trim().toLowerCase();
  if (!q) { results.classList.add("hide"); return; }
  const hits = [];
  for (const m of visibleMetrics()) {
    const c = copy(m);
    if ([m.id, c.label, c.short].some(s => s.toLowerCase().includes(q)))
      hits.push({kind:"metric", id:m.id, label:c.label, sub:m.group});
  }
  for (const rec of DATA.countries) {
    if (rec.name.toLowerCase().includes(q) || rec.iso3.toLowerCase().includes(q))
      hits.push({kind:"place", id:rec.id, label:rec.name, sub:rec.region});
    if (hits.length > 12) break;
  }
  results.classList.remove("hide");
  results.innerHTML = hits.slice(0,12).map(h =>
    `<button type="button" data-k="${h.kind}" data-id="${h.id}"><strong>${h.label}</strong> <span class="muted">${h.sub}</span></button>`
  ).join("") || `<div class="muted" style="padding:8px">No matches</div>`;
  results.querySelectorAll("button").forEach(b => b.onclick = () => {
    results.classList.add("hide"); search.value = "";
    if (b.dataset.k === "metric") setMetric(b.dataset.id);
    else { state.selected = b.dataset.id; renderPanel(); renderRail(); draw(); focusCountry(b.dataset.id); }
  });
});
search.addEventListener("blur", () => setTimeout(() => results.classList.add("hide"), 180));

function focusCountry(id) {
  const rec = byId.get(id);
  const feat = features.find(f => f.id === id);
  if (!feat) return;
  const c = d3.geoCentroid(feat);
  if (state.view === "globe" && globe) {
    globe.pointOfView({ lat: c[1], lng: c[0], altitude: 1.35 }, 800);
  }
}

/* ---------------- quiz ---------------- */
const FIND = [
  {iso3:"BRA", word:"Brazil", phonics:"bra-ZIL", hint:"A huge country in South America.", d:"easy", metric:"frogs"},
  {iso3:"AUS", word:"Australia", phonics:"aw-STRAY-lee-uh", hint:"The big island continent.", d:"easy", metric:"mammals"},
  {iso3:"IND", word:"India", phonics:"IN-dee-uh", hint:"A large triangle in South Asia.", d:"easy", metric:"pop"},
  {iso3:"USA", word:"United States", phonics:"you-NY-ted STATES", hint:"A wide country in North America.", d:"easy", metric:"pop"},
  {iso3:"EGY", word:"Egypt", phonics:"EE-jipt", hint:"In north Africa, along a long river.", d:"easy", metric:"life"},
  {iso3:"CAN", word:"Canada", phonics:"KAN-uh-duh", hint:"The big country north of the United States.", d:"easy", metric:"forest"},
  {iso3:"JPN", word:"Japan", phonics:"juh-PAN", hint:"An island chain east of Asia.", d:"medium", metric:"fish"},
  {iso3:"MEX", word:"Mexico", phonics:"MEK-sih-koh", hint:"South of the United States.", d:"medium", metric:"pop"},
  {iso3:"KEN", word:"Kenya", phonics:"KEN-yuh", hint:"East Africa, on the equator.", d:"medium", metric:"mammals"},
  {iso3:"MDG", word:"Madagascar", phonics:"mad-uh-GAS-kar", hint:"A long island off east Africa.", d:"medium", metric:"frogs"},
  {iso3:"FRA", word:"France", phonics:"frans", hint:"Western Europe, hexagon-shaped.", d:"medium", metric:"farms"},
  {iso3:"IDN", word:"Indonesia", phonics:"in-doh-NEE-zhuh", hint:"Many islands between Asia and Australia.", d:"medium", metric:"birds"},
  {iso3:"ECU", word:"Ecuador", phonics:"EK-wuh-dor", hint:"South America, on the equator.", d:"hard", metric:"bananas"},
  {iso3:"BGD", word:"Bangladesh", phonics:"bang-luh-DESH", hint:"A crowded country next to India.", d:"hard", metric:"rice"},
  {iso3:"GAB", word:"Gabon", phonics:"gah-BON", hint:"Central Africa, on the Atlantic.", d:"hard", metric:"forest"},
  {iso3:"SUR", word:"Suriname", phonics:"SUR-ih-nahm", hint:"A small country on the north of South America.", d:"hard", metric:"forest"},
  {iso3:"PHL", word:"Philippines", phonics:"FIL-uh-peenz", hint:"Islands in Southeast Asia.", d:"hard", metric:"birds"},
  {iso3:"CIV", word:"Ivory Coast", phonics:"EYE-vree coast", hint:"West Africa, on the ocean.", d:"hard", metric:"cocoa"},
];
const LEVELS = {
  easy: {label:"Easy", n:5, lives:3, showHint:true, showNames:true},
  medium: {label:"Medium", n:7, lives:2, showHint:true, showNames:false},
  hard: {label:"Hard", n:8, lives:1, showHint:false, showNames:false},
};

function startQuizPick() {
  const q = document.getElementById("quiz");
  q.classList.remove("hide");
  q.innerHTML = `<h3>Globe hunt</h3><p class="muted">Hear the word, spin the globe, tap the country.</p>` +
    Object.entries(LEVELS).map(([id,lv]) =>
      `<button class="btn" style="display:block;width:100%;margin:6px 0;text-align:left" data-lv="${id}"><strong>${lv.label}</strong> · ${lv.n} questions · ${lv.lives} lives</button>`
    ).join("") + `<button class="btn" id="quizClose">Not now</button>`;
  q.querySelectorAll("[data-lv]").forEach(b => b.onclick = () => startQuiz(b.dataset.lv));
  document.getElementById("quizClose").onclick = closeQuiz;
}
function startQuiz(level) {
  const lv = LEVELS[level];
  const pool = FIND.filter(f => f.d === level || (level==="easy" && f.d==="easy"));
  const qs = pool.sort(() => Math.random()-0.5).slice(0, lv.n).map(f => {
    const rec = byIso.get(f.iso3);
    return { ...f, id: rec.id, name: rec.name, pic: f.metric };
  });
  state.quiz = { phase:"play", level: lv, questions: qs, index:0, lives: lv.lives, score:0, verdict:null, pulse:null };
  showQuestion();
  draw();
}
function showQuestion() {
  const qz = state.quiz;
  const q = qz.questions[qz.index];
  const word = WORDS[q.pic] || { word:q.word, phonics:q.phonics, speak:q.word };
  const box = document.getElementById("quiz");
  box.classList.remove("hide");
  box.innerHTML = `<div style="display:flex;justify-content:space-between"><span class="muted">${qz.index+1} / ${qz.questions.length}</span><span class="lives">${"♥".repeat(qz.lives)}</span>
    <button class="btn" id="quizClose">✕</button></div>
    <div class="word" style="margin-top:8px">
      <img src="${PICS[q.pic]||""}" alt="" id="qPic"/>
      <div>
        <div style="font-family:Fraunces,serif;font-size:1.3rem">${q.word}</div>
        <div class="muted">${q.phonics}</div>
      </div>
      <button class="btn" id="qSpeak">🔊</button>
    </div>
    <p>Find ${q.word} on the globe.</p>
    ${qz.level.showHint ? `<p class="muted">${q.hint}</p>` : ""}
    <div id="qVerdict"></div>`;
  document.getElementById("quizClose").onclick = closeQuiz;
  const say = () => { speak(q.word, "en-US", 0.76); setTimeout(() => speak("Find " + q.word + ". Spin the globe and tap it.", "en-US", 0.9), 700); };
  document.getElementById("qSpeak").onclick = say;
  document.getElementById("qPic").onclick = say;
  say();
}
function quizTap(id) {
  const qz = state.quiz;
  if (!qz || qz.verdict) return;
  const q = qz.questions[qz.index];
  const box = document.getElementById("qVerdict");
  if (id === q.id) {
    qz.verdict = "yes"; qz.score++; qz.pulse = id;
    const rec = byId.get(id);
    const loc = localWord(q.pic, rec.iso3);
    const info = speechFor(rec.iso3);
    box.innerHTML = `<p>Yes — ${q.name}.</p>` +
      (loc ? `<button class="local" type="button" id="qLocal">${loc} · ${info.lang.toUpperCase()} 🔊</button>` : "");
    speak("Yes. " + q.name, "en-US", 0.9);
    const locBtn = document.getElementById("qLocal");
    if (locBtn) locBtn.onclick = () => speak(loc, info.locale, 0.78);
    draw();
    setTimeout(nextQuestion, 1600);
  } else {
    qz.lives -= 1;
    box.innerHTML = `<p class="muted">Not that one. Keep spinning.</p>`;
    speak("Not that country. Keep looking.", "en-US", 0.9);
    if (qz.lives <= 0) {
      qz.verdict = "no";
      qz.pulse = q.id;
      box.innerHTML = `<p>It was ${q.name}.</p>`;
      draw();
      setTimeout(nextQuestion, 1800);
    }
  }
}
function nextQuestion() {
  const qz = state.quiz;
  if (!qz) return;
  qz.index += 1; qz.verdict = null; qz.pulse = null;
  if (qz.index >= qz.questions.length || qz.lives <= 0 && qz.verdict !== "yes") {
    const box = document.getElementById("quiz");
    box.innerHTML = `<h3>Done</h3><p>Score ${qz.score} / ${qz.questions.length}</p><button class="btn" id="quizClose">Close</button>`;
    document.getElementById("quizClose").onclick = closeQuiz;
    state.quiz = { phase:"done" };
    draw();
    return;
  }
  showQuestion(); draw();
}
function closeQuiz() {
  state.quiz = null;
  document.getElementById("quiz").classList.add("hide");
  draw();
}

function boot() {
  const topo = WORLD;
  const obj = topo.objects.countries || topo.objects.land;
  const fc = topojson.feature(topo, obj);
  features = fc.features.map(f => {
    const raw = f.id != null ? String(f.id).padStart(3,"0") : null;
    return { ...f, id: raw };
  }).filter(f => f.id && f.id !== "010" && f.id !== "260");
  document.getElementById("quizBtn").style.display = "none";
  fillSelect();
  renderLegend();
  renderRail();
  renderPanel();
  renderTip();
  draw();
  window.addEventListener("resize", draw);
  if (window.speechSynthesis) speechSynthesis.getVoices();
}
boot();
</script>
</body>
</html>
"""


def build_html():
    countries, sources, attribution = compact_snapshot()
    metrics = load_metrics_from_ts()
    words = kids_words()
    # strip functions from kids words
    clean_words = {}
    for k, v in words.items():
        clean_words[k] = {kk: vv for kk, vv in v.items() if kk != "sentence" and not callable(vv)}
    lang, iso = langs()
    i18 = i18n()
    pics = picture_map()
    world = json.loads((ROOT / "src/data/world-110m.json").read_text())
    data = {
        "countries": countries,
        "metrics": metrics,
        "sources": sources,
        "attribution": attribution,
        "tips": [
            {"id": "chickens", "title": "Chickens everywhere", "body": "There are more chickens on Earth than people. China keeps the most.", "kids": True},
            {"id": "bananas", "title": "Banana champion", "body": "India grows more bananas than any other country.", "kids": True},
            {"id": "cows", "title": "Cow country", "body": "Brazil has the largest cattle herd on the map.", "kids": True},
            {"id": "frogs", "title": "Frog capital", "body": "Brazil is home to hundreds of amphibian species found almost nowhere else.", "kids": True},
            {"id": "globe", "title": "Spin to learn", "body": "Drag the globe to turn it. Pinch or scroll to zoom on the flat map.", "kids": True},
            {"id": "equal-earth", "title": "A fairer map", "body": "The flat atlas uses the Equal Earth projection so countries keep truer relative size.", "kids": False},
            {"id": "ppp", "title": "What GDP per person means", "body": "GDP per capita here is PPP — it adjusts for what money actually buys.", "kids": False},
        ],
    }

    def dumps(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

    html = (
        HTML.replace("__DATA__", dumps(data))
        .replace("__WORLD__", dumps(world))
        .replace("__PICS__", dumps(pics))
        .replace("__I18N__", dumps(i18))
        .replace("__LANG__", dumps(lang))
        .replace("__ISO3__", dumps(iso))
        .replace("__WORDS__", dumps(clean_words))
    )
    path = OUT / "meridian-preview.html"
    path.write_text(html, encoding="utf-8")
    print("html", path, path.stat().st_size)
    return path


SKIP_DIRS = {
    "node_modules",
    ".git",
    ".vercel",
    "screenshots",
    "artifacts",
    ".grok",
    "imagine_images",
    "__grok",
    ".output",
    "dist",
}
SKIP_FILES = {".DS_Store", ".project_id"}
SKIP_PREFIXES = (".env",)


def should_skip(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return True
    if path.name in SKIP_FILES:
        return True
    if path.name.startswith(".env"):
        return True
    return False


def build_zip():
    zpath = OUT / "meridian-atlas.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(OUT / "HANDOFF.md", "meridian-atlas/README.md")
        for dirpath, dirnames, filenames in os.walk(ROOT):
            p = Path(dirpath)
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            if should_skip(p):
                continue
            for name in filenames:
                fp = p / name
                if should_skip(fp):
                    continue
                if fp.suffix in {".png"} and "screenshots" in fp.parts:
                    continue
                rel = fp.relative_to(ROOT)
                z.write(fp, f"meridian-atlas/{rel.as_posix()}")
    print("zip", zpath, zpath.stat().st_size, "files", len(zipfile.ZipFile(zpath).namelist()))
    return zpath


def main():
    build_html()
    build_zip()


if __name__ == "__main__":
    main()
