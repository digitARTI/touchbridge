// Blind users drive Tasti, Widget and Dashboard with VoiceOver.
const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const ready = () => { const page = load(); page.config({}); return page; };
const attr = (page, id, name) => page.el(id).getAttribute(name);
const state = (page, extra) => page.socket().onmessage({ data: JSON.stringify({ type: 'state', volume: 40, muted: false, mic_muted: false, ...extra }) });
const press = (page, name) => page.keys.find((k) => k.getAttribute('data-action') === name).onclick();

test('only the page on screen is readable', () => {
  const page = ready();
  const hidden = () => [0, 1, 2, 3, 4].map((n) => attr(page, `slide-${n}`, 'aria-hidden'));
  assert.deepStrictEqual(hidden(), ['false', 'true', 'true', 'true', 'true']);
  page.dots[1].onclick();
  assert.deepStrictEqual(hidden(), ['true', 'false', 'true', 'true', 'true']);
});

test('the page selector says which page is open', () => {
  const page = ready();
  page.dots[2].onclick();
  assert.deepStrictEqual(page.dots.map((d) => d.getAttribute('aria-current')), [undefined, undefined, 'page', undefined, undefined]);
});

test('drag, mute and mode say whether they are on', () => {
  const page = ready();
  assert.strictEqual(attr(page, 'drag-toggle', 'aria-pressed'), 'false');
  page.el('drag-toggle').onclick();
  assert.strictEqual(attr(page, 'drag-toggle', 'aria-pressed'), 'true');
  state(page, { muted: true });
  assert.strictEqual(attr(page, 'key-mute', 'aria-pressed'), 'true');
  page.el('tab-touchscreen').onclick();
  assert.deepStrictEqual([attr(page, 'tab-touchpad', 'aria-pressed'), attr(page, 'tab-touchscreen', 'aria-pressed')], ['false', 'true']);
});

test('a key that has nothing to do with sound does not announce the volume', () => {
  const page = ready();
  press(page, 'lock');
  state(page, {});
  assert.strictEqual(page.el('keys-msg').textContent, 'Fatto');
});

test('the microphone key announces the new state', () => {
  const page = ready();
  press(page, 'mic');
  state(page, { mic_muted: true });
  assert.strictEqual(page.el('keys-msg').textContent, 'Microfono spento');
});

test('pressing a key clears the old message so the same answer is read again', () => {
  const page = ready();
  press(page, 'lock');
  state(page, {});
  press(page, 'lock');
  assert.strictEqual(page.el('keys-msg').textContent, '');
});

test('the app keys take the names the computer sends', () => {
  const page = load();
  page.config({ apps: { app_browser: 'Edge', app_files: 'Esplora file', app_notes: 'Blocco note' } });
  assert.deepStrictEqual(['app_browser', 'app_files', 'app_notes'].map((n) => page.el(`label-${n}`).textContent),
    ['Edge', 'Esplora file', 'Blocco note']);
});
