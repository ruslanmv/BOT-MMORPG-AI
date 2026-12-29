/* Premium AutoTeach -> "What should your AI learn?" -> 🎮 To play the game. docs/teach-to-play.md
 *
 * Any PC game ("I'm the teacher", the default):
 * 1 Teach: you play; the app looks at your game window and at your keys and mouse. It never presses anything here.
 * 2 Train: a plan you approve (its hash is checked), with time left and a Cancel button.
 * 3 Check: on parts of your play the AI never saw, key by key, against the best guess without looking.
 * 4 ▶ Play: your AI presses keys in your game window; practice mode presses nothing; touch your keys to take over.
 * Your recordings and AIs stay in the list below, also after the app was closed.
 *
 * Practice game (CarRacing): the simulator's teacher drives, the usual AutoTeach plan and gate, a driving test.
 * Only premium_api is used; the DOM is built with textContent only. Nothing is uploaded.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  // the same job states as the Premium screen: review_ready = trained and passed the gate (not activated)
  const DONE = new Set(["review_ready", "rejected", "failed", "cancelled", "blocked"]);
  const finished = (job) => !!job && (job.terminal === true || DONE.has(job.state));
  const st = { mount: null, layout: "", teacher: "me", meGame: "", editGame: false, meSeconds: 300, effort: "balanced", status: null, lib: null, rec: null, ai: null, plan: null, mmoPlan: null, job: null, msg: "", bad: false, timer: null, play: null };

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
  const gameName = () => (st.meGame || activeGame().replace(/^[^\p{L}\p{N}]+/u, "") || "my game").trim();
  function say(text, bad) { st.msg = text || ""; st.bad = !!bad; render(); }
  const pct = (x) => Math.round((x || 0) * 100) + "%";
  const points = (x) => Math.round((x || 0) * 100);
  const NICE = { LMB: "left mouse", RMB: "right mouse", MMB: "wheel button", ScrollUp: "wheel up", ScrollDown: "wheel down", Mouse4: "mouse button 4", Mouse5: "mouse button 5" };
  // "RMB:hold": the same button, held down instead of clicked (turning the camera)
  const nice = (k) => { const held = k.endsWith(":hold"), n = held ? k.slice(0, -5) : k; return (NICE[n] || n) + (held ? " (held)" : ""); };
  const clock = (t) => { t = Math.max(0, Math.round(t || 0)); return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
  const about = (t) => (t < 90 ? "about a minute" : t < 5400 ? `about ${Math.round(t / 60)} minutes` : `about ${Math.round(t / 360) / 10} hours`);
  const day = (t) => (t ? new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

  // ------------------------------------------------------------ data
  async function loadLibrary() {
    try { st.lib = await api("GET", "/premium/play/teach/library"); } catch (_) { st.lib = null; }
  }
  async function refresh() {
    try {
      const was = st.status || {};
      st.status = await api("GET", "/premium/play/teach/status");
      const now = st.status;
      // "Recording starts…", "Your AI is learning…": gone as soon as that is over
      const over = (a, b, busy) => busy.includes(a) && a !== b;
      if (over(was.phase, now.phase, ["countdown", "recording", "testing"]) || over((was.mmo || {}).phase, (now.mmo || {}).phase, ["training"])
        || over((was.run || {}).state, (now.run || {}).state, ["starting"]) || (["running", "paused"].includes((was.run || {}).state) && ["stopped", "error", "idle"].includes((now.run || {}).state))) { st.msg = ""; st.bad = false; }
      if (!st.lib || was.phase !== now.phase || (was.mmo || {}).phase !== (now.mmo || {}).phase) await loadLibrary();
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
  // "I'm the teacher": the player plays any PC game; the app records the game window + their keys and mouse
  async function teachMe() {
    const game = gameName();
    try { st.status = await api("POST", "/premium/play/teach/record", { teacher: "me", game, seconds: st.meSeconds || 300, layout: st.layout || "mmorpg" }); st.plan = null; st.mmoPlan = null; st.job = null; st.rec = null; st.ai = null; say("🙋 Switch to your game now. Recording starts in 5 seconds…"); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  // ▶ Play for "I'm the teacher": your AI presses keys only while your game window is in front; practice presses nothing
  async function runMine(ref, window, practice) {
    try { await api("POST", "/premium/play/teach/run", { job_id: ref || st.job.job_id, window: (st.runWindow || window || gameName()).trim(), minutes: st.runMinutes || 10, accept_responsibility: !!st.runOk, practice: !!practice, unstuck: !!st.unstuck, potion: !!st.potion }); say(practice ? "👀 Click your game window: here you see what your AI would press." : "▶ Click your game window: your AI plays while it is in front."); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function stopRun() { try { await api("POST", "/premium/play/teach/stop"); } catch (e) { say(errText(e), true); } refresh(); }
  async function mmoPlan(rec) {
    try { st.mmoPlan = await api("POST", "/premium/play/teach/mmo_plan", { dataset_id: rec.id, game: rec.game, effort: st.effort }); say(""); }
    catch (e) { say(errText(e), true); }
    render();
  }
  async function approveMmo() {
    try { await api("POST", "/premium/play/teach/mmo_train", { plan: st.mmoPlan.plan, approved_hash: st.mmoPlan.plan_hash }); st.mmoPlan = null; say("🧠 Your AI is learning. You can close your game: that makes it faster."); }
    catch (e) { say(errText(e), true); }
    refresh();
  }
  async function cancelMmo() {
    say("Stopping…");
    try { await api("POST", "/premium/play/teach/cancel"); say(""); } catch (e) { say(errText(e), true); }
    refresh();
  }
  async function remove(kind, id) {
    st.asking = null;
    try { st.lib = await api("POST", "/premium/play/teach/delete", { kind, id }); if (st.rec && st.rec.id === id) st.rec = null; if (st.ai && st.ai.ref === id) st.ai = null; say("Deleted."); }
    catch (e) { say(errText(e), true); }
    render();
  }
  async function proposePlan(rec) {
    try { st.plan = await api("POST", "/premium/plan", { selection: (rec && rec.selection) || st.status.selection }); say(""); }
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

  // ▶ Play my game form (single-move and all-keys AIs alike)
  // 🧪 Drink a potion: show the app once where your health bar is (one picture of your game, kept on this PC)
  async function healthBar(payload) {
    const w = payload.window;
    try {
      let b = await api("POST", "/premium/play/teach/bar", payload);
      while (b.state === "waiting") { st.bar = b; render(); await new Promise((r) => setTimeout(r, 700)); b = await api("POST", "/premium/play/teach/bar", { window: w, ask: true }); }
      st.bar = await api("POST", "/premium/play/teach/bar", { window: w, ask: true }); st.barFor = w;
      if (st.bar.state === "ready" && !payload.box) st.barBox = null;
      say(st.bar.state === "error" ? st.bar.why : "", st.bar.state === "error");
    } catch (e) { say(errText(e), true); }
  }
  // drag a box on the picture; numbers are shares of the picture, so its size on the screen does not matter
  function drawBox(b) {
    const box = h("div", { class: "tp-barbox" }), pic = h("img", { src: b.picture, alt: "Your game: draw a box around the health bar", draggable: "false" });
    const wrap = h("div", { class: "tp-barpic" }, pic, box);
    const show = (q) => { box.style.cssText = q ? `display:block;left:${q[0] * 100}%;top:${q[1] * 100}%;width:${(q[2] - q[0]) * 100}%;height:${(q[3] - q[1]) * 100}%` : "display:none"; };
    const at = (e) => { const r = pic.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map((v) => Math.min(1, Math.max(0, v))); };
    let from = null;
    wrap.addEventListener("pointerdown", (e) => { e.preventDefault(); from = at(e); wrap.setPointerCapture(e.pointerId); });
    wrap.addEventListener("pointermove", (e) => { if (!from) return; const p = at(e); st.barBox = [Math.min(from[0], p[0]), Math.min(from[1], p[1]), Math.max(from[0], p[0]), Math.max(from[1], p[1])]; show(st.barBox); });
    wrap.addEventListener("pointerup", () => { if (from) { from = null; render(); } });
    show(st.barBox);
    return wrap;
  }
  function potionBox(window) {
    const b = st.bar || {}, known = st.barFor === window && b.saved;
    const tick = h("label", { class: "tp-accept" }, h("input", { type: "checkbox", checked: !!st.potion, onchange: (e) => { st.potion = e.target.checked; if (st.potion) healthBar({ window, ask: true }); else render(); } }),
      " 🧪 Drink a potion when health is low.");
    if (!st.potion) return [tick];
    const again = (text) => h("button", { type: "button", class: known ? "tp-link" : "ms-btn", onclick: () => healthBar({ window }) }, text);
    if (b.state === "waiting") return [tick, h("p", { class: "tp-now" }, "Click your game window now, with full health…")];
    if (b.state === "ready") return [tick, h("p", {}, "Draw a box around your whole health bar:"), drawBox(b),
      h("label", { class: "tp-field" }, "Potion key ", h("select", { onchange: (e) => { st.barKey = e.target.value; } }, (b.keys || []).map((k) => h("option", { value: k, selected: k === (st.barKey || "5") }, k)))),
      h("label", { class: "tp-field" }, "Drink below ", h("select", { onchange: (e) => { st.barAt = Number(e.target.value); } }, [0.3, 0.5, 0.7].map((v) => h("option", { value: v, selected: v === (st.barAt || 0.5) }, pct(v))))),
      h("div", { class: "ms-actions" }, h("button", { type: "button", class: "ms-btn ms-btn--primary", disabled: !st.barBox, onclick: () => healthBar({ window, box: st.barBox, key: st.barKey || "5", at: st.barAt || 0.5 }) }, "Save"), again("New picture"))];
    if (known) return [tick, h("p", { class: "ms-dim" }, `✓ Presses ${b.saved.key} below ${pct(b.saved.at)} health. `, again("Change"))];
    return [tick, h("div", { class: "ms-actions" }, again("Show it my health bar"))];
  }

  // after a session: what happened, only things the app really counted
  function sumUp(rs) {
    const m = rs.summary; if (!m || !(m.ai_s || m.you_s) || !["stopped", "error"].includes(rs.state)) return null;
    const times = (n, one, many) => (n === 1 ? one : many.replace("#", n));
    const lines = [`🤖 Your AI ${rs.practice ? "practised" : "played"} ${clock(m.ai_s)}`,
      m.takeovers ? "🙋 " + times(m.takeovers, "You took over once", "You took over # times") + ` (${clock(m.you_s)})` : null,
      m.potions ? "🧪 " + times(m.potions, "1 potion", "# potions") : null,
      typeof m.stuck === "number" ? (m.stuck ? "🧗 " + times(m.stuck, "Stuck once", "Stuck # times") : "🧗 Never stuck") : null];
    return h("div", { class: "tp-sum" }, h("strong", {}, rs.practice ? "Your practice" : "Your session"), h("ul", {}, lines.filter(Boolean).map((l) => h("li", {}, l))),
      m.takeovers > 2 ? h("p", { class: "ms-dim" }, "Tip: you took over often. Record more play in those places, then train again.") : null);
  }

  function playForm(s, ref, game, window) {
    const rs = s.run || {};
    const on = ["starting", "running", "paused"].includes(rs.state);
    const stopKey = rs.stop_key ? ` or press ${rs.stop_key} in the game` : "";
    if (on) return [
      h("p", { class: rs.state === "paused" ? "tp-fail" : "tp-pass" },
        rs.state === "paused" ? "⏸ Waiting: " + (rs.why || "") : rs.practice ? `👀 Practice in ${game}: nothing is pressed` : `▶ Your AI is playing ${game}`),
      rs.note ? h("p", { class: "ms-dim" }, (/potion/.test(rs.note) ? "🧪 " : "🧗 ") + rs.note) : null,
      typeof rs.health === "number" ? h("p", { class: "ms-dim" }, "Health: " + pct(rs.health)) : null,
      rs.state === "running" && rs.move ? h("p", { class: "tp-now" }, (rs.practice ? "It would press: " : "Now: ") + (rs.move === "none" ? "nothing" : rs.move.split(" + ").map((k) => nice(k).replace(/_/g, " ")).join(" + "))) : null,
      h("p", { class: "ms-dim" }, "Touch your keys or mouse any time: your AI lets go at once and goes on two seconds after you stop."),
      h("button", { type: "button", class: "ms-btn ms-btn--stop", onclick: stopRun }, "■ Stop"), stopKey ? h("span", { class: "ms-dim" }, stopKey) : null];
    return [
      h("label", { class: "tp-field" }, "Game window ", h("input", { type: "text", maxlength: "60", value: st.runWindow || window || game, oninput: (e) => { st.runWindow = e.target.value; } })),
      h("label", { class: "tp-field" }, "Play for ", h("select", { onchange: (e) => { st.runMinutes = Number(e.target.value); } },
        [[5, "5 minutes"], [10, "10 minutes"], [30, "30 minutes"]].map(([v, l]) => h("option", { value: v, selected: (st.runMinutes || 10) === v }, l)))),
      h("label", { class: "tp-accept" }, h("input", { type: "checkbox", checked: !!st.runOk, onchange: (e) => { st.runOk = e.target.checked; render(); } }),
        " Many online games forbid bots and can ban your account. I use this on my own PC at my own responsibility."),
      h("label", { class: "tp-accept" }, h("input", { type: "checkbox", checked: !!st.unstuck, onchange: (e) => { st.unstuck = e.target.checked; } }),
        " 🧗 Get unstuck: if it runs into a wall, it steps back and tries another way."),
      ...potionBox(st.runWindow || window || game),
      rs.state === "error" ? h("p", { class: "ms-msg bad" }, rs.why || "") : rs.state === "stopped" ? h("p", { class: "ms-dim" }, "Stopped: " + (rs.why || "")) : null,
      sumUp(rs),
      h("div", { class: "ms-actions" },
        h("button", { type: "button", class: "ms-btn", onclick: () => runMine(ref, window, true) }, "👀 Practice (presses nothing)"),
        h("button", { type: "button", class: "ms-btn ms-btn--play", disabled: !st.runOk, onclick: () => runMine(ref, window, false) }, "▶ Play my game")),
      h("p", { class: "ms-dim" }, "It presses keys only while your game window is in front. Click another window to pause it. Touch your keys or mouse to take over.")];
  }

  // Key by key: how often you pressed it, how often your AI did, how many at the right moment
  function keyTable(keys, tooRare, aim) {
    const rows = Object.entries(keys || {}).filter(([, r]) => r && r.you > 0).sort((x, y) => y[1].you - x[1].you);
    const rare = Object.entries(tooRare || {});
    return [
      aim && aim.clicks ? h("p", { class: "ms-dim" }, `🖱 It points at the right place in ${pct(aim.right_place)} of ${aim.clicks} clicks (always clicking your most common place: ${pct(aim.always_same_place)}).`) : null,
      rows.length ? h("details", { class: "tp-keys", open: rows.length <= 6 }, h("summary", {}, `Key by key (${rows.length})`),
        h("table", {}, h("thead", {}, h("tr", {}, ["Key", "You", "Your AI", "Right"].map((t) => h("th", { scope: "col" }, t)))),
          h("tbody", {}, rows.slice(0, 24).map(([k, r]) => h("tr", {},
            h("th", { scope: "row" }, nice(k)),
            h("td", {}, r.kind === "hold" ? `held ${clock(r.you / 10)}` : `${r.you}×`),
            h("td", {}, r.kind === "hold" ? `held ${clock(r.ai / 10)}` : `${r.ai}×`),
            h("td", { class: r.f1 >= 0.6 ? "good" : r.f1 >= 0.3 ? "" : "weak" }, pct(r.you ? r.right / r.you : 0))))))) : null,
      rare.length ? h("p", { class: "ms-dim" }, "Used too rarely to learn: " + rare.slice(0, 12).map(([k, n]) => `${nice(k)} (${n}×)`).join(", ") + ". Record more play where you use them.") : null];
  }

  // Your recordings and AIs, also after the app was closed
  function libraryBox() {
    const lib = st.lib; if (!lib || (!lib.recordings.length && !lib.ais.length)) return null;
    const bin = (kind, id, what) => st.asking === id
      ? h("span", { class: "tp-ask" }, `Delete ${what}? `, h("button", { type: "button", class: "tp-link", onclick: () => remove(kind, id) }, "Yes, delete"), " ", h("button", { type: "button", class: "tp-link", onclick: () => { st.asking = null; render(); } }, "Keep"))
      : h("button", { type: "button", class: "tp-link", "aria-label": `Delete ${what}`, onclick: () => { st.asking = id; render(); } }, "Delete");
    return h("section", { class: "tp-lib", "aria-label": "My recordings and AIs" },
      lib.ais.length ? [h("h4", {}, "🤖 My AIs"), lib.ais.map((a) => h("div", { class: "tp-row" },
        h("span", {}, h("strong", {}, a.game), h("span", { class: "ms-dim" }, ` ${day(a.created)} · ${points(a.score)} points (without looking: ${points(a.baseline)})`)),
        h("span", { class: "tp-rowbtns" }, h("button", { type: "button", class: "ms-btn", onclick: () => { st.ai = a; st.rec = null; st.runWindow = ""; say(""); st.mount.scrollIntoView({ block: "start" }); } }, "▶ Use it"),
          a.ref.startsWith("mmo:") ? bin("ai", a.ref, "this AI") : null)))] : null,
      lib.recordings.length ? [h("h4", {}, "🎥 My recordings"), lib.recordings.map((r) => h("div", { class: "tp-row" },
        h("span", {}, h("strong", {}, r.game), h("span", { class: "ms-dim" }, ` ${day(r.created)} · ${r.minutes < 1 ? "under a minute" : r.minutes + " min"} · ${r.layout === "mmorpg" ? "all keys + mouse" : "W A S D"}`)),
        h("span", { class: "tp-rowbtns" }, h("button", { type: "button", class: "ms-btn", onclick: () => { st.rec = r; st.ai = null; st.plan = null; st.mmoPlan = null; st.job = null; say(""); st.mount.scrollIntoView({ block: "start" }); } }, "Train with it"),
          bin("recording", r.id, "this recording"))))] : null,
      h("p", { class: "ms-dim" }, "Everything here stays on your PC."));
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
      h("p", { class: "ms-dim" }, "Four steps, all on this PC: you play, your AI learns your moves, it gets checked, then it plays."),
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
    const fresh = s.teacher === "me" && phase === "recorded" && s.dataset_id
      ? { id: s.dataset_id, game: s.game, layout: s.layout, frames: s.frames, selection: s.selection } : null;
    const rec = st.ai ? null : st.rec || fresh;  // the recording to train with: the new one, or one from the list
    const meForm = [
      gameLine,
      h("label", { class: "tp-field" }, "How long ", h("select", { onchange: (e) => { st.meSeconds = Number(e.target.value); } },
        [[120, "2 minutes"], [300, "5 minutes"], [600, "10 minutes"], [1200, "20 minutes"], [1800, "30 minutes"]].map(([v, l]) => h("option", { value: v, selected: st.meSeconds === v }, l)))),
      h("label", { class: "tp-field" }, "Keys ", h("select", { onchange: (e) => { st.layout = e.target.value; } },
        [["mmorpg", "All my keys + mouse"], ["wasd", "Only W A S D + Space"]].map(([v, l]) => h("option", { value: v, selected: (st.layout || "mmorpg") === v }, l)))),
      h("ol", { class: "tp-tips" }, h("li", {}, "Open your game and log in first."), h("li", {}, "Press Start here, then click your game. A sound tells you it begins."),
        h("li", {}, "Do one thing again and again, like farming one place. That is what your AI learns."), h("li", {}, "Record a few times: your AI learns from all recordings of this game.")),
      h("p", { class: "ms-dim" }, "The app looks at your game window only and never saves what you type in the chat. It never presses keys for you while you teach, and nothing leaves your PC."),
      h("p", { class: "ms-dim" }, "PC games only: on a console the app can't see your controller."),
      h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: teachMe }, "Start (5 second countdown)")];
    const again = h("button", { type: "button", class: "tp-link", onclick: () => { st.rec = null; st.ai = null; st.again = true; render(); } }, "Record more");
    const recording = ["recording", "countdown"].includes(phase);
    if (recording) st.again = false;
    const showForm = !recording && (st.again || (!recorded && !rec && !st.ai));
    const seenKeys = Object.entries(s.keys || {}).sort((x, y) => y[1] - x[1]).slice(0, 10);
    r.appendChild(step(1, "Teach", recording ? "now" : showForm ? "now" : "done",
      phase === "countdown" ? h("p", { class: "tp-pass" }, "🙋 Click your game now… recording starts in a few seconds.")
        : phase === "recording" && s.teacher === "me" ? [
          h("p", { class: s.paused ? "tp-fail" : "" }, s.paused ? "⏸ Waiting: " + s.paused : `🔴 Recording ${(s.window && s.window.title) || s.game}`),
          bar(s.done, s.total), h("p", { class: "ms-dim" }, `${clock((s.done || 0) / 10)} of ${clock((s.total || 0) / 10)}`),
          s.layout === "mmorpg" ? h("p", { class: "tp-now" }, seenKeys.length ? "I see: " + seenKeys.map(([k]) => nice(k)).join(", ") : "No keys yet: play with keyboard and mouse.") : null,
          h("button", { type: "button", class: "ms-btn", onclick: async () => { try { await api("POST", "/premium/play/teach/stop"); } catch (e) { say(errText(e), true); } refresh(); } }, "■ Stop recording"), h("span", { class: "ms-dim" }, " What you recorded is kept.")]
        : phase === "recording" ? [h("p", {}, `The teacher is driving track ${s.done || 0} of ${s.total}…`), bar(s.done, s.total)]
          : showForm ? (st.teacher === "me" ? [phase === "error" && s.teacher === "me" ? h("p", { class: "ms-msg bad" }, s.error || "") : null, ...meForm, practice] : [phase === "error" ? h("p", { class: "ms-msg bad" }, s.error || "") : null, h("p", { class: "ms-dim" }, "Practice game: its built-in driver shows the way while the app records the picture and the steering."), practice,
            h("div", { class: "ms-actions" },
              h("button", { type: "button", class: "ms-btn", onclick: () => teach("quick") }, "Quick (12 tracks)"),
              h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => teach("balanced") }, "Start teaching (24 tracks)"))])
            : st.ai ? [h("p", { class: "ms-dim" }, `Your AI for ${st.ai.game}, taught on ${day(st.ai.created)}.`), again]
              : rec ? [h("p", { class: "ms-dim" }, `Your recording of ${rec.game}` + (rec.frames ? `: ${clock(rec.frames / 10)} of play.` : rec.created ? ` from ${day(rec.created)}.` : ".")), again]
                : h("p", { class: "ms-dim" }, s.frames ? `Recorded ${s.frames.toLocaleString()} pictures on ${s.total} new tracks.` : "✓")));
    const end = () => { const box = libraryBox(); if (box) r.appendChild(box); };
    if (showForm || recording) {
      r.appendChild(step(2, "Train", "later", h("p", { class: "ms-dim" }, "After teaching.")));
      r.appendChild(step(3, "Check", "later", h("p", { class: "ms-dim" }, "After training.")));
      r.appendChild(step(4, "▶ Play", "later", h("p", { class: "ms-dim" }, "After your AI passes its check.")));
      end(); return;
    }

    // an AI from the list: straight to ▶ Play
    if (st.ai) {
      const a = st.ai;
      r.appendChild(step(2, "Train", "done", h("p", { class: "ms-dim" }, "✓ Done.")));
      r.appendChild(step(3, "Check", "done", h("p", { class: "tp-pass" }, `✓ ${points(a.score)} points (without looking at the picture: ${points(a.baseline)})`), ...keyTable(a.check, a.too_rare, a.aim)));
      r.appendChild(step(4, "▶ Play", "now", ...playForm(s, a.ref, a.game, a.window)));
      end(); return;
    }

    // "All my keys + mouse": every key is learned at once, started only with the approved plan hash
    if (rec && rec.layout === "mmorpg") {
      const all = s.mmo || {}, m = all.dataset_id === rec.id || all.phase === "training" ? all : {};
      const done = m.phase === "trained", ok = done && m.accepted, pr = m.progress || {};
      const p = st.mmoPlan && st.mmoPlan.plan;
      const efforts = h("label", { class: "tp-field" }, "Training ", h("select", { onchange: (e) => { st.effort = e.target.value; if (st.mmoPlan) mmoPlan(rec); } },
        [["quick", "Quick"], ["balanced", "Normal"], ["thorough", "Long (best)"]].map(([v, l]) => h("option", { value: v, selected: st.effort === v }, l))));
      const planBox = p ? [h("p", {}, `Plan: your AI learns from ${p.datasets.length === 1 ? "this recording" : `all ${p.datasets.length} recordings of this game`} (${clock(p.pictures / 10)} of play), up to ${p.epochs} rounds.`), efforts,
        h("p", { class: "ms-dim" }, "Training starts only with this exact plan. Your AI is then checked on parts of your play it never saw."),
        h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: approveMmo }, "Approve and train")]
        : [efforts, h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => mmoPlan(rec) }, "Show the training plan")];
      r.appendChild(step(2, "Train", done && !p ? "done" : "now",
        m.phase === "training" ? [
          h("p", {}, pr.stage === "loading" ? "📂 Reading your recording…" : pr.stage === "checking" ? "🔎 Checking on parts it never saw…" : pr.stage === "saving" ? "💾 Saving your AI…"
            : `🧠 Training: ${pct(pr.share)}` + (pr.left_s > 0 && pr.share > 0.02 ? `, ${about(pr.left_s)} left` : "") + (pr.device === "cuda" ? " (on your graphics card)" : "")),
          pr.stage === "training" ? bar(pr.share || 0, 1) : h("div", { class: "tp-bar busy" }, h("span", {})),
          h("button", { type: "button", class: "ms-btn", onclick: cancelMmo }, "■ Cancel")]
          : m.phase === "error" ? [h("p", { class: "ms-msg bad" }, m.error || "Training stopped."), ...planBox]
            : m.phase === "cancelled" ? [h("p", { class: "ms-dim" }, "You stopped the training. Your recording is still here."), ...planBox]
              : done && !p ? [h("p", { class: "ms-dim" }, "✓ Training finished."), h("button", { type: "button", class: "tp-link", onclick: () => mmoPlan(rec) }, "Train again")]
                : planBox));
      const score = m.test || {}, guess = m.baseline || {};
      r.appendChild(step(3, "Check", !done ? "later" : "done",
        !done ? h("p", { class: "ms-dim" }, "After training.")
          : ok ? [h("p", { class: "tp-pass" }, `✓ Your AI plays like you: ${points(score.micro_f1)} points`),
            h("p", { class: "ms-dim" }, `Checked on parts of your play it never saw. The best guess without looking at the picture gets ${points(guess.micro_f1)}.`), ...keyTable(m.keys, m.too_rare, m.aim)]
            : [h("p", { class: "tp-fail" }, `Not yet: ${points(score.micro_f1)} points. Without looking at the picture you get ${points(guess.micro_f1)}.`),
              h("p", { class: "ms-dim" }, "Record more play of the same thing (10 minutes is good), then train again: your AI learns from all recordings."), ...keyTable(m.keys, m.too_rare, m.aim)]));
      const ref = ok && m.bundle ? "mmo:" + String(m.bundle).split(/[\\/]/).pop() : "";
      r.appendChild(step(4, "▶ Play", ok ? "now" : "later", ...(ok ? playForm(s, ref, rec.game, (s.window && s.window.title) || "") : [h("p", { class: "ms-dim" }, "After your AI passes its check.")])));
      end(); return;
    }

    // 2 Train
    const trained = !!job && job.state === "review_ready";
    const mine4 = !!rec;  // a W A S D recording of the player (else: the practice game)
    r.appendChild(step(2, "Train", !recorded && !rec ? "later" : trained ? "done" : "now",
      !recorded && !rec ? h("p", { class: "ms-dim" }, "After teaching.")
        : job ? (job.state === "review_ready" ? h("p", { class: "ms-dim" }, "✓ Your AI passed the training check.")
          : finished(job) ? h("p", { class: "ms-msg bad" }, `Training ended: ${job.state}. ${job.reason || ""}`)
            : [h("p", {}, "Training… (" + job.state + ")"), h("div", { class: "tp-bar busy" }, h("span", {}))])
          : st.plan ? [h("p", {}, `Plan: ${st.plan.plan.effort} effort, learns ${((st.plan.plan.label_schema || {}).classes || []).length || 5} moves from ${mine4 ? "your recording" : "the recording"}.`),
            h("p", { class: "ms-dim" }, "Training starts only with this exact plan."),
            h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: approve }, "Approve and train")]
            : h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => proposePlan(rec) }, "Show the training plan")));

    // 3 Check. "I'm the teacher" games have no driving test yet: the honest check is on pictures it never saw.
    if (rec) {
      const t = (job && job.metrics && job.metrics.test) || {};
      const cand = t.candidate || {}, base = t.baseline_majority || {};
      r.appendChild(step(3, "Check", !trained ? "later" : "done",
        !trained ? h("p", { class: "ms-dim" }, "After training.")
          : [h("p", { class: "tp-pass" }, `✓ Your AI copies your moves on ${pct(cand.accuracy)} of pictures it never saw`),
            h("p", { class: "ms-dim" }, `Always pressing your most common key would score ${pct(base.accuracy)}. This is a picture check only: we can't test it playing ${rec.game} yet.`)]));
      r.appendChild(step(4, "▶ Play", !trained ? "later" : "now", ...(!trained ? [h("p", { class: "ms-dim" }, "After your AI passes its check.")] : playForm(s, st.job && st.job.job_id, rec.game, rec.window || ""))));
      end(); return;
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
    end();
  }

  // mounted by the Premium AutoTeach tab ("What should your AI learn?" -> To play the game)
  window.teachPlay = { mount: (el) => { st.mount = el; render(); refresh(); } };
})();
