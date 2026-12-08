// Start screen: shown before a file is opened, and again from the logo.
// Drop a source file anywhere on the window, open one, or pick a sample.
import { icon } from "../core/icons.js";
import { bridge } from "../core/bridge.js";
import { MODES, modeOf } from "../core/modes.js";

const ABOUT = {
  "TESTFW.txt": "The test program from the assignment: all six formats, forward references, a literal pool and correction records.",
  "TEST_REARRANGE.txt": "Variables that move and ones that must stay, plus every kind of error with its explanation.",
  "TEST_CUSTOM.txt": "A longer program in the style of the textbook COPY example, with format 5 and 6 instructions.",
};
const ORDER = Object.keys(ABOUT);

export function mountStart(el, ctx) {
  el.innerHTML = `
    <div class="start-inner">
      <div class="start-hero">
        <span class="start-mark">${icon("binary")}</span>
        <h1 data-title>One-pass SIC/XE assembler</h1>
        <p data-lead>Watch every line being assembled: dummy zeros written, forward references patched,
          literals pooled and object records cut, one step at a time.</p>
      </div>
      <button class="start-drop" data-start="open">
        ${icon("download", "lg")}
        <b>Drop a source file here</b>
        <span class="faint">or click to open one (Ctrl O) · .txt or .asm</span>
      </button>
      <div class="start-head"><span>Samples</span><span class="faint start-hint" data-hint></span><span class="spacer"></span><span data-continue></span></div>
      <div class="start-samples" data-samples></div>
      <div class="start-keys faint">
        <span><span class="kbd">←</span><span class="kbd">→</span> step</span>
        <span><span class="kbd">Space</span> play</span>
        <span><span class="kbd">Ctrl K</span> commands</span>
        <span>click any name to see where it is used</span>
      </div>
    </div>`;

  const samplesEl = el.querySelector("[data-samples]");
  const continueEl = el.querySelector("[data-continue]");
  const titleEl = el.querySelector("[data-title]");
  const hintEl = el.querySelector("[data-hint]");
  const leadEl = el.querySelector("[data-lead]");
  const lead = leadEl.textContent;
  bridge.samples().then((list) => {
    list.sort((a, b) => (ORDER.indexOf(a.name) + 1 || 99) - (ORDER.indexOf(b.name) + 1 || 99));
    samplesEl.innerHTML = list.map((s, i) => `
      <button class="start-sample" data-start="sample" data-name="${s.name}" style="animation-delay:${80 + i * 60}ms">
        <span class="start-sample-head">${icon("fileCode", "sm")}<b class="mono">${s.name}</b>
          <span class="spacer"></span><span class="faint mono">${s.lines} lines</span></span>
        <span class="faint">${ABOUT[s.name] || "Sample program."}</span>
        <span class="start-go">Open ${icon("chevronRight", "sm")}</span>
      </button>`).join("");
  });

  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-start]");
    if (!b) return;
    if (b.dataset.start === "open") ctx.actions.open();
    if (b.dataset.start === "sample") ctx.actions.openSample(b.dataset.name);
    if (b.dataset.start === "continue") ctx.actions.closeHome();
  });

  // a file dropped anywhere on the window is assembled
  let depth = 0;
  const hasFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  window.addEventListener("dragenter", (e) => { if (hasFile(e)) { depth++; document.body.classList.add("dragging"); } });
  window.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; document.body.classList.remove("dragging"); } });
  window.addEventListener("dragover", (e) => { if (hasFile(e)) e.preventDefault(); });
  window.addEventListener("drop", async (e) => {
    if (!hasFile(e)) return;
    e.preventDefault();
    depth = 0;
    document.body.classList.remove("dragging");
    const file = e.dataTransfer.files[0];
    if (file) ctx.actions.openText(file.name, await file.text());
  });

  return {
    update(state, prev) {
      const shown = state.home || !state.data;
      el.classList.toggle("open", shown);
      const mode = modeOf(state);
      const sic = mode === "sic";
      titleEl.innerHTML = sic ? 'One-pass <span class="start-mode">SIC</span> assembler'
        : mode === "twopass" ? '<span class="start-mode">Two-pass</span> SIC/XE assembler' : MODES.sicxe.heading;
      leadEl.textContent = mode === "twopass"
        ? "Pass 1 fills SYMTAB and LITTAB; pass 2 writes every line with the full tables: no dummy zeros, no corrections. Switch back to SIC/XE to compare."
        : lead;
      hintEl.textContent = sic ? "these are SIC/XE programs: in SIC mode they show which lines plain SIC cannot assemble" : "";
      if (!prev || state.data !== prev.data) {
        continueEl.innerHTML = state.data
          ? `<button class="btn sm" data-start="continue">Back to ${state.data.file} ${icon("chevronRight", "sm")}</button>` : "";
      }
    },
  };
}
