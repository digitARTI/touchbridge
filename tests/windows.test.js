// The Finestre page: grid, messages, gestures and the frames of a window.
const test = require('node:test');
const assert = require('node:assert');
const { load, packFrame, memoryStorage } = require('./winpage');

const listed = (extra) => ({ type: 'win_list', enabled: true, permitted: true, supported: true, windows: [], ...extra });
const inputs = (sent) => sent.filter((m) => m.type === 'win_input');
const views = (sent) => sent.filter((m) => m.type === 'win_view');
const near = (a, b) => Math.abs(a - b) < 1e-9;
const lists = (sent) => sent.filter((m) => m.type === 'win_list');
const W = (id, app, title) => ({ id, app, title: title === undefined ? 'w' + id : title });
const fbtn = (page, label) => page.find('win-fbtn').find((b) => b.getAttribute('aria-label') === label);

test('entering the page asks for the list', () => {
  const page = load();
  page.win.show(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
});

test('shows the grid and opens a window', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [{ id: 5, app: 'Safari', title: 'X' }] }));
  page.take();
  const items = page.cards();
  assert.strictEqual(items.length, 1);
  assert.strictEqual(items[0].nodeName, 'BUTTON');
  assert.strictEqual(items[0].getAttribute('aria-label'), 'Safari, X');
  items[0].onclick();
  const sent = page.take();
  assert.deepStrictEqual(sent[0], { type: 'win_open', id: 5, maxw: 768 });
  // A fresh view right after opening: frames of the window left behind can be told apart.
  assert.deepStrictEqual(sent[1], { type: 'win_view', x: 0, y: 0, w: 1, h: 1, s: sent[1].s });
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), false);
  assert.strictEqual(page.one('win-grid').classList.contains('hidden'), true);
});

test('the width asked for counts the pixel ratio and stops at 2048', () => {
  const page = load({ width: 1024, dpr: 2 });
  page.win.show(true);
  page.win.message(listed({ windows: [{ id: 5, app: 'Safari', title: 'X' }] }));
  page.take();
  page.cards()[0].onclick();
  assert.strictEqual(page.take()[0].maxw, 2048);
});

test('switch off shows the message', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ enabled: false }));
  assert.strictEqual(page.note(), 'Accendi Finestre nel pannello admin del computer');
  assert.strictEqual(page.cards().length, 0);
});

test('unsupported shows the message', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ enabled: false, supported: false }));
  assert.strictEqual(page.note(), 'Funziona solo sul Mac e su Windows');
});

test('missing permission shows the message', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ permitted: false }));
  assert.strictEqual(page.note(), 'Consenti Registrazione schermo al Terminale in Impostazioni di Sistema → Privacy e sicurezza');
});

test('Aggiorna asks for the list again', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ enabled: false }));
  page.take();
  page.one('win-refresh').onclick();
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  page.take();
  page.one('win-refresh').onclick();
  const sent = page.take();
  assert.strictEqual(sent.length, 1);
  assert.strictEqual(sent[0].type, 'win_list');
  assert.ok(sent[0].thumbs >= 120 && sent[0].thumbs <= 480, sent[0].thumbs);
});

test('window closed returns to the grid', () => {
  const page = load();
  page.open();
  page.win.message({ type: 'win_closed', text: 'La finestra non è più disponibile' });
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), true);
  assert.strictEqual(page.one('win-grid').classList.contains('hidden'), false);
  assert.strictEqual(page.note(), 'La finestra non è più disponibile');
  // win_close too: the server lets go of the window even if its own notice was lost
  const sent = page.take();
  assert.deepStrictEqual(sent.map((m) => m.type), ['win_close', 'win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[1], { type: 'win_tabs', ids: [5], active: null });
  page.win.message(listed({ windows: [{ id: 6, app: 'Note', title: '' }] }));
  assert.strictEqual(page.note(), 'La finestra non è più disponibile');
  assert.strictEqual(page.cards()[0].getAttribute('aria-label'), 'Note');
});

test('an error is shown on the window', () => {
  const page = load();
  page.open();
  page.win.message({ type: 'win_error', text: 'La finestra non viene in primo piano' });
  assert.strictEqual(page.one('win-toast').textContent, 'La finestra non viene in primo piano');
  assert.strictEqual(page.one('win-toast').classList.contains('hidden'), false);
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), false);
});

test('tap sends normalized point', () => {
  const page = load();
  page.open();
  page.tap(384, 273);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'tap', x: 0.5, y: 0.5, clicks: 1 }]);
});

test('second tap within 350ms is a double click', () => {
  const page = load();
  page.open();
  page.tap(384, 273);
  page.wait(100);
  page.tap(385, 273);
  assert.deepStrictEqual(inputs(page.take()).map((m) => m.clicks), [1, 2]);
  page.wait(400);
  page.tap(384, 273);
  assert.deepStrictEqual(inputs(page.take()).map((m) => m.clicks), [1]);
});

test('hold 600ms is right click', () => {
  const page = load();
  page.open();
  page.down([384, 273]);
  page.wait(600);
  page.up([384, 273]);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'rclick', x: 0.5, y: 0.5 }]);
});

test('drag sends down, drag, up', () => {
  const page = load();
  page.open();
  page.down([384, 273]);
  page.move([400, 273]);
  page.move([576, 273]);
  page.up([576, 273]);
  const sent = inputs(page.take());
  assert.deepStrictEqual(sent.map((m) => m.kind), ['down', 'drag', 'drag', 'up']);
  assert.deepStrictEqual(sent[0], { type: 'win_input', kind: 'down', x: 0.5, y: 0.5 });
  assert.deepStrictEqual(sent[3], { type: 'win_input', kind: 'up', x: 0.75, y: 0.5 });
  page.wait(1000);
  assert.deepStrictEqual(page.take(), []); // no right click after a drag
});

test('a touch outside the window does nothing', () => {
  const page = load();
  page.open();
  page.tap(384, 800);
  assert.deepStrictEqual(page.take(), []);
});

test('pinch zooms and sends a view', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([250, 200], [450, 200]);
  assert.match(page.one('win-img').style.webkitTransform, /scale\(2\)/);
  page.wait(120);
  const sent = views(page.take());
  assert.strictEqual(sent.length, 1);
  assert.ok(near(sent[0].w, 0.5));
  assert.strictEqual(sent[0].w, sent[0].h);
  assert.ok(sent[0].x >= 0 && sent[0].x <= 1 - sent[0].w);
  assert.ok(sent[0].y >= 0 && sent[0].y <= 1 - sent[0].h);
  page.up([250, 200], [[450, 200]]);
  page.up([450, 200]);
  assert.strictEqual(views(page.take()).length, 1); // straight away at the end of the gesture
});

test('zoom stops at 6x', () => {
  const page = load();
  page.open();
  page.down([380, 200], [390, 200]);
  page.move([100, 200], [700, 200]);
  page.up([100, 200], [[700, 200]]);
  page.up([700, 200]);
  const sent = views(page.take());
  assert.strictEqual(sent[sent.length - 1].w, 1 / 6);
  assert.strictEqual(sent[sent.length - 1].h, 1 / 6);
});

