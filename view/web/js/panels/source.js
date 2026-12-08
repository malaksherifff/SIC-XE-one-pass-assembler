// Source panel: the rearranged source as a code view, one row per step,
// with LOCCTR and object code aligned. Lines after the current one are not
// assembled yet, so their address and code are left empty.
//
// Two extras live in a narrow lane on the right of the rows:
//  - the patch moment: when the current line defines a label or places a
//    literal pool, a curved connector runs to every line its correction
//    records patch, and their dummy zeros flip into the real bytes;
//  - address arrows: hovering an assembled instruction draws a dashed arrow
//    to the line at its target address, with the calculation.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";
import { currentStep, pendingAddresses, patchesUpTo } from "../core/store.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hex = (n, width) => n.toString(16).toUpperCase().padStart(width, "0");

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

/** Object code as byte spans. With `dummy`, bytes that differ from it flip in one after another. */
function codeHtml(code, dummy = null) {
  const old = dummy ? dummy.match(/.{1,2}/g) || [] : [];
  return (code.match(/.{1,2}/g) || []).map((b, k) => (dummy && old[k] !== b
    ? `<span class="flip" style="animation-delay:${120 + k * 70}ms">${b}</span>` : `<span>${b}</span>`)).join("");
}

/**
 * Where an assembled instruction points, worked out from its bit fields:
 * format 3 PC-relative (p = 1): PC + signed disp; format 4 and 6: the address field.
 * Immediate constants (#5) and lines without an address field have no target.
 */
function targetOf(step, code) {
  const a = step.anatomy;
  const constant = /^#[^A-Za-z]/.test(step.statement.operand);          // #5: a value, not an address
  if (!a.fields.length || !code || constant) return null;
  const pc = parseInt(step.address, 16) + code.length / 2;
  if (a.format === 3 && a.fields.find((f) => f.name === "p")?.value === "1") {
    const raw = parseInt(code.slice(-3), 16);
    const signed = raw >= 0x800 ? raw - 0x1000 : raw;                   // 12-bit two's complement
    return { target: pc + signed,
      text: `PC ${hex(pc, 4)} ${signed < 0 ? "−" : "+"} ${hex(Math.abs(signed), 3)} = ${hex(pc + signed, 4)}` };
  }
  if (a.format === 4) {
    const target = parseInt(code.slice(-5), 16);
    return { target, text: `address ${hex(target, 5)} (format 4, direct)` };
  }
  if (a.format === 6) {
    const target = parseInt(code.slice(-4), 16);
    return { target, text: `address ${hex(target, 4)} (format 6, direct)` };
  }
  return null;
}

