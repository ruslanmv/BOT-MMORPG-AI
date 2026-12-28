/* Settings -> Recordings drive (optional): choose a folder, for example on an
 * external USB3 or SSD drive, where NEW recordings are saved. Old recordings
 * stay where they are and are still listed. Nothing is moved or deleted.
 * Only drive names and free space are shown, never what is on a drive.
 * DOM is built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { drives: [], status: null, loaded: false, busy: false };
  const FOLDER = "botmmo-recordings";

  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const j = JSON.parse(s); return j.detail || j.error || s; } catch (_) { return s; }
  }

  function show(chipState, chipText, text) {
    const chip = $("sto-chip");
    chip.dataset.state = chipState;
    chip.textContent = chipText;
    $("sto-status-text").textContent = text;
  }

  function showStatus(s) {
    state.status = s;
    if (!s) return;
    const where = " Now: " + s.active + " (" + s.free_gb + " GB free).";
    if (!s.chosen) show("idle", "Normal folder", s.note + where);
    else if (!s.reachable) show("warn", "Drive missing", s.note);
    else show("ok", "Drive in use", s.note + where);
  }

  function joinPath(root, name) {
    const sep = root.indexOf("\\") >= 0 || /^[A-Za-z]:/.test(root) ? "\\" : "/";
    return root.endsWith(sep) ? root + name : root + sep + name;
  }

  function fill() {
    const sel = $("sto-drive");
    while (sel.firstChild) sel.removeChild(sel.firstChild);
    const kinds = { removable: "removable", usb: "USB", fixed: "disk", network: "network" };
    state.drives.forEach((d) => {
      const o = document.createElement("option");
      o.value = d.path;
      const name = d.label ? d.label + " (" + d.path + ")" : d.path;
      o.textContent = name + " · " + (kinds[d.kind] || "drive") + " · " + d.free_gb + " GB free";
      sel.appendChild(o);
    });
    const chosen = state.status && state.status.chosen;
    if (chosen) {
      const d = state.drives
        .filter((x) => chosen.toLowerCase().startsWith(String(x.path).toLowerCase()))
        .sort((a, b) => b.path.length - a.path.length)[0]; // the longest match: E:\ before /
      if (d) sel.value = d.path;
      $("sto-folder").value = chosen;
    } else {
      const ext = state.drives.find((d) => d.kind === "removable" || d.kind === "usb");
      if (ext) sel.value = ext.path;
      onDrive();
    }
  }

  function onDrive() {
    const v = $("sto-drive").value;
    if (v) $("sto-folder").value = joinPath(v, FOLDER);
    $("sto-saved").textContent = "";
  }

  function setBusy(b) {
    state.busy = b;
    $("sto-use").disabled = $("sto-default").disabled = $("sto-refresh").disabled = b;
  }

  async function load() {
    show("busy", "Looking", "Looking for drives…");
    try {
      const r = await api("GET", "/premium/storage");
      state.drives = r.drives || [];
      state.loaded = true;
      showStatus(r);
      fill();
    } catch (e) {
      show("bad", "Error", "Could not read the drives: " + errText(e));
    }
  }

  async function choose(folder) {
    setBusy(true);
    $("sto-saved").textContent = "";
    show("busy", "Checking", folder ? "Checking the folder…" : "Going back to the normal folder…");
    try {
      const s = await api("POST", "/premium/storage", { recordings_dir: folder });
      showStatus(s);
      $("sto-saved").textContent = folder ? "✓ Saved" : "✓ Back to the normal folder";
      if (!folder) onDrive();
    } catch (e) {
      show("bad", "Not used", errText(e));
    } finally {
      setBusy(false);
    }
  }

  function init() {
    if (!$("sto-drive")) return;
    $("sto-drive").addEventListener("change", onDrive);
    $("sto-refresh").addEventListener("click", load);
    $("sto-use").addEventListener("click", () => {
      const f = $("sto-folder").value.trim();
      if (!f) { show("warn", "Folder?", "Please type a folder, for example E:\\" + FOLDER + "."); return; }
      choose(f);
    });
    $("sto-default").addEventListener("click", () => choose(null));
  }

  window.storageSettings = { open: () => { if (!state.loaded) load(); }, reload: load };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
