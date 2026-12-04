// SYMTAB: every symbol with its address and status. Pending references
// (instructions written with dummy zeros) appear as chips under the name.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep, resolvedNames } from "../core/store.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

export function statusChip(kind) {
  return {
    pending: `<span class="chip sm amber dashed">${icon("clock", "sm")}pending</span>`,
    resolved: `<span class="chip sm green">${icon("check", "sm")}resolved</span>`,
    defined: `<span class="chip sm">defined</span>`,
    waiting: `<span class="chip sm amber dashed">${icon("clock", "sm")}waiting</span>`,
    placed: `<span class="chip sm green">${icon("check", "sm")}placed</span>`,
  }[kind];
}

/** Chips for the addresses still waiting for `name`; clicking one goes to that line. */
export function pendingChips(addresses, steps, name) {
  if (!addresses.length) return "";
  const stepAt = (a) => steps.find((s) => s.address === a && s.forward)?.index ?? "";
  return `<div class="refs">${icon("cornerDownRight", "sm")}<span class="faint">waiting at</span>
    ${addresses.map((a) => `<button class="chip sm amber dashed mono" data-goto="${stepAt(a)}" data-ref="${esc(name)}"
        title="Go to the line at ${a}">${a}</button>`).join("")}</div>`;
}

registry.registerPanel({
  id: "symtab",
  title: "SYMTAB",
  icon: "table",
  summary: (s) => {
    const st = currentStep(s);
    if (!st) return "";
    const pending = st.symbols.filter((x) => !x.defined).length;
    return `${st.symbols.length} symbols${pending ? ` · ${pending} pending` : ""}`;
  },

  mount(el) {
    el.classList.add("table-list");
    return {
      update(state, prev) {
        const step = currentStep(state);
        if (!step) { el.innerHTML = ""; return; }
        if (prev && prev.data === state.data && prev.step === state.step) return;
        const resolved = resolvedNames(state);
        el.innerHTML = `<div class="list-head"><span>Name</span><span>Address</span><span>Status</span></div>` +
          (step.symbols.map((s) => {
            const status = !s.defined ? "pending" : resolved.has(s.name) ? "resolved" : "defined";
            return `<div class="item ${status}" data-symbol="${esc(s.name)}" data-pick="${esc(s.name)}" data-ref="${esc(s.name)}"
              title="Highlight everything that uses ${esc(s.name)}">
              <div class="item-main"><span class="mono name">${esc(s.name)}</span>
                <span class="mono addr">${s.address ?? "<span class='faint'>—</span>"}</span>${statusChip(status)}</div>
              ${pendingChips(s.pending, state.data.steps, s.name)}</div>`;
          }).join("") || `<div class="empty-note">No symbols yet.</div>`);
        el.querySelector(".item.pending")?.scrollIntoView({ block: "nearest" });
      },
    };
  },
});
