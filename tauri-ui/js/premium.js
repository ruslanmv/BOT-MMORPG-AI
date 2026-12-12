/**
 * Premium AutoTeach tab.
 *
 * Three-step wizard -> plan review -> approve (hash) -> job timeline.
 * Talks only to the sidecar's /premium/* routes through the Rust
 * `premium_api` command (method/path allowlisted in Rust). Nothing here
 * starts capture, sends input or activates a model. "Premium" is a feature
 * label; there is no billing.
 *
 * All server strings are inserted as text nodes, never parsed as HTML.
 */
(function () {
  "use strict";

  const PHASES = ["preflight", "collecting", "training", "evaluating", "improving", "exporting", "review_ready"];
  const TERMINAL = new Set(["review_ready", "rejected", "failed", "cancelled", "blocked"]);
  const CAP_LABEL = {
    video: "Video",
    audio: "Audio",
    observation_permitted: "Observation",
    human_action_telemetry: "Human action telemetry",
    simulator_interaction: "Simulator interaction",
    console_control: "Console control",
  };

  const state = {
    status: null,
    catalog: null,
    step: 0,
    sel: { platform_id: "", game_id: "", connector_id: "", task_id: "", mode: "", teacher_route: "", effort: "quick", teacher_model: "", cloud_consent: false, dataset_id: "", max_teacher_requests: 0, label_source: "genuine" },
    plan: null,
    planHash: "",
    session: null,
    job: null,
    pollTimer: null,
    error: "",
    // Optional OllaBridge account: adds Cloud teacher features, never required.
    account: null, signin: null, signinTimer: null, models: null,
  };

  // ------------------------------------------------------------------ api
  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    const res = await tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
    return res;
  }

  function errText(e) {
    const s = String((e && e.message) || e);
    try {
      const o = JSON.parse(s);
      const d = o.detail || o;
      if (d && d.errors) return d.errors.join(" • ");
      if (typeof d === "string") return d;
      if (d && d.error) return String(d.error);
      return s;
    } catch (_) {
      return s;
    }
  }

  // ------------------------------------------------------------------ dom
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
    }
    return el;
  }

  function root() {
    return document.getElementById("premium-root");
  }

  function render() {
    const r = root();
    if (!r) return;
    r.replaceChildren();
    if (state.error) r.appendChild(h("div", { class: "pm-alert", role: "alert" }, state.error));
    if (!state.status) {
      r.appendChild(h("p", { class: "pm-dim" }, "Connecting to the local engine…"));
      return;
    }
    if (!state.status.available) {
      r.appendChild(h("div", { class: "pm-alert" }, "Premium AutoTeach is not available in this install: ", state.status.reason || "unknown reason"));
      return;
    }
    if (state.job) return renderJob(r);
    r.appendChild(renderStepper());
    if (state.step === 0) r.appendChild(renderStepSource());
    else if (state.step === 1) r.appendChild(renderStepGoal());
    else r.appendChild(renderStepReview());
  }

  function renderStepper() {
    const labels = ["1 · Game & source", "2 · Goal, teacher & effort", "3 · Review & approve"];
    return h(
      "ol",
      { class: "pm-stepper", "aria-label": "AutoTeach steps" },
      labels.map((l, i) => h("li", { class: i === state.step ? "active" : i < state.step ? "done" : "", "aria-current": i === state.step ? "step" : null }, l))
    );
  }

  // ------------------------------------------------------------ step 1
  function connectorsFor(pid) {
    return state.catalog.connectors.filter((c) => c.platform_id === pid);
  }

  function gamesFor(pid) {
    return state.catalog.games.filter((g) => g.platforms[pid] || g.blocked_platforms[pid]);
  }

  function capBadges(conn) {
    return h(
      "ul",
      { class: "pm-caps" },
      Object.entries(conn.capabilities).map(([k, v]) =>
        h("li", { class: "pm-cap pm-cap--" + (v.allowed ? (v.state === "verified" ? "ok" : "declared") : "no"), title: v.evidence || "" }, (CAP_LABEL[k] || k) + ": " + (v.allowed ? v.state : v.state === "declared" ? "needs verification" : v.state))
      )
    );
  }

  function renderStepSource() {
    const s = state.sel;
    const box = h("section", { class: "pm-card" });
    box.appendChild(h("h3", {}, "Platform"));
    box.appendChild(
      h(
        "div",
        { class: "pm-choices", role: "radiogroup", "aria-label": "Platform" },
        state.catalog.platforms.map((p) =>
          h(
            "button",
            {
              type: "button",
              role: "radio",
              "aria-checked": s.platform_id === p.platform_id ? "true" : "false",
              class: "pm-choice" + (s.platform_id === p.platform_id ? " selected" : ""),
              onclick: () => {
                s.platform_id = p.platform_id;
                s.game_id = "";
                const cs = connectorsFor(p.platform_id);
                s.connector_id = cs.length === 1 ? cs[0].connector_id : "";
                render();
              },
            },
            p.name
          )
        )
      )
    );
    if (s.platform_id) {
      box.appendChild(h("h3", {}, "Game"));
      const sel = h("select", { "aria-label": "Game", onchange: (e) => { s.game_id = e.target.value; render(); } }, h("option", { value: "" }, "Choose a game…"));
      for (const g of gamesFor(s.platform_id)) {
        const blocked = g.blocked_platforms[s.platform_id];
        sel.appendChild(h("option", { value: g.game_id, disabled: !!blocked, selected: s.game_id === g.game_id }, g.name + (blocked ? " — unavailable" : "")));
      }
      box.appendChild(sel);
      for (const g of gamesFor(s.platform_id)) {
        if (g.blocked_platforms[s.platform_id]) box.appendChild(h("p", { class: "pm-dim" }, g.name + ": " + g.blocked_platforms[s.platform_id]));
      }
      const game = state.catalog.games.find((g) => g.game_id === s.game_id);
      if (game && game.notes) box.appendChild(h("p", { class: "pm-dim" }, game.notes));

      box.appendChild(h("h3", {}, "Capture source"));
      for (const c of connectorsFor(s.platform_id)) {
        box.appendChild(
          h(
            "label",
            { class: "pm-conn" + (s.connector_id === c.connector_id ? " selected" : "") },
            h("input", { type: "radio", name: "pm-conn", value: c.connector_id, checked: s.connector_id === c.connector_id, onchange: () => { s.connector_id = c.connector_id; render(); } }),
            h("strong", {}, c.name),
            h("ol", { class: "pm-setup" }, c.setup.map((x) => h("li", {}, x))),
            capBadges(c),
            h("ul", { class: "pm-dim pm-restrict" }, c.restrictions.map((x) => h("li", {}, x)))
          )
        );
      }
      const chosen = connectorsFor(s.platform_id).find((c) => c.connector_id === s.connector_id);
      if (chosen && chosen.source_kind === "uvc_capture") box.appendChild(captureCardNote());
    }
    box.appendChild(
      h("div", { class: "pm-nav" }, h("button", { class: "btn btn--primary", type: "button", disabled: !(s.platform_id && s.game_id && s.connector_id), onclick: () => { state.step = 1; render(); } }, "Next"))
    );
    return box;
  }

  // ------------------------------------------------------------ step 2
  function tasksFor(gid) {
    return Object.entries(state.catalog.tasks).filter(([, t]) => t.game_ids.includes(gid));
  }

  function renderStepGoal() {
    const s = state.sel;
    const game = state.catalog.games.find((g) => g.game_id === s.game_id);
    const box = h("section", { class: "pm-card" });
    box.appendChild(h("h3", {}, "Goal"));
    for (const [tid, t] of tasksFor(s.game_id)) {
      const mode = t.modes[0];
      const permitted = game.permitted_modes.includes(mode) && !game.prohibited_modes.includes(mode);
      box.appendChild(
        h(
          "label",
          { class: "pm-conn" + (s.task_id === tid ? " selected" : "") },
          h("input", {
            type: "radio",
            name: "pm-task",
            disabled: !permitted,
            checked: s.task_id === tid,
            onchange: () => {
              s.task_id = tid;
              s.mode = mode;
              s.teacher_route = mode === "simulator_teacher" ? "planner" : "none";
              render();
            },
          }),
          h("strong", {}, t.label),
          h("span", { class: "pm-dim" }, " (" + mode.replace(/_/g, " ") + (permitted ? "" : " — not permitted for this game") + ")")
        )
      );
    }
    if (s.task_id) {
      box.appendChild(h("h3", {}, "AI teacher"));
      const allowed = s.mode === "simulator_teacher" ? ["planner"] : ["none", "ollabridge_local", "ollabridge_cloud"];
      for (const t of state.catalog.teachers.filter((x) => allowed.includes(x.id))) {
        box.appendChild(
          h(
            "label",
            { class: "pm-conn" + (s.teacher_route === t.id ? " selected" : "") },
            h("input", { type: "radio", name: "pm-teacher", checked: s.teacher_route === t.id, onchange: () => { s.teacher_route = t.id; s.max_teacher_requests = t.id.startsWith("ollabridge") ? 20 : 0; render(); } }),
            h("strong", {}, t.label)
          )
        );
      }
      if (s.teacher_route === "ollabridge_cloud") box.appendChild(accountBox());
      if (s.teacher_route === "ollabridge_cloud" && state.models && state.models.length) {
        if (!s.teacher_model) s.teacher_model = state.modelsRecommended || state.models[0].id;
        box.appendChild(h("label", { class: "pm-field" }, "Teacher model (from your OllaBridge account) ",
          h("select", { onchange: (e) => { s.teacher_model = e.target.value; } },
            state.models.map((m) => h("option", { value: m.id, selected: m.id === s.teacher_model },
              m.name + (m.cost === "free" ? " · free" : m.cost === "may_cost" ? " · may use paid providers" : "") + (m.vision_checked ? " · reads images" : ""))))));
      } else if (s.teacher_route.startsWith("ollabridge")) {
        box.appendChild(h("label", { class: "pm-field" }, "Teacher model (explicit, as listed by OllaBridge) ", h("input", { type: "text", value: s.teacher_model, oninput: (e) => { s.teacher_model = e.target.value.trim(); } })));
        box.appendChild(h("button", { type: "button", class: "btn btn-secondary", onclick: gatewayCheck }, "Check gateway (synthetic image)"));
      }
      if (s.teacher_route === "ollabridge_cloud") {
        box.appendChild(h("label", { class: "pm-field" }, h("input", { type: "checkbox", checked: s.cloud_consent, onchange: (e) => { s.cloud_consent = e.target.checked; } }), " I consent to sending approved frames to my OllaBridge Cloud endpoint. Spending stays at $0."));
      }
      if (s.teacher_route.startsWith("ollabridge") && s.mode === "visual_only" && (s.platform_id === "research_sim" || s.dataset_id)) {
        box.appendChild(h("label", { class: "pm-field" },
          h("input", { type: "checkbox", checked: s.label_source === "teacher", onchange: (e) => { s.label_source = e.target.checked ? "teacher" : "genuine"; if (e.target.checked && s.max_teacher_requests < 100) s.max_teacher_requests = 100; render(); } }),
          s.platform_id === "research_sim"
            ? " Let the teacher label the training frames (AI-inferred labels; the student is still scored on the simulator's real labels). Uses up to "
            : " Let the teacher label the training frames (AI-inferred labels; the student is scored on your own labels). Uses up to ",
          h("input", { type: "number", min: "10", max: "500", value: s.max_teacher_requests, style: "width:5em", oninput: (e) => { s.max_teacher_requests = Math.max(1, Math.min(500, parseInt(e.target.value || "0", 10))); } }),
          " teacher requests."));
      } else if (s.label_source === "teacher") { s.label_source = "genuine"; }
      if (s.platform_id !== "research_sim") {
        box.appendChild(h("label", { class: "pm-field" }, "Approved dataset id ", h("input", { type: "text", value: s.dataset_id, oninput: (e) => { s.dataset_id = e.target.value.trim(); } })));
      }
      box.appendChild(h("h3", {}, "Training effort"));
      box.appendChild(
        h(
          "div",
          { class: "pm-choices", role: "radiogroup", "aria-label": "Effort" },
          Object.entries(state.catalog.efforts).map(([k, e]) =>
            h(
              "button",
              { type: "button", role: "radio", "aria-checked": s.effort === k ? "true" : "false", class: "pm-choice" + (s.effort === k ? " selected" : ""), onclick: () => { s.effort = k; render(); } },
              h("strong", {}, e.label),
              h("span", { class: "pm-dim" }, ` ≤${e.epochs} epochs · ≤${e.max_improvement_rounds} improve rounds · ≤${Math.round(e.max_wall_time_s / 60)} min`)
            )
          )
        )
      );
    }
    box.appendChild(
      h(
        "div",
        { class: "pm-nav" },
        h("button", { class: "btn btn-secondary", type: "button", onclick: () => { state.step = 0; render(); } }, "Back"),
        h("button", { class: "btn btn--primary", type: "button", disabled: !(s.task_id && s.teacher_route), onclick: proposePlan }, "Review plan")
      )
    );
    return box;
  }

  // ------------------------------------------------- capture card (from Settings)
  window.addEventListener("capture-selected", (e) => { state.capture = e.detail; render(); });
  // From "Label your own frames": train on that dataset with AI teacher labels.
  window.addEventListener("label-dataset-ready", (e) => {
    state.sel.dataset_id = e.detail.dataset_id;
    state.sel.label_source = "teacher";
    if (state.sel.max_teacher_requests < 100) state.sel.max_teacher_requests = 100;
    render();
    document.getElementById("premium-root")?.scrollIntoView({ behavior: "smooth" });
  });
  function captureCardNote() {
    if (state.capture === undefined) {
      state.capture = null;
      api("GET", "/premium/capture/selected").then((r) => { state.capture = r; render(); }).catch(() => { state.capture = { kind: "screen" }; render(); });
    }
    const c = state.capture;
    const openSettings = () => {
      document.getElementById("settings-modal-overlay")?.classList.add("open");
      if (typeof window.switchSettingsTab === "function") window.switchSettingsTab("capture");
      else document.querySelector('[data-settings-tab="capture"]')?.click();
    };
    const text = !c ? "Checking the capture card…"
      : c.kind === "uvc" ? `Capture card: ${c.name || "device " + c.device_index}`
      : "No capture card chosen yet.";
    return h("div", { class: "pm-account" + (c && c.kind === "uvc" ? " ok" : "") },
      h("strong", {}, text), " ",
      h("button", { type: "button", class: "btn btn-secondary", onclick: openSettings }, c && c.kind === "uvc" ? "Change in Settings" : "Choose in Settings"));
  }

  // ------------------------------------------------- optional OllaBridge account
  // Signing in is optional: the simulator teacher, offline training, evaluation
  // and export never need it. It only lets the OllaBridge Cloud teacher work
  // without environment variables and lists the account's models. The device
  // key stays in the sidecar (pair.json); this page only sees "signed in".
  function accountBox() {
    const a = state.account;
    if (!a) { loadAccount(); return h("div", { class: "pm-account" }, h("span", { class: "pm-dim" }, "Checking OllaBridge account…")); }
    if (a.env_key) return h("div", { class: "pm-account ok" }, h("strong", {}, "OllaBridge Cloud"), h("span", { class: "pm-dim" }, " · key from BOTMMO_OLLABRIDGE_CLOUD_KEY"));
    if (a.signed_in) {
      return h("div", { class: "pm-account ok" },
        h("strong", {}, "Signed in to OllaBridge"), h("span", { class: "pm-dim" }, ` · this PC is ${a.device_id || "linked"}`), " ",
        h("button", { type: "button", class: "btn btn-secondary", onclick: signOut }, "Sign out"));
    }
    if (state.signin) {
      return h("div", { class: "pm-account" },
        h("div", {}, h("strong", {}, "Approve on app.ollabridge.com · code ")), h("div", { class: "pm-code" }, state.signin.user_code),
        h("div", { class: "pm-dim" }, "Not logged in there? Log in, then type this code. "),
        h("button", { type: "button", class: "btn btn-secondary", onclick: () => openExternal(state.signin.verification_url) }, "Open the page again"), " ",
        h("button", { type: "button", class: "btn btn-secondary", onclick: cancelSignIn }, "Cancel"));
    }
    return h("div", { class: "pm-account" },
      h("strong", {}, "OllaBridge account (optional)"),
      h("div", { class: "pm-dim" }, "Sign in to use OllaBridge Cloud as the teacher without setting environment variables, and pick from your account's models. Everything else works without it."), " ",
      h("button", { type: "button", class: "btn btn--primary", onclick: signIn }, "Sign in with OllaBridge"));
  }
  async function loadAccount() {
    try { state.account = await api("GET", "/premium/ollabridge/account"); } catch (e) { state.account = { optional: true, signed_in: false }; }
    if (state.account.signed_in || state.account.env_key) loadModels(); else render();
  }
  async function loadModels() {
    try {
      const r = await api("GET", "/premium/ollabridge/models");
      state.models = r.models; state.modelsRecommended = r.recommended;
    } catch (e) { state.models = null; }
    render();
  }
  function openExternal(url) {
    const shell = window.__TAURI__ && window.__TAURI__.shell;
    if (shell && shell.open) shell.open(url).catch(() => window.open(url, "_blank", "noopener"));
    else window.open(url, "_blank", "noopener");
  }
  async function signIn() {
    try {
      state.signin = await api("POST", "/premium/ollabridge/signin");
      openExternal(state.signin.verification_url);
      clearInterval(state.signinTimer);
      state.signinTimer = setInterval(pollSignIn, 2000);
    } catch (e) { state.error = "Sign-in could not start: " + errText(e); }
    render();
  }
  async function pollSignIn() {
    if (!state.signin) { clearInterval(state.signinTimer); return; }
    try {
      const r = await api("GET", "/premium/ollabridge/signin");
      if (r.state === "pending") return;
      clearInterval(state.signinTimer); state.signin = null;
      if (r.state === "approved") { state.account = r; state.sel.teacher_model = ""; await loadModels(); return; }
      state.error = r.state === "expired" ? "The sign-in code expired. Press Sign in again." : "";
    } catch (e) { clearInterval(state.signinTimer); state.signin = null; state.error = errText(e); }
    render();
  }
  function cancelSignIn() { clearInterval(state.signinTimer); state.signin = null; render(); }
  async function signOut() {
    try { state.account = await api("DELETE", "/premium/ollabridge/account"); } catch (e) { state.error = errText(e); }
    state.models = null; state.sel.teacher_model = ""; render();
  }

  async function gatewayCheck() {
    const s = state.sel;
    try {
      const res = await api("POST", "/premium/gateway/preflight", { route: s.teacher_route === "ollabridge_cloud" ? "cloud" : "local", model: s.teacher_model, cloud_consent: s.cloud_consent });
      const p = res.preflight;
      state.error = res.ok ? "" : "Gateway not ready: " + p.blockers.join(" • ");
      if (res.ok) alertInfo(`Gateway OK · model source ${p.model_source} · image input ${p.image_input}`);
    } catch (e) {
      state.error = "Gateway check failed: " + errText(e);
    }
    render();
  }

  function alertInfo(msg) {
    state.error = "";
    const r = root();
    if (r) r.prepend(h("div", { class: "pm-info", role: "status" }, msg));
  }

  async function proposePlan() {
    try {
      const res = await api("POST", "/premium/plan", { selection: state.sel });
      state.plan = res.plan;
      state.planHash = res.plan_hash;
      state.session = res.session;
      state.error = "";
      state.step = 2;
    } catch (e) {
      state.error = "Plan not possible: " + errText(e);
    }
    render();
  }

  // ------------------------------------------------------------ step 3
  function kv(rows) {
    return h("dl", { class: "pm-kv" }, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, String(v))]));
  }

  function renderStepReview() {
    const p = state.plan;
    const box = h("section", { class: "pm-card" });
    box.appendChild(h("h3", {}, "Plan"));
    box.appendChild(
      kv([
        ["Game / platform", `${p.game_id} / ${p.platform_id}`],
        ["Source", p.connector_id],
        ["Learning mode", p.mode.replace(/_/g, " ")],
        ["Teacher", p.teacher_route],
        ["Training labels", p.label_source === "teacher" ? "AI teacher (" + p.teacher_model + "), scored on real labels" : "genuine"],
        ["Student model", `${p.architecture} (no pretrained download)`],
        ["Epochs per round", p.epochs],
        ["Improvement rounds (max)", p.max_improvement_rounds],
        ["Teacher episodes", p.teacher_episodes],
        ["Wall-time limit", `${Math.round(p.max_wall_time_s / 60)} min`],
        ["Storage limit", `${p.max_storage_mb} MB`],
        ["Teacher requests (max)", p.max_teacher_requests],
        ["Spending", `$${p.max_cost_usd.toFixed(2)}`],
        ["Evaluation", `held-out test; must beat baseline by ${p.min_improvement}`],
        ["Plan hash", p.plan_hash.slice(0, 16) + "…"],
      ])
    );
    box.appendChild(h("h4", {}, "Why"));
    box.appendChild(h("ul", {}, p.rationale.map((x) => h("li", {}, x))));
    box.appendChild(h("h4", {}, "Caveats"));
    box.appendChild(h("ul", { class: "pm-dim" }, p.caveats.map((x) => h("li", {}, x))));
    if (state.session && !state.session.allowed) {
      box.appendChild(h("p", { class: "pm-dim" }, "Pre-checks: " + state.session.reasons.join(" • ")));
    }
    box.appendChild(
      h(
        "div",
        { class: "pm-nav" },
        h("button", { class: "btn btn-secondary", type: "button", onclick: () => { state.step = 1; render(); } }, "Back"),
        h("button", { class: "btn btn--primary", type: "button", id: "pm-start", onclick: startJob }, "Approve & Start AutoTeach")
      )
    );
    return box;
  }

  async function startJob() {
    try {
      const res = await api("POST", "/premium/jobs", { plan: state.plan, approved_hash: state.planHash });
      state.job = res.job;
      state.error = "";
      poll();
    } catch (e) {
      state.error = "Could not start: " + errText(e);
    }
    render();
  }

  // ------------------------------------------------------------ job view
  function poll() {
    clearTimeout(state.pollTimer);
    if (!state.job || TERMINAL.has(state.job.state)) return;
    state.pollTimer = setTimeout(async () => {
      try {
        const res = await api("GET", "/premium/jobs/" + encodeURIComponent(state.job.job_id));
        state.job = res.job;
      } catch (e) {
        state.error = "Lost contact with job: " + errText(e);
      }
      render();
      poll();
    }, 1500);
  }

  async function cancelJob() {
    try {
      await api("DELETE", "/premium/jobs/" + encodeURIComponent(state.job.job_id));
    } catch (e) {
      state.error = "Cancel failed: " + errText(e);
    }
    render();
  }

  async function rollback() {
    const p = state.job.plan;
    try {
      const res = await api("POST", `/premium/lineage/${encodeURIComponent(p.game_id)}/${encodeURIComponent(p.task_id)}/rollback`);
      alertInfo("Current version is now " + res.lineage.current + " (nothing deleted).");
    } catch (e) {
      state.error = "Rollback not possible: " + errText(e);
      render();
    }
  }

  function renderJob(r) {
    const j = state.job;
    const seen = new Set(j.history.map((x) => x.state));
    r.appendChild(
      h(
        "ol",
        { class: "pm-timeline", "aria-label": "AutoTeach progress" },
        PHASES.map((ph) => h("li", { class: j.state === ph ? "active" : seen.has(ph) ? "done" : "" }, ph.replace(/_/g, " ")))
      )
    );
    const pr = j.progress || {};
    const live = [];
    if (pr.phase_detail) live.push(pr.phase_detail);
    if (pr.epoch) live.push(`epoch ${pr.epoch}/${pr.epochs}` + (pr.last ? ` · val loss ${pr.last.val_loss}` : ""));
    r.appendChild(h("p", { class: "pm-live", "aria-live": "polite" }, `State: ${j.state}` + (live.length ? " · " + live.join(" · ") : "")));
    if (!TERMINAL.has(j.state)) {
      r.appendChild(h("button", { class: "btn btn-secondary", type: "button", onclick: cancelJob }, "Cancel"));
      return;
    }
    if (j.reason) r.appendChild(h("p", { class: j.state === "review_ready" ? "pm-info" : "pm-alert" }, j.reason));
    const t = j.metrics && j.metrics.test;
    if (t) {
      const c = t.candidate || {};
      const b = t.baseline_random || t.baseline_majority || {};
      const prev = t.previous_accepted;
      const metric = c.success_rate !== undefined ? "success_rate" : "macro_f1";
      r.appendChild(h("h4", {}, "Independent held-out result (" + t.metric + ")"));
      r.appendChild(
        kv([
          ["Candidate", fmt(c[metric]) + denom(c)],
          ["Baseline", fmt(b[metric]) + denom(b)],
          ["Previous accepted", prev ? fmt(prev[metric]) : "none"],
        ])
      );
    }
    const a = j.artifacts || {};
    if (a.model_id) {
      r.appendChild(h("p", {}, "Candidate registered in ModelHub for review (not activated): ", h("code", {}, a.model_id)));
      r.appendChild(h("button", { class: "btn", type: "button", onclick: () => window.showTab && window.showTab("models") }, "Open ModelHub"));
      r.appendChild(h("button", { class: "btn btn-secondary", type: "button", onclick: rollback }, "Roll back to previous version"));
    }
    r.appendChild(h("button", { class: "btn btn--primary", type: "button", onclick: () => { state.job = null; state.step = 0; state.error = ""; render(); } }, "New AutoTeach"));
  }

  function fmt(v) {
    return typeof v === "number" ? v.toFixed(3) : "n/a";
  }

  function denom(m) {
    if (m.episodes !== undefined && m.successes !== undefined) return ` (${m.successes}/${m.episodes} episodes)`;
    if (m.samples !== undefined) return ` (${m.samples} samples)`;
    return "";
  }

  // ------------------------------------------------------------ init
  async function onShow() {
    try {
      state.status = await api("GET", "/premium/status");
      if (state.status.available && !state.catalog) state.catalog = await api("GET", "/premium/catalog");
      if (state.status.available && !state.job) {
        const jobs = (await api("GET", "/premium/jobs")).jobs || [];
        const running = jobs.find((x) => !TERMINAL.has(x.state));
        if (running) {
          state.job = running;
          poll();
        }
      }
      state.error = "";
    } catch (e) {
      state.status = state.status || { available: false, reason: errText(e) };
    }
    render();
  }

  window.PremiumAutoTeach = { onShow, _state: state };
})();
