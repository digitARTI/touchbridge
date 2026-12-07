// All the widgets, mounted on a fake page.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const STATIC = path.join(__dirname, '..', 'touchbridge', 'app', 'static');
const FILES = ['widgets.js', 'widgets-kit.js', 'widgets-looks.js', 'widgets-computer.js', 'widgets-tempo.js', 'widgets-mondo.js', 'widgets-svago.js'];

function element(tag) {
  let text = '';
  const classes = () => el.className.split(' ').filter(Boolean);
  const el = {
    nodeName: tag.toUpperCase(), children: [], attrs: {}, className: '', value: '', parentNode: null,
    style: { setProperty(k, v) { this[k] = v; } },
    get firstChild() { return el.children[0] || null; },
    get textContent() { return text + el.children.map((c) => c.textContent).join(''); },
    set textContent(v) { text = String(v); el.children = []; },
    appendChild(c) {
      if (c.parentNode) c.parentNode.removeChild(c);
      el.children.push(c);
      c.parentNode = el;
      return c;
    },
    insertBefore(c, before) { el.children.splice(before ? el.children.indexOf(before) : el.children.length, 0, c); c.parentNode = el; return c; },
    removeChild(c) { el.children.splice(el.children.indexOf(c), 1); c.parentNode = null; },
    setAttribute(k, v) { el.attrs[k] = String(v); },
    getAttribute: (k) => el.attrs[k],
    classList: {
      contains: (c) => classes().includes(c),
      add(c) { if (!classes().includes(c)) el.className = classes().concat(c).join(' '); },
      remove(c) { el.className = classes().filter((x) => x !== c).join(' '); },
      toggle(c, on) { if (on === undefined ? !classes().includes(c) : on) this.add(c); else this.remove(c); },
    },
    all() { return el.children.reduce((list, c) => list.concat(c, c.all()), []); },
  };
  return el;
}

function load(store = {}, lazy = false) {
  const ids = {};
  const sent = [];
  const intervals = new Map();
  const timeouts = [];
  let next = 1;
  let connected = true;
  const listeners = {};
  const document = {
    addEventListener: (type, fn) => { listeners[type] = fn; },
    querySelector: (s) => (ids[s] = ids[s] || element('div')),
    createElement: element,
    createElementNS: (ns, tag) => element(tag),
  };
  const refuse = () => { throw new Error('private browsing'); };
  const localStorage = store === null ? { getItem: refuse, setItem: refuse, removeItem: refuse } : {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; },
    key: (n) => Object.keys(store)[n],
    get length() { return Object.keys(store).length; },
  };
  const context = {
    document, Math, Date, JSON, Uint32Array,
    window: { localStorage, crypto: require('node:crypto').webcrypto },
    setTimeout: (fn) => timeouts.push(fn),
    setInterval: (fn) => { intervals.set(next, fn); return next++; },
    clearInterval: (id) => intervals.delete(id),
  };
  vm.createContext(context);
  for (const file of FILES) vm.runInContext(fs.readFileSync(path.join(STATIC, file), 'utf8'), context);
  const TB = context.window.TB;
  TB.start((message) => { if (!connected) return false; sent.push(message); return true; });
  if (!lazy) TB.catalogue();
  const root = (s) => document.querySelector(s);
  const titled = (c) => c.all().find((e) => e.nodeName === 'H3').textContent;
  const card = (title) => root('#dash-cards').children.find((c) => titled(c) === title);
  return {
    TB, sent, intervals, store, root, card, context,
    touchend: () => listeners.touchend && listeners.touchend(),
    button: (title, label) => card(title).all().find((e) => e.nodeName === 'BUTTON' && e.textContent === label),
    said: () => { timeouts.splice(0).forEach((fn) => fn()); return root('#widget-say').textContent; },
    offline: () => { connected = false; },
    online: () => { connected = true; },
    add: (...wanted) => wanted.forEach((id) => TB.toggle(id)),
  };
}

