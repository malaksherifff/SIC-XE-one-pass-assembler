// One shared state for the whole UI. Panels read it and subscribe to it;
// they never call each other.
//
// state = {
//   data:      the snapshot from Python (null before a file is opened)
//   step:      index of the current step
//   selection: { kind: "symbol" | "literal" | "address" | "record", value } or null
//   view:      id of the active view
//   theme:     a color-theme id from core/themes.js
// }

export function createStore(initial) {
  let state = initial;
  const listeners = new Set();
  return {
    get: () => state,
    set(patch) {
      const prev = state;
      state = { ...state, ...(typeof patch === "function" ? patch(state) : patch) };
      listeners.forEach((fn) => fn(state, prev));
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
  };
}

// ---- selectors: small read-only helpers every panel can use ----

export const currentStep = (s) => (s.data ? s.data.steps[s.step] : null);

/** Addresses still waiting for a symbol or literal at the current step. */
export function pendingAddresses(s) {
  const step = currentStep(s);
  if (!step) return new Set();
  const all = [...step.symbols, ...step.literals].flatMap((e) => e.pending);
  return new Set(all);
}

/** For every step index: the correction record (code) that patched it, if any, up to the current step. */
export function patchesUpTo(s) {
  const result = new Map();
  if (!s.data) return result;
  const step = currentStep(s);
  for (const record of step.records) {
    if (record.type === "T" && record.correction && record.patches !== null) {
      result.set(record.patches, record);
    }
  }
  return result;
}

/** Names that were forward-referenced and are resolved by the current step. */
export function resolvedNames(s) {
  const names = new Set();
  if (!s.data) return names;
  for (let i = 0; i <= s.step; i++) {
    for (const e of s.data.steps[i].events) {
      if (e.type === "resolve") names.add(e.name);
      if (e.type === "pool") e.names.forEach((n) => names.add(n));
    }
  }
  return names;
}
