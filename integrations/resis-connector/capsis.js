// Relay explicit actions from the local CAP-SIS connection page, never from RESIS.
(() => {
  const origin = "http://127.0.0.1:8000";
  if (location.origin !== origin || !/^\/workflow\/semesters\/\d+\/resis\/$/.test(location.pathname)) return;
  window.addEventListener("message", async event => {
    if (event.source !== window || event.origin !== origin) return;
    const message = event.data;
    if (message?.channel !== "capsis-resis-page" || typeof message.id !== "string") return;
    if (!["status", "pair", "sync"].includes(message.action)) return;
    let result;
    try {
      result = await chrome.runtime.sendMessage({
        action: "app-" + message.action, term: message.term,
        ...(message.action === "pair" ? {code: message.code} : {})
      });
    } catch { result = {ok:false, message:"Reload the CAP-SIS connector in Chrome, then refresh this page."}; }
    // The worker never includes the persistent pairing token in this response.
    window.postMessage({channel:"capsis-resis-extension", id:message.id, ...result}, origin);
  });
  window.postMessage({channel:"capsis-resis-extension", ready:true}, origin);
})();
