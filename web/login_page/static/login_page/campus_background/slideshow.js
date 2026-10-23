// Eight seconds per view, followed by a gentle 2.4-second dissolve.
(function () {
  "use strict";
  const scene = document.querySelector("[data-slideshow]");
  if (!scene) return;
  const slides = Array.from(scene.querySelectorAll("[data-campus-slides] li"));
  if (slides.length < 2) return;
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const toggle = scene.querySelector(".cl-campus__toggle");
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
  let prepared;

  function prepare() {
    const next = (index + 1) % slides.length;
    const image = new Image();
    image.src = slides[next].dataset.src;
    // Failed photos are skipped while the current image stays visible.
    prepared = { next: next, ready: image.decode().then(() => true, () => false) };
  }
  function schedule() {
    clearTimeout(timer);
    if (!paused && !document.hidden && !busy) timer = setTimeout(advance, 8000);
  }
  async function advance() {
    busy = true;
    const candidate = prepared;
    const ready = await candidate.ready;
    if (paused || document.hidden) {
      busy = false;
      schedule();
      return;
    }
    index = candidate.next;
    if (ready) {
      const incoming = layers[1 - active];
      const outgoing = layers[active];
      incoming.src = slides[index].dataset.src;
      incoming.style.objectPosition = slides[index].dataset.position;
      // Decode this DOM image as well before making it visible.
      try { await incoming.decode(); } catch (_) {
        prepare();
        busy = false;
        schedule();
        return;
      }
      incoming.style.zIndex = "1";
      outgoing.style.zIndex = "0";
      // Keep the old photograph opaque beneath the incoming layer throughout.
      incoming.getBoundingClientRect();
      incoming.style.opacity = "1";
      await new Promise(resolve => setTimeout(resolve, motion.matches ? 0 : 2500));
      outgoing.style.opacity = "0";
      active = 1 - active;
      scene.dataset.slide = String(index + 1);
    }
    prepare();
    busy = false;
    schedule();
  }
  function updateControl() {
    toggle.setAttribute("aria-label", paused ? "Play campus slideshow" : "Pause campus slideshow");
    toggle.firstElementChild.textContent = paused ? "▶" : "Ⅱ";
    schedule();
  }
  toggle.hidden = false;
  toggle.addEventListener("click", function () { paused = !paused; updateControl(); });
  document.addEventListener("visibilitychange", schedule);
  motion.addEventListener("change", function () { paused = motion.matches; updateControl(); });
  scene.dataset.slide = "1";
  prepare();
  updateControl();
})();
