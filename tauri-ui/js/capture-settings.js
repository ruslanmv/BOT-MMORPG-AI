/* Settings -> Capture card: choose the card once (e.g. an Elgato), test it,
 * save it. Device names are listed without opening anything; "Test" opens the
 * card for ~2 s through the sidecar (which takes the shared capture lock, so
 * GamePilot and this app never hold the card at once) and releases it.
 * DOM is built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const state = { devices: [], selected: null, loaded: false, busy: false };

  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const j = JSON.parse(s); return j.detail || j.error || s; } catch (_) { return s; }
  }

  function status(chipState, chipText, text, tips) {
    const chip = $("cap-chip");
    chip.dataset.state = chipState;
    chip.textContent = chipText;
    $("cap-status-text").textContent = text;
    const ul = $("cap-tips");
    while (ul.firstChild) ul.removeChild(ul.firstChild);
    (tips || []).forEach((t) => { const li = document.createElement("li"); li.textContent = t; ul.appendChild(li); });
  }

  function preview(url, note) {
    const img = $("cap-preview");
    img.hidden = !(typeof url === "string" && url.startsWith("data:image/jpeg;base64,"));
    if (img.hidden) img.removeAttribute("src"); else img.src = url;
    $("cap-shot-note").textContent = note || "";
  }

  function current() {
    const v = $("cap-device").value;
    if (v === "screen") return { kind: "screen" };
    const d = state.devices.find((x) => String(x.index) === v);
    return d ? { kind: "uvc", device_index: d.index, name: d.name } : { kind: "screen" };
  }

  function fill() {
    const sel = $("cap-device");
    while (sel.firstChild) sel.removeChild(sel.firstChild);
    const add = (value, label) => { const o = document.createElement("option"); o.value = value; o.textContent = label; sel.appendChild(o); return o; };
    state.devices.forEach((d) => add(String(d.index), (d.likely_capture_card ? "★ " : "") + d.name + (d.obs_virtual_camera && !/obs/i.test(d.name) ? " (OBS Virtual Camera)" : "")));
    add("screen", "This PC's screen (no capture card)");
    const s = state.selected || { kind: "screen" };
    const best = state.devices.find((d) => d.likely_capture_card);
    sel.value = s.kind === "uvc" ? String(s.device_index) : (best ? String(best.index) : "screen");
    if (!sel.value) sel.value = "screen";
    onChange();
  }

  function onChange() {
    const c = current();
    $("cap-test").disabled = $("cap-shot").disabled = c.kind !== "uvc" || state.busy;
    preview();
    $("cap-saved").textContent = "";
    if (c.kind === "screen") status("idle", "Screen", "Recording and capture use this PC's screen.", []);
    else status("idle", "Not tested", "Press Test to check the picture (about 2 seconds).", []);
  }

  async function load() {
    status("busy", "Looking", "Looking for video devices…", []);
    try {
      const r = await api("GET", "/premium/capture/devices");
      state.devices = r.devices || [];
      state.selected = r.selected || { kind: "screen" };
      state.loaded = true;
      fill();
      if (!state.devices.some((d) => d.likely_capture_card)) {
        status("warn", "No card", "No capture card found by name. Plug the card's USB into this PC and press Refresh.", []);
      }
    } catch (e) {
      status("bad", "Error", "Could not list devices: " + errText(e), []);
    }
  }

  async function test() {
    const c = current();
    if (c.kind !== "uvc") return;
    state.busy = true; $("cap-test").disabled = $("cap-shot").disabled = true; preview();
    status("busy", "Testing", "Opening " + c.name + "…", []);
    try {
      const r = await api("POST", "/premium/capture/test", { device_index: c.device_index });
      preview(r.picture);
      if (r.black && $("cap-help-hdcp")) $("cap-help-hdcp").open = true; // the steps, right when they are needed
      if (r.ok) status("ok", "Ready", `${r.width}×${r.height} · ${r.fps} fps. The picture looks good.`, []);
      else if (r.error) status("bad", "Problem", r.error, r.tips);
      else status("warn", "Check", (r.width ? `${r.width}×${r.height} · ${r.fps} fps. ` : "") + "The card works, but:", r.tips && r.tips.length ? r.tips : r.issues);
    } catch (e) {
      status("bad", "Error", "Test failed: " + errText(e), []);
    } finally {
      state.busy = false; $("cap-test").disabled = $("cap-shot").disabled = current().kind !== "uvc";
    }
  }

  async function shot() {
    const c = current();
    if (c.kind !== "uvc") return;
    state.busy = true; $("cap-test").disabled = $("cap-shot").disabled = true; preview();
    status("busy", "Picture", "Taking a picture from " + c.name + "…", []);
    try {
      const r = await api("POST", "/premium/capture/screenshot", { device_index: c.device_index });
      preview(r.picture, "Saved on this PC: " + r.file);
      if (r.black) $("cap-help-hdcp").open = true;
      status(r.black ? "warn" : "ok", r.black ? "Black" : "Saved", `${r.width}×${r.height}.`, r.tips);
    } catch (e) {
      status("bad", "Error", "No picture: " + errText(e), []);
    } finally {
      state.busy = false; $("cap-test").disabled = $("cap-shot").disabled = current().kind !== "uvc";
    }
  }

  async function save() {
    const c = current();
    $("cap-save").disabled = true;
    try {
      state.selected = await api("POST", "/premium/capture/select", c);
      window.dispatchEvent(new CustomEvent("capture-selected", { detail: state.selected }));
      $("cap-saved").textContent = "✓ Saved: " + (c.kind === "uvc" ? c.name : "screen");
    } catch (e) {
      status("bad", "Error", "Could not save: " + errText(e), []);
    } finally {
      $("cap-save").disabled = false;
    }
  }

  function init() {
    if (!$("cap-device")) return;
    $("cap-device").addEventListener("change", onChange);
    $("cap-refresh").addEventListener("click", load);
    $("cap-test").addEventListener("click", test);
    $("cap-shot").addEventListener("click", shot);
    $("cap-save").addEventListener("click", save);
  }

  window.captureSettings = { open: () => { if (!state.loaded) load(); }, reload: load };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
