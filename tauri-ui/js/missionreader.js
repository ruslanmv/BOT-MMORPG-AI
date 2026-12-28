/* Premium AutoTeach -> "What should your AI learn?" -> 📜 To read the missions. docs/read-missions.md
 * It only watches: the goal, the mission's name and what people say, read by a local AI on this PC.
 * Only premium_api is used; the DOM is built with textContent only (text from a game is never HTML).
 */
(function () {
  "use strict";
  const st = { mount: null, s: null, window: "", msg: "", online: false, timer: null, asked: "", hits: null };
  async function api(method, path, payload) {
    const t = window.__TAURI__;
    if (!t || !t.invoke) throw new Error("Desktop runtime not available");
    return t.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const d = JSON.parse(s).detail; return typeof d === "string" ? d : s; } catch (_) { return s; }
  }
  function h(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) n.appendChild(typeof kid === "object" ? kid : document.createTextNode(String(kid)));
    return n;
  }
  const ON = ["starting", "reading", "paused"];
  const SCENE = { playing: "🎮 Playing", driving: "🚗 Driving", talking: "💬 Talking", cutscene: "🎬 A film scene", menu: "☰ Menu", map: "🗺 Map", loading: "⏳ Loading", failed: "❌ Mission failed", passed: "🏆 Mission passed" };
  function game() {
    const p = document.getElementById("active-game-pill");
    return p && p.textContent ? p.textContent.replace(/^[^\p{L}\p{N}]+/u, "").trim() : "";
  }
  function settings(tab) {
    document.getElementById("settings-modal-overlay")?.classList.add("open");
    if (typeof window.switchSettingsTab === "function") window.switchSettingsTab(tab);
  }
  async function refresh() {
    clearTimeout(st.timer);
    if (!st.mount || !st.mount.isConnected) return; // the player went to another screen: the reader itself goes on
    try { st.s = await api("GET", "/premium/mission/status"); } catch (e) { st.msg = errText(e); }
    render();
    if (st.s && ON.includes(st.s.state)) st.timer = setTimeout(refresh, 1000);
  }
  async function send(what, body) {
    st.msg = "";
    st.online = false;
    try { st.s = await api("POST", "/premium/mission/" + what, body); } catch (e) { st.msg = errText(e); st.online = /runs on the internet/.test(st.msg); }
    render(); refresh();
  }
  const link = (text, tab) => h("button", { type: "button", class: "tp-link", onclick: () => settings(tab) }, text);

  // Optional: what the game's saved wiki says about this goal (Settings → Game knowledge). Nothing shows without it.
  function wiki(goal) {
    const k = window.gameKnowledge;
    if (!goal || !k) return null;
    if (st.asked !== goal) {
      st.asked = goal; st.hits = null;
      k.lookup(goal).then((hits) => { if (st.asked === goal && hits && hits.length) { st.hits = hits; render(); } }).catch(() => {});
    }
    if (!st.hits) return null;
    const box = h("div", {});
    k.showHits(box, st.hits.slice(0, 2), "");
    return h("details", { open: st.wikiOpen, ontoggle: (e) => { st.wikiOpen = e.target.open; } }, h("summary", {}, "📚 What the wiki says"), box);
  }
  function found(s) {
    const any = s.objective || s.mission || (s.said || []).length;
    if (!any && !s.pictures) return null;
    return h("div", { class: "mr-board", "aria-live": "polite" },
      s.mission ? h("p", { class: "mr-mission" }, s.mission) : null,
      h("p", { class: "mr-goal" }, s.objective ? "🎯 " + s.objective : "🎯 No goal on the screen yet"),
      s.button ? h("p", {}, "🔘 " + s.button) : null,
      wiki(s.objective),
      (s.said || []).length ? h("div", {}, h("strong", {}, "💬 They said"), h("ul", {}, s.said.slice(-4).map((t) => h("li", {}, t)))) : null,
      (s.done || []).length ? h("details", {}, h("summary", {}, `Earlier goals (${s.done.length})`), h("ul", {}, s.done.map((t) => h("li", {}, t)))) : null,
      h("p", { class: "ms-dim" }, (SCENE[s.scene] ? SCENE[s.scene] + " · " : "") + `${s.pictures} picture${s.pictures === 1 ? "" : "s"} read` + (s.seconds ? ` · about ${s.seconds} s each` : "")));
  }
  function render() {
    const r = st.mount; if (!r) return;
    const typing = document.activeElement && document.activeElement.id === "mr-window";
    if (typing && !(st.s && ON.includes(st.s.state)) && r.childNodes.length) return; // don't take the field away while typing
    while (r.firstChild) r.removeChild(r.firstChild);
    const s = st.s; const put = (...k) => k.flat().forEach((x) => x && r.appendChild(x));
    put(h("h3", {}, "📜 Read the missions"), h("p", { class: "ms-dim" }, "Your AI looks at your game and tells you the goal and what people say. It only watches: it presses nothing."));
    if (!s) { if (st.msg) put(h("p", { class: "ms-msg bad", role: "alert" }, st.msg)); return; }
    const on = ON.includes(s.state), card = s.source && s.source.kind === "card";
    const go = (online) => send("start", { window: card ? "" : (st.window || game()).trim(), minutes: 60, online });
    if (st.online) put(h("div", { class: "mr-board", role: "alert" }, h("p", {}, "🌐 " + st.msg + " Pictures of your game would leave your PC, and it can cost money."),
      h("div", { class: "ms-actions" }, h("button", { type: "button", class: "ms-btn", id: "mr-yes", onclick: () => go(true) }, "Send my pictures this time"), link("Choose a local AI", "ai-teacher"))));
    else if (st.msg) put(h("p", { class: "ms-msg bad", role: "alert" }, st.msg));
    if (on) put(h("p", { class: s.state === "paused" ? "tp-fail" : "tp-pass" }, s.state === "paused" ? "⏸ " + s.why : s.state === "starting" || !s.pictures ? "👀 Looking at the first picture…" : "👀 Reading"));
    else {
      put(h("p", {}, card ? `🎥 Picture: ${s.source.name} ` : "🖥 Picture: your game window ", link("Change", "capture")));
      if (!card) put(h("label", { class: "tp-field" }, "Game window ", h("input", { id: "mr-window", type: "text", maxlength: "60", value: st.window || game(), oninput: (e) => { st.window = e.target.value; } })));
      put(h("p", {}, s.model ? `🧠 AI: ${s.model} ` : "🧠 First choose a local AI that can read pictures. ", link(s.model ? "Change" : "Choose", "ai-teacher")));
      if (s.state === "error") put(h("p", { class: "ms-msg bad", role: "alert" }, s.why));
    }
    put(found(s));
    put(h("div", { class: "ms-actions" }, on
      ? h("button", { type: "button", class: "ms-btn ms-btn--stop", onclick: () => send("stop") }, "■ Stop")
      : h("button", { type: "button", class: "ms-btn ms-btn--primary", disabled: !s.model, onclick: () => go(false) }, "👀 Start reading")));
    put(h("p", { class: "ms-dim" }, on && s.online ? "🌐 It can misread. Your pictures go to an AI on the internet right now." : "It can misread. With a local AI your pictures stay on this PC and are not saved."));
  }
  window.missionReader = { mount: (el) => { st.mount = el; render(); refresh(); } };
})();
