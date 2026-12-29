/* Settings -> AI Teacher (Premium AutoTeach only).
 *
 * Three choices: Built-in learning (offline, default), OllaBridge Local (your
 * own vision model on this PC) and OllaBridge Cloud (optional hosted routes for
 * your account). Only non-secret preferences are saved (route + model ids); keys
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
    cloudTestConsent: false, saved: "", busy: false,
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
    ["none", "Built-in learning", "Offline · No account required"],
    ["ollabridge_local", "OllaBridge Local", "Your own vision AI on this PC"],
    ["ollabridge_cloud", "OllaBridge Cloud", "Optional hosted AI with your account"],
  ];

  function render() {
    const r = $("tt-root"); if (!r) return;
    r.replaceChildren();
    if (!st.loaded) { r.appendChild(h("p", { class: "tt-status" }, "Loading…")); return; }
    const group = h("div", { class: "tt-routes", role: "radiogroup", "aria-label": "AI Teacher" },
      ROUTES.map(([id, name, sub]) => h("button", { type: "button", role: "radio", class: "tt-route" + (st.route === id ? " selected" : ""), "aria-checked": st.route === id ? "true" : "false", tabindex: st.route === id ? "0" : "-1", "data-route": id,
        onclick: () => { if (st.route !== id) { st.route = id; st.saved = ""; if (id === "ollabridge_cloud") loadCloud(); render(); } } },
        h("strong", {}, name), h("span", {}, sub))));
    group.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
      const items = [...group.querySelectorAll('[role="radio"]')]; const i = items.indexOf(document.activeElement); if (i < 0) return;
      e.preventDefault(); const n = items[(i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]; n.focus(); n.click();
      setTimeout(() => r.querySelector(`[data-route="${n.dataset.route}"]`)?.focus(), 0);
    });
    r.appendChild(group);
    if (st.route === "none") r.appendChild(h("div", { class: "tt-box" }, h("h4", {}, "Built-in learning"),
      h("p", { class: "tt-status" }, "AutoTeach learns from the examples it collects on this PC. No external AI, no account, no internet.")));
    if (st.route === "ollabridge_local") r.appendChild(localBox());
    if (st.route === "ollabridge_cloud") r.appendChild(cloudBox());
    r.appendChild(h("p", { class: "tt-status" }, "Offline learning always stays available. AutoTeach never switches to the cloud by itself."));
    r.appendChild(h("div", { class: "tt-foot" },
      h("span", { class: "tt-status" + (st.saved ? " ok" : ""), role: "status", "aria-live": "polite" }, st.saved),
      h("button", { type: "button", class: "pm-btn pm-btn--primary", disabled: st.busy, onclick: save }, "Save preferences")));
  }

  // ------------------------------------------------------------ local
  function localBox() {
    const ep = st.local || {};
    const box = h("div", { class: "tt-box" }, h("h4", {}, "Local connection"));
    box.appendChild(h("label", { for: "tt-endpoint" }, "Endpoint"));
    box.appendChild(h("input", { id: "tt-endpoint", type: "text", value: ep.base_url || "", readonly: true, "aria-describedby": "tt-ep-hint" }));
    box.appendChild(h("p", { class: "tt-status", id: "tt-ep-hint" }, ep.source === "environment" ? "Set by BOTMMO_OLLABRIDGE_LOCAL_URL." : "Default OllaBridge Local address. Change it with BOTMMO_OLLABRIDGE_LOCAL_URL. It must be on this PC."));
    box.appendChild(h("label", { for: "tt-local-model" }, "Vision model"));
    const input = h("input", { id: "tt-local-model", type: "text", list: "tt-local-list", value: st.localModel, placeholder: "Type a model id (e.g. a Qwen-VL, LLaVA or Gemma 3 model) or press Discover",
      oninput: (e) => {
        st.localModel = e.target.value.trim(); st.localOk = null; st.localMsg = ""; st.saved = "";
        const b = $("tt-local-test"); if (b) b.disabled = st.testing || !st.localModel; // no re-render: keep focus
      } });
    box.appendChild(input);
    box.appendChild(h("datalist", { id: "tt-local-list" }, (st.localModels || []).map((m) => h("option", { value: m.id }, m.name))));
    if (st.localModels) box.appendChild(h("p", { class: "tt-status" }, st.localModels.length ? `${st.localModels.length} models found. Not every model can read pictures: test before you use it.` : "OllaBridge Local listed no models."));
    box.appendChild(h("div", { class: "tt-row" },
      h("button", { type: "button", class: "pm-btn", onclick: discoverLocal, disabled: st.testing }, "Discover models"),
      h("button", { type: "button", id: "tt-local-test", class: "pm-btn pm-btn--primary", onclick: () => testVision("local"), disabled: st.testing || !st.localModel }, st.testing ? "Testing…" : "Test connection & vision")));
    box.appendChild(h("p", { class: "tt-status" + (st.localOk === true ? " ok" : st.localOk === false ? " bad" : ""), role: "status" },
      st.localMsg || "Connection not tested · Image input not tested"));
    return box;
  }

  async function discoverLocal() {
    st.testing = true; st.localMsg = "Looking for models…"; render();
    try { const r = await api("POST", "/premium/teacher/local/models"); st.localModels = r.models || []; st.localMsg = "Connected to OllaBridge Local · image input not tested"; st.localOk = null; }
    catch (e) { st.localModels = null; st.localOk = false; st.localMsg = errText(e) + " You can still choose Built-in learning."; }
    st.testing = false; render();
  }

  async function testVision(route) {
    const model = route === "local" ? st.localModel : st.cloudModel;
    if (route === "cloud" && !st.cloudTestConsent) return;
    st.testing = true;
    if (route === "local") st.localMsg = "Testing with one synthetic picture…"; else st.cloudMsg = "Testing with one synthetic picture…";
    render();
    let ok = false, msg = "";
    try {
      const r = await api("POST", "/premium/gateway/preflight", { route, model, cloud_consent: route === "cloud" ? st.cloudTestConsent : false });
      const p = r.preflight || {};
      ok = !!r.ok && p.image_input === "verified";
      msg = r.ok ? (p.image_input === "verified" ? `Connected · reads pictures ✓ (${p.served_model || model})` : `Connected · image input ${p.image_input || "not verified"}`) : "Not ready: " + (p.blockers || []).join(" • ");
    } catch (e) { msg = errText(e); }
    if (route === "local") { st.localOk = ok; st.localMsg = msg; } else { st.cloudOk = ok; st.cloudMsg = msg; st.cloudTestConsent = false; }
    st.testing = false; render();
  }

  // ------------------------------------------------------------ cloud
  function cloudBox() {
    const a = st.account;
    const box = h("div", { class: "tt-box" }, h("h4", {}, "OllaBridge Cloud account"));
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
      box.appendChild(h("p", { class: "tt-status" }, "Connect to discover the hosted AI your account can use. Optional: everything else works without it."));
      box.appendChild(h("button", { type: "button", class: "pm-btn pm-btn--primary", onclick: signIn }, "Connect account"));
      // or: app.ollabridge.com → "Pair a device" shows a code; paste it here
      const code = h("input", { id: "tt-pair-code", type: "text", maxlength: "9", placeholder: "ABCD-1234", autocomplete: "off", "aria-label": "Pairing code from app.ollabridge.com" });
      box.appendChild(h("label", { for: "tt-pair-code" }, "Or paste a pairing code from app.ollabridge.com"));
      box.appendChild(h("div", { class: "tt-row" }, code,
        h("button", { type: "button", class: "pm-btn", onclick: () => pairWithCode(code.value) }, "Pair")));
      box.appendChild(h("label", { for: "tt-cloud-model" }, "Hosted service / vision model"));
      box.appendChild(h("select", { id: "tt-cloud-model", disabled: true }, h("option", {}, "Connect your account to discover options")));
      box.appendChild(h("p", { class: "tt-status" }, "Vision not tested · Cost not yet known"));
      box.appendChild(h("p", { class: "tt-status" }, "Sending game pictures to the cloud needs a separate OK for each plan."));
      return box;
    }
    box.appendChild(h("div", { class: "tt-row" },
      h("span", { class: "tt-status ok" }, a.env_key ? "Connected with BOTMMO_OLLABRIDGE_CLOUD_KEY" : `Connected${a.device_id ? " · this PC is " + a.device_id : ""}`),
      a.env_key ? null : h("button", { type: "button", class: "pm-link", onclick: signOut }, "Sign out")));
    box.appendChild(h("label", { for: "tt-cloud-model" }, "Hosted service / vision model"));
    const models = st.cloud || [];
    if (!st.cloud) box.appendChild(h("p", { class: "tt-status" }, st.cloudMsg || "Loading your account's services…"));
    else {
      const kinds = {};
      models.forEach((m) => { (kinds[m.kind === "route" ? "Hosted services (OllaBridge routes)" : "Models"] = kinds[m.kind === "route" ? "Hosted services (OllaBridge routes)" : "Models"] || []).push(m); });
      const sel = h("select", { id: "tt-cloud-model", onchange: (e) => { st.cloudModel = e.target.value; st.cloudOk = null; st.cloudMsg = ""; st.saved = ""; render(); } },
        h("option", { value: "" }, "Choose…"),
        Object.entries(kinds).map(([label, list]) => h("optgroup", { label }, list.map((m) => h("option", { value: m.id, disabled: !m.selectable, selected: m.id === st.cloudModel },
          `${m.name}${m.cost === "free" ? " · free" : ""}${m.vision_checked ? " · seen reading pictures" : ""}${m.selectable ? "" : " · " + m.reason}`)))));
      box.appendChild(sel);
      const m = models.find((x) => x.id === st.cloudModel);
      if (m) box.appendChild(h("p", { class: "tt-status" }, [m.description, m.status ? "status " + m.status : "", m.candidates ? `${m.candidates} providers behind it` : ""].filter(Boolean).join(" · ")));
      box.appendChild(h("p", { class: "tt-status" }, "OllaBridge doesn't report costs or plans, so only routes marked free can be used while AutoTeach spending is $0."));
    }
    box.appendChild(h("label", { class: "tt-consent" },
      h("input", { type: "checkbox", checked: st.cloudTestConsent, onchange: (e) => { st.cloudTestConsent = e.target.checked; render(); } }),
      " Send one synthetic test picture (not from your game) to OllaBridge Cloud for this test."));
    box.appendChild(h("div", { class: "tt-row" },
      h("button", { type: "button", class: "pm-btn pm-btn--primary", disabled: st.testing || !st.cloudModel || !st.cloudTestConsent, onclick: () => testVision("cloud") }, st.testing ? "Testing…" : "Test vision")));
    box.appendChild(h("p", { class: "tt-status" + (st.cloudOk === true ? " ok" : st.cloudOk === false ? " bad" : ""), role: "status" },
      st.cloudMsg || "Vision not tested. Signing in doesn't prove a model can read pictures."));
    box.appendChild(h("p", { class: "tt-status" }, "Sending game pictures to the cloud needs a separate OK for each plan."));
    return box;
  }

  async function loadCloud() {
    try { st.account = await api("GET", "/premium/ollabridge/account"); } catch (_) { st.account = { signed_in: false }; }
    if (st.account.signed_in || st.account.env_key) {
      try { const r = await api("GET", "/premium/ollabridge/models"); st.cloud = r.models || []; st.cloudMsg = ""; }
      catch (e) { st.cloud = null; st.cloudMsg = errText(e) + " Try again, or choose another teacher."; }
    }
    render();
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
  async function save() {
    st.busy = true; render();
    try {
      const r = await api("POST", "/premium/teacher/settings", { route: st.route, local_model: st.localModel, cloud_model: st.cloudModel });
      st.prefs = r.prefs; st.saved = "✓ Saved";
      window.dispatchEvent(new CustomEvent("teacher-prefs-changed", { detail: r.prefs }));
    } catch (e) { st.saved = ""; st.cloudMsg = st.localMsg = "Could not save: " + errText(e); }
    st.busy = false; render();
  }

  async function open() {
    try {
      const r = await api("GET", "/premium/teacher/settings");
      st.prefs = r.prefs; st.local = r.local;
      st.route = r.prefs.route; st.localModel = r.prefs.local_model; st.cloudModel = r.prefs.cloud_model;
    } catch (e) { st.prefs = null; st.local = null; }
    st.loaded = true; st.saved = "";
    if (st.route === "ollabridge_cloud") loadCloud();
    render();
  }

  window.teacherSettings = { open };
})();
