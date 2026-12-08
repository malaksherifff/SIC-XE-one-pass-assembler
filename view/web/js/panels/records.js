// Object records written so far, as segmented blocks: type, start, length,
// mask, object code. The open T record has a dashed outline; correction
// records say which line they patch. Hovering a mask bit highlights the
// half-byte of the code it relocates.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep } from "../core/store.js";

function codeDigits(code, relocated) {
  const marked = new Set(relocated);
  let html = "";
  for (let i = 0; i < code.length; i += 2) {
    html += `<span class="byte">${[i, i + 1].filter((d) => d < code.length).map((d) =>
      `<span class="d${marked.has(d) ? " reloc" : ""}" data-d="${d}">${code[d]}</span>`).join("")}</span>`;
  }
  return html;
}

function maskBits(mask) {
  const value = parseInt(mask, 16);
  let html = "";
  for (let b = 0; b < 12; b++) {
    const bit = 11 - b;
    html += `<i class="${value >> bit & 1 ? "on" : ""}" data-bit="${bit}"></i>`;
  }
  return html;
}

function recordHtml(r, steps, atEnd, sic) {
  if (r.type === "H") {
    const length = r.length === "000000" && !atEnd
      ? `<span class="seg mono">${r.length}<small>set at END</small></span>` : `<span class="seg mono">${r.length}</span>`;
    return `<div class="rec h"><span class="seg type">H</span><span class="seg mono name">${r.name.padEnd(6, " ")}</span>
      <span class="seg mono">${r.start}</span>${length}</div>`;
  }
  if (r.type === "E") {
    return `<div class="rec e${r.new ? " new" : ""}"><span class="seg type">E</span><span class="seg mono">${r.entry}</span>
      <span class="tags"><span class="chip sm">entry point</span></span></div>`;
  }
  const tags = [];
  if (r.open) tags.push(`<span class="chip sm amber dashed">${icon("clock", "sm")}open</span>`);
  if (r.correction) {
    const line = r.patches !== null ? steps[r.patches].line : "?";
    tags.push(`<button class="chip sm green" data-goto="${r.patches ?? ""}" title="Go to line ${line}, the line this record patches">
      ${icon("link", "sm")}correction · line ${line}</button>`);
  }
  if (r.mask !== "000") tags.push(`<span class="chip sm cyan">${icon("anchor", "sm")}relocate</span>`);
  if (r.new) tags.push(`<span class="chip sm">new</span>`);
  const name = r.correction && r.patches !== null
    ? steps[r.patches].events.find((e) => e.type === "forward")?.name ?? "" : "";
  return `<div class="rec t${r.open ? " open" : ""}${r.correction ? " correction" : ""}${r.new ? " new" : ""}"
    ${name ? `data-ref="${name.replace(/"/g, "&quot;")}"` : ""}>
    <span class="seg type">T</span><span class="seg mono">${r.start}</span><span class="seg mono">${r.length}</span>
    <span class="seg mask${r.mask !== "000" ? " nonzero" : ""}" title="Mask ${r.mask}: ${sic ? "one bit per 3-byte word, from the left" : "one bit per half-byte, counted from the end"}">
      <span class="mono">${r.mask}</span><span class="bits">${maskBits(r.mask)}</span></span>
    <span class="seg code mono">${codeDigits(r.code, r.relocated)}</span>
    <span class="tags">${tags.join("")}</span></div>`;
}

registry.registerPanel({
  id: "records",
  title: "Object records",
  icon: "rows",
  summary: (s) => {
    const st = currentStep(s);
    if (!st) return "";
    const t = st.records.filter((r) => r.type === "T");
    const corrections = t.filter((r) => r.correction).length;
    return `${t.length} T record${t.length === 1 ? "" : "s"}${corrections ? ` · ${corrections} corrections` : ""}`
      + (t.some((r) => r.open) ? " · 1 open" : "");
  },

  mount(el) {
    el.classList.add("records");
    // hovering a mask bit highlights the half-byte it relocates
    el.addEventListener("mouseover", (e) => {
      const bit = e.target.closest(".bits i");
      el.querySelectorAll(".d.hl").forEach((d) => d.classList.remove("hl"));
      const rec = e.target.closest(".rec");
      if (!rec) return;
      if (bit) {
        const digits = [...rec.querySelectorAll(".code .d")];
        if (el.dataset.sic) {                       // SIC: the bit marks a whole word, from the left
          const word = 11 - +bit.dataset.bit;
          digits.slice(word * 6, word * 6 + 6).forEach((d) => d.classList.add("hl"));
        } else digits[digits.length - 1 - +bit.dataset.bit]?.classList.add("hl");
      } else if (e.target.closest(".mask")) {
        rec.querySelectorAll(".code .d.reloc").forEach((d) => d.classList.add("hl"));
      }
    });
    el.addEventListener("mouseleave", () => el.querySelectorAll(".d.hl").forEach((d) => d.classList.remove("hl")));

    return {
      update(state, prev) {
        const step = currentStep(state);
        if (!step) { el.innerHTML = ""; return; }
        if (prev && prev.data === state.data && prev.step === state.step) return;
        const atEnd = step.statement.mnemonic === "END";
        const sic = state.data.mode === "sic" || state.data.mode === "sictwopass";
        if (sic) el.dataset.sic = "1"; else delete el.dataset.sic;
        el.innerHTML = `<div class="rec-head"><span>Type</span><span>Start</span><span>Len</span><span>Mask</span><span>Object code</span></div>`
          + (step.pass === 1 ? `<div class="empty-note">Pass 1 writes no records: it only fills SYMTAB and LITTAB.
              The H, T and E records are written in pass 2.</div>`
            : step.records.map((r) => recordHtml(r, state.data.steps, atEnd, sic)).join(""));
        el.querySelector(".rec.open, .rec.new:last-of-type")?.scrollIntoView({ block: "nearest" });
      },
    };
  },
});
