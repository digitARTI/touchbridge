// The Touchscreen borrows the Finestre view to show the computer's screen (id 0).
const test = require('node:test');
const assert = require('node:assert');
const { load, packFrame } = require('./winpage');

const inputs = (sent) => sent.filter((m) => m.type === 'win_input');
const kinds = (sent) => inputs(sent).map((m) => m.kind);
const types = (sent) => sent.map((m) => m.type);
const views = (sent) => sent.filter((m) => m.type === 'win_view');
const has = (el, cls) => el.classList.contains(cls);
const within = (el, box) => { for (let n = el; n; n = n.parentNode) if (n === box) return true; return false; };
const fbtn = (page, label) => page.find('win-fbtn').find((b) => b.getAttribute('aria-label') === label);

// The screen in the Mouse page's box: the image fills the page under nothing.
function screenOn(page, opts) {
  const calls = { exit: 0, lost: [] };
  page.win.screen.open(page.box, {
    touch: false,
    onExit: () => { calls.exit++; },
    onLost: (text) => { calls.lost.push(text); },
    ...opts,
  });
  const wrap = page.one('win-wrap');
  const img = page.one('win-img');
  wrap.clientWidth = 768;
  wrap.clientHeight = 900;
  wrap.rect = { left: 0, top: 40, width: 768, height: 900 };
  img.rect = { left: 0, top: 40, width: 768, height: 466 };
  img.naturalWidth = 768;
  img.naturalHeight = 466;
  return calls;
}

// A window seen in Finestre, then the page left: a tab is kept on the device.
function afterFinestre(page) {
  page.open();
  page.win.show(false);
  page.take();
}

test('screen mode opens id 0 in the given box', () => {
  const page = load();
  afterFinestre(page);
  screenOn(page);
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_open', 'win_view']);
  assert.deepStrictEqual(sent[0], { type: 'win_open', id: 0, maxw: 768 });
  assert.deepStrictEqual(sent[1], { type: 'win_view', x: 0, y: 0, w: 1, h: 1, s: sent[1].s });
  const view = page.one('win-view');
  assert.strictEqual(view.parentNode, page.box);
  assert.strictEqual(within(view, page.root), false);
  assert.strictEqual(has(view, 'hidden'), false);
  assert.strictEqual(has(view, 'win-view-screen'), true);
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), true);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), true);
  assert.strictEqual(page.find('win-tab-on').length, 0);
  // Esci first in the floating box, then the window's own controls
  const float = page.one('win-float');
  const first = float.children[0];
  assert.strictEqual(first.nodeName, 'BUTTON');
  assert.strictEqual(first.textContent, 'Esci');
  assert.strictEqual(first.getAttribute('aria-label'), 'Esci dal touchscreen');
  assert.deepStrictEqual(float.children.slice(1, 4).map((b) => b.getAttribute('aria-label')), ['Tastiera', 'Zoom normale', 'Tasti']);
  assert.strictEqual(page.win.screen.active(), true);
});

test('screen mode stops a window still in view first', () => {
  const page = load();
  page.open();
  screenOn(page);
  assert.deepStrictEqual(types(page.take()), ['win_close', 'win_open', 'win_view']);
});

test('screen frames are shown and acked, never kept for a tab', () => {
  const page = load();
  afterFinestre(page);
  screenOn(page);
  const s = views(page.take())[0].s;
  const img = page.one('win-img');
  page.win.frame(packFrame(1, 10, 10, (s + 3) & 0xffff, [1, 2]));
  assert.deepStrictEqual(page.take(), [{ type: 'win_ack', n: 1 }]); // a view never asked: not shown
  assert.strictEqual(page.urls.made.length, 0);
  page.win.frame(packFrame(2, 10, 10, s, [0xff, 0xd8, 0xff, 0xd9]));
  assert.strictEqual(img.src, 'blob:1');
  img.onload();
  assert.deepStrictEqual(page.take(), [{ type: 'win_ack', n: 2 }]);
  assert.deepStrictEqual(page.urls.revoked, ['blob:1']); // the tabs keep nothing of the screen
});

test('windows raw touch sends down drag up and no tap', () => {
  const page = load();
  screenOn(page, { touch: true });
  page.take();
  page.down([384, 273]);
  assert.deepStrictEqual(page.take(), []); // a second finger may still come
  page.wait(80);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'down', x: 0.5, y: 0.5 }]);
  page.move([386, 273]); // no slop once down: Windows decides what a wobble is
  page.move([576, 273]);
  // moves come at most every DRAG_MS
  page.one('win-wrap').handlers.touchmove({ preventDefault() {}, touches: [{ clientX: 580, clientY: 273, target: page.one('win-img') }], changedTouches: [] });
  page.up([576, 273]);
  const sent = inputs(page.take());
  assert.deepStrictEqual(sent.map((m) => m.kind), ['drag', 'drag', 'up']);
  assert.deepStrictEqual(sent[2], { type: 'win_input', kind: 'up', x: 0.75, y: 0.5 });
  // a quick touch and a long one: Windows makes taps and right clicks of them
  page.tap(384, 273);
  page.down([384, 273]);
  page.wait(1000);
  page.up([384, 273]);
  page.tap(385, 273);
  assert.deepStrictEqual(kinds(page.take()), ['down', 'up', 'down', 'up', 'down', 'up']);
});