test('there are fifty widgets, ten to a group, with different names', () => {
  const { TB } = load();
  assert.strictEqual(TB.list.length, 50);
  assert.strictEqual(new Set(TB.list.map((w) => w.id)).size, 50);
  assert.strictEqual(new Set(TB.list.map((w) => w.title)).size, 50);
  assert.deepStrictEqual([...TB.GROUPS].map((g) => TB.list.filter((w) => w.group === g[0]).length), [10, 10, 10, 10, 10]);
});

test('every widget builds, can be refreshed and can be removed', () => {
  const page = load();
  page.add(...page.TB.list.map((w) => w.id));
  page.TB.show(true);
  const broken = page.root('#dash-cards').children
    .filter((c) => c.textContent.includes('non funziona'))
    .map((c) => c.all().find((e) => e.nodeName === 'H3').textContent);
  assert.deepStrictEqual(broken, []);
  page.intervals.forEach((fn) => fn());
  page.add(...page.TB.list.map((w) => w.id));
  assert.strictEqual(page.root('#dash-cards').children.length, 0);
  assert.strictEqual(page.intervals.size, 0);
});

test('every field of every widget has a label for VoiceOver', () => {
  const page = load();
  page.add(...page.TB.list.map((w) => w.id));
  const walk = (el, labelled) => el.children.forEach((c) => {
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(c.nodeName)) assert.ok(labelled, c.nodeName);
    walk(c, labelled || c.nodeName === 'LABEL');
  });
  walk(page.root('#dash-cards'), false);
});

test('the choice is remembered and shown in the catalogue', () => {
  const first = load();
  first.add('clock', 'notes');
  assert.match(first.said(), /aggiunto/);
  const again = load(first.store);
  assert.deepStrictEqual(again.root('#dash-cards').children.map((c) => c.all().find((e) => e.nodeName === 'H3').textContent), ['Orologio', 'Note veloci']);
  assert.strictEqual(again.TB.byId.clock.button.getAttribute('aria-pressed'), 'true');
  assert.strictEqual(again.TB.byId.timer.button.getAttribute('aria-pressed'), 'false');
});

test('the computer is only asked while the Dashboard is on screen', () => {
  const page = load();
  page.add('cpu');
  page.intervals.forEach((fn) => fn());
  assert.deepStrictEqual(page.sent, []);
  page.TB.show(true);
  assert.deepStrictEqual(page.sent.map((m) => m.name), ['cpu']);
  page.TB.reply({ req: page.sent[0].req, data: { percent: 12 } });
  assert.match(page.card('Processore').textContent, /12%/);
});

test('a text from the computer stays text', () => {
  const page = load();
  page.add('processes');
  page.TB.show(true);
  page.TB.reply({ req: page.sent[0].req, data: { processes: [{ name: '<img src=x>', cpu: 1, memory: 1000 }] } });
  assert.strictEqual(page.card('Programmi più pesanti').all().filter((e) => e.nodeName === 'IMG').length, 0);
});

test('shutting down needs two touches on the same button', () => {
  const page = load();
  page.add('power');
  page.card('Sospendi e spegni').all().find((e) => e.nodeName === 'SELECT').value = '0';
  const off = page.button('Sospendi e spegni', 'Spegni');
  off.onclick();
  assert.deepStrictEqual(page.sent, []);
  assert.match(page.said(), /confermare/);
  page.sent.length = 0;
  off.onclick();
  const order = page.sent.find((m) => m.type === 'widget');
  assert.strictEqual(order.name, 'power');
  assert.deepStrictEqual({ ...order.args }, { what: 'shutdown', minutes: 0, confirm: true });
});

test('an action says how it went, also when offline', () => {
  const page = load();
  page.add('shortcuts');
  page.button('Copia e incolla', 'Copia').onclick();
  page.TB.reply({ req: page.sent[0].req, error: 'Serve il permesso' });
  assert.strictEqual(page.said(), 'Serve il permesso');
  page.offline();
  page.button('Copia e incolla', 'Copia').onclick();
  assert.strictEqual(page.said(), 'Computer non collegato');
});

test('calculator', () => {
  const { TB } = load();
  assert.strictEqual(TB.calculate('12,5 x (3 + 1)'), 50);
  assert.strictEqual(TB.calculate('10 : 4 - -1'), 3.5);
  assert.strictEqual(TB.calculate('0,1+0,2'), 0.3);
  for (const bad of ['', '1/0', '2+', 'alert(1)', '(1', '2 3)']) assert.strictEqual(TB.calculate(bad), null, bad);
});