test('the zoom button goes back to 1x', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([250, 200], [450, 200]);
  page.up([250, 200], [[450, 200]]);
  page.up([450, 200]);
  page.take();
  fbtn(page, 'Zoom normale').onclick();
  const sent = views(page.take());
  assert.deepStrictEqual(sent.map(({ x, y, w, h }) => [x, y, w, h]), [[0, 0, 1, 1]]);
});

test('two-finger move at 1x scrolls the Mac', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([300, 246.6], [400, 246.6]);
  const sent = inputs(page.take());
  assert.strictEqual(sent.length, 1);
  assert.strictEqual(sent[0].kind, 'scroll');
  assert.ok(Math.abs(sent[0].ny - 0.1) < 1e-6, sent[0].ny);
  assert.ok(Math.abs(sent[0].nx) < 1e-9);
  assert.ok(sent[0].x >= 0 && sent[0].x <= 1 && sent[0].y >= 0 && sent[0].y <= 1);
});

test('two fingers scrolling with a little spread do not zoom', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  for (let i = 1; i <= 4; i++) {
    const spread = 1.25 * i; // the distance grows to 105 px: 5%
    page.move([300 - spread / 2, 200 + 15 * i], [400 + spread / 2, 200 + 15 * i]);
  }
  page.up([297.5, 260], [[402.5, 260]]);
  page.up([402.5, 260]);
  const sent = page.take();
  const sc = inputs(sent);
  assert.ok(sc.length >= 1);
  assert.ok(sc.every((m) => m.kind === 'scroll'), JSON.stringify(sc));
  const total = sc.reduce((a, m) => a + m.ny, 0);
  assert.ok(Math.abs(total - 60 / 466) < 1e-6, total); // the whole 60 px, the first 12 too
  assert.ok(views(sent).every((v) => v.w === 1 && v.h === 1));
  assert.match(page.one('win-img').style.webkitTransform, /scale\(1\)/);
});

test('a pinch that spreads first zooms and does not scroll', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([290, 200], [410, 200]); // 20% wider, the centre still
  assert.doesNotMatch(page.one('win-img').style.webkitTransform, /scale\(1\)/);
  page.move([290, 240], [410, 240]); // then the centre moves 40 px
  page.up([290, 240], [[410, 240]]);
  page.up([410, 240]);
  const sent = page.take();
  assert.deepStrictEqual(inputs(sent), []);
  const last = views(sent)[views(sent).length - 1];
  assert.ok(near(last.w, 1 / 1.2), last.w);
});

test('a wobble under both thresholds changes nothing', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([302, 208], [398, 208]); // 4% closer, the centre 8 px down
  page.move([297.5, 204], [402.5, 204]); // 5% wider
  page.up([297.5, 204], [[402.5, 204]]);
  page.up([402.5, 204]);
  page.wait(500);
  assert.deepStrictEqual(page.take(), []);
  assert.match(page.one('win-img').style.webkitTransform, /scale\(1\)/);
});

test('the decision lasts until the fingers lift', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([300, 230], [400, 230]); // a scroll
  page.move([285, 230], [415, 230]); // then 30% wider
  page.up([285, 230], [[415, 230]]);
  page.up([415, 230]);
  let sent = page.take();
  assert.ok(inputs(sent).length >= 1);
  assert.ok(views(sent).every((v) => v.w === 1));
  assert.match(page.one('win-img').style.webkitTransform, /scale\(1\)/);
  page.down([300, 200], [400, 200]);
  page.move([290, 200], [410, 200]); // a new gesture: 20% wider zooms
  page.up([290, 200], [[410, 200]]);
  page.up([410, 200]);
  sent = page.take();
  assert.deepStrictEqual(inputs(sent), []);
  assert.ok(near(views(sent)[views(sent).length - 1].w, 1 / 1.2));
});

test('a third finger coming or going keeps the decision', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([300, 230], [400, 230]); // a scroll
  page.down([300, 230], [400, 230], [350, 400]);
  page.up([350, 400], [[300, 230], [400, 230]]);
  page.move([285, 230], [415, 230]); // two fingers still: 30% wider does not zoom
  page.up([285, 230], [[415, 230]]);
  page.up([415, 230]);
  assert.ok(views(page.take()).every((v) => v.w === 1));
  assert.match(page.one('win-img').style.webkitTransform, /scale\(1\)/);
});

test('binary frame is shown then acked', () => {
  const page = load();
  const opened = page.open();
  const s = views(opened)[0].s;
  const img = page.one('win-img');
  page.win.frame(packFrame(3, 10, 10, s, [0xff, 0xd8, 0xff, 0xd9]));
  assert.deepStrictEqual(page.take(), []); // not before the image is ready
  assert.strictEqual(img.src, 'blob:1');
  const blob = page.urls.made[0].blob;
  assert.strictEqual(blob.type, 'image/jpeg');
  assert.deepStrictEqual(Array.from(blob.parts[0]), [0xff, 0xd8, 0xff, 0xd9]);
  img.onload();
  assert.deepStrictEqual(page.take(), [{ type: 'win_ack', n: 3 }]);
  page.win.frame(packFrame(4, 10, 10, s, [0xff, 0xd8, 0xff, 0xd9]));
  img.onload();
  assert.deepStrictEqual(page.urls.revoked, ['blob:1']); // the old one once the new one is shown
  assert.strictEqual(img.getAttribute('alt'), '');
  assert.strictEqual(img.getAttribute('aria-hidden'), 'true');
});

test('a frame of a view not asked since opening is acked but not shown', () => {
  const page = load();
  const opened = page.open();
  const s = views(opened)[0].s;
  page.win.frame(packFrame(9, 10, 10, (s + 7) & 0xffff, [1, 2]));
  assert.deepStrictEqual(page.take(), [{ type: 'win_ack', n: 9 }]);
  assert.strictEqual(page.urls.made.length, 0);
});

test('leaving the page closes the stream', () => {
  const page = load();
  page.open();
  page.win.show(false);
  assert.deepStrictEqual(page.take(), [{ type: 'win_close' }, { type: 'win_tabs', ids: [], active: null }]);
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), true);
});

test('leaving during a drag releases the button first', () => {
  const page = load();
  page.open();
  page.down([384, 273]);
  page.move([576, 273]);
  page.take();
  page.win.show(false);
  assert.deepStrictEqual(page.take().map((m) => m.kind || m.type), ['up', 'win_close', 'win_tabs']);
});

test('the plus, drop and losing control close the stream', () => {
  const page = load();
  page.open();
  page.one('win-add').onclick();
  assert.deepStrictEqual(page.take().map((m) => m.type), ['win_close', 'win_tabs', 'win_list']);
  page.open();
  page.win.drop();
  assert.deepStrictEqual(page.take(), [{ type: 'win_close' }, { type: 'win_tabs', ids: [], active: null }]);
  // back on a new socket: the tab that was in view opens again
  page.win.active(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  page.win.message(listed({ windows: [W(5, 'Safari', 'X')] }));
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 5, maxw: 768 });
  page.win.active(false);
  assert.deepStrictEqual(page.take(), [{ type: 'win_close' }]);
  page.win.active(false);
  assert.deepStrictEqual(page.take(), []);
});

