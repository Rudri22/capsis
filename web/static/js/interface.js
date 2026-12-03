/* Shared loading feedback. Native form values and server validation stay intact. */
(() => {
  const activeForms = new Map();
  const activeRequests = new Map();
  const status = document.createElement('div');
  status.className = 'app-loading-status';
  status.hidden = true;
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  const statusSpinner = document.createElement('span');
  statusSpinner.className = 'app-loading-spinner';
  statusSpinner.setAttribute('aria-hidden', 'true');
  const statusText = document.createElement('span');
  status.append(statusSpinner, statusText);
  document.body.append(status);

  function updateStatus() {
    const busy = activeForms.size || activeRequests.size;
    status.hidden = !busy;
    statusText.textContent = busy ? 'Loading…' : '';
  }
  function startForm(form, button, label, preserveSubmitter) {
    if (activeForms.has(form)) return;
    const state = {busy: form.getAttribute('aria-busy'), controls: [], hidden: null};
    // Disabled submit buttons are omitted by native form submission. Preserve the chosen action.
    if (preserveSubmitter && button?.name) {
      state.hidden = document.createElement('input');
      state.hidden.type = 'hidden';
      state.hidden.name = button.name;
      state.hidden.value = button.value;
      form.append(state.hidden);
    }
    for (const control of form.querySelectorAll('button:not([type]), button[type="submit"], input[type="submit"]')) {
      state.controls.push({element: control, disabled: control.disabled});
      control.disabled = true;
    }
    if (button?.tagName === 'BUTTON') {
      state.button = button;
      state.children = document.createDocumentFragment();
      state.minWidth = button.style.minWidth;
      button.style.minWidth = `${button.getBoundingClientRect().width}px`;
      while (button.firstChild) state.children.append(button.firstChild);
      const spinner = document.createElement('span');
      spinner.className = 'app-loading-spinner';
      spinner.setAttribute('aria-hidden', 'true');
      button.append(spinner, document.createTextNode(label));
      button.classList.add('app-loading-button');
    }
    form.setAttribute('aria-busy', 'true');
    activeForms.set(form, state);
    updateStatus();
  }
  function finishForm(form) {
    const state = activeForms.get(form);
    if (!state) return;
    if (state.button) {
      state.button.replaceChildren(state.children);
      state.button.style.minWidth = state.minWidth;
      state.button.classList.remove('app-loading-button');
    }
    state.controls.forEach(({element, disabled}) => { element.disabled = disabled; });
    state.hidden?.remove();
    if (state.busy === null) form.removeAttribute('aria-busy');
    else form.setAttribute('aria-busy', state.busy);
    activeForms.delete(form);
    updateStatus();
  }
  window.addEventListener('pageshow', () => {
    for (const form of [...activeForms.keys()]) {
      finishForm(form);
      form.dispatchEvent(new Event('change', {bubbles:true}));
    }
    activeRequests.clear();
    updateStatus();
  });
  document.addEventListener('submit', event => {
    const form = event.target;
    if (activeForms.has(form)) { event.preventDefault(); return; }
    if (event.defaultPrevented || form.method === 'dialog' ||
        (form.target && form.target !== '_self') || form.hasAttribute('data-no-loading')) return;
    // HTMX owns serialization and is handled after its request parameters are prepared.
    if (form.closest('[hx-post], [hx-get], [hx-put], [hx-patch], [hx-delete]')) return;
    startForm(form, event.submitter,
      form.dataset.busyForm || (form.method === 'get' ? 'Loading…' : 'Working…'), true);
  });
  document.addEventListener('htmx:beforeRequest', event => {
    const form = event.detail.elt?.closest('form');
    if (form && activeForms.has(form)) event.preventDefault();
    const alert = document.getElementById('connection-error');
    if (alert) alert.hidden = true;
  });
  document.addEventListener('htmx:beforeSend', event => {
    const {xhr, elt, target} = event.detail;
    const candidate = elt?.closest('form');
    const verb = (event.detail.requestConfig?.verb || candidate?.method || 'get').toLowerCase();
    const form = ['get', 'head'].includes(verb) ? null : candidate;
    if (form) startForm(form, elt.tagName === 'BUTTON' ? elt :
      form.querySelector('button[type="submit"], button:not([type])'),
      form.dataset.busyForm || 'Working…', false);
    let indicator = null;
    if (target?.id === 'request-drawer-content' && target.closest('dialog')?.open && !form) {
      indicator = document.createElement('div');
      indicator.className = 'app-loading-inline';
      indicator.setAttribute('role', 'status');
      indicator.append(statusSpinner.cloneNode(true), document.createTextNode('Loading request…'));
      target.prepend(indicator);
    }
    activeRequests.set(xhr, {form, target, indicator, busy: target?.getAttribute('aria-busy')});
    target?.setAttribute('aria-busy', 'true');
    updateStatus();
  });
  function finishRequest(event) {
    const request = activeRequests.get(event.detail.xhr);
    if (!request) return;
    request.indicator?.remove();
    if (request.form) finishForm(request.form);
    if (request.target) {
      if (request.busy === null) request.target.removeAttribute('aria-busy');
      else request.target.setAttribute('aria-busy', request.busy);
    }
    activeRequests.delete(event.detail.xhr);
    updateStatus();
  }
  function showConnectionError(event) {
    finishRequest(event);
    const alert = document.getElementById('connection-error');
    if (!alert) return;
    alert.textContent = event.detail.xhr?.status === 403
      ? 'Your session or permissions may have changed. Reload the page and sign in again.'
      : "We couldn't complete that request. Check your connection and try again.";
    alert.hidden = false;
  }
  document.addEventListener('htmx:afterRequest', finishRequest);
  document.addEventListener('htmx:sendError', showConnectionError);
  document.addEventListener('htmx:responseError', showConnectionError);
  document.addEventListener('htmx:timeout', showConnectionError);
})();

/* Keep room setup focused on capacities that still need a staff decision. */
(() => {
  const forms = Array.from(document.querySelectorAll('form')).filter(form =>
    form.querySelector('input[name="action"][value="room"]'));
  if (!forms.length) return;
  const table = forms[0].closest('table');
  if (!table) return;
  if (table.closest('[data-review-rooms]')) return;
  document.querySelectorAll('.setup-note').forEach(note => {
    if (note.textContent.startsWith('53 rooms from the department list.')) note.remove();
  });
  let pending = 0;
  for (const form of forms) {
    const status = form.querySelector('select[name="status"]');
    if (!status) continue;
    if (status.value === 'confirmed') {
      form.closest('tr').hidden = true;
      continue;
    }
    pending++;
    // A single explicit confirmation saves the entered capacity and its status.
    status.closest('label').hidden = true;
    const button = form.querySelector('button');
    if (button) button.textContent = 'Confirm capacity';
    form.addEventListener('submit', () => { status.value = 'confirmed'; });
  }
  const summary = document.createElement('p');
  summary.className = 'setup-note';
  summary.setAttribute('role', 'status');
  summary.textContent = pending
    ? `${forms.length - pending} rooms confirmed. ${pending} need confirmation below.`
    : `All ${forms.length} imported room limits are confirmed.`;
  table.closest('.table-responsive').before(summary);
  if (!pending) table.closest('.table-responsive').hidden = true;
})();
