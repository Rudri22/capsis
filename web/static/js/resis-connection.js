(() => {
  const panel = document.getElementById("resis-connect-panel");
  if (!panel) return;
  const origin = "http://127.0.0.1:8000";
  const directBridge = location.origin === origin;
  const chromeUrl = origin + location.pathname;
  const term = panel.dataset.term;
  const status = document.getElementById("resis-connector-status");
  const connect = document.getElementById("resis-auto-connect");
  const sync = document.getElementById("resis-auto-sync");
  let browserHelp = document.getElementById("resis-browser-help");
  let copyLink = document.getElementById("resis-copy-link");
  let checkAgain = document.getElementById("resis-check-again");
  const pending = new Map();
  let busy = false, checks = 0, bridgeSeen = false;
  let remoteMode = false, remotePaired = false, remoteReceived = panel.dataset.received || "";

  async function fetchLocal(url, options, timeout = 6000) {
    try {
      return await fetch(url, {...options, signal: AbortSignal.timeout(timeout)});
    } catch (error) {
      if (error.name === "TimeoutError")
        throw new Error("CAP-SIS did not respond in time. Try again.");
      throw error;
    }
  }

  async function remoteStatus() {
    const response = await fetchLocal(location.pathname + "?status=1", {credentials:"same-origin", cache:"no-store"});
    if (!response.ok) throw new Error("Could not check Chrome. Try again.");
    return await response.json();
  }
  function showRemote(result) {
    remotePaired = Boolean(result.paired);
    if (!result.paired || !result.online || !result.resis_open) {
      if (remoteMode) {
        remoteMode = false; sync.disabled = true;
        status.textContent = "Waiting for RESIS in Chrome. Keep that tab and the connector open.";
      }
      return false;
    }
    remoteMode = true;
    ++checks;
    connect.hidden = true;
    sync.hidden = false; sync.disabled = busy;
    if (browserHelp) browserHelp.hidden = true;
    if (checkAgain) checkAgain.disabled = false;
    status.textContent = "RESIS detected in Chrome. You can sync from this page.";
    return true;
  }
  async function remoteSync() {
    const previous = (await remoteStatus()).received;
    const csrf = panel.querySelector("input[name=csrfmiddlewaretoken]").value;
    const response = await fetchLocal(location.pathname, {method:"POST",credentials:"same-origin",
      headers:{"X-CSRFToken":csrf},body:new URLSearchParams({action:"remote_sync"})});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not request the Chrome sync.");
    const deadline = Date.now() + 120000;
    while (Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 2000));
      const state = await remoteStatus();
      if (state.error) throw new Error(state.error);
      if (state.received && state.received !== previous) return;
    }
    throw new Error("Chrome has not completed the sync. Keep RESIS open, then try again.");
  }

  // A running server may still have the earlier template cached. Keep recovery
  // available when fresh JavaScript is loaded into that older page, too.
  if (!browserHelp) {
    const node = (tag, text) => {
      const item = document.createElement(tag);
      if (text) item.textContent = text;
      return item;
    };
    browserHelp = node("div");
    browserHelp.id = "resis-browser-help";
    browserHelp.hidden = true;
    const label = node("label", "Open this link in Chrome");
    label.htmlFor = "resis-chrome-url";
    const url = node("input");
    url.id = label.htmlFor; url.type = "url"; url.readOnly = true;
    url.className = "form-control"; url.value = chromeUrl;
    copyLink = node("button", "Copy Chrome link");
    copyLink.id = "resis-copy-link"; copyLink.type = "button"; copyLink.className = "btn btn-primary";
    checkAgain = node("button", "Check again");
    checkAgain.id = "resis-check-again"; checkAgain.type = "button";
    checkAgain.className = "btn btn-outline-secondary";
    const actions = node("div"); actions.className = "product-actions";
    actions.append(copyLink, checkAgain);
    browserHelp.append(node("p", "Use Chrome with the CAP-SIS connector enabled and allowed on this site. The built-in preview cannot run Chrome extensions."), label, url, actions);
    status.after(browserHelp);
  }

  const chromeLink = document.getElementById("resis-chrome-url");
  if (chromeLink) chromeLink.value = chromeUrl;

  function working(text) {
    const spinner = document.createElement("span");
    spinner.className = "app-loading-spinner";
    spinner.setAttribute("aria-hidden", "true");
    status.replaceChildren(spinner, document.createTextNode(" " + text));
  }

  function request(action, data = {}) {
    const id = crypto.randomUUID();
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error("Reload the CAP-SIS connector in Chrome, then refresh this page."));
      }, action === "sync" ? 75000 : 6000);
      pending.set(id, result => {
        clearTimeout(timeout);
        result?.ok ? resolve(result) : reject(new Error(result?.message || "Cannot reach the connector."));
      });
      window.postMessage({channel:"capsis-resis-page", id, action, term, ...data}, origin);
    });
  }
  async function check() {
    if (busy) return;
    const attempt = ++checks;
    if (checkAgain) checkAgain.disabled = true;
    if (directBridge) working("Checking extension…");
    try {
      if (panel.dataset.connected === "true") {
        try { if (showRemote(await remoteStatus())) return; } catch { /* Direct bridge can still work. */ }
      }
      if (!directBridge) throw new Error("Open the connector link in Chrome.");
      const result = await request("status");
      if (attempt !== checks) return;
      if (browserHelp) browserHelp.hidden = true;
      const paired = result.paired && panel.dataset.connected === "true";
      connect.hidden = paired;
      connect.disabled = false;
      sync.hidden = !paired;
      sync.disabled = false;
      status.textContent = paired
        ? "\u2713 Extension connected."
        : "Extension detected.";
    } catch (error) {
      if (attempt !== checks) return;
      connect.hidden = true;
      connect.disabled = true;
      sync.hidden = true;
      if (browserHelp) browserHelp.hidden = false;
      status.textContent = remotePaired
        ? "Waiting for the paired Chrome connector. Open RESIS in Chrome. No CAP-SIS sign-in there is needed."
        : !directBridge
        ? "The Chrome connector uses 127.0.0.1:8000. Open the link below in Chrome."
        : bridgeSeen
        ? "The connector is present but could not respond. " + error.message
        : "The connector cannot communicate with this page. In Chrome, check that it is enabled and allowed on 127.0.0.1.";
    } finally {
      if (attempt === checks && checkAgain) checkAgain.disabled = false;
    }
  }
  checkAgain?.addEventListener("click", check);
  copyLink?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(chromeUrl);
      copyLink.textContent = "Link copied";
    } catch {
      document.getElementById("resis-chrome-url")?.select();
      status.textContent = "Copy the selected link and open it in Chrome.";
    }
  });
  window.addEventListener("message", event => {
    if (!directBridge || event.source !== window || event.origin !== origin) return;
    const result = event.data;
    if (result?.channel !== "capsis-resis-extension") return;
    bridgeSeen = true;
    if (result.ready) { check(); return; }
    const complete = pending.get(result.id);
    if (complete) { pending.delete(result.id); complete(result); }
  });
  connect.addEventListener("click", async () => {
    if (busy) return;
    busy = true; connect.disabled = true;
    panel.setAttribute("aria-busy", "true");
    working("Connecting this semester…");
    try {
      const csrf = panel.querySelector("input[name=csrfmiddlewaretoken]").value;
      const response = await fetchLocal(location.href, {
        method:"POST", credentials:"same-origin", headers:{"X-CSRFToken":csrf},
        body:new URLSearchParams({action:"auto_pair"})
      });
      if (!response.ok || !response.headers.get("content-type")?.includes("application/json"))
        throw new Error("Sign in to CAP-SIS again, then retry connecting.");
      const {code} = await response.json();
      await request("pair", {code});
      location.reload();
    } catch (error) {
      status.textContent = error.message;
      connect.disabled = false;
    } finally { busy = false; panel.setAttribute("aria-busy", "false"); }
  });
  sync.addEventListener("click", async () => {
    if (busy) return;
    busy = true; sync.disabled = true;
    panel.setAttribute("aria-busy", "true");
    working("Syncing semester courses…");
    try { if (remoteMode) await remoteSync(); else await request("sync"); location.reload(); }
    catch (error) {
      status.textContent = error.message === "Open RESIS in Chrome, sign in, and refresh that tab."
        ? "RESIS couldn’t provide " + panel.dataset.semester + ". Check that this semester is listed in RESIS and that you’re signed in."
        : error.message;
    }
    finally { busy = false; sync.disabled = false; panel.setAttribute("aria-busy", "false"); }
  });
  if (typeof setInterval === "function") setInterval(async () => {
    if (busy || bridgeSeen || panel.dataset.connected !== "true") return;
    try {
      const state = await remoteStatus();
      if (state.received && state.received !== remoteReceived) { location.reload(); return; }
      showRemote(state);
    } catch { /* A temporary server interruption must not change the pairing. */ }
  }, 5000);
  check();
})();
