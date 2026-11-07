// This script reads course inventory only. It never reads login fields, cookies,
// personal saved schedules, or response.registered, and never modifies RESIS.
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || message.action !== "readCourses") return;
  (async () => {
    const selector = document.getElementById("semesterSelector");
    if (!selector || !Array.from(selector.options).some(o => o.value === message.term)) {
      throw new Error("Sign in to RESIS and check that the paired semester is available.");
    }
    const response = await fetch("/server/process.php?process=download", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/x-www-form-urlencoded"},
      body: new URLSearchParams({type: "semester", semesterID: message.term}),
      signal: AbortSignal.timeout(30000)
    });
    if (!response.ok) throw new Error("RESIS refused the refresh. Check your signed-in tab.");
    const data = await response.json();
    const source = data.semester;
    if (!source || typeof source.courses !== "object") throw new Error("RESIS returned an unexpected response.");
    const courses = {};
    for (const [crn, row] of Object.entries(source.courses)) {
      if (row.subject !== "EECE") continue;
      // Explicit allowlist: personal fields cannot reach the extension worker.
      courses[crn] = {crn: row.crn, subject: row.subject, num: row.num,
        section: row.section, title: row.title, mainProf: row.mainProf,
        seats: {capacity: row.seats?.capacity, reserved: row.seats?.reserved},
        sessions: (row.sessions || []).map(m => ({days: m.days, start: m.start,
          end: m.end, instructor: m.instructor, type: m.type, location: m.location}))};
    }
    if (!Object.keys(courses).length) throw new Error("No EECE sections returned; existing data was kept.");
    reply({ok: true, payload: {time: source.time, semester: source.semester, courses}});
  })().catch(() => reply({ok: false, error: "Cannot read RESIS courses. Sign in, refresh the RESIS tab, and retry."}));
  return true;
});
