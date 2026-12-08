// Boots the UI: one store, the shell, and a LayoutHost per view.
import "./plugins.js";                                   // registers every view, panel and command
import { registry } from "./core/registry.js";
import { createStore } from "./core/store.js";
import { LayoutHost, updatePanels } from "./core/layout.js";
import { bridge } from "./core/bridge.js";
import { MODES, modeOf } from "./core/modes.js";
import { THEMES, THEME_IDS } from "./core/themes.js";
import { mountTopbar, mountRail, mountDrawer, mountPlayback } from "./shell/chrome.js";
import { mountPalette } from "./shell/palette.js";
import { mountStart } from "./shell/start.js";

const params = new URLSearchParams(location.search);
const savedTheme = (() => {
  try {
    const saved = localStorage.getItem("sicxe.theme");
    return THEME_IDS.has(saved) ? saved : "dark";
  } catch {
    return "dark";
  }
})();

const store = createStore({
  data: null,
  step: 0,
  selection: null,
  view: registry.views()[0].id,
  theme: savedTheme,
  playing: false,
  speed: 1,
  home: false,                                           // start screen shown over a loaded file
  mode: "sicxe",                                         // SIC/XE or SIC, each available in one or two passes
});

const hosts = new Map();                                 // viewId -> LayoutHost
const workspace = document.querySelector(".workspace");
const ctx = { store, actions: {} };
let drawer;
let palette;

function showView(id) {
  const view = registry.view(id);
  if (!hosts.has(id)) {
    const container = document.createElement("div");
    container.className = "node";
    container.style.flex = "1";
    hosts.set(id, { container, host: null });
  }
  const entry = hosts.get(id);
  workspace.replaceChildren(entry.container);
  if (!entry.host) entry.host = new LayoutHost(entry.container, view, ctx);
}

const activeHost = () => hosts.get(store.get().view)?.host;

function load(data) {
  if (!data) return;
  const last = data.steps.length - 1;
  const wanted = params.has("step") ? +params.get("step") : 0;      // start at the first line
  store.set({ data, step: Math.max(0, Math.min(wanted, last)), selection: null, home: false, playing: false });
}

// ---- small notice at the bottom of the screen ----
const toastEl = Object.assign(document.createElement("div"), { className: "toast", role: "status" });
document.body.append(toastEl);
let toastTimer;
function toast(text) {
  toastEl.textContent = text;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 3500);
}
const NEEDS_APP = "Open, Re-assemble and Export need Python: start the app with  py main.py --gui";

// ---- playback: one timer moves the step forward until the last line ----
let timer = null;
function stopTimer() { clearInterval(timer); timer = null; }
function startTimer() {
  stopTimer();
  timer = setInterval(() => {
    const { step, data } = store.get();
    if (!data || step >= data.steps.length - 1) { store.set({ playing: false }); return; }
    store.set({ step: step + 1 });
  }, 900 / store.get().speed);
}

const lastIndex = () => (store.get().data ? store.get().data.steps.length - 1 : 0);

