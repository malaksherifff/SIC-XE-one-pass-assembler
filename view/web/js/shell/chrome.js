// The fixed parts of the shell: top bar, view rail, errors drawer, playback bar.
// Each is mounted once and updates itself from the store.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep } from "../core/store.js";
import { MODES, modeOf } from "../core/modes.js";
import { THEME_GROUPS } from "../core/themes.js";

const esc = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------------------------------------------------------------- top bar

export function mountTopbar(el, ctx) {
  el.innerHTML = `
    <div class="brand" data-act="home" title="Start screen" role="button"><span class="mark">${icon("binary", "sm")}</span><span data-brand>SIC/XE Assembler</span></div>
    <span class="divider-v"></span>
    <div class="file-chip">${icon("fileCode", "sm")}<span data-file class="mono">no file</span></div>
    <div class="meta" data-meta></div>
    <div class="mode-picker" role="group" aria-label="Assembler configuration">
      <div class="mode-group" role="group" aria-labelledby="machine-label">
        <span class="mode-label" id="machine-label">Machine</span>
        <button data-machine="sicxe" aria-label="Use SIC/XE machine">SIC/XE</button>
        <button data-machine="sic" aria-label="Use plain SIC machine">SIC</button>
      </div>
      <div class="mode-group" role="group" aria-labelledby="passes-label">
        <span class="mode-label" id="passes-label">Passes</span>
        <button data-passes="one" aria-label="Assemble in one pass">One-pass</button>
        <button data-passes="two" aria-label="Assemble in two passes">Two-pass</button>
      </div>
    </div>
    <span class="mode-note" data-mode-note></span>
    <span class="spacer"></span>
    <button class="btn" data-act="open" title="Open a source file (Ctrl+O)">${icon("folder", "sm")}<span class="lbl">Open</span></button>
    <button class="btn" data-act="reassemble" title="Assemble the file again">${icon("refresh", "sm")}<span class="lbl">Re-assemble</span></button>
    <button class="btn" data-act="export" title="Write the three deliverable files">${icon("download", "sm")}<span class="lbl">Export</span></button>
    <span data-errors></span>
    <span class="divider-v"></span>
    <button class="btn" data-act="palette" title="Command palette">${icon("command", "sm")}<span class="kbd">Ctrl K</span></button>`;
  let activeMode = "sicxe";
  el.addEventListener("click", (e) => {
    const action = e.target.closest("[data-act]")?.dataset.act;
    if (action) ctx.actions[action]?.();
    const option = e.target.closest("[data-machine], [data-passes]");
    if (option) {
      const current = MODES[activeMode];
      const machine = option.dataset.machine || current.machine;
      const passes = option.dataset.passes || current.passes;
      const match = Object.entries(MODES).find(([, candidate]) =>
        candidate.machine === machine && candidate.passes === passes);
      if (match) ctx.actions.setMode(match[0]);
    }
  });
  const file = el.querySelector("[data-file]");
  const meta = el.querySelector("[data-meta]");
  const errors = el.querySelector("[data-errors]");
  const brand = el.querySelector("[data-brand]");
  const modeNote = el.querySelector("[data-mode-note]");
  return {
    update(state) {
      const data = state.data;
      file.textContent = data ? data.file : "no file";
      meta.innerHTML = data ? `<span>start <b>${data.program.start}</b></span>
        <span>length <b>${data.program.length}</b></span><span>entry <b>${data.program.entry}</b></span>` : "";
      const count = data ? data.errors.length : 0;
      errors.innerHTML = !data ? "" : count
        ? `<button class="chip red" data-act="errors">${icon("alert", "sm")}${count} error${count > 1 ? "s" : ""}</button>`
        : `<span class="chip green">${icon("checkCircle", "sm")}No errors</span>`;
      const mode = modeOf(state);
      const m = MODES[mode];
      activeMode = mode;
      el.querySelectorAll("[data-machine]").forEach((b) => {
        const active = b.dataset.machine === m.machine;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      el.querySelectorAll("[data-passes]").forEach((b) => {
        const active = b.dataset.passes === m.passes;
        b.classList.toggle("active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      brand.textContent = m.brand;
      document.title = `${m.brand}${data ? ` · ${data.file}` : ""}`;
      document.body.dataset.mode = mode;
      modeNote.innerHTML = m.note ? `<b>${m.note}</b>` : "";
      modeNote.title = m.tip;
    },
  };
}

// ---------------------------------------------------------------- rail

export function mountRail(el, ctx) {
  const views = registry.views();
  el.innerHTML = views.map((v) =>
    `<button class="rail-btn" data-view="${v.id}" data-tip="${v.title}" aria-label="${v.title}">${icon(v.icon, "lg")}</button>`).join("")
    + `<span class="spacer"></span>
       <button class="rail-btn" data-act="resetLayout" data-tip="Reset layout" aria-label="Reset layout">${icon("reset")}</button>
       <button class="rail-btn" data-theme-toggle data-tip="Appearance" aria-label="Choose appearance theme"
         aria-haspopup="dialog" aria-expanded="false" aria-controls="theme-menu">${icon("palette")}</button>
       <div class="theme-menu" id="theme-menu" role="dialog" aria-label="Appearance themes" hidden>
         <div class="theme-menu-title">Appearance</div>
         ${THEME_GROUPS.map((group) => `<section class="theme-menu-group">
           <h3>${group.label}</h3>
           ${group.themes.map((theme) => `<button class="theme-option" data-theme-id="${theme.id}"
             style="--swatch-bg:${theme.swatchBg};--swatch-accent:${theme.swatchAccent}"
             aria-label="${theme.name} theme" aria-pressed="false">
             <span class="theme-swatch" aria-hidden="true"></span><span>${theme.name}</span>
             <span class="theme-selected" aria-hidden="true"></span>
           </button>`).join("")}
         </section>`).join("")}
       </div>`;
  const themeMenu = el.querySelector("#theme-menu");
  const themeToggle = el.querySelector("[data-theme-toggle]");
  const closeThemeMenu = (restoreFocus = false) => {
    themeMenu.hidden = true;
    themeToggle.setAttribute("aria-expanded", "false");
    themeToggle.classList.remove("active");
    if (restoreFocus) themeToggle.focus();
  };
  el.addEventListener("click", (e) => {
    const themeOption = e.target.closest("[data-theme-id]");
    if (themeOption) {
      ctx.actions.setTheme(themeOption.dataset.themeId);
      closeThemeMenu(true);
      return;
    }
    if (e.target.closest("[data-theme-toggle]")) {
      const open = themeMenu.hidden;
      themeMenu.hidden = !open;
      themeToggle.setAttribute("aria-expanded", String(open));
      themeToggle.classList.toggle("active", open);
      if (open) {
        const selected = [...themeMenu.querySelectorAll("[data-theme-id]")]
          .find((button) => button.dataset.themeId === ctx.store.get().theme);
        (selected || themeMenu.querySelector("[data-theme-id]")).focus();
      }
      return;
    }
    if (!e.target.closest(".theme-menu") && !themeMenu.hidden) closeThemeMenu();
    const button = e.target.closest("button");
    if (!button) return;
    if (button.dataset.view) ctx.actions.setView(button.dataset.view);
    if (button.dataset.act) ctx.actions[button.dataset.act]();
  });
  document.addEventListener("pointerdown", (e) => {
    if (!el.contains(e.target)) closeThemeMenu();
  });
  el.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !themeMenu.hidden) {
      e.preventDefault();
      closeThemeMenu(true);
    }
  });
  return {
    update(state) {
      el.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("active", b.dataset.view === state.view));
      themeMenu.querySelectorAll("[data-theme-id]").forEach((button) => {
        const selected = button.dataset.themeId === state.theme;
        button.classList.toggle("active", selected);
        button.setAttribute("aria-pressed", String(selected));
        button.querySelector(".theme-selected").textContent = selected ? "Selected" : "";
      });
    },
  };
}

// ---------------------------------------------------------------- errors drawer

export function mountDrawer(el, ctx) {
  el.innerHTML = `<div class="drawer-box"><div class="drawer-head" role="button" tabindex="0"></div>
    <div class="drawer-body"></div></div>`;
  const head = el.querySelector(".drawer-head");
  const body = el.querySelector(".drawer-body");
  const toggle = () => el.classList.toggle("open");
  head.addEventListener("click", toggle);
  head.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
  // clicking an error jumps to its line and opens its explanation (one open at a time)
  body.addEventListener("click", (e) => {
    const row = e.target.closest(".err");
    if (!row) return;
    const wasOpen = row.classList.contains("open");
    body.querySelectorAll(".err.open").forEach((r) => r.classList.remove("open"));
    if (!wasOpen) row.classList.add("open");
    if (row.dataset.step !== "") {
      const debuggerView = registry.views()[0].id;
      if (ctx.store.get().view !== debuggerView) ctx.actions.setView(debuggerView);
      ctx.actions.gotoByHand(+row.dataset.step);
    }
  });
  return {
    toggle,
    update(state, prev) {
      if (prev && state.data === prev.data) return;
      const errors = state.data ? state.data.errors : [];
      head.innerHTML = errors.length
        ? `<span style="color:var(--red)">${icon("alert", "sm")}</span><b>Errors</b>
           <span class="chip sm red">${errors.length}</span><span class="faint">Click an error to see why and how to fix it</span>
           <span class="spacer"></span>${icon("chevronUp", "sm")}`
        : `<span style="color:var(--green)">${icon("checkCircle", "sm")}</span><b>Errors</b>
           <span class="faint">None — every line assembled</span><span class="spacer"></span>${icon("chevronUp", "sm")}`;
      body.innerHTML = errors.map((e) => {
        const help = e.help || { rule: "R8", title: "Error", why: e.message, fix: "" };
        return `<div class="err" data-step="${e.step ?? ""}">
          <div class="err-row">${icon("alert", "sm")}<span class="mono faint" title="${e.sourceLine && e.sourceLine !== e.line ? `line ${e.sourceLine} in the original file` : ""}">line ${e.line ?? "–"}</span>
            <span class="chip sm">${esc(help.title)}</span><span class="err-msg">${esc(e.message)}</span>
            <span class="spacer"></span>${icon("chevronDown", "sm chev")}</div>
          <div class="err-help">
            <div><span class="err-k">Rule</span><span class="mono">${esc(help.rule)}</span></div>
            <div><span class="err-k">Why</span><span>${esc(help.why)}</span></div>
            <div><span class="err-k">Fix</span><span>${esc(help.fix)}</span></div>
          </div></div>`;
      }).join("") || `<div class="err-row faint">No errors.</div>`;
    },
  };
}

// ---------------------------------------------------------------- playback bar

const MARKER = {
  error:   { label: "Error", svg: '<path d="M2 2l6 6M8 2l-6 6" stroke="var(--red)" stroke-width="1.8" stroke-linecap="round"/>' },
  pool:    { label: "Literal pool", svg: '<rect x="1.5" y="1.5" width="7" height="7" rx="1" fill="var(--violet)"/>' },
  resolve: { label: "Correction", svg: '<path d="M5 0.8 9.2 5 5 9.2 0.8 5Z" fill="var(--green)"/>' },
  forward: { label: "Forward reference", svg: '<circle cx="5" cy="5" r="3.3" fill="none" stroke="var(--amber)" stroke-width="1.6"/>' },
};
const PRIORITY = ["error", "pool", "resolve", "forward"];
const shape = (type) => `<svg width="10" height="10" viewBox="0 0 10 10">${MARKER[type].svg}</svg>`;

export function mountPlayback(el, ctx) {
  el.innerHTML = `
    <div class="transport">
      <button class="btn ghost icon-only" data-act="first" title="First line (Home)">${icon("skipBack", "sm")}</button>
      <button class="btn ghost icon-only" data-act="back" title="Step back (←)">${icon("stepBack", "sm")}</button>
      <button class="play" data-act="play" title="Play / pause (Space)">${icon("play", "sm")}</button>
      <button class="btn ghost icon-only" data-act="forward" title="Step forward (→)">${icon("stepForward", "sm")}</button>
      <button class="btn ghost icon-only" data-act="last" title="Last line (End)">${icon("skipForward", "sm")}</button>
    </div>
    <div class="speed" role="group" aria-label="Speed">
      <button data-speed="0.5">0.5×</button><button data-speed="1" class="active">1×</button><button data-speed="2">2×</button>
    </div>
    <div class="readout" data-readout></div>
    <div class="scrubber" data-scrubber aria-label="Timeline"></div>
    <div class="legend">${PRIORITY.slice().reverse().map((t) => `<span>${shape(t)}${MARKER[t].label}</span>`).join("")}</div>`;
  const readout = el.querySelector("[data-readout]");
  const scrubber = el.querySelector("[data-scrubber]");
  const playButton = el.querySelector('[data-act="play"]');
  let built = null;

  el.addEventListener("click", (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "play") ctx.actions.play();
    else if (act) ctx.actions[act]();          // first, back, forward, last
    const speed = e.target.closest("[data-speed]");
    if (speed) ctx.actions.setSpeed(+speed.dataset.speed);
  });

  // click or drag on the timeline to go to that line
  const stepAt = (clientX) => {
    const box = scrubber.getBoundingClientRect();
    const n = built ? built.steps.length : 1;
    const ratio = Math.min(1, Math.max(0, (clientX - box.left) / box.width));
    return Math.round(ratio * (n - 1));
  };
  scrubber.addEventListener("pointerdown", (e) => {
    if (!built) return;
    scrubber.setPointerCapture(e.pointerId);
    ctx.actions.gotoByHand(stepAt(e.clientX));
    const move = (m) => ctx.actions.gotoByHand(stepAt(m.clientX));
    const up = () => { scrubber.removeEventListener("pointermove", move); scrubber.removeEventListener("pointerup", up); };
    scrubber.addEventListener("pointermove", move);
    scrubber.addEventListener("pointerup", up);
  });

  const build = (data) => {
    const n = data.steps.length;
    const pos = (i) => (n > 1 ? (i / (n - 1)) * 100 : 0);
    let html = `<div class="track"></div><div class="fill"></div>`;
    data.steps.forEach((step, i) => {
      html += `<div class="tick" style="left:${pos(i)}%"></div>`;
      const type = PRIORITY.find((t) => step.events.some((e) => e.type === t));
      if (type) html += `<div class="marker" style="left:${pos(i)}%" title="Line ${step.line}: ${MARKER[type].label}">${shape(type)}</div>`;
    });
    if (data.pass2Start) {                     // two-pass: where pass 2 starts again from the top
      html += `<div class="pass-split" style="left:${(pos(data.pass2Start - 1) + pos(data.pass2Start)) / 2}%"
        title="Pass 2 starts here"></div>`;
    }
    html += `<div class="thumb"></div>`;
    scrubber.innerHTML = html;
    built = data;
  };

  return {
    update(state) {
      playButton.innerHTML = icon(state.playing ? "pause" : "play", "sm");
      playButton.title = state.playing ? "Pause (Space)" : "Play (Space)";
      el.querySelectorAll("[data-speed]").forEach((b) => b.classList.toggle("active", +b.dataset.speed === state.speed));
      if (!state.data) { scrubber.innerHTML = ""; readout.textContent = ""; return; }
      if (built !== state.data) build(state.data);
      const n = state.data.steps.length;
      const p = n > 1 ? (state.step / (n - 1)) * 100 : 0;
      scrubber.querySelector(".thumb").style.left = `${p}%`;
      scrubber.querySelector(".fill").style.width = `${p}%`;
      const step = currentStep(state);
      const base = state.data.pass2Start || 0;
      const lines = n - base;                   // two-pass: each pass walks the same lines
      const pass = step.pass ? `<span class="pass-chip pass-${step.pass}">Pass ${step.pass}</span> ` : "";
      readout.innerHTML = `${pass}Line <b>${step.line}</b> of ${lines} <span class="faint">·</span> <span class="mono">${step.address}</span>`;
    },
  };
}
