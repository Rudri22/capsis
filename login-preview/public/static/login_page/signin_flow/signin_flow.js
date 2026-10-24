// Interactive UI preview. Only account identifiers and choices are remembered; never passwords.
(function () {
  "use strict";
  const stage = document.getElementById("cl-auth-stage");
  if (!stage) return;
  const ACCOUNT_KEY = "capsis.preview.accounts.v1";
  const PREF_KEY = "capsis.preview.session-choice.v1";
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const read = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; } };
  const write = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* State still works for this visit. */ } };
  const stored = read(ACCOUNT_KEY, []);
  let accounts = Array.isArray(stored) ? [...new Set(stored.filter(x => typeof x === "string" && x.trim() && x.length <= 150))].slice(0, 4) : [];
  let username = "";
  let state = accounts.length ? "accounts" : "identity";
  let returnState = state;
  let previousFocus;
  const esc = value => String(value).replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"})[ch]);
  const heading = text => '<h1 class="cl-flow__title" id="cl-signin-title" tabindex="-1">' + text + '</h1>';
  const button = (text, action, secondary = false) => '<button class="cl-flow__button' + (secondary ? ' cl-flow__button--secondary' : '') + '" type="button" data-action="' + action + '">' + text + '</button>';
  const identity = () => '<button class="cl-flow__identity" type="button" data-action="back"><span class="cl-flow__arrow" aria-hidden="true">←</span><span>' + esc(username) + '</span></button>';
  let googleUser = null;
  const googleOption = () => '<div class="cl-flow__google-group"><div class="cl-flow__divider" aria-hidden="true"><span>or</span></div><div class="cl-flow__google-mount" aria-label="Sign in with Google"><span class="cl-flow__google-loading">Loading Google sign-in…</span></div><p class="cl-flow__google-status" role="status" hidden></p></div>';

  function render(focus = true) {
    stage.dataset.state = state;
    if (state === "accounts") {
      stage.innerHTML = heading('Pick an account') + '<p class="cl-flow__description">Welcome back. Choose an account to continue.</p><ul class="cl-flow__accounts">' + accounts.map((account, i) => '<li class="cl-account"><button class="cl-account__select" type="button" data-action="select" data-index="' + i + '"><span class="cl-account__avatar" aria-hidden="true">' + esc(account.charAt(0).toUpperCase()) + '</span><span class="cl-account__text"><span class="cl-account__name">' + esc(account) + '</span><span class="cl-account__hint">Previously used on this device</span></span></button><button class="cl-account__options" type="button" aria-label="Options for ' + esc(account) + '" aria-expanded="false" data-action="options" data-index="' + i + '">⋮</button><div class="cl-account__menu" id="account-menu-' + i + '" hidden><button class="cl-account__forget" type="button" data-action="forget" data-index="' + i + '">Forget this account</button></div></li>').join('') + '</ul><button class="cl-account__select cl-account__another" type="button" data-action="another"><span class="cl-account__avatar" aria-hidden="true">+</span><span class="cl-account__name">Use another account</span></button>';
    } else if (state === "identity") {
      stage.innerHTML = (accounts.length ? '<button class="cl-flow__identity" type="button" data-action="accounts"><span class="cl-flow__arrow" aria-hidden="true">←</span><span>All accounts</span></button>' : '') + heading('Sign in') + '<form class="cl-flow__form" data-form="identity"><label class="cl-flow__label" for="id_username">Email or username</label><div class="cl-field"><input class="cl-field__input" id="id_username" name="username" type="text" placeholder="Your department account" value="' + esc(username) + '" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="150" required></div><button class="cl-flow__link" type="button" data-action="help">Need help signing in?</button><div class="cl-flow__actions"><button class="cl-flow__button cl-flow__button--continue" type="submit">Next</button></div></form>';
    } else if (state === "password") {
      stage.innerHTML = identity() + heading('Enter your password') + '<p class="cl-flow__description">Continue with your CAPSIS account.</p><form class="cl-flow__form" data-form="password"><label class="cl-flow__label" for="id_password">Password</label><div class="cl-field cl-field--password"><input class="cl-field__input" id="id_password" name="password" type="password" placeholder="Password" autocomplete="current-password" required><button class="cl-field__toggle" type="button" aria-label="Show password" aria-controls="id_password" aria-pressed="false" data-action="toggle-password"><span class="cl-icon cl-icon--eye" aria-hidden="true"></span></button></div><button class="cl-flow__link" type="button" data-action="help">Forgot your password?</button><div class="cl-flow__actions"><button class="cl-flow__button" type="submit">Sign in <span aria-hidden="true">→</span></button></div><p class="cl-flow__preview-hint">Interactive preview. Use a sample password.</p></form>';
    } else if (state === "stay") {
      stage.innerHTML = identity() + heading('Stay signed in?') + '<p class="cl-flow__description">Keep your next visit a little simpler on this device.</p><label class="cl-flow__check"><input type="checkbox" id="cl-dont-ask"><span>Don’t ask me again on this device</span></label><div class="cl-flow__actions">' + button('No', 'finish-no', true) + button('Yes', 'finish-yes') + '</div><p class="cl-flow__preview-hint">This preview saves your choice, not an authenticated session.</p>';
    } else if (state === "google-complete") {
      stage.innerHTML = heading('Welcome back') + '<p class="cl-flow__description">You’re signed in with Google.</p><div class="cl-flow__google-account"><span class="cl-account__avatar" aria-hidden="true">' + esc(googleUser.name.charAt(0).toUpperCase()) + '</span><div><strong>' + esc(googleUser.name) + '</strong><span>' + esc(googleUser.email) + '</span></div></div><p class="cl-flow__preview-hint">Your Google sign-in is verified for this login preview. The CAPSIS dashboard is not connected here yet.</p><div class="cl-flow__actions">' + button('Sign out', 'google-signout', true) + '</div><p class="cl-flow__google-status" role="status" hidden></p>';
    } else if (state === "help") {
      stage.innerHTML = '<button class="cl-flow__identity" type="button" data-action="help-back"><span class="cl-flow__arrow" aria-hidden="true">←</span><span>Back to sign in</span></button>' + heading('A little help') + '<p class="cl-flow__description">Need access to CAPSIS or help resetting your password? Contact the CAPSIS administrator at <a class="cl-flow__admin-email" href="mailto:capsis.aub@gmail.com">capsis.aub@gmail.com</a>.</p><div class="cl-flow__actions">' + button('Back to sign in', 'help-back', true) + '</div>';
    } else {
      stage.innerHTML = heading('Preview complete') + '<div class="cl-flow__complete-rule"></div><p class="cl-flow__description">Your account selection and sign-in preference are saved on this device for this preview. Authentication is handled by the CAPSIS application.</p><div class="cl-flow__actions">' + button('Back to accounts', 'accounts') + '</div>';
    }
    const content = document.createElement("div");
    content.className = "cl-flow__content";
    while (stage.firstChild) content.appendChild(stage.firstChild);
    stage.appendChild(content);
    if (state === "identity" || state === "accounts") {
      stage.insertAdjacentHTML("beforeend", googleOption());
      if (window.capsisGoogle) window.capsisGoogle.render(stage.querySelector(".cl-flow__google-mount"));
    }
    if (!motion.matches && typeof content.animate === "function") content.animate([{opacity:0,transform:"perspective(1000px) rotateY(-5deg) translateX(10px)"},{opacity:1,transform:"perspective(1000px) rotateY(0) translateX(0)"}],{duration:380,easing:"cubic-bezier(.2,.7,.3,1)"});
    if (focus) requestAnimationFrame(() => {
      const target = stage.querySelector('input:not([type="checkbox"]), h1');
      if (target) target.focus({preventScroll:true});
    });
  }
  function go(next) { state = next; render(); }
  function finish(stay) {
    const checkbox = stage.querySelector("#cl-dont-ask");
    const previous = read(PREF_KEY, {});
    const dontAsk = checkbox ? checkbox.checked : !!(previous && previous.dontAsk === true);
    accounts = [username, ...accounts.filter(account => account !== username)].slice(0,4);
    write(ACCOUNT_KEY, accounts);
    write(PREF_KEY, {stay:!!stay, dontAsk});
    go("complete");
  }
  stage.addEventListener("submit", event => {
    event.preventDefault();
    const form = event.target;
    if (!form.reportValidity()) return;
    if (form.dataset.form === "identity") {
      username = form.elements.username.value.trim();
      if (!username) { form.elements.username.setCustomValidity("Enter your email or username."); form.reportValidity(); return; }
      go("password");
    } else if (form.dataset.form === "password") {
      // No credential is read, stored, logged or sent by this static design preview.
      form.elements.password.value = "";
      const pref = read(PREF_KEY, {});
      if (pref && pref.dontAsk === true) finish(pref.stay === true);
      else go("stay");
    }
  });
  stage.addEventListener("input", event => { if (event.target.name === "username") event.target.setCustomValidity(""); });
  stage.addEventListener("click", event => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    const action = target.dataset.action;
    const i = Number(target.dataset.index);
    if (action === "google-signout") {
      target.disabled = true;
      window.capsisGoogle.signOut().then(() => { googleUser = null; go(accounts.length ? "accounts" : "identity"); }).catch(error => {
        target.disabled = false;
        const notice = stage.querySelector(".cl-flow__google-status"); notice.hidden = false; notice.textContent = error.message;
      });
    }
    else if (action === "select") { username = accounts[i]; go("password"); }
    else if (action === "another") { username = ""; go("identity"); }
    else if (action === "accounts") go(accounts.length ? "accounts" : "identity");
    else if (action === "back") go(state === "stay" ? "password" : accounts.length ? "accounts" : "identity");
    else if (action === "help") { returnState = state; go("help"); }
    else if (action === "help-back") go(returnState);
    else if (action === "finish-no" || action === "finish-yes") finish(action === "finish-yes");
    else if (action === "forget") { accounts.splice(i,1); write(ACCOUNT_KEY,accounts); username=""; go(accounts.length ? "accounts" : "identity"); }
    else if (action === "options") {
      const menu = stage.querySelector("#account-menu-" + i);
      const open = menu.hidden;
      closeMenus();
      menu.hidden = !open;
      target.setAttribute("aria-expanded",String(open));
      previousFocus = target;
      if (open) menu.querySelector("button").focus();
    } else if (action === "toggle-password") {
      const input = stage.querySelector("#id_password");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      target.setAttribute("aria-label",show ? "Hide password" : "Show password");
      target.setAttribute("aria-pressed",String(show));
      target.firstElementChild.className = "cl-icon " + (show ? "cl-icon--eye-off" : "cl-icon--eye");
    }
  });
  function closeMenus() {
    stage.querySelectorAll(".cl-account__menu").forEach(menu => { menu.hidden=true; });
    stage.querySelectorAll(".cl-account__options").forEach(button => button.setAttribute("aria-expanded","false"));
  }
  document.addEventListener("click", event => { if (!event.target.closest(".cl-account__options,.cl-account__menu")) closeMenus(); });
  stage.addEventListener("keydown", event => { if (event.key === "Escape") { closeMenus(); if (previousFocus && previousFocus.isConnected) previousFocus.focus(); } });
  document.addEventListener("capsis:google-authenticated", event => {
    googleUser = event.detail;
    go("google-complete");
  });
  render(false);
})();
