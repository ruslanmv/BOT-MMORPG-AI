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
      card.hidden = !!(group && group !== card.dataset.genre) || !(card.querySelector("small").textContent + " " + card.querySelector("h3").textContent).toLowerCase().includes(words);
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
}).catch(() => { /* Keep the static test results when the catalog is unavailable. */ });
