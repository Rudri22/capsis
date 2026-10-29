/* Native modal drawers supply keyboard focus containment and Escape dismissal. */
(() => {
  document.querySelectorAll('[data-header-panel]').forEach(trigger => {
    const panel = document.getElementById(trigger.dataset.headerPanel);
    if (!panel) return;
    trigger.addEventListener('click', () => {
      document.querySelectorAll('.cl-header-panel[open]').forEach(other => other.close());
      panel.showModal();
      trigger.setAttribute('aria-expanded', 'true');
    });
    panel.querySelectorAll('[data-header-close]').forEach(button => {
      button.addEventListener('click', () => panel.close());
    });
    panel.addEventListener('click', event => {
      if (event.target !== panel) return;
      const box = panel.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) panel.close();
    });
    panel.addEventListener('close', () => {
      trigger.setAttribute('aria-expanded', 'false');
      trigger.focus();
    });
  });
})();