Object.assign(ctx.actions, {
  async open() {
    if (!(await bridge.isDesktop())) return toast(NEEDS_APP);
    load(await bridge.open());
  },
  async openSample(name) { load(await bridge.openSample(name)); },
  async openText(name, text) {
    if (!(await bridge.isDesktop())) return toast(NEEDS_APP);
    load(await bridge.openText(name, text));
  },
  home() { store.set({ home: true, playing: false }); },
  /** Applies a machine/pass-count combination and assembles the open file again. */
  async setMode(mode) {
    if (modeOf(store.get()) === mode) return;
    if (!(await bridge.isDesktop())) return toast(`Switching to ${MODES[mode].button} needs Python: start the app with  py main.py`);
    const data = await bridge.setMode(mode);
    store.set({ mode });
    if (data) { load(data); toast(MODES[mode].toast); }
    else toast(`${MODES[mode].heading}: the next file you open is assembled this way`);
  },
  closeHome() { if (store.get().data) store.set({ home: false }); },
  async reassemble() {
    if (!(await bridge.isDesktop())) return toast(NEEDS_APP);
    const step = store.get().step;
    const data = await bridge.reassemble();
    if (data) { store.set({ data, step: Math.min(step, data.steps.length - 1) }); toast("Assembled again"); }
  },
  async export() {
    if (!(await bridge.isDesktop())) return toast(NEEDS_APP);
    const paths = await bridge.exportFiles();
    if (paths) toast(`Wrote ${paths.map((p) => p.split(/[\\/]/).pop()).join(", ")} to the output folder`);
  },
  first() { ctx.actions.gotoByHand(0); },
  back() { ctx.actions.gotoByHand(store.get().step - 1); },
  forward() { ctx.actions.gotoByHand(store.get().step + 1); },
  last() { ctx.actions.gotoByHand(lastIndex()); },
  play() {
    const { playing, step, data } = store.get();
    if (!data) return;
    if (!playing && step >= lastIndex()) store.set({ step: 0 });   // replay from the start
    store.set({ playing: !playing });
  },
  setSpeed(speed) { store.set({ speed }); },
  toast,
  /** Copies text to the clipboard (with a fallback for the desktop window). */
  async copy(text, what = "Copied") {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const area = Object.assign(document.createElement("textarea"), { value: text });
      document.body.append(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    toast(what);
  },
  setView(id) { store.set({ view: id }); },
  resetLayout() { activeHost()?.reset(); },
  openPanel(id) { activeHost()?.open(id); },
  closedPanels() { return activeHost()?.closedPanels() || []; },
  setTheme(theme) {
    if (THEME_IDS.has(theme)) store.set({ theme });
  },
  theme() {
    const current = THEMES.findIndex((theme) => theme.id === store.get().theme);
    ctx.actions.setTheme(THEMES[(current + 1) % THEMES.length].id);
  },
  palette() { palette.open(); },
  errors() { drawer.toggle(); },
  goto(index) {
    const data = store.get().data;
    if (data && index >= 0 && index < data.steps.length) store.set({ step: index });
  },
  /** Stepping by hand stops playback. */
  gotoByHand(index) { store.set({ playing: false }); ctx.actions.goto(index); },
  select(selection) { store.set({ selection }); },
});

const chrome = [
  mountTopbar(document.querySelector(".topbar"), ctx),
  mountRail(document.querySelector(".rail"), ctx),
  (drawer = mountDrawer(document.querySelector(".drawer"), ctx)),
  mountPlayback(document.querySelector(".playback"), ctx),
  mountStart(document.querySelector(".start"), ctx),
];
palette = mountPalette(ctx);

store.subscribe((state, prev) => {
  if (state.theme !== prev.theme) {
    document.documentElement.dataset.theme = state.theme;
    try { localStorage.setItem("sicxe.theme", state.theme); } catch { /* ignore */ }
  }
  if (state.view !== prev.view) showView(state.view);
  if (state.playing !== prev.playing || state.speed !== prev.speed) state.playing ? startTimer() : stopTimer();
  chrome.forEach((part) => part.update(state, prev));
  updatePanels(state, prev);
  activeHost()?.refreshSummaries(state);
  showSelection(state.selection);
});

// ---- clicking anything highlights everything related ----
// Elements name what they relate to with data-ref="A|B"; the selected name
// marks every element that lists it. data-goto="N" jumps to step N.
function showSelection(selection) {
  document.querySelectorAll(".related").forEach((e) => e.classList.remove("related"));
  if (!selection) return;
  document.querySelectorAll("[data-ref]").forEach((e) => {
    if (e.dataset.ref.split("|").includes(selection)) e.classList.add("related");
  });
}

workspace.addEventListener("click", (e) => {
  const jump = e.target.closest("[data-goto]");
  if (jump && jump.dataset.goto !== "") {
    const debuggerView = registry.views()[0].id;          // lines are shown in the first view
    if (store.get().view !== debuggerView) ctx.actions.setView(debuggerView);
    ctx.actions.gotoByHand(+jump.dataset.goto);
  }
  const pick = e.target.closest("[data-pick]");
  if (pick) {
    const name = pick.dataset.pick;
    store.set({ selection: store.get().selection === name ? null : name });
  } else if (!jump) {
    store.set({ selection: null });
  }
});

window.addEventListener("keydown", (e) => {
  const key = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && key === "k") { e.preventDefault(); palette.open(); return; }
  if ((e.ctrlKey || e.metaKey) && key === "o") { e.preventDefault(); ctx.actions.open(); return; }
  if (e.target.closest?.("input, textarea, .palette-backdrop.open") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (store.get().home || !store.get().data) { if (e.key === "Escape") ctx.actions.closeHome(); return; }
  const keys = {
    ArrowRight: ctx.actions.forward, ArrowDown: ctx.actions.forward,
    ArrowLeft: ctx.actions.back, ArrowUp: ctx.actions.back,
    Home: ctx.actions.first, End: ctx.actions.last,
    " ": () => ctx.actions.play(), Escape: () => store.set({ selection: null }),
  };
  if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
});

document.documentElement.dataset.theme = store.get().theme;
showView(store.get().view);
chrome.forEach((part) => part.update(store.get(), store.get()));
store.set({ mode: await bridge.mode() });
load(await bridge.initial());
