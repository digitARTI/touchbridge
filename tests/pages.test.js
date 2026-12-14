const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const ready = () => { const page = load(); page.config({}); page.el('pages').clientWidth = 400; page.el('control-bar').clientWidth = 400; return page; };
const name = (page) => page.el('page-name').textContent;

test('starts on the mouse page', () => {
  assert.strictEqual(name(ready()), 'Mouse');
});

test('swiping the bar changes page', () => {
  const page = ready();
  page.swipe('control-bar', 300, 150, 500);
  assert.strictEqual(name(page), 'Tasti');
  assert.strictEqual(page.el('track').style.transform, 'translate3d(-20%,0,0)');
});

test('on the mouse page the surface below the bar does not change page', () => {
  const page = ready();
  page.swipe('pages', 350, 50, 200);
  assert.strictEqual(name(page), 'Mouse');
});

test('on the other pages swiping anywhere changes page', () => {
  const page = ready();
  page.dots[1].onclick();
  page.swipe('pages', 300, 150, 500);
  assert.strictEqual(name(page), 'Widget');
  page.swipe('pages', 150, 300, 500);
  assert.strictEqual(name(page), 'Tasti');
});

test('a short slow drag snaps back, a quick flick does not', () => {
  const page = ready();
  page.dots[1].onclick();
  page.swipe('pages', 300, 230, 800);
  assert.strictEqual(name(page), 'Tasti');
  page.swipe('pages', 300, 230, 120);
  assert.strictEqual(name(page), 'Widget');
});

test('no wrapping past the first and last page', () => {
  const page = ready();
  page.swipe('control-bar', 50, 350, 200);
  assert.strictEqual(name(page), 'Mouse');
  page.dots[4].onclick();
  page.swipe('control-bar', 350, 50, 200);
  assert.strictEqual(name(page), 'Finestre');
});

test('a vertical drag does not change page', () => {
  const page = ready();
  page.dots[1].onclick();
  page.swipe('pages', 300, 220, 200, 200);
  assert.strictEqual(name(page), 'Tasti');
});

test('an interrupted swipe snaps back', () => {
  const page = ready();
  page.dots[1].onclick();
  page.swipe('pages', 300, 100, 200, 0, 'touchcancel');
  assert.strictEqual(page.el('track').style.transform, 'translate3d(-20%,0,0)');
});

test('leaving the mouse page releases Trascina and cancels calibration', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  page.el('calibrate').onclick();
  page.el('drag-toggle').onclick();
  page.sent();
  page.dots[1].onclick();
  assert.deepStrictEqual(page.sent().filter((m) => m.type !== 'action' && m.type !== 'screen'), [{ type: 'buttons', button: 'left', action: 'up' }]);
  assert.strictEqual(page.shown('overlay'), false);
  assert.strictEqual(page.el('drag-toggle').classList.contains('is-on'), false);
});

test('leaving the mouse page releases a finger held on the surface', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  page.down([50, 50]);
  page.runTimers();
  page.sent();
  page.dots[1].onclick();
  assert.deepStrictEqual(page.sent().filter((m) => m.type !== 'action' && m.type !== 'screen').map((m) => m.action), ['up']);
});

test('the mode tabs show only on the mouse page', () => {
  const page = ready();
  page.dots[2].onclick();
  assert.strictEqual(page.el('mode-tabs').classList.contains('invisible'), true);
  page.dots[0].onclick();
  assert.strictEqual(page.el('mode-tabs').classList.contains('invisible'), false);
});

test('the page survives a reconnection', () => {
  const page = ready();
  page.dots[2].onclick();
  page.socket().drop();
  page.runTimers();
  page.config({});
  assert.strictEqual(name(page), 'Widget');
});

test('a finger resting on the bar does not leave the pad button pressed', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  page.down([50, 50]);
  page.runTimers();
  page.restFingerElsewhere();
  page.sent();
  page.up([50, 50]);
  assert.deepStrictEqual(page.sent().map((m) => m.action), ['up']);
});

test('a second finger during a swipe puts the page back in place', () => {
  const page = ready();
  page.dots[1].onclick();
  page.touch('pages', 'touchstart', 300);
  page.touch('pages', 'touchmove', 200);
  page.touch('pages', 'touchstart', 200, 350);
  assert.strictEqual(page.el('track').style.transform, 'translate3d(-20%,0,0)');
  assert.strictEqual(page.el('track').classList.contains('is-dragging'), false);
});

test('a tap on the mouse surface does not end a swipe on the bar', () => {
  const page = ready();
  page.touch('control-bar', 'touchstart', 300);
  page.touch('control-bar', 'touchmove', 150);
  page.touch('pages', 'touchend');
  assert.strictEqual(name(page), 'Mouse');
  page.touch('control-bar', 'touchend');
  assert.strictEqual(name(page), 'Tasti');
});

test('on the long pages an up and down drag is left to the list', () => {
  const page = ready();
  page.dots[3].onclick();
  let blocked = 0;
  const fire = (type, x, y) => page.el('pages').handlers[type]({
    preventDefault: () => { blocked++; }, touches: [{ clientX: x, clientY: y }], changedTouches: [],
  });
  fire('touchstart', 200, 300);
  fire('touchmove', 195, 250);
  fire('touchmove', 100, 150);
  assert.strictEqual(blocked, 0);
  fire('touchstart', 200, 300);
  fire('touchmove', 100, 295);
  assert.strictEqual(blocked, 1);
});

