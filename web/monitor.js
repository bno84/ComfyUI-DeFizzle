import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

function monitor(node) {
  // Keep ComfyUI's global button and input resets out of the player.
  const toggle = node.widgets?.find(w => w.name === "measure_clip");
  if (toggle) toggle.label = "Measure clip";
  const host = document.createElement("div");
  const shadow = host.attachShadow({ mode: "open" });
  shadow.innerHTML = `
    <style>
      * { box-sizing:border-box }
      section {
        display:flex; flex-direction:column; gap:8px; height:100%; min-height:330px;
        padding:10px; background:#141a20; color:#e4edf4; border-radius:8px;
        font:12px/1.3 system-ui; font-variant-numeric:tabular-nums; color-scheme:dark;
        container-type:inline-size; user-select:none;
      }
      .bar, footer, button { display:flex; align-items:center; gap:6px }
      button, select {
        appearance:none; border:1px solid #41505c; border-radius:6px;
        background:#26323c; color:inherit; height:32px; padding:0 10px;
        font:600 12px system-ui; cursor:pointer; white-space:nowrap; justify-content:center;
      }
      select { appearance:auto; padding:0 4px }
      button:hover:enabled { filter:brightness(1.2) }
      button:active:enabled { transform:translateY(1px) }
      :focus-visible { outline:2px solid #fff; outline-offset:2px }
      :disabled { opacity:.45; cursor:default }
      .play { background:#e4edf4; color:#141a20; width:80px }
      .icon { width:32px; padding:0 }
      svg { width:16px; height:16px; fill:currentColor }
      time { margin-left:4px; font-size:14px; font-weight:600 }
      .duration, footer { color:#b5c5d2 }
      .volume { margin-left:auto; display:flex; align-items:center; gap:4px }
      .volume input { accent-color:#60dfd1; width:clamp(54px,15cqw,110px); cursor:pointer; margin:0 }
      .sources { display:grid; grid-template-columns:1fr 1fr 1.25fr; gap:6px }
      .sources button { color:var(--ink); gap:8px }
      [aria-pressed=true] { background:var(--ink); border-color:var(--ink); color:#10191f !important }
      kbd { font:600 10px system-ui; border:1px solid; border-radius:4px; padding:1px 4px; opacity:.75 }
      .views, .legend, .fit:not([hidden]) { display:flex; align-items:center; gap:6px }
      .views { --ink:#c5d6e1; font-size:11px }
      .views button { height:25px; padding:0 7px; font-size:11px }
      .fit { cursor:pointer }
      .fit input { margin:0; accent-color:#60dfd1 }
      .legend { margin-left:auto; color:#60dfd1; gap:10px }
      .legend span:last-child { color:#ffb574 }
      .probe { position:absolute; inset-block:0; border-left:1px dashed #c9dbe5; pointer-events:none }
      .readings span { position:absolute; right:5px; background:#141a20; padding:0 3px;
        font-size:11px; pointer-events:none }
      .readings:not([hidden]) ~ .flutter { visibility:hidden }
      .solo { color:#efa4a2; font-weight:600; padding:4px 0 }
      .original-only .sources, .original-only .views { display:none }
      details { background:#1b252e; border-radius:5px; font-size:11px }
      summary { cursor:pointer; padding:4px 7px; color:#c5d6e1; font-weight:600 }
      summary span { float:right; color:#a9bbc7; font-weight:400 }
      dl { display:grid; grid-template-columns:repeat(3,1fr); margin:0; gap:1px; background:#141a20 }
      dl div { background:#202e38; padding:4px 7px; cursor:help }
      dt { color:#b5c5d2 }
      dd { margin:1px 0 0; font-size:12px; font-weight:600 }
      dd span:first-child { color:#efa4a2 }
      dd span:last-child:not(:only-child) { color:#60dfd1 }
      .plot { position:relative; flex:1; min-height:160px; overflow:hidden; border-radius:4px; background:#1b252e }
      canvas { display:block; position:absolute; width:100%; height:100%; touch-action:none; cursor:crosshair }
      .flutter { position:absolute; right:5px; pointer-events:none; font-size:11px;
        background:#202e38; padding:0 3px; border-radius:3px }
      .flutter span:first-child { color:#efa4a2 }
      .flutter span:last-child { color:#60dfd1 }
      .region, .head { position:absolute; inset-block:0; pointer-events:none }
      .region { background:#60dfd111; border-inline:1px solid #60dfd1; box-shadow:0 0 0 100vw #080b1055 }
      .head { width:2px; background:white; box-shadow:0 0 3px #000 }
      footer { min-height:26px }
      footer button { height:26px; padding:0 8px; margin-left:auto }
      @container (max-width:480px) {
        .bar { gap:3px }
        .play { width:36px }
        .play span, kbd, .duration { display:none }
        .sources button { padding:0 4px; gap:4px }
      }
    </style>
    <section tabindex="0" aria-label="DeFizzle player">
      <div class="bar">
        <select aria-label="Batch" hidden></select>
        <button class="icon restart" title="Restart loop (Home)" aria-label="Restart loop">
          <svg viewBox="0 0 16 16"><path d="M2 2h2v12H2zM14 2 5 8l9 6z"/></svg>
        </button>
        <button class="play" title="Play or pause (Space)">
          <svg viewBox="0 0 16 16"><path/></svg><span></span>
        </button>
        <button class="back" title="Back one second (←)">−1s</button>
        <button class="next" title="Forward one second (→)">+1s</button>
        <time>0:00.00</time><span class="duration"></span>
        <div class="volume">
          <button class="icon mute" aria-label="Mute" title="Mute">
            <svg viewBox="0 0 16 16"><path d="M1 6h3l5-4v12l-5-4H1z"/>
              <path class="waves" fill="none" stroke="currentColor" stroke-width="1.5"/>
            </svg>
          </button>
          <input type="range" min="0" max="100" value="100" aria-label="Volume">
        </div>
      </div>
      <div class="sources" role="group" aria-label="Listen to">
        <button style="--ink:#efa4a2">Original <kbd>O</kbd></button>
        <button style="--ink:#60dfd1">Repaired <kbd>R</kbd></button>
        <button style="--ink:#f2ce80" title="Original minus repaired">Difference <small></small> <kbd>D</kbd></button>
      </div>
      <div class="views" role="group" aria-label="Chart view">
        <button aria-pressed="true" title="Repaired minus original">Change</button>
        <button aria-pressed="false">Both traces</button>
        <label class="fit" title="Scale each change plot to its largest change in this clip">
          <input type="checkbox" checked>Fit clip
        </label>
        <div class="legend"><span>↓ Decrease</span><span>↑ Increase</span></div>
      </div>
      <div class="solo" hidden>Original only · No repair comparison</div>
      <details open hidden>
        <summary>Full clip<span></span></summary>
        <dl></dl>
      </details>
      <div class="plot">
        <canvas></canvas><div class="region" hidden></div><div class="head" hidden></div>
        <div class="probe" hidden></div><div class="readings" hidden></div>
        <div class="flutter" hidden></div>
      </div>
      <footer><span>Run the workflow to load audio.</span><button disabled>Reset loop</button></footer>
    </section>`;
  const root = shadow.querySelector("section");
  const find = (selector) => root.querySelector(selector);
  const play = find(".play"), reset = find("footer button"), select = find("select");
  const sources = [...root.querySelectorAll(".sources button")];
  const [original, repaired, diff] = sources;
  const canvas = find("canvas"), g = canvas.getContext("2d");
  const status = find("footer span"), clock = find("time");
  const flutter = find(".flutter");
  const region = find(".region"), head = find(".head");
  const volume = find("input"), mute = find(".mute");
  const widget = node.addDOMWidget("timeline", "defizzle", host, {
    serialize: false,
    hideOnZoom: false,
    hideInPanel: true,
    getMinHeight: () => 450,
  });
  widget.serialize = false;
  node.setSize([Math.max(node.size[0], 520), Math.max(node.size[1], 640)]);
  let clips = [],
    clip,
    ctx,
    buffers,
    generation = 0,
    voices = [],
    mode = 1,
    previous = 1;
  let start = 0, offset = 0, lo = 0, hi = 0, frame, anchor = null, end;
  const position = () =>
    voices.length
      ? lo + (offset - lo + Math.max(0, ctx.currentTime - start)) % (hi - lo)
      : offset;
  function format(seconds) {
    const n = Math.round(seconds * 100);
    return Math.floor(n / 6000) + ":" + String(Math.floor(n / 100) % 60).padStart(2, "0") +
      "." + String(n % 100).padStart(2, "0");
  }
  const views = [...root.querySelectorAll(".views button")];
  const fit = find(".fit input"), legend = find(".legend");
  const probe = find(".probe"), readings = find(".readings");
  let change = true;
  const teal = "#60dfd1", orange = "#ffb574", pink = "#efa4a2";
  function showSummary() {
    const data = clip.summary;
    find("details").hidden = !data;
    if (!data) return;
    find("summary span").textContent = clip.original_only ? "Original" : "Original → Repaired";
    const list = find("dl");
    list.replaceChildren();
    function metric(name, hint, values, unit) {
      const row = document.createElement("div");
      const title = document.createElement("dt");
      const result = document.createElement("dd");
      title.textContent = name;
      row.title = hint;
      const digits = unit === "%" ? 1 : 2;
      if (Array.isArray(values)) {
        values.forEach((value, i) => {
          const span = document.createElement("span");
          span.textContent = value == null ? "—" : value.toFixed(digits) + unit;
          if (i) result.append(" → ");
          result.append(span);
        });
      } else {
        result.textContent = values == null ? (clip.original_only ? "No comparison" : "Too few attacks")
          : (values >= 0.0005 ? "+" : "") + (Math.abs(values) < 0.0005 ? 0 : values).toFixed(3) + unit;
      }
      row.append(title, result);
      list.append(row);
    }
    metric("Repeating share", "Estimated share of audible treble that repeats. Requires audible treble and 140 ms.",
      data.share, "%");
    metric("Multi-lag repetition", "Correlation at 40, 80 and 120 ms versus nearby lags. Aim for zero. Negative can indicate overcorrection.",
      data.repetition, "%");
    metric("Steady ripple", "Persistent 40 ms level pattern. Requires 1.2 s. Near zero means little steady ripple.",
      data.ripple, "%");
    metric("Attack level Δ", "Median treble change around original attacks. Negative means softer. Requires three attacks.",
      data.attack, " dB");
    metric("Pre-attack noise", "Mean excess treble 15 to 4 ms before original attacks. Requires three attacks.",
      data.pre, " dB");
    metric("Stereo wobble", "Left/right treble balance movement over 300 ms. Requires stereo audio.",
      data.wobble, " dB");
  }

  const groups = [
    ["Repair targets", "↓ Lower is better", [
      ["40 ms repetition", 0, 3, 1],
      ["Periodic gain fluctuation", 1, 4, 0.6],
    ]],
    ["Potential side effects", "↑ Watch for increases", [
      ["Level flutter · 6–13 Hz", 2, 5, 7],
      ["Spectral flutter · decays", 8, 9, 2],
    ]],
  ];
  const substitution = ["Repair activity", "", [
    ["Repeat evidence", 6, null, 1],
    ["Noise mix", 7, null, 1],
  ]];
  const unrepeat = ["Repair activity", "First pass · any adjustment", [
    ["Active bands", 6, null, 1],
  ]];
  const soloGroups = [
    groups[0],
    ["Flutter", "6–13 Hz", groups[1][2]],
  ];
  views.forEach((button, i) => button.onclick = () => {
    change = i === 0;
    views.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
    find(".fit").hidden = !change;
    legend.firstElementChild.textContent = change ? "↓ Decrease" : "Repaired";
    legend.lastElementChild.textContent = change ? "↑ Increase" : "Original";
    legend.lastElementChild.style.color = change ? orange : pink;
    plot();
    draw();
  });
  fit.onchange = plot;

  // Keep the playhead and pointer separate from the static chart.
  let rows = [];
  function plot() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    canvas.width = w * 2;
    canvas.height = h * 2;
    g.scale(2, 2);
    probe.hidden = readings.hidden = true;
    readings.replaceChildren();
    rows = [];
    if (!buffers) return;
    const trace = clip.trace, dx = w * clip.hop / buffers[0].duration;
    const header = h < 270 ? 17 : 21;
    const sections = clip.original_only ? soloGroups : [...groups, clip.unrepeat ? unrepeat : substitution];
    const count = sections.reduce((n, section) => n + section[2].length, 0);
    const step = (h - sections.length * header) / count;
    let y = 0;
    for (const [title, hint, items] of sections) {
      g.fillStyle = "#10171e";
      g.fillRect(0, y, w, header);
      g.font = "600 11px system-ui";
      g.fillStyle = "#e4edf4";
      g.fillText(title, 6, y + header / 2 + 4);
      g.font = "11px system-ui";
      g.fillStyle = "#bdcbd5";
      g.fillText(hint, w - g.measureText(hint).width - 6, y + header / 2 + 4);
      y += header;
      for (const [label, a, other, max] of items) {
        const b = clip.original_only ? null : other;
        const counts = a === 8 ? trace[10] : null;
        const differential = change && b !== null;
        const unit = a === 2 || a === 8 ? " dB" : "";
        const readout = document.createElement("span");
        readout.style.top = y + "px";
        readings.append(readout);
        rows.push({ a, b, counts, differential, unit, readout });
        if (counts) flutter.style.top = y + "px";
        const top = y + 14, bottom = y + step - 2;
        g.fillStyle = rows.length % 2 ? "#1b252e" : "#202e38";
        g.fillRect(0, y, w, step);
        g.fillStyle = "#dae4ea";
        g.fillText(label, 6, y + 11);
        if (counts) {
          g.fillStyle = "#111920";
          counts.forEach((n, j) => {
            if (!n) g.fillRect(j * dx, top, dx + 0.3, bottom - top);
          });
        }
        if (differential) {
          const mid = (top + bottom) / 2;
          const range = fit.checked ? trace[a].reduce((peak, v, j) =>
            Math.max(peak, Math.abs(trace[b][j] - v)), 0.001) : max;
          g.fillStyle = "#a9bbc7";
          g.fillText("±" + range.toFixed(3) + unit, 13 + g.measureText(label).width, y + 11);
          trace[a].forEach((v, j) => {
            if (counts && !counts[j]) return;
            const delta = trace[b][j] - v;
            g.fillStyle = delta > 0 ? orange : teal;
            g.fillRect(j * dx, mid, dx + 0.15,
              -(mid - top) * Math.max(-1, Math.min(1, delta / range)));
          });
          g.fillStyle = "#adc3d06b";
          g.fillRect(0, mid - 0.5, w, 1);
        } else {
          for (const k of [a, b]) {
            if (k === null) continue;
            g.strokeStyle = clip.original_only ? pink : b === null ? "#e1be67" : k === a ? pink : teal;
            g.beginPath();
            trace[k].forEach((v, j) => {
              if (counts && !counts[j]) return;
              const x = j * dx, level = bottom - (bottom - top) * Math.min(1, v / max);
              if (!j || (counts && !counts[j - 1])) g.moveTo(x, level);
              else g.lineTo(x, level);
              if (counts && !counts[j + 1]) g.lineTo(x + Math.max(1, dx), level);
            });
            g.stroke();
          }
        }
        y += step;
      }
    }
  }
  function inspect(t) {
    const j = Math.min(clip.trace[0].length - 1, Math.floor(t / clip.hop));
    probe.hidden = readings.hidden = false;
    probe.style.left = 100 * t / buffers[0].duration + "%";
    for (const { a, b, counts, differential, unit, readout } of rows) {
      const v = clip.trace[a][j];
      readout.style.color = "#e4edf4";
      if (counts && !counts[j]) {
        readout.textContent = "No decay";
      } else if (differential) {
        const delta = clip.trace[b][j] - v;
        if (delta) readout.style.color = delta > 0 ? orange : teal;
        readout.textContent = (delta > 0 ? "+" : "") + delta.toFixed(3) + unit;
      } else {
        readout.textContent = v.toFixed(3) +
          (b === null ? "" : " → " + clip.trace[b][j].toFixed(3)) + unit;
      }
    }
  }
  const observer = new ResizeObserver(plot);
  observer.observe(canvas);
  function showFlutter(a, b) {
    const counts = clip.trace[10];
    flutter.hidden = !counts;
    if (!counts) return;
    let n = 0, before = 0, after = 0;
    // Weight the 40 ms bins by the number of decay observations in each.
    const first = Math.floor(a / clip.hop);
    const last = Math.min(counts.length, Math.ceil(b / clip.hop));
    for (let j = first; j < last; j++) {
      n += counts[j];
      before += counts[j] * clip.trace[8][j] ** 2;
      if (!clip.original_only) after += counts[j] * clip.trace[9][j] ** 2;
    }
    flutter.style.color = "";
    if (!n) {
      flutter.textContent = "No decays detected";
      return;
    }
    if (clip.original_only) {
      flutter.textContent = Math.sqrt(before / n).toFixed(3) + " dB · " +
        (n * 0.005).toFixed(2) + " s";
      return;
    }
    if (change) {
      const delta = Math.sqrt(after / n) - Math.sqrt(before / n);
      flutter.style.color = delta === 0 ? "" : delta > 0 ? orange : teal;
      flutter.textContent = "Loop " + (delta > 0 ? "+" : "") + delta.toFixed(3) +
        " dB · " + (n * 0.005).toFixed(2) + " s";
      return;
    }
    const value = (sum) => {
      const span = document.createElement("span");
      span.textContent = Math.sqrt(sum / n).toFixed(3);
      return span;
    };
    flutter.replaceChildren(value(before), " → ", value(after), " dB · ",
      (n * 0.005).toFixed(2) + " s");
  }
  function draw() {
    if (!buffers) return;
    const duration = buffers[0].duration;
    const a = anchor === null ? lo : Math.min(anchor, end);
    const b = anchor === null ? hi : Math.max(anchor, end);
    showFlutter(a, b);
    region.hidden = a === 0 && b === duration;
    region.style.left = 100 * a / duration + "%";
    region.style.width = 100 * (b - a) / duration + "%";
    reset.disabled = lo === 0 && hi === duration;
    status.textContent = region.hidden ? "Click to seek · Drag to loop" :
      "Loop " + format(a) + " – " + format(b) + " · " + (b - a).toFixed(2) + " s";
    marker();
  }
  function marker() {
    const t = position();
    head.style.left = 100 * t / buffers[0].duration + "%";
    clock.textContent = format(t);
  }
  function tick() {
    marker();
    frame = requestAnimationFrame(tick);
  }
  function transport(playing) {
    const label = playing ? "Pause" : "Play";
    play.setAttribute("aria-label", label);
    find(".play span").textContent = label;
    find(".play path").setAttribute("d", playing ? "M3 2h4v12H3zM9 2h4v12H9z" : "M3 2v12l11-6z");
  }
  let master, lastVolume = 100;
  volume.oninput = () => {
    const value = volume.valueAsNumber;
    if (value) lastVolume = value;
    mute.title = value ? "Mute" : "Unmute";
    mute.setAttribute("aria-label", mute.title);
    volume.title = value + "%";
    find(".waves").setAttribute("d", value ? "M11 5q3 3 0 6M13 3q4 5 0 10" : "M11 6l4 4m0-4-4 4");
    master?.gain.setTargetAtTime(value / 100, ctx.currentTime, .008);
  };
  mute.onclick = () => {
    volume.value = volume.valueAsNumber ? 0 : lastVolume;
    volume.oninput();
  };
  volume.oninput();
  function ready(enabled) {
    for (const b of root.querySelectorAll("button:not(.mute)")) b.disabled = !enabled;
    const solo = enabled && !!clip.original_only;
    root.classList.toggle("original-only", solo);
    find(".solo").hidden = !solo;
    if (solo) {
      for (const button of [...sources, ...views]) button.disabled = true;
    }
    head.hidden = !enabled;
    if (!enabled) {
      flutter.hidden = true;
      region.hidden = true;
      clock.textContent = format(0);
      find(".duration").textContent = find("small").textContent = "";
    }
  }
  ready(false);
  transport(false);
  function stop() {
    offset = position();
    for (const [s] of voices) s.stop();
    voices = [];
    cancelAnimationFrame(frame);
    transport(false);
    if (buffers) marker();
  }
  function gain(i) {
    if (clip.original_only) return 1;
    return mode === 2 ? (i ? -1 : 1) * clip.diff : Number(mode === i);
  }
  function choose(i) {
    mode = i;
    if (i !== 2) previous = i;
    sources.forEach((b, j) => {
      b.setAttribute("aria-pressed", String(i === j));
    });
    voices.forEach(([, v], j) =>
      v.gain.setTargetAtTime(gain(j), ctx.currentTime, .008)
    );
  }
  function run() {
    if (!buffers) return;
    ctx.resume();
    voices = buffers.map((buf, i) => {
      const s = ctx.createBufferSource(), v = ctx.createGain();
      s.buffer = buf;
      s.loop = true;
      s.loopStart = lo;
      s.loopEnd = hi;
      v.gain.value = gain(i);
      s.connect(v).connect(master);
      return [s, v];
    });
    start = ctx.currentTime + .03;
    for (const [s] of voices) s.start(start, offset);
    transport(true);
    tick();
  }
  function seek(a, b, t) {
    const playing = voices.length;
    stop();
    lo = a;
    hi = b;
    offset = t;
    draw();
    if (playing) run();
  }
  const time = (e) =>
    Math.min(
      1,
      Math.max(
        0,
        (e.clientX - canvas.getBoundingClientRect().left) /
          canvas.getBoundingClientRect().width,
      ),
    ) * buffers[0].duration;
  canvas.onpointerdown = (e) => {
    if (!buffers) return;
    e.stopPropagation();
    root.focus();
    canvas.setPointerCapture(e.pointerId);
    probe.hidden = readings.hidden = true;
    anchor = end = time(e);
  };
  canvas.onpointerleave = () => { probe.hidden = readings.hidden = true; };
  canvas.onpointermove = (e) => {
    if (buffers && anchor === null) inspect(time(e));
    if (anchor !== null) {
      end = time(e);
      draw();
    }
  };
  canvas.onpointerup = (e) => {
    if (anchor === null) return;
    const a = anchor, b = time(e), duration = buffers[0].duration;
    anchor = null;
    if (Math.abs(b - a) > .04) {
      seek(Math.min(a, b), Math.max(a, b), Math.min(a, b));
    } else if (b >= lo && b < hi) seek(lo, hi, b);
    else seek(0, duration, b >= duration ? 0 : b);
  };
  canvas.onpointercancel = () => {
    anchor = null;
    draw();
  };
  reset.onclick = () => {
    if (buffers) seek(0, buffers[0].duration, position());
  };
  const restart = find(".restart"), back = find(".back"), next = find(".next");
  restart.onclick = () => seek(lo, hi, lo);
  back.onclick = () => seek(lo, hi, Math.max(lo, position() - 1));
  next.onclick = () => seek(lo, hi, Math.min(Math.max(lo, hi - .01), position() + 1));
  play.onclick = () => voices.length ? stop() : run();
  original.onclick = () => choose(0);
  repaired.onclick = () => choose(1);
  diff.onclick = () => choose(mode === 2 ? previous : 2);
  root.onkeydown = (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.target === select) return;
    if ((e.target === fit || e.target === find("summary")) && e.key === " ") { e.stopPropagation(); return; }
    if (e.target === volume && !["o", "r", "d", " "].includes(e.key.toLowerCase())) return;
    const b = ({
      o: original, r: repaired, d: diff, " ": play,
      home: restart, arrowleft: back, arrowright: next,
    })[e.key.toLowerCase()];
    if (b) {
      e.preventDefault();
      e.stopPropagation();
      if (!e.repeat || b === back || b === next) b.click();
    }
  };
  async function load() {
    const id = ++generation;
    stop();
    anchor = null;
    buffers = null;
    offset = 0;
    ready(false);
    plot();
    clip = clips[select.selectedIndex];
    showSummary();
    status.textContent = "Loading…";
    try {
      if (!ctx) {
        ctx = new AudioContext();
        master = ctx.createGain();
        master.gain.value = volume.valueAsNumber / 100;
        master.connect(ctx.destination);
      }
      const audio = await Promise.all(clip.files.map(async (filename) => {
        const res = await fetch(
          api.apiURL(
            "/view?" + new URLSearchParams({ filename, type: "temp" }),
          ),
        );
        if (!res.ok) {
          throw Error("Playback file unavailable. Run the workflow again.");
        }
        return ctx.decodeAudioData(await res.arrayBuffer());
      }));
      if (id !== generation) return;
      buffers = audio;
      lo = 0;
      hi = audio[0].duration;
      ready(true);
      find(".duration").textContent = "/ " + format(hi);
      find("small").textContent = clip.original_only ? "" : "×" + Number(clip.diff.toFixed(2));
      plot();
      draw();
    } catch (e) {
      if (id === generation) status.textContent = e.message;
    }
  }
  select.onchange = load;
  choose(1);
  return {
    update(items) {
      clips = items;
      select.replaceChildren(
        ...items.map((_, i) => new Option("Clip " + (i + 1), i)),
      );
      select.hidden = items.length === 1;
      load();
    },
    remove() {
      observer.disconnect();
      generation++;
      stop();
      ctx?.close();
    },
  };
}

