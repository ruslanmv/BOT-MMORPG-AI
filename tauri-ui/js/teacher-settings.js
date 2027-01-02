/* Settings -> AI Teacher (Premium AutoTeach only).
 *
 * Three choices: Built-in (offline, default), On this PC (OllaBridge Local with
 * your own vision model) and Online (OllaBridge Cloud, the same pairing as the
 * chat). Every field starts with a default, so most people only pick a card. Only non-secret preferences are saved (route + model ids); keys
 * stay in the sidecar. Tests use one synthetic image through the existing
 * gateway preflight; a Cloud test needs an explicit tick first. Saving never
 * starts any cloud activity, and AutoTeach still asks for consent per plan.
 * DOM built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const st = {
    loaded: false, prefs: null, local: null, route: "none", localModel: "", cloudModel: "",
    localModels: null, localMsg: "", localOk: null, testing: false,
    account: null, signin: null, signinTimer: null, cloud: null, cloudMsg: "", cloudOk: null,
    cloudTestConsent: false, dirty: false, more: false,
  };

  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const o = JSON.parse(s); const d = o.detail || o; if (typeof d === "string") return d; if (d && d.error) return String(d.error); if (d && d.errors) return d.errors.join(" • "); return s; } catch (_) { return s; }
  }
  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.appendChild(typeof kid === "string" ? document.createTextNode(kid) : kid);
    return n;
  }
  function openExternal(url) {
    const shell = window.__TAURI__ && window.__TAURI__.shell;
    if (shell && shell.open) shell.open(url).catch(() => window.open(url, "_blank", "noopener"));
    else window.open(url, "_blank", "noopener");
  }

  const ROUTES = [
    ["none", "⭐ Built-in", "Best to start · nothing to set up"],
    ["ollabridge_local", "🏠 On this PC", "Your own AI with OllaBridge"],
    ["ollabridge_cloud", "☁️ Online", "OllaBridge, paired once"],
  ];
  const LOCAL_URL = "http://localhost:11435/v1"; // OllaBridge's own default, shown even before the sidecar answers
  // Names that vision models usually have. Only used to suggest one: the test decides.
  const SEES = /(^|[^a-z])(vl|vision|llava|moondream|minicpm-v|pixtral|gemma3)|vision|-vl|vl:/i;

  function render() {
    const r = $("tt-root"); if (!r) return;
    r.replaceChildren();
    if (!st.loaded) { r.appendChild(h("p", { class: "tt-status" }, "Loading…")); return; }
    const group = h("div", { class: "tt-routes", role: "radiogroup", "aria-label": "AI Teacher" },
      ROUTES.map(([id, name, sub]) => h("button", { type: "button", role: "radio", class: "tt-route" + (st.route === id ? " selected" : ""), "aria-checked": st.route === id ? "true" : "false", tabindex: st.route === id ? "0" : "-1", "data-route": id,
        onclick: () => { if (st.route !== id) { st.route = id; st.dirty = true; render(); load(); } } },
        h("strong", {}, name), h("span", {}, sub))));
    group.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
      const items = [...group.querySelectorAll('[role="radio"]')]; const i = items.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault(); const n = items[(i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]; n.focus(); n.click();
      setTimeout(() => r.querySelector(`[data-route="${n.dataset.route}"]`)?.focus(), 0);
    });
    r.appendChild(group);
    if (st.route === "none") r.appendChild(h("div", { class: "tt-box" },
      h("p", { class: "tt-status ok" }, "✓ Ready. Your AI learns on this PC from your own recordings. No account and no internet.")));
    if (st.route === "ollabridge_local") r.appendChild(localBox());
    if (st.route === "ollabridge_cloud") r.appendChild(cloudBox());
  }

  // What the chosen card needs: the account and its models, or the models on this PC.
  function load() {
    if (st.route === "ollabridge_cloud") loadCloud();
    if (st.route === "ollabridge_local" && !st.localModels && !st.testing) discoverLocal();
  }

  // ------------------------------------------------------------ local
  function localBox() {
    const list = st.localModels || [];
    const box = h("div", { class: "tt-box" });
    box.appendChild(h("label", { for: "tt-local-model" }, "AI model that can see pictures"));
    const sel = h("select", { id: "tt-local-model", disabled: !list.length && !st.localModel, onchange: (e) => { st.localModel = e.target.value; st.localOk = null; st.localMsg = ""; st.dirty = true; render(); } },
      list.length || st.localModel ? null : h("option", { value: "" }, st.testing ? "Looking for OllaBridge…" : "Start OllaBridge, then press Try again"),
      st.localModel && !list.some((m) => m.id === st.localModel) ? h("option", { value: st.localModel, selected: true }, st.localModel) : null,
      list.map((m) => h("option", { value: m.id, selected: m.id === st.localModel }, m.name + (SEES.test(m.id) ? " 👁" : ""))));
    box.appendChild(sel);
    box.appendChild(h("div", { class: "tt-row" },
      h("button", { type: "button", id: "tt-local-test", class: "pm-btn pm-btn--primary", onclick: () => (st.localModel && st.localModels ? testVision("local") : discoverLocal()), disabled: st.testing }, st.testing ? "Please wait…" : st.localModel && st.localModels ? "Test it" : "Try again")));
    box.appendChild(h("p", { class: "tt-status" + (st.localOk === true ? " ok" : st.localOk === false ? " bad" : ""), role: "status" },
      st.localMsg || "Press “Test it”: the AI gets one made-up picture to look at."));
    box.appendChild(h("details", { class: "ap-more", open: st.more, ontoggle: (e) => { st.more = e.target.open; } }, h("summary", {}, "More options"),
      h("label", { for: "tt-endpoint" }, "Address"),
      h("input", { id: "tt-endpoint", type: "text", value: (st.local && st.local.base_url) || LOCAL_URL, readonly: true }),
      h("button", { type: "button", class: "pm-link", onclick: discoverLocal, disabled: st.testing }, "Look for models again")));
    return box;
  }

  async function discoverLocal() {
    st.testing = true; st.localMsg = "Looking for OllaBridge on this PC…"; st.localOk = null; render();
    try {
      const r = await api("POST", "/premium/teacher/local/models");
      st.localModels = r.models || []; st.localMsg = st.localModels.length ? "" : "OllaBridge runs, but it has no AI model yet. Add one in OllaBridge, for example with Ollama.";
      if (!st.localModel && st.localModels.length) { st.localModel = (st.localModels.find((m) => SEES.test(m.id)) || st.localModels[0]).id; st.dirty = true; }
    } catch (e) { st.localModels = null; st.localOk = false; st.localMsg = errText(e) + " Or choose Built-in: it always works."; }
    st.testing = false; render();
  }

  async function testVision(route) {
    const model = route === "local" ? st.localModel : st.cloudModel;
    if (route === "cloud" && !st.cloudTestConsent) return;
    st.testing = true;
    if (route === "local") st.localMsg = "Showing the AI one made-up picture…"; else st.cloudMsg = "Showing the AI one made-up picture…";
    render();
    let ok = false, msg = "";
    try {
      const r = await api("POST", "/premium/gateway/preflight", { route, model, cloud_consent: route === "cloud" ? st.cloudTestConsent : false });
      const p = r.preflight || {};
      ok = !!r.ok && p.image_input === "verified";
      msg = r.ok ? (p.image_input === "verified" ? `✅ It works! This AI can see pictures. (${p.served_model || model})` : "Connected, but this AI could not read the picture. Choose another model.") : "Not ready: " + (p.blockers || []).join(" • ");
    } catch (e) { msg = errText(e); }
    if (route === "local") { st.localOk = ok; st.localMsg = msg; } else { st.cloudOk = ok; st.cloudMsg = msg; st.cloudTestConsent = false; }
    st.testing = false; render();
  }

  // ------------------------------------------------------------ cloud
  function cloudBox() {
    const a = st.account;
    const box = h("div", { class: "tt-box" });
    if (!a) { box.appendChild(h("p", { class: "tt-status" }, "Checking your account…")); return box; }
    if (st.signin) {
      box.appendChild(h("p", { class: "tt-status" }, "Approve on app.ollabridge.com with this code:"));
      box.appendChild(h("div", { class: "tt-code" }, st.signin.user_code));
      box.appendChild(h("div", { class: "tt-row" },
        h("button", { type: "button", class: "pm-btn", onclick: () => openExternal(st.signin.verification_url) }, "Open the page again"),
        h("button", { type: "button", class: "pm-btn", onclick: cancelSignIn }, "Cancel")));
      return box;
    }
    if (!a.signed_in && !a.env_key) {
      // One pairing for the chat and for this page: whoever pairs in AI Provider is already connected here.
      const code = h("input", { id: "tt-pair-code", type: "text", maxlength: "9", placeholder: "ABCD-1234", autocomplete: "off" });
      box.appendChild(h("label", { for: "tt-pair-code" }, "Pair this PC once. The chat uses the same pairing."));
      box.appendChild(h("div", { class: "tt-row tt-pair" }, code,
        h("button", { type: "button", class: "pm-btn pm-btn--primary", onclick: () => pairWithCode(code.value) }, "Pair")));
      box.appendChild(h("p", { class: "tt-status" + (st.cloudMsg ? " bad" : ""), role: "status" }, st.cloudMsg || "Get the code on app.ollabridge.com: sign in and choose “Pair a device”."));
      box.appendChild(h("div", { class: "tt-row" },
        h("button", { type: "button", class: "pm-btn", onclick: () => openExternal("https://app.ollabridge.com") }, "Get a code"),
        h("button", { type: "button", class: "pm-link", onclick: signIn }, "No code? Sign in on the website")));
      return box;
    }
    box.appendChild(h("div", { class: "ap-paired" },
      h("div", {}, h("strong", {}, "✅ Paired — no code needed"), a.device_id ? h("small", {}, "Device " + a.device_id) : null),
      a.env_key ? null : h("button", { type: "button", class: "pm-btn", onclick: signOut }, "Unpair")));
    const models = st.cloud || [];
    if (!st.cloud) box.appendChild(h("p", { class: "tt-status" }, st.cloudMsg || "Loading the AI models…"));
    else {
      const free = models.filter((m) => m.selectable);
      box.appendChild(h("label", { for: "tt-cloud-model" }, "AI model that can see pictures"));
      box.appendChild(h("select", { id: "tt-cloud-model", disabled: !free.length, onchange: (e) => { st.cloudModel = e.target.value; st.cloudOk = null; st.cloudMsg = ""; st.dirty = true; render(); } },
        free.length ? null : h("option", { value: "" }, "No free model right now"),
        free.map((m) => h("option", { value: m.id, selected: m.id === st.cloudModel }, m.name + " · free" + (m.vision_checked ? " 👁" : "")))));
      if (models.length > free.length) box.appendChild(h("p", { class: "tt-status" }, "Only free models are shown, so this never costs you money."));
    }
    box.appendChild(h("label", { class: "tt-consent" },
      h("input", { type: "checkbox", checked: st.cloudTestConsent, onchange: (e) => { st.cloudTestConsent = e.target.checked; render(); } }),
      " OK to send one made-up test picture (not from your game)."));
    box.appendChild(h("div", { class: "tt-row" },
      h("button", { type: "button", class: "pm-btn pm-btn--primary", disabled: st.testing || !st.cloudModel || !st.cloudTestConsent, onclick: () => testVision("cloud") }, st.testing ? "Please wait…" : "Test it")));
    if (st.cloudMsg && st.cloud) box.appendChild(h("p", { class: "tt-status" + (st.cloudOk === true ? " ok" : st.cloudOk === false ? " bad" : ""), role: "status" }, st.cloudMsg));
    box.appendChild(h("p", { class: "tt-status" }, "🔒 Pictures of your game are sent only after you say OK to each plan."));
    return box;
  }

  async function loadCloud() {
    try { st.account = await api("GET", "/premium/ollabridge/account"); } catch (_) { st.account = { signed_in: false }; }
    if (st.account.signed_in || st.account.env_key) {
      try { const r = await api("GET", "/premium/ollabridge/models"); st.cloud = r.models || []; st.cloudMsg = ""; suggestCloud(); }
      catch (e) { st.cloud = null; st.cloudMsg = errText(e) + " Try again, or choose another teacher."; }
    }
    render();
  }
  // Start with a free model, one already seen reading pictures if there is one. A saved choice that is no longer free is replaced.
  function suggestCloud() {
    const free = st.cloud.filter((m) => m.selectable);
    if (free.some((m) => m.id === st.cloudModel)) return;
    st.cloudModel = ((free.find((m) => m.vision_checked) || free[0]) || { id: "" }).id; st.dirty = true;
  }
  async function signIn() {
    try {
      st.signin = await api("POST", "/premium/ollabridge/signin");
      openExternal(st.signin.verification_url);
      clearInterval(st.signinTimer); st.signinTimer = setInterval(pollSignIn, 2000);
    } catch (e) { st.cloudMsg = "Sign-in could not start: " + errText(e); }
    render();
  }
  async function pollSignIn() {
    if (!st.signin) { clearInterval(st.signinTimer); return; }
    try {
      const r = await api("GET", "/premium/ollabridge/signin");
      if (r.state === "pending") return;
      clearInterval(st.signinTimer); st.signin = null;
      if (r.state === "approved") { await loadCloud(); return; }
      st.cloudMsg = r.state === "expired" ? "The code expired. Press Connect account again." : "";
    } catch (e) { clearInterval(st.signinTimer); st.signin = null; st.cloudMsg = errText(e); }
    render();
  }
  async function pairWithCode(value) {
    try {
      await api("POST", "/premium/ollabridge/pair", { code: String(value || "").trim() });
      st.cloudMsg = ""; await loadCloud(); return;
    } catch (e) { st.cloudMsg = "Pairing did not work: " + errText(e) + " Check the code (it expires after 10 minutes)."; }
    render();
  }
  function cancelSignIn() { clearInterval(st.signinTimer); st.signin = null; render(); }
  async function signOut() {
    try { st.account = await api("DELETE", "/premium/ollabridge/account"); } catch (e) { st.cloudMsg = errText(e); }
    st.cloud = null; st.cloudModel = ""; st.cloudOk = null; render();
  }

  // ------------------------------------------------------------ save / open
  // Called by the one Save button of the Settings window (js/aiprovider.js).
  async function save() {
    if (!st.prefs) throw new Error("The app is still starting. Try again in a moment.");
    try {
      const r = await api("POST", "/premium/teacher/settings", { route: st.route, local_model: st.localModel, cloud_model: st.cloudModel });
      st.prefs = r.prefs; st.dirty = false;
      window.dispatchEvent(new CustomEvent("teacher-prefs-changed", { detail: r.prefs }));
    } catch (e) { throw new Error("Could not save: " + errText(e)); }
  }

  async function open() {
    if (!st.dirty) {
      try {
        const r = await api("GET", "/premium/teacher/settings");
        st.prefs = r.prefs; st.local = r.local;
        st.route = r.prefs.route; st.localModel = r.prefs.local_model; st.cloudModel = r.prefs.cloud_model;
      } catch (e) { st.prefs = null; st.local = null; }
    }
    st.loaded = true; st.cloudMsg = "";
    render(); load();
  }

  window.teacherSettings = { open, save, changed: () => st.dirty, reset: () => { st.dirty = false; } };
})();
