import { registry } from "../core/registry.js";

registry.registerView({
  id: "debugger",
  title: "Debugger",
  icon: "bug",
  order: 1,
  panels: ["source", "anatomy", "symtab", "littab", "records"],
  layout: {
    type: "split", dir: "col", sizes: [0.66, 0.34], children: [
      { type: "split", dir: "row", sizes: [0.4, 0.33, 0.27], children: [
        { type: "group", tabs: ["source"], active: "source" },
        { type: "group", tabs: ["anatomy"], active: "anatomy" },
        { type: "split", dir: "col", sizes: [0.58, 0.42], children: [
          { type: "group", tabs: ["symtab"], active: "symtab" },
          { type: "group", tabs: ["littab"], active: "littab" },
        ] },
      ] },
      { type: "group", tabs: ["records"], active: "records" },
    ],
  },
});
