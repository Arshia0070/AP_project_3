const find = (selector) => document.querySelector(selector);
document.querySelectorAll("[data-open]").forEach((button) => {
  button.onclick = (event) => {
    event.preventDefault();
    const modal = document.getElementById(button.dataset.open);
    if (modal.id === "task") {
      modal.querySelector("form").reset();
      modal.querySelector("select").value = button.dataset.stage || "To do";
    }
    modal.showModal();
  };
});
document.querySelectorAll("dialog").forEach((modal) => {
  modal.addEventListener("close", () => {
    modal.querySelector("form")?.reset();
    if (location.hash) history.replaceState(null, "", location.pathname);
  });
});
if (/^#task\d+$/.test(location.hash)) find(location.hash)?.showModal();
if (find("#menu")) {
  find("#menu").onclick = find("#shade").onclick = () =>
    document.body.classList.toggle("expanded");
}
const search = find("#search"),
  filter = find("#filter"),
  sort = find("#sort");
if (search) {
  function refresh() {
    const term = search.value.toLowerCase().trim();
    let total = 0;
    for (const lane of document.querySelectorAll(".lane")) {
      const cards = lane.querySelector(".cards");
      const items = [...cards.children];
      items.sort(({ dataset: a }, { dataset: b }) => {
        const date = a.deadline.localeCompare(b.deadline);
        const priority = a.priority - b.priority;
        return sort.value === "priority" ? priority || date : date || priority;
      });
      let count = 0;
      for (const card of items) {
        const data = card.dataset;
        card.hidden =
          !(data.search.toLowerCase().includes(term) || data.id === term) ||
          !["", data.bucket, data.level].includes(filter.value);
        if (!card.hidden) count++;
        cards.append(card);
      }
      lane.querySelector(".count").textContent = count;
      total += count;
    }
    filter.previousElementSibling.textContent = filter.value || "Filter";
    sort.previousElementSibling.textContent =
      sort.value === "priority" ? "Sort" : "Deadline";
    find("#empty").hidden = !!total || !(term || filter.value);
  }
  search.oninput = sort.onchange = filter.onchange = refresh;
  find("#reset").onclick = () => {
    filter.value = search.value = "";
    refresh();
  };
  document.addEventListener("keydown", (event) => {
    if (
      event.key === "/" &&
      !find("dialog[open]") &&
      document.activeElement !== search
    ) {
      event.preventDefault();
      search.focus();
    }
  });
  for (const id of ["board", "list"]) {
    find("#" + id).onclick = () => {
      find(".lanes").classList.toggle("rows", id === "list");
      document
        .querySelectorAll(".tab")
        .forEach((tab) => tab.classList.toggle("active", tab.id === id));
    };
  }
  refresh();
}
