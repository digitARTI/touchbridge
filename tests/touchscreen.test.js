// The Touchscreen mode of the Mouse page shows the computer's screen when it can.
const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const OFF = 'Accendi «Vedere il computer» nel pannello admin per vedere lo schermo';
const DENIED = 'Consenti Registrazione schermo al Terminale per vedere lo schermo';
const CONTROL = 'Un altro dispositivo ha il controllo';

const ready = () => { const page = load(); page.config({}); page.sent(); return page; };
const full = (page) => page.el('control-screen').classList.contains('screen-full');
const reply = (page, extra) => page.socket().receive(JSON.stringify({
  type: 'screen', on: true, enabled: true, permitted: true, available: true, touch: false, ...extra,
}));
const opened = (page) => page.win.calls.filter((c) => c[0] === 'screen.open');
const touchscreen = (page) => { page.el('tab-touchscreen').onclick(); page.sent(); };
const onScreen = (page) => { touchscreen(page); reply(page); page.sent(); };

test('touchscreen asks for the screen', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  page.el('tab-touchscreen').onclick(); // no view yet: asks again, the server takes a repeated on
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  reply(page);
  page.sent();
  page.el('tab-touchscreen').onclick(); // the screen is on view: nothing to ask
  assert.deepStrictEqual(page.sent(), []);
  assert.strictEqual(full(page), true);
});

test('touchscreen tapped again after a hint asks again', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { enabled: false });
  assert.strictEqual(page.el('msg').textContent, OFF);
  page.el('tab-touchscreen').onclick(); // Finestre turned on meanwhile
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  reply(page);
  assert.strictEqual(full(page), true);
  assert.strictEqual(page.el('msg').textContent, '');
});

test('touchscreen tapped again after a lost screen asks again', () => {
  const page = ready();
  onScreen(page);
  page.socket().receive(JSON.stringify({ type: 'win_closed', text: 'La finestra non è più disponibile' }));
  page.sent();
  page.el('tab-touchscreen').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  reply(page);
  assert.strictEqual(full(page), true);
});

test('asking again keeps a locked drag: the server keeps it held', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { enabled: false });
  page.el('drag-toggle').onclick();
  page.sent();
  page.el('tab-touchscreen').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  assert.strictEqual(page.el('drag-toggle').getAttribute('aria-pressed'), 'true');
  page.el('drag-toggle').onclick();
  assert.deepStrictEqual(page.sent().map((m) => [m.type, m.button, m.action]), [['buttons', 'left', 'up']]);
});

test('screen reply opens the full view', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { touch: true });
  assert.strictEqual(full(page), true);
  assert.deepStrictEqual(page.sent(), [{ type: 'win_open', id: 0 }]);
  const call = opened(page)[0];
  assert.strictEqual(call[1], page.el('mouse-body'));
  assert.strictEqual(call[2], true);
  assert.strictEqual(page.el('msg').textContent, '');
});

test('finestre off keeps the plain surface with the hint', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { enabled: false });
  assert.strictEqual(full(page), false);
  assert.strictEqual(opened(page).length, 0);
  assert.strictEqual(page.el('msg').textContent, OFF);
  assert.deepStrictEqual(page.sent(), []);
});

test('no permission keeps the plain surface with its hint', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { permitted: false });
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, DENIED);
});

test('no screen capture keeps the plain surface without a hint', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { available: false, enabled: false });
  assert.strictEqual(full(page), false);
  assert.strictEqual(opened(page).length, 0);
  assert.strictEqual(page.el('msg').textContent, '');
});

test('a late reply after leaving is ignored', () => {
  const page = ready();
  touchscreen(page);
  page.el('tab-touchpad').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: false }]);
  reply(page);
  assert.strictEqual(full(page), false);
  assert.strictEqual(opened(page).length, 0);
});

test('touchpad leaves the screen', () => {
  const page = ready();
  onScreen(page);
  page.el('tab-touchpad').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'win_close' }, { type: 'screen', on: false }]);
  assert.strictEqual(full(page), false);
  page.el('tab-touchpad').onclick();
  assert.deepStrictEqual(page.sent(), []);
});

