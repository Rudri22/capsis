const BASE = "http://127.0.0.1:8000/workflow/resis/bridge/";
let syncing = false;
let checking = false;

function replyIfOpen(reply, value) {
  // A popup or page may close while a network request is still in flight.
  try { reply(value); } catch { /* The caller has gone; keep the pairing intact. */ }
}

function runBackground(task) {
  Promise.resolve().then(task).catch(async () => {
    try {
      await chrome.storage.local.set({status: {
        message: "The automatic check could not finish. Open CAP-SIS and try Sync now. Your pairing has been kept.",
        checked: new Date().toISOString()
      }});
    } catch { /* Chrome may be shutting down or unloading this worker. */ }
  });
}

async function post(action, payload, token) {
  const response = await fetch(BASE + action + "/", {
    method: "POST", headers: {"Content-Type": "application/json",
      ...(token ? {Authorization: "Bearer " + token} : {})},
    body: JSON.stringify(payload), signal: AbortSignal.timeout(30000)
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.error || "CAP-SIS refused the update. Check the connection and semester.");
  }
  return await response.json();
}

async function heartbeat() {
  if (checking) return;
  checking = true;
  try {
    const {connection} = await chrome.storage.local.get("connection");
    if (!connection) return;
    const tabs = await chrome.tabs.query({url: "https://resis.org/*"});
    const result = await post("heartbeat", {resis_open: tabs.length > 0}, connection.token);
    if (result.sync_requested) {
      try { await sync(); }
      catch (error) {
        await post("heartbeat", {resis_open: tabs.length > 0, error: error.message}, connection.token);
      }
    }
  } finally { checking = false; }
}

async function sync() {
  if (syncing) return {message: "A refresh is already running."};
  syncing = true;
  try {
    const {connection} = await chrome.storage.local.get("connection");
    if (!connection) throw new Error("Pair the connector with a CAP-SIS semester first.");
    const tabs = await chrome.tabs.query({url: "https://resis.org/*"});
    let result, failure;
    for (const tab of tabs) {
      try {
        result = await chrome.tabs.sendMessage(tab.id, {
          action: "readCourses", term: connection.term, termName: connection.name
        });
        if (result?.ok) break;
        if (result?.error && (!failure || result.code === "TERM_UNAVAILABLE")) failure = result;
      } catch { /* A newly installed script needs one normal page refresh. */ }
    }
    if (!result?.ok) throw new Error(failure?.error || "Open RESIS in Chrome, sign in, and refresh that tab.");
    const received = await post("snapshot", result.payload, connection.token);
    await chrome.storage.local.set({status: {message: received.message,
      sections: received.sections, updated: received.updated, checked: new Date().toISOString()}});
    return received;
  } catch (error) {
    await chrome.storage.local.set({status: {message: error.message, checked: new Date().toISOString()}});
    throw error;
  } finally { syncing = false; }
}

chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm?.name === "resis-refresh") runBackground(sync);
  if (alarm?.name === "resis-presence") runBackground(heartbeat);
});
// Reporting the paired browser does not require a CAP-SIS login in Chrome.
chrome.tabs.onUpdated?.addListener((id, change, tab) => {
  if (change?.status === "complete" && tab?.url?.startsWith("https://resis.org/")) runBackground(heartbeat);
});
chrome.tabs.onRemoved?.addListener(() => { runBackground(heartbeat); });
async function initialize() {
  await chrome.alarms.create("resis-presence", {periodInMinutes: 0.5});
  if ((await chrome.storage.local.get("connection")).connection)
    await chrome.alarms.create("resis-refresh", {periodInMinutes: 15});
  await heartbeat();
}
chrome.runtime.onStartup.addListener(() => { runBackground(initialize); });
chrome.runtime.onInstalled?.addListener(() => { runBackground(initialize); });
runBackground(initialize);
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!message || typeof message !== "object" || typeof message.action !== "string" || !sender) return;
  const popup = sender.id === chrome.runtime.id && sender.url === chrome.runtime.getURL("popup.html");
  let localPage = false;
  try {
    const url = new URL(sender.url);
    localPage = sender.id === chrome.runtime.id &&
      url.origin === "http://127.0.0.1:8000" &&
      /^\/workflow\/semesters\/\d+\/resis\/$/.test(url.pathname) &&
      sender.frameId === 0;
  } catch { /* Reject unknown senders. */ }
  const appAction = ["app-status", "app-pair", "app-sync"].includes(message.action);
  if (!(appAction ? localPage : popup)) return;
  (async () => {
    if (appAction && !/^\d{6}$/.test(message.term || "")) throw new Error("Select a valid semester.");
    if (message.action === "app-status") {
      const {connection} = await chrome.storage.local.get("connection");
      return {paired:connection?.term === message.term, name:connection?.name || ""};
    }
    if (message.action === "pair" || message.action === "app-pair") {
      if (typeof message.code !== "string" || !/^[A-Za-z0-9_-]{40,80}$/.test(message.code))
        throw new Error("Pairing code is invalid or expired.");
      const connection = await post("pair", {code: message.code});
      if (appAction && connection.term !== message.term) throw new Error("The semester does not match.");
      await chrome.storage.local.set({connection, status: {message: "Paired. Use Sync now to test."}});
      await chrome.alarms.create("resis-refresh", {periodInMinutes: 15});
      return {message: "Paired with " + connection.name};
    }
    if (message.action === "app-sync") {
      const {connection} = await chrome.storage.local.get("connection");
      if (connection?.term !== message.term) throw new Error("Connect this semester first.");
      return await sync();
    }
    if (message.action === "sync") return await sync();
    throw new Error("Unknown connector action.");
  })().then(
    value => replyIfOpen(reply, {ok: true, ...value}),
    error => replyIfOpen(reply, {ok: false, message: error?.message || "The connector action could not finish. Try again."})
  );
  return true;
});
