const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const ready = () => { const page = load(); page.config({}); return page; };
const key = (page, name) => page.keys.find((k) => k.getAttribute('data-action') === name);
const tap = (el, from, to) => {
  const at = (x) => ({ preventDefault() {}, touches: [], changedTouches: [{ clientX: x, clientY: 10 }] });
  el.handlers.touchstart(at(from));
  el.handlers.touchend(at(to));
};

test('a tap on a key asks the Mac for that action', () => {
  const page = ready();
  page.sent();
  tap(key(page, 'play_pause'), 100, 104);
  assert.deepStrictEqual(page.sent(), [{ type: 'action', name: 'play_pause' }]);
});

test('a swipe that starts on a key does not trigger it', () => {
  const page = ready();
  page.sent();
  tap(key(page, 'lock'), 300, 100);
  assert.deepStrictEqual(page.sent(), []);
});

test('opening the keys page asks for the current state', () => {
  const page = ready();
  page.sent();
  page.dots[1].onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'action', name: 'refresh' }]);
});

test('microphone and mute keys show their state', () => {
  const page = ready();
  const state = (extra) => page.socket().onmessage({ data: JSON.stringify({ type: 'state', ...extra }) });
  state({ muted: true, mic_muted: true });
  assert.strictEqual(page.el('mic-label').textContent, 'Microfono spento');
  assert.strictEqual(page.el('key-mic').classList.contains('is-alert'), true);
  assert.strictEqual(page.el('key-mute').classList.contains('is-on'), true);
  state({ muted: false, mic_muted: false });
  assert.strictEqual(page.el('mic-label').textContent, 'Microfono acceso');
});

test('an error from the Mac is shown on the keys page', () => {
  const page = ready();
  page.socket().onmessage({ data: JSON.stringify({ type: 'state', error: 'Serve il permesso' }) });
  assert.strictEqual(page.el('keys-msg').textContent, 'Serve il permesso');
});

test('the volume level is shown on the keys page', () => {
  const page = ready();
  const state = (extra) => page.socket().onmessage({ data: JSON.stringify({ type: 'state', ...extra }) });
  state({ volume: 56, muted: false });
  assert.strictEqual(page.el('keys-msg').textContent, 'Volume 56%');
  state({ volume: 56, muted: true });
  assert.strictEqual(page.el('keys-msg').textContent, 'Audio muto');
});
