const $ = (q) => document.querySelector(q);
const bundle = window.bundle;
const picks = bundle?.picks ?? (await get("fields/picks.json"));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
async function get(path) {
  const r = await fetch(path);
  if (!r.ok) throw Error("Unavailable");
  return r.json();
}
const levels = bundle?.fields ?? (await get("fields/fields.json"));
const botUrl = (name) => bundle?.bots[name] ?? "qbot/" + name + ".png";
function mascot(name) {
  const img = $("#bot");
  if (img.dataset.state === name) return;
  img.dataset.state = name;
  img.src = botUrl(name);
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
    img.animate(
      [
        { translate: "0 8px", rotate: "-5deg" },
        { translate: "0 -5px", rotate: "4deg" },
        { translate: "0 0", rotate: "0deg" },
      ],
      { duration: 390, easing: "ease-out" },
    );
}
let audio,
  sound = true;
try {
  sound = localStorage.getItem("qbot-mute") !== "yes";
} catch {}
const sounds = {
  pin: [
    [490, 820, 0.1],
    [930, 1020, 0.07, 0.065],
  ],
  scan: [
    [170, 550, 0.48],
    [420, 880, 0.24, 0.42],
    [510, 1020, 0.22, 0.68],
    [680, 1360, 0.24, 0.93],
  ],
  hit: [
    [523, 523, 0.18],
    [659, 659, 0.2, 0.09],
    [784, 784, 0.19, 0.18],
    [1047, 1047, 0.4, 0.28],
  ],
  bot: [
    [392, 510, 0.13],
    [660, 880, 0.18, 0.11],
    [1060, 940, 0.18, 0.23],
  ],
  miss: [
    [440, 330, 0.15],
    [330, 220, 0.23, 0.14],
  ],
  next: [[370, 740, 0.15]],
  finish: [
    [392, 392, 0.14],
    [523, 523, 0.19, 0.1],
    [659, 659, 0.24, 0.2],
    [784, 784, 0.3, 0.3],
    [1047, 1047, 0.5, 0.42],
  ],
};
function cue(name) {
  if (!sound || !window.AudioContext) return;
  try {
    audio ??= new AudioContext();
    if (audio.state === "suspended") audio.resume();
    for (const [start, end, duration, delay = 0] of sounds[name]) {
      const osc = audio.createOscillator(),
        g = audio.createGain();
      const t = audio.currentTime + delay;
      osc.type = name === "scan" ? "sine" : "triangle";
      osc.frequency.setValueAtTime(start, t);
      osc.frequency.exponentialRampToValueAtTime(end, t + duration);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(
        name === "scan" ? 0.048 : 0.09,
        t + 0.012,
      );
      g.gain.exponentialRampToValueAtTime(0.0001, t + duration);
      osc.connect(g);
      g.connect(audio.destination);
      osc.start(t);
      osc.stop(t + duration + 0.02);
    }
  } catch {}
}
function audioState() {
  const label = sound ? "Mute sound" : "Enable sound";
  $("#sound").title = label;
  $("#sound").setAttribute("aria-label", label);
  $("#sound").classList.toggle("muted", !sound);
}
audioState();
$("#sound").onclick = () => {
  sound = !sound;
  try {
    localStorage.setItem("qbot-mute", sound ? "no" : "yes");
  } catch {}
  if (!sound && audio) {
    audio.close();
    audio = null;
  }
  audioState();
  cue("next");
};

const src = (id) => bundle?.images[id] ?? "fields/" + id + ".webp";
const pics = {};
function image(id) {
  if (!pics[id]) {
    const im = new Image();
    im.src = src(id);
    pics[id] = im;
  }
  return pics[id];
}
const canvas = $("#slide"),
  c = canvas.getContext("2d");
const blue = "#52e5ff",
  pink = "#ff447b",
  lime = "#d4ff47",
  ink = "#100e1a";
let n = 0,
  f,
  im,
  pin = null,
  bot = null,
  history = [];
let phase = "loading",
  epoch = 0,
  motion = 0,
  W,
  H,
  view,
  hover = null,
  overview = null,
  drag = null,
  mask = true;
