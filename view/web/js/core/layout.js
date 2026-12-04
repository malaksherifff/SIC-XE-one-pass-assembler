// Layout engine: renders a view's layout tree as resizable, collapsible,
// tabbed panel groups, and remembers the user's changes per view.
//
// A layout tree is made of two node types:
//   { type: "split", dir: "row" | "col", sizes: [fractions], children: [nodes] }
//   { type: "group", tabs: [panelIds], active: panelId, collapsed: false }
//
// Panels are created once and kept alive; the layout only moves their root
// element between groups, so state such as scroll position survives.

import { registry } from "./registry.js";
import { icon } from "./icons.js";

const STORAGE = (viewId) => `sicxe.layout.v1.${viewId}`;
const MIN_PX = 140;
const instances = new Map();            // panelId -> { root, api, def }

const clone = (tree) => JSON.parse(JSON.stringify(tree));
const el = (tag, cls, html) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (html !== undefined) node.innerHTML = html;
  return node;
};

export function panelInstance(id, ctx) {
  if (!instances.has(id)) {
    const def = registry.panel(id);
    const root = el("div", "panel-root");
    root.dataset.panel = id;
    const api = def.mount(root, ctx) || {};
    instances.set(id, { root, api, def });
    api.update?.(ctx.store.get(), null);
  }
  return instances.get(id);
}

/** Called by the app on every state change. */
export function updatePanels(state, prev) {
  for (const { api } of instances.values()) api.update?.(state, prev);
}

function panelIds(node) {
  if (!node) return [];
  return node.type === "group" ? [...node.tabs] : node.children.flatMap(panelIds);
}

function valid(node) {
  if (!node || typeof node !== "object") return false;
  if (node.type === "group") return Array.isArray(node.tabs) && node.tabs.every((id) => registry.panel(id));
  return node.type === "split" && Array.isArray(node.children) && node.children.every(valid);
}

/** Drop empty groups and splits with a single child; keep sizes summing to 1. */
function normalize(node) {
  if (!node) return null;
  if (node.type === "group") {
    if (!node.tabs.length) return null;
    if (!node.tabs.includes(node.active)) node.active = node.tabs[0];
    return node;
  }
  const children = [];
  const sizes = [];
  node.children.forEach((child, i) => {
    const kept = normalize(child);
    if (kept) { children.push(kept); sizes.push(node.sizes?.[i] ?? 1); }
  });
  if (!children.length) return null;
  if (children.length === 1) return children[0];
  const total = sizes.reduce((a, b) => a + b, 0);
  return { ...node, children, sizes: sizes.map((s) => s / total) };
}

function groups(node, out = []) {
  if (!node) return out;
  if (node.type === "group") out.push(node);
  else node.children.forEach((c) => groups(c, out));
  return out;
}

export class LayoutHost {
  constructor(container, view, ctx) {
    this.container = container;
    this.view = view;
    this.ctx = ctx;
    this.summaries = [];                // [{ node, span }] refreshed on state changes
    this.tree = this.load() || clone(view.layout);
    this.render();
  }

  load() {
    try {
      const tree = JSON.parse(localStorage.getItem(STORAGE(this.view.id)));
      return valid(tree) ? normalize(tree) : null;
    } catch { return null; }
  }

  save() {
    try { localStorage.setItem(STORAGE(this.view.id), JSON.stringify(this.tree)); } catch { /* private mode */ }
  }

  reset() {
    try { localStorage.removeItem(STORAGE(this.view.id)); } catch { /* ignore */ }
    this.tree = clone(this.view.layout);
    this.render();
  }

  /** Panels of this view that are currently closed. */
  closedPanels() {
    const open = new Set(panelIds(this.tree));
    return (this.view.panels || []).filter((id) => !open.has(id));
  }

  open(id) {
    const target = groups(this.tree)[0];
    if (target) {
      target.tabs.push(id);
      target.active = id;
      target.collapsed = false;
    } else {
      this.tree = { type: "group", tabs: [id], active: id, collapsed: false };
    }
    this.commit();
  }

  close(id) {
    for (const g of groups(this.tree)) g.tabs = g.tabs.filter((t) => t !== id);
    this.commit();
  }

  move(id, target) {
    if (target.tabs.includes(id) && target.tabs.length === 1) return;
    for (const g of groups(this.tree)) if (g !== target) g.tabs = g.tabs.filter((t) => t !== id);
    if (!target.tabs.includes(id)) target.tabs.push(id);
    target.active = id;
    target.collapsed = false;
    this.commit();
  }

  commit() {
    this.tree = normalize(this.tree);
    this.save();
    this.render();
  }

