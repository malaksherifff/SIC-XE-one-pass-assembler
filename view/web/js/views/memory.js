// Memory view: a loader for the finished object program. The T records are
// written into memory one at a time, in file order, so you can watch a
// correction record overwrite the dummy zeros, and the mask relocate the
// addresses when the program is loaded somewhere else than its START address.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";

const hex = (n, width) => n.toString(16).toUpperCase().padStart(width, "0");
const ROW = 16;

/** The T records with their code relocated by `delta` (only the half-bytes the mask marks). */
function relocate(records, delta) {
  return records.map((r) => {
    if (!delta || !r.relocated.length) return { ...r, loaded: r.code };
    const digits = [...r.code];
    // each run of marked half-bytes is one address field (SIC/XE: one per record,
    // SIC: one per relocated word); add delta to each
    const runs = [];
    r.relocated.forEach((d) => {
      const last = runs.at(-1);
      if (last && last.to === d) last.to = d + 1; else runs.push({ from: d, to: d + 1 });
    });
    for (const { from, to } of runs) {
      const width = to - from;
      const value = (parseInt(r.code.slice(from, to), 16) + delta) % 16 ** width;
      digits.splice(from, width, ...hex((value + 16 ** width) % 16 ** width, width));
    }
    return { ...r, loaded: digits.join("") };
  });
}

/** Memory after the first `count` records: address -> { byte, record, writes, relocated }. */
function loadUpTo(records, count, delta) {
  const memory = new Map();
  records.slice(0, count).forEach((r, k) => {
    const start = parseInt(r.start, 16) + delta;
    const marked = new Set(r.relocated);
    for (let i = 0; i < r.loaded.length / 2; i++) {
      const old = memory.get(start + i);
      memory.set(start + i, {
        byte: r.loaded.slice(i * 2, i * 2 + 2), record: k,
        writes: (old?.writes || 0) + 1, relocated: marked.has(i * 2) || marked.has(i * 2 + 1),
      });
    }
  });
  return memory;
}

/** The step (source line) whose address range holds `address` (assembled addresses). */
function stepAt(steps, address) {
  let found = null;
  for (const s of steps) {
    if (!s.address || s.pass === 1) continue;       // two-pass: memory holds what pass 2 wrote
    const a = parseInt(s.address, 16);
    if (a > address) break;
    if (s.code || /^(RESW|RESB)$/.test(s.statement.mnemonic)) found = s;
  }
  return found;
}

