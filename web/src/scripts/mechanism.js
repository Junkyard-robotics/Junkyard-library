// Mechanism page: the plate, the hero sliders (which switch between the solved
// variants), the motion graph tied to the animation, and the optional 3D view.
import { Plate, Clock, pace, startSpeed } from "./plate.js";

const data = JSON.parse(document.getElementById("mech-data").textContent);
const host = document.getElementById("plate");
const clock = new Clock();
const cache = new Map();
let plate = null;
let doc = null;

const load = (path) => {
  if (!cache.has(path)) cache.set(path, fetch(data.base + path).then((r) => r.json()));
  return cache.get(path);
};

// --- variants: the default plus five solved values per hero parameter ---------
const current = { ...data.defaults };
function variantFor(values) {
  let best = data.variants[0];
  for (const v of data.variants) {
    if (Object.keys(values).every((k) => Math.abs(v.params[k] - values[k]) < 1e-9)) return v;
  }
  return best;
}
async function show(variant) {
  doc = await load(variant.motion);
  if (plate) clock.remove(plate);
  const options = plate ? plate.options : { paths: true, labels: false };
  plate = new Plate(host, doc, options);
  clock.pace = pace(doc);
  clock.add(plate);
  clock.visible.add(plate);
  plate.set(clock.phase);
  drawGraph();
  clock.kick();
  for (const [name, value] of Object.entries(doc.params)) {
    const cell = document.querySelector(`[data-param-value="${name}"]`);
    if (cell) cell.textContent = String(+value.toPrecision(5));
  }
}

for (const input of document.querySelectorAll(".sliders input")) {
  const name = input.dataset.param;
  const values = JSON.parse(input.dataset.values);
  const out = input.parentElement.querySelector("output");
  input.addEventListener("input", () => {
    // One hero parameter at a time: the library solves each across its range with the others at default.
    for (const other of document.querySelectorAll(".sliders input"))
      if (other !== input) {
        const ov = JSON.parse(other.dataset.values);
        other.value = ov.indexOf(data.defaults[other.dataset.param]);
        other.parentElement.querySelector("output").textContent = `${data.defaults[other.dataset.param]} ${other.dataset.unit}`;
        current[other.dataset.param] = data.defaults[other.dataset.param];
      }
    current[name] = values[+input.value];
    out.textContent = `${values[+input.value]} ${input.dataset.unit}`;
    show(variantFor(current));
  });
}

// --- transport -----------------------------------------------------------------
const playBtn = document.getElementById("play");
const scrub = document.getElementById("scrub");
const setPlaying = (on) => {
  clock.play(on);
  playBtn.textContent = on ? "Pause" : "Play";
  playBtn.setAttribute("aria-pressed", on);
};
playBtn.addEventListener("click", () => setPlaying(!clock.playing));
scrub.addEventListener("input", () => {
  setPlaying(false);
  clock.seek(+scrub.value / 1000);
});
const speed = document.getElementById("speed");
speed.addEventListener("change", () => (clock.speed = +speed.value));
for (const id of ["paths", "labels"]) {
  const b = document.getElementById(id);
  b.addEventListener("click", () => {
    const on = b.getAttribute("aria-pressed") !== "true";
    b.setAttribute("aria-pressed", on);
    plate.options[id] = on;
    plate.apply();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.target.closest("input, select, textarea, button, a")) return;
  if (e.key === " ") { e.preventDefault(); setPlaying(!clock.playing); }
  if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    setPlaying(false);
    clock.seek(clock.phase + (e.key === "ArrowRight" ? 1 : -1) / (doc ? doc.frames : 120));
  }
});

