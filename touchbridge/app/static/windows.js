// The Finestre page: one window of the computer, seen and driven from the device.
// ES5 for Safari on iOS 9. client.js calls window.TBWin.
(function() {
  var MAX_ZOOM = 6;
  var HOLD_MS = 600;      // a finger held still this long is a right click
  var PRESS_DELAY = 80;   // a real touch waits this long for a second finger (as in client.js)
  var DOUBLE_MS = 350;    // a second tap this soon is a double click
  var SLOP = 10;          // px a finger may wobble before it drags
  var VIEW_MS = 120;      // views go out at most this often during a gesture
  var DRAG_MS = 30;
  var SCROLL_MS = 40;
  var PINCH_START = 0.08; // two fingers zoom once their distance changes this much...
  var PAN_START = 12;     // ...before their centre moves this many px; else they scroll
  var MAX_WIDTH = 2048;
  var TEXT_MAX = 1000;    // characters of text per message
  var TAB_HOLD_MS = 600;  // a tab held this long shows its ✕
  var TOAST_MS = 4000;    // a message over the window goes after this long
  var TEXTS = {
    off: 'Accendi Finestre nel pannello admin del computer',
    unsupported: 'Funziona solo sul Mac e su Windows',
    permission: 'Consenti Registrazione schermo al Terminale in Impostazioni di Sistema → Privacy e sicurezza',
    gone: 'La finestra non è più disponibile',
    empty: 'Nessuna finestra aperta',
    loading: 'Cerco le finestre...',
    control: 'Un altro dispositivo ha il controllo',
    add: 'Aggiungi una finestra',
    full: 'Massimo 6 linguette: tienine premuta una per toglierla',
    opening: 'Apertura…',
    drop: 'Togli',
    exit: 'Esci',
    exitSpoken: 'Esci dal touchscreen'
  };
  var SCREEN_ID = 0;      // the computer's main screen, streamed like a window
  var THUMB_MIN = 120;    // width of the thumbnails asked, in pixels
  var THUMB_MAX = 480;
  // [key, label, spoken, with ⌘], one list per row of the keys panel
  var KEYS = [[
    ['esc', 'Esc', 'Esc', false], ['tab', 'Tab', 'Tab', false],
    ['enter', '⏎', 'Invio', false], ['backspace', '⌫', 'Cancella', false],
    ['left', '←', 'Freccia a sinistra', false], ['right', '→', 'Freccia a destra', false],
    ['up', '↑', 'Freccia su', false], ['down', '↓', 'Freccia giù', false]
  ], [
    ['c', '⌘C', 'Copia', true], ['v', '⌘V', 'Incolla', true],
    ['z', '⌘Z', 'Annulla', true], ['a', '⌘A', 'Seleziona tutto', true]
  ]];

  var send = function() { return false; };
  var root, tabsBox, gridBox, note, headTitle, headMsg, closeBtn, groupsBox, viewBox, wrap, img, kb;
  var kbSent = '';        // what the keyboard field held when last sent
  var composing = false;  // an Android keyboard is composing a word in the field
  var KB_KEEP = 200;      // characters the field may hold before it is emptied between words
  var floatBox, zoomBtn, moreBtn, keysBox, toastBox;
  var loadingBox, dropBtn;
  var tabs = null;        // the window tabs, kept on the device (wintabs.js)
  var viewing = null;     // id of the window in view
  var pics = {};          // id -> {url, region, w, h}: the last image of each tab
  var armed = null;       // id of the tab showing its ✕
  var press = null;       // a finger on a tab: {id, x, y, long}
  var pressTimer = null;
  var dropFor = null;     // id of the grey tab offered for removal
  var state = 'msg';      // grid, view or msg
  var pending = null;     // 'first' while the list asked on entering is awaited
  var cards = {};         // id -> {el, thumb, url} of the cards of the grid
  var visible = false;
  var controlled = true;  // false while another device has the control: the server ignores us
  var stale = false;      // the socket went: the server forgot the tabs and the thumbnails
  var notice = '';        // why the last window went away, kept above the grid
  var toastTimer = null;
  // The Touchscreen borrows the view: null, or the opts of screen.open
  // ({touch, onExit, onLost}); host is the box the view lives in meanwhile.
  var screenMode = null;
  var host = null;
  var exitBtn = null;

  // The view is the region of the window we want; shown is the region of the frame on screen.
  var view = { x: 0, y: 0, w: 1, h: 1 };
  var shown = { x: 0, y: 0, w: 1, h: 1 };
  var seq = 65535;        // the s of the last view sent
  var asked = [];         // views sent since the window was opened: [{s, region}]
  var viewTimer = null;
  var gen = 0;            // changes at every open and close: late images are not shown
  var loadingUrl = null;
  var frameW = 0;
  var frameH = 0;

  var touch = null;       // one finger: {cx, cy, p}
  var dragging = false;
  var held = false;
  var holdTimer = null;
  var lastDrag = 0;
  var lastPoint = null;
  var lastTap = 0;
  var lastTapP = null;
  var two = null;         // two fingers: their centre and distance at the last step
  var twoStart = null;    // ...and where the gesture began
  var twoKind = null;     // null while undecided, then 'zoom' or 'pan' until they lift
  var scrollAcc = { x: 0, y: 0 };
  var lastScroll = 0;

  function now() { return Date.now(); }
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function whole() { return { x: 0, y: 0, w: 1, h: 1 }; }
  function urls() { return window.URL || window.webkitURL; }

  function make(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  function setHidden(el, hidden) { el.classList.toggle('hidden', hidden); }

  // ---- building the page ----

  // localStorage may be missing, and in Safari's private browsing touching it throws.
  function storage() {
    try { return window.localStorage || null; } catch (e) { return null; }
  }

  function build() {
    root = document.querySelector('#slide-4');
    if (!root) return false;
    tabs = window.TBWinTabs.create(storage());

    tabsBox = make('div', 'win-tabs hidden');
    dropBtn = make('button', 'key win-key-small win-drop', TEXTS.drop);
    dropBtn.onclick = function() {
      var id = dropFor;
      clearOffer();
      if (id !== null) removeTab(id);
    };

    gridBox = make('div', 'scroll win-grid');
    var head = make('div', 'win-grid-head');
    headTitle = make('span', 'win-grid-title', TEXTS.add);
    var refresh = make('button', 'key win-key-small win-refresh', 'Aggiorna');
    refresh.onclick = function() { notice = ''; refreshGrid(); };
    closeBtn = make('button', 'key win-key-small win-grid-close hidden', 'Chiudi');
    closeBtn.onclick = function() {
      var id = pickTab();
      if (id !== null) openTab(id);
    };
    headMsg = make('p', 'win-grid-msg');
    headMsg.setAttribute('aria-live', 'polite');
    head.appendChild(headTitle);
    head.appendChild(refresh);
    head.appendChild(closeBtn);
    head.appendChild(headMsg);
    note = make('p', 'hint win-note');
    note.setAttribute('aria-live', 'polite');
    groupsBox = make('div', 'win-groups');
    gridBox.appendChild(head);
    gridBox.appendChild(note);
    gridBox.appendChild(groupsBox);

    // The window takes the whole view. The controls float over it, beside it in
    // the page and never inside it: their touches never count as the window's.
    viewBox = make('div', 'win-view hidden');
    floatBox = make('div', 'win-float');
    exitBtn = floatButton(TEXTS.exit, TEXTS.exitSpoken, function() { if (screenMode && screenMode.onExit) screenMode.onExit(); });
    exitBtn.classList.add('win-exit');
    floatBox.appendChild(floatButton('⌨', 'Tastiera', function() { kb.focus(); }));
    zoomBtn = floatButton('⤢', 'Zoom normale', function() {
      resetView();
      applyTransform();
      pushView(true);
    });
    floatBox.appendChild(zoomBtn);
    moreBtn = floatButton('⋯', 'Tasti', function() { showKeys(!keysBox.classList.contains('win-keys-open')); });
    moreBtn.setAttribute('aria-expanded', 'false');
    floatBox.appendChild(moreBtn);
    keysBox = make('div', 'win-keys');
    for (var r = 0; r < KEYS.length; r++) {
      var row = make('div', 'win-keys-row');
      for (var i = 0; i < KEYS[r].length; i++) row.appendChild(keyButton(KEYS[r][i]));
      keysBox.appendChild(row);
    }
    floatBox.appendChild(keysBox);
    toastBox = make('div', 'win-toast hidden');
    toastBox.setAttribute('aria-live', 'polite');

    wrap = make('div', 'win-wrap');
    img = make('img', 'win-img');
    img.setAttribute('alt', '');
    img.setAttribute('aria-hidden', 'true');
    wrap.appendChild(img);
    loadingBox = make('div', 'win-loading hidden', TEXTS.opening);
    wrap.appendChild(loadingBox);
    kb = make('textarea', 'win-kb');
    kb.setAttribute('autocapitalize', 'off');
    kb.setAttribute('autocorrect', 'off');
    kb.setAttribute('autocomplete', 'off');
    kb.setAttribute('spellcheck', 'false');
    kb.setAttribute('aria-label', 'Testo per la finestra');
    viewBox.appendChild(wrap);
    viewBox.appendChild(toastBox);
    viewBox.appendChild(floatBox);
    viewBox.appendChild(kb);

    root.appendChild(tabsBox);
    root.appendChild(gridBox);
    root.appendChild(viewBox);

    root.addEventListener('touchstart', onPageTouch, false);
    wrap.addEventListener('touchstart', onTouchStart, false);
    wrap.addEventListener('touchmove', onTouchMove, false);
    wrap.addEventListener('touchend', onTouchEnd, false);
    wrap.addEventListener('touchcancel', onTouchCancel, false);
    kb.addEventListener('input', onInput, false);
    kb.addEventListener('compositionstart', function() { composing = true; }, false);
    kb.addEventListener('compositionend', function() { composing = false; onInput(); }, false);
    kb.addEventListener('keydown', onKeyDown, false);
    // The device's keyboard covers the bottom of the page: the controls go up.
    kb.addEventListener('focus', function() { floatBox.classList.add('win-float-top'); }, false);
    kb.addEventListener('blur', function() {
      floatBox.classList.remove('win-float-top');
      composing = false;
      forgetTyped();
    }, false);
    window.addEventListener('resize', onResize, false);
    window.addEventListener('orientationchange', function() { setTimeout(onResize, 400); }, false);
    return true;
  }

  function floatButton(label, spoken, action) {
    var b = make('button', 'win-fbtn', label);
    b.setAttribute('aria-label', spoken);
    b.onclick = action;
    return b;
  }

  // The keys panel stays open until ⋯ again or a touch on the window.
  function showKeys(on) {
    keysBox.classList.toggle('win-keys-open', on);
    moreBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
  }

  function keyButton(spec) {
    var b = make('button', 'key win-key-small win-key', spec[1]);
    b.setAttribute('data-k', spec[0]);
    if (spec[3]) b.setAttribute('data-cmd', '1');
    b.setAttribute('aria-label', spec[2]);
    b.onclick = function() { sendKey(spec[0], spec[3]); };
    return b;
  }

  // ---- states ----

  function setState(next) {
    state = next;
    setHidden(gridBox, next === 'view');
    setHidden(viewBox, next !== 'view');
    setHidden(groupsBox, next !== 'grid');
    setHidden(headTitle, next !== 'grid');
    if (next !== 'grid') {
      setHidden(closeBtn, true);
      headMsg.textContent = '';
    }
    renderTabs();
  }

  function setNote(text) { note.textContent = text; }

  // Entering the page: the list first, then the active tab or the grid.
  function begin() {
    if (!controlled) { noControl(); return; } // no answer would ever come
    clearGrid();
    setState('msg');
    if (!notice) setNote(TEXTS.loading);
    pending = 'first';
    renderTabs(); // tabs kept on the device show at once
    send({ type: 'win_list' });
  }

  // ---- the tab strip ----

  function tabOf(id) {
    var list = tabs.list();
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  // Above the grid and the view, and while the list asked on entering is awaited.
  function renderTabs() {
    if (!tabsBox) return;
    while (tabsBox.children.length) tabsBox.removeChild(tabsBox.children[0]);
    var list = tabs.list();
    if (!list.length) armed = null;
    setHidden(tabsBox, !!screenMode || !list.length || (state === 'msg' && pending !== 'first'));
    for (var i = 0; i < list.length; i++) tabsBox.appendChild(tabCell(list[i]));
    var add = make('button', 'win-add', '+');
    add.setAttribute('aria-label', TEXTS.add);
    add.onclick = function() {
      if (disarm()) return;
      if (state !== 'grid') openGrid();
    };
    tabsBox.appendChild(add);
  }

  function tabCell(t) {
    var cell = make('div', 'win-tab-cell');
    var b = make('button', 'win-tab');
    if (state === 'view' && !screenMode && t.id === viewing) b.classList.add('win-tab-on');
    if (t.gone) b.classList.add('win-tab-gone');
    b.setAttribute('aria-label', tabs.label(t));
    b.appendChild(make('span', 'win-tab-app', t.app));
    b.appendChild(make('span', 'win-tab-title', t.title));
    if (t.changed && !t.gone) {
      var dot = make('span', 'win-tab-dot');
      dot.setAttribute('aria-hidden', 'true');
      b.appendChild(dot);
    }
    b.addEventListener('touchstart', function(ev) { pressStart(t.id, ev); }, false);
    b.addEventListener('touchmove', pressMove, false);
    b.addEventListener('touchend', function(ev) { if (pressEnd(ev)) tabTap(t.id); }, false);
    b.addEventListener('touchcancel', pressCancel, false);
    b.onclick = function() { tabTap(t.id); }; // VoiceOver and mice: touches are handled above
    cell.appendChild(b);
    if (armed === t.id) {
      var x = make('button', 'win-tab-x', '✕');
      x.setAttribute('aria-label', TEXTS.drop);
      x.onclick = function() {
        armed = null;
        removeTab(t.id);
      };
      cell.appendChild(x);
    }
    return cell;
  }

  // A tab held still for TAB_HOLD_MS shows its ✕; a shorter press is a tap.
  function pressStart(id, ev) {
    clearTimeout(pressTimer);
    var t = ev && ev.touches && ev.touches[0];
    press = { id: id, x: t ? t.clientX : 0, y: t ? t.clientY : 0, long: false };
    pressTimer = setTimeout(function() {
      pressTimer = null;
      if (!press || press.id !== id) return;
      press.long = true;
      armed = id;
      renderTabs();
    }, TAB_HOLD_MS);
  }

  function pressMove(ev) {
    var t = ev && ev.touches && ev.touches[0];
    if (press && t && Math.abs(t.clientX - press.x) + Math.abs(t.clientY - press.y) > SLOP) pressCancel();
  }

  function pressCancel() {
    clearTimeout(pressTimer);
    pressTimer = null;
    press = null;
  }

  // True when the press was a tap. The click Safari would send after it is not sent.
  function pressEnd(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var p = press;
    pressCancel();
    return !!p && !p.long;
  }

  // A touch anywhere on the page outside the strip, while a ✕ shows, only hides it.
  // The strip's own buttons do the same through disarm(), and the ✕ does its job.
  function onPageTouch(ev) {
    if (armed === null) return;
    for (var n = ev.target; n; n = n.parentNode) {
      if (n === tabsBox) return;
    }
    if (ev.preventDefault) ev.preventDefault(); // no click, no focus: the touch goes no further
    disarm();
  }

  // Any tap while a ✕ shows only hides it.
  function disarm() {
    if (armed === null) return false;
    armed = null;
    renderTabs();
    return true;
  }

  function tabTap(id) {
    if (disarm()) return;
    var t = tabOf(id);
    if (!t) return;
    if (t.gone) { offer(id); return; }
    if (state === 'view' && viewing === id) return;
    if (!controlled) { noControl(); return; }
    openTab(id);
  }

  // A grey tab: say why, and offer to take it away.
  function offer(id) {
    clearOffer();
    if (state === 'view') {
      setToast(TEXTS.gone, true); // it waits for an answer
      toastBox.appendChild(dropBtn);
    } else {
      setNote(TEXTS.gone);
      note.appendChild(dropBtn);
    }
    dropFor = id;
  }

  function clearOffer() {
    var where = dropBtn.parentNode;
    dropFor = null;
    if (where) where.removeChild(dropBtn);
    if (where === toastBox) setToast('');
    else if (where === note) setNote(notice);
  }

  function sendTabs() {
    send({ type: 'win_tabs', ids: tabs.ids(), active: state === 'view' ? viewing : null });
  }

  // The tab on the left takes the place of the one in view; with none left, the grid.
  function removeTab(id) {
    if (dropFor === id) clearOffer();
    var inView = state === 'view' && viewing === id;
    var next = tabs.remove(id);
    forgetPic(id);
    if (inView) {
      var t = next === null ? null : tabOf(next);
      if (t && !t.gone) openTab(next);
      else openGrid();
      return;
    }
    sendTabs();
    // no tabs left stops the thumbnails too: the grid still wants them
    if (state === 'grid' && !tabs.ids().length) send({ type: 'win_list', thumbs: thumbWidth() });
    if (state === 'grid') markCards();
    renderTabs();
  }

  // Each tab keeps one image: its last frame, else its thumbnail.
  function keepPic(id, pic) {
    if (id === null || screenMode || !tabs.has(id)) { urls().revokeObjectURL(pic.url); return; }
    var old = pics.hasOwnProperty(id) ? pics[id] : null;
    if (old && old.url !== pic.url) urls().revokeObjectURL(old.url);
    pics[id] = pic;
  }

  function forgetPic(id) {
    if (!pics.hasOwnProperty(id)) return;
    urls().revokeObjectURL(pics[id].url);
    delete pics[id];
  }

  // The tab to go back to: the active one, else the first window still there.
  function pickTab() {
    var list = tabs.list();
    var active = tabs.active();
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === active && !list[i].gone) return active;
    }
    for (var j = 0; j < list.length; j++) {
      if (!list[j].gone) return list[j].id;
    }
    return null;
  }

  function columns() {
    return window.innerHeight && window.innerWidth < window.innerHeight ? 2 : 3;
  }

  // Thumbnails as wide as a card, in pixels of the screen.
  function thumbWidth() {
    var width = root.clientWidth || window.innerWidth || 0;
    var card = (width - 12) / columns() - 10;
    return clamp(Math.round(card * (window.devicePixelRatio || 1)), THUMB_MIN, THUMB_MAX);
  }

  function setColumns() {
    var n = columns();
    gridBox.classList.toggle('win-cols-2', n === 2);
    gridBox.classList.toggle('win-cols-3', n === 3);
  }

  // The grid: the window in view stops (the device decodes one thing at a time).
  // With the grid open no tab is in view: every one of them may change.
  function openGrid() {
    if (!controlled) { noControl(); return; }
    stop();
    tabs.view(null); // the active tab stays saved: Chiudi and a reload go back to it
    pending = null;
    setColumns();
    setState('grid');
    if (!notice && !groupsBox.children.length) setNote(TEXTS.loading);
    send({ type: 'win_tabs', ids: tabs.ids(), active: null });
    send({ type: 'win_list', thumbs: thumbWidth() });
  }

  function refreshGrid() {
    if (!controlled) { noControl(); return; }
    if (state !== 'grid') { begin(); return; }
    send({ type: 'win_list', thumbs: thumbWidth() });
  }

  // Cards go away with their thumbnails; a tab with no image yet keeps its own.
  function clearGrid() {
    for (var key in cards) {
      if (!cards.hasOwnProperty(key) || !cards[key].url) continue;
      var c = cards[key];
      if (tabs.has(c.id) && !pics.hasOwnProperty(c.id)) pics[c.id] = { url: c.url, region: whole(), w: c.w, h: c.h };
      else urls().revokeObjectURL(c.url);
    }
    cards = {};
    while (groupsBox.children.length) groupsBox.removeChild(groupsBox.children[0]);
  }

  // Another device has the control: nothing here may be opened until it comes back.
  function noControl() {
    pending = null;
    clearGrid();
    setState('msg');
    setNote(TEXTS.control);
  }

  function problemOf(data) {
    return !data.supported ? TEXTS.unsupported : !data.enabled ? TEXTS.off : !data.permitted ? TEXTS.permission : '';
  }

  function onList(data) {
    var problem = problemOf(data);
    if (problem) {
      pending = null;
      clearGrid();
      setState('msg');
      setNote(problem);
      return;
    }
    var list = data.windows || [];
    tabs.sync(list);
    if (pending === 'first') {
      pending = null;
      var id = tabs.list().length ? pickTab() : null;
      if (id !== null) { openTab(id); return; }
      openGrid();
    }
    if (state === 'grid') renderGrid(list);
    renderTabs();
  }

  // Groups by app, in the order of each app's first window; windows in list order.
  function renderGrid(list) {
    clearGrid();
    var groups = [];
    var byApp = {};
    for (var i = 0; i < list.length; i++) {
      var app = String(list[i].app);
      if (!byApp.hasOwnProperty(app)) {
        byApp[app] = make('div', 'win-group');
        byApp[app].appendChild(make('div', 'win-group-name', app));
        groups.push(byApp[app]);
      }
      byApp[app].appendChild(card(list[i]));
    }
    for (var g = 0; g < groups.length; g++) groupsBox.appendChild(groups[g]);
    setColumns();
    markCards();
    setNote(notice || (list.length ? '' : TEXTS.empty));
  }

  function card(w) {
    var b = make('button', 'win-card');
    b.setAttribute('aria-label', w.title ? w.app + ', ' + w.title : w.app);
    var thumb = make('div', 'win-thumb', String(w.app).charAt(0).toUpperCase());
    thumb.setAttribute('aria-hidden', 'true');
    var app = make('div', 'win-card-app', w.app);
    b.appendChild(thumb);
    b.appendChild(app);
    b.appendChild(make('div', 'win-card-title', w.title || ''));
    b.onclick = function() { pick(w); };
    cards[w.id] = { id: w.id, el: b, thumb: thumb, app: app, check: null, url: null, w: 0, h: 0 };
    return b;
  }

  function pick(w) {
    if (disarm() || state !== 'grid') return;
    if (tabs.add(w) === 'full') markCards();
    else openTab(w.id);
  }

  // Windows in a tab get the accent and ✓; with no room for another tab, say so
  // and dim the windows that are not in a tab.
  function markCards() {
    var full = tabs.ids().length >= tabs.MAX;
    for (var key in cards) {
      if (!cards.hasOwnProperty(key)) continue;
      var c = cards[key];
      var mine = tabs.has(c.id);
      c.el.classList.toggle('win-card-in', mine);
      c.el.classList.toggle('win-card-off', full && !mine);
      if (mine && !c.check) {
        c.check = make('span', 'win-card-check', ' ✓');
        c.app.appendChild(c.check);
      } else if (!mine && c.check) {
        c.app.removeChild(c.check);
        c.check = null;
      }
    }
    headMsg.textContent = full ? TEXTS.full : '';
    setHidden(closeBtn, pickTab() === null);
  }

  function thumbnail(buf) {
    if (state !== 'grid' || buf.byteLength < 14) return;
    var head = new DataView(buf);
    var c = cards[head.getUint32(10)];
    if (!c) return;
    var src = urls().createObjectURL(new Blob([new Uint8Array(buf, 14)], { type: 'image/jpeg' }));
    if (c.url) urls().revokeObjectURL(c.url);
    c.url = src;
    c.w = head.getUint16(4);
    c.h = head.getUint16(6);
    var pic = make('img', 'win-thumb-img');
    pic.setAttribute('alt', '');
    pic.src = src;
    c.thumb.textContent = '';
    c.thumb.appendChild(pic);
  }

  // Another window: the button held on the last one is released, nothing is
  // typed or clicked, and the window is not raised on the computer.
  function openTab(id) {
    clearOffer();
    armed = null;
    clearGrid();
    stop();
    tabs.setActive(id);
    openWindow(id);
    send({ type: 'win_tabs', ids: tabs.ids(), active: id });
  }

  function maxWidth() {
    var width = (host || root).clientWidth || window.innerWidth || 0;
    return Math.min(MAX_WIDTH, Math.round(width * (window.devicePixelRatio || 1)));
  }

  // The last image of the window shows at once, until its first live frame.
  function openWindow(id) {
    var maxw = maxWidth();
    if (!screenMode) { // the reason above the grid is Finestre's own
      notice = '';
      setNote('');
    }
    forgetFrames();
    resetView();
    viewing = id;
    var pic = pics.hasOwnProperty(id) ? pics[id] : null;
    if (pic) {
      shown = pic.region;
      frameW = pic.w;
      frameH = pic.h;
      img.src = pic.url;
    } else {
      shown = whole();
      frameW = frameH = 0;
    }
    setHidden(loadingBox, !!pic);
    setToast('');
    setState('view');
    applyTransform();
    send({ type: 'win_open', id: id, maxw: maxw });
    pushView(true); // only frames of views asked from now on belong to this window
  }

  // Leaves the window: nothing stays pressed on the computer.
  function stop() {
    if (state !== 'view') return;
    releaseTouch();
    send({ type: 'win_close' });
    closeView();
  }

  function closeView() {
    viewing = null;
    setHidden(loadingBox, true);
    releaseTouch();
    endTwo();
    clearTimeout(viewTimer);
    viewTimer = null;
    forgetFrames();
    if (kb.blur) kb.blur();
    floatBox.classList.remove('win-float-top');
    forgetTyped();
    composing = false;
    setToast('');
    setState('grid');
  }

  function forgetFrames() {
    gen++;
    asked = [];
    img.onload = img.onerror = null;
    img.removeAttribute('src');
    if (loadingUrl) urls().revokeObjectURL(loadingUrl);
    loadingUrl = null;
  }

  // A message at the top of the window, over the image: it goes after TOAST_MS
  // or at the next touch on the window; kept, it goes only at a touch or a switch.
  function setToast(text, keep) {
    clearTimeout(toastTimer);
    toastTimer = null;
    if (dropBtn.parentNode === toastBox) dropFor = null; // the offer is replaced
    toastBox.textContent = text;
    setHidden(toastBox, !text);
    if (text && !keep) toastTimer = setTimeout(hideToast, TOAST_MS);
  }

  function hideToast() {
    if (dropBtn.parentNode === toastBox) clearOffer();
    else setToast('');
  }

  // ---- view and image ----

  function resetView() {
    view = { x: 0, y: 0, w: 1, h: 1 };
  }

  function W() { return wrap.clientWidth || 1; }
  function H() {
    var nw = img.naturalWidth || frameW;
    var nh = img.naturalHeight || frameH;
    return nw ? W() * nh / nw : (wrap.clientHeight || 1);
  }

  // The frame on screen shows `shown`: scale and move it so that `view` fills the page.
  function applyTransform() {
    var k = shown.w / view.w;
    var tx = -(view.x - shown.x) / shown.w * W() * k;
    var ty = -(view.y - shown.y) / shown.h * H() * k;
    var value = 'translate(' + tx + 'px,' + ty + 'px) scale(' + k + ')';
    img.style.webkitTransform = value;
    img.style.transform = value;
    zoomBtn.classList.toggle('win-fbtn-off', view.w >= 1);
  }

  function pushView(now) {
    if (viewTimer && !now) return;
    clearTimeout(viewTimer);
    viewTimer = null;
    if (now) sendView(); else viewTimer = setTimeout(sendView, VIEW_MS);
  }

  function sendView() {
    viewTimer = null;
    if (state !== 'view') return;
    seq = (seq + 1) % 65536;
    var region = { x: view.x, y: view.y, w: view.w, h: view.h };
    asked.push({ s: seq, region: region });
    send({ type: 'win_view', x: region.x, y: region.y, w: region.w, h: region.h, s: seq });
  }

  function askedAt(s) {
    for (var i = asked.length - 1; i >= 0; i--) if (asked[i].s === s) return i;
    return -1;
  }

  function frame(buf) {
    if (!buf || buf.byteLength < 10) return;
    var head = new DataView(buf);
    var n = head.getUint32(0);
    if (n === 0) { thumbnail(buf); return; } // live frames count from 1
    if (state !== 'view') return;
    var fw = head.getUint16(4);
    var fh = head.getUint16(6);
    var s = head.getUint16(8);
    if (askedAt(s) < 0) {
      // A frame of the window left behind, or of a view never asked: not shown.
      send({ type: 'win_ack', n: n });
      return;
    }
    var mine = gen;
    var who = viewing;
    var src = urls().createObjectURL(new Blob([new Uint8Array(buf, 10)], { type: 'image/jpeg' }));
    if (loadingUrl) urls().revokeObjectURL(loadingUrl);
    loadingUrl = src;
    img.onload = function() {
      loadingUrl = null;
      if (mine !== gen) { urls().revokeObjectURL(src); return; }
      var at = askedAt(s);
      if (at >= 0) {
        shown = asked[at].region;
        asked.splice(0, at); // older views will not come back
      }
      frameW = fw;
      frameH = fh;
      keepPic(who, { url: src, region: shown, w: fw, h: fh });
      setHidden(loadingBox, true);
      applyTransform();
      send({ type: 'win_ack', n: n });
    };
    img.onerror = function() {
      loadingUrl = null;
      urls().revokeObjectURL(src);
      if (mine === gen) send({ type: 'win_ack', n: n });
    };
    img.src = src;
  }

  function onResize() {
    if (state === 'grid') setColumns();
    if (state !== 'view') return;
    send({ type: 'win_size', maxw: maxWidth() });
    applyTransform();
  }

  // ---- gestures ----

  // A point on screen as a point of the window, from what is on screen right now.
  function norm(cx, cy) {
    var r = img.getBoundingClientRect();
    if (!r.width || !r.height) return null;
    return { x: shown.x + (cx - r.left) / r.width * shown.w, y: shown.y + (cy - r.top) / r.height * shown.h };
  }

  function inside(p) { return p && p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1; }
  function clampPoint(p) { return { x: clamp(p.x, 0, 1), y: clamp(p.y, 0, 1) }; }

  function sendPointer(kind, p, extra) {
    var msg = { type: 'win_input', kind: kind, x: p.x, y: p.y };
    for (var k in extra || {}) msg[k] = extra[k];
    send(msg);
  }

  // Only the fingers on the window count: one resting on the controls is not half a pinch.
  // Not targetTouches: Safari puts there only the fingers that began on the same
  // element, so one on the image and one on the black band below would not pinch.
  function onWindow(t) {
    for (var n = t.target; n; n = n.parentNode) {
      if (n === wrap) return true;
    }
    return false;
  }

  function fingers(ev) {
    var list = [];
    for (var i = 0; i < ev.touches.length; i++) {
      if (onWindow(ev.touches[i])) list.push(ev.touches[i]);
    }
    return list;
  }

  function centre(ev) {
    var f = fingers(ev);
    var a = f[0];
    var b = f[1];
    var r = wrap.getBoundingClientRect();
    var cx = (a.clientX + b.clientX) / 2;
    var cy = (a.clientY + b.clientY) / 2;
    var dx = a.clientX - b.clientX;
    var dy = a.clientY - b.clientY;
    return { x: cx - r.left, y: cy - r.top, cx: cx, cy: cy, d: Math.sqrt(dx * dx + dy * dy) || 1 };
  }

  // On the screen of a Windows computer one finger is a real touch.
  function raw() { return !!screenMode && !!screenMode.touch; }

  function releaseTouch() {
    clearTimeout(holdTimer);
    holdTimer = null;
    if (touch && dragging) sendPointer('up', lastPoint || touch.p);
    touch = null;
    dragging = false;
  }

  function flushScroll(c, force) {
    if (!scrollAcc.x && !scrollAcc.y) return;
    if (!force && now() - lastScroll < SCROLL_MS) return;
    lastScroll = now();
    var p = clampPoint(norm(c.cx, c.cy) || { x: 0.5, y: 0.5 });
    send({ type: 'win_input', kind: 'scroll', x: p.x, y: p.y, nx: clamp(scrollAcc.x, -1, 1), ny: clamp(scrollAcc.y, -1, 1) });
    scrollAcc = { x: 0, y: 0 };
  }

  function onTouchStart(ev) {
    ev.preventDefault();
    if (fingers(ev).length) { // a touch on the window closes what floats over it
      showKeys(false);
      hideToast();
    }
    if (disarm()) { touch = null; return; } // the touch only hides the ✕ of a tab
    if (fingers(ev).length >= 2) {
      releaseTouch();
      if (!two) scrollAcc = { x: 0, y: 0 };
      regrip(ev);
      return;
    }
    if (two) return;
    var t = fingers(ev)[0];
    if (!t) return;
    var p = norm(t.clientX, t.clientY);
    if (!inside(p)) { touch = null; return; }
    touch = { cx: t.clientX, cy: t.clientY, p: p };
    lastPoint = p;
    held = false;
    clearTimeout(holdTimer);
    holdTimer = null;
    if (raw()) { // a real finger on Windows: Windows tells taps from drags
      dragging = false;
      holdTimer = setTimeout(rawDown, PRESS_DELAY); // a second finger in time drops it unsent
      return;
    }
    dragging = false;
    holdTimer = setTimeout(function() {
      holdTimer = null;
      if (touch && !dragging) {
        held = true;
        sendPointer('rclick', touch.p);
      }
    }, HOLD_MS);
  }

  // The held touch goes to Windows, at the point where the finger came down.
  function rawDown() {
    clearTimeout(holdTimer);
    holdTimer = null;
    if (!touch || dragging) return;
    dragging = true;
    sendPointer('down', touch.p);
  }

  function onTouchMove(ev) {
    ev.preventDefault();
    if (two && fingers(ev).length >= 2) {
      pinchOrMove(centre(ev));
      return;
    }
    if (!touch || held || two) return;
    var t = fingers(ev)[0];
    if (!t) return;
    var moved = Math.abs(t.clientX - touch.cx) + Math.abs(t.clientY - touch.cy) > SLOP;
    if (!dragging && raw()) {
      if (!moved) return; // a wobble waits with the touch for a second finger
      rawDown();
    }
    if (!dragging && moved) {
      dragging = true;
      clearTimeout(holdTimer);
      holdTimer = null;
      sendPointer('down', touch.p);
    }
    if (dragging && now() - lastDrag > DRAG_MS) {
      lastDrag = now();
      var p = norm(t.clientX, t.clientY);
      if (!p) return;
      lastPoint = clampPoint(p);
      sendPointer('drag', lastPoint);
    }
  }

  // A new pair of fingers, or a change of the pair, starts the steps afresh;
  // a gesture still undecided starts over, a decided one keeps its kind.
  function regrip(ev) {
    two = centre(ev);
    if (!twoKind) twoStart = two;
  }

  function endTwo() {
    two = null;
    twoStart = null;
    twoKind = null;
  }

  // Zoom or pan, picked once per gesture: undecided, nothing moves. The first
  // decided step goes from where the gesture began, so no part of it is lost.
  function pinchOrMove(c) {
    if (!twoKind) {
      var dx = c.cx - twoStart.cx;
      var dy = c.cy - twoStart.cy;
      if (Math.abs(c.d / twoStart.d - 1) > PINCH_START) twoKind = 'zoom';
      else if (Math.sqrt(dx * dx + dy * dy) > PAN_START) twoKind = 'pan';
      else return;
    }
    step(c);
    two = c;
  }

  // Zoom: the window point under the fingers stays under them. Pan: the zoom
  // stays; past the edges, or without zoom, the move scrolls the window on the
  // computer (not on Windows with real touches).
  function step(c) {
    var scale = twoKind === 'zoom' ? c.d / two.d : 1;
    var zoom = clamp(1 / view.w * scale, 1, MAX_ZOOM);
    var w = zoom >= MAX_ZOOM ? 1 / MAX_ZOOM : 1 / zoom;
    var wx = view.x + two.x / W() * view.w;
    var wy = view.y + two.y / H() * view.h;
    var nx = wx - c.x / W() * w;
    var ny = wy - c.y / H() * w;
    var x = clamp(nx, 0, 1 - w);
    var y = clamp(ny, 0, 1 - w);
    if (twoKind === 'pan' && !raw()) {
      scrollAcc.x += x - nx;
      scrollAcc.y += y - ny;
      flushScroll(c, false);
    }
    view = { x: x, y: y, w: w, h: w };
    applyTransform();
    pushView(false);
  }

  function onTouchEnd(ev) {
    ev.preventDefault();
    if (two) {
      if (fingers(ev).length < 2) {
        var decided = twoKind;
        flushScroll(two, true);
        endTwo();
        if (decided) pushView(true);
      } else {
        regrip(ev); // one of three fingers lifted: the pair may be another
      }
      return;
    }
    if (!touch) return;
    clearTimeout(holdTimer);
    holdTimer = null;
    var t = ev.changedTouches[0];
    if (raw()) rawDown(); // a quick tap: the down it waited for, then the up
    if (dragging) {
      var p = t ? norm(t.clientX, t.clientY) : null;
      sendPointer('up', p ? clampPoint(p) : lastPoint);
    } else if (!held) {
      tap(touch.p);
    }
    touch = null;
    dragging = false;
  }

  function onTouchCancel(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    releaseTouch();
    if (two) {
      var decided = twoKind;
      endTwo();
      if (decided) pushView(true);
    }
  }

  function tap(p) {
    var t = now();
    var near = 0.02 * view.w;
    var clicks = 1;
    if (t - lastTap < DOUBLE_MS && lastTapP && Math.abs(lastTapP.x - p.x) < near && Math.abs(lastTapP.y - p.y) < near) clicks = 2;
    lastTap = clicks === 2 ? 0 : t;
    lastTapP = p;
    sendPointer('tap', p, { clicks: clicks });
  }

  // ---- keyboard ----

  function sendKey(k, cmd) {
    if (state !== 'view') return;
    send({ type: 'win_input', kind: 'key', k: k, cmd: !!cmd });
  }

  function sendText(text) {
    while (text.length) {
      var cut = Math.min(TEXT_MAX, text.length);
      var code = text.charCodeAt(cut - 1);
      if (cut < text.length && code >= 0xD800 && code <= 0xDBFF) cut--; // keep a surrogate pair together
      send({ type: 'win_input', kind: 'text', text: text.slice(0, cut) });
      text = text.slice(cut);
    }
  }

  // The field keeps what was typed and only what changed is sent: backspaces, then the new end.
  // Android keyboards compose each word in the field and rewrite it as it grows; emptying the
  // field under them makes them write the wrong letters. It is emptied when the keyboard
  // closes, or when it grows long between two words.
  function onInput() {
    var now = kb.value;
    var same = 0;
    while (same < now.length && same < kbSent.length && now.charAt(same) === kbSent.charAt(same)) same++;
    var high = same ? kbSent.charCodeAt(same - 1) : 0;
    if (high >= 0xD800 && high <= 0xDBFF) same--; // never split an emoji
    var gone = kbSent.slice(same).replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, '.').length;
    kbSent = now;
    if (!composing && now.length > KB_KEEP) forgetTyped();
    if (state !== 'view') return;
    for (var i = 0; i < gone; i++) sendKey('backspace');
    if (now.length > same) sendText(now.slice(same));
  }

  function forgetTyped() {
    kb.value = '';
    kbSent = '';
  }

  function onKeyDown(ev) {
    var code = ev.keyCode;
    if (code === 8 && !kb.value) { ev.preventDefault(); sendKey('backspace'); }
    else if (code === 13) { ev.preventDefault(); sendKey('enter'); }
    else if (code === 9) { ev.preventDefault(); sendKey('tab'); }
  }

  // ---- what client.js calls ----

  function message(data) {
    if (data.type === 'win_list') {
      // After the control went away an answer is old; with a window chosen meanwhile
      // only the first one still says which tabs are gone.
      if (!controlled) return;
      if (state !== 'view') onList(data);
      else if (pending === 'first' && !problemOf(data)) {
        pending = null;
        tabs.sync(data.windows || []);
        renderTabs();
      }
    } else if (data.type === 'win_mark') {
      tabs.mark(data);
      if (data.state === 'gone' && state === 'view' && data.id === viewing) lost(TEXTS.gone);
      else renderTabs();
    } else if (data.type === 'win_closed' || (data.type === 'win_error' && data.text === TEXTS.gone)) {
      lost(data.text || TEXTS.gone);
    } else if (data.type === 'win_error') {
      if (state === 'view') setToast(data.text || ''); else setNote(data.text || '');
    }
  }

  // The window in view went away: its tab turns grey and stops being in view.
  function lost(text) {
    if (screenMode) { screenLost(text); return; }
    var wasGrid = state === 'grid';
    if (state === 'view') {
      var id = viewing;
      closeView();
      send({ type: 'win_close' }); // the server lets go too, even if it did not notice
      if (text === TEXTS.gone && id !== null) {
        tabs.mark({ id: id, state: 'gone' });
        tabs.setActive(null);
      }
    }
    notice = text;
    setNote(notice);
    if (visible && !wasGrid) openGrid(); // the grid tells the server no tab is in view
    renderTabs();
  }

  // Leaving the page: nothing pressed, no stream, no watching of the tabs.
  function leave() {
    letGo();
    send({ type: 'win_tabs', ids: [], active: null });
  }

  // No stream, nothing pressed, nothing awaited or offered on the page.
  function letGo() {
    stop();
    pending = null;
    clearOffer();
    showKeys(false);
    armed = null;
    pressCancel();
  }

  function show(on) {
    on = !!on;
    if (on === visible) return;
    visible = on;
    if (on) {
      closeScreen(); // the view comes back to the page that owns it
      begin();
    }
    else {
      leave();
      clearGrid();
    }
  }

  // The socket is gone. From a window, the next control reopens its tab; from
  // the grid, the grid is asked again.
  function drop() {
    var lostScreen = closeScreen();
    var wasView = state === 'view';
    stale = true;
    leave();
    if (wasView) setState('msg');
    if (lostScreen) lostScreen.onLost('');
  }

  // A config repeats the control; only one after the socket went asks the grid again.
  function active(on) {
    controlled = !!on;
    var renew = stale;
    stale = false;
    if (!on) {
      var lostScreen = closeScreen();
      stop();
      noControl();
      if (lostScreen) lostScreen.onLost(TEXTS.control);
    } else {
      if (notice === TEXTS.control) notice = ''; // the control is back: that reason is over
      if (!visible || state === 'view') return;
      if (state === 'grid') {
        if (!renew) return; // already watched and listed: the cards must not flash
        send({ type: 'win_tabs', ids: tabs.ids(), active: null });
        send({ type: 'win_list', thumbs: thumbWidth() });
      } else begin();
    }
  }

  // ---- the Touchscreen: the computer's screen in the Mouse page ----

  // The view moves into box and shows the screen like a window, with Esci first.
  function openScreen(box, opts) {
    closeScreen();
    letGo();
    screenMode = opts || {};
    host = box;
    moveView(box);
    viewBox.classList.add('win-view-screen');
    floatBox.insertBefore(exitBtn, floatBox.children[0] || null);
    openWindow(SCREEN_ID);
  }

  // Back to Finestre: nothing stays pressed, no stream. Returns the opts it had.
  function closeScreen() {
    if (!screenMode) return null;
    var opts = screenMode;
    releaseTouch();
    endTwo();
    send({ type: 'win_close' });
    closeView();
    showKeys(false); // the floating box is Finestre's again
    screenMode = null;
    host = null;
    if (exitBtn.parentNode) exitBtn.parentNode.removeChild(exitBtn);
    viewBox.classList.remove('win-view-screen');
    moveView(root);
    renderTabs();
    return opts;
  }

  function moveView(box) {
    if (viewBox.parentNode) viewBox.parentNode.removeChild(viewBox);
    box.appendChild(viewBox);
  }

  // The screen went away (switch off, no permission): client.js falls back.
  function screenLost(text) {
    var opts = closeScreen();
    if (opts && opts.onLost) opts.onLost(text);
  }

  window.TBWin = {
    start: function(fn) { send = fn; build(); },
    show: function(on) { if (root) show(on); },
    message: function(data) { if (root) message(data); },
    frame: function(buf) { if (root) frame(buf); },
    drop: function() { if (root) drop(); },
    active: function(on) { if (root) active(on); },
    screen: {
      open: function(box, opts) { if (root) openScreen(box, opts); },
      close: function() { if (root) closeScreen(); },
      active: function() { return !!screenMode; }
    }
  };
})();
