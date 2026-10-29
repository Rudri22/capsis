// Progressive UI only: Django validates credentials and owns the session.
(function () {
  'use strict';
  const root = document.querySelector('[data-django-login]');
  if (!root) return;
  const section = root.closest('.cl-flow');
  const content = section.querySelector('.cl-flow__content');
  const username = root.elements.username;
  const password = root.elements.password;
  const identityFields = root.querySelector('[data-identity-fields]');
  const passwordFields = root.querySelector('[data-password-fields]');
  const title = section.querySelector('#cl-signin-title');
  const back = section.querySelector('[data-signin-back]');
  const submit = root.querySelector('[data-signin-submit]');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let step = section.dataset.loginErrors === 'true' ? 'password' : 'identity';
  function updateContinue() {
    if (root.getAttribute('aria-busy') === 'true') return;
    submit.disabled = step === 'identity' ? !username.value.trim() : !password.value.length;
  }
  function animate() {
    if (!motion.matches && content.animate) content.animate([
      {opacity:0,transform:'perspective(1000px) rotateY(-5deg) translateX(10px)'},
      {opacity:1,transform:'perspective(1000px) rotateY(0) translateX(0)'}
    ],{duration:380,easing:'cubic-bezier(.2,.7,.3,1)'});
  }
  function showStep(focus = true) {
    const enteringPassword = step === 'password';
    identityFields.hidden = enteringPassword;
    passwordFields.hidden = !enteringPassword;
    password.disabled = !enteringPassword;
    back.hidden = !enteringPassword;
    section.querySelector('[data-signin-account]').textContent = username.value;
    title.textContent = enteringPassword ? 'Enter your password' : 'Sign in';
    submit.textContent = 'Continue';
    updateContinue();
    if (focus) { animate(); (enteringPassword ? password : username).focus({preventScroll:true}); }
  }
  root.addEventListener('submit', event => {
    updateContinue();
    if (submit.disabled) { event.preventDefault(); return; }
    if (step !== 'identity') return; // A real, CSRF-protected POST to Django.
    event.preventDefault();
    username.value = username.value.trim();
    if (!username.reportValidity()) return;
    step = 'password';
    showStep();
  });
  back.addEventListener('click', () => {
    password.value = '';
    step = 'identity';
    showStep();
  });
  root.addEventListener('input', updateContinue);
  root.addEventListener('change', updateContinue);
  window.addEventListener('pageshow', updateContinue);
  const toggle = root.querySelector('[data-password-toggle]');
  toggle.hidden = false;
  toggle.addEventListener('click', () => {
    const show = password.type === 'password';
    password.type = show ? 'text' : 'password';
    toggle.setAttribute('aria-pressed', String(show));
    toggle.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    toggle.firstElementChild.className = 'cl-icon ' + (show ? 'cl-icon--eye-off' : 'cl-icon--eye');
  });
  root.querySelector('[data-help-link]').addEventListener('click', event => {
    event.preventDefault();
    section.querySelector('[data-signin-view]').hidden = true;
    const help = section.querySelector('[data-help-view]');
    help.hidden = false;
    animate();
    help.querySelector('h2').focus({preventScroll:true});
  });
  section.querySelectorAll('[data-help-back]').forEach(button => button.addEventListener('click', () => {
    section.querySelector('[data-help-view]').hidden = true;
    section.querySelector('[data-signin-view]').hidden = false;
    showStep();
  }));
  showStep(false);
})();
