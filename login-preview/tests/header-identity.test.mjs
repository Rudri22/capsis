import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const script = readFileSync(new URL('../public/static/login_page/university_identity/university_identity.js', import.meta.url), 'utf8');
function header() {
  const events = new Map();
  const elements = new Map();
  for (const selector of ['[data-header-name]', '.cl-university__guest', '[data-header-account-title]', '[data-header-account-description]', '[data-header-notifications]']) {
    elements.set(selector, {textContent: selector === '[data-header-name]' ? 'Guest' : '', attributes: {}, setAttribute(key, value) { this.attributes[key] = value; }});
  }
  vm.runInNewContext(script, {document: {querySelector: selector => elements.get(selector), addEventListener: (type, callback) => events.set(type, callback)}});
  return {elements, send: (type, detail) => events.get(type)({detail})};
}

test('verified sign-in and restored session display the actual name safely', () => {
  const {elements, send} = header();
  assert.equal(elements.get('[data-header-name]').textContent, 'Guest');
  send('capsis:google-authenticated', {name: '<Amina & Omar>', email: 'test@example.invalid'});
  assert.equal(elements.get('[data-header-name]').textContent, '<Amina & Omar>');
  assert.equal(elements.get('.cl-university__guest').attributes['aria-label'], 'Account: <Amina & Omar>');
  assert.equal(elements.get('[data-header-account-title]').textContent, '<Amina & Omar>');
});

test('successful sign-out returns header and notifications to the guest state', () => {
  const {elements, send} = header();
  send('capsis:google-authenticated', {name: 'Amina'});
  send('capsis:google-signed-out');
  assert.equal(elements.get('[data-header-name]').textContent, 'Guest');
  assert.equal(elements.get('[data-header-account-title]').textContent, 'Not signed in');
  assert.equal(elements.get('[data-header-notifications]').textContent, 'Sign in to view your notifications.');
});