const clamp = (x, min, max) => Math.min(max, Math.max(min, x));
const number = (v) => v.toLocaleString("en-US");
const id = (i) => String(i + 1).padStart(2, "0");
const roundName = () => "Round " + id(n) + " / 04";
const total = (k) => history.filter((r) => r[k]).length;
function hit(point) {
  if (!point) return false;
  const [x, y] = point;
  let inside = 0;
  for (const poly of f.polys) {
    let match = false;
    for (
      let i = 0, j = poly.points.length - 1;
      i < poly.points.length;
      j = i++
    ) {
      const [a, b] = poly.points[i],
        [d, e] = poly.points[j];
      if (b > y != e > y && x < ((d - a) * (y - b)) / (e - b) + a)
        match = !match;
    }
    if (match) inside += poly.exclude ? -1 : 1;
  }
  return inside > 0;
}
function viewport(z = 1, x = f.w / 2, y = f.h / 2) {
  z = clamp(z, 1, 12);
  const s = Math.min(W / f.w, H / f.h) * z;
  const edge = (v, max, len) =>
    max * s <= len ? max / 2 : clamp(v, len / (2 * s), max - len / (2 * s));
  return { z, s, x: edge(x, f.w, W), y: edge(y, f.h, H) };
}
const world = ([x, y]) => [
  (x - W / 2) / view.s + view.x,
  (y - H / 2) / view.s + view.y,
];
const pixel = ([x, y]) => [
  (x - view.x) * view.s + W / 2,
  (y - view.y) * view.s + H / 2,
];
function resize() {
  W = canvas.clientWidth;
  H = canvas.clientHeight;
  const ratio = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(W * ratio);
  canvas.height = Math.round(H * ratio);
  c.setTransform(ratio, 0, 0, ratio, 0, 0);
  if (f) view = viewport(view?.z, view?.x, view?.y);
  draw();
}
function circle(x, y, r) {
  c.beginPath();
  c.arc(x, y, r, 0, Math.PI * 2);
}
function textBadge(text, x, y, color) {
  c.font = "bold 12px ui-monospace,monospace";
  const w = c.measureText(text).width + 18;
  x = clamp(x, w / 2 + 3, W - w / 2 - 3);
  c.beginPath();
  c.roundRect(x - w / 2, y - 12, w, 24, 6);
  c.fillStyle = ink;
  c.fill();
  c.textAlign = "center";
  c.fillStyle = color;
  c.fillText(text, x, y + 4);
}
function marker(point, color, name, other) {
  if (!point) return;
  const [x, y] = pixel(point);
  if (x < 0 || y < 0 || x > W || y > H) return;
  c.save();
  c.shadowBlur = 9;
  c.shadowColor = "#100925aa";
  circle(x, y, 13);
  c.lineWidth = 7;
  c.strokeStyle = ink;
  c.stroke();
  c.lineWidth = 3;
  c.strokeStyle = color;
  c.stroke();
  circle(x, y, 4);
  c.fillStyle = color;
  c.fill();
  c.lineWidth = 1.5;
  c.strokeStyle = ink;
  c.stroke();
  c.shadowBlur = 0;
  const same =
    other && Math.hypot(x - pixel(other)[0], y - pixel(other)[1]) < 60;
  let offset = name === "YOU" && same ? 36 : -36;
  if (y < 52) offset = 36;
  if (y > H - 52) offset = -36;
  textBadge(
    name,
    x + (same ? (name === "YOU" ? -23 : 23) : 0),
    y + offset,
    color,
  );
  c.restore();
}
function outlines(width) {
  c.beginPath();
  for (const p of f.polys) {
    c.moveTo(...p.points[0]);
    for (const pt of p.points) c.lineTo(...pt);
    c.closePath();
  }
  c.fillStyle = "#d6ff4950";
  c.fill("evenodd");
  c.lineJoin = "round";
  c.strokeStyle = ink;
  c.lineWidth = width * 1.9;
  c.stroke();
  c.strokeStyle = lime;
  c.lineWidth = width;
  c.stroke();
}
function loupe() {
  const [x, y] = hover;
  const pos = world(hover);
  if (pos[0] < 0 || pos[1] < 0 || pos[0] > f.w || pos[1] > f.h) return;
  const radius = clamp(W * 0.118, 52, 88);
  const lx = x + 2 * radius + 42 < W ? x + radius + 25 : x - radius - 25;
  const ly = clamp(y - radius * 0.7, radius + 8, H - radius - 8);
  c.save();
  circle(lx, ly, radius);
  c.fillStyle = "#eee";
  c.shadowColor = "#14122380";
  c.shadowBlur = 20;
  c.fill();
  c.shadowBlur = 0;
  c.clip();
  const s = view.s * 3;
  c.drawImage(im, lx - pos[0] * s, ly - pos[1] * s, f.w * s, f.h * s);
  c.beginPath();
  c.moveTo(lx - 15, ly);
  c.lineTo(lx + 15, ly);
  c.moveTo(lx, ly - 15);
  c.lineTo(lx, ly + 15);
  c.strokeStyle = ink;
  c.lineWidth = 1;
  c.stroke();
  c.restore();
  circle(lx, ly, radius);
  c.lineWidth = 5;
  c.strokeStyle = ink;
  c.stroke();
  circle(lx, ly, radius - 3);
  c.lineWidth = 1.5;
  c.strokeStyle = blue;
  c.stroke();
}
function mini() {
  const w = Math.min(152, W * 0.27),
    s = w / f.w,
    h = s * f.h,
    x = 13,
    y = H - h - 14;
  overview = { x, y, w, h, s };
  c.save();
  c.beginPath();
  c.roundRect(x - 3, y - 3, w + 6, h + 6, 6);
  c.fillStyle = ink;
  c.fill();
  c.translate(x, y);
  c.drawImage(im, 0, 0, w, h);
  c.beginPath();
  c.rect(0, 0, w, h);
  c.clip();
  c.strokeStyle = ink;
  c.lineWidth = 1.5;
  c.strokeRect(
    (view.x - W / (2 * view.s)) * s,
    (view.y - H / (2 * view.s)) * s,
    (W / view.s) * s,
    (H / view.s) * s,
  );
  for (const [pt, col] of [
    [pin, blue],
    [bot, pink],
  ])
    if (pt) {
      circle(pt[0] * s, pt[1] * s, 4);
      c.fillStyle = col;
      c.fill();
      c.stroke();
    }
  c.restore();
}
function draw() {
  if (!f || !im?.naturalWidth || !view) return;
  c.fillStyle = "#e6e4e9";
  c.fillRect(0, 0, W, H);
  const [x, y] = pixel([0, 0]);
  c.save();
  c.translate(x, y);
  c.scale(view.s, view.s);
  c.drawImage(im, 0, 0, f.w, f.h);
  if (phase === "revealed" && mask) outlines(3 / view.s);
  c.restore();
  marker(pin, blue, "YOU", bot);
  if (phase === "revealed") marker(bot, pink, "QBOT", pin);
  if (hover && phase === "ready") loupe();
  overview = null;
  if (view.z > 1.15) mini();
  canvas.style.touchAction = view.z > 1.01 ? "none" : "pan-y";
  $("#reset").textContent = Number(view.z.toFixed(1)) + "×";
}
function animate(duration, step) {
  const token = ++motion;
  return new Promise((resolve) => {
    const start = performance.now();
    function tick(now) {
      if (token !== motion) return resolve(false);
      const t = reduced ? 1 : clamp((now - start) / duration, 0, 1);
      step(t);
      if (t === 1) resolve(true);
      else requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  });
}
function fly(z, point) {
  const from = view,
    to = viewport(z, ...point);
  return animate(670, (t) => {
    const a = t * t * (3 - 2 * t);
    view = viewport(
      from.z + (to.z - from.z) * a,
      from.x + (to.x - from.x) * a,
      from.y + (to.y - from.y) * a,
    );
    draw();
  });
}
function score() {
  $("#you").textContent = total("you");
  $("#ai").textContent = total("ai");
  $("#round").textContent = roundName();
  $("#progress").innerHTML = levels
    .map((_, i) => {
      const r = history[i];
      return (
        '<i class="' +
        (!r
          ? i === n
            ? "now"
            : ""
          : r.you && r.ai
            ? "both"
            : r.you
              ? "human"
              : r.ai
                ? "bot"
                : "done") +
        '"></i>'
      );
    })
    .join("");
}
let advanceFrame = 0;
let paused = false;
function stopAdvance() {
  cancelAnimationFrame(advanceFrame);
  advanceFrame = 0;
  $("#pause").hidden = true;
  $("#controls").style.removeProperty("--left");
}
$("#pause").onclick = () => {
  paused = !paused;
  $("#pause").setAttribute("aria-label", paused ? "Resume" : "Pause");
};
function scheduleNext() {
  stopAdvance();
  const round = epoch,
    duration = 1650;
  let remaining = duration,
    last = performance.now();
  paused = false;
  $("#pause").hidden = false;
  $("#pause").setAttribute("aria-label", "Pause");
  function tick(now) {
    if (round !== epoch || phase !== "revealed") return;
    const rect = canvas.getBoundingClientRect();
    if (
      !paused &&
      !document.hidden &&
      !document.querySelector("dialog[open]") &&
      rect.bottom > rect.height * 0.4
    )
      remaining -= Math.min(100, now - last);
    last = now;
    if (remaining <= 0) {
      advance();
      return;
    }
    $("#controls").style.setProperty(
      "--left",
      (100 * remaining) / duration + "%",
    );
    advanceFrame = requestAnimationFrame(tick);
  }
  advanceFrame = requestAnimationFrame(tick);
}
function hint(text) {
  $("#hint").hidden = !text;
  $("#hint").textContent = text;
}
async function loadRound(i) {
  stopAdvance();
  const token = ++epoch;
  ++motion;
  n = i;
  f = levels[n];
  mascot("thanks-wave");
  pointers.clear();
  im = image(f.id);
  phase = "loading";
  pin = bot = hover = drag = null;
  mask = true;
  view = null;
  score();
  $("aside").classList.remove("revealed", "complete");
  $("#stamp").textContent = roundName();

  const pct = (f.frac * 100).toFixed(f.frac < 0.01 ? 2 : 1);
  $("#copy").innerHTML = "<span>Tumor area</span> <b>" + pct + "%</b>";
  hint("Loading slide…");
  try {
    await im.decode();
  } catch {
    hint("Slide unavailable · Restart to retry");
    return;
  }
  if (token !== epoch) return;
  phase = "ready";

  resize();
  hint("Tap the tumor");
  if (n + 1 < levels.length) image(levels[n + 1].id);
  for (const name of [
    "juggle",
    "laptop",
    "telescope-left",
    "coffee-shock-left",
  ]) {
    const preload = new Image();
    preload.src = botUrl(name);
  }
}
function renderResult() {
  const r = history[n];
  const headline = r.you
    ? r.ai
      ? "Both hit."
      : "You win."
    : r.ai
      ? "Qbot wins."
      : "Both missed.";
  $("aside").classList.add("revealed");
  $("#copy").innerHTML = "<strong>" + headline + "</strong>";
  $("#stamp").textContent = roundName();
  hint("");
  score();
}
function reveal() {
  if (phase !== "ready" || !pin) return;
  const p = picks.results[f.id],
    [a, b, right] = f.box;
  bot = f.rotated ? [p.y - b, right - p.x] : [p.x - a, p.y - b];
  const r = { you: hit(pin), ai: hit(bot) };
  history.push(r);
  hover = drag = null;
  view = viewport();
  phase = "revealed";
  renderResult();
  draw();
  scheduleNext();
  mascot(!r.ai ? "coffee-shock-left" : r.you ? "thanks-wave" : "juggle");
  cue(r.you ? "hit" : r.ai ? "bot" : "miss");
}
const pointers = new Map();
function position(e) {
  const r = canvas.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
}
function distance(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}
function zoom(z, xy = [W / 2, H / 2]) {
  if (!["ready", "revealed"].includes(phase)) return;
  ++motion;
  hover = null;
  const [x, y] = world(xy);
  const s = viewport(z).s;
  view = viewport(z, x - (xy[0] - W / 2) / s, y - (xy[1] - H / 2) / s);
  draw();
}
function place(point) {
  if (phase !== "ready") return;
  const [x, y] = point;
  if (x < 0 || y < 0 || x > f.w || y > f.h) return;
  pin = point;
  hover = null;
  hint("");
  cue("pin");
  mascot("telescope-left");

  draw();
}
canvas.onpointerdown = (e) => {
  if (!["ready", "revealed"].includes(phase)) return;
  ++motion;
  const p = position(e);
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, p);
  hover = null;
  if (pointers.size === 2) {
    const [a, b] = pointers.values();
    drag = { pinching: true, span: distance(a, b), z: view.z };
    return;
  }
  drag = { from: p, initial: view, moved: false };
};
canvas.onpointermove = (e) => {
  const pt = position(e);
  if (!drag) {
    if (phase === "ready" && e.pointerType === "mouse") {
      hover = pt;
      draw();
    }
    return;
  }
  if (!pointers.has(e.pointerId)) return;
  pointers.set(e.pointerId, pt);
  if (drag.pinching) {
    if (pointers.size === 2) {
      const [a, b] = pointers.values();
      zoom((drag.z * distance(a, b)) / Math.max(1, drag.span), [
        (a[0] + b[0]) / 2,
        (a[1] + b[1]) / 2,
      ]);
    }
    return;
  }
  if (distance(pt, drag.from) > 5) drag.moved = true;
  if (!drag.moved) return;
  const v = drag.initial;
  if (v.z <= 1.01 && phase === "ready") {
    hover = pt;
    draw();
    return;
  }
  view = viewport(
    v.z,
    v.x - (pt[0] - drag.from[0]) / v.s,
    v.y - (pt[1] - drag.from[1]) / v.s,
  );
  draw();
};
canvas.onpointerup = (e) => {
  pointers.delete(e.pointerId);
  if (!drag) return;
  const p = position(e),
    prev = drag;
  if (!pointers.size) drag = null;
  if (prev.pinching || prev.moved) return;
  if (
    overview &&
    p[0] >= overview.x &&
    p[0] <= overview.x + overview.w &&
    p[1] >= overview.y &&
    p[1] <= overview.y + overview.h
  ) {
    fly(1, [f.w / 2, f.h / 2]);
    return;
  }
  if (phase === "ready") {
    const point = world(p);
    if (point[0] < 0 || point[0] > f.w || point[1] < 0 || point[1] > f.h)
      return;
    pin = point;
    reveal();
  } else if (phase === "revealed") fly(view.z > 1.1 ? 1 : 4, world(p));
};
canvas.onpointercancel = () => {
  pointers.clear();
  drag = hover = null;
  draw();
};
canvas.onpointerleave = () => {
  if (hover) {
    hover = null;
    draw();
  }
};
canvas.onwheel = (e) => {
  if (!e.ctrlKey && !e.metaKey) return;
  e.preventDefault();
  if (view) zoom(view.z * Math.exp(-e.deltaY * 0.002), position(e));
};
canvas.onkeydown = (e) => {
  if (!view || phase !== "ready") return;
  const d = {
    ArrowRight: [1, 0],
    ArrowLeft: [-1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  };
  if (e.key === "Enter") {
    e.preventDefault();
    if (pin) reveal();
    else place([view.x, view.y]);
    return;
  }
  if (!d[e.key]) return;
  e.preventDefault();
  const delta = e.shiftKey ? 2 : 15,
    [dx, dy] = d[e.key],
    [x, y] = pin ?? [view.x, view.y];
  place([
    clamp(x + (dx * delta) / view.s, 0, f.w),
    clamp(y + (dy * delta) / view.s, 0, f.h),
  ]);
};
$("#in").onclick = () =>
  view && zoom(view.z * 1.75, pin ? pixel(pin) : [W / 2, H / 2]);
$("#out").onclick = () => view && zoom(view.z / 1.75);
$("#reset").onclick = () => zoom(1);
function advance() {
  if (phase !== "revealed") return;
  stopAdvance();
  if (n === 3) finish();
  else {
    cue("next");
    loadRound(n + 1);
  }
}
function restart() {
  history = [];
  pointers.clear();

  loadRound(0);
}
$("#restart").onclick = restart;
function info(title, body) {
  $("#help").innerHTML =
    "<h2>" +
    title +
    "</h2>" +
    body +
    '<button class="go" id="resume">Back to slide <span>→</span></button>';
  $("#resume").onclick = () => $("#info").close();
  $("#info").showModal();
}
function method() {
  info(
    "How Qbot picks",
    '<p>Google’s <a href="https://huggingface.co/google/embeddinggemma-biomed">EmbeddingGemma Biomed</a> encodes tissue patches. We keep the 11 × 11 grid of contextual vectors inside each patch, before the model averages them. This experimental use preserves location.</p><p><b>115,313 vectors, four slides.</b> Qdrant searches with the average of eight annotated examples from another slide. A <a href="https://qdrant.tech/documentation/search/search/#grouping-api">grouped search</a> returns the closest vector per slide. Qbot pins the center of that grid cell. Search never sees the target outlines.</p><p>' +
      "The game loads verified Qdrant picks before play." +
      ' Timing covers the grouped client call, excluding image encoding, and display. The percentage is the annotated fraction of the displayed crop, including background. Source dimensions refer to the original scans. You play on downsampled tissue views.</p><p><a href="https://camelyon17.grand-challenge.org/Data/">CAMELYON17</a> · Radboud University Medical Center · CC0. All four slides contain metastases. Google lists CAMELYON among its training sources. Game scores do not measure clinical accuracy.</p>',
  );
}
$("#method").onclick = method;
$("#rules").onclick = () =>
  info(
    "One tap per slide.",
    "<p>Tap the breast cancer metastasis in each lymph node. The green outline reveals the tumor. Each pin inside scores one point.</p><p>Pause to inspect a result. Use + and − or pinch to zoom. Arrow keys move a pin and Enter submits it.</p>",
  );
function finish() {
  cue("finish");
  const you = total("you"),
    ai = total("ai");
  $("aside").classList.add("complete");
  $("#copy").innerHTML =
    "<strong>" +
    (you === ai ? "Tie game" : you > ai ? "You win!" : "Qbot wins") +
    '</strong><button id="again">↻ Play again</button>';
  $("#again").onclick = restart;
}
function panel(id) {
  document
    .querySelectorAll(".dataView")
    .forEach((el) => (el.hidden = el.id !== id));
  document
    .querySelectorAll("[data-panel]")
    .forEach((el) => el.setAttribute("aria-pressed", el.dataset.panel === id));
}
document
  .querySelectorAll("[data-panel]")
  .forEach((el) => (el.onclick = () => panel(el.dataset.panel)));
document
  .querySelectorAll('a[href="#stats"]')
  .forEach((el) => (el.onclick = () => panel("patches")));
document
  .querySelectorAll(".close")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
new ResizeObserver(resize).observe(canvas);
resize();
await loadRound(0);

async function results() {
  const files = await Promise.all(
    ["hires", "detection", "evidence", "patch", "audit"].map(
      (key) => bundle?.[key] ?? get("fields/" + key + ".json"),
    ),
  );
  const [high, low, evidence, patch, audit] = files;
  function select(data) {
    $("#higher").setAttribute("aria-pressed", data === high);
    $("#lower").setAttribute("aria-pressed", data === low);
    $("#cut").value = 0;
    update(data);
  }
  $("#higher").onclick = () => select(high);
  $("#lower").onclick = () => select(low);
  const baseline = bundle?.baseline ?? (await get("fields/baseline.json"));
  const game = bundle?.bench ?? (await get("fields/bench.json"));
  const percent = (a, b) =>
    ((100 * a) / b).toFixed(1).replace(/\.0$/, "") + "%";
  function update(data) {
    const tests = data.records;
    if (tests.length !== 500) throw Error("Missing slides");
    const cut = $("#cut"),
      max = Math.ceil(Math.max(...tests.map((r) => Math.abs(r.score)))) + 1;
    cut.min = -max;
    cut.max = max;
    const labels = {
      tp: "Found",
      fn: "Missed",
      tn: "True negatives",
      fp: "False alarms",
    };
    const stages = {
      macro: "Macrometastases",
      micro: "Micrometastases",
      itc: "Isolated tumor cells",
    };
    function render() {
      const threshold = Number(cut.value);
      $("#value").textContent =
        threshold === 0 ? "0 · default" : threshold.toFixed(1);
      $("#default").disabled = threshold === 0;
      const count = { tp: 0, fn: 0, tn: 0, fp: 0 };
      const hits = { macro: 0, micro: 0, itc: 0 };
      for (const r of tests) {
        const yes = r.score >= threshold,
          positive = r.label !== "negative";
        count[positive ? (yes ? "tp" : "fn") : yes ? "fp" : "tn"]++;
        if (yes && positive) hits[r.label]++;
      }
      const { tp, tn, fp, fn } = count;
      const delta = (a, b) => Math.abs(a - b) + (a >= b ? " more" : " fewer");
      $("#trade").textContent =
        threshold === 0
          ? ""
          : delta(tp, data.tp) +
            " positives found · " +
            delta(fp, data.fp) +
            " false alarms";
      $("#sensitivity").textContent = percent(tp, tp + fn);
      $("#specificity").textContent = percent(tn, tn + fp);
      $("#accuracy").textContent = percent(tp + tn, tests.length);
      $("#pos").textContent = tp + " of " + (tp + fn) + " positives found";
      $("#neg").textContent = tn + " of " + (tn + fp) + " negatives correct";
      $("#correct").textContent = tp + tn + " of 500 correct";
      $("#dots").innerHTML = Object.keys(count)
        .map((k) => ('<i class="' + k + '"></i>').repeat(count[k]))
        .join("");
      $("#counts").innerHTML = Object.keys(count)
        .map(
          (k) =>
            '<div class="' +
            k +
            '"><b>' +
            count[k] +
            "</b> " +
            labels[k] +
            "</div>",
        )
        .join("");
      $("#sizes").innerHTML = Object.entries(stages)
        .map(([k, label]) => {
          const n = data.byLabel[k].n,
            p = percent(hits[k], n);
          return (
            '<div class="bar"><div>' +
            label +
            "<b>" +
            hits[k] +
            "/" +
            n +
            " · " +
            p +
            '</b></div><i style="width:' +
            p +
            '"></i></div>'
          );
        })
        .join("");
    }
    cut.oninput = render;
    $("#more").onclick = () => {
      cut.value = -0.4;
      render();
    };
    $("#less").onclick = () => {
      cut.value = 0.4;
      render();
    };
    $("#default").onclick = () => {
      cut.value = 0;
      render();
    };
    render();
    $("#timing").innerHTML =
      "<span>Median <b>" +
      data.p50 +
      " ms</b></span><span>95th percentile <b>" +
      data.p95 +
      " ms</b></span>";
    $("#summary").textContent =
      "At the default cutoff, balanced accuracy was " +
      percent((data.tp / 182 + data.tn / 318) / 2, 1) +
      ". Pooled ROC AUC was " +
      data.auc.toFixed(3) +
      ". Labeling every slide negative would give 63.6% accuracy and miss all 182 positives.";
  }
  select(high);
  lab(high, low, evidence, patch, percent);
  $("#raw").onclick = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            { high, low, baseline, evidence, patch, audit },
            null,
            2,
          ),
        ],
        {
          type: "application/json",
        },
      ),
    );
    link.download = "camelyon17-slide-predictions.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  $("#gameMetrics").textContent =
    "Qbot’s pin landed inside the annotated tumor on " +
    game.hits.filter(Boolean).length +
    " of four slides. Qdrant searched 115,313 visual vectors and returned one match per slide in " +
    game.p50 +
    " ms median across 200 warm local queries.";
}
results().catch(
  () =>
    ($("#editions").textContent = "Measurements unavailable. Reload to retry."),
);
async function sampling() {
  const entries = bundle?.audit ?? (await get("fields/audit.json"));
  const slider = $("#budget");
  let index = 1;
  const svg = $("#layer");
  function paint() {
    const n = Number(slider.value),
      slide = entries[index];
    const count = entries.filter((r) => r.first && r.first <= n).length;
    const covers = slide.first && slide.first <= n;
    $("#reached").textContent = count;
    $("#budgetValue").textContent = n;
    $("#sampleDots").innerHTML = entries
      .map(
        (r, i) =>
          '<i class="' +
          (r.first && r.first <= n ? "seen" : "") +
          (i === index ? " current" : "") +
          '"></i>',
      )
      .join("");
    $("#case").textContent =
      slide.slide.slice(8, 11) +
      " / " +
      slide.slide.slice(-5, -4) +
      " · " +
      {
        itc: "Isolated cells",
        macro: "Macrometastasis",
        micro: "Micrometastasis",
      }[slide.label];
    const w = slide.width,
      h = slide.height;
    const rotate = h > w;
    const width = rotate ? h : w,
      height = rotate ? w : h;
    const specimen = $("#specimen"),
      holder = $(".tissue");
    holder.style.aspectRatio = width + "/" + height;
    holder.style.width = Math.min(100, (60 * width) / height) + "%";
    const url = src(slide.slide.slice(0, -4));
    if (specimen.getAttribute("src") !== url) specimen.src = url;
    specimen.style.width = (w / width) * 100 + "%";
    specimen.style.height = (h / height) * 100 + "%";
    specimen.style.transform = rotate
      ? "translate(-50%,-50%) rotate(90deg)"
      : "translate(-50%,-50%)";
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    const fields = slide.fields
      .slice(0, n)
      .map(
        ([x, y]) =>
          '<rect x="' +
          x +
          '" y="' +
          y +
          '" width="384" height="384" vector-effect="non-scaling-stroke"/>',
      )
      .join("");
    const path = slide.polys
      .map((pts) => "M" + pts.map((p) => p.join(",")).join("L") + "Z")
      .join("");
    const transform = rotate ? "translate(" + h + ",0) rotate(90)" : "";
    svg.innerHTML =
      '<g transform="' +
      transform +
      '">' +
      fields +
      '<path d="' +
      path +
      '" fill-rule="evenodd" vector-effect="non-scaling-stroke"/></g>';
    $("#overlap").textContent = covers ? "Tumor sampled" : "Tumor missed";
    $("#overlap").classList.toggle("yes", !!covers);
  }
  $("#prevCase").onclick = () => {
    index = (index + entries.length - 1) % entries.length;
    paint();
  };
  $("#nextCase").onclick = () => {
    index = (index + 1) % entries.length;
    paint();
  };
  $("#showMiss").onclick = () => {
    do {
      index = (index + 1) % entries.length;
    } while (entries[index].first);
    slider.value = 24;
    paint();
  };
  slider.oninput = paint;
  paint();
}
sampling().catch(
  () => ($(".inspector").textContent = "Slide annotations unavailable."),
);