test('world clocks agree with the real time zones, summer and winter', () => {
  const { TB } = load();
  const zones = { Londra: 'Europe/London', Roma: 'Europe/Rome', 'New York': 'America/New_York',
    'Los Angeles': 'America/Los_Angeles', 'San Paolo': 'America/Sao_Paulo', Dubai: 'Asia/Dubai',
    Mumbai: 'Asia/Kolkata', Pechino: 'Asia/Shanghai', Tokyo: 'Asia/Tokyo', Sydney: 'Australia/Sydney' };
  const real = (zone, t) => {
    const p = {};
    new Intl.DateTimeFormat('en-US', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: 'numeric',
      day: 'numeric', hour: 'numeric', minute: 'numeric' }).formatToParts(t).forEach((x) => { p[x.type] = +x.value; });
    return (Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) - t) / 3600000;
  };
  // every hour of the days around each change of 2027
  const days = ['2027-01-15', '2027-03-14', '2027-03-28', '2027-04-04', '2027-07-15', '2027-10-03', '2027-10-31', '2027-11-07'];
  for (const day of days) {
    for (let h = -24; h <= 48; h++) {
      const t = Date.parse(`${day}T00:00:00Z`) + h * 3600000;
      for (const [name, base, rule] of TB.CITIES) {
        assert.strictEqual(TB.offset(base, rule, t), real(zones[name], t), `${name} ${new Date(t).toISOString()}`);
      }
    }
  }
});

test('Easter and the days that move with it', () => {
  const { TB } = load();
  assert.deepStrictEqual([...TB.easter(2026)], [4, 5]);
  assert.deepStrictEqual([...TB.easter(2027)], [3, 28]);
  assert.deepStrictEqual([...TB.holidays(new Date(2027, 2, 29))], ['Lunedì dell’Angelo (festivo)']);
  assert.deepStrictEqual([...TB.holidays(new Date(2027, 11, 25))], ['Natale (festivo)']);
});

test('converter and days to a date', () => {
  const { TB } = load();
  assert.strictEqual(TB.convert('Lunghezza', 2, 'chilometri', 'metri'), 2000);
  assert.strictEqual(TB.convert('Temperatura', 100, 'Celsius', 'Fahrenheit'), 212);
  assert.strictEqual(TB.daysUntil('2027-01-01', new Date(2026, 11, 7, 23, 59)), 25);
  assert.strictEqual(TB.daysUntil('', new Date()), null);
});

test('a timer left running ends after a reload', () => {
  const page = load({ 'tbw.chosen': '["timer"]', 'tbw.timer.end': String(Date.now() - 1000) });
  page.intervals.forEach((fn) => fn());
  assert.strictEqual(page.said(), 'Tempo scaduto');
});

test('a refresh that changes nothing leaves the lines VoiceOver is reading', () => {
  const page = load();
  page.add('processes', 'reminder', 'outputs');
  page.TB.show(true);
  const answers = { processes: { processes: [{ name: 'a', cpu: 1, memory: 1000 }] },
    reminder_list: { reminders: [{ id: 'x', text: 'pasta', seconds: 600 }] },
    outputs: { outputs: [{ id: 1, name: 'Casse', current: true }] } };
  const reply = () => page.sent.splice(0).forEach((m) => page.TB.reply({ req: m.req, data: answers[m.name] }));
  const nodes = () => page.root('#dash-cards').all().filter((e) => ['BUTTON', 'LI', 'SPAN', 'DIV'].includes(e.nodeName));
  reply();
  const before = nodes();
  page.TB.show(true);
  answers.reminder_list.reminders[0].seconds = 300;
  reply();
  assert.ok(nodes().every((node, n) => node === before[n]));
  assert.match(page.card('Promemoria sul computer').textContent, /tra 5 min/);
});