test('Esci goes back to the touchpad', () => {
  const page = ready();
  onScreen(page);
  page.win.screenOpts.onExit();
  assert.deepStrictEqual(page.sent(), [{ type: 'win_close' }, { type: 'screen', on: false }]);
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('tab-touchpad').classList.contains('is-on'), true);
});

test('losing the page leaves the screen', () => {
  const page = ready();
  onScreen(page);
  page.setHidden(true);
  page.listeners.visibilitychange();
  assert.deepStrictEqual(page.sent(), [{ type: 'win_close' }, { type: 'screen', on: false }]);
  assert.strictEqual(full(page), false);
  page.setHidden(false);
  page.listeners.visibilitychange();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  reply(page);
  assert.strictEqual(full(page), true);
});

test('changing page leaves the screen, coming back asks again', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { enabled: false });
  page.dots[1].onclick();
  assert.deepStrictEqual(page.sent().filter((m) => m.type === 'screen'), [{ type: 'screen', on: false }]);
  page.dots[0].onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
});

test('the bar does not change page while the screen is full', () => {
  const page = ready();
  page.el('control-bar').clientWidth = 400;
  page.el('pages').clientWidth = 400;
  onScreen(page);
  page.swipe('control-bar', 300, 150, 500);
  assert.strictEqual(page.el('page-name').textContent, 'Mouse');
});

test('the switch turned off falls back with the hint', () => {
  const page = ready();
  onScreen(page);
  page.socket().receive(JSON.stringify({ type: 'win_closed', text: 'Finestre spente dal computer' }));
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, OFF);
  assert.deepStrictEqual(page.sent(), [{ type: 'win_close' }]); // screen mode stays on
  page.el('tab-touchpad').onclick();
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: false }]);
});

test('a capture that stops speaks of the screen, not of a window', () => {
  const page = ready();
  onScreen(page);
  page.socket().receive(JSON.stringify({ type: 'win_closed', text: 'La finestra non è più disponibile' }));
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, 'Lo schermo non è più disponibile');
});

test('another reason falls back with the server text', () => {
  const page = ready();
  onScreen(page);
  page.socket().receive(JSON.stringify({ type: 'win_closed', text: 'Errore del computer, riprova' }));
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, 'Errore del computer, riprova');
});

test('leaving the page with the screen open closes it and leaves screen mode once', () => {
  const page = ready();
  onScreen(page);
  page.dots[1].onclick();
  assert.deepStrictEqual(page.sent().filter((m) => m.type !== 'action'), [{ type: 'win_close' }, { type: 'screen', on: false }]);
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.win.screen.active(), false);
  page.dots[2].onclick();
  assert.deepStrictEqual(page.sent().filter((m) => m.type === 'screen' || m.type === 'win_close'), []);
});

test('a hint stays when the screen cannot be asked for', () => {
  const page = ready();
  touchscreen(page);
  reply(page, { enabled: false });
  page.socket().readyState = 3; // closing: nothing can be sent
  page.dots[1].onclick();
  page.dots[0].onclick();
  assert.strictEqual(page.el('msg').textContent, OFF);
});

test('control back asks again', () => {
  const page = ready();
  onScreen(page);
  page.config({ active: false });
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, CONTROL);
  page.sent();
  reply(page); // a late answer without the control
  assert.strictEqual(full(page), false);
  page.config({});
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  page.config({}); // a repeated config asks nothing
  assert.deepStrictEqual(page.sent(), []);
  reply(page);
  assert.strictEqual(full(page), true);
  assert.strictEqual(page.el('msg').textContent, '');
});

test('a dropped socket falls back and asks again once back', () => {
  const page = ready();
  onScreen(page);
  page.socket().drop();
  assert.strictEqual(full(page), false);
  assert.strictEqual(page.el('msg').textContent, '');
  page.runTimers();
  page.config({});
  assert.deepStrictEqual(page.sent(), [{ type: 'screen', on: true }]);
  reply(page);
  assert.strictEqual(full(page), true);
});

test('touchpad never asks for the screen', () => {
  const page = ready();
  page.socket().drop();
  page.runTimers();
  page.config({});
  page.setHidden(false);
  page.listeners.visibilitychange();
  assert.deepStrictEqual(page.sent(), []);
});
