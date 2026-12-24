/* Premium AutoTeach -> "What should your AI learn?" -> 🎮 To play the game (CarRacing first). docs/teach-to-play.md
 *
 * 1 Teach: the simulator's teacher drives new tracks; the app records the picture + steering.
 * 2 Train: a normal AutoTeach plan (the existing /premium/plan), started only with the plan's approved
 *   hash (the existing /premium/jobs); the usual gate decides.
 * 3 Play test: the model drives 5 tracks it never saw vs driving straight (pre-declared rule).
 * 4 ▶ Play: models whose play test passed play in their own game window; ■ Stop any time.
 * Only premium_api is used; the DOM is built with textContent only. Nothing is uploaded.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  // the same job states as the Premium screen: review_ready = trained and passed the gate (not activated)
  const DONE = new Set(["review_ready", "rejected", "failed", "cancelled", "blocked"]);
  const finished = (job) => !!job && (job.terminal === true || DONE.has(job.state));
  const st = { mount: null, layout: "", teacher: "me", meGame: "", editGame: false, meSeconds: 120, status: null, plan: null, job: null, msg: "", bad: false, timer: null, play: null };

  async function api(method, path, payload) {
    const t = window.__TAURI__;
    if (!t || !t.invoke) throw new Error("Desktop runtime not available");
    return t.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const o = JSON.parse(s); const d = o.detail || o; return typeof d === "string" ? d : (d.error || (d.errors || []).join("; ") || s); } catch (_) { return s; }
  }
  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) n.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
    return n;
  }
  // The game chosen when the app was set up (header pill / selected_game_preset): never asked twice.
  function activeGame() {
    const pill = document.getElementById("active-game-pill");
    const t = pill && pill.textContent ? pill.textContent.trim() : "";
    if (t) return t;
    let id = ""; try { id = localStorage.getItem("selected_game_preset") || ""; } catch (_) {}
    return id ? id.replace(/_/g, " ") : "";
  }
  // MMORPG keys (1-5 skills, Tab, F) by default for the app's MMORPG presets (action space "combat" / "extended")
  function defaultLayout() {
    let id = ""; try { id = localStorage.getItem("selected_game_preset") || ""; } catch (_) {}
    const p = (typeof GAME_PRESETS !== "undefined" && GAME_PRESETS[id]) || null;
    return p && ["combat", "extended"].includes(p.action_space) ? "mmorpg" : "wasd";
  }
  const gameName = () => (st.meGame || activeGame().replace(/^[^\p{L}\p{N}]+/u, "") || "my game").trim();
  function say(text, bad) { st.msg = text || ""; st.bad = !!bad; render(); }
  const pct = (x) => Math.round((x || 0) * 100) + "%";

  // ------------------------------------------------------------ data
  async function refresh() {
    try {
      st.status = await api("GET", "/premium/play/teach/status");
      if (st.job && !finished(st.job)) st.job = (await api("GET", "/premium/jobs/" + st.job.job_id)).job;
      st.play = await api("GET", "/premium/play/status");
    } catch (e) { say(errText(e), true); return; }
    render();
    const busy = (st.status && st.status.busy) || (st.job && !finished(st.job)) || (st.play && st.play.state === "running") || (st.status && st.status.run && ["starting", "running", "paused"].includes(st.status.run.state)) || (st.status && st.status.mmo && st.status.mmo.phase === "training");
    clearTimeout(st.timer); if (busy) st.timer = setTimeout(refresh, 2000);
  }
  async function teach(effort) {
    try { st.status = await api("POST", "/premium/play/teach/record", { effort }); st.plan = null; st.job = null; say("🚗 The teacher is driving new tracks. The app records what it sees and how it steers…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  // "I'm the teacher": the player plays any PC game; the app records the screen + their W A S D / Space
  async function teachMe() {
    const game = gameName();
    try { st.status = await api("POST", "/premium/play/teach/record", { teacher: "me", game, seconds: st.meSeconds || 120, layout: st.layout || defaultLayout() }); st.plan = null; st.job = null; say("🙋 Switch to your game now. Recording starts in 5 seconds…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  // ▶ Play for "I'm the teacher": your AI presses W A S D / Space only while your game window is in front
  async function runMine(ref) {
    try { await api("POST", "/premium/play/teach/run", { job_id: ref || st.job.job_id, window: (st.runWindow || gameName()).trim(), minutes: st.runMinutes || 10, accept_responsibility: !!st.runOk }); say("▶ Click your game window: your AI plays while it is in front."); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function stopRun() { try { await api("POST", "/premium/play/teach/stop"); } catch (e) { say(errText(e), true); } refresh(); }
  async function mmoPlan() {
    try { st.mmoPlan = await api("POST", "/premium/play/teach/mmo_plan", { dataset_id: st.status.dataset_id, game: st.status.game, effort: st.status.effort || "balanced" }); say(""); }
    catch (e) { say(errText(e), true); }
    render();
  }
  async function approveMmo() {
    try { await api("POST", "/premium/play/teach/mmo_train", { plan: st.mmoPlan.plan, approved_hash: st.mmoPlan.plan_hash }); say("🧠 Training your MMORPG AI…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function proposePlan() {
    try { st.plan = await api("POST", "/premium/plan", { selection: st.status.selection }); say(""); }
    catch (e) { say(errText(e), true); }
    render();
  }
  async function approve() {
    try { st.job = (await api("POST", "/premium/jobs", { plan: st.plan.plan, approved_hash: st.plan.plan_hash })).job; say("🧠 Training your AI. This takes a while on a normal PC…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function test() {
    try { st.status = await api("POST", "/premium/play/teach/test", { job_id: st.job.job_id }); say("🏁 Your AI is driving 5 tracks it never saw…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function play(policy_id) {
    try { await api("POST", "/premium/play/start", { policy_id, seed: Math.floor(Math.random() * 100000) }); say("▶ Your AI is driving in the game window. Press ■ Stop any time."); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function stop() { try { await api("POST", "/premium/play/stop"); } catch (e) { say(errText(e), true); } refresh(); }

  // ▶ Play my game form (single-move and MMORPG models alike)
  function playForm(s, ref, note) {
    const rs = s.run || {};
    const on = ["starting", "running", "paused"].includes(rs.state);
    if (on) return [h("p", { class: rs.state === "paused" ? "tp-fail" : "tp-pass" }, rs.state === "paused" ? "⏸ Paused: " + (rs.why || "") : `▶ Your AI is playing ${s.game}` + (rs.move ? ` (now: ${rs.move.replace(/_/g, " ")})` : "")),
      h("p", { class: "ms-dim" }, note), h("button", { type: "button", class: "ms-btn ms-btn--stop", onclick: stopRun }, "■ Stop")];
    return [h("label", { class: "tp-field" }, "Game window ", h("input", { type: "text", maxlength: "60", value: st.runWindow || gameName(), oninput: (e) => { st.runWindow = e.target.value; } })),
      h("label", { class: "tp-field" }, "Play for ", h("select", { onchange: (e) => { st.runMinutes = Number(e.target.value); } },
        [[5, "5 minutes"], [10, "10 minutes"], [30, "30 minutes"]].map(([v, l]) => h("option", { value: v, selected: (st.runMinutes || 10) === v }, l)))),
      h("label", { class: "tp-accept" }, h("input", { type: "checkbox", checked: !!st.runOk, onchange: (e) => { st.runOk = e.target.checked; render(); } }),
        " Many online games forbid bots and can ban your account. I use this on my own PC at my own responsibility."),
      rs.state === "error" ? h("p", { class: "ms-msg bad" }, rs.why || "") : rs.state === "stopped" ? h("p", { class: "ms-dim" }, "Stopped: " + (rs.why || "")) : null,
      h("button", { type: "button", class: "ms-btn ms-btn--play", disabled: !st.runOk, onclick: () => runMine(ref) }, "▶ Play my game")];
  }

  // ------------------------------------------------------------ render
  function step(n, title, state, ...body) {
    return h("section", { class: "tp-step " + state, "aria-label": `Step ${n}: ${title}` },
      h("div", { class: "tp-num", "aria-hidden": "true" }, state === "done" ? "✓" : String(n)),
      h("div", { class: "tp-body" }, h("h4", {}, title), ...body));
  }
  function bar(done, total) {
    const p = total ? Math.round((100 * done) / total) : 0;
    return h("div", { class: "tp-bar", role: "progressbar", "aria-valuenow": p, "aria-valuemin": 0, "aria-valuemax": 100 }, h("span", { style: `width:${p}%` }));
  }

  function render() {
    const r = st.mount; if (!r || !r.isConnected) return;
    const s = st.status || {}, phase = s.phase || "idle", job = st.job;
    r.replaceChildren();
    r.appendChild(h("div", { class: "tp-head" },
      h("h3", {}, "🎮 Teach your AI to play"),
      h("p", { class: "ms-dim" }, "Four steps, all on this PC: you play, your AI learns your moves, it gets checked, then it's ready."),
    ));
    r.appendChild(h("div", { class: "ms-msg" + (st.bad ? " bad" : ""), role: "status", "aria-live": "polite" }, st.msg));

    // 1 Teach: the game's teacher (CarRacing) or "I'm the teacher" (any PC game)
    const me = s.teacher === "me" || (phase === "idle" && st.teacher === "me");
    const recorded = ["recorded", "testing", "tested"].includes(phase) || !!job;
    const g = activeGame();
    const gameLine = st.editGame || !g
      ? h("label", { class: "tp-field" }, "Game ", h("input", { type: "text", maxlength: "40", placeholder: "e.g. My racing game", value: st.meGame || g, oninput: (e) => { st.meGame = e.target.value; } }))
      : h("p", { class: "tp-game" }, h("span", {}, "🙋 You teach: "), h("strong", {}, g), " ",
        h("button", { type: "button", class: "tp-link", onclick: () => { st.editGame = true; render(); } }, "change"));
    const practice = h("p", { class: "ms-dim tp-practice" }, "No game ready? ",
      h("button", { type: "button", class: "tp-link", onclick: () => { st.teacher = st.teacher === "game" ? "me" : "game"; render(); } },
        st.teacher === "game" ? "← Teach my own game instead" : "Try the practice game (a free racing game that teaches itself)"));
    const meForm = [
      gameLine,
      h("label", { class: "tp-field" }, "How long ", h("select", { onchange: (e) => { st.meSeconds = Number(e.target.value); } },
        [[120, "2 minutes"], [300, "5 minutes"], [600, "10 minutes"]].map(([v, l]) => h("option", { value: v, selected: st.meSeconds === v }, l)))),
      h("label", { class: "tp-field" }, "Keys ", h("select", { onchange: (e) => { st.layout = e.target.value; } },
        [["wasd", "W A S D + Space"], ["mmorpg", "MMORPG: W A S D + Space + skills 1-5 + Tab + E"]].map(([v, l]) => h("option", { value: v, selected: (st.layout || defaultLayout()) === v }, l)))),
      h("p", { class: "ms-dim" }, "Just play. The app watches your screen and your keys. It never presses keys for you, and nothing leaves your PC."),
      h("p", { class: "ms-dim" }, "PC games only: on a console the app can't see your controller."),
      h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: teachMe }, "Start (5 second countdown)")];
    r.appendChild(step(1, "Teach", ["recording", "countdown"].includes(phase) ? "now" : recorded ? "done" : "now",
      phase === "countdown" ? h("p", { class: "tp-pass" }, "🙋 Switch to your game… recording starts in a few seconds.")
        : phase === "recording" && s.teacher === "me" ? [h("p", {}, `🔴 Recording your play in ${s.game}: ${s.done || 0} pictures`), bar(s.done, s.total),
          h("button", { type: "button", class: "ms-btn", onclick: async () => { try { await api("POST", "/premium/play/teach/stop"); } catch (e) { say(errText(e), true); } refresh(); } }, "■ Stop recording")]
        : phase === "recording" ? [h("p", {}, `The teacher is driving track ${s.done || 0} of ${s.total}…`), bar(s.done, s.total)]
          : recorded && s.frames ? h("p", { class: "ms-dim" }, s.teacher === "me" ? `Recorded ${s.frames.toLocaleString()} pictures of your play in ${s.game}.` : `Recorded ${s.frames.toLocaleString()} pictures on ${s.total} new tracks.`)
            : [...(st.teacher === "me" ? [...meForm, practice] : [h("p", { class: "ms-dim" }, "Practice game: its built-in driver shows the way while the app records the picture and the steering."), practice,
              h("div", { class: "ms-actions" },
                h("button", { type: "button", class: "ms-btn", onclick: () => teach("quick") }, "Quick (12 tracks)"),
                h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => teach("balanced") }, "Start teaching (24 tracks)"))])]));

    // MMORPG recording: the MMORPG trainer (many actions at once + the mouse), started only with the approved plan hash
    if (s.teacher === "me" && s.layout === "mmorpg" && recorded) {
      const m = s.mmo || {};
      const done = m.phase === "trained", ok = done && m.accepted;
      r.appendChild(step(2, "Train", done ? "done" : "now",
        m.phase === "training" ? [h("p", {}, "🧠 Training your MMORPG AI (keys, skills and mouse)…"), h("div", { class: "tp-bar busy" }, h("span", {}))]
          : m.phase === "error" ? h("p", { class: "ms-msg bad" }, m.error || "")
            : done ? h("p", { class: "ms-dim" }, "✓ Training finished.")
              : st.mmoPlan ? [h("p", {}, `Plan: ${st.mmoPlan.plan.effort} effort, ${st.mmoPlan.plan.epochs} rounds, learns ${st.mmoPlan.plan.actions} MMORPG actions and your mouse.`),
                h("p", { class: "ms-dim" }, "Training starts only with this exact plan. It is tested on parts of your play it never saw."),
                h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: approveMmo }, "Approve and train")]
                : h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: mmoPlan }, "Show the training plan")));
      r.appendChild(step(3, "Check", !done ? "later" : "done",
        !done ? h("p", { class: "ms-dim" }, "After training.")
          : ok ? [h("p", { class: "tp-pass" }, `✓ Your AI copies your moves better than "always do the usual" (${(m.test || {}).micro_f1} vs ${(m.baseline || {}).micro_f1})`),
            h("p", { class: "ms-dim" }, "Tested on parts of your play it never saw. Saved in My models as \"testing\".")]
            : [h("p", { class: "tp-fail" }, "Not yet: it did not beat \"always do the usual\"."), h("p", { class: "ms-dim" }, (m.reasons || []).join("; ") + " Record more play and try again.")]));
      const ref = ok && m.bundle ? "mmo:" + String(m.bundle).split(/[\\/]/).pop() : "";
      r.appendChild(step(4, "▶ Play", ok ? "now" : "later", ok ? playForm(s, ref, "Your AI presses many keys at once and moves the mouse, only while your game window is in front.") : h("p", { class: "ms-dim" }, "After your AI passes its check.")));
      return;
    }

    // 2 Train
    const trained = !!job && job.state === "review_ready";
    r.appendChild(step(2, "Train", !recorded ? "later" : trained ? "done" : "now",
      !recorded ? h("p", { class: "ms-dim" }, "After teaching.")
        : job ? (job.state === "review_ready" ? h("p", { class: "ms-dim" }, "✓ Your AI passed the training check.")
          : finished(job) ? h("p", { class: "ms-msg bad" }, `Training ended: ${job.state}. ${job.reason || ""}`)
            : [h("p", {}, "Training… (" + job.state + ")"), h("div", { class: "tp-bar busy" }, h("span", {}))])
          : st.plan ? [h("p", {}, `Plan: ${st.plan.plan.effort} effort, learns ${((st.plan.plan.label_schema || {}).classes || []).length || 5} steering moves from your recording.`),
            h("p", { class: "ms-dim" }, "Training starts only with this exact plan."),
            h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: approve }, "Approve and train")]
            : h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: proposePlan }, "Show the training plan")));

    // 3 Check. "I'm the teacher" games have no driving test yet: the honest check is on pictures it never saw.
    if (s.teacher === "me") {
      const t = (job && job.metrics && job.metrics.test) || {};
      const cand = t.candidate || {}, base = t.baseline_majority || {};
      r.appendChild(step(3, "Check", !trained ? "later" : "done",
        !trained ? h("p", { class: "ms-dim" }, "After training.")
          : [h("p", { class: "tp-pass" }, `✓ Your AI copies your moves on ${pct(cand.accuracy)} of pictures it never saw`),
            h("p", { class: "ms-dim" }, `Always pressing your most common key would score ${pct(base.accuracy)}. This is a picture check only: we can't test it playing ${s.game} yet.`)]));
      r.appendChild(step(4, "▶ Play", !trained ? "later" : "now", !trained ? h("p", { class: "ms-dim" }, "After your AI passes its check.") : playForm(s, st.job && st.job.job_id, "It presses keys only while your game window is in front. Click another window to pause it.")));
      return;
    }

    // 3 Play test
    const tested = phase === "tested";
    r.appendChild(step(3, "Driving test", !trained ? "later" : tested ? "done" : "now",
      !trained ? h("p", { class: "ms-dim" }, "After training.")
        : phase === "testing" ? [h("p", {}, `Driving test ${Math.ceil((s.done || 0) / 2)} of ${(s.total || 10) / 2}…`), bar(s.done, s.total)]
          : tested ? h("div", {}, h("p", { class: s.verdict === "PASS" ? "tp-pass" : "tp-fail" }, s.verdict === "PASS" ? "🏆 Passed!" : "Not yet: it needs more practice."),
            h("p", { class: "ms-dim" }, `Your AI drove ${pct(s.student && s.student.progress)} of each new track (driving straight: ${pct(s.straight && s.straight.progress)}), on the grass ${pct(s.student && s.student.grass)} of the time.`),
            h("p", { class: "ms-dim" }, "Rule: " + (s.rule || "")))
            : [h("p", { class: "ms-dim" }, "Your AI drives 5 tracks it never saw. It passes if it clearly beats driving straight and stays on the road."),
              h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: test }, "Start the driving test")]));

    // 4 Play
    const mine = (s.mine || []).filter((m) => m.verdict === "PASS");
    const running = st.play && st.play.state === "running";
    r.appendChild(step(4, "▶ Play", mine.length ? "now" : "later",
      !mine.length ? h("p", { class: "ms-dim" }, "After your AI passes its driving test.")
        : mine.map((m) => h("div", { class: "tp-mine" },
          h("span", {}, `🚗 My AI (${pct(m.student && m.student.progress)} of new tracks)`, !m.playable && m.reason ? h("span", { class: "ms-dim tp-why" }, " · " + m.reason) : null),
          running && st.play.policy_id === m.policy_id
            ? h("button", { type: "button", class: "ms-btn ms-btn--stop", onclick: stop }, "■ Stop")
            : h("button", { type: "button", class: "ms-btn ms-btn--play", disabled: !m.playable || running, title: m.reason || "Your AI drives in its own window", onclick: () => play(m.policy_id) }, "▶ Play")))));
  }

  // mounted by the Premium AutoTeach tab ("What should your AI learn?" -> To play the game)
  window.teachPlay = { mount: (el) => { st.mount = el; render(); refresh(); } };
})();