function lab(high, low, ev, patch, pct) {
  function vote(key) {
    const example = patch.examples[key];
    const label = key === "fn" || key === "tp" ? "Tumor" : "Negative";
    $("#queryPatch").innerHTML =
      '<figure><div><img alt="Test patch" src="' +
      src("vote-" + key + "-0") +
      '"></div><figcaption>Label · ' +
      label +
      "</figcaption></figure>";
    $("#matches").innerHTML = example.labels
      .map(
        (l, i) =>
          '<img class="' +
          (l ? "pos" : "neg") +
          '" title="Cosine similarity ' +
          example.similarity[i].toFixed(3) +
          '" alt="Neighbor ' +
          (i + 1) +
          ", " +
          (l ? "tumor" : "negative") +
          '" src="' +
          src("vote-" + key + "-" + (i + 1)) +
          '">',
      )
      .join("");
    $("#voteResult").innerHTML =
      "<span>" +
      example.votes +
      '/11 tumor votes</span><b class="' +
      (key.startsWith("t") ? "right" : "wrong") +
      '">' +
      (example.votes > 5 ? "Tumor" : "Negative") +
      " " +
      (key.startsWith("t") ? "✓" : "×") +
      "</b>";
    document
      .querySelectorAll("#voteFilters button")
      .forEach((el) =>
        el.setAttribute("aria-pressed", el.dataset.outcome === key),
      );
  }
  document
    .querySelectorAll("#voteFilters button")
    .forEach((el) => (el.onclick = () => vote(el.dataset.outcome)));
  vote("tp");
  const score = (v) => v.toFixed(3);
  const ci = (a) => a.map(score).join("–");
  const table = (cols, rows) =>
    "<table><thead><tr>" +
    cols.map((c) => "<th>" + c + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" +
          row.map((cell) => "<td>" + cell + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table>";
  const curve = (r, color) =>
    '<polyline fill="none" stroke="' +
    color +
    '" stroke-width="1.8" points="' +
    r.roc.map(([x, y]) => [30 + x * 230, 182 - y * 165].join(",")).join(" ") +
    '"/>';
  $("#roc").innerHTML =
    '<svg viewBox="0 0 284 219" role="img" aria-label="ROC curves showing sensitivity versus false positive rate"><path d="M30 17V182H260 M30 99H260 M145 17V182" stroke="#d3d9e1" fill="none"/><path d="M30 182L260 17" stroke="#9ca8ba" stroke-dasharray="3 4"/>' +
    curve(ev.low, "#9b6bc0") +
    curve(ev.high, "#007c77") +
    '<g fill="#526175" font-size="9"><text x="30" y="11">Sensitivity</text><text x="9" y="21">1.0</text><text x="9" y="103">0.5</text><text x="26" y="195">0</text><text x="139" y="195">0.5</text><text x="251" y="195">1.0</text><text x="105" y="212">False positive rate</text></g></svg>';
  $("#metrics").innerHTML = table(
    ["Metric", "24 fields", "6 views"],
    [
      ["ROC AUC", score(high.auc), score(low.auc)],
      ["95% interval", ci(ev.high.aucCI), ci(ev.low.aucCI)],
      [
        "Avg. precision",
        score(high.averagePrecision),
        score(low.averagePrecision),
      ],
      [
        "Balanced accuracy",
        ...[high, low].map((r) => pct((r.tp / 182 + r.tn / 318) / 2, 1)),
      ],
      ["Misses", high.fn, low.fn],
      ["False alarms", high.fp, low.fp],
    ],
  );
  $("#change").textContent =
    "Paired AUC difference " +
    score(high.auc - low.auc) +
    " (95% interval " +
    ci(ev.differenceCI) +
    ").";
  $("#foldtable").innerHTML = table(
    ["Held-out center", "Positive", "24-field AUC", "6-view AUC"],
    high.folds.map((f, i) => [
      "0" + (i + 1),
      f.positive + "/100",
      score(f.auc),
      score(low.folds[i].auc),
    ]),
  );
  $("#probeMetrics").innerHTML = table(
    ["Method", "Balanced accuracy"],
    [
      ["Linear classifier", (100 * patch.probe.balanced).toFixed(2) + "%"],
      [
        "Qdrant · " + patch.k + " neighbors",
        (100 * patch.neighbors.balanced).toFixed(2) + "%",
      ],
      [
        '<a href="https://huggingface.co/google/embeddinggemma-biomed#benchmark-results">Google’s reported result ↗</a>',
        "90.89%",
      ],
    ],
  );
  $("#probeNote").textContent =
    "Our sample used " +
    patch.train.toLocaleString("en-US") +
    " training patches, 1,024 for validation, and 2,048 for testing. The two methods differed by one correct prediction. Google reports a separate linear probe benchmark. These numbers cannot be used as whole-slide accuracy.";
  $("#patchPreview").innerHTML = ["Negative", "Positive"]
    .map(
      (name, i) =>
        '<figure><div><img loading="lazy" alt="' +
        name +
        ' PCam patch" src="' +
        src("pcam" + i) +
        '"></div><figcaption>' +
        name +
        "</figcaption></figure>",
    )
    .join("");
}
