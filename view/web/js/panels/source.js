// Source panel: the rearranged source as a code view, one row per step,
// with LOCCTR and object code aligned. Lines after the current one are not
// assembled yet, so their address and code are left empty.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { pendingAddresses, patchesUpTo } from "../core/store.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/** Statement parts as highlighted HTML. Only literals get a colour (violet); the rest is neutral. */
function statementHtml(st) {
  const mnemonic = st.mnemonic.replace(/^([+&])/, '<span class="tok-dim">$1</span>');
  let operand = esc(st.operand);
  if (st.operand.startsWith("=")) operand = `<span class="tok-literal">${operand}</span>`;
  else operand = operand.replace(/^([#@])/, '<span class="tok-dim">$1</span>')
                        .replace(/(,X)$/i, '<span class="tok-dim">$1</span>');
  return `<span class="tok-label">${esc(st.label)}</span>` +
         `<span class="tok-op">${mnemonic}</span><span class="tok-arg">${operand}</span>`;
}

/** Names a row relates to: its label and the symbol or literal in its operand. */
function refs(st) {
  const operand = st.operand.startsWith("=") ? st.operand
    : st.operand.replace(/^[#@]/, "").replace(/,X$/i, "");
  return [st.label, /^[A-Za-z]\w*$/.test(operand) || operand.startsWith("=") ? operand : ""]
    .filter(Boolean).join("|");
}

function codeHtml(code) {
  return (code.match(/.{1,2}/g) || []).map((b) => `<span>${b}</span>`).join("");
}

registry.registerPanel({
  id: "source",
  title: "Source",
  icon: "code",
  summary: (s) => (s.data ? `${s.data.steps.length} lines · rearranged` : ""),

  mount(el, ctx) {
    el.classList.add("code-view");
    let rows = [];
    let built = null;

    const build = (data) => {
      el.innerHTML = `<div class="code-head"><span></span><span>#</span><span>LOCCTR</span>
        <span>Statement</span><span>Object code</span></div>` +
        data.steps.map((st) => `<div class="code-row" data-step="${st.index}" data-goto="${st.index}"
          data-ref="${esc(refs(st.statement))}" title="Go to line ${st.line}">
          <span class="gutter"></span><span class="ln">${st.line}</span><span class="loc mono"></span>
          <span class="stmt mono">${statementHtml(st.statement)}</span><span class="obj mono"></span></div>`).join("");
      rows = [...el.querySelectorAll(".code-row")];
      built = data;
    };

    return {
      update(state, prev) {
        if (!state.data) { el.innerHTML = ""; built = null; return; }
        if (built !== state.data) build(state.data);
        if (prev && prev.data === state.data && prev.step === state.step) return;

        const pending = pendingAddresses(state);
        const patches = patchesUpTo(state);
        state.data.steps.forEach((st, i) => {
          const row = rows[i];
          const future = i > state.step;
          const patch = patches.get(i);
          const isPending = !future && st.forward && pending.has(st.address) && !patch;
          row.className = "code-row" + (future ? " future" : "") + (i === state.step ? " current" : "")
            + (isPending ? " pending" : "") + (patch ? " patched" : "") + (st.error && !future ? " error" : "");
          row.querySelector(".loc").textContent = future ? "" : st.address;
          const gutter = row.querySelector(".gutter");
          const obj = row.querySelector(".obj");
          if (future) { gutter.innerHTML = ""; obj.innerHTML = ""; return; }
          if (st.error) {
            gutter.innerHTML = icon("alert", "sm");
            gutter.title = st.error;
            obj.innerHTML = `<span class="faint">no code</span>`;
          } else if (patch) {
            gutter.innerHTML = icon("check", "sm");
            gutter.title = `Patched by correction record ${patch.text}`;
            obj.innerHTML = codeHtml(patch.code);
          } else if (isPending) {
            const waiting = st.events.find((e) => e.type === "forward")?.name;
            gutter.innerHTML = icon("clock", "sm");
            gutter.title = `Dummy zeros: waiting for ${waiting}`;
            obj.innerHTML = codeHtml(st.code);
          } else {
            gutter.innerHTML = "";
            gutter.title = "";
            obj.innerHTML = st.code ? codeHtml(st.code) : "";
            obj.classList.toggle("reloc", !!st.anatomy.relocatable);
          }
        });
        rows[state.step]?.scrollIntoView({ block: "nearest" });
      },
    };
  },
});