test('dragging on a slider does not turn the page', () => {
  const page = ready();
  page.dots[3].onclick();
  const fire = (type, x) => page.el('pages').handlers[type]({
    preventDefault() {}, target: { nodeName: 'INPUT' }, touches: [{ clientX: x, clientY: 100 }], changedTouches: [],
  });
  fire('touchstart', 100);
  fire('touchmove', 350);
  fire('touchend', 350);
  assert.strictEqual(name(page), 'Dashboard');
});

const away = (page) => [0, 1, 2, 3, 4].map((n) => page.el(`slide-${n}`).classList.contains('is-away'));

test('while a page slides in, only it and the page it leaves are painted', () => {
  // Widget's fifty previews and the Dashboard's cards made every slide slow on old devices.
  const page = ready();
  page.dots[1].onclick();
  assert.deepStrictEqual(away(page), [false, false, true, true, true]);
  page.runTimers();
  assert.deepStrictEqual(away(page), [true, false, true, true, true]);
  page.dots[4].onclick();
  assert.deepStrictEqual(away(page), [true, false, true, true, false]);
});

test('a swipe shows only the neighbouring pages while the finger moves', () => {
  const page = ready();
  page.dots[1].onclick();
  page.runTimers();
  page.touch('pages', 'touchstart', 300);
  page.touch('pages', 'touchmove', 200);
  assert.deepStrictEqual(away(page), [false, false, false, true, true]);
});

const arriving = (page, n = 3) => page.el(`slide-${n}`).classList.contains('is-arriving');

test('the Dashboard slides in without its cards, which appear once it has arrived', () => {
  // Painting the cards while the page moves made the slide stutter on old devices.
  const page = ready();
  page.dots[3].onclick();
  assert.strictEqual(arriving(page), true);
  page.runTimers();
  assert.strictEqual(arriving(page), false);
  page.dots[0].onclick(); // leaving: the cards are already painted
  assert.strictEqual(arriving(page), false);
});

test('Widget slides in without its previews too', () => {
  const page = ready();
  page.dots[3].onclick();
  page.runTimers();
  page.dots[2].onclick();
  assert.deepStrictEqual([arriving(page, 2), arriving(page, 3)], [true, false]);
  page.runTimers();
  assert.strictEqual(arriving(page, 2), false);
  assert.deepStrictEqual([0, 1, 4].map((n) => arriving(page, n)), [false, false, false]);
});

test('a finger dragging the Dashboard in does not paint its cards', () => {
  const page = ready();
  page.dots[2].onclick();
  page.runTimers();
  page.touch('pages', 'touchstart', 300);
  page.touch('pages', 'touchmove', 200);
  assert.strictEqual(arriving(page), true);
  page.touch('pages', 'touchend', 200);
  page.runTimers();
  assert.strictEqual(name(page), 'Dashboard');
  assert.strictEqual(arriving(page), false);
});

test('Finestre is the fifth page', () => {
  const page = ready();
  page.dots[3].onclick();
  page.swipe('control-bar', 300, 150, 500);
  assert.strictEqual(name(page), 'Finestre');
  assert.strictEqual(page.el('track').style.transform, 'translate3d(-80%,0,0)');
});

test('on Finestre the surface below the bar does not change page', () => {
  const page = ready();
  page.dots[4].onclick();
  page.swipe('pages', 50, 350, 200);
  assert.strictEqual(name(page), 'Finestre');
  page.swipe('control-bar', 50, 350, 200);
  assert.strictEqual(name(page), 'Dashboard');
});

const winCalls = (page, name) => page.win.calls.filter((c) => c[0] === name).map((c) => c[1]);

test('the Finestre page is told when it is on screen', () => {
  const page = ready();
  assert.deepStrictEqual(winCalls(page, 'start'), ['send']);
  page.win.calls.length = 0;
  page.dots[4].onclick();
  assert.deepStrictEqual(winCalls(page, 'show'), [true]);
  page.dots[1].onclick();
  assert.deepStrictEqual(winCalls(page, 'show'), [true, false]);
});

test('a hidden page stops the window, a visible one asks again', () => {
  const page = ready();
  page.dots[4].onclick();
  page.win.calls.length = 0;
  page.setHidden(true);
  page.listeners.visibilitychange();
  assert.deepStrictEqual(winCalls(page, 'show'), [false]);
  page.setHidden(false);
  page.listeners.visibilitychange();
  assert.deepStrictEqual(winCalls(page, 'show'), [false, true]);
});

test('window messages and frames go to the Finestre page', () => {
  const page = ready();
  const list = { type: 'win_list', windows: [], enabled: true, permitted: true, supported: true };
  page.socket().receive(JSON.stringify(list));
  page.socket().receive(JSON.stringify({ type: 'win_error', text: 'x' }));
  page.socket().receive(JSON.stringify({ type: 'win_closed', text: 'y' }));
  page.socket().receive(JSON.stringify({ type: 'win_mark', id: 5, state: 'changed' }));
  const frame = new ArrayBuffer(12);
  page.socket().receive(frame);
  assert.deepStrictEqual(winCalls(page, 'message').map((m) => m.type), ['win_list', 'win_error', 'win_closed', 'win_mark']);
  assert.deepStrictEqual(winCalls(page, 'frame'), [frame]);
  assert.strictEqual(page.socket().binaryType, 'arraybuffer');
});

test('losing the connection or the control stops the window', () => {
  const page = ready();
  page.config({ active: false });
  assert.deepStrictEqual(winCalls(page, 'active'), [true, false]);
  page.socket().drop();
  assert.strictEqual(winCalls(page, 'drop').length, 1);
});