test('rotation resends size and keeps the view', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 200]);
  page.move([250, 200], [450, 200]);
  page.up([250, 200], [[450, 200]]);
  page.up([450, 200]);
  const before = views(page.take()).pop();
  page.resize(1024);
  assert.deepStrictEqual(page.take(), [{ type: 'win_size', maxw: 1024 }]);
  page.wait(1000);
  assert.deepStrictEqual(page.take(), []);
  fbtn(page, 'Zoom normale').onclick();
  assert.notDeepStrictEqual(before, null);
  assert.ok(near(before.w, 0.5));
});

test('typing sends text, backspace on empty sends key', () => {
  const page = load();
  page.open();
  const kb = page.one('win-kb');
  fbtn(page, 'Tastiera').onclick();
  assert.strictEqual(kb.focused, true);
  kb.value = 'ciao';
  kb.handlers.input();
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'text', text: 'ciao' }]);
  kb.value = 'cia';
  kb.handlers.input();
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'key', k: 'backspace', cmd: false }]);
  kb.handlers.blur(); // closing the keyboard empties the field
  assert.strictEqual(kb.value, '');
  let blocked = false;
  kb.handlers.keydown({ keyCode: 8, preventDefault() { blocked = true; } });
  assert.ok(blocked);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'key', k: 'backspace', cmd: false }]);
});

test('a word composed by an Android keyboard is sent once, rewrites as backspaces', () => {
  const page = load();
  page.open();
  const kb = page.one('win-kb');
  kb.handlers.compositionstart();
  kb.value = 'C'; kb.handlers.input();
  kb.value = 'Ci'; kb.handlers.input();
  kb.value = 'Cia'; kb.handlers.input();
  assert.strictEqual(kb.value, 'Cia'); // left alone while composing
  kb.value = 'Ciao'; kb.handlers.input();
  kb.value = 'Ciak'; kb.handlers.input(); // the keyboard corrects the end
  kb.handlers.compositionend();
  kb.value = 'Ciak '; kb.handlers.input();
  assert.strictEqual(kb.value, 'Ciak '); // never emptied under the keyboard
  const sent = inputs(page.take()).map((m) => m.kind === 'text' ? m.text : '<' + m.k + '>');
  assert.deepStrictEqual(sent, ['C', 'i', 'a', 'o', '<backspace>', 'k', ' ']);
});

test('an emoji taken back is one backspace', () => {
  const page = load();
  page.open();
  const kb = page.one('win-kb');
  kb.value = 'ok \uD83D\uDE00'; kb.handlers.input();
  kb.value = 'ok \uD83D\uDE01'; kb.handlers.input(); // another face: same first half
  kb.value = 'ok '; kb.handlers.input();
  const sent = inputs(page.take()).map((m) => m.kind === 'text' ? m.text : '<' + m.k + '>');
  assert.deepStrictEqual(sent, ['ok \uD83D\uDE00', '<backspace>', '\uD83D\uDE01', '<backspace>']);
});

test('a long field is emptied between words, never inside one', () => {
  const page = load();
  page.open();
  const kb = page.one('win-kb');
  kb.handlers.compositionstart();
  kb.value = 'a'.repeat(250); kb.handlers.input();
  assert.strictEqual(kb.value.length, 250);
  kb.handlers.compositionend();
  assert.strictEqual(kb.value, '');
  kb.value = 'b'; kb.handlers.input();
  assert.deepStrictEqual(inputs(page.take()).map((m) => m.text), ['a'.repeat(250), 'b']);
});

test('a long paste is split in pieces of at most 1000 characters', () => {
  const page = load();
  page.open();
  const kb = page.one('win-kb');
  kb.value = 'a'.repeat(2500);
  kb.handlers.input();
  assert.deepStrictEqual(inputs(page.take()).map((m) => m.text.length), [1000, 1000, 500]);
});

test('losing control clears the list and says why', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [{ id: 5, app: 'Safari', title: 'X' }] }));
  page.take();
  page.win.active(false);
  assert.strictEqual(page.cards().length, 0);
  assert.strictEqual(page.note(), 'Un altro dispositivo ha il controllo');
  assert.deepStrictEqual(page.take(), []);
  page.one('win-refresh').onclick(); // the server would not answer: do not wait for it
  assert.deepStrictEqual(page.take(), []);
  assert.strictEqual(page.note(), 'Un altro dispositivo ha il controllo');
  page.win.active(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  assert.strictEqual(page.note(), 'Cerco le finestre...');
});

test('losing control while a window is open says why after closing it', () => {
  const page = load();
  page.open();
  page.win.active(false);
  assert.deepStrictEqual(page.take(), [{ type: 'win_close' }]);
  page.win.message({ type: 'win_closed', text: 'Un altro dispositivo ha il controllo' });
  assert.deepStrictEqual(page.take(), []);
  assert.strictEqual(page.note(), 'Un altro dispositivo ha il controllo');
  assert.strictEqual(page.cards().length, 0);
  page.win.active(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  page.win.message(listed({ windows: [{ id: 5, app: 'Safari', title: 'X' }] }));
  assert.strictEqual(page.note(), ''); // the old notice no longer applies
});

test('a device without control opening the page does not wait forever', () => {
  const page = load();
  page.win.active(false);
  page.win.show(true);
  assert.deepStrictEqual(page.take(), []);
  assert.strictEqual(page.note(), 'Un altro dispositivo ha il controllo');
});

test('a pinch with one finger on the black band below the image still zooms', () => {
  const page = load();
  page.open();
  page.down([300, 200], [400, 600, 'band']);
  page.move([250, 150], [450, 650, 'band']);
  assert.match(page.one('win-img').style.webkitTransform, /scale\(/);
  assert.deepStrictEqual(inputs(page.take()), []);
});

test('a finger resting on the controls leaves a tap a tap', () => {
  const page = load();
  page.open();
  page.restFingerElsewhere();
  page.tap(384, 273);
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'tap', x: 0.5, y: 0.5, clicks: 1 }]);
  page.down([384, 273]);
  page.move([576, 273]);
  page.up([576, 273]);
  assert.deepStrictEqual(inputs(page.take()).map((m) => m.kind), ['down', 'drag', 'up']);
  assert.deepStrictEqual(views(page.take()), []);
});

// ---- the grid of thumbnails ----

test('first visit with no tabs shows the grid and asks thumbnails', () => {
  const page = load();
  page.win.show(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  page.win.message(listed({ windows: [W(5, 'Safari', 'X')] }));
  const sent = page.take();
  assert.deepStrictEqual(sent.map((m) => m.type), ['win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[0], { type: 'win_tabs', ids: [], active: null });
  assert.ok(sent[1].thumbs >= 120 && sent[1].thumbs <= 480, sent[1].thumbs);
  assert.strictEqual(page.one('win-grid').classList.contains('hidden'), false);
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), true);
  assert.match(page.one('win-grid-head').textContent, /Aggiungi una finestra/);
  assert.match(page.one('win-grid-head').textContent, /Aggiorna/);
  // Chiudi only when there are tabs to go back to
  assert.strictEqual(page.one('win-grid-close').classList.contains('hidden'), true);
  assert.strictEqual(page.cards().length, 1); // at once, before the thumbnails
});

test('thumbnails are as wide as a card, counted in pixels, within 120..480', () => {
  const big = load({ width: 1024, height: 768, dpr: 2 });
  big.win.show(true);
  big.win.message(listed({ windows: [W(5, 'Safari')] }));
  assert.strictEqual(lists(big.take())[1].thumbs, 480);
  const small = load({ width: 200, height: 400, dpr: 1 });
  small.win.show(true);
  small.win.message(listed({ windows: [W(5, 'Safari')] }));
  assert.strictEqual(lists(small.take())[1].thumbs, 120);
});

test('an empty list says so', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [] }));
  page.win.message(listed({ windows: [] }));
  assert.strictEqual(page.note(), 'Nessuna finestra aperta');
  assert.strictEqual(page.cards().length, 0);
});

