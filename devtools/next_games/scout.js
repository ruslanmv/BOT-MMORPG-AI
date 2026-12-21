"use strict";
const $ = (id) => document.getElementById(id);
const games = JSON.parse($("plan").textContent);
const stages = [
  "Backlog",
  "Planned",
  "In progress",
  "Blocked",
  "Ready to record",
  "Ready for Studio",
  "Done",
];
const nextByStatus = {
  planned: "Check runtime and permitted AI access.",
  blocked: "Resolve the blocker in the plan notes.",
  failed: "Review the failed evaluation and design a new test.",
  paused: "Review the paused experiment before resuming.",
  design: "Test the design against its baselines.",
  "runs here": "Connect the agent and define the evaluation.",
  passed: "Review evidence, footage and permissions.",
};
const key = "bot-game-scout.v1";
const esc = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll('"', "&quot;");
const platform = (g) => (g.where === "sandbox" ? "Sandbox" : "Windows PC");
const empty = () => ({ stage: stages[0], next: "", saved: false });
let plans = new Map(),
  shortlist = false,
  rows = [],
  current;
const plan = (g) => plans.get(g.title) ?? empty();
const nextAction = (g) => {
  const p = plan(g);
  if (p.next) return p.next;
  return (
    {
      "Ready to record": "Capture clean gameplay and timed events.",
      "Ready for Studio": "Send the evidence and capture for Studio review.",
      Done: "No outstanding task.",
      Blocked: "Document and resolve the blocker.",
    }[p.stage] ||
    nextByStatus[g.status] ||
    "Review the plan."
  );
};
document.body.insertAdjacentHTML(
  "beforeend",
  `
<header><strong><i>◈</i> Game Scout</strong><button id="all">All games</button><button id="fav">Shortlist</button><a class="navlink" href="plan.html">Technical table ↗</a>
<button id="backup">Export plan</button><button id="restore">Import plan</button><input id="file" type="file" accept=".json" hidden></header>
<main><h1 id="heading">Choose the next game</h1>
<div class="sub" id="stats"></div>
<div class="tools"><input type="search" id="q" aria-label="Search games and tasks" placeholder="Search games, genres or tasks…">
<select id="stage" aria-label="Planning stage"><option value="">All stages</option></select>
<select id="where" aria-label="Platform"><option value="">All platforms</option><option value="sandbox">Sandbox</option><option value="windows">Windows PC</option></select>
<select id="statusF" aria-label="Test status"><option value="">All test results</option></select>
<select id="sort" aria-label="Sort"><option value="priority">Plan priority</option><option value="looks">Best visuals</option><option value="viral">YouTube potential</option><option value="title">A–Z</option><option value="score">Plan score</option></select>
<button id="view">List view</button><button id="reset">Reset</button></div>
<div id="info" class="sub" aria-live="polite"></div><div id="notice" role="status"></div>
<div id="grid" class="grid"></div></main>
<dialog id="modal" aria-labelledby="title"><button id="close" aria-label="Close">✕</button><div id="detail"></div></dialog>`,
);
for (const s of stages) $("stage").add(new Option(s, s));
for (const s of new Set(games.map((g) => g.status)))
  $("statusF").add(new Option(s, s));

