// This script reads course inventory only. It never reads login fields, cookies,
// personal saved schedules, or response.registered, and never modifies RESIS.
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!message || sender?.id !== chrome.runtime.id || message.action !== "readCourses") return;
  const respond = value => {
    try { reply(value); } catch { /* The requesting tab or worker was closed. */ }
  };
  (async () => {
    function fail(text, code) {
      const error = new Error(text);
      error.publicCode = code;
      throw error;
    }
    const selector = document.getElementById("semesterSelector");
    if (!selector) {
      fail("Sign in to RESIS and refresh that tab, then retry.", "SIGN_IN_REQUIRED");
    }
    if (!Array.from(selector.options).some(o => o.value === message.term)) {
      const label = typeof message.termName === "string" ? message.termName : "The paired semester";
      fail(label + " is not available in RESIS yet. Choose a semester listed in RESIS.", "TERM_UNAVAILABLE");
    }
    const response = await fetch("/server/process.php?process=download", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/x-www-form-urlencoded"},
      body: new URLSearchParams({type: "semester", semesterID: message.term}),
      signal: AbortSignal.timeout(30000)
    });
    if (!response.ok) fail("RESIS refused the refresh. Check your signed-in tab.", "SOURCE_REFUSED");
    const data = await response.json();
    const source = data.semester;
    if (!source || !source.courses || typeof source.courses !== "object")
      fail("RESIS returned an unexpected response. Refresh RESIS and retry.", "SOURCE_CHANGED");
    const courses = {};
    for (const [crn, row] of Object.entries(source.courses)) {
      // Explicit allowlist: personal fields cannot reach the extension worker.
      courses[crn] = {crn: row.crn, subject: row.subject, num: row.num,
        section: row.section, title: row.title, mainProf: row.mainProf,
        seats: {capacity: row.seats?.capacity, reserved: row.seats?.reserved},
        sessions: (row.sessions || []).map(m => ({days: m.days, start: m.start,
          end: m.end, instructor: m.instructor, type: m.type, location: m.location}))};
    }
    if (!Object.keys(courses).length)
      fail("No sections returned; existing data was kept.", "NO_COURSES");
    respond({ok: true, payload: {time: source.time, semester: source.semester, courses}});
  })().catch(error => respond({ok:false, code:error.publicCode || "READ_FAILED",
    error:error.publicCode ? error.message : "Cannot read RESIS courses. Refresh the RESIS tab and retry."}));
  return true;
});
