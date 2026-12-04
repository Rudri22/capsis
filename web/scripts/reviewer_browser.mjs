// Exercise the frozen model review through the real interface on synthetic data.
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';

const web = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(path.join(web, 'browser/package.json'));
const {chromium} = require('playwright');
const folder = path.resolve(process.argv[2]);
const login = JSON.parse(await fs.readFile(path.join(folder, 'login.json'), 'utf8'));
const expected = JSON.parse(await fs.readFile(path.join(folder, 'expected.json'), 'utf8'));
assert.equal(expected.synthetic, true);
const base = process.env.VERIFY_BASE_URL || 'http://127.0.0.1:8132';
// Visual evidence: one screenshot per step and a video of the whole run.
const evidence = path.join(folder, 'evidence');
await fs.mkdir(evidence, {recursive: true});
const viewport = {width: 1440, height: 1000};
const browser = await chromium.launch({headless: true,
  channel: process.env.CAPSIS_BROWSER_CHANNEL || undefined,
  slowMo: Number(process.env.CAPSIS_SLOW_MO || 0)});
// Video needs Playwright's ffmpeg; it is opt-in so local runs without it still work.
const recordVideo = process.env.CAPSIS_RECORD_VIDEO === '1';
const context = await browser.newContext({baseURL: base, viewport,
  ...(recordVideo ? {recordVideo: {dir: evidence, size: viewport}} : {})});
const page = await context.newPage();
page.setDefaultTimeout(30000);
const checks = {};
const screenshots = [];
async function capture(name) {
  const file = name + '.png';
  await page.screenshot({path: path.join(evidence, file)});
  screenshots.push(file);
}
let video = null;
try {
  await page.goto('/login/');
  await capture('01-login-page');
  await page.getByLabel('Email or username').fill(login.username);
  await page.getByRole('button', {name: 'Continue', exact: true}).click();
  await page.getByLabel('Password', {exact: true}).fill(login.password);
  await Promise.all([
    page.waitForURL(url => !url.pathname.startsWith('/login')),
    page.getByRole('button', {name: 'Continue', exact: true}).click(),
  ]);
  await page.goto('/workflow/requests/?term=' + expected.term_pk);
  await capture('02-requests-before-generation');
  await page.getByRole('button', {name: 'Generate decisions', exact: true}).click();
  await page.getByText('Decisions generated', {exact: true}).waitFor();
  await capture('03-decisions-generated');
  await page.locator('.course-list-item').filter({hasText: 'EECE 490'}).click();
  await page.locator('a.product-review').click();
  let panel = page.locator('#request-drawer-content');
  await panel.getByRole('heading', {name: 'Model decision', exact: true}).waitFor();
  await capture('04-model-decision-another-section-99002');
  let text = await panel.innerText();
  assert.match(text, /Another section/);
  assert.match(text, /Allocator's suggested section[\s\S]*Section 2[^\n]*99002/);
  checks.real_model_and_allocator_visible = true;
  assert.equal(await panel.getByRole('button', {name: 'Agree', exact: true}).isDisabled(), true);
  checks.agree_disabled_without_selection = true;
  await capture('05-agree-disabled-before-selection');
  const selector = panel.locator('select[name="section"]');
  const other = await selector.locator('option').filter({hasText: '99002'}).getAttribute('value');
  await selector.selectOption(other);
  assert.equal(await panel.getByRole('button', {name: 'Agree', exact: true}).isEnabled(), true);
  checks.alternative_can_be_previewed = true;
  await capture('06-section-2-99002-previewed');
  await selector.selectOption(String(expected.undergraduate_section_pk));
  await panel.locator('textarea[name="reason"]').fill('Synthetic staff override in the browser task.');
  await panel.getByRole('button', {name: 'Agree', exact: true}).click();
  await panel.getByText(/Agreed.*Section 1.*99001/).waitFor();
  checks.staff_override_recorded = true;
  await capture('07-staff-override-section-1-99001-agreed');
  await page.reload();
  await page.locator('a.product-review').click();
  panel = page.locator('#request-drawer-content');
  await panel.getByText(/Agreed.*Section 1.*99001/).waitFor();
  text = await panel.innerText();
  assert.match(text, /Another section/);
  assert.match(text, /Allocator's suggested section[\s\S]*Section 2[^\n]*99002/);
  checks.override_and_original_recommendation_survive_reload = true;
  await capture('08-after-reload-override-and-proposal-kept');
  video = page.video();
  const receipt = {synthetic: true, checks, all_checks_passed: Object.values(checks).every(Boolean),
    browser: await browser.version(),
    evidence: {folder: 'evidence', screenshots, video: recordVideo ? 'reviewer-task.webm' : null},
    scope: 'Automated fresh browser task on the real frozen scorer and allocator. '
      + 'The separate stored-state verifier checks seat accounting and registrations. '
      + 'This is not a staff-use study or a historical-comparison rerun.'};
  await fs.writeFile(path.join(folder, 'browser-verification.json'), JSON.stringify(receipt, null, 2) + '\n');
  console.log(JSON.stringify(receipt, null, 2));
} catch (error) {
  await page.screenshot({path: path.join(evidence, 'failure.png')}).catch(() => {});
  throw error;
} finally {
  video = video || page.video();
  await context.close();
  if (video) {
    await fs.rename(await video.path(), path.join(evidence, 'reviewer-task.webm')).catch(() => {});
  }
  await browser.close();
}
