import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const web = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(web, 'browser/package.json'));
const {chromium} = require(process.env.CAPSIS_PLAYWRIGHT_MODULE || 'playwright');
const fixture = JSON.parse(await fs.readFile(process.argv[2], 'utf8'));
const base = process.env.VERIFY_BASE_URL || 'http://127.0.0.1:8000';
const artifacts = path.join(web, 'browser/artifacts');
await fs.mkdir(artifacts, {recursive:true});
const browser = await chromium.launch({headless:true, channel:process.env.CAPSIS_BROWSER_CHANNEL || undefined});
const context = await browser.newContext({baseURL:base, viewport:{width:1440,height:1000},reducedMotion:'reduce'});
const page = await context.newPage();
page.setDefaultTimeout(20000);
const csv = rows => Buffer.from(rows.map(row => row.map(v => `"${String(v).replaceAll('"','""')}"`).join(',')).join('\n'));
const token = () => page.locator('input[name=csrfmiddlewaretoken]').first().getAttribute('value');

async function login(user) {
  await page.goto('/login/');
  await page.getByLabel('Email or username').fill(user.username);
  await page.getByRole('button', {name:'Continue', exact:true}).click();
  await page.getByLabel('Password', {exact:true}).fill(user.password);
  await Promise.all([
    page.waitForURL(url => !url.pathname.startsWith('/login')),
    page.getByRole('button', {name:'Continue', exact:true}).click(),
  ]);
}

async function logout() {
  await page.getByRole('button', {name:/^Account:/}).click();
  await page.getByRole('button', {name:'Log out',exact:true}).click();
  await page.waitForURL('**/login/');
  await page.goto('/review/');
  assert.ok(new URL(page.url()).pathname.startsWith('/login'));
}

async function upload(kind, rows, invalid=false) {
  await page.goto('/upload/');
  await page.getByLabel('Term',{exact:true}).selectOption(String(fixture.term_id));
  await page.getByLabel('Data type').selectOption(kind);
  await page.getByLabel('File',{exact:true}).setInputFiles({name:'synthetic.csv',mimeType:'text/csv',buffer:csv(rows)});
  await page.getByRole('button',{name:'Preview file',exact:true}).click();
  if (invalid) {
    await page.getByText(/Columns must match the template/).waitFor();
    assert.equal(await page.locator('input[name=token]').count(),0);
    return;
  }
  await page.getByRole('button',{name:/^Confirm import/}).click();
  await page.getByText(new RegExp(`Imported ${rows.length-1} ${kind} into`)).waitFor();
}

async function reporting(role) {
  await page.goto(fixture.reporting.overview+'?term='+fixture.term_id);
  async function charts() {
    assert.equal(await page.locator('[data-metric=total]').innerText(),'3');
    for (const kind of ['course','error','status']) {
      await page.locator(`#chart-${kind}[data-ready=true]`).waitFor();
    }
    const values=JSON.parse(await page.locator('#dashboard-chart-data').textContent());
    assert.deepEqual(values.courses,{labels:[fixture.course],values:[3]});
    assert.equal(values.errors.values.reduce((a,b)=>a+b,0),3);
    assert.equal(values.status.series.flatMap(s=>s.values).reduce((a,b)=>a+b,0),3);
    if(role==='staff') {
      assert.equal(await page.locator('.metric').filter({hasText:'Awaiting review'}).locator('.metric-value').innerText(),'0');
      assert.equal(await page.locator('.metric').filter({hasText:'Approved'}).locator('.metric-value').innerText(),'2');
      assert.equal(await page.locator('.metric').filter({hasText:'Rejected'}).locator('.metric-value').innerText(),'1');
    }
  }
  await charts();
  await page.getByRole('link',{name:'Change semester',exact:true}).click();
  await page.getByLabel('Semester',{exact:true}).selectOption(String(fixture.empty_term_id));
  await page.getByRole('button',{name:'Continue',exact:true}).click();
  await page.goto(fixture.reporting.overview+'?term='+fixture.empty_term_id);
  assert.equal(await page.locator('[data-metric=total]').innerText(),'0');
  assert.equal(await page.locator('canvas').count(),0);
  await page.getByText('No requests yet',{exact:true}).waitFor();
  await page.getByRole('link',{name:'Change semester',exact:true}).click();
  await page.getByLabel('Semester',{exact:true}).selectOption(String(fixture.term_id));
  await page.getByRole('button',{name:'Continue',exact:true}).click();
  await page.goto(fixture.reporting.overview+'?term='+fixture.term_id);
  await charts();
  for (const [kind,label] of [['csv','Export CSV'],['xlsx','Export Excel']]) {
    const pending=page.waitForEvent('download');
    await page.getByRole('link',{name:label,exact:true}).click();
    const download=await pending;
    assert.equal(download.suggestedFilename(),`capsis-${fixture.term_code}-requests.${kind}`);
    await download.saveAs(path.join(path.dirname(process.argv[2]),`${role}.${kind}`));
  }
  await page.screenshot({path:path.join(artifacts,`${role}-dashboard.png`),fullPage:true});
  await page.setViewportSize({width:375,height:900});
  // Chart.js responds to ResizeObserver asynchronously after the viewport changes.
  // Persistent overflow still fails; only allow time for the responsive layout to settle.
  await page.waitForFunction(()=>document.documentElement.scrollWidth<=window.innerWidth,
    undefined,{timeout:5000});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'Mobile dashboard overflows horizontally');
  await page.screenshot({path:path.join(artifacts,`${role}-dashboard-mobile.png`),fullPage:true});
  await page.setViewportSize({width:1440,height:1000});
}

