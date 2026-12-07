// One client for every browser, written in ES5 so Safari on iOS 9 can run it.
(function() {
  var qs = function(sel) { return document.querySelector(sel); };
  var pairScreen = qs('#pair-screen');
  var controlScreen = qs('#control-screen');
  var tokenInput = qs('#token-input');
  var pairBtn = qs('#pair-btn');
  var pairError = qs('#pair-error');
  var pairStatus = qs('#pair-status');
  var connDot = qs('#conn-dot');
  var connText = qs('#conn-text');
  var tabPad = qs('#tab-touchpad');
  var tabScreen = qs('#tab-touchscreen');
  var touchArea = qs('#touch-area');
  var overlay = qs('#overlay');
  var pointerDot = qs('#pointer-dot');
  var calibrateBtn = qs('#calibrate');
  var dragToggle = qs('#drag-toggle');
  var msg = qs('#msg');
  var controlBar = qs('#control-bar');
  var pages = qs('#pages');
  var track = qs('#track');
  var pageName = qs('#page-name');
  var modeTabs = qs('#mode-tabs');
  var dots = document.querySelectorAll('[data-page]');
  var keyMic = qs('#key-mic');
  var keyMute = qs('#key-mute');
  var micLabel = qs('#mic-label');
  var keysMsg = qs('#keys-msg');

  var TAP_SLOP = 10;    // px a finger may wobble and still count as a tap
  var TAP_MS = 250;
  var PRESS_DELAY = 80; // lets a second finger arrive before a touchscreen press
  var PAGES = ['Mouse', 'Tasti', 'Widget', 'Dashboard'];
  var widgets = window.TB; // the catalogue and Dashboard, from widgets*.js

  var deviceId = 'd' + Math.random().toString(36).slice(2);
  var ws;
  var reconnectTimer = null;
  var clientId = null;
  var mode = 'touchpad';
  var dragLock = false;
  var gesture = null;
  var pressTimer = null;
  var lastSend = 0;
  var calStep = 0;
  var calPoints = [];
  var calibrating = false;
  var page = 0;
  var swipe = null;
  var settleTimer = null;
  var synced = false; // the computer's Dashboard was asked on this connection
  var lastAction = null;

  // A key saved after the first pairing spares typing the code again.
  var storage = {
    get: function() { try { return window.localStorage.getItem('deviceKey') || ''; } catch (e) { return ''; } },
    set: function(key) { try { window.localStorage.setItem('deviceKey', key); } catch (e) {} },
    clear: function() { try { window.localStorage.removeItem('deviceKey'); } catch (e) {} }
  };
  var deviceKey = storage.get();
  var checkingKey = false;
  var askedToRemember = false;

  var token = (function() {
    var m = /token=([^&#]+)/.exec(window.location.search);
    return m ? decodeURIComponent(m[1]) : '';
  })();

  // ---- screens and status ----

  function setHidden(el, hidden) { el.classList.toggle('hidden', hidden); }

  function showScreen(paired) {
    setHidden(pairScreen, paired);
    setHidden(controlScreen, !paired);
  }

  // A toggle shows it by colour and tells VoiceOver with aria-pressed.
  function setPressed(el, on, className) {
    el.classList.toggle(className || 'is-on', on);
    el.setAttribute('aria-pressed', on ? 'true' : 'false');
  }

  function setStatus(state, text) {
    connDot.className = 'dot dot-' + state;
    connText.textContent = text;
  }

  function showOverlayText(text) {
    calibrating = false;
    overlay.textContent = text;
    setHidden(overlay, false);
  }

  // ---- connection ----

  function connect() {
    clearTimeout(reconnectTimer);
    askedToRemember = false;
    synced = false;
    checkingKey = !!deviceKey;
    ws = new WebSocket('ws://' + location.host + '/ws' + (token && !deviceKey ? '?token=' + encodeURIComponent(token) : ''));
    ws.onopen = function() {
      pairStatus.textContent = '';
      if (deviceKey) send({ type: 'auth', key: deviceKey });
      send({
        type: 'hello',
        device_id: deviceId,
        screen_w: window.innerWidth,
        screen_h: window.innerHeight,
        dpr: window.devicePixelRatio || 1,
        ua: navigator.userAgent
      });
    };
    ws.onclose = function() {
      resetDrag();
      cancelPress();
      gesture = null;
      if (widgets) widgets.drop();
      setStatus('off', 'Scollegato');
      showOverlayText('Riconnessione...');
      pairStatus.textContent = 'Computer non raggiungibile, riprovo...';
      reconnectTimer = setTimeout(connect, 2000);
    };
    ws.onmessage = function(ev) { handleMessage(ev.data); };
  }

  function handleMessage(raw) {
    var data;
    try { data = JSON.parse(raw); } catch (e) { return; }
    if (data.type === 'ping') {
      send({ type: 'pong', id: data.id, t0: data.t0 });
    } else if (data.type === 'remember') {
      deviceKey = data.key;
      storage.set(deviceKey);
    } else if (data.type === 'auth') {
      checkingKey = false;
      if (!data.ok) {
        deviceKey = token = '';
        storage.clear();
        tokenInput.value = '';
        showScreen(false);
      }
    } else if (data.type === 'dashboard') {
      if (widgets) widgets.restore(data.saved);
    } else if (data.type === 'dashboard_changed') {
      if (widgets) widgets.update(data.values);
    } else if (data.type === 'widget') {
      if (widgets) widgets.reply(data);
    } else if (data.type === 'state') {
      showState(data);
    } else if (data.type === 'config') {
      clientId = data.client_id;
      if (widgets) widgets.config(!!data.widgets);
      for (var app in data.apps || {}) qs('#label-' + app).textContent = data.apps[app];
      var paired = data.paired || !data.token_required;
      if (checkingKey && !paired) return; // the answer about the key is still coming
      if (data.paired && data.token_required && !deviceKey && !askedToRemember) {
        askedToRemember = true;
        send({ type: 'remember' });
      }
      showScreen(paired);
      // The code must not stay in the history or in a Home screen icon.
      if (paired && token && window.history && window.history.replaceState) {
        window.history.replaceState(null, '', window.location.pathname);
      }
      if (!paired) {
        // Forgotten or never paired: after the code, remember and sync again.
        askedToRemember = synced = false;
        if (widgets) widgets.drop();
      }
      if (paired && widgets && !synced) { synced = true; widgets.sync(); }
      if (!calibrating) setHidden(overlay, true);
      pairError.textContent = '';
      if (!paired && token) {
        // The server makes a new code at every start: ask for it from a clean field.
        token = '';
        tokenInput.value = '';
        pairError.textContent = 'Il codice è cambiato: scrivi quello nuovo';
      }
      if (data.active) {
        setStatus('on', 'Collegato');
        if (page === 1) sendAction('refresh');
        if (widgets) widgets.show(page === 3);
      } else {
        resetDrag();
        setStatus('warn', 'Un altro dispositivo ha il controllo');
      }
    }
  }

  function send(obj) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    try { ws.send(JSON.stringify(obj)); } catch (e) { return false; }
    return true;
  }

  function xhrPost(url, obj, cb) {
    var xhr = new XMLHttpRequest();
    xhr.open('POST', url, true);
    xhr.setRequestHeader('Content-Type', 'application/json');
    xhr.onreadystatechange = function() {
      if (xhr.readyState !== 4) return;
      var ok = false;
      try { ok = JSON.parse(xhr.responseText).ok === true; } catch (e) {}
      cb(ok);
    };
    xhr.send(JSON.stringify(obj));
  }

  function pair() {
    var code = tokenInput.value.replace(/\s/g, '').toUpperCase();
    tokenInput.value = code;
    if (!code) { pairError.textContent = 'Scrivi il codice'; return; }
    if (!clientId) return;
    pairError.textContent = '';
    xhrPost('/api/pair', { client_id: clientId, token: code }, function(ok) {
      if (!ok) { pairError.textContent = 'Codice errato'; return; }
      token = code;
      tokenInput.blur();
      showScreen(true);
    });
  }

  // ---- mouse ----

  function sendButton(button, action) {
    send({ type: 'buttons', button: button, action: action, ts: now() });
  }

  function toggleDrag() {
    dragLock = !dragLock;
    setPressed(dragToggle, dragLock);
    sendButton('left', dragLock ? 'down' : 'up');
  }

  // The server releases held buttons itself: only the page needs resetting.
  function resetDrag() {
    dragLock = false;
    setPressed(dragToggle, false);
  }

  function setMode(next) {
    dropGesture();
    mode = next;
    setPressed(tabPad, mode === 'touchpad');
    setPressed(tabScreen, mode === 'touchscreen');
    setHidden(calibrateBtn, mode !== 'touchscreen');
    calibrating = false;
    setHidden(overlay, true);
    setHidden(pointerDot, true);
    msg.textContent = '';
  }

  // ---- gestures ----

  function now() { return Date.now() / 1000; }
  function point(t) { return { x: t.clientX, y: t.clientY }; }
  function normX(px) { return (px - touchArea.getBoundingClientRect().left) / touchArea.clientWidth; }
  function normY(px) { return (px - touchArea.getBoundingClientRect().top) / touchArea.clientHeight; }

  function sendAbsolute(p, action) {
    send({ type: 'touch', mode: 'touchscreen', x: normX(p.x), y: normY(p.y), action: action, ts: now() });
  }

  function cancelPress() {
    clearTimeout(pressTimer);
    pressTimer = null;
  }

  function press() {
    cancelPress();
    if (!gesture || gesture.multi || gesture.pressed) return;
    gesture.pressed = true;
    sendAbsolute(gesture.start, dragLock ? 'move' : 'down');
  }

  function release() {
    if (gesture && gesture.pressed && !dragLock) {
      send({ type: 'touch', mode: 'touchscreen', x: null, y: null, action: 'up', ts: now() });
    }
  }

  function onTouchStart(ev) {
    ev.preventDefault();
    if (calibrating) return;
    var p = point(ev.targetTouches[0]);
    if (!gesture) {
      gesture = { start: p, last: p, at: Date.now(), moved: false, multi: false, pressed: false };
      spawnRipple(p);
    }
    if (ev.targetTouches.length >= 2) {
      cancelPress();
      release();
      gesture.pressed = false;
      gesture.multi = true;
      gesture.last = p;
    } else if (mode === 'touchscreen') {
      if (dragLock) press(); else pressTimer = setTimeout(press, PRESS_DELAY);
    }
  }

  function onTouchMove(ev) {
    ev.preventDefault();
    if (calibrating || !gesture || !ev.targetTouches[0]) return;
    var p = point(ev.targetTouches[0]);
    if (Math.abs(p.x - gesture.start.x) > TAP_SLOP || Math.abs(p.y - gesture.start.y) > TAP_SLOP) gesture.moved = true;
    if (Date.now() - lastSend < 16) return; // ~60Hz; the delta adds up until the next send
    var dx = p.x - gesture.last.x;
    var dy = p.y - gesture.last.y;

    if (gesture.multi) {
      // After a scroll, a finger left on the pad must not move the cursor.
      if (ev.targetTouches.length < 2) return;
      send({ type: 'scroll', dx: dx, dy: dy, ts: now() });
    } else if (mode === 'touchpad') {
      if (!gesture.moved) return;
      send({ type: 'touch', mode: mode, dx: dx, dy: dy, ts: now() });
    } else {
      press();
      sendAbsolute(p, 'move');
      updatePointer(p);
    }
    gesture.last = p;
    lastSend = Date.now();
  }

  function onTouchEnd(ev) {
    ev.preventDefault();
    if (calibrating) { calibrationTap(ev.changedTouches[0]); return; }
    if (!gesture || ev.targetTouches.length > 0) return; // wait until every finger is up
    if (!gesture.multi) {
      if (mode === 'touchscreen') {
        press();
        release();
      } else if (!gesture.moved && !dragLock && Date.now() - gesture.at < TAP_MS) {
        sendButton('left', 'click');
      }
    }
    cancelPress();
    gesture = null;
  }

  // Forget the current touch, releasing whatever it had pressed.
  function dropGesture() {
    cancelPress();
    release();
    gesture = null;
  }

  function spawnRipple(p) {
    var rect = touchArea.getBoundingClientRect();
    var r = document.createElement('span');
    r.className = 'ripple';
    r.style.left = (p.x - rect.left) + 'px';
    r.style.top = (p.y - rect.top) + 'px';
    touchArea.appendChild(r);
    setTimeout(function() { if (r.parentNode) r.parentNode.removeChild(r); }, 500);
  }

  function updatePointer(p) {
    var rect = touchArea.getBoundingClientRect();
    setHidden(pointerDot, false);
    pointerDot.style.left = (p.x - rect.left) + 'px';
    pointerDot.style.top = (p.y - rect.top) + 'px';
  }

  // ---- calibration ----

  function calPos() {
    return [[8, 8], [92, 8], [92, 92], [8, 92]][calStep];
  }

  function showTarget() {
    var pos = calPos();
    overlay.innerHTML = '<div class="cal-box">' +
      '<div class="cal-text">Tocca il bersaglio ' + (calStep + 1) + ' di 4</div>' +
      '<div class="cal-target" style="left:' + pos[0] + '%; top:' + pos[1] + '%"></div>' +
      '</div>';
    setHidden(overlay, false);
  }

  function startCalibration() {
    dropGesture();
    calStep = 0;
    calPoints = [];
    calibrating = true;
    msg.textContent = '';
    showTarget();
  }

  function calibrationTap(t) {
    var pos = calPos();
    calPoints.push({ u: normX(t.clientX), v: normY(t.clientY), tx: pos[0] / 100, ty: pos[1] / 100 });
    calStep++;
    if (calStep < 4) { showTarget(); return; }
    calibrating = false;
    setHidden(overlay, true);
    xhrPost('/api/calibration', { client_id: clientId, pairs: calPoints }, function(ok) {
      msg.textContent = ok ? 'Calibrazione salvata' : 'Calibrazione non riuscita';
    });
  }

  // ---- keys ----

  function sendAction(name) {
    lastAction = name;
    keysMsg.textContent = ''; // so VoiceOver reads the answer even if it repeats
    send({ type: 'action', name: name });
  }

  // What to say once the computer has done the last key.
  function answer(state) {
    if (lastAction === 'mic') return state.mic_muted ? 'Microfono spento' : 'Microfono acceso';
    if (lastAction && lastAction !== 'refresh' && !/^(volume_|mute)/.test(lastAction)) return 'Fatto';
    if (state.muted) return 'Audio muto';
    return typeof state.volume === 'number' ? 'Volume ' + state.volume + '%' : '';
  }

  function showState(state) {
    keysMsg.textContent = state.error || '';
    if (state.error) return;
    keysMsg.textContent = answer(state);
    setPressed(keyMute, state.muted);
    keyMic.classList.toggle('is-alert', state.mic_muted);
    micLabel.textContent = state.mic_muted ? 'Microfono spento' : 'Microfono acceso';
  }

  // Keys fire on release, unless the finger travelled: that is a page swipe.
  function wireKey(el) {
    var from = null;
    var name = el.getAttribute('data-action');
    el.addEventListener('touchstart', function(ev) { from = point(ev.changedTouches[0]); }, false);
    el.addEventListener('touchend', function(ev) {
      var to = point(ev.changedTouches[0]);
      if (from && Math.abs(to.x - from.x) <= 2 * TAP_SLOP && Math.abs(to.y - from.y) <= 2 * TAP_SLOP) {
        ev.preventDefault(); // no second, synthetic click
        sendAction(name);
      }
      from = null;
    }, false);
    el.onclick = function() { sendAction(name); };
  }

  // ---- pages ----

  function setTrack(value) {
    track.style.webkitTransform = value;
    track.style.transform = value;
  }

  // Pages out of sight are not painted: their layers would fill an old iPad's memory.
  function paintPages(only) {
    PAGES.forEach(function(_, n) { qs('#slide-' + n).classList.toggle('is-away', only !== undefined && n !== only); });
  }

  function goTo(next) {
    next = Math.max(0, Math.min(PAGES.length - 1, next));
    clearTimeout(settleTimer);
    paintPages(); // both ends of the slide must be visible while it moves
    settleTimer = setTimeout(function() { paintPages(next); }, 300);
    if (next === 2 && widgets) widgets.catalogue();
    if (page === 0 && next !== 0) {
      // Nothing may stay pressed on a surface that is no longer visible.
      dropGesture();
      if (dragLock) toggleDrag();
      if (calibrating) { calibrating = false; setHidden(overlay, true); }
    }
    if (next === 1 && page !== 1) sendAction('refresh');
    page = next;
    if (widgets) widgets.show(page === 3);
    pageName.textContent = PAGES[page];
    Array.prototype.forEach.call(dots, function(dot, n) {
      dot.classList.toggle('is-on', n === page);
      if (n === page) dot.setAttribute('aria-current', 'page'); else dot.removeAttribute('aria-current');
    });
    // The other pages are only slid out of view: VoiceOver would still read them.
    PAGES.forEach(function(_, n) { qs('#slide-' + n).setAttribute('aria-hidden', n === page ? 'false' : 'true'); });
    modeTabs.classList.toggle('invisible', page !== 0);
    track.classList.remove('is-dragging');
    setTrack('translate3d(' + (page ? -page * 100 / PAGES.length : 0) + '%,0,0)'); // percent survives rotation
  }

  function swipeStart(ev) {
    // A finger on a slider or in a text field is editing, not turning the page.
    if (ev.touches.length !== 1 || /^(INPUT|TEXTAREA|SELECT)$/.test((ev.target || {}).nodeName)) {
      if (swipe && swipe.moving) swipeCancel();
      swipe = null;
      return;
    }
    var t = ev.touches[0];
    swipe = { x: t.clientX, y: t.clientY, at: Date.now(), dx: 0, moving: false };
  }

  function swipeMove(ev) {
    var scrolls = page >= 2; // Widget and Dashboard are long lists
    if (!scrolls) ev.preventDefault();
    if (!swipe) return;
    var dx = ev.touches[0].clientX - swipe.x;
    var dy = ev.touches[0].clientY - swipe.y;
    if (!swipe.moving) {
      // Up and down on a long list belongs to the list.
      if (scrolls && Math.abs(dy) > Math.max(TAP_SLOP, Math.abs(dx))) { swipe = null; return; }
      if (Math.abs(dx) <= TAP_SLOP || Math.abs(dx) <= Math.abs(dy)) return;
      swipe.moving = true;
      track.classList.add('is-dragging');
      clearTimeout(settleTimer);
      paintPages();
      if (widgets && (page === 1 || page === 3)) widgets.catalogue(); // it is about to slide in
    }
    ev.preventDefault();
    swipe.dx = dx;
    var past = (page === 0 && dx > 0) || (page === PAGES.length - 1 && dx < 0);
    setTrack('translate3d(' + (-page * pages.clientWidth + (past ? dx / 3 : dx)) + 'px,0,0)');
  }

  function swipeEnd() {
    if (!swipe || !swipe.moving) { swipe = null; return; }
    var far = Math.abs(swipe.dx) > pages.clientWidth / 4;
    var flick = Math.abs(swipe.dx) > 60 && Date.now() - swipe.at < 300;
    var step = (far || flick) ? (swipe.dx < 0 ? 1 : -1) : 0;
    swipe = null;
    goTo(page + step);
  }

  function swipeCancel() {
    swipe = null;
    goTo(page);
  }

  // On the mouse page only the bar swipes: the surface below belongs to the cursor.
  function watchSwipes(el, allowed) {
    el.addEventListener('touchstart', function(ev) { if (allowed()) swipeStart(ev); }, false);
    el.addEventListener('touchmove', function(ev) { if (allowed()) swipeMove(ev); }, false);
    el.addEventListener('touchend', function() { if (allowed()) swipeEnd(); }, false);
    el.addEventListener('touchcancel', function() { if (allowed()) swipeCancel(); }, false);
  }

  // ---- wiring ----

  touchArea.addEventListener('touchstart', onTouchStart, false);
  touchArea.addEventListener('touchmove', onTouchMove, false);
  touchArea.addEventListener('touchend', onTouchEnd, false);
  touchArea.addEventListener('touchcancel', dropGesture, false);

  Array.prototype.forEach.call(document.querySelectorAll('[data-action]'), wireKey);
  watchSwipes(controlBar, function() { return true; });
  watchSwipes(pages, function() { return page !== 0; });
  Array.prototype.forEach.call(dots, function(dot) {
    dot.onclick = function() { goTo(Number(dot.getAttribute('data-page'))); };
  });

  pairBtn.onclick = pair;
  tokenInput.onkeydown = function(ev) { if (ev.keyCode === 13) pair(); };
  tabPad.onclick = function() { setMode('touchpad'); };
  tabScreen.onclick = function() { setMode('touchscreen'); };
  calibrateBtn.onclick = startCalibration;
  dragToggle.onclick = toggleDrag;
  Array.prototype.forEach.call(document.querySelectorAll('[data-btn]'), function(btn) {
    btn.onclick = function() {
      if (dragLock) toggleDrag();
      sendButton(btn.getAttribute('data-btn'), 'click');
    };
  });

  // A sleeping iPad drops the socket: reconnect as soon as it is visible again.
  document.addEventListener('visibilitychange', function() {
    if (!document.hidden && ws.readyState === WebSocket.CLOSED) connect();
  });

  if (widgets) widgets.start(send);
  setMode('touchpad');
  resetDrag();
  setPressed(keyMute, false);
  goTo(0);
  if (token) tokenInput.value = token;
  if (deviceKey) showScreen(true);
  connect();
})();
