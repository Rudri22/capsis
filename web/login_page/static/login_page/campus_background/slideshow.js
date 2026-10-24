// Five campus views, eight seconds apart. The form never moves during a dissolve.
(function () {
  "use strict";
  const scene = document.querySelector("[data-slideshow]");
  if (!scene) return;
  const slides = Array.from(scene.querySelectorAll("[data-campus-slides] li"));
  if (slides.length < 2) return;
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const controls = scene.querySelector(".cl-campus__controls");
  const toggle = scene.querySelector(".cl-campus__toggle");
  const pagination = scene.querySelector(".cl-campus__pagination");
  const count = scene.querySelector(".cl-campus__count");
  const status = scene.querySelector("[data-campus-status]");
  const first = scene.querySelector(".cl-campus__photo");
  const second = first.cloneNode(false);
  second.removeAttribute("src");
  second.removeAttribute("fetchpriority");
  second.style.opacity = "0";
  scene.insertBefore(second, first.nextSibling);
  const layers = [first, second];
  let active = 0;
  let index = 0;
  let paused = motion.matches;
  let timer;
  let busy = false;
  let queued = null;
  const images = new Map();

  // Cache decoded photographs, with a deadline so an unavailable file cannot stall rotation.
  function prepare(next) {
    if (images.has(next)) return images.get(next);
    const ready = new Promise(resolve => {
      const image = new Image();
      let deadline;
      const finish = value => {
        clearTimeout(deadline);
        image.onload = image.onerror = null;
        resolve(value);
      };
      deadline = setTimeout(() => finish(false), 10000);
      image.onload = () => image.decode().then(() => finish(true), () => finish(false));
      image.onerror = () => finish(false);
      image.src = slides[next].dataset.src;
    });
    images.set(next, ready);
    return ready;
  }
  const buttons = slides.map((slide, next) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "cl-campus__dot";
    button.setAttribute("aria-label", "Show scene " + (next + 1) + ": " + slide.dataset.title);
    button.addEventListener("click", () => show(next, true));
    pagination.appendChild(button);
    return button;
  });
  function updateScene(manual) {
    scene.dataset.slide = String(index + 1);
    buttons.forEach((button, next) => {
      button.setAttribute("aria-pressed", String(next === index));
    });
    count.textContent = String(index + 1).padStart(2, "0") + " / " + String(slides.length).padStart(2, "0");
    if (manual) status.textContent = slides[index].dataset.title;
  }
  function schedule() {
    clearTimeout(timer);
    if (!paused && !document.hidden && !busy) {
      timer = setTimeout(() => show((index + 1) % slides.length), 8000);
    }
  }
  async function show(requested, manual = false) {
    clearTimeout(timer);
    if (busy) {
      if (manual) queued = requested;
      return;
    }
    if (requested === index) { schedule(); return; }
    busy = true;
    try {
      // Skip every failed candidate in the same pass, rather than looping on two layers.
      for (let offset = 0; offset < slides.length; offset += 1) {
        const next = (requested + offset) % slides.length;
        if (next === index) continue;
        const ready = await prepare(next);
        if (!manual && (paused || document.hidden)) return;
        if (!ready) continue;
        const incoming = layers[1 - active];
        const outgoing = layers[active];
        incoming.src = slides[next].dataset.src;
        incoming.style.objectPosition = slides[next].dataset.position;
        try { await incoming.decode(); } catch (_) { continue; }
        if (!manual && (paused || document.hidden)) return;
        incoming.style.zIndex = "1";
        outgoing.style.zIndex = "0";
        incoming.getBoundingClientRect();
        incoming.style.opacity = "1";
        await new Promise(resolve => setTimeout(resolve, motion.matches ? 0 : 1800));
        outgoing.style.opacity = "0";
        active = 1 - active;
        index = next;
        updateScene(manual);
        prepare((index + 1) % slides.length);
        return;
      }
    } finally {
      busy = false;
      if (queued !== null) {
        const next = queued;
        queued = null;
        show(next, true);
      } else schedule();
    }
  }
  function updateControl() {
    toggle.setAttribute("aria-label", paused ? "Play campus slideshow" : "Pause campus slideshow");
    toggle.firstElementChild.textContent = paused ? "▶" : "Ⅱ";
    schedule();
  }
  controls.hidden = false;
  toggle.addEventListener("click", () => { paused = !paused; updateControl(); });
  document.addEventListener("visibilitychange", schedule);
  motion.addEventListener("change", () => { paused = motion.matches; updateControl(); });
  first.style.objectPosition = slides[0].dataset.position;
  updateScene(false);
  prepare(1);
  updateControl();
})();