test('ticking a to-do keeps its button in place', () => {
  const page = load({ 'tbw.chosen': '["todo"]', 'tbw.todo.items': '[{"text":"a","done":false},{"text":"b","done":false}]' });
  const done = page.button('Cose da fare', 'Fatta');
  done.onclick();
  assert.strictEqual(page.button('Cose da fare', 'Fatta'), done);
  assert.strictEqual(done.getAttribute('aria-pressed'), 'true');
  const second = page.card('Cose da fare').all().filter((e) => e.textContent === 'Fatta' && e.nodeName === 'BUTTON')[1];
  page.button('Cose da fare', 'Elimina').onclick();
  assert.strictEqual(page.button('Cose da fare', 'Fatta'), second);
});

test('a city that cannot be found is said aloud', () => {
  const page = load();
  page.add('weather');
  page.card('Meteo di adesso').all().find((e) => e.nodeName === 'INPUT').value = 'Rma';
  page.button('Meteo di adesso', 'Cerca').onclick();
  page.TB.reply({ req: page.sent[0].req, error: 'Città non trovata' });
  assert.strictEqual(page.said(), 'Città non trovata');
});

test('a removed timer does not ring when it comes back', () => {
  const page = load({ 'tbw.chosen': '["timer","breaks"]', 'tbw.timer.end': String(Date.now() + 60000), 'tbw.breaks.due': '99', 'tbw.breaks.every': '20' });
  page.add('timer', 'breaks');
  assert.strictEqual(page.store['tbw.timer.end'], '0');
  assert.strictEqual(page.store['tbw.breaks.due'], '0');
});

test('a failed shutdown is announced once', () => {
  const page = load();
  page.add('power');
  for (let i = 0; i < 2; i++) {
    page.TB.show(true);
    page.TB.reply({ req: page.sent.pop().req, data: { what: 'shutdown', seconds: null, failed: 'shutdown' } });
    if (i === 0) assert.match(page.said(), /Non sono riuscito/);
    page.root('#widget-say').textContent = '';
  }
  assert.strictEqual(page.said(), '');
});

test('the first touch unlocks the sound for alarms already running', () => {
  const page = load();
  let started = 0;
  page.context.window.AudioContext = function () {
    return { createBuffer: () => ({}), createBufferSource: () => ({ connect() {}, start() { started++; } }) };
  };
  page.touchend();
  page.touchend();
  assert.strictEqual(started, 1);
});

test('the brightness card shows the level, or says it cannot be read', () => {
  const page = load();
  page.add('brightness');
  page.TB.show(true);
  page.TB.reply({ req: page.sent.pop().req, data: { level: 42 } });
  assert.match(page.card('Luminosità').textContent, /42%/);
  page.TB.show(true);
  page.TB.reply({ req: page.sent.pop().req, data: { level: null } });
  assert.match(page.card('Luminosità').textContent, /non si può leggere/);
});

test('a server from before the widgets is named as the problem', () => {
  const page = load();
  page.add('cpu');
  page.TB.config(false);
  page.TB.show(true);
  assert.deepStrictEqual(page.sent, []);
  assert.match(page.card('Processore').textContent, /Riavvia Touchbridge/);
});

test('every widget has a look of its own, and a preview that asks nothing', () => {
  const page = load();
  const { TB } = page;
  assert.deepStrictEqual([...TB.list].filter((w) => !TB.looks[w.id]).map((w) => w.id), []);
  const drawings = [...TB.list].map((w) => {
    const box = w.button.all().find((e) => e.className.startsWith('pv '));
    assert.ok(box.all().length > 0, w.id + ' has an empty preview');
    assert.strictEqual(box.getAttribute('aria-hidden'), 'true');
    return box.all().map((e) => e.nodeName + e.className + (e.attrs.d || '')).join() + box.textContent + box.style['--sf'] + box.style['--ac'];
  });
  assert.strictEqual(new Set(drawings).size, 50);
  assert.deepStrictEqual(page.sent, []);
});

test('the catalogue button says its name and whether it is on', () => {
  const page = load();
  const button = page.TB.byId.cpu.button;
  assert.strictEqual(button.getAttribute('aria-label'), 'Processore');
  page.add('cpu');
  assert.match(button.textContent, /Aggiunto/);
  assert.strictEqual(button.getAttribute('aria-pressed'), 'true');
});