// --- motion graph ----------------------------------------------------------------
const graph = document.getElementById("graph");
const select = document.getElementById("graph-output");
const W = 520, H = 200, L = 52, R = 12, T = 14, B = 30;
let cursor = null, readout = null, series = null;
function drawGraph() {
  if (!graph || !doc.outputs.length) return;
  const out = doc.outputs.find((o) => o.name === select.value) || doc.outputs[0];
  const xs = doc.input.values, ys = out.values;
  series = { xs, ys, out };
  const lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = (hi - lo || 1) * 0.08;
  const y = (v) => T + (H - T - B) * (1 - (v - (lo - pad)) / (hi - lo + 2 * pad));
  const x = (k) => L + ((W - L - R) * k) / doc.frames;
  let d = "";
  for (let k = 0; k <= doc.frames; k++) {
    const v = k < ys.length ? ys[k] : ys[0] + (out.net || 0);
    d += `${k ? "L" : "M"}${x(k).toFixed(1)},${y(v).toFixed(1)}`;
  }
  const num = (v) => String(+v.toPrecision(4));
  graph.innerHTML =
    `<line class="axis" x1="${L}" y1="${H - B}" x2="${W - R}" y2="${H - B}"/><line class="axis" x1="${L}" y1="${T}" x2="${L}" y2="${H - B}"/>` +
    `<text x="${L - 6}" y="${y(hi) + 4}" text-anchor="end">${num(hi)}</text><text x="${L - 6}" y="${y(lo) + 4}" text-anchor="end">${num(lo)}</text>` +
    `<text x="${L}" y="${H - 10}">${num(xs[0])}</text><text x="${W - R}" y="${H - 10}" text-anchor="end">cycle of ${doc.input.name} (${doc.input.unit})</text>` +
    `<text x="${L + 6}" y="${T + 10}">${out.name} (${out.unit})</text>` +
    `<path class="curve" d="${d}"/><line class="cursor" y1="${T}" y2="${H - B}"/>`;
  cursor = graph.querySelector(".cursor");
  graph.__x = x;
  moveCursor(clock.phase);
}
readout = document.getElementById("readout");
function moveCursor(phase) {
  if (!cursor || !series) return;
  const pos = phase * doc.frames;
  const px = graph.__x(pos);
  cursor.setAttribute("x1", px);
  cursor.setAttribute("x2", px);
  const k = Math.min(Math.round(pos), series.ys.length - 1);
  if (readout)
    readout.textContent = `${doc.input.name} = ${(+series.xs[k].toPrecision(5))} ${doc.input.unit} · ${series.out.name} = ${(+series.ys[k].toPrecision(5))} ${series.out.unit}`;
}
clock.onTick((phase) => {
  moveCursor(phase);
  if (document.activeElement !== scrub) scrub.value = Math.round(phase * 1000);
});
if (select) select.addEventListener("change", drawGraph);
if (graph)
  graph.addEventListener("pointerdown", (e) => {
    const move = (ev) => {
      const box = graph.getBoundingClientRect();
      const fx = ((ev.clientX - box.left) / box.width) * W;
      setPlaying(false);
      clock.seek(Math.min(0.9999, Math.max(0, (fx - L) / (W - L - R))));
    };
    move(e);
    graph.setPointerCapture(e.pointerId);
    graph.addEventListener("pointermove", move);
    graph.addEventListener("pointerup", () => graph.removeEventListener("pointermove", move), { once: true });
  });

// --- views: plate and 3D ---------------------------------------------------------
const tab2d = document.getElementById("tab-2d");
const tab3d = document.getElementById("tab-3d");
const box3d = document.getElementById("model");
let viewer = null;
tab3d.addEventListener("click", async () => {
  tab3d.setAttribute("aria-pressed", "true");
  tab2d.setAttribute("aria-pressed", "false");
  host.hidden = true;
  box3d.hidden = false;
  if (!viewer) {
    box3d.textContent = "Loading 3D view…";
    const { startViewer } = await import("./viewer3d.js");
    viewer = await startViewer(box3d, data.base + data.model, clock);
  }
  viewer.active = true;
});
tab2d.addEventListener("click", () => {
  tab2d.setAttribute("aria-pressed", "true");
  tab3d.setAttribute("aria-pressed", "false");
  host.hidden = false;
  box3d.hidden = true;
  if (viewer) viewer.active = false;
});

clock.speed = startSpeed(data.id);
speed.value = String(clock.speed);
show(data.variants[0]).then(() => {
  if (!clock.playing) setPlaying(false);
});
