(function () {
  'use strict';
  const name = document.querySelector('[data-header-name]');
  const control = document.querySelector('.cl-university__guest');
  const title = document.querySelector('[data-header-account-title]');
  const description = document.querySelector('[data-header-account-description]');
  const notifications = document.querySelector('[data-header-notifications]');
  if (!name || !control || !title || !description || !notifications) return;
  function update(user) {
    const displayName = user && (typeof user.name === 'string' && user.name.trim() || user.email || 'Account');
    name.textContent = displayName || 'Guest';
    control.setAttribute('aria-label', user ? 'Account: ' + displayName : 'Guest account, not signed in');
    control.setAttribute('title', user ? displayName : 'Not signed in');
    title.textContent = user ? displayName : 'Not signed in';
    description.textContent = user ? 'Signed in to CAP-SIS with Google.' : 'Use the form below to sign in to CAP-SIS.';
    notifications.textContent = user ? 'Notifications are not available in this preview yet.' : 'Sign in to view your notifications.';
  }
  document.addEventListener('capsis:google-authenticated', event => update(event.detail));
  document.addEventListener('capsis:google-signed-out', () => update(null));
})();