test('cards grouped by app in list order', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(1, 'Terminale', 'a'), W(2, 'Safari', 'b'), W(3, 'Terminale', 'c'), W(4, 'Claude', 'd')] }));
  const groups = page.find('win-group');
  assert.deepStrictEqual(groups.map((g) => g.all().filter((e) => e.classList.contains('win-group-name'))[0].textContent),
    ['Terminale', 'Safari', 'Claude']);
  const cardsIn = (g) => g.all().filter((e) => e.classList.contains('win-card'));
  assert.deepStrictEqual(cardsIn(groups[0]).map((c) => c.getAttribute('aria-label')), ['Terminale, a', 'Terminale, c']);
  assert.deepStrictEqual(cardsIn(groups[1]).map((c) => c.getAttribute('aria-label')), ['Safari, b']);
  const card = page.cards()[0];
  const part = (cls) => card.all().filter((e) => e.classList.contains(cls))[0];
  assert.strictEqual(part('win-thumb').textContent, 'T'); // the initial until the thumbnail comes
  assert.match(part('win-card-app').textContent, /^Terminale/);
  assert.strictEqual(part('win-card-title').textContent, 'a');
  assert.strictEqual(card.classList.contains('win-card-in'), false);
});

test('thumbnail fills its card', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari'), W(6, 'Note')] }));
  page.take();
  page.thumb(6, 200, 120, [0xff, 0xd8, 7, 0xff, 0xd9]);
  assert.deepStrictEqual(page.take(), []); // thumbnails are not acked
  const card = page.cards()[1];
  const img = card.all().filter((e) => e.nodeName === 'IMG')[0];
  assert.ok(img, 'the thumbnail is in the card');
  assert.strictEqual(img.src, 'blob:1');
  assert.strictEqual(page.urls.made[0].blob.type, 'image/jpeg');
  assert.deepStrictEqual(Array.from(page.urls.made[0].blob.parts[0]), [0xff, 0xd8, 7, 0xff, 0xd9]);
  assert.strictEqual(page.cards()[0].all().filter((e) => e.nodeName === 'IMG').length, 0);
  page.thumb(6);
  const imgs = card.all().filter((e) => e.nodeName === 'IMG');
  assert.deepStrictEqual(imgs.map((e) => e.src), ['blob:2']);
  assert.deepStrictEqual(page.urls.revoked, ['blob:1']); // the previous one of that card
});

test('late thumbnail fills only its own card', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  page.thumb(99);
  assert.strictEqual(page.urls.made.length, 0);
  assert.strictEqual(page.cards()[0].all().filter((e) => e.nodeName === 'IMG').length, 0);
  // and none at all while a window is in view
  page.cards()[0].onclick();
  page.take();
  page.thumb(5);
  assert.strictEqual(page.urls.made.length, 0);
  assert.deepStrictEqual(page.take(), []);
});

test('closing the grid revokes the thumbnails', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari'), W(6, 'Note')] }));
  page.thumb(5);
  page.thumb(6);
  page.cards()[0].onclick();
  // the thumbnail of the window opened stays as its tab's image
  assert.deepStrictEqual(page.urls.revoked, ['blob:2']);
  assert.strictEqual(page.one('win-img').src, 'blob:1');
});

test('tapping a card adds a tab and opens it', () => {
  const storage = memoryStorage();
  const page = load({ storage });
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari', 'X'), W(6, 'Note', 'Y')] }));
  page.take();
  page.cards()[1].onclick();
  const sent = page.take();
  assert.deepStrictEqual(sent[0], { type: 'win_open', id: 6, maxw: 768 });
  assert.strictEqual(sent[1].type, 'win_view');
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), false);
  const saved = JSON.parse(storage.data['tb.wintabs']);
  assert.deepStrictEqual(saved.tabs.map((t) => t.id), [6]);
  assert.strictEqual(saved.active, 6);
});

test('tapping a card already in tabs opens that tab', () => {
  const storage = memoryStorage();
  const page = load({ storage });
  page.open([W(5, 'Safari', 'X'), W(6, 'Note', 'Y')]);
  page.one('win-add').onclick();
  const sent = page.take();
  assert.deepStrictEqual(sent.find((m) => m.type === 'win_tabs'), { type: 'win_tabs', ids: [5], active: null });
  page.win.message(listed({ windows: [W(5, 'Safari', 'X'), W(6, 'Note', 'Y')] }));
  const card = page.cards()[0];
  assert.strictEqual(card.classList.contains('win-card-in'), true);
  assert.match(card.textContent, /✓/);
  assert.strictEqual(page.cards()[1].classList.contains('win-card-in'), false);
  assert.strictEqual(page.one('win-grid-close').classList.contains('hidden'), false);
  card.onclick();
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 5, maxw: 768 });
  assert.deepStrictEqual(JSON.parse(storage.data['tb.wintabs']).tabs.map((t) => t.id), [5]);
});

test('Chiudi goes back to the active tab', () => {
  const page = load();
  page.open([W(5, 'Safari'), W(6, 'Note')]);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: [W(5, 'Safari'), W(6, 'Note')] }));
  page.take();
  page.one('win-grid-close').onclick();
  const sent = page.take();
  assert.deepStrictEqual(sent[0], { type: 'win_open', id: 5, maxw: 768 });
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), false);
});

test('coming back with tabs opens the active one', () => {
  const page = load();
  page.open([W(5, 'Safari'), W(6, 'Note')]);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: [W(5, 'Safari'), W(6, 'Note')] }));
  page.cards()[1].onclick();
  page.win.show(false);
  page.take();
  page.win.show(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  page.win.message(listed({ windows: [W(5, 'Safari'), W(6, 'Note')] }));
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 6, maxw: 768 });
  // the active window is gone: the first one still there
  page.win.show(false);
  page.win.show(true);
  page.take();
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 5, maxw: 768 });
  // none left: the grid
  page.win.show(false);
  page.win.show(true);
  page.take();
  page.win.message(listed({ windows: [W(7, 'Mail')] }));
  assert.deepStrictEqual(page.take().map((m) => m.type), ['win_tabs', 'win_list']);
  assert.strictEqual(page.one('win-grid').classList.contains('hidden'), false);
});

