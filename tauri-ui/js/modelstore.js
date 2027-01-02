/* ModelHub -> "Download models" and the local challenge in "My models".
 *
 * The store shows the online game list (docs/online-store-design.md): new games appear
 * without a new app version. The sidecar keeps a copy for offline use, and hands over
 * covers it has checked. If the list can't be reached and there is no copy, the page
 * falls back to a live search on Hugging Face. "Community" is always that live search:
 * models of other players, installable only after the player confirms.
 * Downloads are checked by the sidecar and added to My models as "testing";
 * nothing is switched on by itself. "Try it" runs a model on a screenshot on this
 * PC. Only premium_api is used; DOM built with textContent only.
 */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const ICON = { driving: "🚗", racing: "🏎️", rpg: "⚔️", mmorpg: "⚔️", shooter: "🎯", strategy: "♟️", sports: "⚽", puzzle: "🧩", other: "🎮" };
  const GENRES = { driving: "🚗 Driving", racing: "🏎️ Racing", flying: "✈️ Flying", rpg: "⚔️ RPG", mmorpg: "⚔️ MMORPG", shooter: "🎯 Shooter", strategy: "♟️ Strategy", sports: "⚽ Sports", puzzle: "🧩 Puzzle", survival: "🏕️ Survival", platformer: "🍄 Jump and run", action: "💥 Action", other: "🎮 Other" };
  const CHIPS = [["all", "All"], ["runnable", "🎮 Runnable"]], MORE = [["dev", "🧪 Test worlds"], ["community", "👥 Community"]];
  const st = {
    view: "browse", mine: false, online: null, loadedAt: 0, hub: [], hubLoading: false, hubError: "", loaded: false, loading: false, error: "", models: [], installed: new Set(), chip: "all", query: "",
    busy: new Set(), msg: "", bad: false, detail: null, detailRepo: "", confirm: null, accept: false,
    tryRepo: "", tryImg: "", tryOut: null, tryBusy: false, tryErr: "",
    play: new Map(), playStatus: null, playTimer: null, needGame: null,  // ▶ Play: downloaded runnable packages by repo_id
  };

  async function api(method, path, payload) {
    const t = window.__TAURI__;
    if (!t || !t.invoke) throw new Error("Desktop runtime not available");
    return t.invoke("premium_api", { method, path, payload: payload === undefined ? null : payload });
  }
  function errInfo(e) {
    const s = String((e && e.message) || e);
    try { const o = JSON.parse(s); const d = o.detail || o; if (typeof d === "string") return { text: d }; return { text: d.error || s, code: d.code }; } catch (_) { return { text: s }; }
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
  function openExternal(url) {
    const sh = window.__TAURI__ && window.__TAURI__.shell;
    if (sh && sh.open) sh.open(url).catch(() => window.open(url, "_blank", "noopener")); else window.open(url, "_blank", "noopener");
  }
  function say(text, bad) { st.msg = text || ""; st.bad = !!bad; const m = $("ms-live"); if (m) { m.textContent = st.msg; m.className = "ms-msg" + (bad ? " bad" : ""); } }

  // ------------------------------------------------------------ sub-tabs
  function setSub(which) {
    const tab = $("tab-models"); if (!tab) return;
    const store = which === "store";
    tab.classList.toggle("mh-store-on", store);
    document.querySelectorAll(".mh-subtab").forEach((b) => {
      const on = b.dataset.sub === which;
      b.classList.toggle("active", on); b.setAttribute("aria-selected", on ? "true" : "false"); b.tabIndex = on ? 0 : -1;
    });
    if (store && !st.loading && (!st.loaded || Date.now() - st.loadedAt > 3600e3)) search(st.query);
    else if (store && st.loaded) render();
  }

  // ------------------------------------------------------------ data
  async function search(q, refresh) {
    st.loading = true; st.error = ""; st.query = q || ""; render();
    try {
      const inst = await api("GET", "/premium/store/installed");
      st.installed = new Set((inst.models || []).map((m) => m.repo_id));
      try {
        st.online = await api("POST", "/premium/store/list", { refresh: !!refresh });
        st.models = st.online.games.map((g) => ({ ...g, summary: g.line, title: g.title || g.game }));
      } catch (_) {  // no list and no copy on this PC: ask Hugging Face directly, as before
        st.online = null;
        st.models = (await api("POST", "/premium/store/search", { query: "", include_dev: true })).models || [];
      }
      // also show what this player added from the community
      const known = new Set(st.models.map((m) => m.repo_id));
      st.others = (inst.models || []).filter((m) => m.repo_id && !known.has(m.repo_id)).map((m) => ({
        repo_id: m.repo_id, title: m.repo_id.split("/")[1].replace(/^autoteach-/, "").replace(/-/g, " "), game: "", genre: "other", license: m.license || "",
        approved: !!m.approved, kind: m.kind, package: m.package || "model", audience: "community", page: m.page, summary: "", score: "",
      }));
      st.loaded = true; st.loadedAt = Date.now();
      await loadPlay();
    } catch (e) { st.error = errInfo(e).text; }
    st.loading = false; render();
    if (playing()) pollPlay();  // a game was already running when this page opened
  }

  // other players' models: a live search, only when somebody opens "Community"
  async function searchHub() {
    st.hubLoading = true; st.hubError = ""; renderList();
    try { st.hub = ((await api("POST", "/premium/store/search", { query: st.query })).models || []).filter((m) => !m.approved); }
    catch (e) { st.hubError = errInfo(e).text; }
    st.hubLoading = false; renderList();
  }

  // covers come from the sidecar, one by one, when their card gets near the screen
  const covers = new Map();
  let watcher = null;
  async function loadCover(img) {
    const sha = img.dataset.cover;
    if (!covers.has(sha)) covers.set(sha, api("POST", "/premium/store/cover", { sha }).then((r) => "data:image/jpeg;base64," + r.image_b64));
    try { img.src = await covers.get(sha); img.hidden = false; } catch (_) { covers.delete(sha); }  // no picture: the game's icon stays
  }
  function coverImg(m, cls, alt) {
    const img = h("img", { class: cls, alt: alt || "", "data-cover": m.cover, hidden: true });
    if (!watcher && "IntersectionObserver" in window) {
      watcher = new IntersectionObserver((seen) => seen.forEach((e) => { if (e.isIntersecting) { watcher.unobserve(e.target); loadCover(e.target.querySelector("img")); } }), { rootMargin: "300px" });
    }
    const box = h("div", { class: "ms-coverbox" }, h("span", { "aria-hidden": "true" }, ICON[m.genre] || "🎮"), img);
    if (watcher) watcher.observe(box); else loadCover(img);
    return box;
  }

  // The local sidecar checks the model and practice report. The app supplies
  // all labels, policy IDs and demo worlds. No store or active-model changes.
  const PREVIEWS = [
    { id: "mine:crafter-neural", game: "crafter", seed: 19581, name: "Crafter · Neural network", worlds: 24 },
    { id: "mine:minigrid-neural", game: "minigrid", seed: 881, name: "MiniGrid · Neural network", worlds: 40 },
    { id: "mine:crafter-student", game: "crafter", seed: 18501, name: "Crafter · Original student", worlds: 24 },
  ];
  let available = [], localBusy = false, localError = "", pollId = 0, localRequest = 0;
  function showLocal() {
    const card = $("mh-local-player");
    if (!card || card.hidden) return;
    const s = st.playStatus || {}, game = s.game || {}, picker = $("mh-local-choice");
    const active = playing() && available.find(p => p.id === s.policy_id);
    const choice = active || available.find(p => p.id === picker.value);
    if (!choice) return;
    picker.value = choice.id;
    picker.disabled = localBusy || playing() || !st.playStatus;
    const grid = choice.game === "minigrid";
    if (card.dataset.policy !== choice.id) {
      card.dataset.policy = choice.id;
      card.querySelector("img").hidden = grid;
      const label = picker.hidden ? choice.name : "On this PC";
      card.querySelector(".mh-local-label").textContent = label + " · Learned from " + choice.worlds + " practice worlds";
      $("mh-local-title").textContent = grid ? "MiniGrid · Unlock the door" : "Crafter · Make a wooden pickaxe";
      card.querySelector("p").textContent = grid
        ? "Watch the AI use the map to find the key, unlock the door and reach the green square."
        : "Watch the AI gather three pieces of wood, place a table and craft a pickaxe.";
    }
    const mine = s.policy_id === choice.id, running = mine && playing();
    const btn = $("mh-local-toggle"), status = $("mh-local-status");
    btn.disabled = localBusy || !st.playStatus || (playing() && !mine) || s.state === "stopping";
    btn.textContent = running ? "■ Stop" : "▶ Play";
    btn.className = "ms-btn " + (running ? "ms-btn--stop" : "ms-btn--play");
    status.classList.toggle("bad", !!localError || (mine && s.state === "error"));
    if (localError) status.textContent = localError;
    else if (localBusy || (mine && s.state === "stopping")) status.textContent = running ? "Stopping…" : "Opening the game…";
    else if (running) status.textContent = "Playing in a separate window. Stop any time.";
    else if (playing()) status.textContent = "Finish your other game first.";
    else if (mine && s.state === "finished" && game.success) {
      status.textContent = (grid ? "Green square reached!" : "Pickaxe made!") + (s.steps ? ` The AI took ${s.steps} moves.` : "");
    } else if (mine && s.state !== "idle") status.textContent = playResult(s);
    else status.textContent = "";
  }
  async function loadLocal() {
    const card = $("mh-local-player");
    if (!card) return;
    const request = ++localRequest;
    let matches = [];
    try {
      const { policies } = await api("GET", "/premium/play/policies");
      matches = PREVIEWS.filter(choice => policies.some(p => p.policy_id === choice.id && p.game_id === choice.game && p.source === "policy"));
    } catch (_) { /* Older versions have no local players. */ }
    if (request !== localRequest || localBusy) return;
    // Keep Stop available if the sidecar temporarily fails during a run.
    if (playing() && available.some(p => p.id === st.playStatus.policy_id) && !matches.some(p => p.id === st.playStatus.policy_id)) return;
    available = matches;
    card.hidden = !available.length;
    if (card.hidden) return;
    const picker = $("mh-local-choice"), previous = picker.value;
    picker.hidden = available.length === 1;
    picker.replaceChildren(...available.map(p => h("option", { value: p.id }, p.name)));
    if (available.some(p => p.id === previous)) picker.value = previous;
    delete card.dataset.policy;
    showLocal();
    if (!playing()) $("mh-local-toggle").disabled = true;
    pollPlay(true);
  }
  async function toggleLocal() {
    const choice = available.find(p => p.id === $("mh-local-choice").value);
    if (!choice || localBusy || $("mh-local-player").hidden || !st.playStatus) return;
    const stop = playing();
    if (stop && st.playStatus.policy_id !== choice.id) return;
    localBusy = true; localError = ""; ++localRequest;
    clearTimeout(st.playTimer); ++pollId; showLocal();
    try {
      st.playStatus = stop ? await api("POST", "/premium/play/stop")
        : await api("POST", "/premium/play/start", { policy_id: choice.id, seed: choice.seed });
    } catch (e) { localError = errInfo(e).text; }
    localBusy = false; showLocal();
    pollPlay(true);
  }

  // ▶ Play (docs/play-runtime-design.md): only downloaded runnable packages the sidecar says are playable here.
  async function loadPlay() {
    try {
      const r = await api("GET", "/premium/play/packages");
      st.play = new Map((r.packages || []).filter((p) => p.repo_id).map((p) => [p.repo_id, p]));
      st.playStatus = await api("GET", "/premium/play/status");
    } catch (_) { st.play = new Map(); }  // older sidecar without Play: nothing changes
  }
  function playing() { const s = st.playStatus; return !!s && ["starting", "running", "stopping"].includes(s.state); }
  function playResult(s) {
    const g = s.game || {};
    if (s.state === "error") return "The game stopped with an error: " + (s.error || "unknown");
    if (s.state === "stopped") return "Stopped. Controls released.";
    if (g.outcome) return "Finished: " + g.outcome + ".";
    if (typeof g.progress === "number") return `Finished: the AI covered ${Math.round(g.progress * 100)}% of the track` + (typeof g.grass_share === "number" ? `, on grass ${Math.round(g.grass_share * 100)}% of the time.` : ".");
    return "Finished.";
  }
  async function pollPlay(quiet = false) {
    clearTimeout(st.playTimer);
    const id = ++pollId;
    try {
      const result = await api("GET", "/premium/play/status");
      if (id !== pollId) return;
      st.playStatus = result;
    } catch (e) {
      if (id !== pollId) return;
      if (!quiet) say(errInfo(e).text, true);
      $("mh-local-status").textContent = "Can't reach the game. Checking again…";
      if (playing() || $("tab-models").classList.contains("active")) st.playTimer = setTimeout(() => pollPlay(quiet), 2000);
      return;
    }
    showLocal();
    if (playing()) {
      st.playTimer = setTimeout(() => pollPlay(quiet), st.playStatus.live ? 700 : 2000);
      if (st.playStatus.live && $("ms-map")) $("ms-map").replaceWith(liveMap());
      else if (!quiet) render();
      return;
    }
    if (!quiet) say(playResult(st.playStatus), st.playStatus.state === "error");
    if (st.loaded && (!quiet || $("tab-models").classList.contains("mh-store-on"))) render();
  }
  async function startPlay(m) {
    const p = st.play.get(m.repo_id); if (!p || !p.playable) return;
    try { st.playStatus = await api("POST", "/premium/play/start", { policy_id: p.policy_id, seed: Math.floor(Math.random() * 100000) }); say("▶ The AI is playing in the game window. Press ■ Stop any time."); }
    catch (e) { say(errInfo(e).text, true); return; }
    render(); pollPlay();
  }
  async function stopPlay() {
    try { st.playStatus = await api("POST", "/premium/play/stop"); } catch (e) { say(errInfo(e).text, true); }
    pollPlay();
  }

  // The explorer's own map while it plays: places it knows, ways it has not tried yet, where it is going.
  function liveMap() {
    const l = (st.playStatus && st.playStatus.live) || {}, m = l.map || {}, P = m.places || [], NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    const add = (tag, at) => { const e = document.createElementNS(NS, tag); Object.entries(at).forEach(([k, v]) => e.setAttribute(k, v)); svg.appendChild(e); };
    const xs = P.map((p) => p.pos[0]), ys = P.map((p) => -p.pos[1]), D = [[1, 0], [-1, 0], [0, -1], [0, 1]];
    const x0 = Math.min(0, ...xs) - 1, y0 = Math.min(0, ...ys) - 1, w = Math.max(0, ...xs) - x0 + 1, hh = Math.max(0, ...ys) - y0 + 1;
    svg.setAttribute("viewBox", `${x0} ${y0} ${w} ${hh}`); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `The AI's own map: ${P.length} places`);
    const onRoute = new Set((m.route || []).slice(1).map((b, i) => [m.route[i], b].sort().join("-")));
    P.forEach((p, i) => Object.entries(p.ways || {}).forEach(([d, j]) => {
      const x = p.pos[0], y = -p.pos[1], shut = (p.closed || []).includes(+d);
      if (j === null) { if (!shut) add("line", { x1: x, y1: y, x2: x + D[d][0] * 0.45, y2: y + D[d][1] * 0.45, class: "todo" }); return; }
      if (!P[j] || (j < i && (P[j].ways || {})[d ^ 1] === i)) return;
      add("line", { x1: x, y1: y, x2: P[j].pos[0], y2: -P[j].pos[1], class: shut ? "shut" : onRoute.has([i, j].sort().join("-")) ? "route" : "way" });
    }));
    P.forEach((p, i) => add("circle", { cx: p.pos[0], cy: -p.pos[1], r: i === m.at ? 0.26 : 0.17, class: i === m.at ? "here" : i === m.goal ? "goal" : "place" }));
    return h("section", { id: "ms-map", class: "ms-map", "aria-label": "Live map" },
      h("div", {}, h("strong", {}, "🗺️ The AI's own map"), h("p", {}, (l.text || "Starting…")),
        h("p", { class: "ms-dim" }, l.phase === "searching" ? "It got a photo of a secret place and now looks for it." : l.phase ? `First it explores for ${Math.round((l.explore_seconds || 120) / 60)} minutes. Then it gets a photo of a secret place to find.` : "The game opens in its own window."),
        h("p", { class: "ms-dim ms-mapkey" }, h("span", { class: "k here" }, "the AI"), h("span", { class: "k todo" }, "not tried yet"), h("span", { class: "k route" }, "its plan")),
        h("p", { class: "ms-dim" }, "Hands off while it plays. Click any other window to stop it.")),
      svg);
  }

  const rank = (m) => (m.featured || 99) + (m.kind === "runnable" ? 0 : 100) + (m.audience === "dev" ? 200 : 0);
  const byRank = (list) => list.map((m, i) => [m, i]).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map((x) => x[0]);
  const isNew = (m) => !!m.added && Date.now() - Date.parse(m.added) < 7 * 864e5;
  const words = (m) => [m.title, m.game, m.genre, GENRES[m.genre], m.summary, ...(m.tags || [])].join(" ").toLowerCase();
  const found = (m) => st.query.toLowerCase().split(/\s+/).every((w) => words(m).includes(w));
  function mine() { return st.models.filter((m) => st.installed.has(m.repo_id)).concat(st.others || []); }
  function visible() {
    if (st.mine) return byRank(mine().filter(found));
    const live = st.models.filter((m) => !m.state || m.state === "live");
    // somebody who looks for a game by name finds it, test world or not
    if (st.query && st.chip === "all") return byRank(live.filter(found));
    // test worlds are visible under their own filter, never among the recommended ones
    if (st.chip === "dev") return byRank(live.filter((m) => m.audience === "dev" && found(m)));
    return byRank(live.filter((m) => (m.audience === "dev" ? false : st.chip === "all" ? true : st.chip === "runnable" ? m.kind === "runnable" : m.genre === st.chip) && found(m)));
  }

  // a trained model keeps its older copy; a bot is replaced
  const upToDate = (m) => `✓ ${m.title} is up to date.${m.package === "bot" ? "" : " Your older model stays in My models."}`;
  async function download(m, accepted) {
    if (!m.approved && !accepted) { st.confirm = m; st.accept = false; render(); return; }
    const updated = m.update;
    st.confirm = null; st.busy.add(m.repo_id); say(`Downloading and checking ${m.title}…`); render();
    try {
      const out = await api("POST", "/premium/store/download", { repo_id: m.repo_id, accept_community: !!accepted });
      st.installed.add(m.repo_id); m.installed = true; m.update = false;
      say(updated ? upToDate(m) : out.already_installed ? `${m.title} is already in My models.` : `✓ ${m.title} added to My models as testing. Your active model did not change.`);
    } catch (e) {
      const info = errInfo(e);
      if (info.code === "community_ok_needed") { st.confirm = m; st.accept = false; }
      say(info.code === "community_ok_needed" ? "" : "Download refused: " + info.text, info.code !== "community_ok_needed");
    }
    st.busy.delete(m.repo_id); render();
    if (m.kind === "runnable" && st.installed.has(m.repo_id)) await afterRunnableDownload(m, updated);
  }

  // after Download of a runnable model: get the Play state right away and say the next step
  async function afterRunnableDownload(m, updated) {
    await loadPlay(); render();
    const p = st.play.get(m.repo_id), done = updated ? upToDate(m) : "✓ AI downloaded.";
    if (p && p.playable) say(done + " Press ▶ Play to watch it play.");
    else if (p && p.install) say(done + " Press ▶ Play.");
    else if (p) say(done + " " + p.reason);
  }

  async function openDetails(m) {
    st.detailRepo = m.repo_id; st.detail = { loading: true, card: m }; render();
    try { st.detail = { card: m, info: await api("POST", "/premium/store/details", { repo_id: m.repo_id }) }; }
    catch (e) { st.detail = { card: m, error: errInfo(e).text }; }
    render();
    $("ms-drawer")?.focus();
  }
  function closeDetails() { const repo = st.detailRepo; st.detail = null; st.detailRepo = ""; render(); document.querySelector(`[data-repo="${CSS.escape(repo)}"]`)?.focus(); }

  // ------------------------------------------------------------ render
  function render() {
    const r = $("mh-store-view"); if (!r) return;
    r.replaceChildren();
    if (st.view === "try") { r.appendChild(renderTry()); return; }
    const pill = (on, label, go) => h("button", { type: "button", class: "ms-view" + (on ? " on" : ""), "aria-pressed": on ? "true" : "false", onclick: go }, label);
    const q = h("input", { type: "search", id: "ms-q", class: "ms-search", placeholder: st.mine ? "Search my games…" : "Search games…", value: st.query, "aria-label": "Search games",
      oninput: (e) => { st.query = e.target.value.trim(); renderList(); },
      onkeydown: (e) => { if (e.key === "Enter" && st.chip === "community" && !st.mine) searchHub(); } });
    r.appendChild(h("div", { class: "ms-searchrow" },
      h("div", { class: "ms-views", role: "group", "aria-label": "What to show" },
        pill(!st.mine, "🛒 Store", () => { st.mine = false; st.query = ""; render(); }),
        pill(st.mine, `🎮 My games${st.loaded ? " (" + mine().length + ")" : ""}`, () => { st.mine = true; st.query = ""; render(); })),
      q, h("button", { type: "button", class: "ms-btn", title: "Look for new games now", "aria-label": "Look for new games now", disabled: st.loading, onclick: () => search(st.query, true) }, "↻")));
    if (st.loaded && !st.mine) {
      const here = new Set(st.models.filter((m) => m.audience !== "dev" && (!m.state || m.state === "live")).map((m) => m.genre));
      const chips = [...CHIPS, ...Object.entries(GENRES).filter(([k]) => here.has(k)), ...MORE];
      r.appendChild(h("div", { class: "ms-toolbar" }, h("div", { class: "ms-chips", role: "group", "aria-label": "Filter" },
        chips.map(([k, label]) => h("button", { type: "button", class: "ms-chip" + (st.chip === k ? " on" : ""), "aria-pressed": st.chip === k ? "true" : "false", onclick: () => { st.chip = k; render(); if (k === "community") searchHub(); } }, label)))));
    }
    r.appendChild(h("div", { id: "ms-live", class: "ms-msg" + (st.bad ? " bad" : ""), role: "status", "aria-live": "polite" }, st.msg));
    if (st.online && st.online.offline) r.appendChild(h("p", { class: "ms-offline" }, `📡 Can't reach the store right now. You see the list from ${st.online.updated.slice(0, 10)}.`));
    if (playing() && st.playStatus.live?.map) r.appendChild(liveMap());
    r.appendChild(h("div", { id: "ms-list" }));
    renderList();
    if (st.chip === "runnable" && !st.mine) r.appendChild(h("p", { class: "ms-dim ms-devnote" }, "🎮 These AIs really play! Download one, then press ▶ Play. ■ Stop works any time."));
    if (st.chip === "dev" && !st.mine) r.appendChild(h("p", { class: "ms-dim ms-devnote" }, "🧪 Test worlds are simple free games we use to tune and test the AI. They work, but they are made for developers, not for playing."));
    if (st.chip === "community" && !st.mine) r.appendChild(h("div", { class: "ms-note" },
      h("strong", {}, "🎮 Share your own models"),
      h("p", { class: "ms-dim" }, "Models made with BOT-MMORPG-AI and uploaded to Hugging Face with a name starting with “autoteach-” show up here. ✓ Official ones are approved by the BOT-MMORPG-AI team. Community ones are shared by players and are not our responsibility."),
      h("p", { class: "ms-dim" }, "Every download is checked, then added to My models as “testing”. Nothing is switched on by itself.")));
    if (st.detail) r.appendChild(renderDrawer());
    if (st.confirm) r.appendChild(renderConfirm());
    if (st.needGame) r.appendChild(renderNeedGame());
  }

  // only the cards: typing in the search box must not rebuild (and so leave) the box itself
  function renderList() {
    const box = $("ms-list"); if (!box) return;
    box.replaceChildren();
    const state = (title, text, label, go) => h("div", { class: "ms-state" }, h("strong", {}, title), text ? h("p", { class: "ms-dim" }, text) : null,
      label ? h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: go }, label) : null);
    const hub = st.chip === "community" && !st.mine;
    if (st.loading || (hub && st.hubLoading)) {
      box.appendChild(h("div", { class: "ms-grid", "aria-busy": "true" }, [0, 1, 2].map(() => h("div", { class: "ms-card ms-skel" }, h("div", { class: "ms-skel-icon" }), h("div", { class: "ms-skel-line" }), h("div", { class: "ms-skel-line short" })))));
      return;
    }
    if (st.error || (hub && st.hubError)) {
      box.appendChild(h("div", { class: "ms-state bad" }, h("strong", {}, "📡 Couldn't reach the store"), h("p", {}, st.error || st.hubError), h("p", { class: "ms-dim" }, "Your own models in My models still work."),
        h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => (hub ? searchHub() : search(st.query, true)) }, "Try again")));
      return;
    }
    if (!st.loaded) return;
    const list = hub ? st.hub : visible();
    if (!list.length) {
      const all = () => { st.mine = false; st.chip = "all"; st.query = ""; render(); };
      box.appendChild(st.mine && !st.query ? state("🎮 No games yet", "Every AI you download shows up here.", "Find your first AI", all)
        : hub ? state("👥 Nothing here yet", "No player has shared a model that fits.")
        : state("🔍 Nothing found", st.query ? `No game for “${st.query}”. Try another word.` : "", "Show all games", all));
      return;
    }
    const top = !st.mine && st.chip === "all" && !st.query ? list.filter((m) => m.featured).slice(0, 3) : [];
    if (top.length) {
      box.appendChild(h("h3", { class: "ms-h" }, "⭐ Featured"));
      box.appendChild(h("div", { class: "ms-grid ms-featured" }, top.map(card)));
      box.appendChild(h("h3", { class: "ms-h" }, "All games"));
    }
    box.appendChild(h("div", { class: "ms-grid" }, list.filter((m) => !top.includes(m)).map(card)));
  }

  function badge(m) {
    if (m.audience === "dev") return h("span", { class: "ms-badge dev", title: "A test world we use to tune and test the AI (for developers)" }, "🧪 Test world");
    return m.approved ? h("span", { class: "ms-badge official", title: "Approved by the BOT-MMORPG-AI team" }, "✓ Official")
      : h("span", { class: "ms-badge community", title: "Shared by a player; not approved by BOT-MMORPG-AI" }, "Community");
  }
  // in the online store every game is official: its cards need no label for that (the game page says it)
  function badges(m, short) {
    return m.kind === "runnable"
      ? h("div", { class: "ms-badges" }, isNew(m) ? h("span", { class: "ms-badge new" }, "✨ New") : null, h("span", { class: "ms-badge run", title: "The AI really plays this game (it passed a playing test)" }, "🎮 Runnable"), short ? null : badge(m))
      : h("div", { class: "ms-badges" }, isNew(m) ? h("span", { class: "ms-badge new" }, "✨ New") : null, short ? null : badge(m));
  }
  // honest label: a trained network that looks at the picture, or a hand-written bot (rules and search)
  function aiKind(m) {
    if (m.package === "bot") return h("span", { class: "ms-kind bot", title: "A hand-written bot (rules and search), not a trained network" }, "🤖 Bot");
    return h("span", { class: "ms-kind learned", title: "A small neural network trained by BOT-MMORPG-AI" }, m.kind === "runnable" ? "🧠 Learned AI" : "🧠 Learned (watches)");
  }
  function playButtons(m) {
    const p = st.play.get(m.repo_id);
    if (m.kind !== "runnable" || !st.installed.has(m.repo_id)) return null;
    if (playing() && st.playStatus.policy_id === (p && p.policy_id))
      return h("button", { type: "button", class: "ms-btn ms-btn--stop", onclick: (e) => { e.stopPropagation(); stopPlay(); } }, "■ Stop");
    const why = !p ? "🔄 Restart the app to finish" : p.playable ? "" : p.reason;
    const needsGame = !!(p && !p.playable && p.install);  // ▶ Play opens the small "get the game" box
    return h("button", { type: "button", class: "ms-btn ms-btn--play", disabled: !p || (!p.playable && !needsGame) || playing(),
      title: why || "The AI plays the game in its own window",
      onclick: (e) => { e.stopPropagation(); if (needsGame) { st.needGame = m; render(); } else startPlay(m); } }, "▶ Play");
  }
  function owner(m) { return m.repo_id.split("/")[0]; }

  function card(m) {
    const have = st.installed.has(m.repo_id), busy = st.busy.has(m.repo_id);
    const update = m.update ? h("button", { type: "button", class: "ms-btn ms-btn--primary", title: "A better version is ready", onclick: (e) => { e.stopPropagation(); download(m, false); } }, "⬆ Update") : null;
    const actions = m.needs_update && !have ? h("div", { class: "ms-actions" }, h("button", { type: "button", class: "ms-btn ms-wide", disabled: true }, "Update the app to get this AI"))
      : busy ? h("div", { class: "ms-progress", role: "progressbar", "aria-label": "Downloading and checking" }, h("span", {}), "Downloading & checking…")
      : have ? h("div", { class: "ms-actions" },
        update || h("button", { type: "button", class: "ms-btn", disabled: true }, "✓ Installed"),
        playButtons(m) || h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: (e) => { e.stopPropagation(); startTry(m); } }, "Try it"))
      : h("div", { class: "ms-actions" }, h("button", { type: "button", class: "ms-btn ms-btn--primary ms-wide", onclick: (e) => { e.stopPropagation(); download(m, false); } }, "Download"));
    return h("article", { class: "ms-card", tabindex: "0", role: "button", "data-repo": m.repo_id, "aria-label": `${m.title}, ${m.approved ? "official" : "community"} model for ${m.game || "a game"}. Open details.`,
      onclick: () => openDetails(m), onkeydown: (e) => { if ((e.key === "Enter" || e.key === " ") && e.target === e.currentTarget) { e.preventDefault(); openDetails(m); } } },
      m.cover ? h("div", { class: "ms-cover" }, coverImg(m), h("div", { class: "ms-cover-badges" }, badges(m, !!st.online && m.approved && m.audience !== "dev"))) : null,
      h("div", { class: "ms-card-top" + (m.cover ? " has-cover" : "") },
        m.cover ? null : h("div", { class: "ms-icon", "aria-hidden": "true" }, ICON[m.genre] || "🎮"),
        h("div", { class: "ms-head" }, h("h4", { title: m.title }, m.game || m.title), h("p", { class: "ms-dim" }, aiKind(m), m.license ? " · " + m.license : "")),
        m.cover ? null : badges(m)),
      m.kind === "runnable" && st.installed.has(m.repo_id) && st.play.get(m.repo_id) && !st.play.get(m.repo_id).playable && !st.play.get(m.repo_id).install
        ? h("p", { class: "ms-dim ms-playwhy" }, st.play.get(m.repo_id).reason) : null,
      h("p", { class: "ms-sum" }, m.summary || "No description yet."),
      h("div", { class: "ms-meta" }, m.score ? h("span", { class: "ms-score", title: m.score }, "🏆 " + m.score) : null, !m.approved ? h("span", { class: "ms-dim" }, "by " + owner(m)) : null),
      actions);
  }

  function renderDrawer() {
    const d = st.detail, m = d.card;
    const panel = h("aside", { id: "ms-drawer", class: "ms-drawer", role: "dialog", "aria-modal": "true", "aria-label": m.title + " details", tabindex: "-1",
      onkeydown: (e) => { if (e.key === "Escape") closeDetails(); } });
    panel.appendChild(h("div", { class: "ms-drawer-head" },
      h("div", {}, h("h3", {}, (ICON[m.genre] || "🎮") + " " + (m.game || m.title)), h("p", { class: "ms-drawer-title" }, m.title), h("p", { class: "ms-dim" }, [m.game, m.license, "by " + owner(m)].filter(Boolean).join(" · "))),
      h("button", { type: "button", class: "ms-close", "aria-label": "Close", onclick: closeDetails }, "✕")));
    if (m.cover) panel.appendChild(coverImg(m, "ms-drawer-cover", (m.game || m.title) + " screenshot"));
    if (m.summary) panel.appendChild(h("p", { class: "ms-sum" }, m.summary));
    panel.appendChild(h("div", { class: "ms-badges" }, badges(m), aiKind(m)));
    if (m.score) panel.appendChild(h("p", { class: "ms-score-line" }, "🏆 Final test on new games: " + m.score));
    if (!m.approved) panel.appendChild(h("p", { class: "ms-warn" }, "Community model: shared by a player, not approved or signed by BOT-MMORPG-AI. You use it at your own risk."));
    if (d.loading) panel.appendChild(h("p", { class: "ms-dim" }, "Loading details…"));
    if (d.error) panel.appendChild(h("p", { class: "ms-msg bad" }, d.error));
    const i = d.info;
    if (i) {
      if (i.example_b64) panel.appendChild(h("img", { class: "ms-example", alt: "Example picture from the model page", src: `data:${i.example_type};base64,${i.example_b64}` }));
      if (i.classes && i.classes.length) {
        panel.appendChild(h("h4", {}, "What it can tell"));
        panel.appendChild(h("div", { class: "ms-tags" }, i.classes.map((c) => h("span", { class: "ms-tag" }, c.replace(/_/g, " ")))));
      }
      const t = i.test || {};
      if (typeof t.candidate === "number" && t.metric === "win_rate") {
        panel.appendChild(h("h4", {}, "How well it plays"));
        panel.appendChild(bar("Games won in the final test" + (t.opponent ? ` (vs ${t.opponent})` : ""), t.candidate, "new", false));
        panel.appendChild(h("p", { class: "ms-dim" }, "🤖 A hand-written bot (rules and search), not a trained network." + (m.score ? ` Final test on new games: ${m.score}.` : "")));
      } else if (typeof t.candidate === "number") {
        panel.appendChild(h("h4", {}, "How well it works"));
        // macro-F1 is a 0-1 score, not a percentage or "accuracy"; success rate is a share of runs
        const f1 = t.metric !== "success_rate";
        panel.appendChild(bar(f1 ? "Held-out pictures (macro-F1)" : "Success on test runs", t.candidate, "new", f1));
        if (typeof t.baseline === "number") {
          panel.appendChild(f1 ? bar("Guessing", t.baseline, "base", f1)
            : bar(t.baseline_label || "Guessing", t.baseline, "base", f1));
        }
        panel.appendChild(h("p", { class: "ms-dim" }, (t.samples ? (f1 ? `Training check: ${t.samples} held-out pictures not used for training (0 to 1, higher is better). ` : `Tested on ${t.samples} runs it never saw. `) : "") + (m.score ? `The honest test on new levels (model page): ${m.score}.` : "")));
      }
      if (!i.compatible) panel.appendChild(h("p", { class: "ms-msg bad" }, "This model was made for a different version of the app."));
      panel.appendChild(h("p", { class: "ms-dim" }, (i.size_bytes ? `Download ~${(i.size_bytes / 1e6).toFixed(1)} MB · ` : "") + "checked (fingerprint + safe loading) · added as “testing”"));
    }
    const have = st.installed.has(m.repo_id);
    panel.appendChild(h("div", { class: "ms-actions" },
      have ? (m.package === "bot" ? null : h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => { st.detail = null; startTry(m); } }, "Try it"))
        : h("button", { type: "button", class: "ms-btn ms-btn--primary", disabled: st.busy.has(m.repo_id) || m.needs_update || (i && !i.compatible), onclick: () => download(m, false) }, "Download"),
      have && m.update ? h("button", { type: "button", class: "ms-btn", disabled: st.busy.has(m.repo_id), onclick: () => download(m, false) }, "⬆ Update") : null,
      m.video ? h("button", { type: "button", class: "ms-btn", onclick: () => openExternal(m.video) }, "🎬 Watch the video ↗") : null,
      m.site ? h("button", { type: "button", class: "ms-btn", onclick: () => openExternal(m.site) }, "🌐 Game website ↗") : null,
      h("button", { type: "button", class: "ms-btn", onclick: () => openExternal(m.page) }, "Model page ↗")));
    return h("div", { class: "ms-overlay", onclick: (e) => { if (e.target === e.currentTarget) closeDetails(); } }, panel);
  }

  function bar(label, v, cls, score01) {
    const x = Math.max(0, Math.min(1, v)), pct = Math.round(x * 100);
    const shown = score01 ? x.toFixed(2) : pct + "%";
    return h("div", { class: "ms-bar-row" }, h("div", { class: "ms-bar-label" }, h("span", {}, label), h("span", {}, shown)),
      h("div", { class: "ms-bar " + cls, role: "img", "aria-label": `${label}: ${shown}` }, h("span", { style: `width:${pct}%` })));
  }

  function renderConfirm() {
    const m = st.confirm;
    const box = h("div", { class: "ms-dialog", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "ms-confirm-h", tabindex: "-1",
      onkeydown: (e) => { if (e.key === "Escape") { st.confirm = null; render(); } } },
      h("h3", { id: "ms-confirm-h" }, "Install a community model?"),
      h("p", {}, `“${m.title}” was shared by ${owner(m)}. It is not approved or signed by BOT-MMORPG-AI.`),
      h("p", { class: "ms-dim" }, "You install it at your own risk and BOT-MMORPG-AI is not responsible for it. The app still checks the file, loads it safely and adds it as “testing”."),
      h("label", { class: "ms-accept" }, h("input", { type: "checkbox", checked: st.accept, onchange: (e) => { st.accept = e.target.checked; render(); } }), " I understand, install it anyway"),
      h("div", { class: "ms-actions" },
        h("button", { type: "button", class: "ms-btn", onclick: () => { st.confirm = null; render(); } }, "Cancel"),
        h("button", { type: "button", class: "ms-btn ms-btn--primary", disabled: !st.accept, onclick: () => download(m, true) }, "Install")));
    setTimeout(() => box.querySelector("input")?.focus(), 0);
    return h("div", { class: "ms-overlay center" }, box);
  }

  // the "get the game" box: opens only when ▶ Play is pressed and the free game is not on this PC yet
  function renderNeedGame() {
    const m = st.needGame, p = st.play.get(m.repo_id) || {}, i = p.install || {};
    const close = () => { st.needGame = null; render(); };
    const box = h("div", { class: "ms-dialog", role: "dialog", "aria-modal": "true", "aria-labelledby": "ms-game-h", tabindex: "-1",
      onkeydown: (e) => { if (e.key === "Escape") close(); } },
      h("h3", { id: "ms-game-h" }, i.how === "bot" ? "🤖 This AI is a bot program" : "🎮 You need the game first"),
      h("p", {}, i.how === "bot"
        ? `It plays ${m.game || "the game"} by itself, next to the game (not inside this app). Get the free game from its official page, then follow the steps on the bot's page.`
        : `This AI plays ${m.game || "a free game"}. The game is free: get it from its official website, then press ▶ Play.`),
      h("div", { class: "ms-actions" },
        i.url ? h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => { openExternal(i.url); close(); } }, "🌐 Game website ↗") : null,
        i.how === "bot" && m.page ? h("button", { type: "button", class: "ms-btn", onclick: () => { openExternal(m.page); close(); } }, "Bot page ↗") : null,
        h("button", { type: "button", class: "ms-btn", onclick: close }, "Cancel")));
    setTimeout(() => box.querySelector("button")?.focus(), 0);
    return h("div", { class: "ms-overlay center" }, box);
  }

  // ------------------------------------------------------------ try it
  function startTry(m) { st.view = "try"; st.tryRepo = m.repo_id; st.tryTitle = m.title; st.tryImg = ""; st.tryOut = null; st.tryErr = ""; render(); }

  function readFile(file) {
    if (!file) return;
    if (!/^image\//.test(file.type)) { st.tryErr = "Choose a PNG or JPG picture."; render(); return; }
    if (file.size > 8 * 1024 * 1024) { st.tryErr = "Choose a picture up to 8 MB."; render(); return; }
    const fr = new FileReader();
    fr.onload = async () => {
      st.tryImg = String(fr.result); st.tryOut = null; st.tryErr = ""; st.tryBusy = true; render();
      try { st.tryOut = await api("POST", "/premium/store/try", { repo_id: st.tryRepo, image_b64: st.tryImg }); }
      catch (e) { st.tryErr = errInfo(e).text; }
      st.tryBusy = false; render();
    };
    fr.readAsDataURL(file);
  }

  function renderTry() {
    const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp", id: "ms-file", class: "ms-hidden", onchange: (e) => readFile(e.target.files[0]) });
    const drop = h("div", { class: "ms-drop", tabindex: "0", role: "button", "aria-label": "Choose a screenshot",
      onclick: () => file.click(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } },
      ondragover: (e) => { e.preventDefault(); }, ondrop: (e) => { e.preventDefault(); readFile(e.dataTransfer.files[0]); } },
      st.tryImg ? h("img", { src: st.tryImg, alt: "Your screenshot" }) : h("span", { class: "ms-dim" }, "Drop a screenshot here or press Choose image"));
    const o = st.tryOut;
    const result = h("div", { class: "ms-result", role: "status", "aria-live": "polite" },
      st.tryBusy ? h("p", { class: "ms-dim" }, "Looking at your picture…")
        : st.tryErr ? h("p", { class: "ms-msg bad" }, st.tryErr)
        : o ? [h("p", { class: "ms-dim" }, "The model sees"), h("p", { class: "ms-big" }, o.label.replace(/_/g, " ")), h("p", { class: "ms-sure" }, o.sure),
          o.scores.slice(0, 6).map((s, i) => bar(s.label.replace(/_/g, " "), s.p, i === 0 ? "new" : "base"))]
        : h("p", { class: "ms-dim" }, "Pick a screenshot from the game to see what the model thinks."));
    return h("section", { class: "ms-try", "aria-labelledby": "ms-try-h" },
      h("button", { type: "button", class: "ms-link", onclick: () => { st.view = "browse"; render(); } }, "← Back to models"),
      h("h3", { id: "ms-try-h" }, "Try it: " + (st.tryTitle || st.tryRepo)),
      h("p", { class: "ms-dim" }, "The model runs on your PC: your picture is not uploaded."),
      h("div", { class: "ms-try-body" }, drop, result), file,
      h("div", { class: "ms-actions" },
        h("button", { type: "button", class: "ms-btn", onclick: () => file.click() }, "Choose image"),
        h("button", { type: "button", class: "ms-btn ms-btn--primary", onclick: () => { st.view = "browse"; render(); setSub("mine"); } }, "Open in My models")),
      h("p", { class: "ms-dim" }, "These models recognise screens. To let the bot play, train your own model and use Run Bot. Downloaded models stay “testing” until you choose Set Active in My models."));
  }

  // ------------------------------------------------------------ init
  function init() {
    const bar = $("mh-subtabs"); if (!bar) return;
    const picker = h("select", { id: "mh-local-choice", class: "form-select", hidden: true,
      "aria-label": "Choose a local AI player", onchange: () => { localError = ""; showLocal(); } });
    $("mh-local-status").after(picker);
    $("mh-local-toggle").addEventListener("click", toggleLocal);
    const tab = $("tab-models");
    function refreshLocal() {
      if (tab.classList.contains("active") && !tab.classList.contains("mh-store-on")) {
        localError = ""; loadLocal();
      }
    }
    new MutationObserver(refreshLocal).observe(tab, { attributes: true, attributeFilter: ["class"] });
    $("mh-refresh").addEventListener("click", refreshLocal);
    refreshLocal();
    bar.addEventListener("click", (e) => { const b = e.target.closest(".mh-subtab"); if (b) setSub(b.dataset.sub); });
    bar.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      const tabs = [...bar.querySelectorAll(".mh-subtab")]; const i = tabs.indexOf(document.activeElement); if (i < 0) return;
      const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); setSub(n.dataset.sub);
    });
  }
  window.modelStore = { show: () => setSub("store"), search };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
