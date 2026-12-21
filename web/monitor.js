import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

function monitor(node) {
  // Keep ComfyUI's global button and input resets out of the player.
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
      input { accent-color:#60dfd1; width:clamp(54px,15cqw,110px); cursor:pointer; margin:0 }
      .sources { display:grid; grid-template-columns:1fr 1fr 1.25fr; gap:6px }
      .sources button { color:var(--ink); gap:8px }
      [aria-pressed=true] { background:var(--ink); border-color:var(--ink); color:#10191f !important }
      kbd { font:600 10px system-ui; border:1px solid; border-radius:4px; padding:1px 4px; opacity:.75 }
      .plot { position:relative; flex:1; min-height:190px; overflow:hidden; border-radius:4px; background:#1b252e }
      canvas { display:block; position:absolute; width:100%; height:100%; touch-action:none; cursor:crosshair }
      .flutter { position:absolute; top:50%; right:5px; pointer-events:none; font-size:11px;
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
      <div class="plot">
        <canvas></canvas><div class="region" hidden></div><div class="head" hidden></div>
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
    getMinHeight: () => 330,
  });
  widget.serialize = false;
  node.setSize([Math.max(node.size[0], 520), Math.max(node.size[1], 430)]);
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
  // Only redraw the traces on resize or clip changes.
  function plot() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    canvas.width = w * 2;
    canvas.height = h * 2;
    g.scale(2, 2);
    if (!buffers) return;
    const scale = w / buffers[0].duration;
    g.font = "11px system-ui";
    const rows = [
      ["40 ms repetition", 0, 3, 1],
      ["Periodic gain fluctuation", 1, 4, 0.6],
      ["Level flutter · 6–13 Hz", 2, 5, 7],
      ...(clip.trace[10] ? [["Spectral flutter · decays", 8, 9, 2]] : []),
      ["Repeat evidence", 6, null, 1],
      ["Noise mix", 7, null, 1],
    ];
    const step = h / rows.length;
    rows.forEach(([label, a, b, max], i) => {
      const y = i * step;
      g.fillStyle = i % 2 ? "#202e38" : "#1b252e";
      g.fillRect(0, y, w, step);
      g.fillStyle = "#e1e9ed";
      g.fillText(label, 6, y + 13);
      for (const k of [a, b]) {
        if (k === null) continue;
        g.strokeStyle = b === null ? "#e1be67" : k === a ? "#efa4a2" : "#60dfd1";
        g.beginPath();
        let connected = false;
        clip.trace[k].forEach((v, j) => {
          if (a === 8 && !clip.trace[10][j]) {
            connected = false;
            return;
          }
          const x = j * clip.hop * scale;
          const level = y + step - 3 - (step - 19) * Math.min(1, v / max);
          if (!connected) g.moveTo(x, level);
          else g.lineTo(x, level);
          if (a === 8 && !clip.trace[10][j + 1]) {
            g.lineTo(x + Math.max(1, clip.hop * scale), level);
          }
          connected = true;
        });
        g.stroke();
      }
    });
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
      after += counts[j] * clip.trace[9][j] ** 2;
    }
    if (!n) {
      flutter.textContent = "No decays detected";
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
    anchor = end = time(e);
  };
  canvas.onpointermove = (e) => {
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
      find("small").textContent = "×" + Number(clip.diff.toFixed(2));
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
      const configure = type.prototype.configure;
      type.prototype.configure = function (info, ...args) {
        // Older graphs stored the backend immediately after the seed.
        const values = info?.widgets_values;
        if (Array.isArray(values) && values.length === 4 && ["cpu", "gpu"].includes(values[3])) {
          info = { ...info, widgets_values: [...values.slice(0, 3), "fixed", values[3]] };
        }
        return configure.call(this, info, ...args);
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
