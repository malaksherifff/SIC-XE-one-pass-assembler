// Rearrangement view (R1): the original file and the rearranged source side by
// side, with a connector for every variable that moved, and the list of move
// decisions with the reason a variable stayed (and the line that blocked it).
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";

const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ROW_SKIP = /^\s*(\.|$)/;                         // comment or blank line

/**
 * Pairs every rearranged line with its line in the original file (same text,
 * first one not used yet). Returns { toOriginal[i], toRearranged{origIndex} }.
 */
function pairLines(data) {
  const used = new Set();
  const toOriginal = data.rearrangedSource.map((text) => {
    const i = data.originalSource.findIndex((o, k) => !used.has(k) && o.trimEnd() === text.trimEnd());
    if (i >= 0) used.add(i);
    return i;
  });
  const toRearranged = {};
  toOriginal.forEach((o, r) => { if (o >= 0) toRearranged[o] = r; });
  return { toOriginal, toRearranged };
}

/** Facts about the original lines: which moved, which stayed (and why), which blocked a move. */
function decisions(data) {
  const moved = new Map(), stayed = new Map(), blocks = new Map();
  for (const row of data.report) {
    (row.moved ? moved : stayed).set(row.line - 1, row);
    if (row.blockerLine) blocks.set(row.blockerLine - 1, [...(blocks.get(row.blockerLine - 1) || []), row.label]);
  }
  return { moved, stayed, blocks };
}

// ------------------------------------------------------------------ compare panel

function rowHtml(side, index, text, info) {
  const { moved, stayed, blocks, refs } = info;
  const comment = ROW_SKIP.test(text);
  const cls = ["rr-row", comment ? "comment" : "", moved ? "moved" : "", stayed ? "stayed" : "", blocks ? "blocker" : ""];
  let tag = "";
  if (moved) tag = `<span class="rr-tag">${icon("arrowUp", "sm")}moved</span>`;
  else if (stayed) tag = `<span class="rr-tag" title="${esc(stayed.reason)}">${icon("lock", "sm")}stays</span>`;
  else if (blocks) tag = `<span class="rr-tag" title="Keeps ${esc(blocks.join(", "))} in place">${icon("ban", "sm")}blocks ${esc(blocks.join(", "))}</span>`;
  return `<div class="${cls.filter(Boolean).join(" ")}" data-${side}="${index}"
      ${refs.length ? `data-ref="${esc(refs.join("|"))}"` : ""}
      ${info.goto !== undefined ? `data-goto="${info.goto}" title="Open line ${info.goto + 1} in the Debugger"` : ""}>
    <span class="ln">${index + 1}</span><span class="mono txt">${esc(text) || " "}</span>${tag}</div>`;
}

