async function display() {
  const {connection, status} = await chrome.storage.local.get(["connection", "status"]);
  document.getElementById("semester").textContent = connection?.name || "No semester paired";
  document.getElementById("status").textContent = [status?.message, status?.sections ? status.sections + " sections" : "", status?.updated ? "RESIS updated: " + status.updated : ""].filter(Boolean).join(" · ") || "Open a signed-in RESIS tab to refresh.";
}
for (const action of ["pair", "sync"]) {
  document.getElementById(action).addEventListener("click", async () => {
    const button = document.getElementById(action);
    button.disabled = true;
    document.getElementById("status").textContent = "Connecting…";
    try {
      const result = await chrome.runtime.sendMessage({action,
        ...(action === "pair" ? {code: document.getElementById("code").value.trim()} : {})});
      if (!result?.ok) throw new Error(result?.message || "Cannot reach the connector.");
      document.getElementById("code").value = "";
      await display();
    } catch(error) { document.getElementById("status").textContent = error.message; }
    finally { button.disabled = false; }
  });
}
display().catch(() => {
  document.getElementById("status").textContent = "Chrome could not read the connector settings. Reload the extension and try again.";
});