test('windows raw touch outside the image and a cancelled touch', () => {
  const page = load();
  screenOn(page, { touch: true });
  page.take();
  page.tap(384, 800); // the black band below the screen
  assert.deepStrictEqual(page.take(), []);
  page.down([384, 273]);
  page.one('win-wrap').handlers.touchcancel({ preventDefault() {} });
  assert.deepStrictEqual(page.take(), []); // cancelled before the down went out
  page.down([384, 273]);
  page.wait(80);
  page.one('win-wrap').handlers.touchcancel({ preventDefault() {} });
  assert.deepStrictEqual(kinds(page.take()), ['down', 'up']);
});

test('windows raw touch moved or lifted before the delay goes out at once', () => {
  const page = load();
  screenOn(page, { touch: true });
  page.take();
  page.down([384, 273]);
  page.move([576, 273]); // a real move: the down at the start point, then the drag
  assert.deepStrictEqual(inputs(page.take()), [
    { type: 'win_input', kind: 'down', x: 0.5, y: 0.5 },
    { type: 'win_input', kind: 'drag', x: 0.75, y: 0.5 },
  ]);
  page.up([576, 273]);
  assert.deepStrictEqual(kinds(page.take()), ['up']);
  page.wait(500);
  page.down([384, 273]);
  page.move([386, 273]); // a wobble alone does not beat a second finger
  assert.deepStrictEqual(page.take(), []);
  page.up([386, 273]); // a quick tap: down at the start point, up where it lifts
  assert.deepStrictEqual(inputs(page.take()), [
    { type: 'win_input', kind: 'down', x: 0.5, y: 0.5 },
    { type: 'win_input', kind: 'up', x: 386 / 768, y: 0.5 },
  ]);
  page.wait(500);
  assert.deepStrictEqual(page.take(), []); // no late down from the dropped timer
});

test('windows second finger lifts the first and only zooms', () => {
  const page = load();
  screenOn(page, { touch: true });
  page.take();
  page.down([300, 200]);
  page.down([300, 200], [400, 200]); // within the delay: nothing reaches Windows, no click
  assert.deepStrictEqual(page.take(), []);
  page.wait(500);
  assert.deepStrictEqual(page.take(), []);
  page.move([250, 200], [450, 200]); // pinch
  assert.match(page.one('win-img').style.webkitTransform, /scale\(2\)/);
  page.move([250, 300], [450, 300]); // pan, and past the edge
  page.move([250, 900], [450, 900]);
  page.up([250, 900], [[450, 900]]);
  page.up([450, 900]);
  const sent = page.take();
  assert.deepStrictEqual(inputs(sent), []); // no scroll goes to Windows
  assert.ok(views(sent).length >= 1);
  // at 1x too: two fingers moving together send nothing
  fbtn(page, 'Zoom normale').onclick();
  page.take();
  page.down([300, 200], [400, 200]);
  page.move([300, 246.6], [400, 246.6]);
  page.up([300, 246.6], [[400, 246.6]]);
  page.up([400, 246.6]);
  assert.deepStrictEqual(inputs(page.take()), []);
  // a second finger after the down went out lifts the first
  page.wait(500);
  page.down([300, 200]);
  page.wait(80);
  page.down([300, 200], [400, 200]);
  assert.deepStrictEqual(kinds(page.take()), ['down', 'up']);
});

test('mac screen keeps the window gestures', () => {
  const page = load();
  screenOn(page, { touch: false });
  page.take();
  page.tap(384, 273);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'tap', x: 0.5, y: 0.5, clicks: 1 }]);
  page.wait(400);
  page.down([384, 273]);
  page.wait(600);
  page.up([384, 273]);
  assert.deepStrictEqual(kinds(page.take()), ['rclick']);
  page.down([300, 200], [400, 200]);
  page.move([300, 246.6], [400, 246.6]);
  assert.deepStrictEqual(kinds(page.take()), ['scroll']);
});

test('the keyboard and the keys panel work on the screen', () => {
  const page = load();
  screenOn(page);
  page.take();
  fbtn(page, 'Tasti').onclick();
  page.find('win-key').find((b) => b.getAttribute('data-k') === 'esc').onclick();
  const kb = page.one('win-kb');
  kb.value = 'ciao';
  kb.handlers.input();
  assert.deepStrictEqual(inputs(page.take()), [
    { type: 'win_input', kind: 'key', k: 'esc', cmd: false },
    { type: 'win_input', kind: 'text', text: 'ciao' },
  ]);
});

