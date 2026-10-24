// CAP-SIS login · AUTHENTICATION FORM: show / hide password.
// A real button, revealed only when this script runs, so the form works without JavaScript.
(function () {
  "use strict";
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