test('drawings are hidden from VoiceOver and the facts stay written', () => {
  const page = load();
  page.add('battery');
  page.TB.show(true);
  const card = page.card('Batteria');
  assert.ok(card.classList.contains('is-wait'));
  page.TB.reply({ req: page.sent[0].req, data: { percent: 50, charging: false, minutes: 60 } });
  assert.ok(!card.classList.contains('is-wait'));
  const hero = card.all().find((e) => e.className === 'hero');
  assert.strictEqual(hero.getAttribute('aria-hidden'), 'true');
  const facts = card.all().find((e) => e.className === 'card-body').textContent;
  assert.match(facts, /50%.*Restano 1 ore/);
});

test('the clocks are not redrawn while the Dashboard is out of sight', () => {
  const page = load();
  page.add('clock', 'world_clock');
  const redrawn = [];
  for (const card of page.root('#dash-cards').children) {
    card.all().filter((e) => e.nodeName === 'LINE').forEach((e) => { e.setAttribute = () => redrawn.push(1); });
  }
  page.intervals.forEach((fn) => fn());
  assert.strictEqual(redrawn.length, 0);
  page.TB.show(true);
  assert.ok(redrawn.length > 0);
});

test('the catalogue is drawn only when it is first opened, and once', () => {
  const page = load({ 'tbw.chosen': '["cpu"]' }, true);
  assert.strictEqual(page.root('#catalogue').children.length, 0);
  page.add('clock');
  page.TB.catalogue();
  const size = page.root('#catalogue').children.length;
  assert.ok(size > 0);
  assert.strictEqual(page.TB.byId.clock.button.getAttribute('aria-pressed'), 'true');
  page.TB.catalogue();
  assert.strictEqual(page.root('#catalogue').children.length, size);
});

test('graphics wait for the Dashboard to be looked at, words do not', () => {
  const page = load();
  page.add('counter');
  const drawing = () => page.card('Contatore').all().find((e) => e.className === 'hero').textContent;
  page.button('Contatore', '+1').onclick();
  assert.strictEqual(drawing(), '0');
  assert.match(page.card('Contatore').textContent, /1/);
  page.TB.show(true);
  assert.strictEqual(drawing(), '1');
});

// ---- the copy kept on the computer ----

const saved = (page) => {
  page.said(); // lets the waiting changes leave
  return Object.assign({}, ...page.sent.splice(0).filter((m) => m.type === 'dashboard_set').map((m) => m.values));
};
const titles = (page) => page.root('#dash-cards').children.map((c) => c.all().find((e) => e.nodeName === 'H3').textContent);
const plain = (value) => JSON.parse(JSON.stringify(value));

test('the first connection to a computer asks for its Dashboard', () => {
  const page = load();
  page.TB.sync();
  assert.deepStrictEqual(plain(page.sent), [{ type: 'dashboard_get' }]);
});

test('a computer that has nothing yet receives what the device has', () => {
  const page = load({ 'tbw.chosen': '["cpu"]', 'tbw.city': 'Roma', 'tbw.notes.text': '"latte"', deviceKey: 'segreta' });
  page.TB.restore({});
  assert.deepStrictEqual(plain(saved(page)), { 'tbw.chosen': ['cpu'], 'tbw.city': 'Roma', 'tbw.notes.text': 'latte' });
});

test('a device that forgot everything gets the Dashboard back', () => {
  const page = load();
  page.TB.restore({ 'tbw.chosen': ['clock', 'counter'], 'tbw.counter.count': 7 });
  assert.deepStrictEqual(titles(page), ['Orologio', 'Contatore']);
  assert.match(page.card('Contatore').textContent, /7/);
  assert.strictEqual(page.store['tbw.counter.count'], '7');
  assert.strictEqual(page.TB.byId.clock.button.getAttribute('aria-pressed'), 'true');
  assert.deepStrictEqual(plain(saved(page)), {});
});

test('changes are sent to the computer, gathered together', () => {
  const page = load();
  page.TB.restore({ 'tbw.chosen': ['counter'] });
  page.button('Contatore', '+1').onclick();
  page.button('Contatore', '+1').onclick();
  assert.deepStrictEqual(plain(saved(page)), { 'tbw.counter.count': 2 });
});

