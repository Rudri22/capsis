(() => {
  const panel = document.getElementById("resis-connect-panel");
  if (!panel) return;
  const origin = "http://127.0.0.1:8000";
  if (location.origin !== origin) return;
  const term = panel.dataset.term;
  const status = document.getElementById("resis-connector-status");
  const connect = document.getElementById("resis-auto-connect");
  const sync = document.getElementById("resis-auto-sync");
  const pending = new Map();
  let busy = false, detected = false;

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
    try {
      const result = await request("status");
      detected = true;
      const paired = result.paired && panel.dataset.connected === "true";
      connect.hidden = paired;
      connect.disabled = false;
      sync.hidden = !paired;
      sync.disabled = false;
      status.textContent = paired
        ? "\u2713 Extension connected."
        : "Extension detected.";
    } catch (error) {
      if (!detected) status.textContent = error.message;
    }
  }
  window.addEventListener("message", event => {
    if (event.source !== window || event.origin !== origin) return;
    const result = event.data;
    if (result?.channel !== "capsis-resis-extension") return;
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
      const response = await fetch(location.href, {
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
    try { await request("sync"); location.reload(); }
    catch (error) {
      status.textContent = error.message === "Open RESIS in Chrome, sign in, and refresh that tab."
        ? "RESIS couldn’t provide " + panel.dataset.semester + ". Check that this semester is listed in RESIS and that you’re signed in."
        : error.message;
    }
    finally { busy = false; sync.disabled = false; panel.setAttribute("aria-busy", "false"); }
  });
  check();
})();
