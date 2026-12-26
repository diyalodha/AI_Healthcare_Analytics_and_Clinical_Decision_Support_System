// Runs before the page is drawn, so it never flashes in the wrong colours.
(() => {
  const system = matchMedia("(prefers-color-scheme: dark)");
  const apply = () => {
    const chosen = localStorage.getItem("healthcare-theme");
    document.documentElement.dataset.theme =
      ["light", "dark"].includes(chosen) ? chosen
        : system.matches ? "dark" : "light";
  };
  apply();
  system.addEventListener("change", apply);
  addEventListener("healthcare-theme", apply);
})();
