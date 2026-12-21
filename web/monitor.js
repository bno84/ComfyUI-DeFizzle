import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

function monitor(node) {
  const root = document.createElement("div");
  root.style.cssText =
    "background:#141a20;color:#d4dfeb;padding:8px;font:12px system-ui;border-radius:6px";
  root.tabIndex = 0;
  root.innerHTML = `<div><select aria-label="Batch"></select>
    <button>Play</button> <button>Original</button> <button>Repaired</button>
    <button>Difference</button> <button>Reset loop</button></div>
    <canvas width="1000" height="500" style="width:100%;height:250px;touch-action:none;cursor:crosshair"></canvas>
    <div>Run the workflow to load audio.</div>`;
  const [play, original, repaired, diff, reset] = root.querySelectorAll(
    "button",
  );
  const select = root.querySelector("select"),
    canvas = root.querySelector("canvas");
  const status = root.lastElementChild, g = canvas.getContext("2d");
  const widget = node.addDOMWidget("timeline", "defizzle", root, {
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
  function draw() {
    g.clearRect(0, 0, 1000, 500);
    if (!buffers) return;
    const t = position(), duration = buffers[0].duration;
    const scale = 1000 / duration;
    g.fillStyle = "#23343d";
    g.fillRect(
      (anchor === null ? lo : Math.min(anchor, end)) * scale,
      0,
      (anchor === null ? hi - lo : Math.abs(end - anchor)) * scale,
      500,
    );
    g.font = "21px system-ui";
    const rows = [
      ["40 ms repetition", 0, 3, 1],
      ["Periodic gain fluctuation", 1, 4, 0.6],
      ["Flutter · 6–13 Hz", 2, 5, 7],
      ["Repeat evidence", 6, null, 1],
      ["Noise mix", 7, null, 1],
    ];
    rows.forEach(([label, a, b, max], i) => {
      const y = i * 100;
      g.fillStyle = "#e1e9ed";
      g.fillText(label, 8, y + 22);
      for (const k of [a, b]) {
        if (k === null) continue;
        g.strokeStyle = k >= 6 ? "#e1be67" : k === a ? "#efa4a2" : "#60dfd1";
        g.lineWidth = 2;
        g.beginPath();
        clip.trace[k].forEach((v, j) =>
          g.lineTo(j * clip.hop * scale, y + 96 - 68 * Math.min(1, v / max))
        );
        g.stroke();
      }
    });
    g.fillStyle = "#ffffff";
    g.fillRect(t * scale, 0, 3, 500);
    status.textContent = t.toFixed(2) + " s · Loop " + lo.toFixed(2) + "–" +
      hi.toFixed(2) + " s · Drag to loop, click to seek";
  }
  function tick() {
    draw();
    frame = requestAnimationFrame(tick);
  }
  function stop() {
    offset = position();
    for (const [s] of voices) s.stop();
    voices = [];
    cancelAnimationFrame(frame);
    play.textContent = "Play";
  }
  function gain(i) {
    return mode === 2 ? (i ? -1 : 1) * clip.diff : Number(mode === i);
  }
  function choose(i) {
    mode = i;
    if (i !== 2) previous = i;
    [original, repaired, diff].forEach((b, j) => {
      b.style.color = j === 0 ? "#efa4a2" : j === 1 ? "#60dfd1" : "#fff";
      b.style.background = j === i ? "#475867" : "#242d35";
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
      s.connect(v).connect(ctx.destination);
      return [s, v];
    });
    start = ctx.currentTime + .03;
    for (const [s] of voices) s.start(start, offset);
    play.textContent = "Pause";
    tick();
  }
  function seek(a, b, t) {
    const playing = voices.length;
    stop();
    lo = a;
    hi = b;
    offset = t;
    if (playing) run();
    else draw();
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
  play.onclick = () => voices.length ? stop() : run();
  original.onclick = () => choose(0);
  repaired.onclick = () => choose(1);
  diff.onclick = () => choose(mode === 2 ? previous : 2);
  root.onkeydown = (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.target === select) return;
    const b =
      ({ o: original, r: repaired, d: diff, " ": play })[e.key.toLowerCase()];
    if (b) {
      e.preventDefault();
      e.stopPropagation();
      if (!e.repeat) b.click();
    }
  };
  async function load() {
    const id = ++generation;
    stop();
    anchor = null;
    buffers = null;
    offset = 0;
    draw();
    clip = clips[select.selectedIndex];
    status.textContent = "Loading…";
    try {
      ctx ??= new AudioContext();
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
      generation++;
      stop();
      ctx?.close();
    },
  };
}

app.registerExtension({
  name: "bno84.DeFizzle.Monitor",
  beforeRegisterNodeDef(type, data) {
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