const printable = (b) => {
  const c = parseInt(b, 16);
  return c >= 32 && c < 127 ? String.fromCharCode(c).replace(/[&<>"]/g, (x) => `&#${x.charCodeAt(0)};`) : "·";
};

registry.registerPanel({
  id: "memory",
  title: "Loader",
  icon: "layers",
  summary: (s) => (s.data ? `${s.data.program.name} · ${parseInt(s.data.program.length, 16)} bytes` : ""),

  mount(el, ctx) {
    el.classList.add("mem");
    let data = null, records = [], count = 0, delta = 0, timer = null, lastWritten = -1;

    const stop = () => { clearInterval(timer); timer = null; };
    const setCount = (n) => { count = Math.max(0, Math.min(n, records.length)); render(); };
    const play = () => {
      if (timer) { stop(); render(); return; }
      if (count >= records.length) count = 0;
      timer = setInterval(() => {
        if (count >= records.length) { stop(); render(); return; }
        setCount(count + 1);
      }, 420);
      render();
    };

    el.addEventListener("click", (e) => {
      const act = e.target.closest("[data-mem]")?.dataset.mem;
      if (!act) return;
      e.stopPropagation();
      if (act === "play") play();
      if (act === "step") { stop(); setCount(count + 1); }
      if (act === "reset") { stop(); setCount(0); }
      if (act === "all") { stop(); setCount(records.length); }
      if (act === "upto") { stop(); setCount(+e.target.closest("[data-k]").dataset.k + 1); }
    });
    el.addEventListener("change", (e) => {
      if (!e.target.matches("[data-load]")) return;
      const value = parseInt(e.target.value, 16);
      const start = parseInt(data.program.start, 16);
      delta = Number.isFinite(value) ? value - start : 0;
      records = relocate(data.steps[data.steps.length - 1].records.filter((r) => r.type === "T"), delta);
      render();
    });

    function render() {
      if (!data) { el.innerHTML = ""; return; }
      const memory = loadUpTo(records, count, delta);
      const start = parseInt(data.program.start, 16) + delta;
      const current = records[count - 1];
      const overwritten = [...memory.values()].filter((m) => m.writes > 1).length;
      const relocatedBytes = [...memory.values()].filter((m) => m.relocated).length;

      // rows that hold at least one byte; a run of empty rows becomes one "reserved" line
      const rows = [...new Set([...memory.keys()].map((a) => Math.floor(a / ROW)))].sort((a, b) => a - b);
      let html = "", prevRow = null;
      for (const row of rows) {
        if (prevRow !== null && row > prevRow + 1) {
          const bytes = (row - prevRow - 1) * ROW;
          html += `<div class="mem-gap faint">${icon("dot", "sm")}${hex((prevRow + 1) * ROW, 6)}–${hex(row * ROW - 1, 6)}
            · ${bytes} bytes not written (RESW / RESB)</div>`;
        }
        prevRow = row;
        let cells = "", text = "";
        for (let c = 0; c < ROW; c++) {
          const addr = row * ROW + c;
          const m = memory.get(addr);
          if (!m) { cells += `<span class="mb empty">··</span>`; text += " "; continue; }
          const step = stepAt(data.steps, addr - delta);
          const cls = [m.record === count - 1 && lastWritten !== count ? "new" : "", m.writes > 1 ? "fixed" : "",
            m.relocated && delta ? "rel" : ""].join(" ");
          cells += `<span class="mb ${cls}" data-goto="${step ? step.index : ""}"
            title="${hex(addr, 6)} · record ${m.record + 1}${m.writes > 1 ? ` · overwritten ${m.writes - 1}×` : ""}${step ? ` · line ${step.line}` : ""}">${m.byte}</span>`;
          text += printable(m.byte);
        }
        html += `<div class="mem-row"><span class="mem-addr mono">${hex(row * ROW, 6)}</span>
          <span class="mem-bytes mono">${cells}</span><span class="mem-ascii mono faint">${text}</span></div>`;
      }
      lastWritten = count;

      el.innerHTML = `
        <div class="mem-bar">
          <button class="btn sm" data-mem="play">${icon(timer ? "pause" : "play", "sm")}${timer ? "Pause" : count >= records.length ? "Load again" : "Load"}</button>
          <button class="btn sm" data-mem="step" ${count >= records.length ? "disabled" : ""}>${icon("stepForward", "sm")}Next record</button>
          <button class="btn sm" data-mem="all">${icon("skipForward", "sm")}All</button>
          <button class="btn sm ghost" data-mem="reset">${icon("reset", "sm")}Clear</button>
          <span class="divider-v"></span>
          <label class="mem-load faint">Load at <input class="mono" data-load value="${hex(start, 6)}" maxlength="6" spellcheck="false"></label>
          <span class="spacer"></span>
          <span class="mem-stats faint">record <b>${count}</b> of ${records.length} · <b>${memory.size}</b> bytes
            · <b class="${overwritten ? "g" : ""}">${overwritten}</b> overwritten${delta ? ` · <b class="c">${relocatedBytes}</b> relocated` : ""}</span>
        </div>
        <div class="mem-body">
          <div class="mem-dump">
            <div class="mem-row mem-head"><span class="mem-addr"></span><span class="mem-bytes mono">${
              [...Array(ROW).keys()].map((c) => `<span class="mb">${hex(c, 1)}</span>`).join("")}</span><span class="mem-ascii"></span></div>
            ${html || `<div class="mem-empty faint">Memory is empty. Press <b>Load</b> to write the T records one by one.</div>`}
          </div>
          <div class="mem-records">
            ${records.map((r, k) => `<button class="mem-rec ${k < count ? "done" : ""} ${k === count - 1 ? "current" : ""} ${r.correction ? "correction" : ""}" data-mem="upto" data-k="${k}">
              <span class="mono">T ${hex(parseInt(r.start, 16) + delta, 6)}</span>
              <span class="mono faint">${r.loaded.length / 2} B</span>
              ${r.correction ? `<span class="chip sm green">correction</span>` : ""}
              ${r.relocated.length ? `<span class="chip sm cyan">M ${r.mask}</span>` : ""}
            </button>`).join("")}
          </div>
        </div>
        <div class="mem-foot faint">
          <span><i class="sw new"></i>just written</span><span><i class="sw fixed"></i>overwritten by a correction</span>
          <span><i class="sw rel"></i>relocated by the mask</span><span>${current ? `last: <span class="mono">${current.text}</span>` : ""}</span>
        </div>`;
      el.querySelector(".mem-rec.current")?.scrollIntoView({ block: "nearest" });
    }

    return {
      update(state) {
        if (state.data === data) return;
        stop();
        data = state.data;
        delta = 0;
        count = 0;
        lastWritten = -1;
        records = data ? relocate(data.steps[data.steps.length - 1].records.filter((r) => r.type === "T"), 0) : [];
        render();
      },
    };
  },
});

registry.registerView({
  id: "memory",
  title: "Loader / Memory",
  icon: "layers",
  order: 3.5,
  panels: ["memory"],
  layout: { type: "group", tabs: ["memory"], active: "memory" },
});
