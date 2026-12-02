/* Request drawer preserves table position, filters and the active outcome tab. */
(() => {
  document.addEventListener('click', async event => {
    const button = event.target.closest('[data-copy-request-email]');
    if (!button) return;
    const draft = button.closest('[data-request-email]');
    const body = draft.querySelector('textarea');
    const status = draft.querySelector('[data-request-email-status]');
    try {
      const preview = draft.querySelector('[data-email-formatted]').cloneNode(true);
      const images = Array.from(preview.querySelectorAll('img'), image =>
        fetch(image.src).then(response => {
          if (!response.ok) throw new Error('Signature image unavailable');
          return response.blob();
        }).then(blob => new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = reject;
          reader.onload = () => {
            image.src = reader.result;
            resolve();
          };
          reader.readAsDataURL(blob);
        })));
      const html = Promise.all(images)
        .then(() => new Blob([preview.outerHTML], {type: 'text/html'}));
      await navigator.clipboard.write([new ClipboardItem({
        'text/html': html,
        'text/plain': new Blob([body.value], {type: 'text/plain'}),
      })]);
      status.textContent = 'Formatted message copied.';
    } catch {
      body.closest('details').open = true;
      body.classList.remove('visually-hidden');
      body.focus();
      body.select();
      status.textContent = 'Message selected. Copy it with your keyboard.';
    }
  });

  document.addEventListener('htmx:beforeSwap', event => {
    const {target, xhr} = event.detail;
    if (target?.id !== 'course-capacity-panel') return;
    const wasOpen = target.querySelector('#course-sections-details')?.open;
    const preserveDisclosure = settled => {
      if (settled.detail.xhr !== xhr) return;
      document.removeEventListener('htmx:afterSwap', preserveDisclosure);
      const disclosure = document.getElementById('course-sections-details');
      if (disclosure) disclosure.open = Boolean(wasOpen);
    };
    if (event.detail.shouldSwap) document.addEventListener('htmx:afterSwap', preserveDisclosure);
  });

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
    const target = event.detail.target;
    if (target?.id !== 'request-drawer-content') return;
    if (!drawer.open) drawer.showModal();
    if (drawer.classList.contains('request-review-dialog')) target.scrollTop = 0;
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
