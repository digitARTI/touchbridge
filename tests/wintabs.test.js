const test = require('node:test');
const assert = require('node:assert');
const same = (a, b, m) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b), m);
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function loadModule() {
  const win = {};
  const src = fs.readFileSync(path.join(__dirname, '..', 'touchbridge', 'app', 'static', 'wintabs.js'), 'utf8');
  vm.runInNewContext(src, { window: win, JSON: JSON });
  return win.TBWinTabs;
}

function fakeStorage(initial) {
  const data = {};
  if (initial !== undefined) data['tb.wintabs'] = initial;
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem(k, v) { data[k] = String(v); } };
}
const throwing = { getItem() { throw new Error('private'); }, setItem() { throw new Error('private'); } };
const w = (id, app, title) => ({ id: id, app: app || 'Terminale', title: title || '~/' + id });

test('add up to six, the seventh is full', () => {
  const t = loadModule().create(null);
  for (let i = 1; i <= 6; i++) assert.strictEqual(t.add(w(i)), 'added');
  assert.strictEqual(t.add(w(7)), 'full');
  assert.strictEqual(t.list().length, 6);
  assert.strictEqual(t.active(), 6);
  assert.strictEqual(t.MAX, 6);
  same(t.ids(), [1, 2, 3, 4, 5, 6]);
  assert.ok(t.has(3) && !t.has(7));
});

test('adding a present tab makes it active', () => {
  const t = loadModule().create(null);
  t.add(w(1)); t.add(w(2));
  assert.strictEqual(t.add(w(1)), 'present');
  assert.strictEqual(t.active(), 1);
  assert.strictEqual(t.list().length, 2);
});

test('remove active goes left, else right, else null', () => {
  const t = loadModule().create(null);
  t.add(w(1)); t.add(w(2)); t.add(w(3));
  t.setActive(2);
  assert.strictEqual(t.remove(2), 1);
  t.setActive(1);
  assert.strictEqual(t.remove(1), 3);
  assert.strictEqual(t.remove(3), null);
  assert.strictEqual(t.active(), null);
  t.add(w(1)); t.add(w(2)); t.setActive(1);
  assert.strictEqual(t.remove(2), 1);
});

test('changed is ignored for the active tab and cleared when opened', () => {
  const t = loadModule().create(null);
  t.add(w(1)); t.add(w(2)); t.setActive(1);
  t.mark({ type: 'win_mark', id: 2, state: 'changed' });
  t.mark({ type: 'win_mark', id: 1, state: 'changed' });
  assert.strictEqual(t.list()[0].changed, false);
  assert.strictEqual(t.list()[1].changed, true);
  t.setActive(1);
  assert.strictEqual(t.list()[0].changed, false);
  t.setActive(2);
  assert.strictEqual(t.list()[1].changed, false);
  t.setActive(null);
  assert.strictEqual(t.active(), null);
});

test('gone and back', () => {
  const t = loadModule().create(null);
  t.add(w(1));
  t.mark({ type: 'win_mark', id: 1, state: 'gone' });
  assert.strictEqual(t.list()[0].gone, true);
  t.mark({ type: 'win_mark', id: 1, state: 'back' });
  assert.strictEqual(t.list()[0].gone, false);
  t.mark({ type: 'win_mark', id: 99, state: 'gone' });
});

test('title updates', () => {
  const t = loadModule().create(null);
  t.add(w(1));
  t.mark({ type: 'win_mark', id: 1, state: 'title', app: 'Safari', title: 'Home' });
  assert.strictEqual(t.list()[0].app, 'Safari');
  assert.strictEqual(t.list()[0].title, 'Home');
});

test('sync greys missing ids and renames present ones', () => {
  const t = loadModule().create(null);
  t.add(w(1)); t.add(w(2));
  t.mark({ type: 'win_mark', id: 2, state: 'gone' });
  t.sync([{ id: 2, app: 'Notes', title: 'Todo' }]);
  const l = t.list();
  assert.strictEqual(l[0].gone, true);
  assert.strictEqual(l[1].gone, false);
  assert.strictEqual(l[1].app, 'Notes');
  assert.strictEqual(l[1].title, 'Todo');
});

