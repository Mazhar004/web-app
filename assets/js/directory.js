(() => {
  const directory = document.querySelector("[data-directory]");
  const field = directory.querySelector("#app-filter");
  const categories = [...directory.querySelectorAll("[data-filter]")];
  const tiles = [...directory.querySelectorAll("[data-name]")];
  const empty = directory.querySelector("#app-empty");
  const status = directory.querySelector("#app-count");

  function show(category = directory.querySelector('[aria-pressed="true"]').dataset.filter) {
    const terms = field.value.trim().toLowerCase().split(/\s+/);
    let count = 0;
    categories.forEach(button => button.setAttribute("aria-pressed", button.dataset.filter === category));
    tiles.forEach(tile => {
      const match = terms.every(term => tile.dataset.name.toLowerCase().includes(term));
      tile.hidden = !match || (category !== "" && tile.dataset.category !== category);
      if (!tile.hidden) count++;
    });
    empty.hidden = count !== 0;
    status.textContent = count + (count === 1 ? " app found" : " apps found");
  }

  field.addEventListener("input", () => show());
  categories.forEach(button => button.addEventListener("click", () => show(button.dataset.filter)));
  directory.querySelector("[data-reset]").addEventListener("click", () => {
    field.value = "";
    show("");
    field.focus();
  });
  field.addEventListener("keydown", event => {
    const first = tiles.find(tile => !tile.hidden);
    if (event.key === "Enter" && first && !event.isComposing) first.click();
  });
  window.addEventListener("pageshow", () => show());
})();