registry.registerPanel({
  id: "rearr-compare",
  title: "Original → rearranged",
  icon: "shuffle",
  summary: (s) => {
    if (!s.data) return "";
    const moved = s.data.report.filter((r) => r.moved).length;
    return `${s.data.originalSource.length} → ${s.data.rearrangedSource.length} lines · ${moved} moved`;
  },

  mount(el, ctx) {
    el.classList.add("rr");
    let built = null;
    let links = [];                                   // [{ from: el, to: el, ref }]

    const drawLinks = (animate) => {
      const body = el.querySelector(".rr-body");
      const svg = el.querySelector(".rr-links");
      if (!body || !svg) return;
      const w = svg.getBoundingClientRect().width;
      // offsetTop ignores the slide animation's transform, so lines always end at the final place
      const mid = (row) => row.offsetTop - row.parentElement.offsetTop + row.offsetHeight / 2;
      svg.setAttribute("height", body.scrollHeight);
      svg.setAttribute("viewBox", `0 0 ${w} ${body.scrollHeight}`);
      svg.innerHTML = links.map(({ from, to, ref }, k) => {
        const y1 = mid(from);
        const y2 = mid(to);
        return `<path class="rr-link${animate ? " draw" : ""}" data-ref="${esc(ref)}" style="animation-delay:${k * 60}ms"
          d="M0 ${y1} C${w / 2} ${y1}, ${w / 2} ${y2}, ${w} ${y2}"/>
          <circle class="rr-dot" cx="2" cy="${y1}" r="2.5"/><circle class="rr-dot" cx="${w - 2}" cy="${y2}" r="2.5"/>`;
      }).join("");
    };

    /** Moved rows on the right start where they were in the file, then slide to their new place. */
    const replay = () => {
      const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
      drawLinks(!reduce);
      if (reduce) return;
      links.forEach(({ from, to }, k) => {
        const delta = from.offsetTop - to.offsetTop;
        to.animate([{ transform: `translateY(${delta}px)`, opacity: 0.4 }, { transform: "none", opacity: 1 }],
          { duration: 300, delay: k * 60, easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" });
      });
    };

    el.addEventListener("click", (e) => { if (e.target.closest("[data-replay]")) replay(); });
    new ResizeObserver(() => drawLinks(false)).observe(el);

    const build = (data) => {
      const { toOriginal, toRearranged } = pairLines(data);
      const { moved, stayed, blocks } = decisions(data);
      const labelOf = (row) => row?.label;
      const left = data.originalSource.map((text, i) => rowHtml("o", i, text, {
        moved: moved.has(i), stayed: stayed.get(i), blocks: blocks.get(i),
        refs: [labelOf(moved.get(i)), labelOf(stayed.get(i)), ...(blocks.get(i) || [])].filter(Boolean),
      })).join("");
      const right = data.rearrangedSource.map((text, r) => {
        const o = toOriginal[r];
        return rowHtml("r", r, text, {
          moved: moved.has(o), stayed: stayed.get(o), blocks: blocks.get(o), goto: r,
          refs: [labelOf(moved.get(o)), labelOf(stayed.get(o)), ...(blocks.get(o) || [])].filter(Boolean),
        });
      }).join("");
      const same = data.originalSource.filter((t) => !ROW_SKIP.test(t)).join("\n") === data.rearrangedSource.join("\n");
      el.innerHTML = `
        <div class="rr-bar">
          <span class="faint">${same ? "Every variable is already right after START, so the order does not change."
            : "Labelled data moves up to just after START; everything else keeps its order."}</span>
          <span class="spacer"></span>
          <button class="btn sm" data-replay title="Play the rearrangement again">${icon("play2", "sm")}Replay</button>
        </div>
        <div class="rr-head"><span>Original file <span class="faint">${esc(data.file)}</span></span><span></span>
          <span title="What the assembler reads. Click a line to open it in the Debugger">Rearranged <span class="faint">click a line to open it</span></span></div>
        <div class="rr-body"><div class="rr-col">${left}</div><svg class="rr-links" aria-hidden="true"></svg>
          <div class="rr-col">${right}</div></div>`;
      links = [...moved.keys()].filter((o) => toRearranged[o] !== undefined).map((o) => ({
        from: el.querySelector(`[data-o="${o}"]`), to: el.querySelector(`[data-r="${toRearranged[o]}"]`),
        ref: moved.get(o).label,
      }));
      built = data;
      requestAnimationFrame(replay);
    };

    return {
      update(state) {
        if (!state.data) { el.innerHTML = ""; built = null; return; }
        if (built !== state.data) build(state.data);
      },
    };
  },
});

// ------------------------------------------------------------------ decisions panel

registry.registerPanel({
  id: "rearr-report",
  title: "Move decisions",
  icon: "table",
  summary: (s) => {
    if (!s.data) return "";
    const stayed = s.data.report.filter((r) => !r.moved).length;
    return `${s.data.report.length} variables${stayed ? ` · ${stayed} stay` : ""}`;
  },

  mount(el) {
    el.classList.add("table-list", "rr-report");
    let built = null;
    return {
      update(state) {
        if (!state.data) { el.innerHTML = ""; built = null; return; }
        if (built === state.data) return;
        built = state.data;
        const { toRearranged } = pairLines(state.data);
        const rows = state.data.report;
        el.innerHTML = `<div class="list-head rr-grid"><span>Variable</span><span>Line</span><span>Decision</span></div>` +
          (rows.map((r) => {
            const now = toRearranged[r.line - 1];
            const where = r.moved && now !== undefined ? `${r.line} → ${now + 1}` : `${r.line}`;
            const chip = r.moved ? `<span class="chip sm">${icon("arrowUp", "sm")}moved</span>`
              : `<span class="chip sm">${icon("lock", "sm")}stays</span>`;
            const why = r.moved ? "" : r.blockerLine
              ? `<div class="rr-why">${icon("ban", "sm")}<span>Moving it would put it out of range of
                  <b class="mono">line ${r.blockerLine}: ${esc(r.blockerText)}</b> (Format 3 PC-relative reach is −2048…+2047).</span></div>`
              : `<div class="rr-why">${icon("info", "sm")}<span>${esc(r.reason)}.</span></div>`;
            return `<div class="item" data-pick="${esc(r.label)}" data-ref="${esc(r.label)}" title="Highlight ${esc(r.label)} in both listings">
              <div class="item-main rr-grid"><span class="mono name">${esc(r.label)}</span>
                <span class="mono addr">${where}</span>${chip}</div>${why}</div>`;
          }).join("") || `<div class="empty-note">No labelled variables in this program.</div>`);
      },
    };
  },
});

registry.registerView({
  id: "rearrangement",
  title: "Rearrangement",
  icon: "shuffle",
  order: 2,
  panels: ["rearr-compare", "rearr-report"],
  layout: {
    type: "split", dir: "row", sizes: [0.68, 0.32], children: [
      { type: "group", tabs: ["rearr-compare"], active: "rearr-compare" },
      { type: "group", tabs: ["rearr-report"], active: "rearr-report" },
    ],
  },
});
