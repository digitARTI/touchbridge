// Two-finger scroll keeps going after the fingers lift: the iPad sends the speed, and a touch stops it.
const test = require('node:test');
const assert = require('node:assert');
const { load } = require('./page');

// Touch events come every 20 ms, about as often as the iPad's.
const ready = () => { const page = load(); page.eventsTake(20); page.config({}); page.sent(); return page; };
// Two fingers moving down 5 px every 20 ms (250 px/s).
const scrolling = (page, steps = 4) => {
  page.down([100, 100], [200, 100]);
  for (let i = 1; i <= steps; i++) page.move([100, 100 + i * 5], [200, 100 + i * 5]);
  page.sent();
};
const lift = (page) => { page.up([200, 140], [[100, 140]]); page.up([100, 140]); };
const types = (page) => page.sent().map((m) => m.type);

for (const mode of ['touchpad', 'touchscreen']) {
  test(`${mode}: lifting while moving sends the speed of the last 100 ms`, () => {
    const page = ready();
    page.el('tab-' + mode).onclick();
    page.sent();
    scrolling(page);
    lift(page);
    const [end] = page.sent();
    assert.strictEqual(end.type, 'scroll_end');
    assert.ok(Math.abs(end.vx) < 1, `vx ${end.vx}`);
    assert.ok(Math.abs(end.vy - 250) < 5, `vy ${end.vy}`);
  });
}

test('a flick from rest reads the speed of its moves, not of the rest before them', () => {
  const page = ready();
  page.down([100, 100], [200, 100]);
  page.wait(60); // the fingers rest before flicking
  for (let i = 1; i <= 3; i++) page.move([100, 100 + i * 10], [200, 100 + i * 10]); // 10 px / 20 ms: 500 px/s
  page.sent();
  lift(page);
  const [end] = page.sent();
  assert.strictEqual(end.type, 'scroll_end');
  assert.ok(Math.abs(end.vy - 500) < 125, `vy ${end.vy}`);
});

test('fingers still for over 80 ms before lifting send zero speed', () => {
  const page = ready();
  scrolling(page);
  page.wait(100);
  lift(page);
  assert.deepStrictEqual(page.sent(), [{ type: 'scroll_end', vx: 0, vy: 0 }]);
});

test('scroll_end goes once, when the last finger is up', () => {
  const page = ready();
  scrolling(page);
  page.up([200, 140], [[100, 140]]);
  assert.deepStrictEqual(page.sent(), []);
  page.up([100, 140]);
  assert.deepStrictEqual(types(page), ['scroll_end']);
});

test('one finger moving and tapping send no scroll_end', () => {
  const page = ready();
  page.down([100, 100]);
  page.move([140, 100]);
  page.move([180, 100]);
  page.up([180, 100]);
  page.down([100, 100]);
  page.up([100, 100]);
  assert.ok(!page.sent().some((m) => m.type === 'scroll_end'));
});

test('two fingers that never scrolled send no scroll_end', () => {
  const page = ready();
  page.down([100, 100], [200, 100]);
  lift(page);
  assert.ok(!page.sent().some((m) => m.type === 'scroll_end'));
});

test('a touch within 3 s of a fling sends scroll_stop first', () => {
  const page = ready();
  scrolling(page);
  lift(page);
  page.sent();
  page.wait(1000);
  page.down([100, 100]);
  assert.strictEqual(page.sent()[0].type, 'scroll_stop');
  page.up([100, 100]);
  page.sent();
  page.down([100, 100]); // stopped already: nothing more to stop
  assert.ok(!page.sent().some((m) => m.type === 'scroll_stop'));
});

test('a touch after 3 s does not send scroll_stop', () => {
  const page = ready();
  scrolling(page);
  lift(page);
  page.sent();
  page.wait(3100);
  page.down([100, 100]);
  assert.ok(!page.sent().some((m) => m.type === 'scroll_stop'));
});

test('a touch after a zero-speed end does not send scroll_stop', () => {
  const page = ready();
  scrolling(page);
  page.wait(100);
  lift(page);
  page.sent();
  page.down([100, 100]);
  assert.ok(!page.sent().some((m) => m.type === 'scroll_stop'));
});

test('a dropped scroll closes the phase with zero speed', () => {
  const page = ready();
  scrolling(page);
  page.el('tab-touchscreen').onclick(); // changing mode drops the gesture
  assert.deepStrictEqual(page.sent().filter((m) => m.type === 'scroll_end'), [{ type: 'scroll_end', vx: 0, vy: 0 }]);
  const again = ready();
  again.down([100, 100], [200, 100]);
  again.el('tab-touchscreen').onclick();
  assert.ok(!again.sent().some((m) => m.type === 'scroll_end'));
});
