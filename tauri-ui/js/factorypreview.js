// Private, verified neural players. No store lookup, model activation or game installation.
(() => {
  "use strict";
  const el = key => document.getElementById("mh-factory" + key);
  const card = el(""), choice = el("-choice"), button = el("-toggle");
  const frame = el("-frame"), message = el("-status");
  const tab = document.getElementById("tab-models");
  if (!card || !tab) return;
  const api = (path, payload = null) => window.__TAURI__.invoke("premium_api", {
    method: payload === null ? "GET" : "POST", path: "/premium/play/" + path, payload,
  });
  let players = [], state = {}, timer, busy = false, revision = 0, seed = 17;
  const running = () => ["starting", "running", "stopping"].includes(state.state);
  const own = () => state.policy_id === choice.value;

  function show() {
    if (running() && players.some(p => p.policy_id === state.policy_id)) choice.value = state.policy_id;
    const player = players.find(p => p.policy_id === choice.value);
    if (!player) return;
    el("-title").textContent = player.title;
    el("-notes").textContent = player.notes;
    choice.disabled = busy || running();
    const stop = running() && own();
    button.disabled = busy || (running() && !own()) || state.state === "stopping";
    button.className = "ms-btn " + (stop ? "ms-btn--stop" : "ms-btn--play");
    button.textContent = stop ? "■ Stop" : own() && state.state === "finished" ? "▶ Play again" : "▶ Play";
    const img = own() && (state.live?.image || state.game?.image);
    frame.hidden = typeof img !== "string" || !/^data:image\/(png|jpeg);base64,/.test(img);
    if (!frame.hidden && frame.getAttribute("src") !== img) frame.src = img;
    const label = running() && !own() ? "Finish your other game first."
      : !own() ? "" : state.state === "stopped" ? "Stopped."
      : state.state === "stopping" ? "Stopping…"
      : stop ? state.live?.progress_label || "Playing…" : state.state === "error" || state.reason !== "done"
        ? "Couldn’t finish. Check the game and practice files." : state.game?.outcome || "Finished.";
    if (message.textContent !== label) message.textContent = label;
  }

  async function poll() {
    const id = ++revision;
    clearTimeout(timer);
    try {
      const started = performance.now();
      const current = await api("status");
      if (id !== revision) return;
      state = current;
      show();
      if (running()) {
        // Count frame transfer time in the live match interval. No overlapping polls.
        const match = own() && [
          "factory-blobby_volley", "factory-blobby_volley_v2", "factory-blobby_volley_v3",
        ].includes(state.policy_id);
        const delay = match ? Math.max(10, 100 - (performance.now() - started)) : own() ? 90 : 1000;
        timer = setTimeout(poll, delay);
      }
    } catch (_) {
      if (id !== revision) return;
      message.textContent = "Trying to reconnect…";
      timer = setTimeout(poll, 1200);
    }
  }

  async function load() {
    if (busy || (running() && own())) return;
    const id = ++revision;
    clearTimeout(timer);
    try {
      const result = await api("packages");
      if (id !== revision) return;
      players = result.packages.filter(p => p.origin === "factory" && p.playable && !p.repo_id);
      card.hidden = !players.length;
      if (card.hidden) return;
      const previous = choice.value;
      choice.replaceChildren(...players.map(p => new Option(p.title, p.policy_id)));
      if (players.some(p => p.policy_id === previous)) choice.value = previous;
      choice.hidden = players.length === 1;
      button.disabled = true;
      poll();
    } catch (_) {
      if (id === revision) card.hidden = true; // Older sidecar or no access
    }
  }

  async function toggle() {
    if (busy || button.disabled || card.hidden || (running() && !own())) return;
    busy = true;
    ++revision;
    clearTimeout(timer);
    show();
    try {
      state = running() ? await api("stop", {}) : await api("start", { policy_id: choice.value, seed: seed++ });
    } catch (_) {
      message.textContent = "Couldn’t reach the player. Checking again…";
    } finally {
      busy = false;
      show();
      poll();
    }
  }
  choice.addEventListener("change", show);
  button.addEventListener("click", toggle);
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && running() && own()) toggle();
  });
  const refresh = () => {
    if (tab.classList.contains("active") && !tab.classList.contains("mh-store-on")) load();
  };
  new MutationObserver(refresh).observe(tab, { attributes: true, attributeFilter: ["class"] });
  document.getElementById("mh-refresh")?.addEventListener("click", refresh);
  refresh();
})();