test('seventh window shows the full message and dims new cards', () => {
  const page = load();
  const list = [1, 2, 3, 4, 5, 6, 7].map((i) => W(i, 'Terminale'));
  page.win.show(true);
  page.win.message(listed({ windows: list }));
  for (let i = 0; i < 6; i++) {
    page.cards()[i].onclick();
    page.one('win-add').onclick();
    page.win.message(listed({ windows: list }));
  }
  page.take();
  const head = page.one('win-grid-head');
  page.cards()[6].onclick();
  assert.deepStrictEqual(page.take(), []);
  assert.match(head.textContent, /Massimo 6 linguette: tienine premuta una per toglierla/);
  assert.strictEqual(page.cards()[6].classList.contains('win-card-off'), true);
  assert.strictEqual(page.cards()[0].classList.contains('win-card-off'), false);
  assert.strictEqual(page.cards()[0].classList.contains('win-card-in'), true);
  page.cards()[2].onclick(); // one already in tabs still opens
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 3, maxw: 768 });
});

test('two columns upright, three sideways', () => {
  const page = load({ width: 768, height: 1024 });
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  const grid = page.one('win-grid');
  assert.strictEqual(grid.classList.contains('win-cols-2'), true);
  assert.strictEqual(grid.classList.contains('win-cols-3'), false);
  page.resize(1024, 768);
  assert.strictEqual(grid.classList.contains('win-cols-3'), true);
  assert.strictEqual(grid.classList.contains('win-cols-2'), false);
  assert.deepStrictEqual(page.take().filter((m) => m.type === 'win_size'), []);
});

test('a localStorage that throws does not stop the page', () => {
  const storage = { getItem() { throw new Error('private'); }, setItem() { throw new Error('private'); } };
  const page = load({ storage });
  page.open();
  assert.strictEqual(page.one('win-view').classList.contains('hidden'), false);
});

// ---- the tab strip ----

const has = (el, cls) => el.classList.contains(cls);
const partOf = (el, cls) => el.all().filter((e) => e.classList.contains(cls));
const types = (sent) => sent.map((m) => (m.type === 'win_input' ? m.kind : m.type));
const mark = (id, state, extra) => ({ type: 'win_mark', id, state, ...extra });
const pinch = (page) => {
  page.down([300, 200], [400, 200]);
  page.move([250, 200], [450, 200]);
  page.up([250, 200], [[450, 200]]);
  page.up([450, 200]);
};
// Tabs for the windows of list, in order; the last one is in view.
function withTabs(page, list, n) {
  const opened = page.open(list);
  for (let i = 1; i < (n || list.length); i++) {
    page.one('win-add').onclick();
    page.win.message(listed({ windows: list }));
    page.cards()[i].onclick();
  }
  return opened;
}
const TWO = [W(5, 'Safari'), W(6, 'Note')];

test('strip shows tabs and the plus', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari', 'X'), W(6, 'Terminale', '~/ipad-revive')] }));
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), true); // no tabs, no strip
  page.cards()[0].onclick();
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), false);
  let tabs = page.tabs();
  assert.strictEqual(tabs.length, 1);
  assert.strictEqual(tabs[0].nodeName, 'BUTTON');
  assert.strictEqual(tabs[0].getAttribute('aria-label'), 'Safari, X');
  assert.strictEqual(partOf(tabs[0], 'win-tab-app')[0].textContent, 'Safari');
  assert.strictEqual(partOf(tabs[0], 'win-tab-title')[0].textContent, 'X');
  assert.strictEqual(has(tabs[0], 'win-tab-on'), true);
  const add = page.one('win-add');
  assert.strictEqual(add.nodeName, 'BUTTON');
  assert.strictEqual(add.getAttribute('aria-label'), 'Aggiungi una finestra');
  assert.strictEqual(add.textContent, '+');
  page.take();
  add.onclick();
  assert.deepStrictEqual(types(page.take()), ['win_close', 'win_tabs', 'win_list']);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), false); // above the grid too
  assert.strictEqual(has(page.tabs()[0], 'win-tab-on'), false); // none is in view
  page.win.message(listed({ windows: [W(5, 'Safari', 'X'), W(6, 'Terminale', '~/ipad-revive')] }));
  page.cards()[1].onclick();
  tabs = page.tabs();
  assert.deepStrictEqual(tabs.map((t) => t.getAttribute('aria-label')), ['Safari, X', 'Terminale, ~/ipad-revive']);
  assert.deepStrictEqual(tabs.map((t) => has(t, 'win-tab-on')), [false, true]);
});

test('switching shows the last image at once and sends open, view, tabs', () => {
  const page = load();
  const img = page.one('win-img');
  const loading = page.one('win-loading');
  const s5 = views(page.open(TWO))[0].s;
  // nothing seen of window 5 yet
  assert.strictEqual(has(loading, 'hidden'), false);
  assert.strictEqual(loading.textContent, 'Apertura…');
  assert.strictEqual(img.src, '');
  page.win.frame(packFrame(1, 10, 10, s5, [1]));
  img.onload();
  assert.strictEqual(has(loading, 'hidden'), true);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.thumb(6, 20, 10);
  page.cards()[1].onclick();
  assert.strictEqual(img.src, 'blob:2'); // its thumbnail, at once
  assert.strictEqual(has(loading, 'hidden'), true);
  pinch(page);
  const before = page.take();
  page.tabs()[0].onclick();
  assert.strictEqual(img.src, 'blob:1'); // its last frame, at once
  assert.strictEqual(has(loading, 'hidden'), true);
  assert.match(img.style.webkitTransform, /scale\(1\)/);
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_close', 'win_open', 'win_view', 'win_tabs']);
  assert.deepStrictEqual(sent[1], { type: 'win_open', id: 5, maxw: 768 });
  assert.deepStrictEqual([sent[2].x, sent[2].y, sent[2].w, sent[2].h], [0, 0, 1, 1]);
  assert.ok(views(before).every((v) => v.s !== sent[2].s));
  assert.deepStrictEqual(sent[3], { type: 'win_tabs', ids: [5, 6], active: 5 });
  assert.deepStrictEqual(page.urls.revoked, []); // each tab keeps its image
});

test('a new live frame replaces the tab image', () => {
  const page = load();
  const s = views(page.open(TWO))[0].s;
  const img = page.one('win-img');
  page.win.frame(packFrame(1, 10, 10, s, [1]));
  img.onload();
  page.win.frame(packFrame(2, 10, 10, s, [2]));
  img.onload();
  assert.deepStrictEqual(page.urls.revoked, ['blob:1']);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.cards()[1].onclick();
  page.tabs()[0].onclick();
  assert.strictEqual(img.src, 'blob:2');
});

test('switching sends no input', () => {
  const page = load();
  withTabs(page, TWO);
  page.take();
  page.tabs()[0].onclick();
  page.tabs()[1].onclick();
  const sent = page.take();
  assert.deepStrictEqual(inputs(sent), []);
  assert.strictEqual(sent.filter((m) => m.type === 'win_open').length, 2);
  page.tabs()[1].onclick(); // the one in view: nothing to do
  assert.deepStrictEqual(page.take(), []);
});

test('switching tab during a drag releases the button first', () => {
  const page = load();
  withTabs(page, TWO);
  page.down([384, 273]);
  page.move([576, 273]);
  page.take();
  page.tabs()[0].onclick();
  assert.deepStrictEqual(types(page.take()), ['up', 'win_close', 'win_open', 'win_view', 'win_tabs']);
});

