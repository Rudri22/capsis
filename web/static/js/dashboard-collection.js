(() => {
  const root = document.querySelector('[data-collection-token]');
  if (!root) return;
  const clock = root.querySelector('[data-countdown]');
  function tick() {
    if (!clock) return;
    const remaining = Math.max(0, Math.ceil((Date.parse(clock.dataset.countdown) - Date.now()) / 1000));
    const days = Math.floor(remaining / 86400);
    const hours = Math.floor(remaining % 86400 / 3600);
    const minutes = Math.floor(remaining % 3600 / 60);
    const seconds = remaining % 60;
    clock.textContent = remaining ? `${days ? days + 'd ' : ''}${hours}h ${minutes}m ${seconds}s remaining` : 'Updating collection status…';
  }
  tick();
  if (clock) setInterval(tick, 1000);
  root.querySelector('[data-copy-link]')?.addEventListener('click', async () => {
    const input = root.querySelector('#student-link');
    try {
      await navigator.clipboard.writeText(input.value);
      root.querySelector('[data-copy-status]').textContent = 'Link copied.';
    } catch (_) {
      input.select();
      root.querySelector('[data-copy-status]').textContent = 'Select and copy the link above.';
    }
  });
  async function poll() {
    if (document.hidden) return;
    const url = new URL(location.href);
    url.searchParams.set('status', '1');
    try {
      const response = await fetch(url, {cache:'no-store', headers:{Accept:'application/json'}});
      if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) return;
      const state = await response.json();
      if (state.token !== root.dataset.collectionToken) location.reload();
    } catch (_) { /* Retry without disrupting the current page. */ }
  }
  setInterval(poll, 10000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
})();
