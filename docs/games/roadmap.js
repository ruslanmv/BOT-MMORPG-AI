document.querySelectorAll(".nav button").forEach(button => {
  const row = document.getElementById(button.dataset.row);
  button.onclick = () => row.scrollBy({
    left: Number(button.dataset.d) * row.clientWidth * .95,
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth"
  });
});

// planned.html: search and groups work together
const plannedSearch = document.getElementById("planned-search");
if (plannedSearch) {
  const chips = [...document.querySelectorAll("#chips button")];
  const show = () => {
    const group = chips.find(b => b.getAttribute("aria-pressed") === "true").dataset.g;
    const words = plannedSearch.value.trim().toLowerCase();
    let found = 0;
    document.querySelectorAll("#planned-grid .poster").forEach(card => {
      card.hidden = !!(group && group !== card.dataset.genre) || !card.textContent.toLowerCase().includes(words);
      found += !card.hidden;
    });
    document.getElementById("planned-empty").hidden = found > 0;
  };
  chips.forEach(button => button.onclick = () => {
    chips.forEach(b => b.setAttribute("aria-pressed", b === button));
    show();
  });
  plannedSearch.oninput = show;
}

document.querySelectorAll(".cap img").forEach(image => {
  const hide = () => image.parentElement.hidden = true;
  image.onerror = hide;
  if (image.complete && !image.naturalWidth) hide();
});

// Tests and releases are updated independently. Link completed games only
// when their corresponding model has a video in the public library.
const completed = {
  "0 A.D.": "0ad-bot", "Battle for Wesnoth": "wesnoth-picker",
  Battlesnake: "battlesnake-bot", ConnectX: "connectx-bot",
  "Hungry Geese": "hungry-geese-bot", "Lux AI 2021": "lux-ai-2021-bot",
  "Lux AI S3": "lux-ai-s3-bot", "Neural MMO": "neural-mmo-bot",
  "Planet Wars": "planet-wars-bot", "Robocode Tank Royale": "robocode-bot",
  "Rock Paper Scissors": "rps-bot", Screeps: "screeps-bot"
};
if (!plannedSearch) window.gameCatalogRequest = fetch("games/catalog.json").then(response => response.json());
window.gameCatalogRequest?.then(({games}) => {
  // An available game without its own roadmap picture shows its cover from the library.
  document.querySelectorAll('a.cap[href^="games.html?watch="]').forEach(card => {
    const box = card.querySelector(".img");
    const game = games.find(g => g.id === new URL(card.href).searchParams.get("watch"));
    if (!box || box.querySelector("img") || !game?.cover) return;
    const img = new Image();
    img.alt = game.title;
    img.loading = "lazy";
    img.src = game.cover_small || game.cover;
    box.replaceChildren(img);
    box.hidden = false;
  });
  document.querySelectorAll("#completed div.cap").forEach(card => {
    const id = completed[card.querySelector("h3").textContent];
    const game = games.find(g => g.id === id);
    if (!game || !game.cover || !game.media.length) return;
    const link = document.createElement("a");
    link.className = "cap";
    link.href = "games.html?watch=" + encodeURIComponent(id);
    const img = new Image();
    img.alt = "";
    img.loading = "lazy";
    img.onerror = () => img.parentElement.hidden = true;
    img.src = game.cover_small || game.cover;
    card.querySelector(".img").replaceChildren(img);
    link.append(...card.childNodes);
    card.replaceWith(link);
  });
}).catch(() => { /* Keep the static test results when the catalog is unavailable. */ });