test('changed mark shows a dot, opening the tab clears it', () => {
  const page = load();
  withTabs(page, TWO);
  page.win.message(mark(5, 'changed'));
  page.win.message(mark(6, 'changed')); // the one in view never gets one
  let tabs = page.tabs();
  assert.strictEqual(partOf(tabs[0], 'win-tab-dot').length, 1);
  assert.strictEqual(tabs[0].getAttribute('aria-label'), 'Safari, w5, cambiata');
  assert.strictEqual(partOf(tabs[1], 'win-tab-dot').length, 0);
  page.take();
  tabs[0].onclick();
  tabs = page.tabs();
  assert.strictEqual(partOf(tabs[0], 'win-tab-dot').length, 0);
  assert.strictEqual(tabs[0].getAttribute('aria-label'), 'Safari, w5');
  // a title mark renames the tab
  page.win.message(mark(6, 'title', { app: 'Note', title: 'Spesa' }));
  assert.strictEqual(page.tabs()[1].getAttribute('aria-label'), 'Note, Spesa');
  assert.deepStrictEqual(page.take().filter((m) => m.type !== 'win_open' && m.type !== 'win_view' && m.type !== 'win_close' && m.type !== 'win_tabs'), []);
});

test('with the grid open every tab can get a dot', () => {
  const page = load();
  withTabs(page, TWO);
  page.one('win-add').onclick();
  page.win.message(mark(6, 'changed'));
  assert.strictEqual(partOf(page.tabs()[1], 'win-tab-dot').length, 1);
  page.win.message(listed({ windows: TWO }));
  page.take();
  page.one('win-grid-close').onclick(); // back to the tab left
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 6, maxw: 768 });
});

test('active tab gone turns grey and sends active null', () => {
  const page = load();
  withTabs(page, TWO);
  page.take();
  page.win.message(mark(6, 'gone'));
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_close', 'win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[1], { type: 'win_tabs', ids: [5, 6], active: null });
  const tab = page.tabs()[1];
  assert.strictEqual(has(tab, 'win-tab-gone'), true);
  assert.strictEqual(has(tab, 'win-tab-on'), false);
  assert.strictEqual(tab.getAttribute('aria-label'), 'Note, w6, non disponibile');
  assert.strictEqual(page.note(), 'La finestra non è più disponibile');
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
  // the server's own notice that follows changes nothing more
  page.win.message({ type: 'win_closed', text: 'La finestra non è più disponibile' });
  assert.deepStrictEqual(page.take(), []);
  // and it comes back
  page.win.message(mark(6, 'back'));
  assert.strictEqual(has(page.tabs()[1], 'win-tab-gone'), false);
});

test('window closed for the tab in view turns it grey', () => {
  const page = load();
  withTabs(page, TWO);
  page.take();
  page.win.message({ type: 'win_closed', text: 'La finestra non è più disponibile' });
  assert.deepStrictEqual(page.take()[1], { type: 'win_tabs', ids: [5, 6], active: null });
  assert.strictEqual(has(page.tabs()[1], 'win-tab-gone'), true);
  assert.strictEqual(has(page.tabs()[0], 'win-tab-gone'), false);
});

test('grey tab offers Togli', () => {
  const page = load();
  withTabs(page, TWO);
  page.win.message(mark(5, 'gone'));
  page.take();
  assert.strictEqual(has(page.tabs()[0], 'win-tab-gone'), true);
  page.tabs()[0].onclick();
  assert.deepStrictEqual(page.take(), []); // still on window 6
  assert.strictEqual(has(page.one('win-view'), 'hidden'), false);
  const toast = page.one('win-toast');
  assert.match(toast.textContent, /La finestra non è più disponibile/);
  page.wait(5000); // the offer waits for an answer
  assert.match(toast.textContent, /La finestra non è più disponibile/);
  assert.strictEqual(has(toast, 'hidden'), false);
  const drop = page.one('win-drop');
  assert.strictEqual(drop.parentNode, toast);
  assert.strictEqual(drop.nodeName, 'BUTTON');
  assert.strictEqual(drop.textContent, 'Togli');
  drop.onclick();
  assert.deepStrictEqual(page.tabs().map((t) => t.getAttribute('aria-label')), ['Note, w6']);
  assert.deepStrictEqual(page.take(), [{ type: 'win_tabs', ids: [6], active: 6 }]);
  assert.strictEqual(toast.textContent, '');
  assert.strictEqual(has(toast, 'hidden'), true);
});

test('long press shows the cross and removes the tab', () => {
  const storage = memoryStorage();
  const page = load({ storage });
  withTabs(page, TWO);
  page.take();
  page.press(page.tabs()[0], 600);
  let x = page.one('win-tab-x');
  assert.ok(x, 'the cross shows');
  assert.strictEqual(x.nodeName, 'BUTTON');
  assert.strictEqual(x.getAttribute('aria-label'), 'Togli');
  assert.strictEqual(x.parentNode, page.tabs()[0].parentNode);
  assert.deepStrictEqual(page.take(), []);
  // a tap elsewhere only hides it: another tab, the window
  page.tabs()[1].onclick();
  assert.strictEqual(page.one('win-tab-x'), undefined);
  page.press(page.tabs()[0], 650);
  page.tabs()[0].onclick();
  assert.strictEqual(page.one('win-tab-x'), undefined);
  page.press(page.tabs()[0], 600);
  page.tap(384, 273);
  assert.strictEqual(page.one('win-tab-x'), undefined);
  assert.deepStrictEqual(page.take(), []);
  page.press(page.tabs()[0], 600);
  page.one('win-tab-x').onclick();
  assert.deepStrictEqual(page.tabs().map((t) => t.getAttribute('aria-label')), ['Note, w6']);
  assert.deepStrictEqual(page.take(), [{ type: 'win_tabs', ids: [6], active: 6 }]);
  assert.deepStrictEqual(JSON.parse(storage.data['tb.wintabs']).tabs.map((t) => t.id), [6]);
});

test('short press just switches', () => {
  const page = load();
  withTabs(page, TWO);
  page.take();
  page.press(page.tabs()[0], 200);
  assert.strictEqual(page.one('win-tab-x'), undefined);
  assert.deepStrictEqual(types(page.take()), ['win_close', 'win_open', 'win_view', 'win_tabs']);
  page.wait(1000);
  assert.strictEqual(page.one('win-tab-x'), undefined);
});

test('removing the active tab opens its left neighbour', () => {
  const page = load();
  const three = [W(5, 'Safari'), W(6, 'Note'), W(7, 'Mail')];
  withTabs(page, three);
  const s = views(page.take()).pop().s;
  page.win.frame(packFrame(1, 10, 10, s, [7]));
  page.one('win-img').onload();
  const url = page.one('win-img').src;
  page.take();
  page.press(page.tabs()[2], 600);
  page.one('win-tab-x').onclick();
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_close', 'win_open', 'win_view', 'win_tabs']);
  assert.strictEqual(sent[1].id, 6);
  assert.deepStrictEqual(sent[3], { type: 'win_tabs', ids: [5, 6], active: 6 });
  assert.ok(page.urls.revoked.includes(url), 'the image of the tab removed is let go');
});

test('removing the last tab opens the grid', () => {
  const page = load();
  page.open(TWO);
  page.take();
  page.press(page.tabs()[0], 600);
  page.one('win-tab-x').onclick();
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_close', 'win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[1], { type: 'win_tabs', ids: [], active: null });
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), true);
});