registry.registerPanel({
  id: "source",
  title: "Source",
  icon: "code",
  summary: (s) => {
    if (!s.data) return "";
    const lines = s.data.steps.length - (s.data.pass2Start || 0);
    const pass = currentStep(s)?.pass;
    return `${lines} lines · rearranged${pass ? ` · pass ${pass}` : ""}`;
  },

  mount(el, ctx) {
    el.classList.add("code-view");
    let rows = [];
    let built = null;
    let lane = null;                                  // the SVG overlay for connectors
    let label = null;                                 // calculation chip for the hover arrow
    let patchLinks = [];                              // [{ from, to }] row indexes for the patch moment
    let animateNext = false;
    let shownCode = [];                               // the code each row shows (patched or not)
    let base = 0;                                     // two-pass: rows are the pass 2 steps from here

    const mid = (i) => rows[i].offsetTop + rows[i].offsetHeight / 2;

    /** Curve from row a to row b in the lane on the right; bulges further for longer jumps. */
    const curve = (a, b) => {
      const w = el.clientWidth;
      const x = w - 24, reach = Math.min(20, 8 + Math.abs(b - a) * 1.2);
      const y1 = mid(a), y2 = mid(b);
      return `M${x} ${y1} C${x + reach} ${y1}, ${x + reach} ${y2}, ${x} ${y2}`;
    };

    const drawPatchLinks = () => {
      if (!lane) return;
      lane.setAttribute("height", el.scrollHeight);
      lane.querySelector(".patch-links").innerHTML = patchLinks.map(({ from, to }, k) =>
        `<path class="patch-link${animateNext ? " draw" : ""}" style="animation-delay:${k * 90}ms" d="${curve(from, to)}"/>
         <circle class="patch-dot" cx="${el.clientWidth - 24}" cy="${mid(to)}" r="3"/>`).join("");
      animateNext = false;
    };

    const clearArrow = () => {
      if (!lane) return;
      lane.querySelector(".addr-link").innerHTML = "";
      label.hidden = true;
      rows.forEach((r) => r.classList.remove("target"));
    };

    // hovering an assembled instruction: dashed arrow to the line at its target address
    el.addEventListener("mouseover", (e) => {
      const row = e.target.closest(".code-row");
      const data = ctx.store.get().data;
      if (!row || !data || row.classList.contains("future") || row.classList.contains("pending")
          || ctx.store.get().step < base) return clearArrow();     // pass 1 has no code to follow
      const i = +row.dataset.step;
      const found = targetOf(data.steps[i], shownCode[i]);
      if (!found) return clearArrow();
      // the line whose bytes cover the target: from its address up to the next line's address
      // (so RESW/RESB lines, which have no code, are found too)
      const to = data.steps.findIndex((s, k) => k >= base && (() => {
        const start = parseInt(s.address, 16);
        const next = data.steps[k + 1] ? parseInt(data.steps[k + 1].address, 16) : start + s.code.length / 2;
        return found.target >= start && found.target < Math.max(next, start + s.code.length / 2);
      })());
      if (to < 0 || to === i) return clearArrow();
      lane.setAttribute("height", el.scrollHeight);
      lane.querySelector(".addr-link").innerHTML =
        `<path class="addr-link-path" d="${curve(i - base, to - base)}"/><circle class="addr-dot" cx="${el.clientWidth - 24}" cy="${mid(to - base)}" r="3"/>`;
      rows.forEach((r) => r.classList.remove("target"));
      rows[to - base].classList.add("target");
      label.textContent = `${found.text} → line ${data.steps[to].line}`;
      label.style.top = `${rows[i - base].offsetTop + rows[i - base].offsetHeight}px`;
      label.hidden = false;
    });
    el.addEventListener("mouseleave", clearArrow);
    new ResizeObserver(() => drawPatchLinks()).observe(el);

    const build = (data) => {
      base = data.pass2Start || 0;                    // one row per source line, not one per step
      el.innerHTML = `<div class="code-head"><span></span><span>#</span><span>LOCCTR</span>
        <span>Statement</span><span>Object code</span></div>` +
        data.steps.slice(base).map((st) => `<div class="code-row" data-step="${st.index}" data-goto="${st.index}"
          data-ref="${esc(refs(st.statement))}" title="Go to line ${st.line}">
          <span class="gutter"></span><span class="ln">${st.line}</span><span class="loc mono"></span>
          <span class="stmt mono">${statementHtml(st.statement)}</span><span class="obj mono"></span></div>`).join("") +
        `<svg class="lane" aria-hidden="true"><g class="patch-links"></g><g class="addr-link"></g></svg>
         <div class="addr-label mono" hidden></div>`;
      rows = [...el.querySelectorAll(".code-row")];
      lane = el.querySelector(".lane");
      label = el.querySelector(".addr-label");
      built = data;
    };

    /** Pass 1 of two-pass mode: the rows show LOCCTR so far; the object code column waits for pass 2. */
    const showPass1 = (state) => {
      rows.forEach((row, k) => {
        const st = state.data.steps[k];                 // pass 1 step k is the same line as row k
        const future = k > state.step;
        row.dataset.goto = k;
        row.className = "code-row pass1" + (future ? " future" : "") + (k === state.step ? " current" : "")
          + (st.error && !future ? " error" : "");
        row.querySelector(".loc").textContent = future ? "" : st.address;
        const gutter = row.querySelector(".gutter");
        gutter.innerHTML = st.error && !future ? icon("alert", "sm") : "";
        gutter.title = st.error && !future ? st.error : "";
        const obj = row.querySelector(".obj");
        obj.classList.remove("reloc");
        obj.innerHTML = future ? "" : `<span class="faint">pass 2</span>`;
      });
      patchLinks = [];
      clearArrow();
      drawPatchLinks();
      rows[state.step]?.scrollIntoView({ block: "nearest" });
    };

    return {
      update(state, prev) {
        if (!state.data) { el.innerHTML = ""; built = null; lane = null; return; }
        if (built !== state.data) build(state.data);
        if (prev && prev.data === state.data && prev.step === state.step) return;

        const pending = pendingAddresses(state);
        const patches = patchesUpTo(state);
        const step = state.data.steps[state.step];
        // correction records written by this very line: the patch moment
        const patchedNow = new Set(step.records.filter((r) => r.correction && r.new && r.patches !== null)
          .map((r) => r.patches));
        const steppedForward = prev && prev.data === state.data && state.step === prev.step + 1;

        shownCode = [];
        if (state.step < base) {                      // two-pass, pass 1: LOCCTR only, no code yet
          showPass1(state);
          return;
        }
        state.data.steps.slice(base).forEach((st, k) => {
          const i = base + k;
          const row = rows[k];
          row.dataset.goto = i;
          const future = i > state.step;
          const patch = patches.get(i);
          const isPending = !future && st.forward && pending.has(st.address) && !patch;
          row.className = "code-row" + (future ? " future" : "") + (i === state.step ? " current" : "")
            + (isPending ? " pending" : "") + (patch ? " patched" : "") + (st.error && !future ? " error" : "")
            + (patchedNow.has(i) ? " patched-now" : "");
          row.querySelector(".loc").textContent = future ? "" : st.address;
          const gutter = row.querySelector(".gutter");
          const obj = row.querySelector(".obj");
          obj.classList.remove("reloc");
          if (future) { gutter.innerHTML = ""; obj.innerHTML = ""; return; }
          if (st.error) {
            gutter.innerHTML = icon("alert", "sm");
            gutter.title = st.error;
            obj.innerHTML = `<span class="faint">no code</span>`;
          } else if (patch) {
            gutter.innerHTML = icon("check", "sm");
            gutter.title = `Patched by correction record ${patch.text}`;
            obj.innerHTML = codeHtml(patch.code, patchedNow.has(i) && steppedForward ? st.code : null);
            shownCode[i] = patch.code;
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
            shownCode[i] = st.code;
          }
        });

        patchLinks = [...patchedNow].map((to) => ({ from: state.step - base, to: to - base }));
        animateNext = steppedForward;
        clearArrow();
        drawPatchLinks();
        rows[state.step - base]?.scrollIntoView({ block: "nearest" });
      },
    };
  },
});
