(function () {
  "use strict";

  const results = document.querySelector("[data-similar-results]");
  if (!results) return;

  const controls = results.querySelector("[data-result-controls]");
  const filters = controls.querySelectorAll("[data-filter]");
  const sort = controls.querySelector("#similar-sort");
  const status = results.querySelector("[data-result-count]");
  const list = results.querySelector("#similar-list");
  const cards = Array.from(list.querySelectorAll("[data-type]"));
  let active = "all";

  // Some images may have failed before this deferred script ran.
  results.querySelectorAll(".similar-poster img").forEach((image) => {
    function showPlaceholder() {
      image.parentElement.querySelector("[data-no-poster]").hidden = false;
      image.remove();
    }
    if (image.complete && !image.naturalWidth) showPlaceholder();
    else image.addEventListener("error", showPlaceholder, { once: true });
  });

  function applyFilter() {
    let shown = 0;
    for (const card of cards) {
      card.hidden = active !== "all" && card.dataset.type !== active;
      if (!card.hidden) shown++;
    }
    for (const button of filters) {
      const selected = button.dataset.filter === active;
      button.classList.toggle("is-active", selected);
      button.setAttribute("aria-pressed", String(selected));
    }
    const count = shown === cards.length ? String(shown) : shown + " of " + cards.length;
    status.textContent = count + (cards.length === 1 ? " title" : " titles");
  }

  function sortCards() {
    if (sort.value === "similarity") {
      list.append(...cards);
      return;
    }
    // Use the original order for ties. Missing years and ratings go last.
    const value = (card) => Number(card.dataset[sort.value]) || 0;
    const sorted = cards.slice().sort((a, b) => value(b) - value(a));
    list.append(...sorted);
  }

  for (const button of filters) {
    const type = button.dataset.filter;
    const count = cards.filter((card) => type === "all" || card.dataset.type === type).length;
    button.querySelector("[data-count]").textContent = count;
    button.disabled = count === 0;
    button.addEventListener("click", () => {
      active = type;
      applyFilter();
    });
  }

  sort.addEventListener("change", sortCards);
  if (sort.value !== "similarity") sortCards();
  controls.hidden = false;
})();
