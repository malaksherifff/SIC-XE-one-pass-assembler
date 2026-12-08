// Instruction anatomy: the current line's bytes split into labelled bit fields,
// with a one-line explanation of how the value was computed (from Python).
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep } from "../core/store.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const FLAG_MEANING = {
  x: (v) => (v ? "indexed" : "not indexed"),
  b: (v) => (v ? "base-relative" : "no base"),
  p: (v) => (v ? "PC-relative" : "not PC-relative"),
  e: (v) => (v ? "format 4" : "format 3"),
};

function addressingSummary(fields) {
  const bit = (name) => fields.find((f) => f.name === name)?.value;
  const n = bit("n"), i = bit("i");
  if (n === undefined || bit("x") === undefined) return "";
  const mode = n === "1" && i === "1" ? "simple" : n === "0" && i === "1" ? "immediate" : "indirect";
  return [`n i = ${n} ${i} → ${mode}`, ...["x", "b", "p", "e"].map((k) =>
    `${k} = ${bit(k)} → ${FLAG_MEANING[k](bit(k) === "1")}`)].join('<span class="sep">·</span>');
}

function bitStrip(anatomy, code, step) {
  const fields = anatomy.fields;
  const total = fields.reduce((sum, f) => sum + f.bits, 0);
  const bytes = code.match(/.{2}/g) || [];
  const waiting = step.events.find((e) => e.type === "forward")?.name;

  const byteRow = bytes.map((b, k) => `<div class="byte" style="grid-column:${k * 8 + 1} / span 8"
      title="Byte ${k + 1}">${b}</div>`).join("");

  let column = 1;
  const fieldRow = fields.map((f) => {
    const isAddress = f.role === "address" || f.role === "displacement";
    const state = isAddress && step.forward ? " pending"
      : isAddress && anatomy.relocatable ? " reloc" : "";
    const tag = state === " pending" ? `<span class="f-tag">${icon("clock", "sm")}waiting for ${esc(waiting)}</span>`
      : state === " reloc" ? `<span class="f-tag">${icon("anchor", "sm")}relocated</span>` : "";
    const html = `<div class="field role-${f.role}${state}${f.bits === 1 ? " one" : ""}"
        style="grid-column:${column} / span ${f.bits}">
        <div class="f-bits mono">${[...f.value].map((b) => `<span class="${b === "1" ? "on" : ""}">${b}</span>`).join("")}</div>
        <div class="f-name">${esc(f.name)}${f.bits > 1 ? ` <span class="mono faint">${f.hex}</span>` : ""}</div>
        ${tag}</div>`;
    column += f.bits;
    return html;
  }).join("");

  return `<div class="strip" style="grid-template-columns:repeat(${total}, minmax(15px, 1fr))">
      ${byteRow}${fieldRow}</div>`;
}

function byteCards(code) {
  return `<div class="byte-cards">${(code.match(/.{2}/g) || []).map((b) => {
    const value = parseInt(b, 16);
    const char = value >= 32 && value < 127 ? String.fromCharCode(value) : "·";
    return `<div class="byte-card"><span class="mono big">${b}</span><span class="mono faint">${(value >>> 0).toString(2).padStart(8, "0")}</span>
      <span class="faint">‘${esc(char)}’</span></div>`;
  }).join("")}</div>`;
}

const KIND_LABEL = {
  format1: "Format 1", format2: "Format 2", format3: "Format 3", format4: "Format 4",
  format5: "Format 5", format6: "Format 6", sic: "SIC", word: "WORD", byte: "BYTE", directive: "Directive", error: "Error", pass1: "Pass 1",
};

registry.registerPanel({
  id: "anatomy",
  title: "Instruction anatomy",
  icon: "binary",
  summary: (s) => {
    const st = currentStep(s);
    return st ? `${st.pass ? `pass ${st.pass} · ` : ""}line ${st.line}` : "";
  },

  mount(el) {
    el.classList.add("anatomy");
    return {
      update(state, prev) {
        const step = currentStep(state);
        if (!step) { el.innerHTML = ""; return; }
        if (prev && prev.data === state.data && prev.step === state.step) return;
        const a = step.anatomy;
        const st = step.statement;
        const size = step.code.length / 2;
        const waiting = step.events.find((e) => e.type === "forward")?.name;

        const status = step.error ? `<span class="chip red">${icon("alert", "sm")}Error</span>`
          : step.forward ? `<button class="chip amber dashed" data-pick="${esc(waiting)}" title="Highlight ${esc(waiting)} everywhere">${icon("clock", "sm")}Waiting for ${esc(waiting)}</button>`
          : a.relocatable ? `<span class="chip cyan">${icon("anchor", "sm")}Needs relocation</span>` : "";

        let body;
        if (a.kind === "byte") body = byteCards(step.code);
        else if (a.fields.length) body = bitStrip(a, step.code, step);
        else if (a.kind === "pass1") body = `<div class="no-code">${icon("layers", "lg")}
                     <span>Pass 1 only counts addresses: no object code yet</span></div>`;
        else body = `<div class="no-code">${icon(a.kind === "error" ? "alert" : "layers", "lg")}
                     <span>${a.kind === "error" ? "No object code: the line has an error" : "No object code for this line"}</span></div>`;

        const addressing = a.format === 3 || a.format === 4 ? addressingSummary(a.fields) : "";

        el.innerHTML = `
          <div class="a-head">
            <div class="a-stmt mono">${st.label ? `<span class="faint">${esc(st.label)}</span> ` : ""}<b>${esc(st.mnemonic)}</b> ${esc(st.operand)}</div>
            <div class="a-meta">
              <span class="chip">${KIND_LABEL[a.kind] || "—"}</span>
              ${size ? `<span class="chip">${size} byte${size > 1 ? "s" : ""}</span>` : ""}
              <span class="chip mono">LOCCTR ${step.address}</span>${status}
            </div>
          </div>
          ${step.code ? `<div class="a-code mono">${(step.code.match(/.{2}/g) || []).join(" ")}</div>` : ""}
          ${body}
          ${addressing ? `<div class="a-flags mono">${addressing}</div>` : ""}
          <div class="a-explain ${step.error ? "error" : step.forward ? "pending" : ""}">
            ${icon(step.error ? "alert" : step.forward ? "clock" : "info", "sm")}<span>${esc(a.explanation)}</span></div>`;
      },
    };
  },
});
