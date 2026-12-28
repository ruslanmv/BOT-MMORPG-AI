/* Settings -> Recordings: save new recordings on this PC (as always) or on a USB/SSD drive from the list the sidecar found.
 * Nothing is moved or deleted. DOM is built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  let loaded = false;

  async function api(method, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path: "/premium/recordings/drive", payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const j = JSON.parse(s); return j.detail || j.error || s; } catch (_) { return s; }
  }
  const gb = (n) => Math.round(n / 1e9) + " GB";

  function status(state, chip, text) {
    $("rec-chip").dataset.state = state;
    $("rec-chip").textContent = chip;
    $("rec-text").textContent = text;
  }

  function show(s) {
    if (s.on_drive) status("ok", "Drive ready", `New recordings go to ${s.save_to} (${gb(s.free)} free).`);
    else if (s.why) status("warn", "This PC", s.why);
    else status("idle", "This PC", "Recordings are saved on this PC.");
  }

  function fill(s) {
    const sel = $("rec-drive");
    while (sel.firstChild) sel.removeChild(sel.firstChild);
    const add = (value, label) => { const o = document.createElement("option"); o.value = value; o.textContent = label; sel.appendChild(o); };
    add("", "This PC (as always)");
    (s.drives || []).forEach((d) => {
      add(d.id, `${d.label || "Drive"} (${d.id}): ${gb(d.free)} free of ${gb(d.total)}`);
      if (s.on_drive && s.save_to.startsWith(d.path)) sel.value = d.id;
    });
  }

  async function load() {
    $("rec-saved").textContent = "";
    status("busy", "Looking", "Looking for drives…");
    try {
      const s = await api("GET");
      fill(s);
      show(s);
      loaded = true;
      if (!s.why && !(s.drives || []).length) status("idle", "This PC", "No other drive found. Plug one in and press Refresh.");
    } catch (e) {
      status("bad", "Error", "Could not look for drives: " + errText(e));
    }
  }

  async function save() {
    $("rec-save").disabled = true;
    $("rec-saved").textContent = "";
    try {
      show(await api("POST", { drive: $("rec-drive").value || null }));
      $("rec-saved").textContent = "✓ Saved";
    } catch (e) {
      status("bad", "Not saved", errText(e));
    } finally {
      $("rec-save").disabled = false;
    }
  }

  function init() {
    if (!$("rec-drive")) return;
    $("rec-refresh").addEventListener("click", load);
    $("rec-save").addEventListener("click", save);
  }
  window.recordingsSettings = { open: () => { if (!loaded) load(); }, reload: load };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