test('labels', () => {
  const t = loadModule().create(null);
  t.add(w(1, 'Terminale', '~/x'));
  assert.strictEqual(t.label(t.list()[0]), 'Terminale, ~/x');
  assert.strictEqual(t.label({ app: 'Terminale', title: '~/x', changed: true, gone: false }), 'Terminale, ~/x, cambiata');
  assert.strictEqual(t.label({ app: 'Terminale', title: '~/x', changed: false, gone: true }), 'Terminale, ~/x, non disponibile');
});

test('saved and restored', () => {
  const mod = loadModule();
  const s = fakeStorage();
  const t = mod.create(s);
  t.add(w(1)); t.add(w(2)); t.setActive(1);
  t.mark({ type: 'win_mark', id: 2, state: 'changed' });
  const saved = JSON.parse(s.data['tb.wintabs']);
  assert.strictEqual(saved.active, 1);
  same(Object.keys(saved.tabs[0]).sort(), ['app', 'id', 'title']);
  const t2 = mod.create(s);
  same(t2.ids(), [1, 2]);
  assert.strictEqual(t2.active(), 1);
  assert.ok(t2.list().every((x) => x.changed === false && x.gone === false));
});

test('restore ignores bad storage', () => {
  const mod = loadModule();
  ['{', '5', '{"tabs":[{"id":"x"}]}', 'null', '{"tabs":"no"}'].forEach((v) => {
    const t = mod.create(fakeStorage(v));
    same(t.list(), [], v);
    assert.strictEqual(t.active(), null);
  });
  const seven = [];
  for (let i = 1; i <= 7; i++) seven.push({ id: i, app: 'A', title: 'T' });
  const t7 = mod.create(fakeStorage(JSON.stringify({ tabs: seven, active: 7 })));
  assert.strictEqual(t7.list().length, 6);
  assert.strictEqual(t7.active(), null);
  const t = mod.create(throwing);
  same(t.list(), []);
  assert.strictEqual(t.add(w(1)), 'added');
  t.remove(1);
});

test('integer window ids survive a restore', () => {
  const mod = loadModule();
  const s = fakeStorage();
  const t = mod.create(s);
  t.add(w(5)); t.add(w(9)); t.setActive(9);
  const t2 = mod.create(s);
  same(t2.ids(), [5, 9]);
  assert.strictEqual(t2.active(), 9);
  const bad = [{ id: 0, app: 'A', title: 'T' }, { id: -3, app: 'A', title: 'T' }, { id: 1.5, app: 'A', title: 'T' },
    { id: 7, app: 'A', title: 'T' }, { id: 7, app: 'B', title: 'U' }, { id: 1e400, app: 'A', title: 'T' }];
  const t3 = mod.create(fakeStorage(JSON.stringify({ tabs: bad, active: 7 }).replace('"id":null', '"id":1e400')));
  same(t3.ids(), [7]);
  assert.strictEqual(t3.list()[0].app, 'A');
  assert.strictEqual(t3.active(), 7);
});

test('no tab in view: the active one is kept but can change', () => {
  const s = fakeStorage();
  const t = loadModule().create(s);
  t.add(w(5)); t.add(w(6));
  t.view(null);
  assert.strictEqual(t.active(), 6);
  assert.strictEqual(JSON.parse(s.data['tb.wintabs']).active, 6);
  t.mark({ type: 'win_mark', id: 6, state: 'changed' });
  assert.strictEqual(t.list()[1].changed, true);
  t.setActive(6); // opening it is viewing it again
  assert.strictEqual(t.list()[1].changed, false);
  t.mark({ type: 'win_mark', id: 6, state: 'changed' });
  assert.strictEqual(t.list()[1].changed, false);
});

test('restore drops string ids: the server takes integers only', () => {
  const mod = loadModule();
  const stored = { tabs: [{ id: '5', app: 'A', title: 'T' }, { id: 'w', app: 'A', title: 'T' },
    { id: 9, app: 'B', title: 'U' }], active: '5' };
  const t = mod.create(fakeStorage(JSON.stringify(stored)));
  same(t.ids(), [9]);
  assert.strictEqual(t.active(), null);
});
