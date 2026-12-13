/* Premium -> "Label your own frames": collect frames from the capture card
 * chosen in Settings (or the screen), then label a held-out test set by hand
 * so AI-teacher labels can be scored honestly on real recordings.
 * One frame at a time, big buttons, keys 1-9 to label, S to skip,
 * Backspace to undo. DOM built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const st = { view: "list", presets: null, datasets: [], capture: null, collectTimer: null,
               ds: null, queue: [], item: null, history: [], progress: null, busy: false };

  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const j = JSON.parse(s); return j.detail || j.error || s; } catch (_) { return s; }
  }
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined) n.appendChild(typeof kid === "string" ? document.createTextNode(kid) : kid);
    return n;
  }
  function root() { return $("label-root"); }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function msg(text, bad) { const m = $("lb-msg"); if (m) { m.textContent = text || ""; m.className = "lb-msg" + (bad ? " bad" : ""); } }
  function bar(done, target) {
    const pct = Math.max(0, Math.min(100, Math.round((100 * done) / Math.max(1, target))));
    return el("div", { class: "lb-bar", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": String(target), "aria-valuenow": String(done) }, el("span", { style: `width:${pct}%` }));
  }

  // ---------------------------------------------------------------- list view
  async function showList() {
    st.view = "list"; stopKeys();
    const r = root(); clear(r);
    r.appendChild(el("p", { class: "pm-dim" }, "Play while the bot collects a frame every few seconds, then label about 50 of them yourself. "
      + "Your labels become the test the AI-taught model must pass. Only the picture is used: nothing is sent to your game."));
    r.appendChild(el("div", { id: "lb-msg", class: "lb-msg", role: "status", "aria-live": "polite" }));
    try {
      const [d, p, c] = await Promise.all([api("GET", "/premium/label/datasets"), st.presets ? null : api("GET", "/premium/label/presets"), api("GET", "/premium/capture/selected")]);
      st.datasets = d.datasets || []; if (p) st.presets = p; st.capture = c;
    } catch (e) { msg("Could not load: " + errText(e), true); return; }
    if (st.datasets.length) {
      r.appendChild(el("h4", {}, "Your labeling sets"));
      for (const ds of st.datasets) {
        r.appendChild(el("div", { class: "lb-row" },
          el("div", { class: "lb-row-main" },
            el("strong", {}, ds.dataset_id), el("span", { class: "pm-dim" }, ` · ${ds.game_id || ""} · ${ds.human_labeled}/${ds.target} labeled`),
            bar(ds.human_labeled, ds.target)),
          ds.ready_for_training ? el("span", { class: "lb-ready" }, "Ready") : null,
          el("button", { type: "button", class: "btn btn--primary", onclick: () => startLabeling(ds.dataset_id) }, ds.human_labeled ? "Continue labeling" : "Label")));
      }
    }
    r.appendChild(newCollectionForm());
  }

  function newCollectionForm() {
    const games = { gta_vi: "Grand Theft Auto VI", gta_v: "Grand Theft Auto V (Story Mode)", _default: "Other game" };
    const presetFor = (g) => (st.presets && (st.presets.presets[g] || st.presets.presets._default)) || [];
    const src = st.capture && st.capture.kind === "uvc" ? (st.capture.name || "capture card") : "this PC's screen";
    const name = el("input", { type: "text", id: "lb-name", value: "my-recording-" + new Date().toISOString().slice(0, 10), "aria-label": "Name" });
    const game = el("select", { id: "lb-game", "aria-label": "Game" }, Object.entries(games).map(([k, v]) => el("option", { value: k }, v)));
    const classes = el("input", { type: "text", id: "lb-classes", value: presetFor("gta_vi").join(", "), "aria-label": "Labels" });
    game.addEventListener("change", () => { classes.value = presetFor(game.value).join(", "); });
    const every = el("select", { id: "lb-every", "aria-label": "How often" }, [["1", "every second"], ["2", "every 2 seconds"], ["5", "every 5 seconds"]].map(([v, t]) => el("option", { value: v, selected: v === "2" }, t)));
    const mins = el("select", { id: "lb-mins", "aria-label": "For how long" }, [["2", "2 minutes"], ["5", "5 minutes"], ["10", "10 minutes"], ["20", "20 minutes"]].map(([v, t]) => el("option", { value: v, selected: v === "10" }, t)));
    return el("section", { class: "lb-new" },
      el("h4", {}, "Collect new frames"),
      el("div", { class: "lb-grid" },
        el("label", {}, "Name", name), el("label", {}, "Game", game),
        el("label", { class: "lb-wide" }, "Labels you will use (comma separated, 2-12)", classes),
        el("label", {}, "Take a frame", every), el("label", {}, "For", mins)),
      el("p", { class: "pm-dim" }, "Source: ", el("strong", {}, src), " ",
        el("button", { type: "button", class: "btn btn-secondary", onclick: () => { document.getElementById("settings-modal-overlay")?.classList.add("open"); if (typeof window.switchSettingsTab === "function") window.switchSettingsTab("capture"); } }, "Change in Settings")),
      el("button", { type: "button", class: "btn btn--primary", onclick: startCollect }, "Start collecting"));
  }

  // ------------------------------------------------------------- collecting
  async function startCollect() {
    const game = $("lb-game").value;
    const body = { dataset_id: $("lb-name").value.trim(), game_id: game === "_default" ? "generic" : game,
                   platform_id: st.capture && st.capture.kind === "uvc" ? "ps5" : "steam_pc",
                   classes: $("lb-classes").value.split(",").map((s) => s.trim()).filter(Boolean),
                   every_s: parseFloat($("lb-every").value), duration_s: parseFloat($("lb-mins").value) * 60 };
    try { await api("POST", "/premium/label/collect", body); } catch (e) { msg(errText(e), true); return; }
    st.view = "collect"; const r = root(); clear(r);
    r.appendChild(el("h4", {}, "Collecting frames · play as usual"));
    r.appendChild(el("p", { id: "lb-collect-text" }, "Starting…"));
    r.appendChild(el("div", { id: "lb-collect-bar" }));
    r.appendChild(el("div", { id: "lb-msg", class: "lb-msg", role: "status", "aria-live": "polite" }));
    r.appendChild(el("button", { type: "button", class: "btn btn-secondary", onclick: stopCollect }, "Stop now"));
    clearInterval(st.collectTimer); st.collectTimer = setInterval(pollCollect, 1500); pollCollect();
  }
  async function pollCollect() {
    try {
      const s = await api("GET", "/premium/label/collect");
      const t = $("lb-collect-text"); if (t) t.textContent = `${s.frames} frames collected (${s.segments} segments)` + (s.error ? " · " + s.error : "");
      const b = $("lb-collect-bar"); if (b) { clear(b); b.appendChild(bar(s.frames, s.planned_frames || 1)); }
      if (!s.running) { clearInterval(st.collectTimer); if (s.error) msg("Stopped: " + s.error, true); else startLabeling(s.dataset_id); }
    } catch (e) { clearInterval(st.collectTimer); msg(errText(e), true); }
  }
  async function stopCollect() { try { await api("POST", "/premium/label/stop"); } catch (e) { msg(errText(e), true); } }

  // ---------------------------------------------------------------- labeling
  async function startLabeling(dsId) {
    st.ds = dsId; st.history = []; st.view = "label";
    try {
      st.progress = await api("GET", `/premium/label/${dsId}/progress`);
      st.queue = (await api("GET", `/premium/label/${dsId}/queue`)).items || [];
    } catch (e) { msg(errText(e), true); return; }
    renderLabel(); startKeys(); next();
  }
  function renderLabel() {
    const p = st.progress, r = root(); clear(r);
    r.appendChild(el("div", { class: "lb-top" },
      el("button", { type: "button", class: "btn btn-secondary", onclick: showList }, "← Back"),
      el("strong", {}, p.dataset_id), el("span", { class: "pm-dim", id: "lb-count" }, `${p.human_labeled}/${p.target} labeled`)));
    r.appendChild(el("div", { id: "lb-progress" }, bar(p.human_labeled, p.target)));
    r.appendChild(el("div", { class: "lb-stage" }, el("img", { id: "lb-img", alt: "Frame to label", class: "lb-img" })));
    r.appendChild(el("p", { class: "lb-ask" }, "What is happening in this frame?"));
    r.appendChild(el("div", { class: "lb-choices", role: "group", "aria-label": "Labels" },
      p.classes.map((c, i) => el("button", { type: "button", class: "lb-choice", "data-label": c, onclick: () => answer(c) },
        el("kbd", {}, String(i + 1)), " " + c.replace(/_/g, " ")))));
    r.appendChild(el("div", { class: "lb-tools" },
      el("button", { type: "button", class: "btn btn-secondary", onclick: () => answer(null, true) }, "Skip (S)"),
      el("button", { type: "button", class: "btn btn-secondary", id: "lb-undo", onclick: undo, disabled: true }, "Undo (Backspace)"),
      el("span", { class: "pm-dim", id: "lb-perclass" })));
    r.appendChild(el("div", { id: "lb-msg", class: "lb-msg", role: "status", "aria-live": "polite" }));
    r.appendChild(el("div", { id: "lb-done" }));
    perClass();
  }
  function perClass() {
    const p = st.progress, n = $("lb-perclass");
    if (n) n.textContent = Object.entries(p.per_class).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(" · ");
    const done = $("lb-done"); if (!done) return; clear(done);
    if (p.ready_for_training) {
      done.appendChild(el("div", { class: "lb-readybox" },
        el("strong", {}, "Ready for AI-taught training. "),
        `Your ${p.human_labeled} labels will score the model. Keep going to ${p.target} for a steadier score.`, " ",
        el("button", { type: "button", class: "btn btn--primary", onclick: useInAutoTeach }, "Use in AutoTeach")));
    }
  }
  async function next() {
    st.item = st.queue.shift() || null;
    const img = $("lb-img");
    if (!st.item) {
      if (img) img.removeAttribute("src");
      msg(st.progress.human_labeled >= st.progress.target ? "All done: target reached." : "No more test frames to label. Collect more frames for a bigger test set.");
      document.querySelectorAll(".lb-choice").forEach((b) => { b.disabled = true; });
      return;
    }
    try {
      const f = await api("GET", `/premium/label/${st.ds}/frame/${st.item.episode_id}/${st.item.index}`);
      if (img) img.src = "data:image/png;base64," + f.png_b64;
    } catch (e) { msg(errText(e), true); }
  }
  async function answer(label, skip) {
    if (!st.item || st.busy) return;
    const item = st.item;
    if (skip) { st.queue.push(item); next(); return; }
    st.busy = true;
    try {
      st.progress = await api("POST", `/premium/label/${st.ds}/set`, { episode_id: item.episode_id, index: item.index, label });
      st.history.push(item); $("lb-undo").disabled = false;
      $("lb-count").textContent = `${st.progress.human_labeled}/${st.progress.target} labeled`;
      const pb = $("lb-progress"); clear(pb); pb.appendChild(bar(st.progress.human_labeled, st.progress.target));
      perClass(); msg("");
      await next();
    } catch (e) { msg(errText(e), true); } finally { st.busy = false; }
  }
  async function undo() {
    const item = st.history.pop(); if (!item || st.busy) return;
    st.busy = true;
    try {
      st.progress = await api("POST", `/premium/label/${st.ds}/set`, { episode_id: item.episode_id, index: item.index, label: null });
      if (st.item) st.queue.unshift(st.item);
      st.queue.unshift(item);
      $("lb-undo").disabled = !st.history.length;
      $("lb-count").textContent = `${st.progress.human_labeled}/${st.progress.target} labeled`;
      const pb = $("lb-progress"); clear(pb); pb.appendChild(bar(st.progress.human_labeled, st.progress.target));
      perClass(); await next();
    } catch (e) { msg(errText(e), true); } finally { st.busy = false; }
  }
  function useInAutoTeach() {
    window.dispatchEvent(new CustomEvent("label-dataset-ready", { detail: { dataset_id: st.ds, game_id: st.progress.game_id } }));
    msg("AutoTeach is set to this dataset: choose an OllaBridge teacher and tick “Let the teacher label”.");
  }

  // ---------------------------------------------------------------- keyboard
  function onKey(e) {
    if (st.view !== "label" || /input|select|textarea/i.test((e.target && e.target.tagName) || "")) return;
    const cls = st.progress ? st.progress.classes : [];
    if (/^[1-9]$/.test(e.key) && cls[+e.key - 1]) { e.preventDefault(); answer(cls[+e.key - 1]); }
    else if (e.key === "s" || e.key === "S") { e.preventDefault(); answer(null, true); }
    else if (e.key === "Backspace") { e.preventDefault(); undo(); }
  }
  function startKeys() { document.addEventListener("keydown", onKey); }
  function stopKeys() { document.removeEventListener("keydown", onKey); }

  function init() {
    const panel = $("label-panel");
    if (!panel) return;
    panel.addEventListener("toggle", () => { if (panel.open && st.view === "list") showList(); if (!panel.open) stopKeys(); else if (st.view === "label") startKeys(); });
  }
  window.labelingUI = { show: showList };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
