// Runs on Google, with a private append-only submission ledger in Google Sheets.
// BOOTSTRAP is supplied privately during deployment; it is never sent to browsers.
function spreadsheet_() {
  const props = PropertiesService.getScriptProperties();
  let id = props.getProperty('LEDGER_ID');
  if (!id) {
    const lock = LockService.getScriptLock(); lock.waitLock(30000);
    try {
      id = props.getProperty('LEDGER_ID');
      if (!id) {
        const book = SpreadsheetApp.create('CAP-SIS student requests');
        book.getSheets()[0].setName('Config').appendRow(['Term', 'Configuration']);
        book.insertSheet('Catalog').appendRow(['Term', 'Section']);
        book.insertSheet('Submissions').appendRow(['Receipt', 'Received UTC', 'Verified email', 'Term', 'Record JSON']);
        props.setProperty('LEDGER_ID', book.getId()); id = book.getId();
      }
    } finally { lock.releaseLock(); }
  }
  return SpreadsheetApp.openById(id);
}

function config_(term) {
  if (!/^\d{6}$/.test(String(term))) throw new Error('Choose a valid semester.');
  const book = spreadsheet_();
  const values = book.getSheetByName('Config').getDataRange().getValues();
  const row = values.find((r, i) => i && String(r[0]) === String(term));
  if (!row) throw new Error('This semester is not available yet.');
  const config = JSON.parse(row[1]);
  config.sections = book.getSheetByName(config.catalog_sheet || 'Catalog').getDataRange().getValues()
    .filter((r, i) => i && String(r[0]) === String(term)).map(r => JSON.parse(r[1]));
  delete config.catalog_sheet;
  return config;
}

function renderStudentForm_(term) {
  let template;
  try {
    template = HtmlService.createTemplateFromFile('Index');
  } catch (error) {
    throw Object.assign(new Error('The Apps Script project needs an HTML file named Index.'), {
      code: 'INDEX_MISSING'
    });
  }
  try {
    template.term = term;
    const output = template.evaluate();
    if (output.getContent().includes('id="student-form"')) return output;
  } catch (error) { /* Report a deployment fix instead of internal template details. */ }
  throw Object.assign(new Error('Replace Index.html with the CAP-SIS form source.'), {
    code: 'INDEX_INVALID'
  });
}

function doGet(e) {
  const term = /^\d{6}$/.test(e.parameter.term || '') ? e.parameter.term : BOOTSTRAP.term;
  return renderStudentForm_(term).setTitle('CAP-SIS student requests')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function getPublicConfig(term) {
  spreadsheet_();
  const lock = LockService.getScriptLock(); lock.waitLock(30000);
  try { return config_(String(term)); } finally { lock.releaseLock(); }
}

function hex_(bytes) { return bytes.map(b => ((b + 256) % 256).toString(16).padStart(2, '0')).join(''); }
function hash_(value) { return hex_(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, value, Utilities.Charset.UTF_8)); }
function signature_(value) { return hex_(Utilities.computeHmacSha256Signature(value, BOOTSTRAP.secret)); }
function randomToken_() { return Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, ''); }
function same_(a, b) {
  if (typeof a !== 'string' || a.length !== b.length) return false;
  return [...a].reduce((v, c, i) => v | (c.charCodeAt(0) ^ b.charCodeAt(i)), 0) === 0;
}
function accepting_(config) {
  const now = Date.now();
  return config.accepting && (!config.opens_at || now >= Date.parse(config.opens_at))
    && (!config.closes_at || now < Date.parse(config.closes_at));
}

