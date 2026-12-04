// The single place where views, panels and commands are registered.
// Adding a feature = one new file that calls these functions, plus one import
// line in plugins.js. Nothing else has to change.
//
// registerView({ id, title, icon, order, layout })
//   layout: default layout tree, see layout.js
// registerPanel({ id, title, icon, mount(el, ctx) -> { update(state, prev), summary?(state) } })
// registerCommand({ id, title, group, shortcut?, icon?, run(ctx) })
// registerCommandSource(fn(ctx) -> [command])   for commands that depend on state

const views = new Map();
const panels = new Map();
const commands = new Map();
const commandSources = [];

export const registry = {
  registerView(view) { views.set(view.id, view); },
  registerPanel(panel) { panels.set(panel.id, panel); },
  registerCommand(command) { commands.set(command.id, command); },
  registerCommandSource(source) { commandSources.push(source); },

  views: () => [...views.values()].sort((a, b) => a.order - b.order),
  view: (id) => views.get(id),
  panel: (id) => panels.get(id),
  commands: (ctx) => [...commands.values(), ...commandSources.flatMap((source) => source(ctx))],
};
