/* Presentation-only feedback; server validation and permissions remain authoritative. */
(() => {
  function restoreButtons() {
    document.querySelectorAll('[data-busy-label]').forEach(button => {
      button.textContent = button.dataset.busyLabel;
      button.disabled = false;
      button.removeAttribute('data-busy-label');
    });
  }
  window.addEventListener('pageshow', restoreButtons);
  document.addEventListener('submit', event => {
    const form = event.target;
    if (!form.matches('[data-busy-form]') || event.defaultPrevented) return;
    const button = event.submitter;
    if (!button) return;
    button.dataset.busyLabel = button.textContent.trim();
    button.textContent = form.dataset.busyForm || 'Working…';
    button.disabled = true;
  });
  function showConnectionError(event) {
    const alert = document.getElementById('connection-error');
    if (!alert) return;
    const status = event.detail.xhr?.status;
    alert.textContent = status === 403
      ? 'Your session or permissions may have changed. Reload the page and sign in again.'
      : "We couldn't complete that request. Check your connection and try again.";
    alert.hidden = false;
  }
  document.addEventListener('htmx:sendError', showConnectionError);
  document.addEventListener('htmx:responseError', showConnectionError);
  document.addEventListener('htmx:beforeRequest', () => {
    const alert = document.getElementById('connection-error');
    if (alert) alert.hidden = true;
  });
})();