test('esci calls onExit and close sends win_close', () => {
  const page = load();
  const calls = screenOn(page);
  page.take();
  fbtn(page, 'Esci dal touchscreen').onclick();
  assert.strictEqual(calls.exit, 1);
  assert.deepStrictEqual(page.take(), []); // client.js decides
  page.down([384, 273]);
  page.move([576, 273]);
  page.take();
  page.win.screen.close();
  assert.deepStrictEqual(page.take().map((m) => m.kind || m.type), ['up', 'win_close']);
  assert.strictEqual(page.win.screen.active(), false);
  assert.strictEqual(fbtn(page, 'Esci dal touchscreen'), undefined);
  page.win.screen.close();
  assert.deepStrictEqual(page.take(), []);
  assert.deepStrictEqual(calls.lost, []);
});

test('windows close lifts a finger still down', () => {
  const page = load();
  screenOn(page, { touch: true });
  page.down([384, 273]);
  page.wait(80);
  page.take();
  page.win.screen.close();
  assert.deepStrictEqual(page.take().map((m) => m.kind || m.type), ['up', 'win_close']);
});

test('screen view lost falls back to the plain surface', () => {
  const page = load();
  afterFinestre(page);
  const calls = screenOn(page);
  page.take();
  page.win.message({ type: 'win_closed', text: 'X' });
  assert.deepStrictEqual(calls.lost, ['X']);
  assert.strictEqual(page.win.screen.active(), false);
  assert.strictEqual(page.one('win-view').parentNode, page.root);
  assert.strictEqual(has(page.one('win-view'), 'hidden'), true);
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_close']);
  assert.strictEqual(page.find('win-tab-gone').length, 0); // no tab marked
  // the gone error does the same
  const again = screenOn(page);
  page.take();
  page.win.message({ type: 'win_error', text: 'La finestra non è più disponibile' });
  assert.deepStrictEqual(again.lost, ['La finestra non è più disponibile']);
  assert.deepStrictEqual(types(page.take()), ['win_close']);
  assert.strictEqual(page.find('win-tab-gone').length, 0);
  // another error only shows on the screen
  const third = screenOn(page);
  page.win.message({ type: 'win_error', text: 'Errore' });
  assert.deepStrictEqual(third.lost, []);
  assert.strictEqual(page.one('win-toast').textContent, 'Errore');
});

test('losing the control or the socket closes the screen and says so', () => {
  const page = load();
  let calls = screenOn(page);
  page.take();
  page.win.active(false);
  assert.deepStrictEqual(calls.lost, ['Un altro dispositivo ha il controllo']);
  assert.strictEqual(page.win.screen.active(), false);
  assert.strictEqual(page.one('win-view').parentNode, page.root);
  assert.deepStrictEqual(types(page.take()), ['win_close']);
  page.win.active(true); // the config repeats it: nothing asked for Finestre
  assert.deepStrictEqual(page.take(), []);
  calls = screenOn(page);
  page.take();
  page.win.drop();
  assert.deepStrictEqual(calls.lost, ['']);
  assert.strictEqual(page.win.screen.active(), false);
  assert.strictEqual(page.one('win-view').parentNode, page.root);
  assert.strictEqual(types(page.take()).filter((t) => t === 'win_list').length, 0);
});

test('the box goes back to Finestre after close', () => {
  const page = load();
  screenOn(page);
  page.win.screen.close();
  const view = page.one('win-view');
  assert.strictEqual(view.parentNode, page.root);
  assert.strictEqual(page.root.children[page.root.children.length - 1], view);
  assert.strictEqual(page.box.children.length, 0);
  assert.strictEqual(has(view, 'win-view-screen'), false);
  assert.strictEqual(page.one('win-float').children[0].getAttribute('aria-label'), 'Tastiera');
  page.take();
  // Finestre works as before
  const opened = page.open();
  assert.strictEqual(types(opened)[0], 'win_list');
  assert.deepStrictEqual(opened.find((m) => m.type === 'win_open'), { type: 'win_open', id: 5, maxw: 768 });
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), false);
  assert.strictEqual(has(page.tabs()[0], 'win-tab-on'), true);
  page.tap(384, 273);
  assert.deepStrictEqual(kinds(page.take()), ['tap']);
});

test('the keys panel open on the screen is closed for Finestre', () => {
  const page = load();
  screenOn(page);
  fbtn(page, 'Tasti').onclick();
  assert.strictEqual(has(page.one('win-keys'), 'win-keys-open'), true);
  page.win.screen.close();
  assert.strictEqual(has(page.one('win-keys'), 'win-keys-open'), false);
  assert.strictEqual(fbtn(page, 'Tasti').getAttribute('aria-expanded'), 'false');
  page.open();
  assert.strictEqual(has(page.one('win-keys'), 'win-keys-open'), false);
});

test('Esci without onExit does nothing', () => {
  const page = load();
  page.win.screen.open(page.box, { touch: false });
  page.take();
  fbtn(page, 'Esci dal touchscreen').onclick();
  assert.deepStrictEqual(page.take(), []);
  assert.strictEqual(page.win.screen.active(), true);
});
