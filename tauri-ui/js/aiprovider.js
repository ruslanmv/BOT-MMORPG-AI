/* Settings -> AI Provider: which AI answers in the chat.
 *
 * OllaBridge is the default: "Online" is paired once with a short code, "On this PC" needs nothing but OllaBridge
 * running. Google Gemini (or OpenAI) is the second choice, with the player's own key. One question per screen; the
 * technical fields sit under "More options". The layout follows the OllaBridge card of 3D-Avatar-Chatbot.
 * Text is added with textContent only; the device token never reaches this page.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const PAIR_PAGE = "https://app.ollabridge.com";
  const LOCAL_URL = "http://localhost:11435/v1";
  const BRIDGE = ["ollabridge_cloud", "ollabridge"];
  const CARDS = [
    ["ollabridge", "🌉", "OllaBridge", "Best choice · no key needed"],
    ["gemini", "✨", "Google Gemini", "With your own key"],
    ["openai", "💬", "OpenAI", "With your own key"],
  ];
  const KEY_PAGE = { gemini: "https://aistudio.google.com/apikey", openai: "https://platform.openai.com/api-keys" };
  const st = {
    config: {}, provider: "ollabridge_cloud", bridge: "ollabridge_cloud", model: "", keys: {}, models: null, asked: "",
    note: "", noteKind: "", test: "", testKind: "", busy: "", dirty: false, more: false, code: "", models_of: {},
  };
  const isBridge = () => BRIDGE.includes(st.provider);
  const paired = () => !!st.config.ollabridge_signed_in;

  async function call(name, args) {
    const t = window.__TAURI__, run = t && (t.invoke || (t.tauri && t.tauri.invoke));
    if (!run) throw new Error("Open the desktop app to use this.");
    return run(name, args || {});
  }
  const plain = (e) => String((e && e.message) || e).replace(/^Error:\s*/, "").slice(0, 300);

  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    kids.flat().forEach((c) => { if (c) n.append(c); });
    return n;
  }
  function openPage(url) {
    const shell = window.__TAURI__ && window.__TAURI__.shell;
    if (shell && shell.open) shell.open(url).catch(() => window.open(url, "_blank", "noopener"));
    else window.open(url, "_blank", "noopener");
  }

  function choose(provider) {
    if (provider === st.provider) return;
    if (isBridge()) st.models_of[st.provider] = st.model; // each place has its own models: never ask the PC for an online one
    st.provider = provider;
    if (isBridge()) { st.bridge = provider; st.model = st.models_of[provider] || ""; }
    st.dirty = true; footer(); st.models = null; st.asked = ""; st.note = st.test = "";
    render(); fetchModels();
  }

  // ------------------------------------------------------------ the picture
  function render() {
    const root = $("ap-root"); if (!root) return;
    const at = document.activeElement && root.contains(document.activeElement) ? document.activeElement.id : "";
    const now = isBridge() ? "ollabridge" : st.provider;
    root.replaceChildren(
      h("div", { class: "ap-cards", role: "radiogroup", "aria-label": "AI" }, CARDS.map(([id, icon, name, sub]) =>
        h("button", { type: "button", role: "radio", id: "ap-card-" + id, class: "ap-card" + (now === id ? " on" : ""), "aria-checked": now === id ? "true" : "false",
          onclick: () => choose(id === "ollabridge" ? st.bridge : id) },
        h("span", { class: "ap-icon", "aria-hidden": "true" }, icon), h("strong", {}, name), h("small", {}, sub)))),
      isBridge() ? bridgeBox() : keyBox());
    if (at && $(at)) $(at).focus();
  }

  function bridgeBox() {
    const online = st.provider === "ollabridge_cloud";
    const seg = h("div", { class: "ap-seg", role: "radiogroup", "aria-label": "Where the AI runs" },
      [["ollabridge_cloud", "☁️ Online"], ["ollabridge", "🏠 On this PC"]].map(([id, name]) =>
        h("button", { type: "button", role: "radio", id: "ap-" + id, class: st.provider === id ? "on" : "", "aria-checked": st.provider === id ? "true" : "false", onclick: () => choose(id) }, name)));
    const box = h("div", { class: "ap-box" }, seg);
    if (online) box.append(paired() ? pairedRow() : pairRow());
    else box.append(h("p", { class: "ap-text" }, "Free and private: the AI runs on your own PC. Start OllaBridge, then press Test."));
    if (!online || paired()) box.append(modelRow(), testRow());
    box.append(moreBox(online));
    return box;
  }

  function pairRow() {
    const code = h("input", { type: "text", class: "form-input", id: "settings-pair-code", maxlength: "9", placeholder: "ABCD-1234", autocomplete: "off", value: st.code, "aria-label": "Pairing code",
      oninput: (e) => { st.code = e.target.value; }, onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); pair(); } } });
    return h("div", { class: "ap-steps" },
      h("div", { class: "ap-step" }, h("b", {}, "1"), h("span", {}, "Get a code: sign in and choose “Pair a device”."),
        h("button", { type: "button", class: "btn btn-secondary", id: "ap-get-code", onclick: () => openPage(PAIR_PAGE) }, "Get a code")),
      h("div", { class: "ap-step" }, h("b", {}, "2"), code,
        h("button", { type: "button", class: "btn", id: "btn-settings-pair", disabled: st.busy === "pair", onclick: pair }, st.busy === "pair" ? "Pairing…" : "Pair")),
      message("settings-pair-status", st.note || "You do this only once.", st.noteKind));
  }

  function pairedRow() {
    const id = st.config.ollabridge_device_id;
    return h("div", {}, h("div", { class: "ap-paired" },
      h("div", {}, h("strong", {}, "✅ Paired — no code needed"), id ? h("small", {}, "Device " + id) : null),
      h("button", { type: "button", class: "btn btn-secondary", id: "btn-settings-unpair", disabled: st.busy === "pair", onclick: unpair }, "Unpair")),
    st.note ? message("settings-pair-status", st.note, st.noteKind) : null);
  }

  function modelRow() {
    const list = st.models || [];
    const sel = h("select", { class: "form-select", id: "settings-ob-model", onchange: (e) => { st.model = e.target.value; st.dirty = true; st.test = ""; render(); } },
      h("option", { value: "" }, "Automatic (best for most people)"),
      list.map((m) => h("option", { value: m.id, disabled: !m.available }, m.name + (m.note ? " — " + m.note : "") + (m.available ? "" : " · not ready"))));
    if (st.model && !list.some((m) => m.id === st.model)) sel.append(h("option", { value: st.model }, st.model));
    sel.value = st.model;
    return h("div", {}, h("label", { class: "form-label", for: "settings-ob-model" }, "AI model"),
      h("div", { class: "ap-row" }, sel, h("button", { type: "button", class: "btn btn-secondary", id: "btn-settings-ob-models", disabled: st.busy === "models", onclick: () => fetchModels(true) }, st.busy === "models" ? "Looking…" : "🔄 Fetch models")));
  }

  function testRow() {
    return h("div", {}, h("button", { type: "button", class: "btn btn-secondary ap-wide", id: "btn-settings-test", disabled: st.busy === "test", onclick: test }, st.busy === "test" ? "Asking the AI…" : "🔌 Test connection"),
      message("settings-test-status", st.test, st.testKind));
  }

  function keyBox() {
    const p = st.provider, name = CARDS.find((c) => c[0] === p)[2];
    return h("div", { class: "ap-box" },
      h("div", { class: "ap-step" }, h("b", {}, "1"), h("span", {}, "Get your key from " + name + "."),
        h("button", { type: "button", class: "btn btn-secondary", onclick: () => openPage(KEY_PAGE[p]) }, "Get a key")),
      h("div", { class: "ap-step" }, h("b", {}, "2"), keyInput(p, "Paste your key here")),
      h("p", { class: "ap-text" }, "Your key stays on this PC. Never show it to anyone."), testRow());
  }

  function keyInput(p, hint) {
    return h("input", { type: "password", class: "form-input", id: "settings-api-key", placeholder: hint, value: st.keys[p] || "", autocomplete: "off", "aria-label": "API key",
      oninput: (e) => { st.keys[p] = e.target.value.trim(); st.dirty = true; } });
  }

  // Everything a beginner never needs, with its default value already filled in.
  function moreBox(online) {
    const url = online ? PAIR_PAGE : st.config.ollabridge_local_url || LOCAL_URL;
    return h("details", { class: "ap-more", open: st.more, ontoggle: (e) => { st.more = e.target.open; } },
      h("summary", {}, "More options"),
      h("label", { class: "form-label", for: "ap-url" }, "Address"),
      h("input", { type: "text", class: "form-input", id: "ap-url", value: url, readonly: true }),
      online ? [h("label", { class: "form-label", for: "settings-api-key" }, "API key (only if you don't want to pair)"), keyInput("ollabridge_cloud", "Leave empty")] : null);
  }
  const message = (id, text, kind) => h("p", { class: "ap-msg " + (kind || ""), id, role: "status", "aria-live": "polite" }, text);

  // ------------------------------------------------------------ what the buttons do
  async function fetchModels(pressed) {
    const p = st.provider;
    if (!isBridge() || (p === "ollabridge_cloud" && !paired() && !st.keys[p])) return;
    if (!pressed && st.asked === p) return;
    st.asked = p; st.busy = "models"; render();
    let list = null, why = "";
    try { list = await call("ollabridge_models", { provider: p, apiKey: st.keys[p] || null }); } catch (e) { why = plain(e); }
    if (p !== st.provider) return; // the player has moved on
    st.models = list; st.busy = "";
    if (pressed || why) { st.test = why || (list.length ? `${list.length} models found.` : "No models yet."); st.testKind = why ? "bad" : "ok"; }
    render();
  }

  async function pair() {
    const code = st.code.trim();
    if (code.replace(/[^a-z0-9]/gi, "").length !== 8) { st.note = "The code has 8 letters and numbers, like ABCD-1234."; st.noteKind = "bad"; render(); return; }
    st.busy = "pair"; render();
    try {
      const r = await call("ollabridge_pair", { code });
      Object.assign(st.config, { ollabridge_signed_in: true, ollabridge_device_id: (r && r.device_id) || "", ollabridge_cloud_key: "" });
      st.keys.ollabridge_cloud = ""; st.code = ""; st.asked = "";
      await call("save_configuration", { provider: "ollabridge_cloud", apiKey: "" }); // paired means chosen: nothing else to press
      st.config.provider = "ollabridge_cloud"; st.note = "Ready! You can chat with your robot now."; st.noteKind = "ok";
    } catch (e) { st.note = plain(e); st.noteKind = "bad"; }
    st.busy = ""; render(); fetchModels();
  }

  async function unpair() {
    st.busy = "pair"; render();
    try {
      await call("ollabridge_unpair");
      Object.assign(st.config, await call("get_ai_config")); // a key set by the system can still be there
      st.keys.ollabridge_cloud = ""; st.models = null; st.asked = ""; st.test = "";
      st.note = "Unpaired on this PC. Enter a new code to pair again."; st.noteKind = "";
    } catch (e) { st.note = plain(e); st.noteKind = "bad"; }
    st.busy = ""; render();
  }

  async function test() {
    const p = st.provider;
    st.busy = "test"; st.test = ""; render();
    try {
      const r = await call("ai_test", { provider: p, model: isBridge() ? st.model : null, apiKey: st.keys[p] || null });
      st.test = "✅ It works! The AI says: " + r.text + (r.served ? " (" + r.served + ")" : ""); st.testKind = "ok";
    } catch (e) { st.test = plain(e); st.testKind = "bad"; }
    st.busy = ""; render();
  }

  async function open() {
    if (window.teacherSettings) window.teacherSettings.reset(); // Settings closed without Save: start again from what is saved
    try { st.config = (await call("get_ai_config")) || {}; } catch (_) { st.config = {}; }
    const c = st.config;
    st.provider = ["ollabridge", "ollabridge_cloud", "gemini", "openai"].includes(c.provider) ? c.provider : "ollabridge_cloud";
    if (isBridge()) st.bridge = st.provider;
    st.keys = { gemini: c.gemini_key || "", openai: c.openai_key || "", ollabridge_cloud: c.ollabridge_cloud_key || "" };
    st.model = c.ollabridge_model || "";
    Object.assign(st, { models: null, asked: "", note: "", test: "", busy: "", dirty: false, code: "", models_of: {} });
    footer(); render(); fetchModels();
  }

  async function save() {
    const p = st.provider;
    if (!isBridge() && !st.keys[p]) throw new Error("Paste your key first, or choose OllaBridge.");
    await call("save_configuration", { provider: p, apiKey: st.keys[p] || "" });
    if (isBridge()) await call("save_ollabridge_model", { model: st.model });
    st.dirty = false; st.config.provider = p;
  }

  // ------------------------------------------------------------ the one Save button of the Settings window
  function footer(problem) {
    const note = $("settings-footer-hint"); if (!note) return;
    note.textContent = problem || "Changes save when you click “Save”."; note.classList.toggle("bad", !!problem);
  }

  async function saveSettings() {
    const btn = $("btn-save-settings");
    const tab = document.querySelector(".settings-rail-btn.active")?.dataset.settingsTab;
    const teacher = window.teacherSettings;
    btn.disabled = true;
    try {
      if (st.dirty || tab === "ai-provider") await save();
      if (teacher && (teacher.changed() || tab === "ai-teacher")) await teacher.save();
      btn.textContent = "Saved ✓";
      footer();
      setTimeout(() => { btn.textContent = "Save"; btn.disabled = false; $("settings-modal-overlay").classList.remove("open"); }, 700);
    } catch (e) { btn.disabled = false; footer(plain(e)); }
  }

  window.loadSettingsIntoModal = open;
  window.saveSettings = saveSettings;
  window.aiProvider = { open };
})();
