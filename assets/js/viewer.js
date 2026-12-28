/* EASY SCAN — site viewer bootstrap.
   Shows the poster, loads three.js + the model only on demand, and handles
   maximise. On touch devices the live viewer always opens maximised so a
   one-finger drag orbits the model instead of fighting the page scroll. */
const version = new URL(import.meta.url).search;
const coarse = window.matchMedia("(pointer: coarse)");

document.querySelectorAll("[data-viewer]").forEach(function (root) {
  const start = root.querySelector('[data-el="start"]');
  const maxBtn = root.querySelector('[data-el="max"]');
  let started = false;

  function setMax(on) {
    root.classList.toggle("is-max", on);
    document.body.classList.toggle("viewer-max", on);
    if (maxBtn) maxBtn.setAttribute("aria-pressed", on ? "true" : "false");
  }

  async function launch() {
    if (started) return;
    started = true;
    root.classList.add("is-live");
    if (coarse.matches) setMax(true);
    if (root.dataset.embed) {
      /* self-contained map page (e.g. Bamboo Land): host it in an iframe */
      const ui = root.querySelector(".viewer__ui");
      const frame = document.createElement("iframe");
      frame.className = "viewer__frame";
      frame.title = root.dataset.embedTitle || "Interactive 3D map";
      frame.allow = "fullscreen";
      frame.addEventListener("load", function () {
        root.classList.add("is-ready");
        if (ui) ui.hidden = false;
      });
      frame.src = root.dataset.embed;
      root.appendChild(frame);
      return;
    }
    try {
      const core = await import("./viewer-core.js" + version);
      await core.createViewer(root);
    } catch (err) {
      console.error(err);
      root.classList.add("is-error");
      const label = root.querySelector('[data-el="loaderText"]');
      const msg = root.querySelector('[data-k="loadError"]');
      if (label) label.textContent = msg ? msg.textContent : "Could not load the model";
    }
  }

  if (start) start.addEventListener("click", launch);
  const startPano = root.querySelector('[data-el="startPano"]');
  if (startPano) startPano.addEventListener("click", function () { root.dataset.startView = "360"; launch(); });
  if (maxBtn) maxBtn.addEventListener("click", function () { setMax(!root.classList.contains("is-max")); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && root.classList.contains("is-max")) setMax(false);
  });
});
