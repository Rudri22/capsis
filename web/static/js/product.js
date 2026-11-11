/* Request drawer preserves table position, filters and the active outcome tab. */
(() => {
  const drawer = document.getElementById('request-drawer');
  if (!drawer) return;
  let trigger = null;
  let triggerHref = null;
  document.addEventListener('click', event => {
    if (event.target.closest('a, button, input, select, textarea, label')) return;
    const review = event.target.closest('tr')?.querySelector('.product-review');
    if (review && !window.getSelection().toString()) review.click();
  });
  document.addEventListener('htmx:beforeRequest', event => {
    if (event.detail.target?.id === 'request-drawer-content' &&
        !drawer.contains(event.detail.elt)) {
      trigger = event.detail.elt;
      triggerHref = trigger.href;
    }
  });
  document.addEventListener('htmx:afterSwap', event => {
    if (event.detail.target?.id === 'request-drawer-content' && !drawer.open) drawer.showModal();
  });
  drawer.querySelector('[data-product-close]').addEventListener('click', () => drawer.close());
  drawer.addEventListener('click', event => {
    const box = drawer.getBoundingClientRect();
    if (event.target === drawer && (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom)) drawer.close();
  });
  drawer.addEventListener('close', () => {
    const restored = trigger?.isConnected ? trigger :
      [...document.querySelectorAll('.product-review')].find(link => link.href === triggerHref);
    restored?.focus({preventScroll:true});
  });
})();
