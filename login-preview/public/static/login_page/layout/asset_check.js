// CAP-SIS login · LAYOUT: if an approved image file is missing, show a labelled empty slot
// (styled in layout.css) instead of a broken-image icon. Nothing is drawn in its place.
(function () {
  "use strict";
  document.querySelectorAll(".cl-page [data-asset]").forEach(function (slot) {
    var img = slot.querySelector("img");
    if (!img) return;
    var markMissing = function () { slot.classList.add("is-missing"); };
    if (img.complete && img.naturalWidth === 0) markMissing();
    img.addEventListener("error", markMissing);
  });
})();