// Only planning fields may cross the import boundary. Repository verdicts stay read-only.
function parsePlan(raw) {
  const doc = JSON.parse(raw);
  if (doc.schema !== key || !Array.isArray(doc.games))
    throw Error("Wrong plan format.");
  const result = new Map();
  for (const { title, stage, next, saved } of doc.games) {
    if (
      !games.some((g) => g.title === title) ||
      result.has(title) ||
      !stages.includes(stage) ||
      typeof next !== "string" ||
      next.length > 300 ||
      typeof saved !== "boolean"
    )
      throw Error("Unknown, duplicate or invalid game entry.");
    result.set(title, { stage, next, saved });
  }
  return result;
}
function serialize() {
  return JSON.stringify(
    { schema: key, games: games.map((g) => ({ title: g.title, ...plan(g) })) },
    null,
    2,
  );
}
function persist() {
  try {
    localStorage.setItem(key, serialize());
    $("notice").textContent =
      "Saved in this browser. Export the plan to share it.";
  } catch {
    $("notice").textContent =
      "Browser storage unavailable. Export your plan before closing.";
  }
}
try {
  const raw = localStorage.getItem(key);
  if (raw) plans = parsePlan(raw);
} catch {
  $("notice").textContent =
    "Could not load browser data. Import a backup or export before closing.";
}
$("backup").onclick = () => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([serialize()], { type: "application/json" }),
  );
  link.download = "game-scout-plan.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
$("restore").onclick = () => $("file").click();
$("file").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  try {
    if (file.size > 1000000) throw Error("Plan exceeds 1 MB.");
    const incoming = parsePlan(await file.text());
    if (confirm("Replace local stages, tasks and favorites with this plan?")) {
      plans = incoming;
      persist();
      render();
    }
  } catch (err) {
    $("notice").textContent = "Import failed. " + err.message;
  }
};

