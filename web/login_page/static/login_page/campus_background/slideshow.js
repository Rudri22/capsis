// Opaque full-screen frames dissolve without a blank frame or residual photograph.
(function () {
  "use strict";
  const scene = document.querySelector("[data-slideshow]");
  if (!scene) return;
  const slides = Array.from(scene.querySelectorAll("[data-campus-slides] li"));
  if (slides.length < 2) return;
  const first = scene.querySelector(".cl-campus__photo");
  const toggle = scene.querySelector(".cl-campus__pause");
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const current = document.createElement("div");
  current.className = "cl-campus__frame";
  current.style.opacity = "1";
  scene.insertBefore(current, first);
  current.appendChild(first);
  const incoming = document.createElement("div");
  incoming.className = "cl-campus__frame";
  incoming.hidden = true;
  incoming.style.opacity = "0";
  const second = first.cloneNode(false);
  second.removeAttribute("src");
  second.removeAttribute("fetchpriority");
  incoming.appendChild(second);
  scene.insertBefore(incoming, current.nextSibling);
  const frames = [current, incoming];
  const photos = [first, second];
  const images = new Map();
  let active = 0;
  let index = 0;
  let paused = motion.matches;
  let busy = false;
  let timer;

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
      deadline = setTimeout(() => finish(false), 15000);
      image.onload = () => image.decode().then(() => finish(true), () => finish(false));
      image.onerror = () => finish(false);
      image.src = slides[next].dataset.src;
    });
    images.set(next, ready);
    return ready;
  }
  function schedule() {
    clearTimeout(timer);
    if (!paused && !document.hidden && !busy) timer = setTimeout(advance, 8000);
  }
  function dissolve(frame) {
    return new Promise(resolve => {
      let deadline;
      const finish = event => {
        if (event && (event.target !== frame || event.propertyName !== "opacity")) return;
        clearTimeout(deadline);
        frame.removeEventListener("transitionend", finish);
        resolve();
      };
      frame.addEventListener("transitionend", finish);
      deadline = setTimeout(finish, motion.matches ? 0 : 1350);
      frame.style.opacity = "1";
    });
  }
  async function advance() {
    clearTimeout(timer);
    if (busy || paused || document.hidden) return;
    busy = true;
    const nextLayer = 1 - active;
    const frame = frames[nextLayer];
    try {
      for (let offset = 1; offset < slides.length; offset += 1) {
        // Modulo wraps the final scene to the first on every cycle; playback has no end count.
        const next = (index + offset) % slides.length;
        const ready = await prepare(next);
        if (paused || document.hidden) return;
        if (!ready) continue;
        const photo = photos[nextLayer];
        // The current frame stays opaque while the replacement loads and decodes.
        photo.title = slides[next].dataset.credit || "";
        photo.src = slides[next].dataset.src;
        photo.style.objectPosition = slides[next].dataset.position;
        try { await photo.decode(); } catch (_) { continue; }
        if (paused || document.hidden) return;
        frame.style.opacity = "0";
        frame.style.zIndex = "1";
        frames[active].style.zIndex = "0";
        frame.hidden = false;
        frame.getBoundingClientRect();
        await dissolve(frame);
        // Hide the old frame immediately, so it cannot bleed through the next scene.
        frames[active].hidden = true;
        frames[active].style.opacity = "0";
        active = nextLayer;
        index = next;
        scene.dataset.slide = String(index + 1);
        prepare((index + 1) % slides.length);
        prepare((index + 2) % slides.length);
        return;
      }
    } finally {
      if (active !== nextLayer) frame.hidden = true;
      busy = false;
      schedule();
    }
  }
  function updateControl() {
    toggle.setAttribute("aria-label", paused ? "Play campus slideshow" : "Pause campus slideshow");
    toggle.textContent = paused ? "Play campus slideshow" : "Pause campus slideshow";
    schedule();
  }
  toggle.addEventListener("click", () => { paused = !paused; updateControl(); });
  document.addEventListener("visibilitychange", schedule);
  motion.addEventListener("change", () => { paused = motion.matches; updateControl(); });
  first.style.objectPosition = slides[0].dataset.position;
  scene.dataset.slide = "1";
  prepare(1);
  prepare(2 % slides.length);
  updateControl();
})();
