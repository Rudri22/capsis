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
    let result;
    for (const tab of tabs) {
      try {
        result = await chrome.tabs.sendMessage(tab.id, {action: "readCourses", term: connection.term});
        if (result?.ok) break;
      } catch { /* A newly installed script needs one normal page refresh. */ }
    }
    if (!result?.ok) throw new Error("Open RESIS in Chrome, sign in, and refresh that tab.");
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
  // Only our popup can pair or request a CAP-SIS write.
  if (!sender.url?.startsWith(chrome.runtime.getURL(""))) return;
  (async () => {
    if (message.action === "pair") {
      const connection = await post("pair", {code: message.code});
      await chrome.storage.local.set({connection, status: {message: "Paired. Use Sync now to test."}});
      await chrome.alarms.create("resis-refresh", {periodInMinutes: 15});
      return {message: "Paired with " + connection.name};
    }
    if (message.action === "sync") return await sync();
    throw new Error("Unknown connector action.");
  })().then(value => reply({ok: true, ...value})).catch(error => reply({ok: false, message: error.message}));
  return true;
});
