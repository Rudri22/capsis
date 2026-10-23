// CAP-SIS login: password visibility toggle and missing-asset slots. No other behaviour.
(function () {
  "use strict";

  // Mark an approved image as missing (labelled empty slot) instead of a broken-image icon.
  function watchAsset(slot) {
    var img = slot.querySelector("img");
    if (!img) return;
    var markMissing = function () { slot.classList.add("is-missing"); };
    if (img.complete && img.naturalWidth === 0) markMissing();
    img.addEventListener("error", markMissing);
  }
  document.querySelectorAll(".cl-page [data-asset]").forEach(watchAsset);

  // Show / hide password. A real button, revealed only when this script runs.
  var toggle = document.querySelector(".cl-field__toggle");
  var input = document.getElementById("id_password");
  if (!toggle || !input) return;
  var icon = toggle.querySelector(".cl-icon");
  toggle.hidden = false;
  toggle.addEventListener("click", function () {
    var show = input.type === "password";
    input.type = show ? "text" : "password";
    toggle.setAttribute("aria-pressed", String(show));
    toggle.setAttribute("aria-label", show ? "Hide password" : "Show password");
    icon.classList.toggle("cl-icon--eye", !show);
    icon.classList.toggle("cl-icon--eye-off", show);
    input.focus();
  });
  // Never leave the password readable after submitting.
  input.form.addEventListener("submit", function () { input.type = "password"; });
})();