test('removing the last tab from the grid asks the thumbnails again', () => {
  const page = load();
  page.open(TWO);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.take();
  page.press(page.tabs()[0], 600);
  page.one('win-tab-x').onclick();
  const sent = page.take();
  // win_tabs with no ids stops the thumbnails on the server: the grid asks them again
  assert.deepStrictEqual(types(sent), ['win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[0], { type: 'win_tabs', ids: [], active: null });
  assert.ok(sent[1].thumbs >= 120);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
});

test('removing a tab from the grid updates the cards', () => {
  const page = load();
  withTabs(page, TWO);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.take();
  page.press(page.tabs()[0], 600);
  page.one('win-tab-x').onclick();
  assert.deepStrictEqual(page.take(), [{ type: 'win_tabs', ids: [6], active: null }]);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
  assert.deepStrictEqual(page.cards().map((c) => has(c, 'win-card-in')), [false, true]);
  assert.doesNotMatch(page.cards()[0].textContent, /✓/);
});

test('leaving from the grid stops the watcher', () => {
  const page = load();
  withTabs(page, TWO);
  page.one('win-add').onclick();
  page.take();
  page.win.show(false);
  assert.deepStrictEqual(page.take(), [{ type: 'win_tabs', ids: [], active: null }]);
});

test('control confirmed again while the grid is open asks nothing', () => {
  const page = load();
  withTabs(page, TWO);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.take();
  page.win.active(true); // a repeated config: the cards must not flash
  page.win.active(true);
  assert.deepStrictEqual(page.take(), []);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
});

test('control back on a new socket while the grid is open refreshes the grid', () => {
  const page = load();
  withTabs(page, TWO);
  page.one('win-add').onclick();
  page.win.message(listed({ windows: TWO }));
  page.take();
  page.win.drop();
  assert.deepStrictEqual(page.take(), [{ type: 'win_tabs', ids: [], active: null }]);
  page.win.active(true);
  const sent = page.take();
  assert.deepStrictEqual(types(sent), ['win_tabs', 'win_list']);
  assert.deepStrictEqual(sent[0], { type: 'win_tabs', ids: [5, 6], active: null });
  assert.ok(sent[1].thumbs >= 120);
  assert.strictEqual(has(page.one('win-grid'), 'hidden'), false);
});

test('tabs survive a reload', () => {
  const storage = memoryStorage();
  withTabs(load({ storage }), TWO);
  const page = load({ storage });
  page.win.show(true);
  assert.deepStrictEqual(page.take(), [{ type: 'win_list' }]);
  assert.strictEqual(has(page.one('win-tabs'), 'hidden'), false); // at once, before the list
  assert.deepStrictEqual(page.tabs().map((t) => t.getAttribute('aria-label')), ['Safari, w5', 'Note, w6']);
  page.win.message(listed({ windows: TWO }));
  const sent = page.take();
  assert.deepStrictEqual(sent[0], { type: 'win_open', id: 6, maxw: 768 });
  assert.deepStrictEqual(sent[2], { type: 'win_tabs', ids: [5, 6], active: 6 });
  assert.strictEqual(has(page.tabs()[1], 'win-tab-on'), true);
});

test('restored tab missing from the list is grey', () => {
  const storage = memoryStorage();
  withTabs(load({ storage }), TWO);
  const page = load({ storage });
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  assert.deepStrictEqual(page.take()[1], { type: 'win_open', id: 5, maxw: 768 });
  assert.strictEqual(has(page.tabs()[1], 'win-tab-gone'), true);
  assert.strictEqual(page.tabs()[1].getAttribute('aria-label'), 'Note, w6, non disponibile');
  assert.strictEqual(has(page.tabs()[0], 'win-tab-gone'), false);
});

test('a reload from the grid reopens the last tab viewed', () => {
  const storage = memoryStorage();
  const first = load({ storage });
  withTabs(first, TWO);
  first.one('win-add').onclick();
  assert.deepStrictEqual(first.take().filter((m) => m.type === 'win_tabs').pop(), { type: 'win_tabs', ids: [5, 6], active: null });
  assert.strictEqual(JSON.parse(storage.data['tb.wintabs']).active, 6);
  const page = load({ storage });
  page.win.show(true);
  page.take();
  page.win.message(listed({ windows: TWO }));
  assert.deepStrictEqual(page.take()[0], { type: 'win_open', id: 6, maxw: 768 });
});

test('a touch anywhere else on the page hides the cross and does nothing else', () => {
  const page = load();
  withTabs(page, TWO);
  page.take();
  page.press(page.tabs()[0], 600);
  // a touch on the cross itself, or on the strip, leaves it to them
  let prevented = false;
  page.root.handlers.touchstart({ target: page.one('win-tab-x'), preventDefault() { prevented = true; } });
  assert.ok(page.one('win-tab-x'));
  page.root.handlers.touchstart({ target: page.tabs()[1], preventDefault() { prevented = true; } });
  assert.ok(page.one('win-tab-x'));
  assert.strictEqual(prevented, false);
  // a key of the panel: hidden, and the tap goes no further
  page.root.handlers.touchstart({ target: page.find('win-key')[0], preventDefault() { prevented = true; } });
  assert.strictEqual(page.one('win-tab-x'), undefined);
  assert.strictEqual(prevented, true);
  assert.deepStrictEqual(page.take(), []);
  // without a cross a touch is left alone
  prevented = false;
  page.root.handlers.touchstart({ target: page.find('win-key')[0], preventDefault() { prevented = true; } });
  assert.strictEqual(prevented, false);
});

// ---- the whole page for the window, with floating controls ----

const within = (el, box) => { for (let n = el; n; n = n.parentNode) if (n === box) return true; return false; };
const keysOpen = (page) => has(page.one('win-keys'), 'win-keys-open');

test('floating buttons keyboard zoom and keys', () => {
  const page = load();
  page.open();
  assert.strictEqual(page.one('win-bar'), undefined);
  assert.strictEqual(page.one('win-back'), undefined);
  assert.strictEqual(page.one('win-status'), undefined);
  const float = page.one('win-float');
  const buttons = page.find('win-fbtn');
  assert.deepStrictEqual(buttons.map((b) => b.nodeName), ['BUTTON', 'BUTTON', 'BUTTON']);
  assert.deepStrictEqual(buttons.map((b) => b.textContent), ['⌨', '⤢', '⋯']);
  assert.deepStrictEqual(buttons.map((b) => b.getAttribute('aria-label')), ['Tastiera', 'Zoom normale', 'Tasti']);
  buttons.forEach((b) => assert.ok(within(b, float)));
  // the controls lie over the window, beside it in the page: never inside it
  assert.strictEqual(float.parentNode, page.one('win-view'));
  assert.strictEqual(within(float, page.one('win-wrap')), false);
  assert.strictEqual(within(page.one('win-keys'), page.one('win-wrap')), false);
  assert.strictEqual(within(page.one('win-toast'), page.one('win-wrap')), false);
  fbtn(page, 'Tastiera').onclick();
  assert.strictEqual(page.one('win-kb').focused, true);
  assert.strictEqual(keysOpen(page), false);
  fbtn(page, 'Tasti').onclick();
  assert.strictEqual(keysOpen(page), true);
  assert.strictEqual(fbtn(page, 'Tasti').getAttribute('aria-expanded'), 'true');
  fbtn(page, 'Tasti').onclick();
  assert.strictEqual(keysOpen(page), false);
  assert.strictEqual(fbtn(page, 'Tasti').getAttribute('aria-expanded'), 'false');
  assert.deepStrictEqual(inputs(page.take()), []);
});

test('zoom button dimmed at 1x', () => {
  const page = load();
  page.open();
  const zoom = fbtn(page, 'Zoom normale');
  assert.strictEqual(has(zoom, 'win-fbtn-off'), true);
  pinch(page);
  assert.strictEqual(has(zoom, 'win-fbtn-off'), false);
  page.take();
  zoom.onclick();
  assert.deepStrictEqual(views(page.take()).map(({ x, y, w, h }) => [x, y, w, h]), [[0, 0, 1, 1]]);
  assert.strictEqual(has(zoom, 'win-fbtn-off'), true);
  assert.match(page.one('win-img').style.webkitTransform, /scale\(1\)/);
});

test('keys panel sends the keys and stays open', () => {
  const page = load();
  page.open();
  const panel = page.one('win-keys');
  assert.strictEqual(within(panel, page.one('win-float')), true); // it moves with the buttons
  const rows = page.find('win-keys-row');
  assert.deepStrictEqual(rows.map((r) => partOf(r, 'win-key').map((b) => b.textContent)),
    [['Esc', 'Tab', '⏎', '⌫', '←', '→', '↑', '↓'], ['⌘C', '⌘V', '⌘Z', '⌘A']]);
  fbtn(page, 'Tasti').onclick();
  const keys = partOf(panel, 'win-key');
  const pick = (k, cmd) => keys.find((b) => b.getAttribute('data-k') === k && !!b.getAttribute('data-cmd') === cmd);
  ['esc', 'tab', 'enter', 'backspace', 'left', 'right', 'up', 'down'].forEach((k) => pick(k, false).onclick());
  ['c', 'v', 'z', 'a'].forEach((k) => pick(k, true).onclick());
  assert.deepStrictEqual(inputs(page.take()).map((m) => (m.cmd ? 'cmd+' : '') + m.k),
    ['esc', 'tab', 'enter', 'backspace', 'left', 'right', 'up', 'down', 'cmd+c', 'cmd+v', 'cmd+z', 'cmd+a']);
  keys.forEach((b) => assert.ok(b.getAttribute('aria-label'), b.textContent));
  assert.deepStrictEqual(keys.map((b) => b.getAttribute('aria-label')),
    ['Esc', 'Tab', 'Invio', 'Cancella', 'Freccia a sinistra', 'Freccia a destra', 'Freccia su', 'Freccia giù',
      'Copia', 'Incolla', 'Annulla', 'Seleziona tutto']);
  assert.strictEqual(keysOpen(page), true);
});

test('a touch on the window closes the keys panel', () => {
  const page = load();
  page.open();
  fbtn(page, 'Tasti').onclick();
  page.tap(384, 273);
  assert.strictEqual(keysOpen(page), false);
  // the touch is still a touch on the window
  assert.deepStrictEqual(inputs(page.take()), [{ type: 'win_input', kind: 'tap', x: 0.5, y: 0.5, clicks: 1 }]);
});

test('controls move up while typing', () => {
  const page = load();
  page.open();
  const float = page.one('win-float');
  const kb = page.one('win-kb');
  assert.strictEqual(has(float, 'win-float-top'), false);
  kb.handlers.focus();
  assert.strictEqual(has(float, 'win-float-top'), true);
  kb.handlers.blur();
  assert.strictEqual(has(float, 'win-float-top'), false);
  // leaving the window puts them back down
  kb.handlers.focus();
  page.one('win-add').onclick();
  assert.strictEqual(has(float, 'win-float-top'), false);
});

test('touches on the controls do not reach the window', () => {
  const page = load();
  page.open();
  fbtn(page, 'Tasti').onclick();
  page.win.message({ type: 'win_error', text: 'La finestra non viene in primo piano' });
  page.take();
  const wrap = page.one('win-wrap');
  const at = (target) => [{ clientX: 384, clientY: 273, target }];
  for (const target of [fbtn(page, 'Tasti'), page.find('win-key')[0], page.one('win-keys')]) {
    wrap.handlers.touchstart({ preventDefault() {}, touches: at(target), changedTouches: at(target) });
    page.wait(700);
    wrap.handlers.touchend({ preventDefault() {}, touches: [], changedTouches: at(target) });
  }
  assert.deepStrictEqual(inputs(page.take()), []);
  assert.strictEqual(keysOpen(page), true);
  assert.strictEqual(page.one('win-toast').textContent, 'La finestra non viene in primo piano');
});

test('error toast hides after 4 s and on touch', () => {
  const page = load();
  page.open();
  const toast = page.one('win-toast');
  assert.strictEqual(has(toast, 'hidden'), true);
  assert.strictEqual(toast.getAttribute('aria-live'), 'polite');
  page.win.message({ type: 'win_error', text: 'La finestra non viene in primo piano' });
  assert.strictEqual(toast.textContent, 'La finestra non viene in primo piano');
  assert.strictEqual(has(toast, 'hidden'), false);
  page.wait(3999);
  assert.strictEqual(has(toast, 'hidden'), false);
  page.wait(1);
  assert.strictEqual(has(toast, 'hidden'), true);
  assert.strictEqual(toast.textContent, '');
  page.win.message({ type: 'win_error', text: 'Errore' });
  page.take();
  page.tap(384, 273);
  assert.strictEqual(has(toast, 'hidden'), true);
  assert.strictEqual(inputs(page.take()).length, 1); // and the touch still counts
});

test('the Togli offer goes at a touch on the window or another tab', () => {
  const page = load();
  const three = [W(5, 'Safari'), W(6, 'Note'), W(7, 'Mail')];
  withTabs(page, three);
  page.win.message(mark(5, 'gone'));
  page.tabs()[0].onclick();
  const toast = page.one('win-toast');
  assert.strictEqual(page.one('win-drop').parentNode, toast);
  page.tap(384, 273);
  assert.strictEqual(has(toast, 'hidden'), true);
  assert.strictEqual(page.one('win-drop'), undefined);
  page.tabs()[0].onclick();
  assert.strictEqual(page.one('win-drop').parentNode, toast);
  page.take();
  page.tabs()[1].onclick();
  assert.strictEqual(has(toast, 'hidden'), true);
  assert.strictEqual(page.one('win-drop'), undefined);
  assert.deepStrictEqual(page.take().find((m) => m.type === 'win_open'), { type: 'win_open', id: 6, maxw: 768 });
  assert.strictEqual(page.tabs().length, 3); // nothing removed
});

test('in the grid the error stays above the cards', () => {
  const page = load();
  page.win.show(true);
  page.win.message(listed({ windows: [W(5, 'Safari')] }));
  page.win.message({ type: 'win_error', text: 'Errore' });
  assert.strictEqual(page.note(), 'Errore');
  assert.strictEqual(has(page.one('win-toast'), 'hidden'), true);
});
