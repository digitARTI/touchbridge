// The widget catalogue and the Dashboard. ES5 for Safari on iOS 9.
// Each widgets-*.js file adds its widgets with TB.widget(); text always goes in
// through textContent, so nothing that arrives from outside can become markup.
(function() {
  var TB = window.TB = { list: [], byId: {} };
  var qs = function(sel) { return document.querySelector(sel); };
  var send = function() { return false; };
  var visible = false;
  var chosen = [];
  var cards = {};
  var pending = {};
  var nextReq = 1;
  var audio = null;
  var oldServer = false;
  var RESTART = 'Riavvia Touchbridge sul computer: la versione accesa non conosce i widget';

  TB.GROUPS = [
    ['computer', 'Stato del computer'],
    ['tempo', 'Tempo e organizzazione'],
    ['comandi', 'Comandi del computer'],
    ['mondo', 'Media e mondo'],
    ['svago', 'Utilità e svago']
  ];

  TB.widget = function(id, group, title, build) {
    var item = { id: id, group: group, title: title, build: build };
    TB.list.push(item);
    TB.byId[id] = item;
  };

  // ---- settings: on the device, with a copy on the computer ----

  var memory = {};     // what is known now, also where the browser refuses to store
  var waiting = {};    // changes not yet sent to the computer
  var linked = false;  // paired and connected: changes can be sent
  var PENDING = 'tbw-pending'; // names of the waiting changes, to survive a reload
  var flushing = false;
  var restoring = false;

  function stored(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }

  function load(key, fallback) {
    if (memory.hasOwnProperty(key)) return memory[key];
    var raw = stored(key);
    if (raw === null || raw === undefined) return fallback;
    try { return JSON.parse(raw); } catch (e) { return key === 'tbw.city' ? raw : fallback; } // once saved bare
  }

  function keep(key, value) {
    memory[key] = value;
    try { window.localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
  }

  function remember() {
    try { window.localStorage.setItem(PENDING, JSON.stringify(Object.keys(waiting))); } catch (e) {}
  }

  function flush() {
    flushing = false;
    if (!linked || !Object.keys(waiting).length) return;
    if (send({ type: 'dashboard_set', values: waiting }) === false) return;
    waiting = {};
    remember();
  }

  function save(key, value) {
    if (restoring) return; // cards being replaced must not overwrite what is arriving
    keep(key, value);
    waiting[key] = value;
    remember();
    if (!flushing) { flushing = true; setTimeout(flush, 400); } // typing sends one message, not many
  }

  TB.load = load;
  TB.save = save;

  // Every setting this device has.
  function everything() {
    var found = {};
    var keys = Object.keys(memory);
    try {
      for (var i = 0; i < window.localStorage.length; i++) keys.push(window.localStorage.key(i));
    } catch (e) {}
    keys.forEach(function(key) {
      if (key.indexOf('tbw.') === 0) found[key] = load(key);
    });
    return found;
  }

  function make(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  TB.clear = function(el) {
    while (el.firstChild) el.removeChild(el.firstChild);
  };

  // Read by VoiceOver wherever the user is.
  TB.say = function(text) {
    var live = qs('#widget-say');
    live.textContent = '';
    setTimeout(function() { live.textContent = text; }, 50);
  };

  // Safari only lets a page make sound once one has been started by a touch.
  TB.audio = function() {
    var Context = window.AudioContext || window.webkitAudioContext;
    if (!audio && Context) {
      audio = new Context();
      var silence = audio.createBufferSource();
      silence.buffer = audio.createBuffer(1, 1, 22050);
      silence.connect(audio.destination);
      silence.start(0);
    }
    if (audio && audio.resume) audio.resume();
    return audio;
  };

  TB.beep = function(frequency, seconds, delay) {
    if (!audio) return;
    var at = audio.currentTime + (delay || 0);
    var osc = audio.createOscillator();
    var gain = audio.createGain();
    osc.frequency.value = frequency;
    gain.gain.setValueAtTime(0.4, at);
    gain.gain.linearRampToValueAtTime(0.001, at + seconds);
    osc.connect(gain);
    gain.connect(audio.destination);
    osc.start(at);
    osc.stop(at + seconds);
  };

  // Rewriting a line, even with the same words, moves VoiceOver off it.
  TB.put = function(el, text) {
    if (el.textContent !== String(text)) el.textContent = text;
  };

  TB.pad = function(n) { return (n < 10 ? '0' : '') + n; };

  TB.clockText = function(seconds) {
    var h = Math.floor(seconds / 3600);
    var m = Math.floor(seconds % 3600 / 60);
    return (h ? h + ':' : '') + TB.pad(m) + ':' + TB.pad(seconds % 60);
  };

  // ---- one card: the tools a widget builds itself with ----

  // Colours of one widget, for its card or its preview.
  function dress(el, look, className) {
    el.className = className + ' fr-' + look.frame + (look.light ? ' is-light' : '');
    ['sf', 'sf2', 'ac', 'ink'].forEach(function(name) { el.style.setProperty('--' + name, look[name]); });
  }

  function hidden(el) { el.setAttribute('aria-hidden', 'true'); return el; }

  function Card(item) {
    var card = this;
    var look = TB.looks[item.id];
    this.id = item.id;
    this.timers = [];
    this.shows = [];
    this.ends = [];
    this.root = make('section');
    dress(this.root, look, 'card size-' + look.size + ' w-' + item.id);
    var head = make('div', 'card-head');
    head.appendChild(make('h3', 'card-title', item.title));
    var remove = make('button', 'card-remove', '×');
    remove.setAttribute('aria-label', 'Togli ' + item.title + ' dalla Dashboard');
    remove.onclick = function() { TB.toggle(card.id); };
    head.appendChild(remove);
    this.root.appendChild(head);
    // The drawing: decoration only, the facts are also written in the body.
    var hero = hidden(make('div', 'hero'));
    this.root.appendChild(hero);
    this.paint = look.hero ? look.hero(hero, TB.kit) : null;
    if (look.live) this.root.classList.add('is-wait');
    this.body = make('div', 'card-body');
    this.root.appendChild(this.body);
    this.status = make('div', 'card-status');
    this.root.appendChild(this.status);
  }

  // New facts for the drawing. Out of sight only the latest is kept, and drawn on return:
  // an old iPad should spend nothing on graphics while its owner uses the mouse.
  Card.prototype.draw = function(data) {
    this.root.classList.remove('is-wait');
    if (!this.paint) return;
    if (visible) this.paint(data); else this.later = data;
  };

  Card.prototype.lit = function(on) { this.root.classList.toggle('is-on', !!on); };

  // Words that the drawing already shows: kept for VoiceOver only.
  Card.prototype.quiet = function(el) { el.classList.add('spoken'); return el; };

  Card.prototype.stale = function(on) { this.root.classList.toggle('is-stale', on); };

  Card.prototype.add = function(el, parent) {
    (parent || this.body).appendChild(el);
    return el;
  };

  Card.prototype.text = function(text, className) {
    return this.add(make('div', className || 'card-text', text || ''));
  };

  Card.prototype.big = function(text) { return this.text(text, 'card-big'); };

  Card.prototype.row = function() { return this.add(make('div', 'card-row')); };

  Card.prototype.button = function(label, fn, parent, spoken) {
    var button = make('button', 'chip', label);
    if (spoken) button.setAttribute('aria-label', spoken);
    button.onclick = function() { fn(button); };
    return this.add(button, parent);
  };

  Card.prototype.pressed = function(button, on) {
    button.classList.toggle('is-on', on);
    button.setAttribute('aria-pressed', on ? 'true' : 'false');
  };

  Card.prototype.field = function(label, el) {
    var wrap = this.add(make('label', 'field'));
    wrap.appendChild(make('span', 'field-name', label));
    wrap.appendChild(el);
    return el;
  };

  Card.prototype.input = function(label, type, value) {
    // A slider keeps the browser's own look: restyled it loses its bar.
    var input = make('input', type === 'range' ? 'field-range' : 'field-input');
    input.setAttribute('type', type || 'text');
    input.value = value === undefined ? '' : value;
    return this.field(label, input);
  };

  Card.prototype.area = function(label, value) {
    var area = make('textarea', 'field-input');
    area.setAttribute('rows', '3');
    area.setAttribute('maxlength', '40000'); // what the computer's copy accepts
    area.value = value || '';
    return this.field(label, area);
  };

  Card.prototype.select = function(label, options, value) {
    var select = make('select', 'field-input');
    var card = this;
    this.field(label, select);
    options.forEach(function(option) {
      var el = make('option', '', option[1]);
      el.value = option[0];
      card.add(el, select);
    });
    select.value = value === undefined ? options[0][0] : value;
    return select;
  };

  Card.prototype.list = function() { return this.add(make('ul', 'card-list')); };

  Card.prototype.line = function(list, text) {
    var item = this.add(make('li', 'card-line'), list);
    this.add(make('span', 'card-line-text', text), item);
    return item;
  };

  // Keeps a box of lines up to date, touching only those that changed.
  Card.prototype.lines = function(box, texts) {
    var lines = box.lines || (box.lines = []);
    while (lines.length > texts.length) box.removeChild(lines.pop());
    while (lines.length < texts.length) lines.push(this.add(make('div', 'card-text'), box));
    texts.forEach(function(text, n) { TB.put(lines[n], text); });
  };

  // True when what a list is made of has changed and it must be built again.
  Card.prototype.changed = function(box, parts) {
    var key = JSON.stringify(parts);
    if (box.drawn === key) return false;
    box.drawn = key;
    TB.clear(box);
    return true;
  };

  Card.prototype.say = function(text) {
    this.status.textContent = text;
    TB.say(text);
  };

  // For what is already written in the card: only VoiceOver needs telling.
  Card.prototype.speak = function(text) { this.status.textContent = ''; TB.say(text); };

  Card.prototype.get = function(key, fallback) { return load('tbw.' + this.id + '.' + key, fallback); };
  Card.prototype.set = function(key, value) { save('tbw.' + this.id + '.' + key, value); };

  // Repeats until the widget is removed.
  Card.prototype.every = function(ms, fn) { this.timers.push(setInterval(fn, ms)); };

  // Runs each time the Dashboard comes into view and, if ms is given, while it stays there.
  Card.prototype.refresh = function(fn, ms) {
    this.shows.push(fn);
    if (ms) this.every(ms, function() { if (visible) fn(); });
    if (visible) fn();
  };

  Card.prototype.onRemove = function(fn) { this.ends.push(fn); };

  // Ask the computer. done() receives the answer; errors are shown by the card,
  // and read aloud when the question came from the user (loud).
  Card.prototype.ask = function(name, args, done, loud) {
    var card = this;
    var req = nextReq++;
    var fail = function(text) {
      card.stale(true);
      if (loud) card.say(text); else TB.put(card.status, text);
    };
    if (oldServer) { fail(RESTART); return; }
    pending[req] = function(reply) {
      if (reply.error) { fail(reply.error); return; }
      card.stale(false);
      card.status.textContent = '';
      if (done) done(reply.data || {});
    };
    if (send({ type: 'widget', req: req, name: name, args: args || {} }) === false) {
      delete pending[req];
      fail('Computer non collegato');
    }
  };

  // Like ask(), for something the user asked to do: the outcome is announced.
  Card.prototype.act = function(name, args, done) {
    var card = this;
    var req = nextReq++;
    if (oldServer) { card.say(RESTART); return; }
    pending[req] = function(reply) {
      if (reply.error) { card.say(reply.error); return; }
      card.say((reply.data && reply.data.message) || 'Fatto');
      if (done) done(reply.data || {});
    };
    if (send({ type: 'widget', req: req, name: name, args: args || {} }) === false) {
      delete pending[req];
      card.say('Computer non collegato');
    }
  };

  // ---- catalogue and Dashboard ----

  function mount(id) {
    var card = new Card(TB.byId[id]);
    cards[id] = card;
    qs('#dash-cards').appendChild(card.root);
    try { TB.byId[id].build(card); } catch (e) { card.status.textContent = 'Questo widget non funziona su questo dispositivo'; }
  }

  function unmount(id) {
    var card = cards[id];
    if (!card) return;
    card.timers.forEach(function(t) { clearInterval(t); });
    card.ends.forEach(function(fn) { fn(); });
    qs('#dash-cards').removeChild(card.root);
    delete cards[id];
  }

  function mark(item) {
    var on = chosen.indexOf(item.id) >= 0;
    if (!item.button) return; // the catalogue is not drawn yet
    item.button.classList.toggle('is-on', on);
    item.button.setAttribute('aria-pressed', on ? 'true' : 'false');
    item.pill.textContent = on ? '✓ Aggiunto' : '+ Aggiungi';
  }

  function emptyNote() {
    qs('#dash-empty').classList.toggle('hidden', chosen.length > 0);
  }

  TB.toggle = function(id) {
    var at = chosen.indexOf(id);
    if (at >= 0) {
      chosen.splice(at, 1);
      unmount(id);
      TB.say(TB.byId[id].title + ' tolto dalla Dashboard');
    } else {
      chosen.push(id);
      mount(id);
      TB.say(TB.byId[id].title + ' aggiunto alla Dashboard');
    }
    save('tbw.chosen', chosen);
    mark(TB.byId[id]);
    emptyNote();
  };

  // A still miniature of the widget: same drawing, sample facts, nothing asked.
  function preview(item) {
    var look = TB.looks[item.id];
    var box = hidden(make('div'));
    dress(box, look, 'pv');
    if (look.preview) look.preview(box, TB.kit);
    else if (look.hero) {
      var paint = look.hero(box, TB.kit);
      if (paint && look.sample) paint(look.sample);
    }
    return box;
  }

  var built = false;

  // Fifty previews are slow to draw on an old iPad: only when the Widget page is wanted.
  TB.catalogue = function() {
    if (built) return;
    built = true;
    var catalogue = qs('#catalogue');
    TB.GROUPS.forEach(function(group) {
      catalogue.appendChild(make('h2', 'group-title group-' + group[0], group[1]));
      var box = make('div', 'choices');
      TB.list.forEach(function(item) {
        if (item.group !== group[0]) return;
        item.button = make('button', 'choice');
        item.button.style.setProperty('--ac', TB.looks[item.id].ac);
        item.button.setAttribute('aria-label', item.title);
        item.button.appendChild(preview(item));
        item.button.appendChild(make('span', 'choice-name', item.title));
        item.pill = hidden(make('span', 'pv-state'));
        item.button.appendChild(item.pill);
        item.button.onclick = function() { TB.toggle(item.id); };
        mark(item);
        box.appendChild(item.button);
      });
      catalogue.appendChild(box);
    });
  };

  // ---- what client.js tells us ----

  // After pairing: send what changed meanwhile, then ask for the computer's copy.
  TB.sync = function() {
    linked = true;
    flush();
    send({ type: 'dashboard_get' });
  };

  // Take over values that came from the computer.
  function apply(copy) {
    var mine = everything();
    var changed = Object.keys(copy).filter(function(key) {
      return !waiting.hasOwnProperty(key) && JSON.stringify(copy[key]) !== JSON.stringify(mine[key]);
    });
    if (!changed.length) return;
    var wanted = (changed.indexOf('tbw.chosen') >= 0 ? copy['tbw.chosen'] : chosen)
      .filter(function(id) { return !!TB.byId[id]; });
    // Only the cards whose settings differ are rebuilt: a running stopwatch elsewhere stays.
    var stale = Object.keys(cards).filter(function(id) {
      return wanted.indexOf(id) < 0 || changed.some(function(key) {
        return key.indexOf('tbw.' + id + '.') === 0 || (key === 'tbw.city' && TB.looks[id].city);
      });
    });
    restoring = true;
    stale.forEach(unmount);
    restoring = false;
    changed.forEach(function(key) { keep(key, copy[key]); });
    chosen = wanted;
    chosen.forEach(function(id) {
      if (!cards[id]) mount(id);
      qs('#dash-cards').appendChild(cards[id].root); // in the saved order
    });
    TB.list.forEach(mark);
    emptyNote();
    if (visible) TB.show(true);
  }

  // The computer's whole copy: it wins, and receives what only this device has.
  TB.restore = function(copy) {
    linked = true;
    copy = copy || {};
    var mine = everything();
    Object.keys(mine).forEach(function(key) {
      if (!copy.hasOwnProperty(key)) save(key, mine[key]);
    });
    apply(copy);
  };

  // What another device has just changed.
  TB.update = function(values) { apply(values || {}); };

  TB.start = function(sendFn) {
    send = sendFn;
    try {
      JSON.parse(window.localStorage.getItem(PENDING) || '[]').forEach(function(key) { waiting[key] = load(key, null); });
    } catch (e) {}
    chosen = load('tbw.chosen', []).filter(function(id) { return !!TB.byId[id]; });
    chosen.forEach(mount);
    emptyNote();
    // An alarm may be running from before a reload: let any touch unlock the sound.
    if (document.addEventListener) document.addEventListener('touchend', function() { if (!audio) TB.audio(); }, false);
  };

  // An updated page can be served by a program that was started before the update.
  TB.config = function(understood) { oldServer = !understood; };

  TB.show = function(on) {
    visible = on;
    if (!on) return;
    Object.keys(cards).forEach(function(id) {
      var card = cards[id];
      if (card.later !== undefined) { card.paint(card.later); card.later = undefined; }
      card.shows.forEach(function(fn) { fn(); });
    });
  };

  TB.reply = function(data) {
    var done = pending[data.req];
    delete pending[data.req];
    if (done) done(data);
  };

  // Answers to questions asked on a dropped connection will never come.
  TB.drop = function() { pending = {}; linked = false; };
})();
