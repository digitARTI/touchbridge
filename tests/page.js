// Loads static/client.js against a minimal fake page.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function load(search = '?token=ABC', localStorage = undefined, history = undefined) {
  const sockets = [];
  const timers = [];
  const posts = [];
  const listeners = {};
  const elements = {};
  let clock = 1000;

  const element = (attrs = {}) => {
    const classes = new Set();
    const el = {
      value: '', textContent: '', innerHTML: '', className: '', style: {}, handlers: {},
      clientWidth: 100, clientHeight: 100,
      classList: {
        add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
        toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
      },
      addEventListener(type, fn) { el.handlers[type] = fn; },
      appendChild() {}, blur() {},
      getAttribute: (key) => attrs[key],
      setAttribute: (key, value) => { attrs[key] = String(value); },
      removeAttribute: (key) => { delete attrs[key]; },
      getBoundingClientRect: () => ({ left: 0, top: 0 }),
    };
    return el;
  };
  const el = (id) => (elements[id] = elements[id] || element());

  class WebSocket {
    static OPEN = 1;
    static CLOSED = 3;
    constructor(url) { this.url = url; this.readyState = 1; this.sent = []; sockets.push(this); }
    send(raw) { this.sent.push(JSON.parse(raw)); }
    drop() { this.readyState = 3; this.onclose(); }
  }
  class XMLHttpRequest {
    open(method, url) { this.url = url; }
    setRequestHeader() {}
    send(body) { posts.push({ url: this.url, body: JSON.parse(body), xhr: this }); }
  }

  const buttons = ['left', 'right'].map((b) => element({ 'data-btn': b }));
  const dots = [0, 1, 2, 3].map((n) => element({ 'data-page': String(n) }));
  const keys = ['previous', 'play_pause', 'lock', 'mic'].map((a) => element({ 'data-action': a }));
  const document = {
    hidden: false,
    querySelector: (s) => el(s.replace('#', '')),
    querySelectorAll: (s) => (s === '[data-btn]' ? buttons : s === '[data-page]' ? dots : s === '[data-action]' ? keys : []),
    addEventListener: (type, fn) => { listeners[type] = fn; },
    createElement: () => element(),
  };
  const context = {
    document, WebSocket, XMLHttpRequest,
    window: { location: { search, pathname: '/' }, innerWidth: 768, innerHeight: 960, localStorage, history },
    location: { host: 'mac:8000' }, navigator: { userAgent: 'test' },
    Date: { now: () => clock },
    setTimeout: (fn) => timers.push(fn), clearTimeout: (id) => { if (id) timers[id - 1] = null; },
  };
  const file = path.join(__dirname, '..', 'touchbridge', 'app', 'static', 'client.js');
  vm.runInNewContext(fs.readFileSync(file, 'utf8'), context);

  const socket = () => sockets[sockets.length - 1];
  const elsewhere = []; // fingers resting outside the pad
  const touchEvent = (type, points, changed) => {
    const list = points.map(([x, y]) => ({ clientX: x, clientY: y }));
    const gone = (changed || points).map(([x, y]) => ({ clientX: x, clientY: y }));
    el('touch-area').handlers[type]({ preventDefault() {}, touches: elsewhere.concat(list), targetTouches: list, changedTouches: gone });
    clock += 40;
  };
  return {
    el, sockets, socket, posts, listeners, buttons, dots, keys,
    restFingerElsewhere: () => elsewhere.push({ clientX: 5, clientY: 5 }),
    touch: (id, type, ...xs) => el(id).handlers[type] && el(id).handlers[type]({
      preventDefault() {}, touches: xs.map((x) => ({ clientX: x, clientY: 100 })), targetTouches: [], changedTouches: [],
    }),
    swipe: (id, from, to, ms, dy = 0, last = 'touchend') => {
      const fire = (type, x, y, lifted) => el(id).handlers[type] && el(id).handlers[type]({
        preventDefault() {}, touches: lifted ? [] : [{ clientX: x, clientY: y }], changedTouches: [{ clientX: x, clientY: y }],
      });
      fire('touchstart', from, 100);
      clock += ms / 2;
      fire('touchmove', (from + to) / 2, 100 + dy / 2);
      fire('touchmove', to, 100 + dy);
      clock += ms / 2;
      fire(last, to, 100 + dy, true);
    },
    wait: (ms) => { clock += ms; },
    runTimers: () => timers.splice(0).forEach((fn) => fn && fn()),
    sent: () => socket().sent.splice(0).filter((m) => !['hello', 'auth', 'remember'].includes(m.type)).map(({ ts, ...rest }) => rest),
    config: (extra) => socket().onmessage({ data: JSON.stringify({
      type: 'config', client_id: 'me', token_required: true, paired: true, active: true, mode: 'touchpad', ...extra,
    }) }),
    reply: (post, body) => { post.xhr.readyState = 4; post.xhr.responseText = JSON.stringify(body); post.xhr.onreadystatechange(); },
    down: (...points) => touchEvent('touchstart', points),
    move: (...points) => touchEvent('touchmove', points),
    up: (point, remaining = []) => touchEvent('touchend', remaining, [point]),
    shown: (id) => !el(id).classList.contains('hidden'),
  };
}

module.exports = { load };
