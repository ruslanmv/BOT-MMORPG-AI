/**
 * Premium AutoTeach tab: Choose a game -> Set up your AI -> Train -> Review.
 *
 * Talks only to the sidecar's /premium/* routes through the Rust `premium_api`
 * command (method/path allowlisted in Rust). Nothing here starts capture, sends
 * input to a game or activates a model. "Premium" is a feature label; there is
 * no billing. All server strings are inserted as text nodes, never parsed as HTML.
 *
 * Safety rules kept from the previous wizard:
 *  - a job starts only from the plan the server proposed, with its exact hash;
 *    any change to the selection drops that plan and asks for a new one;
 *  - cloud teacher use needs a fresh tick for every plan (never remembered);
 *  - the default teacher is built-in/offline; cloud is never chosen for you;
 *  - new models stay "testing" in ModelHub; restore needs a confirmation.
 */
(function () {
  "use strict";

  const PHASES = ["preflight", "collecting", "training", "evaluating", "improving", "exporting", "review_ready"];
  const TERMINAL = new Set(["review_ready", "rejected", "failed", "cancelled", "blocked"]);
  const PHASE_TEXT = {
    preflight: "Getting everything ready",
    collecting: "Collecting examples",
    training: "Learning from examples",
    evaluating: "Testing your AI",
    improving: "Improving your AI",
    exporting: "Saving your AI",
    review_ready: "Ready to review",
  };
  const HEADLINE = {
    queued: ["Getting ready…", "Your training is about to start."],
    preflight: ["Getting ready…", "Checking that everything is in place."],
    collecting: ["Collecting examples", "Gathering the pictures your AI will learn from."],
    training: ["Your AI is learning!", "Learning from examples and checking its skills."],
    evaluating: ["Testing your AI", "Checking it on examples it has never seen."],
    improving: ["Improving your AI", "Trying a little more, within the limits you approved."],
    exporting: ["Saving your AI", "Putting the new AI in ModelHub for you to review."],
  };
  const PLATFORM_ICON = { ps5: "PS", switch: "NS", switch2: "NS2", steam_pc: "PC", research_sim: "◎" };
  const CAP_LABEL = {
    video: "Video", audio: "Audio", observation_permitted: "Watching the game",
    human_action_telemetry: "Your button presses", simulator_interaction: "Playing in the simulator",
    console_control: "Controlling the console",
  };
  const TEACHER_TEXT = {
    none: ["Built-in learning", "Offline · no account needed"],
    planner: ["Built-in planner", "The practice simulator teaches your AI"],
    ollabridge_local: ["OllaBridge Local", "Your own vision AI on this PC"],
    ollabridge_cloud: ["OllaBridge Cloud", "Optional hosted AI with your account"],
  };
  const WELCOMED = "botmmo.autoteach.welcomed";

  const state = {
    status: null, catalog: null, view: "game", lastView: "", showMore: false,
    sel: { platform_id: "", game_id: "", connector_id: "", task_id: "", mode: "", teacher_route: "", effort: "quick", teacher_model: "", cloud_consent: false, dataset_id: "", max_teacher_requests: 0, label_source: "genuine" },
    plan: null, planHash: "", planKey: "", session: null, planBusy: false, planError: "", planTimer: null,
    starting: false, job: null, pollTimer: null, pollFails: 0, lost: false, cancelling: false,
    error: "", notice: "", confirmRestore: false, lastLive: "",
    teacher: null, teacherTouched: false, account: null, models: null, capture: undefined,
    datasets: null, datasetsError: "", advOpen: false, recipeOpen: false,
  };

  // ------------------------------------------------------------------ api
  async function api(method, path, payload) {
    const tauri = window.__TAURI__;
    if (!tauri || !tauri.invoke) throw new Error("Desktop runtime not available");
    return tauri.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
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

  function svg(tag, attrs, ...kids) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, String(v));
    for (const kid of kids) el.appendChild(kid);
    return el;
  }

  function robot(size) {
    return svg("svg", { viewBox: "0 0 120 120", width: size, height: size, "aria-hidden": "true", class: "pm-robot" },
      svg("circle", { cx: 60, cy: 60, r: 58, fill: "#252535" }),
      svg("line", { x1: 60, y1: 18, x2: 60, y2: 32, stroke: "#BB86FC", "stroke-width": 4 }),
      svg("circle", { cx: 60, cy: 15, r: 6, fill: "#03DAC6" }),
      svg("rect", { x: 22, y: 32, width: 76, height: 58, rx: 16, fill: "#BB86FC" }),
      svg("rect", { x: 32, y: 42, width: 56, height: 38, rx: 10, fill: "#121217" }),
      svg("rect", { x: 44, y: 52, width: 7, height: 13, rx: 3.5, fill: "#03DAC6" }),
      svg("rect", { x: 69, y: 52, width: 7, height: 13, rx: 3.5, fill: "#03DAC6" }),
      svg("path", { d: "M51 70 q9 7 18 0", stroke: "#03DAC6", "stroke-width": 3, fill: "none", "stroke-linecap": "round" }));
  }

  function root() {
    return document.getElementById("premium-root");
  }

  function live(text) {
    // One polite announcement per change; never steals focus.
    const el = document.getElementById("pm-live");
    if (el && text !== state.lastLive) { el.textContent = text; state.lastLive = text; }
  }

  function render() {
    const r = root();
    if (!r) return;
    r.replaceChildren();
    if (!state.status) { r.appendChild(h("p", { class: "pm-dim" }, "Connecting to the local engine…")); return; }
    if (!state.status.available) {
      r.appendChild(h("div", { class: "pm-alert", role: "alert" }, "Premium AutoTeach is not available in this install: ", state.status.reason || "unknown reason"));
      return;
    }
    let view = state.view;
    if (state.job) view = TERMINAL.has(state.job.state) ? "review" : "train";
    if (!["welcome", "goal", "play", "missions"].includes(view)) {
      r.appendChild(h("button", { type: "button", class: "pm-btn pm-btn--ghost pm-back", onclick: () => { state.view = "goal"; render(); } }, "← What should your AI learn?"));
      r.appendChild(renderStepper(view));
    }
    if (state.error) r.appendChild(h("div", { class: "pm-alert", role: "alert" }, state.error));
    if (state.notice) r.appendChild(h("div", { class: "pm-info", role: "status" }, state.notice));
    const card = view === "welcome" ? renderWelcome() : view === "goal" ? renderGoal() : view === "play" ? renderPlay() : view === "missions" ? renderMissions() : view === "game" ? renderGame() : view === "setup" ? renderSetup() : view === "train" ? renderTrain() : renderReview();
    r.appendChild(card);
    if (view !== state.lastView) {
      // Move focus to the new screen's heading once, when the screen changes.
      if (state.lastView) card.querySelector("h2")?.focus({ preventScroll: false });
      state.lastView = view;
    }
  }

  function renderStepper(view) {
    const steps = [["game", "Game"], ["setup", "Setup"], ["train", "Train"], ["review", "Review"]];
    const at = steps.findIndex(([k]) => k === view);
    return h("ol", { class: "pm-steps", "aria-label": "AutoTeach steps" },
      steps.map(([k, label], i) => h("li", { class: i < at ? "done" : i === at ? "active" : "", "aria-current": i === at ? "step" : null },
        h("span", { class: "pm-step-dot", "aria-hidden": "true" }, i < at ? "✓" : String(i + 1)),
        h("span", { class: "pm-step-label" }, label, i < at ? h("span", { class: "pm-sr" }, " (done)") : null))));
  }

  // Arrow keys move between radio-like cards; Enter/Space choose (native button).
  function radioKeys(group) {
    group.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
      const items = [...group.querySelectorAll('[role="radio"]:not([disabled])')];
      const i = items.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const next = items[(i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length];
      next.focus(); next.click();
    });
    return group;
  }

  function radioCard(selected, attrs, ...kids) {
    return h("button", Object.assign({ type: "button", role: "radio", "aria-checked": selected ? "true" : "false", tabindex: selected ? "0" : "-1", class: "pm-card-choice" + (selected ? " selected" : "") }, attrs), ...kids);
  }

  // ------------------------------------------------------------ welcome
  function renderWelcome() {
    return h("section", { class: "pm-panel pm-welcome", "aria-labelledby": "pm-h" },
      robot(150),
      h("h2", { id: "pm-h", tabindex: "-1" }, "Meet your AI gaming companion"),
      h("p", { class: "pm-lead" }, "Choose a game, train your AI and see what it has learned."),
      h("ol", { class: "pm-mini-steps" }, h("li", {}, "Choose a game"), h("li", {}, "Let AI learn"), h("li", {}, "Review the result")),
      h("button", { type: "button", class: "pm-btn pm-btn--primary pm-btn--wide", onclick: () => { try { localStorage.setItem(WELCOMED, "1"); } catch (_) {} state.view = "goal"; render(); } }, "Get started →"),
      h("p", { class: "pm-dim" }, "No coding required. You're always in control."));
  }

  // ------------------------------------------------------------ goal: one question first
  // the game chosen when the app was set up (header pill): shown, never asked again
  function playGameLine() {
    const pill = document.getElementById("active-game-pill");
    const g = pill && pill.textContent ? pill.textContent.trim() : "";
    return g ? `Your game: ${g}` : "Any PC game you play with the keyboard.";
  }
  function renderGoal() {
    const pick = (v) => { state.view = v; render(); };
    return h("section", { class: "pm-panel pm-goal", "aria-labelledby": "pm-h" },
      h("h2", { id: "pm-h", tabindex: "-1" }, "What should your AI learn?"),
      h("p", { class: "pm-lead" }, "Pick one. You can come back and try the others any time."),
      h("div", { class: "pm-goal-grid" },
        h("button", { type: "button", class: "pm-goal-card", "data-goal": "see", onclick: () => pick("game") },
          h("span", { class: "pm-goal-emoji", "aria-hidden": "true" }, "👀"),
          h("strong", {}, "To see the game"),
          h("span", {}, "It learns what is on the screen: enemies, menus, the ball, the road."),
          h("span", { class: "pm-dim" }, "Any game, even on a console with a capture card.")),
        h("button", { type: "button", class: "pm-goal-card", "data-goal": "play", onclick: () => pick("play") },
          h("span", { class: "pm-goal-emoji", "aria-hidden": "true" }, "🎮"),
          h("strong", {}, "To play the game"),
          h("span", {}, "You play, it watches which buttons you press and learns to copy you."),
          h("span", { class: "pm-dim" }, playGameLine())),
        h("button", { type: "button", class: "pm-goal-card", "data-goal": "missions", onclick: () => pick("missions") },
          h("span", { class: "pm-goal-emoji", "aria-hidden": "true" }, "📜"),
          h("strong", {}, "To read the missions"),
          h("span", {}, "It reads your goal and what people say, straight from the screen."),
          h("span", { class: "pm-dim" }, "PC, or PS5 and Switch with a capture card. It only watches."))));
  }

  // ------------------------------------------------------------ missions: read the goal from the screen (js/missionreader.js)
  function renderMissions() {
    const mount = h("div", { class: "tp-root" });
    setTimeout(() => { if (window.missionReader) window.missionReader.mount(mount); else mount.textContent = "Reading missions is not available in this install."; }, 0);
    return h("section", { class: "pm-panel pm-play", "aria-labelledby": "pm-h" },
      h("button", { type: "button", class: "pm-btn pm-btn--ghost pm-back", onclick: () => { state.view = "goal"; render(); } }, "← What should your AI learn?"),
      h("h2", { id: "pm-h", tabindex: "-1", class: "pm-sr" }, "Read the missions"), mount);
  }

  // ------------------------------------------------------------ play: Teach it to play (js/teachplay.js)
  function renderPlay() {
    const mount = h("div", { class: "tp-root" });
    const sec = h("section", { class: "pm-panel pm-play", "aria-labelledby": "pm-h" },
      h("button", { type: "button", class: "pm-btn pm-btn--ghost pm-back", onclick: () => { state.view = "goal"; render(); } }, "← What should your AI learn?"),
      h("h2", { id: "pm-h", tabindex: "-1", class: "pm-sr" }, "Teach your AI to play"),
      mount);
    setTimeout(() => { if (window.teachPlay) window.teachPlay.mount(mount); else mount.textContent = "Teach it to play is not available in this install."; }, 0);
    return sec;
  }

  // ------------------------------------------------------------ game
  function connectorsFor(pid) { return state.catalog.connectors.filter((c) => c.platform_id === pid); }
  function gamesFor(pid) { return state.catalog.games.filter((g) => g.platforms[pid] || g.blocked_platforms[pid]); }
  function platformName(p) { return p.platform_id === "research_sim" ? "Practice mode" : p.name.replace(" / Switch OLED", ""); }

  function invalidatePlan() {
    clearTimeout(state.planTimer);
    state.plan = null; state.planHash = ""; state.planKey = ""; state.session = null; state.planError = "";
    state.sel.cloud_consent = false; // consent is per plan: never carried over
  }

  function setPlatform(pid) {
    const s = state.sel;
    if (s.platform_id === pid) return;
    Object.assign(s, { platform_id: pid, game_id: "", connector_id: "", task_id: "", mode: "", teacher_route: "", dataset_id: "", label_source: "genuine" });
    state.teacherTouched = false;
    const cs = connectorsFor(pid);
    if (cs.length === 1) s.connector_id = cs[0].connector_id;
    const gs = gamesFor(pid).filter((g) => !g.blocked_platforms[pid]);
    if (gs.length === 1) s.game_id = gs[0].game_id;
    invalidatePlan();
    render();
  }

  function renderGame() {
    const s = state.sel;
    const box = h("section", { class: "pm-panel", "aria-labelledby": "pm-h" });
    box.appendChild(h("h2", { id: "pm-h", tabindex: "-1" }, "Choose your game"));
    box.appendChild(h("p", { class: "pm-lead" }, "What do you play on?"));
    const plats = [...state.catalog.platforms].sort((a, b) => (a.platform_id === "research_sim") - (b.platform_id === "research_sim"));
    box.appendChild(radioKeys(h("div", { class: "pm-platforms", role: "radiogroup", "aria-label": "Platform" },
      plats.map((p, i) => radioCard(s.platform_id === p.platform_id, { onclick: () => setPlatform(p.platform_id), "data-platform": p.platform_id, tabindex: s.platform_id ? (s.platform_id === p.platform_id ? "0" : "-1") : (i === 0 ? "0" : "-1") },
        h("span", { class: "pm-plat-icon", "aria-hidden": "true" }, PLATFORM_ICON[p.platform_id] || "🎮"),
        h("span", { class: "pm-plat-name" }, platformName(p)))))));

    if (s.platform_id) {
      const games = gamesFor(s.platform_id);
      box.appendChild(h("label", { class: "pm-label", for: "pm-game" }, "Game"));
      const sel = h("select", { id: "pm-game", class: "pm-select", onchange: (e) => { s.game_id = e.target.value; s.task_id = ""; s.teacher_route = ""; invalidatePlan(); render(); } },
        h("option", { value: "" }, "Choose a game…"));
      for (const g of games) {
        const blocked = g.blocked_platforms[s.platform_id];
        sel.appendChild(h("option", { value: g.game_id, disabled: !!blocked, selected: s.game_id === g.game_id }, g.name + (blocked ? " — not available here" : "")));
      }
      box.appendChild(sel);
      const blocked = games.filter((g) => g.blocked_platforms[s.platform_id]);
      if (blocked.length) {
        box.appendChild(h("details", { class: "pm-more" }, h("summary", {}, "Why are some games not available?"),
          h("ul", {}, blocked.map((g) => h("li", {}, h("strong", {}, g.name + ": "), g.blocked_platforms[s.platform_id])))));
      }
      const game = state.catalog.games.find((g) => g.game_id === s.game_id);
      if (game && game.notes) box.appendChild(h("p", { class: "pm-dim" }, game.notes));

      const conns = connectorsFor(s.platform_id);
      if (s.platform_id === "research_sim") {
        box.appendChild(h("div", { class: "pm-callout" },
          h("strong", {}, "Practice mode works offline. No extra hardware needed."),
          h("span", {}, "Console and PC game sources are observation-only.")));
      } else {
        box.appendChild(h("h3", { class: "pm-label" }, "Game connection"));
        box.appendChild(radioKeys(h("div", { class: "pm-conns", role: "radiogroup", "aria-label": "Game connection" },
          conns.map((c) => radioCard(s.connector_id === c.connector_id, { onclick: () => { if (s.connector_id !== c.connector_id) { s.connector_id = c.connector_id; invalidatePlan(); render(); } } },
            h("span", { class: "pm-conn-name" }, c.name),
            h("span", { class: "pm-dim" }, c.source_kind === "uvc_capture" ? "Capture card (like Elgato)" : "A window on this PC"))))));
        const chosen = conns.find((c) => c.connector_id === s.connector_id);
        box.appendChild(h("div", { class: "pm-callout" },
          h("strong", {}, "AutoTeach only watches the picture."),
          h("span", {}, "It never presses buttons or controls your console or PC game.")));
        if (chosen) {
          if (chosen.source_kind === "uvc_capture") box.appendChild(captureCardNote());
          box.appendChild(h("details", { class: "pm-more" }, h("summary", {}, "How to connect"),
            h("ol", {}, chosen.setup.map((x) => h("li", {}, x)))));
          box.appendChild(h("details", { class: "pm-more" }, h("summary", {}, "What this connection can do"),
            h("p", { class: "pm-dim" }, "“Declared” means the maker says so; “verified” means it was checked. Choosing a device here does not prove the picture works: use Test in Settings → Capture card."),
            h("ul", { class: "pm-caps" }, Object.entries(chosen.capabilities).map(([k, v]) =>
              h("li", { class: "pm-cap pm-cap--" + (v.allowed ? (v.state === "verified" ? "ok" : "declared") : "no"), title: v.evidence || "" },
                (CAP_LABEL[k] || k) + ": " + (v.allowed ? v.state : "no")))),
            chosen.restrictions.length ? h("ul", { class: "pm-dim" }, chosen.restrictions.map((x) => h("li", {}, x))) : null));
        }
      }
    }
    const ok = s.platform_id && s.game_id && s.connector_id;
    box.appendChild(h("div", { class: "pm-actions" },
      h("span", {}),
      h("button", { type: "button", class: "pm-btn pm-btn--primary", disabled: !ok, onclick: () => { state.view = "setup"; defaultsForSetup(); render(); } }, "Continue →")));
    return box;
  }

  window.addEventListener("capture-selected", (e) => { state.capture = e.detail; render(); });
  function captureCardNote() {
    if (state.capture === undefined) {
      state.capture = null;
      api("GET", "/premium/capture/selected").then((r) => { state.capture = r; render(); }).catch(() => { state.capture = { kind: "screen" }; render(); });
    }
    const c = state.capture;
    const text = !c ? "Checking the capture card…" : c.kind === "uvc" ? `Capture card: ${c.name || "device " + c.device_index}` : "No capture card chosen yet.";
    return h("div", { class: "pm-note" + (c && c.kind === "uvc" ? " ok" : "") },
      h("span", {}, text),
      h("button", { type: "button", class: "pm-link", onclick: () => openSettings("capture") }, c && c.kind === "uvc" ? "Change in Settings" : "Choose in Settings"));
  }

  function openSettings(tab) {
    document.getElementById("settings-modal-overlay")?.classList.add("open");
    if (typeof window.switchSettingsTab === "function") window.switchSettingsTab(tab);
    else document.querySelector(`[data-settings-tab="${tab}"]`)?.click();
  }

  // ------------------------------------------------------------ setup
  function tasksFor(gid) { return Object.entries(state.catalog.tasks).filter(([, t]) => t.game_ids.includes(gid)); }
  function gameOf(gid) { return state.catalog.games.find((g) => g.game_id === gid); }
  function permitted(game, mode) { return game.permitted_modes.includes(mode) && !game.prohibited_modes.includes(mode); }
  function teachersFor(mode) { return mode === "simulator_teacher" ? ["planner"] : ["none", "ollabridge_local", "ollabridge_cloud"]; }

  function defaultsForSetup() {
    const s = state.sel;
    const game = gameOf(s.game_id);
    if (!s.task_id) {
      const first = tasksFor(s.game_id).find(([, t]) => permitted(game, t.modes[0]));
      if (first) { s.task_id = first[0]; s.mode = first[1].modes[0]; }
    }
    if (!state.catalog.efforts[s.effort]) s.effort = Object.keys(state.catalog.efforts)[0];
    if (!s.teacher_route || !teachersFor(s.mode).includes(s.teacher_route)) chooseTeacher(defaultTeacher());
    loadTeacher();
    if (s.platform_id !== "research_sim") loadDatasets();
    schedulePlan();
  }

  function defaultTeacher() {
    const allowed = teachersFor(state.sel.mode);
    const pref = state.teacher && state.teacher.prefs && state.teacher.prefs.route;
    // A saved Local preference is reused; Cloud is never picked automatically.
    if (pref === "ollabridge_local" && allowed.includes(pref)) return pref;
    return allowed[0];
  }

  function chooseTeacher(route) {
    const s = state.sel;
    s.teacher_route = route;
    const prefs = (state.teacher && state.teacher.prefs) || {};
    s.teacher_model = route === "ollabridge_local" ? prefs.local_model || "" : route === "ollabridge_cloud" ? prefs.cloud_model || "" : "";
    s.max_teacher_requests = route.startsWith("ollabridge") ? Math.max(20, s.label_source === "teacher" ? 100 : 20) : 0;
    if (!route.startsWith("ollabridge")) s.label_source = "genuine";
    if (route === "ollabridge_cloud") loadAccount();
    invalidatePlan();
  }

  function changed(fn) { return (e) => { fn(e); invalidatePlan(); render(); schedulePlan(); }; }

  function setupBlockers() {
    const s = state.sel;
    const out = [];
    if (!s.task_id) out.push("Choose a learning goal.");
    if (s.platform_id !== "research_sim" && !s.dataset_id) out.push("Choose a ready recording above. No recording yet? Record and label one in “Label your own frames” below.");
    if (s.teacher_route.startsWith("ollabridge") && !s.teacher_model) out.push("Choose the teacher's vision model in Settings → AI Teacher.");
    if (s.teacher_route === "ollabridge_cloud" && state.account && !state.account.signed_in && !state.account.env_key) out.push("Connect your OllaBridge account in Settings → AI Teacher, or pick another teacher.");
    if (s.teacher_route === "ollabridge_cloud" && !s.cloud_consent && !out.length) out.push("Tick the box below to allow OllaBridge Cloud for this plan, or pick another teacher.");
    return out;
  }

  function schedulePlan() {
    clearTimeout(state.planTimer);
    if (state.view !== "setup" || setupBlockers().length) return;
    state.planTimer = setTimeout(proposePlan, 250);
  }

  async function proposePlan() {
    const key = JSON.stringify(state.sel);
    if (state.planKey === key && state.plan) return;
    state.planBusy = true; state.planError = ""; render();
    try {
      const res = await api("POST", "/premium/plan", { selection: state.sel });
      if (JSON.stringify(state.sel) !== key) return; // selection changed meanwhile
      state.plan = res.plan; state.planHash = res.plan_hash; state.session = res.session; state.planKey = key;
    } catch (e) {
      state.plan = null; state.planHash = ""; state.planKey = "";
      state.planError = errText(e);
    } finally {
      state.planBusy = false;
      render();
    }
  }

  function minutes(sec) { return Math.max(1, Math.round(sec / 60)); }

  // Small line icons for the Setup panel (stroke = currentColor).
  const ICONS = {
    gamepad: ["M6 11h4M8 9v4", "M15 12h.01M18 10h.01", "M17.3 5H6.7a4 4 0 0 0-3.9 3.2l-1.1 6.1A2.6 2.6 0 0 0 6.2 16.6L8 15h8l1.8 1.6a2.6 2.6 0 0 0 4.5-2.3l-1.1-6.1A4 4 0 0 0 17.3 5z"],
    bolt: ["M13 2 4 14h7l-1 8 9-12h-7l1-8z"],
    scale: ["M12 3v18", "M7 21h10", "M5 7h14", "M5 7l-3 7a3 3 0 0 0 6 0z", "M19 7l-3 7a3 3 0 0 0 6 0z"],
    rocket: ["M4.5 16.5c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.7-.8.7-2.1-.1-2.9a2.2 2.2 0 0 0-2.9-.1z", "M12 15l-3-3a22 22 0 0 1 2-4A12.9 12.9 0 0 1 22 2c0 2.7-.8 7.5-6 11a22 22 0 0 1-4 2z", "M9 12H4s.6-3 2-4c1.6-1.1 5 0 5 0", "M12 15v5s3-.6 4-2c1.1-1.6 0-5 0-5"],
    clock: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M12 6v6l4 2"],
    film: ["M3 4h18v16H3z", "M7 4v16M17 4v16M3 8h4M3 12h4M3 16h4M17 8h4M17 12h4M17 16h4"],
    sliders: ["M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0", "M16 4v4M10 10v4M18 16v4"],
    bulb: ["M9 18h6M10 22h4", "M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.1V17h6v-.2c0-.8.4-1.6 1-2.1A7 7 0 0 0 12 2z"],
    swap: ["M16 3l4 4-4 4", "M20 7H4", "M8 21l-4-4 4-4", "M4 17h16"],
    check: ["M20 6 9 17l-5-5"],
    play: ["M7 4v16l13-8z"],
  };
  function icon(name, size) {
    return svg("svg", { viewBox: "0 0 24 24", width: size || 24, height: size || 24, fill: "none", stroke: "currentColor", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "pm-ico" },
      ...(ICONS[name] || ICONS.clock).map((d) => svg("path", { d })));
  }
  const EFFORT_ICON = { quick: "bolt", balanced: "scale", advanced: "rocket" };

  // Recordings (labeling datasets) from the existing label panel's endpoint.
  async function loadDatasets() {
    try { state.datasets = (await api("GET", "/premium/label/datasets")).datasets || []; }
    catch (e) { state.datasets = []; state.datasetsError = errText(e); }
    render();
  }
  function openLabelPanel() {
    const panel = document.getElementById("label-panel");
    if (!panel) return;
    panel.open = true; // its own toggle handler shows the label list
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function chooseDataset(id) {
    const s = state.sel;
    if (s.dataset_id === id) return;
    s.dataset_id = id;
    invalidatePlan(); render(); schedulePlan();
  }

  function gameBanner(game, plat) {
    const s = state.sel;
    const name = game ? game.name.replace(/\s*\([^)]*\)\s*$/, "") : s.game_id;
    const goals = tasksFor(s.game_id);
    const usable = goals.filter(([, t]) => game && permitted(game, t.modes[0]));
    const sub = h("div", { class: "pm-gb-sub" }, h("span", {}, plat ? platformName(plat) : s.platform_id), h("span", { class: "pm-gb-dot", "aria-hidden": "true" }, "·"));
    if (usable.length > 1) {
      sub.appendChild(h("label", { class: "pm-sr", for: "pm-goal" }, "Learning goal"));
      const goal = h("select", { id: "pm-goal", class: "pm-inline-select pm-gb-goal", onchange: changed((e) => {
        const t = state.catalog.tasks[e.target.value]; s.task_id = e.target.value; s.mode = t.modes[0];
        if (!teachersFor(s.mode).includes(s.teacher_route)) chooseTeacher(defaultTeacher());
      }) });
      for (const [tid, t] of goals) {
        const ok = permitted(game, t.modes[0]);
        goal.appendChild(h("option", { value: tid, disabled: !ok, selected: s.task_id === tid }, goalText(tid, t) + (ok ? "" : " — not available for this game")));
      }
      sub.appendChild(goal);
    } else {
      const t = state.catalog.tasks[s.task_id];
      sub.appendChild(h("span", { id: "pm-goal-text" }, t ? goalText(s.task_id, t) : "No learning goal available"));
    }
    return h("div", { class: "pm-gamebar" },
      h("span", { class: "pm-gb-icon" }, icon("gamepad", 44)),
      h("div", { class: "pm-gb-text" }, h("div", { class: "pm-gb-name" }, name), sub),
      h("button", { type: "button", class: "pm-btn pm-gb-change", onclick: () => { state.view = "game"; invalidatePlan(); render(); } }, icon("swap", 20), "Change game"));
  }

  function effortCards() {
    const s = state.sel;
    const efforts = Object.entries(state.catalog.efforts);
    return radioKeys(h("div", { class: "pm-efforts pm-efforts--row", role: "radiogroup", "aria-label": "Training time" },
      efforts.map(([k, e]) => radioCard(s.effort === k, { class: "pm-card-choice pm-eff" + (s.effort === k ? " selected" : ""), "data-effort": k, onclick: changed(() => { s.effort = k; }) },
        h("span", { class: "pm-eff-icon" }, icon(EFFORT_ICON[k] || "clock", 30)),
        h("span", { class: "pm-eff-text" }, h("span", { class: "pm-eff-name" }, e.label), h("span", { class: "pm-eff-time" }, `Up to ${minutes(e.max_wall_time_s)} min`)),
        s.effort === k ? h("span", { class: "pm-eff-check" }, icon("check", 16)) : null))));
  }

  function recordingsBox() {
    const s = state.sel;
    const box = h("div", { class: "pm-recs" });
    box.appendChild(h("div", { class: "pm-sec-head" },
      h("h3", { class: "pm-sec-title", id: "pm-recs-h" }, "Your recordings"),
      h("button", { type: "button", class: "pm-link", onclick: openLabelPanel }, "Label frames")));
    if (state.datasets === null) { box.appendChild(h("p", { class: "pm-dim", role: "status" }, "Loading your recordings…")); return box; }
    const mine = state.datasets.filter((d) => d.game_id === s.game_id);
    if (!mine.length) {
      box.appendChild(h("div", { class: "pm-rec-empty" },
        h("span", {}, "No recordings for this game yet. Record and label some frames first."),
        h("button", { type: "button", class: "pm-link", onclick: openLabelPanel }, "Record & label frames →")));
    } else {
      const group = radioKeys(h("div", { class: "pm-rec-list", role: "radiogroup", "aria-labelledby": "pm-recs-h" }));
      const anySel = mine.some((d) => d.dataset_id === s.dataset_id);
      mine.forEach((d, i) => {
        const sel = d.dataset_id === s.dataset_id;
        const ready = !!d.ready_for_training;
        const status = ready
          ? h("span", { class: "pm-rec-status ok" }, h("span", { class: "pm-rec-dot", "aria-hidden": "true" }), "Ready")
          : h("span", { class: "pm-rec-status warn" }, h("span", { class: "pm-rec-dot", "aria-hidden": "true" }), `Needs labels (${d.human_labeled} of ${d.min_needed})`);
        group.appendChild(h("button", {
          type: "button", role: "radio", class: "pm-rec" + (sel ? " selected" : ""), "aria-checked": sel ? "true" : "false",
          "data-dataset": d.dataset_id, disabled: !ready,
          tabindex: sel || (!anySel && ready && mine.findIndex((x) => x.ready_for_training) === i) ? "0" : "-1",
          onclick: () => chooseDataset(d.dataset_id) },
          h("span", { class: "pm-rec-radio", "aria-hidden": "true" }),
          h("span", { class: "pm-rec-ico" }, icon("film", 26)),
          h("span", { class: "pm-rec-text" }, h("span", { class: "pm-rec-name" }, d.dataset_id),
            h("span", { class: "pm-rec-meta" }, `${d.human_labeled} labeled frames · ${d.train_frames} training frames`)),
          status));
      });
      box.appendChild(group);
    }
    if (s.dataset_id && !mine.some((d) => d.dataset_id === s.dataset_id)) {
      box.appendChild(h("p", { class: "pm-dim" }, `Using “${s.dataset_id}” (typed in Advanced settings).`));
    }
    return box;
  }

  // Plan status: the server's plan is the approval boundary. Always visible.
  function planStatus() {
    const blockers = setupBlockers();
    if (blockers.length) return h("ul", { class: "pm-blockers" }, blockers.map((b) => h("li", {}, b)));
    if (state.planBusy) return h("p", { class: "pm-status", role: "status" }, "Preparing your training plan…");
    if (state.planError) {
      return h("div", { class: "pm-blockers", role: "alert" }, h("strong", {}, "This plan can't start yet: "), state.planError, " ",
        h("button", { type: "button", class: "pm-link", onclick: () => { state.planKey = ""; proposePlan(); } }, "Try again"));
    }
    if (state.session && !state.session.allowed) return h("p", { class: "pm-dim" }, "Checks: " + state.session.reasons.join(" • "));
    return null;
  }

  function consentBox() {
    const s = state.sel;
    // Cloud: a fresh tick for every plan, before the plan is made (the server
    // refuses a cloud plan without it). Any later change clears the tick again.
    if (!(s.teacher_route === "ollabridge_cloud" && s.teacher_model)) return null;
    return h("label", { class: "pm-consent" },
      h("input", { type: "checkbox", checked: s.cloud_consent, onchange: (e) => { s.cloud_consent = e.target.checked; state.plan = null; state.planKey = ""; state.planError = ""; render(); schedulePlan(); } }),
      h("span", {}, `For this plan only: send up to ${s.max_teacher_requests} of my approved frames to OllaBridge Cloud (${s.teacher_model}). Spending stays at $0. Nothing else is shared.`));
  }

  function renderSetup() {
    const s = state.sel;
    const game = gameOf(s.game_id);
    const plat = state.catalog.platforms.find((p) => p.platform_id === s.platform_id);
    const box = h("section", { class: "pm-panel pm-setup", "aria-labelledby": "pm-h" });
    box.appendChild(h("h2", { id: "pm-h", tabindex: "-1", class: "pm-sr" }, "Let's train your AI"));
    box.appendChild(gameBanner(game, plat));

    box.appendChild(h("h3", { class: "pm-sec-title" }, "Training time"));
    box.appendChild(effortCards());

    // Real games need an approved, labeled recording; the simulator makes its own data.
    if (s.platform_id !== "research_sim") box.appendChild(recordingsBox());

    box.appendChild(advanced());
    if (s.platform_id !== "research_sim") box.appendChild(recipeBox());
    const consent = consentBox();
    if (consent) box.appendChild(consent);
    const status = planStatus();
    if (status) box.appendChild(status);

    const blockers = setupBlockers();
    const cloudNeedsConsent = s.teacher_route === "ollabridge_cloud" && !s.cloud_consent;
    const ready = !blockers.length && state.plan && state.planKey === JSON.stringify(s) && !state.planBusy && !state.starting;
    const p = state.plan;
    const summary = p
      ? [h("div", { class: "pm-sum-main" }, `Up to ${minutes(p.max_wall_time_s)} min · ${p.max_storage_mb} MB limit · $${p.max_cost_usd.toFixed(2)}`
          + (p.max_teacher_requests ? ` · up to ${p.max_teacher_requests} teacher requests` : "")),
        h("div", { class: "pm-sum-sub" }, "Your current AI stays unchanged.")]
      : [h("div", { class: "pm-sum-main" }, "Training plan"), h("div", { class: "pm-sum-sub" }, state.planBusy ? "Preparing your plan…" : "Appears when the setup is complete.")];
    box.appendChild(h("div", { class: "pm-setup-foot" },
      h("div", { class: "pm-sum" }, h("span", { class: "pm-sum-ico" }, icon("clock", 26)), h("div", {}, ...summary)),
      h("button", { type: "button", id: "pm-start", class: "pm-btn pm-btn--primary pm-btn--go", disabled: !ready || cloudNeedsConsent, "aria-busy": state.starting ? "true" : null, onclick: startJob },
        icon("play", 20), state.starting ? "Starting…" : "Approve & start training")));
    return box;
  }

  // Tips per type of game, learned from our own tested models. Suggestions only:
  // they never change the plan.
  function recipeBox() {
    const recipes = (state.catalog && state.catalog.recipes) || [];
    const d = h("details", { class: "pm-recipe pm-disclosure", id: "pm-recipe" });
    if (!recipes.length) return d;
    if (!state.recipeGenre) state.recipeGenre = recipes[0].genre;
    const r = recipes.find((x) => x.genre === state.recipeGenre) || recipes[0];
    d.open = !!state.recipeOpen;
    d.addEventListener("toggle", () => { state.recipeOpen = d.open; });
    d.appendChild(h("summary", {}, icon("bulb", 20), h("span", {}, "Game tips")));
    d.appendChild(h("label", { class: "pm-label", for: "pm-recipe-genre" }, "Type of game"));
    const sel = h("select", { id: "pm-recipe-genre", class: "pm-select", onchange: (e) => { state.recipeGenre = e.target.value; render(); } });
    for (const x of recipes) sel.appendChild(h("option", { value: x.genre, selected: x.genre === r.genre }, x.label));
    d.appendChild(sel);
    const ul = h("ul", { class: "pm-recipe-list" },
      h("li", {}, h("b", {}, "Teach: "), r.teach),
      h("li", {}, h("b", {}, "Avoid: "), r.avoid),
      h("li", {}, h("b", {}, "Record: "), r.record),
      h("li", {}, h("b", {}, "Training time: "), (state.catalog.efforts[r.effort] || {}).label || r.effort));
    d.appendChild(ul);
    if (r.evidence && r.evidence.length) d.appendChild(h("p", { class: "pm-dim" }, "Tested by us: " + r.evidence.join(" · ")));
    const g = h("details", { class: "pm-recipe-general" }, h("summary", {}, "Tips for every game"),
      h("ul", { class: "pm-recipe-list" }, (r.general_tips || []).map((t) => h("li", {}, t))));
    d.appendChild(g);
    return d;
  }

  let planSoon = null;
  function schedulePlanSoon() { clearTimeout(planSoon); planSoon = setTimeout(() => { render(); schedulePlan(); }, 600); }

  function goalText(tid, t) {
    const easy = { scene_recognition: "Learn from game images", courier_navigation: "Learn to reach the target (practice simulator)", imitate_recorded_play: "Copy how you play (recorded play)" };
    return easy[tid] || t.label;
  }

  function teacherBox() {
    const s = state.sel;
    const allowed = teachersFor(s.mode);
    const [title] = TEACHER_TEXT[s.teacher_route] || [s.teacher_route];
    const box = h("div", { class: "pm-teacher" });
    const head = h("div", { class: "pm-teacher-head" });
    if (allowed.length > 1) {
      head.appendChild(h("label", { class: "pm-teacher-title", for: "pm-teacher-sel" }, "AI Teacher · "));
      head.appendChild(h("select", { id: "pm-teacher-sel", class: "pm-inline-select", onchange: changed((e) => { state.teacherTouched = true; chooseTeacher(e.target.value); }) },
        allowed.map((t) => h("option", { value: t, selected: s.teacher_route === t }, TEACHER_TEXT[t][0]))));
    } else {
      head.appendChild(h("span", { class: "pm-teacher-title" }, "AI Teacher · " + title));
    }
    if (s.teacher_route !== "planner") head.appendChild(h("button", { type: "button", class: "pm-link", onclick: () => openSettings("ai-teacher") }, "Manage teacher ↗"));
    box.appendChild(head);

    const lines = [];
    if (s.teacher_route === "none") lines.push("Works offline. No account, no internet.");
    if (s.teacher_route === "planner") lines.push("The practice simulator shows your AI the right moves. Offline.");
    if (s.teacher_route.startsWith("ollabridge")) lines.push(s.teacher_model ? `Vision model: ${s.teacher_model}` : "No vision model chosen yet.");
    if (s.teacher_route === "ollabridge_cloud") {
      const a = state.account;
      lines.push(!a ? "Checking your OllaBridge account…" : a.signed_in || a.env_key ? "Account connected." : "Account not connected.");
    }
    lines.forEach((l) => box.appendChild(h("p", { class: "pm-dim" }, l)));

    return box;
  }

  function advanced() {
    const s = state.sel;
    const [teacherName] = TEACHER_TEXT[s.teacher_route] || [s.teacher_route || ""];
    const d = h("details", { class: "pm-more pm-adv", id: "pm-adv" },
      h("summary", {}, icon("sliders", 20), h("span", { class: "pm-adv-title" }, "Advanced settings"), h("span", { class: "pm-adv-teacher" }, teacherName)));
    d.open = !!state.advOpen;
    d.addEventListener("toggle", () => { state.advOpen = d.open; });
    d.appendChild(teacherBox());
    if (s.platform_id !== "research_sim") {
      d.appendChild(h("label", { class: "pm-label", for: "pm-dataset" }, "Dataset name (other supported datasets)"));
      d.appendChild(h("input", { id: "pm-dataset", class: "pm-input", type: "text", value: s.dataset_id, placeholder: "e.g. my-recording-2026-12-12", oninput: (e) => { s.dataset_id = e.target.value.trim(); invalidatePlan(); schedulePlanSoon(); }, onchange: () => render() }));
    }
    if (s.teacher_route.startsWith("ollabridge") && s.mode === "visual_only" && (s.platform_id === "research_sim" || s.dataset_id)) {
      d.appendChild(h("label", { class: "pm-field" },
        h("input", { type: "checkbox", checked: s.label_source === "teacher", onchange: changed((e) => { s.label_source = e.target.checked ? "teacher" : "genuine"; if (e.target.checked && s.max_teacher_requests < 100) s.max_teacher_requests = 100; }) }),
        s.platform_id === "research_sim"
          ? " Let the teacher label the training frames (AI labels; your AI is still scored on the simulator's real labels)."
          : " Let the teacher label the training frames (AI labels; your AI is scored on your own labels)."));
      d.appendChild(h("label", { class: "pm-field" }, "Teacher request limit ",
        h("input", { type: "number", min: "1", max: "500", value: s.max_teacher_requests, class: "pm-num", onchange: changed((e) => { s.max_teacher_requests = Math.max(1, Math.min(500, parseInt(e.target.value || "0", 10) || 1)); }) })));
    }
    const p = state.plan;
    if (!p) { d.appendChild(h("p", { class: "pm-dim" }, "The full training plan appears here once it is ready.")); return d; }
    d.appendChild(h("h4", {}, "Full training plan"));
    const rows = [
      ["Game / platform", `${p.game_id} / ${p.platform_id}`],
      ["Game connection", p.connector_id],
      ["Learning mode", p.mode.replace(/_/g, " ")],
      ["Teacher", p.teacher_route + (p.teacher_model ? ` (${p.teacher_model})` : "")],
      ["Training labels", p.label_source === "teacher" ? "AI teacher labels, scored on real labels" : "real labels"],
      ["Data", p.dataset_id || "made by the practice simulator"],
      ["Student model", `${p.architecture} (no pretrained download)`],
      ["Epochs per round", p.epochs],
      ["Improvement rounds (max)", p.max_improvement_rounds],
      ["Time limit", `${minutes(p.max_wall_time_s)} min`],
      ["Storage limit", `${p.max_storage_mb} MB`],
      ["Teacher requests (max)", p.max_teacher_requests],
      ["Spending", `$${p.max_cost_usd.toFixed(2)}`],
      ["Evaluation", `held-out test; must beat baseline by ${p.min_improvement}`],
      ["Plan hash", p.plan_hash],
    ];
    d.appendChild(h("dl", { class: "pm-kv" }, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, String(v))])));
    d.appendChild(h("h4", {}, "Why this plan"));
    d.appendChild(h("ul", {}, p.rationale.map((x) => h("li", {}, x))));
    d.appendChild(h("h4", {}, "Good to know"));
    d.appendChild(h("ul", { class: "pm-dim" }, p.caveats.map((x) => h("li", {}, x))));
    return d;
  }

  async function startJob() {
    const s = state.sel;
    if (state.starting || !state.plan || state.planKey !== JSON.stringify(s)) return; // stale or duplicate click
    if (s.teacher_route === "ollabridge_cloud" && !s.cloud_consent) return;
    state.starting = true; state.error = ""; render();
    try {
      const res = await api("POST", "/premium/jobs", { plan: state.plan, approved_hash: state.planHash });
      state.job = res.job; state.lost = false; state.pollFails = 0; state.cancelling = false;
      invalidatePlan();
      poll();
    } catch (e) {
      state.error = "Training could not start: " + errText(e);
    } finally {
      state.starting = false;
      render();
    }
  }

  // ------------------------------------------------------------ train
  function poll() {
    clearTimeout(state.pollTimer);
    if (!state.job || TERMINAL.has(state.job.state)) return;
    state.pollTimer = setTimeout(async () => {
      try {
        const res = await api("GET", "/premium/jobs/" + encodeURIComponent(state.job.job_id));
        state.job = res.job; state.pollFails = 0; state.lost = false;
      } catch (e) {
        state.pollFails += 1;
        if (state.pollFails >= 3) state.lost = true;
      }
      render();
      if (!state.lost) poll();
    }, 1500);
  }

  async function cancelJob() {
    state.cancelling = true; render();
    try {
      await api("DELETE", "/premium/jobs/" + encodeURIComponent(state.job.job_id));
    } catch (e) {
      state.cancelling = false;
      state.error = "Could not stop the training: " + errText(e);
    }
    render();
  }

  function phaseList(j) {
    const seen = new Set(j.history.map((x) => x.state));
    const list = PHASES.filter((p) => p !== "review_ready" && (p !== "improving" || seen.has("improving") || j.state === "improving"));
    const idx = list.indexOf(j.state);
    return list.map((p, i) => ({
      phase: p,
      status: j.state === p ? "now" : seen.has(p) || (idx >= 0 && i < idx) ? "done" : "todo",
    }));
  }

  function renderTrain() {
    const j = state.job;
    const [title, sub] = HEADLINE[j.state] || ["Working on it…", ""];
    const box = h("section", { class: "pm-panel pm-train", "aria-labelledby": "pm-h" });
    const pr = j.progress || {};
    const phaseProgress = pr.epoch && pr.epochs ? `${PHASE_TEXT[j.state] || j.state} · epoch ${pr.epoch} of ${pr.epochs} (this step only)` : pr.phase_detail || "";
    box.appendChild(h("div", { class: "pm-train-top" },
      h("div", { class: "pm-ring", "aria-hidden": "true" }, robot(130)),
      h("div", {},
        h("h2", { id: "pm-h", tabindex: "-1" }, title),
        h("p", { class: "pm-lead" }, sub),
        phaseProgress ? h("p", { class: "pm-phase" }, phaseProgress) : null)));
    live(`${title}. ${phaseProgress}`);
    box.appendChild(h("ol", { class: "pm-timeline", "aria-label": "Training steps" },
      phaseList(j).map(({ phase, status }) => h("li", { class: "pm-tl-" + status },
        h("span", { class: "pm-tl-icon", "aria-hidden": "true" }, status === "done" ? "✓" : status === "now" ? "●" : "○"),
        h("span", { class: "pm-tl-text" }, PHASE_TEXT[phase]),
        h("span", { class: "pm-tl-state" }, status === "done" ? "Done" : status === "now" ? "In progress" : "Pending")))));
    if (state.lost) {
      box.appendChild(h("div", { class: "pm-alert", role: "alert" }, "Lost contact with the training engine. Your training may still be running. ",
        h("button", { type: "button", class: "pm-link", onclick: () => { state.lost = false; state.pollFails = 0; poll(); render(); } }, "Try again")));
    }
    box.appendChild(h("div", { class: "pm-actions pm-actions--center" },
      h("button", { type: "button", class: "pm-btn", disabled: state.cancelling, onclick: cancelJob }, state.cancelling ? "Stopping…" : "Cancel training")));
    return box;
  }

  // ------------------------------------------------------------ review
  function metricOf(t) {
    const c = t.candidate || {};
    return c.success_rate !== undefined ? "success_rate" : "macro_f1";
  }

  function score100(v) { return typeof v === "number" ? v * 100 : null; }
  function one(v) { return v === null ? "—" : v.toFixed(1); }

  function delta(a, b) {
    if (a === null || b === null) return null;
    return Math.round((a - b) * 10) / 10;
  }

  function deltaText(d) {
    if (d === null) return "—";
    if (d === 0) return "0 points";
    return (d > 0 ? "+" : "−") + Math.abs(d).toFixed(1) + " points";
  }

  function renderReview() {
    const j = state.job;
    const a = j.artifacts || {};
    const heads = {
      review_ready: ["✓ Your AI is ready to review!", "It passed the test. Your current AI has not changed."],
      rejected: ["Your new AI didn't pass the test", "It was not better than before, so nothing changed. Your current AI stays."],
      blocked: ["Training couldn't start", "A safety or setup check stopped it before anything ran."],
      failed: ["Something went wrong", "The training stopped with an error. Nothing changed."],
      cancelled: ["Training cancelled", "You stopped it. Nothing changed."],
    };
    const [title, sub] = heads[j.state] || [j.state, ""];
    const box = h("section", { class: "pm-panel", "aria-labelledby": "pm-h" });
    box.appendChild(h("h2", { id: "pm-h", tabindex: "-1", class: j.state === "review_ready" ? "pm-good" : "" }, title));
    box.appendChild(h("p", { class: "pm-lead" }, sub));
    live(title);
    if (j.reason && j.state !== "review_ready") box.appendChild(h("p", { class: "pm-reason" }, j.reason));

    const t = j.metrics && j.metrics.test;
    if (t) {
      const m = metricOf(t);
      const c = t.candidate || {};
      const b = t.baseline_random || t.baseline_majority || {};
      const prev = t.previous_accepted;
      const cand = score100(c[m]), base = score100(b[m]), prevv = prev ? score100(prev[m]) : null;
      const isF1 = m === "macro_f1";
      const card = h("div", { class: "pm-score" });
      const left = h("div", { class: "pm-score-main" },
        h("p", { class: "pm-dim" }, isF1 ? "Learning score · out of 100" : "Success rate on test runs"),
        h("p", { class: "pm-big" }, cand === null ? "—" : isF1 ? `${Math.round(cand)} / 100` : `${Math.round(cand)}%`),
        bar("Basic baseline", base, "pm-bar--base"),
        prevv !== null ? bar("Previous AI", prevv, "pm-bar--prev") : null,
        bar("New AI", cand, "pm-bar--new"),
        h("p", { class: "pm-dim" }, isF1 ? "Macro F1 score, not gameplay success rate." : `Share of ${c.episodes ?? "?"} test runs where the goal was reached.`));
      const right = h("div", { class: "pm-score-side" },
        h("p", { class: "pm-delta" + ((delta(cand, base) ?? 0) > 0 ? " up" : (delta(cand, base) ?? 0) < 0 ? " down" : "") }, deltaText(delta(cand, base))),
        h("p", { class: "pm-dim" }, "Compared with basic baseline"),
        h("p", { class: "pm-delta" + (prevv === null ? "" : (delta(cand, prevv) ?? 0) > 0 ? " up" : (delta(cand, prevv) ?? 0) < 0 ? " down" : "") }, prevv === null ? "First AI" : deltaText(delta(cand, prevv))),
        h("p", { class: "pm-dim" }, prevv === null ? "No previous AI to compare with" : "Compared with previous AI"));
      card.append(left, right);
      box.appendChild(card);
      const raw = (o) => (typeof o[m] === "number" ? o[m].toFixed(3) : "missing") + (o.samples !== undefined ? ` (${o.samples} samples)` : o.episodes !== undefined ? ` (${o.successes ?? "?"}/${o.episodes} episodes)` : "");
      const rows = [
        ["Metric", t.metric || m], ["New AI", raw(c)], ["Basic baseline", raw(b)], ["Previous AI", prev ? raw(prev) : "none"],
      ];
      if (a.model_id) rows.push(["Model id", a.model_id]);
      const lastLoss = j.progress && j.progress.last && j.progress.last.val_loss;
      if (lastLoss !== undefined) rows.push(["Last validation loss", String(lastLoss)]);
      box.appendChild(h("details", { class: "pm-more" }, h("summary", {}, "View test details"),
        h("dl", { class: "pm-kv" }, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, String(v))])),
        h("p", { class: "pm-dim" }, "Scores come from examples kept aside during training. Small tests can move a few points either way; a difference is not proof of a real improvement."),
        j.plan && j.plan.caveats ? h("ul", { class: "pm-dim" }, j.plan.caveats.map((x) => h("li", {}, x))) : null));
    }

    box.appendChild(h("div", { class: "pm-actions" },
      h("button", { type: "button", class: "pm-btn", onclick: newRun }, j.state === "review_ready" ? "Train another AI" : "Try again"),
      a.model_id && j.state === "review_ready" ? h("button", { type: "button", class: "pm-btn pm-btn--primary", onclick: () => window.showTab && window.showTab("models") }, "Review AI in ModelHub") : null));

    if (a.model_id && j.plan) box.appendChild(manageModels(j));
    return box;
  }

  function bar(label, v, cls) {
    const pct = v === null ? 0 : Math.max(0, Math.min(100, v));
    return h("div", { class: "pm-bar-row" },
      h("div", { class: "pm-bar-label" }, h("span", {}, label), h("span", {}, one(v))),
      h("div", { class: "pm-bar " + cls, role: "img", "aria-label": `${label}: ${one(v)} out of 100` }, h("span", { style: `width:${pct}%` })));
  }

  function manageModels(j) {
    const d = h("details", { class: "pm-more" }, h("summary", {}, "Manage models"));
    if (!state.confirmRestore) {
      d.appendChild(h("p", { class: "pm-dim" }, "Changed your mind about an earlier version? You can make the previous AI the current one again. Nothing is deleted."));
      d.appendChild(h("button", { type: "button", class: "pm-btn", onclick: () => { state.confirmRestore = true; render(); } }, "Restore previous AI…"));
    } else {
      d.setAttribute("open", "");
      d.appendChild(h("div", { class: "pm-confirm", role: "alertdialog", "aria-label": "Restore previous AI" },
        h("p", {}, `This makes the previous accepted version of “${j.plan.game_id} · ${j.plan.task_id}” the current one again. The new AI stays in ModelHub. Nothing is deleted.`),
        h("div", { class: "pm-actions" },
          h("button", { type: "button", class: "pm-btn", onclick: () => { state.confirmRestore = false; render(); } }, "Keep things as they are"),
          h("button", { type: "button", class: "pm-btn pm-btn--primary", onclick: rollback }, "Yes, restore previous AI"))));
    }
    return d;
  }

  async function rollback() {
    const p = state.job.plan;
    state.confirmRestore = false;
    try {
      const res = await api("POST", `/premium/lineage/${encodeURIComponent(p.game_id)}/${encodeURIComponent(p.task_id)}/rollback`);
      state.notice = "Done: the current version is now " + res.lineage.current + ". Nothing was deleted.";
      state.error = "";
    } catch (e) {
      state.error = "Couldn't restore the previous AI: " + errText(e);
    }
    render();
  }

  function newRun() {
    clearTimeout(state.pollTimer);
    state.job = null; state.error = ""; state.notice = ""; state.confirmRestore = false;
    invalidatePlan();
    state.view = "setup";
    defaultsForSetup();
    render();
  }

  // ------------------------------------------------------------ teacher data
  async function loadTeacher() {
    try { state.teacher = await api("GET", "/premium/teacher/settings"); } catch (_) { state.teacher = { prefs: { route: "none", local_model: "", cloud_model: "" } }; }
    const s = state.sel;
    if (!state.teacherTouched && s.mode && s.teacher_route !== defaultTeacher()) chooseTeacher(defaultTeacher());
    else if (s.teacher_route.startsWith("ollabridge") && !s.teacher_model) chooseTeacher(s.teacher_route);
    render(); schedulePlan();
  }
  async function loadAccount() {
    try { state.account = await api("GET", "/premium/ollabridge/account"); } catch (_) { state.account = { optional: true, signed_in: false }; }
    render(); schedulePlan();
  }
  // Settings -> AI Teacher saved new preferences: drop any plan made with the old ones.
  window.addEventListener("teacher-prefs-changed", async () => {
    await loadTeacher();
    if (state.sel.teacher_route.startsWith("ollabridge")) chooseTeacher(state.sel.teacher_route);
    if (state.sel.teacher_route === "ollabridge_cloud") await loadAccount();
    render(); schedulePlan();
  });
  // From "Label your own frames": train on that dataset with AI teacher labels.
  window.addEventListener("label-dataset-ready", (e) => {
    loadDatasets();
    state.sel.dataset_id = e.detail.dataset_id;
    state.sel.label_source = "teacher";
    if (state.sel.max_teacher_requests < 100) state.sel.max_teacher_requests = 100;
    invalidatePlan(); render(); schedulePlan();
    document.getElementById("premium-root")?.scrollIntoView({ behavior: "smooth" });
  });

  // ------------------------------------------------------------ init
  async function onShow() {
    try {
      state.status = await api("GET", "/premium/status");
      if (state.status.available && !state.catalog) state.catalog = await api("GET", "/premium/catalog");
      if (state.status.available && !state.job) {
        const jobs = (await api("GET", "/premium/jobs")).jobs || [];
        const running = jobs.find((x) => !TERMINAL.has(x.state));
        if (running) { state.job = running; state.lost = false; state.pollFails = 0; poll(); }
      }
      if (!state.job && !state.lastView) {
        let welcomed = false;
        try { welcomed = !!localStorage.getItem(WELCOMED); } catch (_) {}
        state.view = welcomed ? "goal" : "welcome";  // one place, one question: what should your AI learn?
      }
      if (!state.teacher) loadTeacher();
      state.error = "";
    } catch (e) {
      state.status = state.status || { available: false, reason: errText(e) };
    }
    render();
  }

  // Closing "Label your own frames" refreshes the recording list.
  document.addEventListener("toggle", (e) => {
    if (e.target && e.target.id === "label-panel" && !e.target.open && state.view === "setup") loadDatasets();
  }, true);

  window.PremiumAutoTeach = { onShow, _state: state };
})();