function photo(g) {
  const src = previews[g.title]?.image;
  return (
    (src
      ? `<img loading="lazy" alt="${esc(g.title)} reference" src="${esc(src)}">`
      : "") +
    `<div class="missing" ${src ? 'style="display:none"' : ""}>Preview unavailable</div>`
  );
}
document.addEventListener(
  "error",
  (event) => {
    const img = event.target;
    if (
      img.tagName === "IMG" &&
      img.nextElementSibling?.classList.contains("missing")
    ) {
      img.nextElementSibling.style.display = "grid";
      img.remove();
    }
  },
  true,
);
function meta(g) {
  return `<div class="line bottom"><span class="pill ${esc(g.status)}">${esc(g.status)}</span>${platform(g)}
 <span class="score">★ ${g.looks}</span><span class="vid">▶ ${g.viral}</span></div>`;
}
function card(g, i) {
  const p = plan(g);
  return `<article>${photo(g)}
 <button class="heart ${p.saved ? "saved" : ""}" data-fav="${i}" aria-label="Shortlist ${esc(g.title)}" aria-pressed="${p.saved}">${p.saved ? "♥" : "♡"}</button>
 <section><h3><button class="openCard" data-open="${i}">${esc(g.title)}</button></h3>
 <small>${esc(g.genre)} · ${g.priority ? "#" + g.priority : "Tested"}</small>${meta(g)}
 <div class="track"><b class="${p.stage.startsWith("Ready") ? "ready" : ""}">${p.stage}</b><small>${esc(nextAction(g))}</small></div>
 </section></article>`;
}
function render() {
  const sort = $("sort").value,
    term = $("q").value.toLowerCase().trim();
  rows = games.filter(
    (g) =>
      (!shortlist || plan(g).saved) &&
      (!$("stage").value || plan(g).stage === $("stage").value) &&
      (!$("where").value || g.where === $("where").value) &&
      (!$("statusF").value || g.status === $("statusF").value) &&
      [g.title, g.genre, g.note, g.route, nextAction(g)]
        .join(" ")
        .toLowerCase()
        .includes(term),
  );
  rows.sort((a, b) => {
    if (sort === "title") return a.title.localeCompare(b.title);
    if (sort === "priority")
      return (
        (a.priority ?? Infinity) - (b.priority ?? Infinity) ||
        a.title.localeCompare(b.title)
      );
    return b[sort] - a[sort] || b.looks - a.looks;
  });
  const count = (s) => games.filter((g) => plan(g).stage === s).length;
  $("stats").textContent =
    `${games.length} games · ${games.filter((g) => g.status === "passed").length} passed · ${count("In progress")} in progress · ${count("Ready to record")} ready to record · ${count("Ready for Studio")} ready for Studio`;
  $("heading").textContent = shortlist
    ? "Your shortlist"
    : "Choose the next game";
  $("fav").textContent =
    "♡ Shortlist " + games.filter((g) => plan(g).saved).length;
  $("fav").classList.toggle("active", shortlist);
  $("all").classList.toggle("active", !shortlist);
  $("info").textContent =
    `${rows.length} shown · ★ Visual appeal and ▶ YouTube potential are estimates out of 5. Web previews are illustrative. Open a card to plan the next step.`;
  $("grid").innerHTML =
    rows.map(card).join("") ||
    "<p>No matches. Reset filters or shortlist a game with ♡.</p>";
}
function openGame(i) {
  current = i;
  const g = rows[i],
    p = plan(g),
    source = previews[g.title]?.source;
  $("detail").innerHTML =
    `${photo(g)}<section><h2 id="title">${esc(g.title)}</h2>${meta(g)}
 <p>${esc(g.genre)} · Licence: ${esc(g.licence)} · AI: ${esc(g.route)}<br>${esc(g.note)}</p>
 <small>${source ? `<a href="${esc(source)}" target="_blank" rel="noopener">Reference source ↗</a> · ` : ""}<a href="https://www.google.com/search?tbm=isch&q=${encodeURIComponent(g.title + " gameplay screenshot")}" target="_blank" rel="noopener">More screenshots ↗</a></small>
 <form id="edit"><label>Planning stage · independent of test results<select id="changeStage"></select></label>
 <label>Next action<input id="task" maxlength="300"></label>
 <div class="line"><button id="saveTask">Save plan</button><button type="button" id="prev">← Previous</button><button type="button" id="next">Next →</button></div></form></section>`;
  for (const s of stages) $("changeStage").add(new Option(s, s));
  $("changeStage").value = p.stage;
  $("task").value = p.next;
  $("task").placeholder = nextAction(g);
  $("edit").onsubmit = (e) => {
    e.preventDefault();
    plans.set(g.title, {
      ...p,
      stage: $("changeStage").value,
      next: $("task").value.trim(),
    });
    persist();
    $("modal").close();
    render();
  };
  $("prev").onclick = () => move(-1);
  $("next").onclick = () => move(1);
  if (!$("modal").open) $("modal").showModal();
  $("modal").scrollTop = 0;
}
function canLeave() {
  const p = plan(rows[current]);
  return (
    ($("changeStage").value === p.stage && $("task").value === p.next) ||
    confirm("Discard unsaved changes?")
  );
}
function move(step) {
  if (canLeave()) openGame((current + step + rows.length) % rows.length);
}
$("modal").oncancel = (e) => {
  if (!canLeave()) e.preventDefault();
};
$("close").onclick = () => {
  if (canLeave()) $("modal").close();
};
$("modal").onkeydown = (e) => {
  if (e.target.matches("input,select")) return;
  if (e.key === "ArrowLeft") move(-1);
  if (e.key === "ArrowRight") move(1);
};
$("grid").onclick = (e) => {
  const { open, fav } = e.target.dataset;
  if (open !== undefined) openGame(Number(open));
  if (fav !== undefined) {
    const g = rows[fav],
      p = plan(g);
    plans.set(g.title, { ...p, saved: !p.saved });
    persist();
    render();
  }
};
for (const id of ["q", "stage", "where", "statusF", "sort"])
  $(id).oninput = render;
$("all").onclick = () => {
  shortlist = false;
  render();
};
$("fav").onclick = () => {
  shortlist = true;
  render();
};
$("view").onclick = () => {
  $("view").textContent = $("grid").classList.toggle("list")
    ? "Grid view"
    : "List view";
};
$("reset").onclick = () => {
  for (const id of ["q", "stage", "where", "statusF", "sort"])
    $(id).value = id === "sort" ? "priority" : "";
  render();
};
render();