  render() {
    this.summaries = [];
    if (!this.tree) {
      const empty = el("div", "group", `<div class="group-body" style="display:grid;place-items:center">
        <div class="muted">All panels are closed. Press <span class="kbd">Ctrl K</span> and choose “Open panel”.</div></div>`);
      this.container.replaceChildren(empty);
      return;
    }
    const root = this.renderNode(this.tree);
    root.style.flex = "1";
    this.container.replaceChildren(root);
    this.refreshSummaries(this.ctx.store.get());
  }

  refreshSummaries(state) {
    for (const { node, span } of this.summaries) {
      const def = registry.panel(node.active);
      span.textContent = def?.summary ? def.summary(state) : "";
    }
  }

  renderNode(node) {
    return node.type === "group" ? this.renderGroup(node) : this.renderSplit(node);
  }

  renderSplit(node) {
    const box = el("div", `split ${node.dir}`);
    const children = node.children.map((child, i) => {
      const element = this.renderNode(child);
      element.style.flex = `${node.sizes[i]} 1 0px`;
      return element;
    });
    children.forEach((child, i) => {
      if (i > 0) box.append(this.splitter(node, i - 1, children));
      box.append(child);
    });
    return box;
  }

  splitter(node, i, children) {
    const bar = el("div", "splitter");
    bar.addEventListener("pointerdown", (event) => {
      const horizontal = node.dir === "row";
      const a = children[i], b = children[i + 1];
      const sizeA = horizontal ? a.offsetWidth : a.offsetHeight;
      const sizeB = horizontal ? b.offsetWidth : b.offsetHeight;
      const total = sizeA + sizeB;
      const fraction = node.sizes[i] + node.sizes[i + 1];
      const start = horizontal ? event.clientX : event.clientY;
      bar.setPointerCapture(event.pointerId);
      bar.classList.add("dragging");
      const onMove = (e) => {
        const delta = (horizontal ? e.clientX : e.clientY) - start;
        const newA = Math.min(Math.max(sizeA + delta, MIN_PX), total - MIN_PX);
        node.sizes[i] = (fraction * newA) / total;
        node.sizes[i + 1] = fraction - node.sizes[i];
        a.style.flex = `${node.sizes[i]} 1 0px`;
        b.style.flex = `${node.sizes[i + 1]} 1 0px`;
      };
      const onUp = () => {
        bar.classList.remove("dragging");
        bar.removeEventListener("pointermove", onMove);
        this.save();
      };
      bar.addEventListener("pointermove", onMove);
      bar.addEventListener("pointerup", onUp, { once: true });
    });
    return bar;
  }

  renderGroup(node) {
    const box = el("section", `group${node.collapsed ? " collapsed" : ""}`);
    const head = el("header", "group-head");
    for (const id of node.tabs) {
      const def = registry.panel(id);
      const tab = el("button", `tab${id === node.active ? " active" : ""}`,
        `${icon(def.icon, "sm")}<span>${def.title}</span>` +
        `<span class="close" title="Close panel">${icon("x", "sm")}</span>`);
      tab.draggable = true;
      tab.title = "Drag onto another panel's header to move it";
      tab.addEventListener("click", (e) => {
        if (e.target.closest(".close")) { this.close(id); return; }
        node.active = id;
        node.collapsed = false;
        this.commit();
      });
      tab.addEventListener("dragstart", (e) => {
        e.dataTransfer.setData("text/x-panel", id);
        e.dataTransfer.effectAllowed = "move";
      });
      head.append(tab);
    }
    const summary = el("span", "summary");
    head.append(summary);
    this.summaries.push({ node, span: summary });

    const actions = el("div", "actions");
    const toggle = el("button", "btn ghost icon-only",
      icon(node.collapsed ? "chevronDown" : "chevronUp", "sm"));
    toggle.title = node.collapsed ? "Expand" : "Collapse";
    toggle.addEventListener("click", () => { node.collapsed = !node.collapsed; this.commit(); });
    actions.append(toggle);
    head.append(actions);

    head.addEventListener("dblclick", (e) => {
      if (e.target.closest(".tab")) return;
      node.collapsed = !node.collapsed;
      this.commit();
    });
    head.addEventListener("dragover", (e) => {
      if (![...e.dataTransfer.types].includes("text/x-panel")) return;
      e.preventDefault();
      head.classList.add("drop-target");
    });
    head.addEventListener("dragleave", () => head.classList.remove("drop-target"));
    head.addEventListener("drop", (e) => {
      e.preventDefault();
      head.classList.remove("drop-target");
      const id = e.dataTransfer.getData("text/x-panel");
      if (id) this.move(id, node);
    });

    const body = el("div", "group-body");
    body.append(panelInstance(node.active, this.ctx).root);
    box.append(head, body);
    return box;
  }
}