function requestEmailCode(term, email) {
  spreadsheet_();
  const lock = LockService.getScriptLock(); lock.waitLock(30000);
  try { return requestEmailCode_(term, email); } finally { lock.releaseLock(); }
}
function requestEmailCode_(term, email) {
  const config = config_(String(term)); email = String(email || '').trim().toLowerCase();
  if (!accepting_(config)) throw new Error('This request form is closed.');
  if (!isUniversityEmail_(email, config.email_domains)) throw new Error('Use your university email address.');
  const cache = CacheService.getScriptCache(); const key = 'otp:' + hash_(email);
  const old = cache.get(key); const previous = old ? JSON.parse(old) : null;
  if (previous && Date.now() - previous.sent < 60000) throw new Error('Wait one minute before requesting another code.');
  const quotaKey = 'otp-quota:' + hash_(email);
  const used = Number(cache.get(quotaKey) || 0);
  if (used >= 6 || MailApp.getRemainingDailyQuota() < 1) throw new Error('Verification is temporarily unavailable. Try again later.');
  const nonce = randomToken_();
  const code = String(parseInt(signature_(nonce).slice(0, 12), 16) % 1000000).padStart(6, '0');
  cache.put(key, JSON.stringify({hash: signature_(email + nonce + code), nonce, term: String(term), sent: Date.now(), attempts: 0}), 600);
  cache.put(quotaKey, String(used + 1), 3600);
  MailApp.sendEmail({to: email, subject: 'CAP-SIS verification code',
    body: 'Your CAP-SIS verification code is ' + code + '. It expires in 10 minutes. If you did not request it, ignore this email.'});
  return {nonce};
}

function verifyEmailCode(term, email, nonce, code) {
  if (typeof nonce !== 'string' || nonce.length !== 64 || !/^[0-9]{6}$/.test(String(code))) throw new Error('Enter the 6-digit verification code.');
  const lock = LockService.getScriptLock(); lock.waitLock(30000);
  try { return verifyEmailCode_(term, email, nonce, code); } finally { lock.releaseLock(); }
}
function verifyEmailCode_(term, email, nonce, code) {
  email = String(email || '').trim().toLowerCase();
  const cache = CacheService.getScriptCache(); const key = 'otp:' + hash_(email);
  const saved = cache.get(key); const record = saved ? JSON.parse(saved) : null;
  if (!record || record.term !== String(term) || record.nonce !== nonce || record.attempts >= 5) throw new Error('Request a new verification code.');
  record.attempts++; cache.put(key, JSON.stringify(record), Math.max(1, Math.floor((record.sent + 600000 - Date.now()) / 1000)));
  if (Date.now() - record.sent > 600000 || !same_(record.hash, signature_(email + nonce + String(code)))) throw new Error('That code is invalid or expired.');
  cache.remove(key); const token = randomToken_();
  cache.put('session:' + hash_(token), JSON.stringify({term: String(term), email}), 3600);
  return {token, email};
}

function submitStudentRequest(term, data, receipt, token, version) {
  if (typeof token !== 'string' || token.length > 128) throw new Error('Verify your email again.');
  const sessionText = CacheService.getScriptCache().get('session:' + hash_(String(token)));
  const session = sessionText ? JSON.parse(sessionText) : null;
  if (!session || session.term !== String(term)) throw new Error('Verify your university email again. Your answers remain on this page.');
  if (!/^[a-f0-9-]{36}$/i.test(String(receipt))) throw new Error('Reload the form and try again.');
  spreadsheet_(); // Initialize before taking the non-reentrant write lock.
  const lock = LockService.getScriptLock(); lock.waitLock(30000);
  try {
    const config = config_(String(term));
    const sheet = spreadsheet_().getSheetByName('Submissions');
    const previous = sheet.getRange('A:A').createTextFinder(receipt).matchEntireCell(true).findNext();
    if (previous) {
      const old = sheet.getRange(previous.getRow(), 1, 1, 5).getValues()[0];
      if (String(old[2]) !== session.email || String(old[3]) !== String(term)) throw new Error('Receipt conflict. Reload the form.');
      return {receipt};
    }
    if (!accepting_(config)) throw new Error('This request form is closed.');
    if (config.version !== version) throw new Error('The form changed. Reload it before submitting.');
    const checked = validateStudentAnswers_(config, data);
    const record = {id: receipt, submitted_at: new Date().toISOString(), email: session.email,
      email_verified: true, term: String(term), version, answers: checked.answers,
      resolved_schedule: checked.schedule, schema: config.schema, request_types: config.request_types};
    const encoded = JSON.stringify(record);
    if (encoded.length > 45000) throw new Error('The request is too large. Shorten the additional details.');
    sheet.appendRow([receipt, record.submitted_at, session.email, String(term), encoded]);
    SpreadsheetApp.flush();
    return {receipt};
  } finally { lock.releaseLock(); }
}