test('changes made while disconnected are not lost on return', () => {
  const page = load();
  page.TB.restore({ 'tbw.chosen': ['counter'] });
  page.offline();
  page.button('Contatore', '+1').onclick();
  page.said();
  page.online();
  page.TB.sync();
  assert.deepStrictEqual(plain(page.sent.map((m) => m.type)), ['dashboard_set', 'dashboard_get']);
  assert.strictEqual(page.sent[0].values['tbw.counter.count'], 1);
});

test('an identical Dashboard leaves the cards, and their stopwatches, alone', () => {
  const page = load({ 'tbw.chosen': '["stopwatch","counter"]' });
  const before = page.root('#dash-cards').children.slice();
  page.TB.restore({ 'tbw.chosen': ['stopwatch', 'counter'] });
  assert.ok(page.root('#dash-cards').children.every((card, n) => card === before[n]));
  page.TB.restore({ 'tbw.chosen': ['stopwatch', 'counter'], 'tbw.counter.count': 3 });
  assert.strictEqual(page.root('#dash-cards').children[0], before[0]);
  assert.notStrictEqual(page.root('#dash-cards').children[1], before[1]);
});

test('rebuilding a card from the computer does not cancel its running timer', () => {
  const end = Date.now() + 60000;
  const page = load({ 'tbw.chosen': '["timer"]' });
  page.TB.restore({ 'tbw.chosen': ['timer'], 'tbw.timer.end': end });
  assert.strictEqual(page.store['tbw.timer.end'], String(end));
});

test('it works also where the browser cannot remember anything', () => {
  const page = load(null);
  page.TB.restore({ 'tbw.chosen': ['counter'], 'tbw.counter.count': 4 });
  assert.match(page.card('Contatore').textContent, /4/);
});

test('opening the page does not overwrite the score kept on the computer', () => {
  const page = load({ 'tbw.chosen': '["score"]' });
  page.TB.sync();
  page.said();
  assert.deepStrictEqual(plain(page.sent), [{ type: 'dashboard_get' }]);
});

test('settings the computer lacks are added to its copy', () => {
  const page = load({ 'tbw.chosen': '["notes"]', 'tbw.notes.text': '"latte"' });
  page.TB.restore({ 'tbw.counter.count': 3 });
  assert.deepStrictEqual(plain(saved(page)), { 'tbw.chosen': ['notes'], 'tbw.notes.text': 'latte' });
});

test('a change not yet sent survives a reload and wins over the old copy', () => {
  const first = load({ 'tbw.chosen': '["counter"]' });
  first.offline();
  first.button('Contatore', '+1').onclick();
  first.said();
  const again = load(first.store);
  again.TB.sync();
  assert.deepStrictEqual(plain(again.sent.map((m) => m.type)), ['dashboard_set', 'dashboard_get']);
  assert.strictEqual(again.sent[0].values['tbw.counter.count'], 1);
});

test('nothing is thrown away while the device is not paired', () => {
  const page = load({ 'tbw.chosen': '["counter"]' });
  page.TB.sync();
  page.TB.drop();
  page.sent.length = 0;
  page.button('Contatore', '+1').onclick();
  page.said();
  assert.deepStrictEqual(page.sent, []);
  page.TB.sync();
  assert.strictEqual(page.sent[0].values['tbw.counter.count'], 1);
});

test('a change made on another device shows up here', () => {
  const page = load({ 'tbw.chosen': '["counter"]' });
  page.TB.restore({ 'tbw.chosen': ['counter'] });
  page.sent.length = 0;
  page.TB.update({ 'tbw.chosen': ['counter', 'clock'], 'tbw.counter.count': 5 });
  assert.deepStrictEqual(titles(page), ['Contatore', 'Orologio']);
  assert.match(page.card('Contatore').textContent, /5/);
  assert.deepStrictEqual(plain(saved(page)), {});
});

test('long texts are stopped before the computer would refuse them', () => {
  const page = load();
  page.add('notes');
  const area = page.card('Note veloci').all().find((e) => e.nodeName === 'TEXTAREA');
  assert.strictEqual(area.getAttribute('maxlength'), '40000');
});
