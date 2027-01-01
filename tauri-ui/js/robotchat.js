/* Chat with our robot. The robot is one drawing (the official logo): it blinks, looks where you type, thinks, talks and
   smiles. Its face shows only what really happens: no answer, no smile. Text from the AI is added as text, never as HTML. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
  const NAP_MS = 120000, KEEP = 12;
  const st = { turns: [], busy: false, mood: "calm", round: 0, last: Date.now(), timer: 0 };

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  // ---- the robot ----
  function face(mood, doing, ms) {
    const bot = $("rc-bot");
    st.mood = mood; st.last = Date.now(); clearTimeout(st.timer);
    bot.dataset.mood = mood; bot.dataset.doing = doing || "";
    $("rc-state").textContent = doing === "think" ? "Thinking…" : mood === "worried" ? "Something went wrong" : "";
    look(doing === "think" ? 26 : 0, doing === "think" ? -34 : 0);
    if (ms) st.timer = setTimeout(() => face("calm"), ms);
  }
  function look(x, y) {
    $("rc-bot").style.setProperty("--ex", x + "px"); $("rc-bot").style.setProperty("--ey", y + "px");
  }
  function follow(e) {  // the eyes follow the mouse on the start page
    if (st.busy || (calm && calm.matches) || $("robot-chat").dataset.stage !== "start") return;
    const r = $("rc-bot").getBoundingClientRect();
    if (!r.width) return;
    const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2), d = Math.hypot(dx, dy) || 1;
    const k = Math.min(1, d / 260);
    look(Math.round((dx / d) * 34 * k), Math.round((dy / d) * 26 * k));
  }

  // ---- text: paragraphs, lists, bold and code, built from text nodes only ----
  function inline(into, text) {
    text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/).forEach((part) => {
      if (/^\*\*.+\*\*$/.test(part)) into.appendChild(el("strong", "", part.slice(2, -2)));
      else if (/^`.+`$/.test(part)) into.appendChild(el("code", "", part.slice(1, -1)));
      else if (part) into.appendChild(document.createTextNode(part));
    });
  }
  function write(into, text) {
    into.textContent = "";
    text.replace(/\r/g, "").split("```").forEach((block, n) => {
      if (n % 2) { into.appendChild(el("pre", "", block.replace(/^[\w-]*\n/, "").trimEnd())); return; }
      let list = null;
      block.split("\n").forEach((raw) => {
        const line = raw.trim(), item = /^([-*•]|\d+[.)])\s+(.*)$/.exec(line);
        if (!line) { list = null; return; }
        if (item) {
          const kind = /^\d/.test(item[1]) ? "OL" : "UL";
          if (!list || list.tagName !== kind) {
            list = into.appendChild(el(kind));
            if (kind === "OL") list.start = parseInt(item[1], 10);
          }
          inline(list.appendChild(el("li")), item[2]);
          return;
        }
        list = null;
        const head = /^#{1,6}\s+(.*)$/.exec(line);
        inline(into.appendChild(el(head ? "h4" : "p")), head ? head[1] : line);
      });
    });
  }
  function bottom() { const log = $("chat-history"); log.scrollTop = log.scrollHeight; }
  function row(who) { const r = $("chat-history").appendChild(el("div", "rc-msg " + who)); bottom(); return r; }

  // The answer appears quickly, piece by piece, while the robot talks.
  function say(into, text, round) {
    if (calm && calm.matches) { write(into, text); bottom(); return Promise.resolve(); }
    return new Promise((done) => {
      const start = performance.now(), ms = Math.min(2600, 300 + text.length * 7);
      (function step() {
        if (round !== st.round) return done();
        const part = (performance.now() - start) / ms, log = $("chat-history");
        const near = log.scrollHeight - log.scrollTop - log.clientHeight < 60;  // don't pull a reader back down
        write(into, part >= 1 ? text : text.slice(0, Math.ceil(text.length * part)));
        if (near) bottom();
        if (part >= 1) done(); else setTimeout(step, 40);
      })();
    });
  }

  // ---- errors in plain words; the exact text stays one click away ----
  function plain(error) {
    const t = String(error);
    if (/pair this PC|API_KEY is empty|No provider/i.test(t)) return ["I need a brain first. Choose an AI in Settings: OllaBridge works without a key.", true];
    if (/\b401\b|\b403\b|invalid.*key|api.?key/i.test(t)) return ["The AI did not accept your sign-in. Check it in Settings.", true];
    if (/\b429\b|quota|rate.?limit/i.test(t)) return ["The AI is busy, or your free answers are used up. Try again in a while.", false];
    if (/ollabridge.*(running|reach|start)|ollama/i.test(t)) return ["I can't reach OllaBridge. Is it running on this PC? You can also choose another AI.", true];
    return ["That didn't work. Check your internet and try again.", true];
  }
  function trouble(error, question) {
    const [text, settings] = plain(error), r = row("bot err"), act = el("div", "rc-acts");
    r.appendChild(el("p", "", text));
    const again = act.appendChild(el("button", "", "Try again"));
    again.type = "button"; again.onclick = () => { r.remove(); ask(question, true); };
    if (settings) {
      const b = act.appendChild(el("button", "", "Choose an AI"));
      b.type = "button"; b.onclick = () => { window.openSettings?.(); window.switchSettingsTab?.("ai-provider"); };
    }
    r.appendChild(act);
    const more = r.appendChild(el("details")); more.appendChild(el("summary", "", "Details")); more.appendChild(el("code", "", String(error).slice(0, 600)));
    bottom();
  }

  // ---- talking to the AI ----
  function game() {
    const pill = $("active-game-pill"), id = localStorage.getItem("selected_game_preset");
    const name = pill && id ? pill.textContent.replace(/^[^\p{L}\p{N}]+/u, "").trim() : "";
    return /^(none|no game|choose)/i.test(name) ? "" : name.slice(0, 60);
  }
  async function ask(question, again) {
    const run = window.__TAURI__ && (window.__TAURI__.invoke || (window.__TAURI__.tauri && window.__TAURI__.tauri.invoke));
    if (st.busy || !question) return;
    st.busy = true; const round = st.round;
    $("robot-chat").dataset.stage = "chat"; $("rc-new").hidden = false; $("rc-chips").textContent = "";
    if (!again) row("you").appendChild(el("div", "", question));
    button(); face("calm", "think");
    const wait = row("bot wait"); wait.append(el("i"), el("i"), el("i"));
    let answer = "", error = null;
    try {
      if (!run) throw new Error("The app's backend is not running.");
      answer = String(await run("ai_chat", { message: question, history: st.turns.slice(-KEEP), game: game() || null }) || "").trim();
      if (!answer) throw new Error("The AI sent an empty answer.");
    } catch (e) { error = e; }
    if (round !== st.round) return;  // "New chat" was pressed meanwhile
    wait.remove();
    if (error) { face("worried", "", 6000); trouble(error, question); }
    else {
      st.turns.push({ role: "user", content: question }, { role: "assistant", content: answer });
      face("calm", "talk"); await say(row("bot"), answer, round);
      if (round !== st.round) return;
      face("happy", "", 2600);
    }
    st.busy = false; button();
  }
  function send() {
    const box = $("chat-input"), text = box.value.trim();
    if (!text || st.busy) return;
    box.value = ""; grow(); ask(text);
  }
  function button() { $("btnSendChat").disabled = st.busy || !$("chat-input").value.trim(); }
  function grow() { const b = $("chat-input"); b.style.height = "auto"; if (b.scrollHeight) b.style.height = Math.min(b.scrollHeight, 150) + "px"; button(); }

  function start() {
    st.round++; st.turns = []; st.busy = false;
    $("chat-history").textContent = ""; $("robot-chat").dataset.stage = "start"; $("rc-new").hidden = true;
    face("calm"); show(); grow();
  }
  function show() {  // the chosen game, and questions that fit it
    const g = game(), tag = $("rc-game"); grow();
    tag.hidden = !g; tag.textContent = g ? "🎮 " + g : "";
    if ($("robot-chat").dataset.stage !== "start") return;
    const box = $("rc-chips"); box.textContent = "";
    ["How do I teach my first AI?", g ? `What should my AI learn first in ${g}?` : "Which free game is good to start with?",
      "My AI plays badly. What can I do?", "How does an AI learn from me?"].forEach((q) => {
      const b = box.appendChild(el("button", "", q)); b.type = "button"; b.onclick = () => ask(q);
    });
  }

  function wire() {
    if (!$("robot-chat")) return;
    window.sendChatMessage = send;
    const box = $("chat-input");
    box.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    box.addEventListener("input", () => { grow(); if (!st.busy) { if (st.mood !== "calm") face("calm"); st.last = Date.now(); look(0, box.value ? 30 : 0); } });
    $("rc-new").addEventListener("click", () => { start(); box.focus(); });
    $("rc-bot").addEventListener("click", () => { if (!st.busy) face("happy", "", 1800); });
    $("robot-chat").addEventListener("mousemove", follow);
    document.querySelectorAll('[data-tab="strategist"], .dash-qb').forEach((b) => b.addEventListener("click", () => setTimeout(show, 0)));
    setInterval(() => { if (!st.busy && st.mood === "calm" && Date.now() - st.last > NAP_MS) face("sleepy"); }, 5000);
    start();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire); else wire();
})();
