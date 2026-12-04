// Command palette (Ctrl+K). Lists every registered command; typing filters.
import { registry } from "../core/registry.js";
import { icon } from "../core/icons.js";

export function mountPalette(ctx) {
  const backdrop = document.createElement("div");
  backdrop.className = "palette-backdrop";
  backdrop.innerHTML = `<div class="palette" role="dialog" aria-label="Command palette">
      <div class="palette-input">${icon("search")}<input placeholder="Type a command…" aria-label="Command"></div>
      <ul role="listbox"></ul></div>`;
  document.body.append(backdrop);
  const input = backdrop.querySelector("input");
  const list = backdrop.querySelector("ul");
  let items = [];
  let active = 0;

  const render = () => {
    const query = input.value.trim().toLowerCase();
    items = registry.commands(ctx).filter((c) =>
      !query || `${c.group} ${c.title}`.toLowerCase().includes(query));
    active = Math.min(active, Math.max(items.length - 1, 0));
    list.innerHTML = items.map((c, i) => `<li class="${i === active ? "active" : ""}" data-i="${i}">
        ${icon(c.icon || "chevronRight", "sm")}<span>${c.title}</span>
        ${c.shortcut ? `<span class="kbd">${c.shortcut}</span>` : ""}
        <span class="group-name">${c.group || ""}</span></li>`).join("")
      || `<li class="faint">No matching command</li>`;
    list.querySelector(".active")?.scrollIntoView({ block: "nearest" });
  };

  const close = () => backdrop.classList.remove("open");
  const run = (command) => { close(); command?.run(ctx); };

  input.addEventListener("input", () => { active = 0; render(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { active = Math.min(active + 1, items.length - 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); render(); e.preventDefault(); }
    else if (e.key === "Enter") run(items[active]);
    else if (e.key === "Escape") close();
  });
  list.addEventListener("click", (e) => {
    const li = e.target.closest("li[data-i]");
    if (li) run(items[+li.dataset.i]);
  });
  backdrop.addEventListener("mousedown", (e) => { if (e.target === backdrop) close(); });

  return {
    open() {
      input.value = "";
      active = 0;
      render();
      backdrop.classList.add("open");
      input.focus();
    },
  };
}