try {
  await page.goto('/upload/');
  assert.ok(new URL(page.url()).pathname.startsWith('/login'));
  if(!fixture.core_only) {
    const download=await page.request.get(fixture.reporting.export+'?term='+fixture.term_id);
    assert.ok(new URL(download.url()).pathname.startsWith('/login'));
  }
  await login(fixture.admin);
  if(fixture.reporting) {
    await page.getByRole('heading',{name:'Select a Semester',exact:true}).waitFor();
    await page.getByLabel('Semester',{exact:true}).selectOption(String(fixture.term_id));
    await page.getByRole('button',{name:'Continue',exact:true}).click();
    // Login now opens the department Dashboard. This journey verifies the
    // reporting screen and its legacy import/review flow explicitly.
    await page.goto(fixture.reporting.overview+'?term='+fixture.term_id);
  }
  await page.getByText('No requests yet',{exact:true}).waitFor();
  await upload('sections',[['invalid_header'],['invalid row']],true);
  await upload('sections',[
    fixture.headers.sections,
    [fixture.term_code,fixture.course,'SMOKE1','1','MWF','09:00','09:50','30','35','Synthetic Instructor'],
    [fixture.term_code,fixture.course,'SMOKE2','2','TR','11:00','12:15','30','35','Synthetic Instructor'],
  ]);
  await upload('requests',[
    fixture.headers.requests,
    ...fixture.pseudonyms.map(p => [p,'CCE','E3',fixture.course,'SMOKE1','capacity','no','2026-10-22T09:00:00+03:00']),
  ]);
  await page.goto(fixture.reporting ? fixture.reporting.overview+'?term='+fixture.term_id : '/');
  // Guard against touching an existing active term in a shared development database.
  assert.equal(await page.locator('#suggestion-controls input[name=term]').getAttribute('value'),String(fixture.term_id));
  await page.getByRole('button',{name:'Generate suggestions',exact:true}).click();
  await page.getByText('Suggestions generated for 3 requests.',{exact:true}).waitFor({timeout:90000});
  if(!fixture.core_only) await reporting('admin');
  await logout();
  await login(fixture.staff);
  assert.equal((await page.request.get('/upload/')).status(),403);
  assert.equal((await page.request.post('/engine/generate/',{form:{term:fixture.term_id,csrfmiddlewaretoken:await token()}})).status(),403);
  await page.goto('/review/?q=NO-SUCH-SYNTHETIC');
  await page.getByText('No requests match these filters.',{exact:true}).waitFor();
  for (let i=0;i<3;i++) {
    await page.goto('/review/?q='+encodeURIComponent(fixture.pseudonyms[i]));
    await page.getByRole('link',{name:fixture.pseudonyms[i],exact:true}).click();
    await page.getByText('Weekly schedule preview',{exact:true}).waitFor();
    const action = await page.locator('#decision-form').getAttribute('action');
    if (i===0) {
      const invalid = page.waitForResponse(r => r.url().endsWith(action) && r.request().method()==='POST');
      await page.getByRole('button',{name:'Reject',exact:true}).click();
      assert.equal((await invalid).status(),400);
      await page.getByText('Give a reason to reject the request.',{exact:true}).waitFor();
      await page.getByRole('button',{name:/Approve top suggestion/}).click();
    } else if (i===1) {
      await page.locator('input[name=section]').nth(1).check();
      await page.getByLabel('Reason',{exact:false}).fill('Synthetic revision');
      await page.getByRole('button',{name:/Revise: grant section 2 instead/}).click();
    } else {
      await page.getByLabel('Reason',{exact:false}).fill('Synthetic rejection');
      await page.getByRole('button',{name:'Reject',exact:true}).click();
    }
    await page.getByText('This request has been decided.',{exact:false}).waitFor();
    assert.ok((await page.locator('section[aria-labelledby=history-heading]').innerText()).includes(fixture.staff.username));
    const forged = await page.request.post(action,{form:{action:'reject',reason:'Invalid replay',csrfmiddlewaretoken:await token()}});
    assert.equal(forged.status(),400);
    await page.screenshot({path:path.join(artifacts,`decision-${i+1}.png`),fullPage:true});
  }
  if(!fixture.core_only) await reporting('staff');
  await logout();
  console.log('PASS: real browser login, empty state, invalid upload, imports, suggestions, role boundaries, 3 decisions and logout.');
} catch (error) {
  // Screenshots contain synthetic records only. Never capture login/password fields.
  if (!new URL(page.url()).pathname.startsWith('/login')) {
    await page.screenshot({path:path.join(artifacts,'failure.png'),fullPage:true});
  }
  throw error;
} finally {
  await context.close();
  await browser.close();
}
