const BASE = "http://127.0.0.1:8000/workflow/resis/bridge/";
let syncing = false;

async function post(action, payload, token) {
  const response = await fetch(BASE + action + "/", {
    method: "POST", headers: {"Content-Type": "application/json",
      ...(token ? {Authorization: "Bearer " + token} : {})},
    body: JSON.stringify(payload), signal: AbortSignal.timeout(30000)
  });
  if (!response.ok) throw new Error("CAP-SIS refused the update. Check the connection and semester.");
  return await response.json();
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
  if (alarm.name === "resis-refresh") sync().catch(() => {});
});
chrome.runtime.onStartup.addListener(async () => {
  if ((await chrome.storage.local.get("connection")).connection)
    await chrome.alarms.create("resis-refresh", {periodInMinutes: 15});
});
chrome.runtime.onMessage.addListener((message, sender, reply) => {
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
  })().then(value => reply({ok: true, ...value})).catch(error => reply({ok: false, message: error.message}));
  return true;
});