function json_(data) { return ContentService.createTextOutput(JSON.stringify(data)).setMimeType(ContentService.MimeType.JSON); }
function doPost(e) {
  try {
    const body = JSON.parse(e.postData.contents);
    // These are the same public student operations exposed by google.script.run.
    // Administrative configuration and response exports still require signatures.
    if (body.action === 'student') {
      if (e.postData.contents.length > 64000 || !/^\d{6}$/.test(String(body.term))
          || !Array.isArray(body.args) || body.args[0] !== String(body.term)) {
        throw new Error('Invalid student request.');
      }
      const lengths = {getPublicConfig: 1, requestEmailCode: 2, verifyEmailCode: 4, submitStudentRequest: 5};
      if (!Object.prototype.hasOwnProperty.call(lengths, body.method)
          || body.args.length !== lengths[body.method]) throw new Error('Unknown student action.');
      let result;
      switch (body.method) {
        case 'getPublicConfig': result = getPublicConfig(...body.args); break;
        case 'requestEmailCode': result = requestEmailCode(...body.args); break;
        case 'verifyEmailCode': result = verifyEmailCode(...body.args); break;
        case 'submitStudentRequest': result = submitStudentRequest(...body.args); break;
      }
      return json_({ok: true, result});
    }
    if (!/^\d{6}$/.test(String(body.term)) || typeof body.nonce !== 'string' || body.nonce.length > 80 || !Number.isFinite(Number(body.timestamp))
      || Math.abs(Date.now() / 1000 - Number(body.timestamp)) > 300
      || !same_(signature_(canonicalBridgeText_(body)), body.signature)) throw new Error('Invalid bridge request.');
    const cache = CacheService.getScriptCache(); const key = 'bridge:' + hash_(body.nonce);
    if (cache.get(key)) throw new Error('Expired bridge request.'); cache.put(key, 'used', 600);
    const data = JSON.parse(body.data); const term = String(body.term);
    if (body.action === 'configure') {
      renderStudentForm_(term);
      spreadsheet_();
      const lock = LockService.getScriptLock(); lock.waitLock(30000);
      try {
        const book = spreadsheet_(); const config = {...data}; delete config.sections;
        const configs = book.getSheetByName('Config');
        const values = configs.getDataRange().getValues();
        const at = values.findIndex((r, i) => i && String(r[0]) === term);
        // Stage the catalog before changing the configuration pointer.
        const catalogName = 'Catalog_' + term + '_' + data.version.slice(0, 20);
        let catalog = book.getSheetByName(catalogName);
        if (!catalog) {
          catalog = book.insertSheet(catalogName); catalog.appendRow(['Term', 'Section']);
        }
        if (catalog.getLastRow() !== data.sections.length + 1) {
          const rows = data.sections.map(s => [term, JSON.stringify(s)]);
          if (rows.length) catalog.getRange(2, 1, rows.length, 2).setValues(rows);
          SpreadsheetApp.flush();
        }
        config.catalog_sheet = catalogName;
        configs.getRange(at < 0 ? values.length + 1 : at + 1, 1, 1, 2).setValues([[term, JSON.stringify(config)]]);
        SpreadsheetApp.flush();
        for (const old of book.getSheets()) {
          if (old.getName().startsWith('Catalog_' + term + '_') && old.getName() !== catalogName) book.deleteSheet(old);
        }
        return json_({ok: true, version: data.version, sections: data.sections.length, spreadsheet: book.getId()});
      } finally { lock.releaseLock(); }
    }
    if (body.action === 'responses') {
      const sheet = spreadsheet_().getSheetByName('Submissions');
      const start = Math.max(2, Number(data.row) || 2); const last = sheet.getLastRow();
      const end = Math.min(last, start + 99);
      const records = end >= start ? sheet.getRange(start, 1, end - start + 1, 5).getValues()
        .filter(r => String(r[3]) === term).map(r => JSON.parse(r[4])) : [];
      return json_({ok: true, records, next_row: end >= start ? end + 1 : start, more: end < last});
    }
    throw new Error('Unknown bridge action.');
  } catch (error) {
    return json_({ok: false, error: String(error.message).slice(0, 200), error_code: error.code});
  }
}
