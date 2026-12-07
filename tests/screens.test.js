const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

test('unpaired shows the pairing screen, paired shows the controls', () => {
  const page = load('');
  page.config({ paired: false, active: false });
  assert.deepStrictEqual([page.shown('pair-screen'), page.shown('control-screen')], [true, false]);
  page.config({});
  assert.deepStrictEqual([page.shown('pair-screen'), page.shown('control-screen')], [false, true]);
});

test('open mode goes straight to the controls', () => {
  const page = load('');
  page.config({ token_required: false });
  assert.strictEqual(page.shown('control-screen'), true);
});

test('a typed code is cleaned up before pairing', () => {
  const page = load('');
  page.config({ paired: false, active: false });
  page.el('token-input').value = ' ab12 cd ';
  page.el('pair-btn').onclick();
  assert.strictEqual(page.posts[0].body.token, 'AB12CD');
  page.reply(page.posts[0], { ok: true });
  assert.strictEqual(page.shown('control-screen'), true);
});

test('a wrong code says so and stays on the pairing screen', () => {
  const page = load('');
  page.config({ paired: false, active: false });
  page.el('token-input').value = 'NOPE';
  page.el('pair-btn').onclick();
  page.reply(page.posts[0], { ok: false });
  assert.strictEqual(page.el('pair-error').textContent, 'Codice errato');
  assert.strictEqual(page.shown('pair-screen'), true);
});

test('a typed code is reused when reconnecting', () => {
  const page = load('');
  page.config({ paired: false, active: false });
  page.el('token-input').value = 'AB12CD';
  page.el('pair-btn').onclick();
  page.reply(page.posts[0], { ok: true });
  page.socket().drop();
  page.runTimers();
  assert.strictEqual(page.socket().url, 'ws://mac:8000/ws?token=AB12CD');
});

test('a restarted server brings back the pairing screen', () => {
  const page = load('?token=OLD');
  page.config({});
  page.socket().drop();
  page.runTimers();
  page.config({ paired: false, active: false });
  assert.strictEqual(page.shown('pair-screen'), true);
  assert.strictEqual(page.el('token-input').value, '');
  assert.strictEqual(page.el('pair-error').textContent, 'Il codice è cambiato: scrivi quello nuovo');
});

test('the status line says who has control', () => {
  const page = load();
  page.config({ active: false });
  assert.strictEqual(page.el('conn-text').textContent, 'Un altro dispositivo ha il controllo');
  page.config({ active: true });
  assert.strictEqual(page.el('conn-text').textContent, 'Collegato');
});

test('Calibra only appears in touchscreen mode, and a new config keeps the mode', () => {
  const page = load();
  page.config({});
  assert.strictEqual(page.shown('calibrate'), false);
  page.el('tab-touchscreen').onclick();
  page.config({});
  assert.strictEqual(page.shown('calibrate'), true);
  page.el('tab-touchpad').onclick();
  assert.strictEqual(page.shown('calibrate'), false);
});

test('calibration records one point per tap', () => {
  const page = load();
  page.config({});
  page.el('tab-touchscreen').onclick();
  page.el('calibrate').onclick();
  for (const p of [[8, 8], [92, 8], [92, 92], [8, 92]]) { page.down(p); page.up(p); }
  assert.strictEqual(page.posts[0].url, '/api/calibration');
  assert.deepStrictEqual(page.posts[0].body.pairs.map((q) => [q.tx, q.ty]),
    [[0.08, 0.08], [0.92, 0.08], [0.92, 0.92], [0.08, 0.92]]);
});
