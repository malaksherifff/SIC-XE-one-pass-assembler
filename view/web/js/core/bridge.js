// Talks to the Python core. Inside the desktop app (pywebview) it calls the
// Api class in view/webapp.py. Opened in a plain browser (for development) it
// falls back to a snapshot JSON file in dev/, so the UI can be worked on alone.

function waitForPywebview(timeout = 800) {
  if (window.pywebview?.api) return Promise.resolve(true);
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), timeout);
    window.addEventListener("pywebviewready", () => { clearTimeout(timer); resolve(true); }, { once: true });
  });
}

const desktop = waitForPywebview();
const devFile = new URLSearchParams(location.search).get("file") || "testfw";

export const bridge = {
  /** The snapshot of the file the app was started with, or null. */
  async initial() {
    if (await desktop) return window.pywebview.api.initial();
    const response = await fetch(`dev/${devFile}.json`);
    return response.ok ? response.json() : null;
  },
  /** Shows the open dialog; returns the new snapshot, or null if cancelled. */
  async open() {
    return (await desktop) ? window.pywebview.api.open_dialog() : null;
  },
  async reassemble() {
    return (await desktop) ? window.pywebview.api.reassemble() : null;
  },
  /** Writes the three deliverable files; returns their paths. */
  async exportFiles() {
    return (await desktop) ? window.pywebview.api.export_files() : null;
  },
  isDesktop: () => desktop,
};
