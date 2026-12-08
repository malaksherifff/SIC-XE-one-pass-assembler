// Object Program view (R6): the finished object file. Left: every record split
// into its labelled fields, with what each correction patches and which
// half-bytes the mask relocates. Right: the exact text written to
// <name>_student_obj.txt, ready to copy.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";

const finalRecords = (s) => (s.data ? s.data.steps[s.data.steps.length - 1].records : []);

function field(caption, value, cls = "") {
  return `<div class="op-field ${cls}"><span class="op-cap">${caption}</span><span class="mono op-val">${value}</span></div>`;
}

function codeBytes(code, relocated) {
  const marked = new Set(relocated);
  return (code.match(/.{1,2}/g) || []).map((b, k) =>
    `<span class="op-byte">${[...b].map((d, j) =>
      `<span class="${marked.has(k * 2 + j) ? "reloc" : ""}">${d}</span>`).join("")}</span>`).join("");
}

function recordHtml(r, steps, sic) {
  let fields, notes = [];
  if (r.type === "H") {
    fields = field("Name", r.name.padEnd(6, " ").replace(/ /g, "·")) + field("Start", r.start) + field("Length", r.length);
    notes.push(`<span class="faint">program ${r.name}, ${parseInt(r.length, 16)} bytes</span>`);
  } else if (r.type === "E") {
    fields = field("Entry", r.entry);
    notes.push(`<span class="faint">execution starts at ${r.entry}</span>`);
  } else {
    fields = field("Start", r.start) + field("Length", r.length)
      + field("Mask", r.mask, r.mask !== "000" ? "reloc" : "")
      + field("Object code", codeBytes(r.code, r.relocated), "code");
    if (r.correction) {
      const step = r.patches !== null ? steps[r.patches] : null;
      const name = step?.events.find((e) => e.type === "forward")?.name;
      notes.push(`<button class="chip sm green" data-goto="${r.patches ?? ""}" ${name ? `data-ref="${name}"` : ""}
        title="Open the patched line in the Debugger">${icon("link", "sm")}correction · line ${step ? step.line : "?"}${name ? ` · ${name}` : ""}</button>`);
    }
    if (r.mask !== "000") notes.push(`<span class="chip sm cyan">${icon("anchor", "sm")}${sic ? `relocate ${r.relocated.length / 4} word${r.relocated.length > 4 ? "s" : ""}` : `relocate ${r.relocated.length} half-bytes`}</span>`);
  }
  return `<div class="op-rec ${r.type.toLowerCase()}${r.correction ? " correction" : ""}">
    <span class="op-type mono">${r.type}</span><div class="op-fields">${fields}</div>
    <div class="op-notes">${notes.join("")}</div>
    <button class="btn ghost icon-only sm" data-copy="${r.text}" title="Copy this record">${icon("copy", "sm")}</button></div>`;
}

registry.registerPanel({
  id: "objprog-records",
  title: "Records",
  icon: "rows",
  summary: (s) => {
    const t = finalRecords(s).filter((r) => r.type === "T");
    if (!t.length) return "";
    const c = t.filter((r) => r.correction).length;
    return `${t.length} T records · ${c} corrections · ${t.filter((r) => r.mask !== "000").length} relocated`;
  },

  mount(el, ctx) {
    el.classList.add("op");
    el.addEventListener("click", (e) => {
      const copy = e.target.closest("[data-copy]");
      if (copy) ctx.actions.copy(copy.dataset.copy, "Record copied");
    });
    let built = null;
    return {
      update(state) {
        if (!state.data) { el.innerHTML = ""; built = null; return; }
        if (built === state.data) return;
        built = state.data;
        const records = finalRecords(state);
        const p = state.data.program;
        const corrections = records.filter((r) => r.correction).length;
        el.innerHTML = `
          <div class="op-stats">
            <div><span class="op-cap">Program</span><b class="mono">${p.name || "—"}</b></div>
            <div><span class="op-cap">Start</span><b class="mono">${p.start}</b></div>
            <div><span class="op-cap">Length</span><b class="mono">${p.length}</b></div>
            <div><span class="op-cap">Entry</span><b class="mono">${p.entry}</b></div>
            <div><span class="op-cap">Records</span><b class="mono">${records.length}</b></div>
            <div><span class="op-cap">Corrections</span><b class="mono">${corrections}</b></div>
          </div>
          ${records.map((r) => recordHtml(r, state.data.steps,
            state.data.mode === "sic" || state.data.mode === "sictwopass")).join("")}`;
      },
    };
  },
});

registry.registerPanel({
  id: "objprog-text",
  title: "Object file",
  icon: "fileCode",
  summary: (s) => (s.data ? `${s.data.file.replace(/\.[^.]+$/, "")}_student_obj.txt` : ""),

  mount(el, ctx) {
    el.classList.add("op-text");
    el.addEventListener("click", (e) => {
      const act = e.target.closest("[data-act]")?.dataset.act;
      if (act === "copy-all") ctx.actions.copy(ctx.store.get().data.objectProgram.join("\n") + "\n", "Object program copied");
      if (act === "export") ctx.actions.export();
    });
    let built = null;
    return {
      update(state) {
        if (!state.data) { el.innerHTML = ""; built = null; return; }
        if (built === state.data) return;
        built = state.data;
        el.innerHTML = `
          <div class="op-bar">
            <button class="btn sm" data-act="copy-all">${icon("copy", "sm")}Copy all</button>
            <button class="btn sm" data-act="export" title="Write the object, trace and rearranged files">${icon("download", "sm")}Export files</button>
          </div>
          <pre class="op-pre mono">${state.data.objectProgram.map((line, i) =>
            `<span class="ln">${i + 1}</span>${line}`).join("\n")}</pre>`;
      },
    };
  },
});

registry.registerView({
  id: "object-program",
  title: "Object Program",
  icon: "fileCode",
  order: 3,
  panels: ["objprog-records", "objprog-text"],
  layout: {
    type: "split", dir: "row", sizes: [0.62, 0.38], children: [
      { type: "group", tabs: ["objprog-records"], active: "objprog-records" },
      { type: "group", tabs: ["objprog-text"], active: "objprog-text" },
    ],
  },
});
