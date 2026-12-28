/* Settings -> 📚 Game knowledge (optional): the game's wiki, saved on this PC by WebClone. docs/game-knowledge.md
 * The tab stays hidden until WebClone answers. Only premium_api is used; text from a wiki is never HTML (textContent only).
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const st = { s: null, pick: "", timer: null, tab: null };

  async function api(method, what, payload) {
    const t = window.__TAURI__;
    if (!t || !t.invoke) throw new Error("Desktop runtime not available");
    return t.invoke("premium_api", { method, path: "/premium/knowledge/" + what, payload: payload === undefined ? null : payload });
  }
  function errText(e) {
    const s = String((e && e.message) || e);
    try { const d = JSON.parse(s).detail; return typeof d === "string" ? d : s; } catch (_) { return s; }
  }
  function el(tag, cls, text, ...kids) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    kids.forEach((k) => k && n.appendChild(k));
    return n;
  }
  const clear = (n) => { while (n.firstChild) n.removeChild(n.firstChild); };
  const nice = (n) => Number(n || 0).toLocaleString("en-US");
  const slug = (t) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-+|-+$/g, "");

  /** The game picked in the app: nobody types it twice. */
  function game() {
    const p = $("active-game-pill");
    return p && p.textContent ? p.textContent.replace(/^[^\p{L}\p{N}]+/u, "").trim() : "";
  }
  /** The saved wiki of a game, or null. */
  function wikiOf(name) {
    const g = slug(name || ""), all = (st.s && st.s.wikis) || [];
    return g.length < 3 ? null : all.find((k) => k.name === g) || all.find((k) => k.name.startsWith(g + "-") || g.startsWith(k.name + "-")) || null;
  }

  /** One found passage: title, words, and where it comes from. */
  function hitView(h) {
    const from = el("button", "tp-link", "Open the wiki page");
    from.type = "button";
    from.title = h.url;
    from.addEventListener("click", async () => {
      try { await window.__TAURI__.shell.open(h.url); } catch (_) { from.textContent = h.url; } // cannot open: show the address
    });
    const words = h.text.length > 420 ? h.text.slice(0, 420).replace(/\s+\S*$/, "") + " …" : h.text;
    return el("li", "kn-hit", "", el("strong", "", h.title + (h.heading ? " › " + h.heading : "")), el("p", "", words), h.url ? from : null);
  }
  function showHits(box, hits, none) {
    clear(box);
    if (!hits.length) return void box.appendChild(el("p", "cap-hint", none));
    box.appendChild(el("ul", "kn-list", "", ...hits.map(hitView)));
  }

  function say(state, chip, text) {
    $("kn-chip").dataset.state = state;
    $("kn-chip").textContent = chip;
    $("kn-text").textContent = text;
  }

  function show() {
    const s = st.s, b = s.build || {}, on = b.state === "running" || b.state === "stopping";
    const sel = $("kn-wiki"), keep = st.pick || (wikiOf(game()) || {}).name || sel.value;
    clear(sel);
    s.wikis.forEach((k) => { const o = el("option", "", `${k.site || k.name} (${nice(k.pages)} pages)`); o.value = k.name; sel.appendChild(o); });
    if (s.wikis.some((k) => k.name === keep)) sel.value = keep;
    $("kn-ask-card").hidden = !s.wikis.length;
    $("kn-build").hidden = on;
    $("kn-stop").hidden = !on;
    $("kn-build").textContent = wikiOf($("kn-game").value) ? "↻ Get what is new" : "⬇ Save this wiki";
    if (on) say("busy", "Saving", b.total ? `${nice(b.done)} of ${nice(b.total)} pages` : "Looking at the wiki…");
    else if (b.state === "error") say("bad", "Not saved", b.why);
    else if (b.state === "stopped") say("warn", "Stopped", "What was saved stays. Press the button again to go on.");
    else if (b.state === "done") say("ok", "Ready", `${nice(b.result.added_or_changed)} new pages saved. Ask it something below!`);
    else say("idle", s.wikis.length ? "Ready" : "Empty", s.wikis.length ? "Ask a question below." : "No wiki saved yet.");
    licence();
    clearTimeout(st.timer);
    if (on) st.timer = setTimeout(load, 1000);
  }
  function licence() {
    const k = ((st.s && st.s.wikis) || []).find((x) => x.name === $("kn-wiki").value);
    $("kn-licence").textContent = k ? `From ${k.site || k.source}. Licence: ${k.license || "not stated"}. Saved ${String(k.updated || "").slice(0, 10) || "only partly"}. A wiki can be wrong or old.` : "";
  }

  async function load() {
    try { st.s = (await api("GET", "status")) || { installed: false }; } catch (_) { st.s = { installed: false }; }
    st.tab.hidden = !st.s.installed;
    if (st.s.installed) show();
    return !!st.s.installed;
  }
  async function busy(button, work) {
    button.disabled = true;
    try { await work(); } catch (e) { say("bad", "Error", errText(e)); } finally { button.disabled = false; }
  }
  async function ask() {
    const text = $("kn-question").value.trim();
    if (text.length < 2) return;
    $("kn-found").textContent = "Looking…";
    try {
      showHits($("kn-found"), (await api("POST", "search", { name: $("kn-wiki").value, text })).hits, "Nothing found. Try other words.");
    } catch (e) { $("kn-found").textContent = errText(e); }
  }
  async function ideas() {
    $("kn-found").textContent = "Looking…";
    const topics = (await api("POST", "ideas", { name: $("kn-wiki").value })).topics;
    clear($("kn-found"));
    if (!topics.length) $("kn-found").textContent = "Nothing found yet. Save more pages first.";
    topics.forEach((t) => { const box = el("div"); showHits(box, t.hits, ""); $("kn-found").appendChild(el("details", "cap-help", "", el("summary", "", t.topic), box)); });
  }

  function init() {
    st.tab = document.querySelector('[data-settings-tab="knowledge"]');
    if (!st.tab || !$("kn-game")) return;
    $("btn-open-settings").addEventListener("click", load);
    $("kn-build").addEventListener("click", () => busy($("kn-build"), async () => {
      const name = $("kn-game").value.trim();
      st.s.build = await api("POST", "build", { game: (wikiOf(name) || {}).name || name });
      st.pick = "";
      show();
    }));
    $("kn-stop").addEventListener("click", () => busy($("kn-stop"), async () => { await api("POST", "stop"); await load(); }));
    $("kn-game").addEventListener("input", () => { $("kn-build").textContent = wikiOf($("kn-game").value) ? "↻ Get what is new" : "⬇ Save this wiki"; });
    $("kn-wiki").addEventListener("change", () => { st.pick = $("kn-wiki").value; licence(); clear($("kn-found")); });
    $("kn-ask").addEventListener("submit", (e) => { e.preventDefault(); ask(); });
    $("kn-ideas").addEventListener("click", () => busy($("kn-ideas"), ideas));
  }
  window.gameKnowledge = {
    open: () => { if (!$("kn-game").value) $("kn-game").value = game(); load(); },
    /** For other screens: passages from the active game's saved wiki, or null when there is none. */
    lookup: async (text) => {
      if (!st.s) await load();
      const k = st.s.installed && wikiOf(game());
      return k ? (await api("POST", "search", { name: k.name, text })).hits : null;
    },
    showHits,
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
