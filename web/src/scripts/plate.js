// Draws a mechanism plate from a motion document (schema junkyard.motion/1) and
// animates it. One renderer for the wall, the mechanism page and the compare page.
// The picture is built once as SVG; each frame only updates transforms.

const NS = "http://www.w3.org/2000/svg";
const f = (v) => {
  const t = (Math.round(v * 100) / 100).toString();
  return t === "-0" ? "0" : t;
};
const ring = (r) => "M" + r.map(([x, y]) => `${f(x)},${f(y)}`).join("L") + "Z";
const line = (pts, closed) => "M" + pts.map(([x, y]) => `${f(x)},${f(y)}`).join("L") + (closed ? "Z" : "");
let uid = 0;

export const CYCLE_SECONDS = 4;

export class Plate {
  /** @param {HTMLElement} host @param {object} doc motion document */
  constructor(host, doc, options = {}) {
    this.host = host;
    this.doc = doc;
    this.n = doc.frames;
    this.options = { paths: true, labels: false, ...options };
    this.phase = 0; // 0..1 through the cycle
    this.updaters = [];
    this.build();
    this.set(0);
  }

  build() {
    const doc = this.doc;
    const [x0, , x1, y1] = doc.view;
    const size = x1 - x0;
    const sw = size * 0.0055;
    this.sw = sw;
    const id = `jyp${uid++}`;
    const hatch = size * 0.016;
    const parts = [];
    parts.push(
      `<defs><pattern id="${id}h" width="${f(hatch)}" height="${f(hatch)}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">` +
        `<rect width="${f(hatch)}" height="${f(hatch)}" fill="var(--jy-fixed)"/>` +
        `<path d="M0,0V${f(hatch)}" stroke="var(--jy-muted)" stroke-width="${f(sw * 0.9)}"/></pattern></defs>`,
    );
    parts.push(`<g transform="translate(${f(-x0)},${f(y1)}) scale(1,-1)" style="--sw:${f(sw)}">`);
    for (const rail of doc.rails || []) parts.push(`<path class="jy-rail" d="${line([rail.from, rail.to])}"/>`);
    parts.push(`<g class="jy-traces">`);
    for (const trace of doc.traces || []) parts.push(`<path class="jy-trace" d="${line(trace.points, doc.cyclic)}"/>`);
    parts.push(`</g>`);
    const space = doc.space;
    if (space) {
      // A spatial mechanism: projected items, drawn farthest first.
      parts.push(`<g data-space="1">`);
      space.items.forEach((item, i) => {
        const fill = item.role === "fixed" ? `url(#${id}h)` : `var(--jy-${item.role})`;
        if (item.kind === "ring") {
          parts.push(`<path class="jy-s" data-item="${i}" fill="${fill}"/>`);
        } else if (item.kind === "disc") {
          parts.push(
            `<g data-item="${i}"><path class="jy-s" fill="${fill}"/>` +
              (item.spokes ? `<path class="jy-spoke" stroke-width="${f(sw * 0.9)}"/>` : "") +
              `</g>`,
          );
        } else {
          parts.push(
            `<g data-item="${i}"><path class="jy-flexedge" stroke-width="${f(item.width + 2 * sw)}"/>` +
              `<path class="jy-link" stroke="var(--jy-${item.role})" stroke-width="${f(item.width)}"/></g>`,
          );
        }
      });
      parts.push(`</g>`);
      (doc.traces || []).forEach((trace, t) => parts.push(`<circle class="jy-tracer" data-tracer="${t}" r="${f(sw * 2.4)}"/>`));
    }
    const belts = (doc.connectors || []).filter((c) => c.kind === "belt");
    const strips = (doc.connectors || []).filter((c) => c.kind === "strip");
    const grooves = (doc.connectors || []).filter((c) => c.kind === "groove");
    doc.bodies.forEach((body, i) => {
      const inner = [];
      let clip = 0;
      for (const shape of body.shapes) {
        if (shape.style === "pivot") {
          inner.push(pivot(shape.at, shape.r));
          continue;
        }
        const d = shape.rings.map(ring).join("");
        if (shape.style === "solid") {
          const fill = body.role === "fixed" ? `url(#${id}h)` : `var(--jy-${body.role})`;
          inner.push(`<path class="jy-s" fill="${fill}" d="${d}"/>`);
        } else if (shape.style === "thread") {
          const t = thread(shape);
          const cid = `${id}c${i}_${clip++}`;
          inner.push(
            `<path class="jy-s" fill="var(--jy-${body.role})" d="${d}"/><clipPath id="${cid}"><path d="${d}"/></clipPath>` +
              `<g clip-path="url(#${cid})"><g transform="translate(${f(t.x)},${f(t.y)}) rotate(${f(t.angle)})">` +
              `<g data-thread="${i}" data-lead="${shape.lead}" data-pitch="${t.pitch}">${t.lines}</g></g></g>`,
          );
        } else {
          inner.push(`<path class="jy-${shape.style}" d="${d}"/>`);
        }
      }
      belts.forEach((belt, b) => {
        if (belt.body === i && !belt.frames) inner.push(beltMarkup(belt, b, sw));
      });
      for (const trace of doc.traces || [])
        if (trace.body === i)
          inner.push(`<circle class="jy-tracer" cx="${f(trace.at[0])}" cy="${f(trace.at[1])}" r="${f(sw * 2.4)}"/>`);
      const label =
        body.id === "ground"
          ? ""
          : `<text class="jy-label" transform="scale(1,-1)" data-label="${i}" font-size="${f(size * 0.032)}" text-anchor="middle">${body.id.replace(/_/g, " ")}</text>`;
      parts.push(`<g data-body="${i}"><g data-rot="${i}">${inner.join("")}</g>${label}</g>`);
    });
    // Pulleys on moving bodies: the belt is drawn over the bodies, like a strip.
    belts.forEach((belt, b) => {
      if (belt.frames) parts.push(beltMarkup(belt, b, sw));
    });
    grooves.forEach((groove, s) => {
      parts.push(`<path class="jy-flexedge" data-groove="${s}" stroke-width="${f(groove.width + 2 * sw)}"/>`);
      parts.push(`<path class="jy-groove" data-groove="${s}" stroke-width="${f(groove.width)}"/>`);
    });
    strips.forEach((strip, s) => {
      const width = Math.max(strip.width, sw * 2.2);
      parts.push(`<path class="jy-flexedge" data-strip="${s}" stroke-width="${f(width + 2 * sw)}"/>`);
      parts.push(`<path class="jy-flex" data-strip="${s}" stroke-width="${f(width)}"/>`);
    });
    parts.push(`</g>`);
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${f(size)} ${f(size)}`);
    svg.setAttribute("class", "jy-plate");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `${doc.id}: computed motion`);
    svg.innerHTML = parts.join("");
    this.host.replaceChildren(svg);
    this.svg = svg;

    // Per-frame updaters.
    if (space) this.animateSpace(svg, space);
    doc.bodies.forEach((body, i) => {
      const g = svg.querySelector(`[data-body="${i}"]`);
      const r = svg.querySelector(`[data-rot="${i}"]`);
      const label = svg.querySelector(`[data-label="${i}"]`);
      const moving = body.a.length > 1;
      const place = (k, t) => {
        const x = moving ? lerp(body.x, k, t, 0) : body.x[0];
        const y = moving ? lerp(body.y, k, t, 0) : body.y[0];
        const a = moving ? lerp(body.a, k, t, body.net_a || 0) : body.a[0];
        g.setAttribute("transform", `translate(${f(x)},${f(y)})`);
        r.setAttribute("transform", `rotate(${f(a)})`);
      };
      if (label) label.setAttribute("y", f(-size * 0.035));
      if (moving) this.updaters.push(place);
      else place(0, 0);
      if (body.spin)
        for (const el of svg.querySelectorAll(`[data-thread="${i}"]`)) {
          const lead = +el.dataset.lead;
          const pitch = +el.dataset.pitch;
          this.updaters.push((k, t) => {
            const spin = lerp(body.spin, k, t, body.net_spin || 0);
            el.setAttribute("transform", `translate(${f(mod((spin / 360) * lead, pitch))},0)`);
          });
        }
    });
    belts.forEach((belt, b) => {
      const el = svg.querySelector(`[data-belt="${b}"]`);
      if (el && new Set(belt.travel).size > 1)
        this.updaters.push((k, t) => el.setAttribute("stroke-dashoffset", f(-lerp(belt.travel, k, t, belt.net_travel || 0))));
      if (belt.frames) {
        // Pulleys on moving bodies: the path itself changes from frame to frame.
        const els = svg.querySelectorAll(`[data-beltpath="${b}"]`);
        const paths = belt.frames.map((pts) => line(pts, true));
        this.updaters.push((k, t) => {
          const d = paths[t > 0.5 ? (k + 1) % this.n : k];
          for (const e of els) e.setAttribute("d", d);
        });
      }
    });
    grooves.forEach((groove, s) => {
      const els = svg.querySelectorAll(`[data-groove="${s}"]`);
      const paths = groove.frames.map((pts) => line(pts));
      const draw = (k) => {
        for (const el of els) el.setAttribute("d", paths[k]);
      };
      draw(0);
      if (new Set(paths).size > 1) this.updaters.push((k, t) => draw(t > 0.5 ? (k + 1) % this.n : k));
    });
    strips.forEach((strip, s) => {
      const els = svg.querySelectorAll(`[data-strip="${s}"]`);
      const draw = (k) => {
        const d = line(strip.frames[k]);
        for (const el of els) el.setAttribute("d", d);
      };
      this.updaters.push((k, t) => draw(t > 0.5 ? (k + 1) % this.n : k));
      draw(0);
    });
    this.apply();
  }

  /** A spatial mechanism: move each projected item and keep the far ones behind. */
  animateSpace(svg, space) {
    const group = svg.querySelector(`[data-space]`);
    const els = space.items.map((_, i) => group.querySelector(`[data-item="${i}"]`));
    const draw = (item, el, k, t) => {
      const frames = item.frames;
      let pts = frames[Math.min(k, frames.length - 1)];
      const next = frames.length > 1 && t > 0 ? frames[Math.min(k + 1, frames.length - 1)] : null;
      if (item.kind === "disc") {
        const v = next ? pts.map((p, j) => p + (next[j] - p) * t) : pts;
        el.children[0].setAttribute("d", discOutline(v));
        if (item.spokes) el.children[1].setAttribute("d", discSpokes(v, item.spokes));
        return;
      }
      if (next) pts = pts.map(([x, y], j) => [x + (next[j][0] - x) * t, y + (next[j][1] - y) * t]);
      if (pts.length === 1) pts = [pts[0], pts[0]];
      const d = line(pts, item.kind === "ring");
      if (el.tagName === "g") for (const path of el.children) path.setAttribute("d", d);
      else el.setAttribute("d", d);
    };
    let current = -1;
    const stack = (k) => {
      const order = space.order_at[k];
      if (order === current) return;
      current = order;
      group.append(...space.order[order].map((i) => els[i]));
    };
    space.items.forEach((item, i) => {
      draw(item, els[i], 0, 0);
      if (item.frames.length > 1) this.updaters.push((k, t) => draw(item, els[i], k, t));
    });
    stack(0);
    if (space.order.length > 1) this.updaters.push((k) => stack(k));
    (this.doc.traces || []).forEach((trace, n) => {
      const dot = svg.querySelector(`[data-tracer="${n}"]`);
      const pts = trace.points;
      this.updaters.push((k, t) => {
        const a = pts[k];
        const b = pts[(k + 1) % pts.length];
        dot.setAttribute("cx", f(a[0] + (b[0] - a[0]) * t));
        dot.setAttribute("cy", f(a[1] + (b[1] - a[1]) * t));
      });
    });
  }

  /** Show or hide traced paths and labels. */
  apply() {
    this.svg.classList.toggle("jy-no-paths", !this.options.paths);
    this.svg.classList.toggle("jy-labels", !!this.options.labels);
  }

  /** Go to a position in the cycle, 0 ≤ phase < 1. */
  set(phase) {
    this.phase = ((phase % 1) + 1) % 1;
    const pos = this.phase * this.n;
    const k = Math.min(Math.floor(pos), this.n - 1);
    const t = pos - k;
    for (const update of this.updaters) update(k, t);
  }

  /** The frame index nearest to the current phase. */
  get frame() {
    return Math.round(this.phase * this.n) % this.n;
  }
}

// A disc in projection: centre and two radii at right angles, [cx, cy, ax, ay, bx, by].
const KAPPA = 0.5523;
const DISC_UNITS = [[1, 0], [1, KAPPA], [KAPPA, 1], [0, 1], [-KAPPA, 1], [-1, KAPPA], [-1, 0], [-1, -KAPPA], [-KAPPA, -1], [0, -1], [KAPPA, -1], [1, -KAPPA], [1, 0]];
function discOutline([cx, cy, ax, ay, bx, by]) {
  const p = DISC_UNITS.map(([u, v]) => `${f(cx + u * ax + v * bx)},${f(cy + u * ay + v * by)}`);
  return `M${p[0]}C${p.slice(1, 4).join(" ")}C${p.slice(4, 7).join(" ")}C${p.slice(7, 10).join(" ")}C${p.slice(10, 13).join(" ")}Z`;
}
function discSpokes([cx, cy, ax, ay, bx, by], count) {
  let d = "";
  for (let j = 0; j < count; j++) {
    const c = Math.cos((2 * Math.PI * j) / count);
    const s = Math.sin((2 * Math.PI * j) / count);
    d += `M${f(cx)},${f(cy)}L${f(cx + c * ax + s * bx)},${f(cy + c * ay + s * by)}`;
  }
  return d;
}

function lerp(values, k, t, net) {
  const a = values[k];
  const b = k + 1 < values.length ? values[k + 1] : values[0] + net;
  return a + (b - a) * t;
}
const mod = (a, b) => ((a % b) + b) % b;

function pivot([x, y], r) {
  const half = 1.5 * r;
  const base = y - 2.3 * r;
  let ticks = "";
  for (let i = 0; i < 6; i++)
    ticks += `<path class="jy-tick" d="M${f(x - half * 1.25 + i * half * 0.5)},${f(base)}l${f(-half * 0.4)},${f(-half * 0.45)}"/>`;
  return (
    `<path class="jy-pivot" d="M${f(x)},${f(y)}L${f(x - half)},${f(base)}L${f(x + half)},${f(base)}Z"/>` +
    `<path class="jy-rail" d="M${f(x - half * 1.4)},${f(base)}L${f(x + half * 1.4)},${f(base)}"/>${ticks}`
  );
}

function thread(shape) {
  const [x0, y0] = shape.p0;
  const [x1, y1] = shape.p1;
  const length = Math.hypot(x1 - x0, y1 - y0);
  const angle = (Math.atan2(y1 - y0, x1 - x0) * 180) / Math.PI;
  const d = shape.d;
  const pitch = shape.lead / d > 0.5 ? shape.lead / 2 : shape.lead;
  let lines = "";
  for (let k = -2; k < Math.floor(length / pitch) + 3; k++)
    lines += `<path class="jy-thread" d="M${f(k * pitch - 0.22 * d)},${f(-d / 2)}L${f(k * pitch + 0.22 * d)},${f(d / 2)}"/>`;
  return { lines, x: x0, y: y0, angle, pitch };
}

function beltMarkup(belt, index, sw) {
  const pts = belt.points;
  let length = 0;
  for (let i = 0; i < pts.length; i++) {
    const q = pts[(i + 1) % pts.length];
    length += Math.hypot(q[0] - pts[i][0], q[1] - pts[i][1]);
  }
  const width = Math.max(belt.width, sw * 2);
  const wanted = { belt: 2.4, chain: 1.6, cable: 3.0 }[belt.style] * width;
  const net = belt.net_travel || 0;
  const period = Math.abs(net) > 1e-6 ? Math.abs(net) / Math.max(1, Math.round(Math.abs(net) / wanted)) : length / Math.max(1, Math.round(length / wanted));
  const mark = period * (belt.style !== "cable" ? 0.5 : 0.25);
  const band = belt.style !== "cable" ? width : width * 0.45;
  const d = line(pts, true);
  return (
    `<path class="jy-flexedge" data-beltpath="${index}" stroke-width="${f(band + 2 * sw)}" d="${d}"/>` +
    `<path class="jy-flex" data-beltpath="${index}" stroke-width="${f(band)}" d="${d}"/>` +
    `<path data-belt="${index}" data-beltpath="${index}" fill="none" stroke="var(--jy-ink)" opacity=".55" stroke-width="${f(band * 0.5)}" ` +
    `stroke-dasharray="${f(mark * 0.45)} ${f(period - mark * 0.45)}" stroke-dashoffset="${f(-belt.travel[0])}" d="${d}"/>`
  );
}

/**
 * One clock for every plate on a page, so they move in step and stop together.
 * Only plates that are on screen are updated.
 */
export class Clock {
  constructor() {
    this.plates = new Set();
    this.visible = new Set();
    this.speed = 1;
    this.playing = !matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.phase = 0;
    this.listeners = new Set();
    this.last = null;
    this.observer = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          const plate = e.target.__plate;
          if (!plate) continue;
          if (e.isIntersecting) this.visible.add(plate);
          else this.visible.delete(plate);
        }
        this.kick();
      },
      { rootMargin: "100px" },
    );
    this.tick = this.tick.bind(this);
    document.addEventListener("visibilitychange", () => this.kick());
  }
  add(plate) {
    this.plates.add(plate);
    plate.host.__plate = plate;
    this.observer.observe(plate.host);
    plate.set(this.phase);
  }
  remove(plate) {
    this.plates.delete(plate);
    this.visible.delete(plate);
    this.observer.unobserve(plate.host);
  }
  onTick(fn) {
    this.listeners.add(fn);
  }
  play(on = true) {
    this.playing = on;
    this.kick();
  }
  seek(phase) {
    this.phase = ((phase % 1) + 1) % 1;
    this.draw();
  }
  kick() {
    if (this.playing && !this.raf && !document.hidden && this.visible.size) {
      this.last = null;
      this.raf = requestAnimationFrame(this.tick);
    }
  }
  tick(now) {
    this.raf = null;
    if (!this.playing || document.hidden || !this.visible.size) return;
    if (this.last != null) this.phase = (this.phase + (((now - this.last) / 1000) * this.speed) / CYCLE_SECONDS) % 1;
    this.last = now;
    this.draw();
    this.raf = requestAnimationFrame(this.tick);
  }
  draw() {
    for (const plate of this.visible) plate.set(this.phase);
    for (const fn of this.listeners) fn(this.phase);
  }
}
