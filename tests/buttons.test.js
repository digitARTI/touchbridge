const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

const press = (action) => ({ type: 'buttons', button: 'left', action });
const ready = () => { const page = load(); page.config({}); return page; };

test('Sinistro and Destro click their button', () => {
  const page = ready();
  page.buttons.forEach((b) => b.onclick());
  assert.deepStrictEqual(page.sent().map((m) => `${m.button} ${m.action}`), ['left click', 'right click']);
});

test('Trascina holds and then releases the left button', () => {
  const page = ready();
  page.el('drag-toggle').onclick();
  assert.deepStrictEqual(page.sent(), [press('down')]);
  page.el('drag-toggle').onclick();
  assert.deepStrictEqual(page.sent(), [press('up')]);
});

test('a tap on the pad does not drop a locked drag', () => {
  const page = ready();
  page.el('drag-toggle').onclick();
  page.sent();
  page.down([50, 50]);
  page.up([50, 50]);
  assert.deepStrictEqual(page.sent(), []);
});

test('lifting the finger in touchscreen mode keeps a locked drag', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  page.el('drag-toggle').onclick();
  page.sent();
  page.down([50, 50]);
  page.up([50, 50]);
  assert.deepStrictEqual(page.sent().map((m) => m.action), ['move']);
});

test('a slightly wobbly tap is still a click and does not move the cursor', () => {
  const page = ready();
  page.down([50, 50]);
  page.move([56, 50]);
  page.up([56, 50]);
  assert.deepStrictEqual(page.sent(), [press('click')]);
});

test('a drag across the pad moves the cursor and does not click', () => {
  const page = ready();
  page.down([50, 50]);
  page.move([80, 50]);
  page.up([80, 50]);
  assert.deepStrictEqual(page.sent(), [{ type: 'touch', mode: 'touchpad', dx: 30, dy: 0 }]);
});

test('a long press is not a click', () => {
  const page = ready();
  page.down([50, 50]);
  page.wait(400);
  page.up([50, 50]);
  assert.deepStrictEqual(page.sent(), []);
});

for (const mode of ['touchpad', 'touchscreen']) {
  test(`two fingers scroll in ${mode} mode, with no click or cursor move`, () => {
    const page = ready();
    page.el(`tab-${mode}`).onclick();
    page.sent(); // the touchscreen asks for the screen first
    page.down([50, 50]);
    page.down([50, 50], [70, 50]);
    page.move([50, 65], [70, 65]);
    page.up([70, 65], [[50, 65]]);
    page.move([20, 20]);
    page.up([20, 20]);
    page.runTimers();
    assert.deepStrictEqual(page.sent(), [{ type: 'scroll', dx: 0, dy: 15 }, { type: 'scroll_end', vx: 0, vy: 0 }]); // each fake event takes 40 ms: the lift comes 120 ms after the scroll, past the 80 ms that still fling
  });
}

test('a touchscreen tap presses and releases where touched', () => {
  const page = ready();
  page.el('tab-touchscreen').onclick();
  page.sent();
  page.down([50, 25]);
  page.up([50, 25]);
  assert.deepStrictEqual(page.sent().map((m) => [m.action, m.x, m.y]), [['down', 0.5, 0.25], ['up', null, null]]);
});

for (const [name, button] of [['changing tab', 'tab-touchpad'], ['starting calibration', 'calibrate']]) {
  test(`${name} while a finger is down releases the button`, () => {
    const page = ready();
    page.el('tab-touchscreen').onclick();
    page.down([50, 50]);
    page.runTimers();
    page.sent();
    page.el(button).onclick();
    assert.deepStrictEqual(page.sent().filter((m) => m.type !== 'screen').map((m) => m.action), ['up']);
  });
}
