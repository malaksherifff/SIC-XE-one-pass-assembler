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
const devFile = new URLSearchParams(location.search).get("file");   // none: show the start screen
const DEV_SAMPLES = ["TESTFW.txt", "TEST_REARRANGE.txt", "TEST_CUSTOM.txt"];
const devJson = async (name) => {
  const response = await fetch(`dev/${name.replace(/\.txt$/i, "").toLowerCase()}.json`);
  return response.ok ? response.json() : null;
};

export const bridge = {
  /** The snapshot of the file the app was started with, or null. */
  async initial() {
    if (await desktop) return window.pywebview.api.initial();
    return devFile ? devJson(devFile) : null;
  },
  /** The sample programs for the start screen: [{ name, lines }]. */
  async samples() {
    if (await desktop) return window.pywebview.api.samples();
    return Promise.all(DEV_SAMPLES.map(async (name) => ({ name, lines: (await devJson(name))?.originalSource.length ?? 0 })));
  },
  async openSample(name) {
    return (await desktop) ? window.pywebview.api.open_sample(name) : devJson(name);
  },
  /** Assembles a file dropped on the window (desktop app only). */
  async openText(name, text) {
    return (await desktop) ? window.pywebview.api.open_text(name, text) : null;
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
  /** Switches SIC/XE <-> SIC (desktop app only); returns the re-assembled snapshot or null. */
  async setMode(mode) {
    return (await desktop) ? window.pywebview.api.set_mode(mode) : null;
  },
  /** "sicxe", "twopass" or "sic": the mode the app was started in. */
  async mode() {
    return (await desktop) ? window.pywebview.api.mode() : "sicxe";
  },
  isDesktop: () => desktop,
};
