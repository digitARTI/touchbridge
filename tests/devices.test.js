const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const message = (page, data) => page.socket().onmessage({ data: JSON.stringify(data) });
const raw = (page) => page.socket().sent.splice(0);
const memory = (initial = {}) => ({
  data: { ...initial },
  getItem(k) { return k in this.data ? this.data[k] : null; },
  setItem(k, v) { this.data[k] = v; },
  removeItem(k) { delete this.data[k]; },
});

test('after pairing with the code the page asks for a key and keeps it', () => {
  const store = memory();
  const page = load('', store);
  page.config({});
  assert.ok(raw(page).some((m) => m.type === 'remember'));
  message(page, { type: 'remember', key: 'K1' });
  assert.strictEqual(store.data.deviceKey, 'K1');
});

test('a stored key is sent first, and never in the address', () => {
  const page = load('?token=OLD', memory({ deviceKey: 'K1' }));
  page.socket().onopen();
  assert.strictEqual(page.socket().url, 'ws://mac:8000/ws');
  assert.deepStrictEqual(raw(page)[0], { type: 'auth', key: 'K1' });
});

test('with a stored key the pairing screen does not flash while checking', () => {
  const page = load('', memory({ deviceKey: 'K1' }));
  page.socket().onopen();
  page.el('pair-screen').classList.add('hidden');
  page.config({ paired: false, active: false });
  assert.strictEqual(page.shown('pair-screen'), false);
  message(page, { type: 'auth', ok: true });
  page.config({});
  assert.strictEqual(page.shown('control-screen'), true);
});

test('a refused key is thrown away and the code is asked', () => {
  const store = memory({ deviceKey: 'K1' });
  const page = load('', store);
  page.socket().onopen();
  page.config({ paired: false, active: false });
  message(page, { type: 'auth', ok: false });
  assert.strictEqual(store.data.deviceKey, undefined);
  assert.strictEqual(page.shown('pair-screen'), true);
});

test('being forgotten while connected brings back the pairing screen', () => {
  const store = memory({ deviceKey: 'K1' });
  const page = load('', store);
  page.socket().onopen();
  message(page, { type: 'auth', ok: true });
  page.config({});
  message(page, { type: 'auth', ok: false });
  page.config({ paired: false, active: false });
  assert.strictEqual(page.shown('pair-screen'), true);
});

test('storage that refuses to save does not break the page', () => {
  const broken = { getItem() { throw new Error('private'); }, setItem() { throw new Error('private'); }, removeItem() {} };
  const page = load('', broken);
  page.config({});
  message(page, { type: 'remember', key: 'K1' });
  assert.strictEqual(page.shown('control-screen'), true);
});

test('a forgotten device that types the code again is remembered again', () => {
  const page = load('');
  page.config({});
  page.socket().onmessage({ data: JSON.stringify({ type: 'auth', ok: false }) });
  page.config({ paired: false, active: false });
  page.socket().sent.length = 0;
  page.config({});
  assert.ok(page.socket().sent.some((m) => m.type === 'remember'));
});

test('the code does not stay in the address bar once paired', () => {
  const replaced = [];
  const page = load('?token=ABC', undefined, { replaceState: (a, b, url) => replaced.push(url) });
  page.config({});
  assert.deepStrictEqual(replaced, ['/']);
});
