(function () {
  'use strict';
  let configPromise, sdkPromise, restored = false, config, initializedNonce;
  const renders = new WeakMap();
  function loadSDK() {
    if (!sdkPromise) sdkPromise = new Promise((resolve, reject) => {
      if (window.google && window.google.accounts) return resolve();
      const script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.onload = resolve;
      script.onerror = () => { sdkPromise = null; reject(new Error('Google sign-in could not load. Refresh to try again.')); };
      document.head.appendChild(script);
    });
    return sdkPromise;
  }
  async function getConfig() {
    if (!configPromise) configPromise = fetch('/api/auth/google', {credentials:'same-origin', cache:'no-store'})
      .then(async response => { const data = await response.json(); if (!response.ok) throw new Error(data.error || 'Google sign-in is unavailable.'); return data; })
      .catch(error => { configPromise = null; throw error; });
    config = await configPromise;
    return config;
  }
  function authenticated(user) {
    document.dispatchEvent(new CustomEvent('capsis:google-authenticated', {detail:user}));
  }
  async function receive(response) {
    const status = document.querySelector('.cl-flow__google-status');
    if (status) { status.hidden = false; status.textContent = 'Signing you in…'; }
    try {
      const result = await fetch('/api/auth/google', {
        method:'POST', credentials:'same-origin', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({credential:response.credential, nonce:config.nonce})
      });
      const data = await result.json();
      if (!result.ok) throw new Error(data.error || 'Google sign-in could not be verified.');
      authenticated(data.user);
    } catch (error) {
      configPromise = null;
      if (status) status.textContent = error.message;
      const mount = document.querySelector('.cl-flow__google-mount');
      if (mount) { renders.delete(mount); render(mount); }
    }
  }
  async function render(mount) {
    if (renders.has(mount)) return renders.get(mount);
    const task = renderMount(mount);
    renders.set(mount, task);
    return task;
  }
  async function renderMount(mount) {
    try {
      const [data] = await Promise.all([getConfig(), loadSDK()]);
      if (!restored) {
        restored = true;
        if (data.user) { authenticated(data.user); return; }
      }
      if (!mount.isConnected) return;
      if (initializedNonce !== data.nonce) {
        window.google.accounts.id.initialize({client_id:data.clientId, nonce:data.nonce, callback:receive, auto_select:false});
        initializedNonce = data.nonce;
      }
      mount.textContent = '';
      window.google.accounts.id.renderButton(mount, {type:'standard', theme:'outline', size:'large', text:'signin_with', shape:'rectangular', width:Math.min(400, mount.clientWidth), logo_alignment:'left'});
    } catch (error) {
      renders.delete(mount);
      if (!mount.isConnected) return;
      mount.textContent = '';
      const status = mount.parentElement.querySelector('.cl-flow__google-status');
      if (status) { status.hidden = false; status.textContent = error.message; }
    }
  }
  async function signOut() {
    const response = await fetch('/api/auth/google', {method:'DELETE', credentials:'same-origin'});
    if (!response.ok) throw new Error('Could not sign out. Please try again.');
    if (window.google && window.google.accounts) window.google.accounts.id.disableAutoSelect();
    configPromise = null;
    restored = true;
    document.dispatchEvent(new CustomEvent('capsis:google-signed-out'));
  }
  window.capsisGoogle = {render, signOut};
})();
