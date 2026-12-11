// Loads static/wintabs.js and static/windows.js against a minimal fake page with a fake clock.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function element(tag) {
  let text = '';
  const classes = () => el.className.split(' ').filter(Boolean);
  const el = {
    nodeName: tag.toUpperCase(), children: [], attrs: {}, className: '', value: '', parentNode: null,
    style: {}, handlers: {}, clientWidth: 0, clientHeight: 0, naturalWidth: 0, naturalHeight: 0,
    rect: { left: 0, top: 0, width: 0, height: 0 }, focused: false, src: '',
    get textContent() { return text + el.children.map((c) => c.textContent).join(''); },
    set textContent(v) { text = String(v); el.children.forEach((c) => { c.parentNode = null; }); el.children = []; },
    appendChild(c) { el.children.push(c); c.parentNode = el; return c; },
    insertBefore(c, ref) {
      const i = el.children.indexOf(ref);
      if (i < 0) return el.appendChild(c);
      el.children.splice(i, 0, c); c.parentNode = el; return c;
    },
    removeChild(c) { const i = el.children.indexOf(c); if (i >= 0) el.children.splice(i, 1); c.parentNode = null; },
    setAttribute(k, v) { el.attrs[k] = String(v); if (k === 'src') el.src = String(v); },
    getAttribute: (k) => el.attrs[k],
    removeAttribute(k) { delete el.attrs[k]; if (k === 'src') el.src = ''; },
    addEventListener(type, fn) { el.handlers[type] = fn; },
    getBoundingClientRect: () => el.rect,
    focus() { el.focused = true; }, blur() { el.focused = false; },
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

function memoryStorage() {
  const data = {};
  return {
    data,
    getItem: (k) => (Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
    removeItem: (k) => { delete data[k]; },
  };
}

function load({ width = 768, height = 1024, dpr = 1, storage } = {}) {
  let clock = 100000;
  let nextId = 1;
  const timers = new Map();
  const sent = [];
  const urls = { made: [], revoked: [] };
  const winListeners = {};
  const root = element('section');
  root.clientWidth = width;
  const box = element('div'); // the body of the Mouse page, which borrows the view
  box.clientWidth = width;

  const document = {
    querySelector: (s) => (s === '#slide-4' ? root : null),
    createElement: (tag) => element(tag),
  };
  class Blob { constructor(parts, opts) { this.parts = parts; this.type = opts && opts.type; } }
  const context = {
    document, Blob, DataView, Uint8Array,
    Date: { now: () => clock },
    innerWidth: width, innerHeight: height, devicePixelRatio: dpr,
    localStorage: storage || memoryStorage(),
    URL: {
      createObjectURL: (b) => { const u = `blob:${urls.made.length + 1}`; urls.made.push({ url: u, blob: b }); return u; },
      revokeObjectURL: (u) => urls.revoked.push(u),
    },
    addEventListener: (type, fn) => { winListeners[type] = fn; },
    setTimeout: (fn, ms) => { const id = nextId++; timers.set(id, { fn, at: clock + (ms || 0) }); return id; },
    clearTimeout: (id) => { timers.delete(id); },
  };
  context.window = context;
  vm.createContext(context);
  for (const name of ['wintabs.js', 'windows.js']) {
    const file = path.join(__dirname, '..', 'touchbridge', 'app', 'static', name);
    vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: name });
  }
  const win = context.TBWin;
  win.start((obj) => { sent.push(JSON.parse(JSON.stringify(obj))); return true; });

  const wait = (ms) => {
    const end = clock + ms;
    for (;;) {
      let due = null;
      timers.forEach((t, id) => { if (t.at <= end && (!due || t.at < due.t.at)) due = { id, t }; });
      if (!due) break;
      timers.delete(due.id);
      clock = Math.max(clock, due.t.at);
      due.t.fn();
    }
    clock = end;
  };
  const find = (cls) => root.all().concat(box.all()).filter((e) => e.classList.contains(cls));
  const one = (cls) => find(cls)[0];
  // Fingers on the window start on the image unless a point says 'band' (the
  // black strip of the wrap below it). Safari's targetTouches would only hold
  // the fingers that started on the same element, so it is left out on purpose.
  const outside = element('div');
  const touches = (points) => points.map(([x, y, on]) => ({
    clientX: x, clientY: y, target: on === 'band' ? one('win-wrap') : one('win-img'),
  }));
  const elsewhere = []; // fingers resting outside the window, on the floating controls for instance
  const fire = (type, points, changed) => {
    one('win-wrap').handlers[type]({
      preventDefault() {}, touches: elsewhere.concat(touches(points)),
      changedTouches: touches(changed || points),
    });
  };

  const api = {
    win, root, box, sent, urls, timers, wait, find, one,
    window: context,
    take: () => sent.splice(0),
    note: () => one('win-note').textContent,
    cards: () => find('win-card'),
    tabs: () => find('win-tab'),
    // A finger held on an element for ms, then lifted.
    press: (el, ms) => {
      const ev = { preventDefault() {}, touches: [{ clientX: 10, clientY: 10 }], changedTouches: [{ clientX: 10, clientY: 10 }] };
      el.handlers.touchstart(ev);
      api.wait(ms);
      el.handlers.touchend({ preventDefault() {}, touches: [], changedTouches: ev.changedTouches });
    },
    // A thumbnail as the server sends it: >IHHHI header (0, width, height, 0, id), then the JPEG.
    thumb: (id, w = 10, h = 10, jpeg = [0xff, 0xd8, 0xff, 0xd9]) => {
      const buf = new ArrayBuffer(14 + jpeg.length);
      const view = new DataView(buf);
      view.setUint32(0, 0);
      view.setUint16(4, w);
      view.setUint16(6, h);
      view.setUint16(8, 0);
      view.setUint32(10, id);
      new Uint8Array(buf, 14).set(jpeg);
      win.frame(buf);
      return buf;
    },
    // A window on screen: the image fills the page under a 40 px bar.
    open: (list = [{ id: 5, app: 'Safari', title: 'X' }]) => {
      win.show(true);
      win.message({ type: 'win_list', enabled: true, permitted: true, supported: true, windows: list });
      find('win-card')[0].onclick();
      const wrap = one('win-wrap');
      const img = one('win-img');
      wrap.clientWidth = 768;
      wrap.clientHeight = 900;
      wrap.rect = { left: 0, top: 40, width: 768, height: 900 };
      img.rect = { left: 0, top: 40, width: 768, height: 466 };
      img.naturalWidth = 768;
      img.naturalHeight = 466;
      return sent.splice(0);
    },
    down: (...points) => fire('touchstart', points),
    move: (...points) => { clock += 40; fire('touchmove', points); },
    up: (point, rest = []) => { clock += 40; fire('touchend', rest, [point]); },
    tap: (x, y) => { api.down([x, y]); api.up([x, y]); },
    resize: (w, h) => { context.innerWidth = w; if (h) context.innerHeight = h; root.clientWidth = w; one('win-wrap').clientWidth = w; winListeners.resize(); },
    winListeners,
    restFingerElsewhere: () => elsewhere.push({ clientX: 5, clientY: 5, target: outside }),
  };
  return api;
}

// The binary frame the server sends: >IHHH header, then the JPEG.
function packFrame(n, width, height, s, jpeg) {
  const buf = new ArrayBuffer(10 + jpeg.length);
  const view = new DataView(buf);
  view.setUint32(0, n);
  view.setUint16(4, width);
  view.setUint16(6, height);
  view.setUint16(8, s & 0xffff);
  new Uint8Array(buf, 10).set(jpeg);
  return buf;
}

module.exports = { load, packFrame, memoryStorage };
