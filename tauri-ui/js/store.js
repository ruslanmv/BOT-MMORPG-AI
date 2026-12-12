/* Premium -> "Get ready-made models": search models tagged bot-mmorpg-ai on
 * Hugging Face and add one to ModelHub with a single click. The sidecar does the
 * download, checks the weights' hash and loads them safely before keeping them,
 * and registers them as "testing" (never switched on by itself).
 * DOM built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const GAME_ICON = { metadrive: "🚗", flare: "⚔️" };
  const st = { models: [], installed: new Set(), busy: new Set(), loaded: false, msg: "", bad: false };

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
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  // The message lives in st, so re-drawing the panel keeps it on screen.
  function showMsg() { const m = $("st-msg"); if (m) { m.textContent = st.msg; m.className = "lb-msg" + (st.bad ? " bad" : ""); } }
  function msg(text, bad) { st.msg = text || ""; st.bad = !!bad; showMsg(); }
  function openPage(url) {
    const shell = window.__TAURI__ && window.__TAURI__.shell;
    if (shell && shell.open) shell.open(url); else window.open(url, "_blank", "noopener");
  }

  function render() {
    const r = $("store-root"); if (!r) return; clear(r);
    const q = el("input", { type: "search", id: "st-q", placeholder: "Search a game, e.g. Flare", "aria-label": "Search models" });
    q.addEventListener("keydown", (e) => { if (e.key === "Enter") search(q.value); });
    r.appendChild(el("p", { class: "pm-dim" }, "Free models made with BOT-MMORPG-AI. Pick one, press Download, and it shows up in ModelHub to try."));
    r.appendChild(el("div", { class: "st-search" }, q, el("button", { type: "button", class: "btn btn--primary", onclick: () => search(q.value) }, "Search")));
    r.appendChild(el("div", { id: "st-msg", class: "lb-msg", role: "status", "aria-live": "polite" }));
    showMsg();
    const grid = el("div", { class: "st-grid", id: "st-grid" });
    r.appendChild(grid);
    if (st.loaded && !st.models.length) grid.appendChild(el("p", { class: "pm-dim" }, "No models found. Try another word."));
    for (const m of st.models) grid.appendChild(card(m));
  }

  function card(m) {
    const key = (m.game || m.repo_id).toLowerCase();
    const icon = Object.entries(GAME_ICON).find(([k]) => key.includes(k));
    const have = st.installed.has(m.repo_id), busy = st.busy.has(m.repo_id);
    const btn = el("button", { type: "button", class: have ? "btn btn-secondary" : "btn btn--primary", disabled: have || busy,
      onclick: () => download(m.repo_id) }, have ? "✓ In ModelHub" : (busy ? "Downloading…" : "Download"));
    return el("article", { class: "st-card", "data-repo": m.repo_id },
      el("div", { class: "st-icon", "aria-hidden": "true" }, icon ? icon[1] : "🎮"),
      el("div", { class: "st-body" },
        el("h4", {}, m.title),
        el("p", { class: "st-game" }, [m.game, m.license].filter(Boolean).join(" · ")),
        m.summary ? el("p", { class: "st-sum" }, m.summary) : null,
        m.score ? el("span", { class: "st-score" }, "🏆 " + m.score) : null),
      el("div", { class: "st-actions" }, btn,
        el("button", { type: "button", class: "st-link", onclick: () => openPage(m.page) }, "Model page")));
  }

  async function search(query) {
    msg("Searching…");
    try {
      const [res, inst] = await Promise.all([
        api("POST", "/premium/store/search", { query: query || "" }),
        api("GET", "/premium/store/installed"),
      ]);
      st.models = res.models || [];
      st.installed = new Set((inst.models || []).map((m) => m.repo_id));
      st.loaded = true;
      render();
      msg(st.models.length ? `${st.models.length} model${st.models.length === 1 ? "" : "s"} ready to download.` : "");
      const q = $("st-q"); if (q) q.value = query || "";
    } catch (e) { msg(errText(e), true); }
  }

  async function download(repo) {
    st.busy.add(repo); render();
    msg("Downloading and checking " + repo + "…");
    try {
      const out = await api("POST", "/premium/store/download", { repo_id: repo });
      st.installed.add(repo);
      msg(out.already_installed ? "Already in ModelHub." : "Added to ModelHub as testing. Open ModelHub to try it.");
    } catch (e) { msg(errText(e), true); }
    st.busy.delete(repo); render();
  }

  function init() {
    const panel = $("store-panel"); if (!panel) return;
    panel.addEventListener("toggle", () => { if (panel.open && !st.loaded) { render(); search(""); } });
  }
  window.storeUI = { search };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
