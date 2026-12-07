// Built-in commands for the palette. Features add their own with registry.registerCommand.
import { registry } from "./core/registry.js";

const commands = [
  { id: "file.home", title: "Start screen", group: "File", icon: "layers", run: (c) => c.actions.home() },
  { id: "file.open", title: "Open source file…", group: "File", shortcut: "Ctrl O", icon: "folder", run: (c) => c.actions.open() },
  { id: "file.reassemble", title: "Re-assemble", group: "File", icon: "refresh", run: (c) => c.actions.reassemble() },
  { id: "file.export", title: "Export deliverables", group: "File", icon: "download", run: (c) => c.actions.export() },
  { id: "ui.theme", title: "Toggle light / dark theme", group: "Appearance", icon: "sun", run: (c) => c.actions.theme() },
  { id: "ui.resetLayout", title: "Reset layout", group: "Layout", icon: "reset", run: (c) => c.actions.resetLayout() },
  { id: "ui.errors", title: "Show / hide errors", group: "View", icon: "alert", run: (c) => c.actions.errors() },
];
commands.forEach((c) => registry.registerCommand(c));

// "Go to view" for every view, "Open panel" for every closed panel of the current view.
registry.registerCommandSource((ctx) => [
  ...registry.views().map((v) => ({
    id: `view.${v.id}`, title: `Go to ${v.title}`, group: "View", icon: v.icon,
    run: (c) => c.actions.setView(v.id),
  })),
  ...ctx.actions.closedPanels().map((id) => ({
    id: `panel.${id}`, title: `Open panel: ${registry.panel(id).title}`, group: "Layout",
    icon: registry.panel(id).icon, run: (c) => c.actions.openPanel(id),
  })),
]);