app.registerExtension({
  name: "bno84.DeFizzle.Monitor",
  beforeRegisterNodeDef(type, data) {
    if (data.name === "DeFizzle") {
      const { addWidget, onNodeCreated, configure, onSerialize } = type.prototype;
      const gain = "periodic_gain_correction";
      const label = "Periodic gain correction";
      // Keep the FLOAT socket and numeric prompt, but use a native boolean
      // widget in both renderers. Vue switches require a boolean value.
      type.prototype.addWidget = function (kind, name, value, ...args) {
        if (name !== gain) return addWidget.call(this, kind, name, value, ...args);
        const widget = addWidget.call(this, "toggle", name, Boolean(value), () => {});
        widget.serializeValue = () => widget.value ? (widget.mix ?? 1) : 0;
        return widget;
      };
      type.prototype.configure = function (info, ...args) {
        const values = info.widgets_values;
        // Older layouts start with gain and may omit mode or put Restore attacks last.
        if (Array.isArray(values) && typeof values[0] === "number") {
          const [mix, ...rest] = values;
          if (typeof rest[0] === "number") rest.unshift("noise_substitution");
          if (typeof rest[3] === "string") {
            const [restore = false] = rest.splice(6, 1);
            rest.splice(3, 0, restore);
          }
          rest.splice(4, 0, mix);
          info = { ...info, widgets_values: rest };
        }
        const result = configure.call(this, info, ...args);
        const widget = this.widgets.find(w => w.name === gain);
        const mix = Number(widget.value);
        widget.mix = mix || 1;
        widget.value = Boolean(mix);
        widget.label = mix > 0 && mix < 1 ? label + " (" + Math.round(mix * 100) + "%)" : label;
        return result;
      };
      type.prototype.onSerialize = function (info) {
        onSerialize?.call(this, info);
        const index = this.widgets.findIndex(w => w.name === gain);
        const mix = this.widgets[index].serializeValue();
        if (info.widgets_values) info.widgets_values[index] = mix;
        if (info.widgets_values_named) info.widgets_values_named[gain] = mix;
      };
      type.prototype.onNodeCreated = function (...args) {
        const result = onNodeCreated?.apply(this, args);
        const widgets = this.widgets ?? [];
        function moveBefore(name, target) {
          const from = widgets.findIndex(w => w.name === name);
          const to = widgets.findIndex(w => w.name === target);
          if (from < 0 || to < 0) return;
          const [widget] = widgets.splice(from, 1);
          widgets.splice(from < to ? to - 1 : to, 0, widget);
        }
        moveBefore("mode", "noise_substitution");
        moveBefore("restore_attacks", "backend");
        moveBefore(gain, "backend");
        const mode = widgets.find(w => w.name === "mode");
        if (mode) {
          mode.options.getOptionLabel = value =>
            value === "noise_substitution" ? "Noise substitution" : value === "unrepeat" ? "Unrepeat" : value;
        }
        const backend = widgets.find(w => w.name === "backend");
        if (backend) backend.options.getOptionLabel = value => value?.toUpperCase();
        const labels = {
          mode: "Repeat repair mode",
          restore_attacks: "Restore attacks",
          periodic_gain_correction: label,
          backend: "Backend",
          seed: "Seed",
          control_after_generate: "Control after generate",
          noise_substitution: "Repeat repair amount",
          noise_substitution_sensitivity: "Noise substitution sensitivity",
        };
        for (const widget of widgets) {
          if (labels[widget.name]) widget.label = labels[widget.name];
        }
        return result;
      };
      return;
    }
    if (data.name !== "DeFizzleMonitor") return;
    const p = type.prototype,
      created = p.onNodeCreated,
      executed = p.onExecuted,
      removed = p.onRemoved;
    p.onNodeCreated = function (...args) {
      const result = created?.apply(this, args);
      this.defizzleMonitor = monitor(this);
      return result;
    };
    p.onExecuted = function (out, ...args) {
      const result = executed?.call(this, out, ...args);
      if (out?.defizzle?.length) this.defizzleMonitor.update(out.defizzle);
      return result;
    };
    p.onRemoved = function (...args) {
      this.defizzleMonitor?.remove();
      return removed?.apply(this, args);
    };
  },
});
