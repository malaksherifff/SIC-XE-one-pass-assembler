// LITTAB: every literal with its length, address and placed status.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep } from "../core/store.js";
import { statusChip, pendingChips } from "./symtab.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

registry.registerPanel({
  id: "littab",
  title: "LITTAB",
  icon: "brackets",
  summary: (s) => {
    const st = currentStep(s);
    if (!st) return "";
    const waiting = st.literals.filter((x) => !x.placed).length;
    return `${st.literals.length} literal${st.literals.length === 1 ? "" : "s"}${waiting ? ` · ${waiting} waiting` : ""}`;
  },

  mount(el) {
    el.classList.add("table-list");
    return {
      update(state, prev) {
        const step = currentStep(state);
        if (!step) { el.innerHTML = ""; return; }
        if (prev && prev.data === state.data && prev.step === state.step) return;
        el.innerHTML = `<div class="list-head lit"><span>Literal</span><span>Length</span><span>Address</span><span>Status</span></div>` +
          (step.literals.map((l) => `<div class="item lit ${l.placed ? "placed" : "waiting"}" data-literal="${esc(l.text)}" data-pick="${esc(l.text)}" data-ref="${esc(l.text)}"
              title="Highlight everything that uses ${esc(l.text)}">
              <div class="item-main"><span class="mono name tok-literal">${icon("brackets", "sm")}${esc(l.text)}</span>
                <span class="mono len">${l.length} B</span>
                <span class="mono addr">${l.address ?? "<span class='faint'>—</span>"}</span>
                ${statusChip(l.placed ? "placed" : "waiting")}</div>
              ${pendingChips(l.pending, state.data.steps, l.text)}</div>`).join("")
          || `<div class="empty-note">No literals yet. A literal appears here when it is first used.</div>`);
      },
    };
  },
});
