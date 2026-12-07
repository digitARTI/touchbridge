// Time and organisation: these live entirely on the device. ES5.
(function() {
  var TB = window.TB;
  var DAYS = ['domenica', 'lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato'];
  var MONTHS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto',
    'settembre', 'ottobre', 'novembre', 'dicembre'];

  TB.dateText = function(d) {
    return DAYS[d.getDay()] + ' ' + d.getDate() + ' ' + MONTHS[d.getMonth()] + ' ' + d.getFullYear();
  };

  TB.widget('clock', 'tempo', 'Orologio', function(w) {
    var time = w.quiet(w.big());
    var date = w.text();
    function tick() {
      var d = new Date();
      w.draw({ h: d.getHours(), m: d.getMinutes(), s: d.getSeconds() });
      time.textContent = TB.pad(d.getHours()) + ':' + TB.pad(d.getMinutes()) + ':' + TB.pad(d.getSeconds());
      TB.put(date, TB.dateText(d));
    }
    tick();
    w.refresh(tick, 1000); // no drawing while the Dashboard is out of sight
  });

  // Safari 9 knows no time zones but UTC, so the summer time rules are spelled out.
  // n-th Sunday of a month (n = -1 for the last one), at the given UTC hour.
  // The hour is added afterwards: a negative one must not change which day is counted.
  function sunday(year, month, n, hour) {
    var day;
    if (n < 0) {
      var last = new Date(Date.UTC(year, month + 1, 0));
      day = last.getTime() - last.getUTCDay() * 86400000;
    } else {
      var first = new Date(Date.UTC(year, month, 1));
      day = first.getTime() + ((7 - first.getUTCDay()) % 7 + 7 * (n - 1)) * 86400000;
    }
    return day + hour * 3600000;
  }

  // Hours from UTC of a place at the instant t (milliseconds).
  TB.offset = function(base, rule, t) {
    var y = new Date(t).getUTCFullYear();
    var summer = false;
    if (rule === 'eu') summer = t >= sunday(y, 2, -1, 1) && t < sunday(y, 9, -1, 1);
    if (rule === 'us') summer = t >= sunday(y, 2, 2, 2 - base) && t < sunday(y, 10, 1, 1 - base);
    if (rule === 'au') summer = t >= sunday(y, 9, 1, 2 - base) || t < sunday(y, 3, 1, 2 - base);
    return base + (summer ? 1 : 0);
  };

  TB.CITIES = [
    ['Londra', 0, 'eu'], ['Roma', 1, 'eu'], ['New York', -5, 'us'], ['Los Angeles', -8, 'us'],
    ['San Paolo', -3, ''], ['Dubai', 4, ''], ['Mumbai', 5.5, ''], ['Pechino', 8, ''],
    ['Tokyo', 9, ''], ['Sydney', 10, 'au']
  ];

  TB.widget('world_clock', 'tempo', 'Orologi del mondo', function(w) {
    var lines = TB.CITIES.map(function() { return w.quiet(w.text()); });
    function tick() {
      var now = Date.now();
      var cities = TB.CITIES.map(function(city, n) {
        var d = new Date(now + TB.offset(city[1], city[2], now) * 3600000);
        TB.put(lines[n], city[0] + ': ' + TB.pad(d.getUTCHours()) + ':' + TB.pad(d.getUTCMinutes()));
        return { name: city[0] + ' ' + TB.pad(d.getUTCHours()) + ':' + TB.pad(d.getUTCMinutes()), h: d.getUTCHours(), m: d.getUTCMinutes() };
      });
      w.draw({ cities: cities });
    }
    tick();
    w.refresh(tick, 5000);
  });

  // A countdown that survives page changes and reloads. onEnd is called once.
  function countdown(w, show, onEnd) {
    var end = w.get('end', 0);
    function left() { return end ? Math.max(0, Math.ceil((end - Date.now()) / 1000)) : 0; }
    function tick() {
      if (!end) return;
      var seconds = left();
      show(seconds);
      if (seconds > 0) return;
      end = 0;
      w.set('end', 0);
      onEnd();
    }
    w.every(500, tick);
    // A removed timer is cancelled: it must not ring if the widget comes back.
    w.onRemove(function() { w.set('end', 0); });
    return {
      start: function(seconds) { end = Date.now() + seconds * 1000; w.set('end', end); show(seconds); },
      stop: function() { end = 0; w.set('end', 0); },
      running: function() { return !!end; },
      left: left
    };
  }

  function alarm() {
    [0, 0.4, 0.8, 1.2].forEach(function(delay) { TB.beep(880, 0.3, delay); });
  }

  TB.widget('timer', 'tempo', 'Timer', function(w) {
    var display = w.quiet(w.big('00:00'));
    var minutes = w.input('Minuti', 'number', w.get('minutes', 5));
    function show(s) {
      var total = w.get('minutes', 5) * 60;
      display.textContent = TB.clockText(s);
      w.draw({ left: s, total: total });
      w.lit(s > 0);
    }
    var timer = countdown(w, show, function() {
      w.root.classList.add('is-done');
      alarm();
      w.say('Tempo scaduto');
    });
    var row = w.row();
    w.button('Avvia', function() {
      var m = parseFloat(minutes.value);
      if (!(m > 0 && m <= 1440)) { w.say('Scrivi i minuti, da 1 a 1440'); return; }
      TB.audio();
      w.set('minutes', m);
      w.root.classList.remove('is-done');
      timer.start(Math.round(m * 60));
      w.say('Timer di ' + m + ' minuti avviato');
    }, row);
    w.button('Ferma', function() { timer.stop(); show(0); w.root.classList.remove('is-done'); w.say('Timer fermato'); }, row);
    w.button('Quanto manca', function() {
      w.say(timer.running() ? 'Mancano ' + TB.clockText(timer.left()) : 'Nessun timer in corso');
    }, row);
  });

  TB.widget('stopwatch', 'tempo', 'Cronometro', function(w) {
    var display = w.quiet(w.big('00:00.0'));
    var from = 0;
    var total = 0;
    function elapsed() { return total + (from ? Date.now() - from : 0); }
    function text() {
      var ms = elapsed();
      return TB.clockText(Math.floor(ms / 1000)) + '.' + Math.floor(ms % 1000 / 100);
    }
    var row = w.row();
    var laps;
    w.button('Avvia o ferma', function() {
      if (from) { total = elapsed(); from = 0; w.say('Fermo a ' + text()); }
      else { from = Date.now(); w.say('Partito'); }
      show();
    }, row);
    w.button('Giro', function() { w.line(laps, text()); w.say('Giro ' + text()); }, row);
    w.button('Azzera', function() { from = total = 0; show(); TB.clear(laps); w.say('Azzerato'); }, row);
    laps = w.list();
    function show() {
      display.textContent = text();
      w.draw({ text: display.textContent });
      w.lit(from);
    }
    w.every(100, function() { if (from) show(); });
  });

  TB.widget('pomodoro', 'tempo', 'Pomodoro', function(w) {
    var phase = w.text();
    var display = w.quiet(w.big('25:00'));
    var working = w.get('working', true);
    function show(text) {
      display.textContent = text;
      w.draw({ text: text, working: working });
      w.root.classList.toggle('is-break', !working);
    }
    function name() { return working ? 'Lavoro, 25 minuti' : 'Pausa, 5 minuti'; }
    var timer = countdown(w, function(s) { show(TB.clockText(s)); }, function() {
      working = !working;
      w.set('working', working);
      phase.textContent = name();
      show(working ? '25:00' : '05:00');
      alarm();
      w.say(working ? 'Pausa finita' : 'Lavoro finito, fai una pausa');
    });
    phase.textContent = name();
    show(working ? '25:00' : '05:00');
    var row = w.row();
    w.button('Avvia', function() { TB.audio(); timer.start(working ? 1500 : 300); w.say(name() + ' avviato'); }, row);
    w.button('Ferma', function() { timer.stop(); w.say('Fermato'); }, row);
  });

  TB.daysUntil = function(text, now) {
    var m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(text);
    if (!m) return null;
    var today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.round((Date.UTC(+m[1], m[2] - 1, +m[3]) - today) / 86400000);
  };

  TB.widget('countdown', 'tempo', 'Giorni mancanti', function(w) {
    var result = w.big();
    var label = w.input('Cosa aspetti', 'text', w.get('label', ''));
    var date = w.input('Data', 'date', w.get('date', ''));
    function show() {
      var days = TB.daysUntil(date.value, new Date());
      var what = label.value || 'la data';
      w.draw({ days: days });
      if (days === null) result.textContent = 'Scegli una data';
      else if (days === 0) result.textContent = 'È oggi: ' + what;
      else if (days > 0) result.textContent = days + (days === 1 ? ' giorno a ' : ' giorni a ') + what;
      else result.textContent = -days + ' giorni da ' + what;
    }
    label.onchange = date.onchange = function() { w.set('label', label.value); w.set('date', date.value); show(); };
    show();
    w.refresh(show);
  });

  TB.widget('notes', 'tempo', 'Note veloci', function(w) {
    var area = w.area('Appunti', w.get('text', ''));
    area.oninput = area.onchange = function() { w.set('text', area.value); };
  });

  TB.widget('todo', 'tempo', 'Cose da fare', function(w) {
    var items = w.get('items', []);
    var input = w.input('Nuova voce', 'text');
    var list;
    function show(item) {
      var line = w.line(list, '');
      var text = line.firstChild;
      var done = w.button('Fatta', function() { item.done = !item.done; w.set('items', items); mark(); }, line,
        'Fatta: ' + item.text);
      done.classList.add('check');
      w.button('Elimina', function() {
        items.splice(items.indexOf(item), 1);
        w.set('items', items);
        list.removeChild(line);
        w.say('Eliminata');
      }, line, 'Elimina: ' + item.text);
      function mark() {
        TB.put(text, item.text);
        line.classList.toggle('is-done', !!item.done);
        w.pressed(done, !!item.done);
      }
      mark();
    }
    function add() {
      if (!input.value) return;
      var item = { text: input.value, done: false };
      items.push(item);
      w.set('items', items);
      input.value = '';
      show(item);
      w.say('Aggiunta');
    }
    w.button('Aggiungi', add);
    input.onkeydown = function(ev) { if (ev.keyCode === 13) add(); };
    list = w.list();
    items.forEach(show);
  });

  // A small parser instead of eval: + - * / and brackets, with the Italian comma.
  TB.calculate = function(text) {
    var src = String(text).replace(/\s/g, '').replace(/,/g, '.').replace(/[x×]/g, '*').replace(/[:÷]/g, '/');
    var at = 0;
    function peek() { return src.charAt(at); }
    function number() {
      if (peek() === '-') { at++; return -number(); }
      if (peek() === '+') { at++; return number(); }
      if (peek() === '(') {
        at++;
        var inside = sum();
        if (peek() !== ')') return NaN;
        at++;
        return inside;
      }
      var m = /^(\d+(\.\d*)?|\.\d+)/.exec(src.slice(at));
      if (!m) return NaN;
      at += m[0].length;
      return parseFloat(m[0]);
    }
    function product() {
      var value = number();
      while (peek() === '*' || peek() === '/') {
        var op = src.charAt(at++);
        var other = number();
        value = op === '*' ? value * other : value / other;
      }
      return value;
    }
    function sum() {
      var value = product();
      while (peek() === '+' || peek() === '-') {
        var op = src.charAt(at++);
        var other = product();
        value = op === '+' ? value + other : value - other;
      }
      return value;
    }
    var result = sum();
    if (at !== src.length || !isFinite(result)) return null;
    return Math.round(result * 1e10) / 1e10;
  };

  TB.number = function(n) { return String(n).replace('.', ','); };

  TB.widget('calculator', 'tempo', 'Calcolatrice', function(w) {
    var input = w.input('Operazione, per esempio 12,5 x (3 + 1)', 'text');
    var result = w.quiet(w.big());
    function run() {
      var value = TB.calculate(input.value);
      result.textContent = value === null ? 'Operazione non valida' : TB.number(value);
      w.draw({ text: value === null ? 'Err' : TB.number(value) });
      w.speak(result.textContent);
    }
    var row = w.row();
    ['+', '-', 'x', ':', '(', ')'].forEach(function(sign) {
      var spoken = { '+': 'più', '-': 'meno', 'x': 'per', ':': 'diviso', '(': 'aperta parentesi', ')': 'chiusa parentesi' };
      w.button(sign, function() { input.value += sign; }, row, spoken[sign]).classList.add('cap');
    });
    w.button('Calcola', run);
    input.onkeydown = function(ev) { if (ev.keyCode === 13) run(); };
  });
})();
