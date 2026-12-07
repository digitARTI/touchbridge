// Utilities and leisure: these live entirely on the device. ES5.
(function() {
  var TB = window.TB;

  // Easter Sunday (Gregorian computus) as [month, day].
  TB.easter = function(year) {
    var a = year % 19, b = Math.floor(year / 100), c = year % 100;
    var d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25);
    var g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
    var i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7;
    var m = Math.floor((a + 11 * h + 22 * l) / 451);
    var month = Math.floor((h + l - 7 * m + 114) / 31);
    return [month, ((h + l - 7 * m + 114) % 31) + 1];
  };

  var FIXED = {
    '1-1': 'Capodanno (festivo)', '1-6': 'Epifania (festivo)', '1-27': 'Giorno della memoria',
    '2-14': 'San Valentino', '3-8': 'Giornata della donna', '3-19': 'Festa del papà',
    '3-21': 'Primo giorno di primavera', '4-22': 'Giornata della Terra',
    '4-25': 'Festa della Liberazione (festivo)', '5-1': 'Festa del lavoro (festivo)',
    '6-2': 'Festa della Repubblica (festivo)', '6-21': 'Inizio dell’estate',
    '8-15': 'Ferragosto (festivo)', '10-2': 'Festa dei nonni', '10-4': 'San Francesco',
    '10-31': 'Halloween', '11-1': 'Ognissanti (festivo)', '11-2': 'Commemorazione dei defunti',
    '12-3': 'Giornata delle persone con disabilità', '12-6': 'San Nicola', '12-7': 'Sant’Ambrogio',
    '12-8': 'Immacolata (festivo)', '12-13': 'Santa Lucia', '12-24': 'Vigilia di Natale',
    '12-25': 'Natale (festivo)', '12-26': 'Santo Stefano (festivo)', '12-31': 'San Silvestro'
  };

  // What is celebrated on a day.
  TB.holidays = function(d) {
    var found = [];
    var fixed = FIXED[(d.getMonth() + 1) + '-' + d.getDate()];
    if (fixed) found.push(fixed);
    var easter = TB.easter(d.getFullYear());
    var after = Math.round((Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) -
      Date.UTC(d.getFullYear(), easter[0] - 1, easter[1])) / 86400000);
    if (after === 0) found.push('Pasqua (festivo)');
    if (after === 1) found.push('Lunedì dell’Angelo (festivo)');
    if (after === -47) found.push('Martedì grasso');
    return found;
  };

  TB.widget('holidays', 'mondo', 'Ricorrenze', function(w) {
    var today = w.text();
    var next = w.text();
    function show() {
      var now = new Date();
      var found = TB.holidays(now);
      w.draw({ month: now.getMonth(), day: now.getDate() });
      TB.put(today, found.length ? 'Oggi: ' + found.join(', ') : 'Oggi nessuna ricorrenza');
      for (var n = 1; n <= 366; n++) {
        var d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + n);
        var coming = TB.holidays(d);
        if (coming.length) {
          TB.put(next, 'Prossima: ' + coming.join(', ') + ', ' + TB.dateText(d));
          break;
        }
      }
    }
    show();
    w.refresh(show);
  });

  // Looping noise: white as is, pink and brown filtered to be softer.
  function noise(context, kind) {
    var length = context.sampleRate * 4;
    var buffer = context.createBuffer(1, length, context.sampleRate);
    var data = buffer.getChannelData(0);
    var last = 0, b0 = 0, b1 = 0, b2 = 0;
    for (var i = 0; i < length; i++) {
      var white = Math.random() * 2 - 1;
      if (kind === 'pink') {
        b0 = 0.99765 * b0 + white * 0.099046;
        b1 = 0.963 * b1 + white * 0.2965164;
        b2 = 0.57 * b2 + white * 1.0526913;
        data[i] = (b0 + b1 + b2 + white * 0.1848) * 0.12;
      } else if (kind === 'brown') {
        last = (last + 0.02 * white) / 1.02;
        data[i] = last * 3.5;
      } else {
        data[i] = white * 0.35;
      }
    }
    var source = context.createBufferSource();
    source.buffer = buffer;
    source.loop = true;
    source.connect(context.destination);
    return source;
  }

  TB.widget('noise', 'mondo', 'Suoni rilassanti', function(w) {
    var source = null;
    var buttons = {};
    function stop() {
      if (source) source.stop(0);
      source = null;
      Object.keys(buttons).forEach(function(k) { w.pressed(buttons[k], false); });
      w.lit(false);
    }
    var row = w.row();
    [['white', 'Fruscio'], ['pink', 'Pioggia'], ['brown', 'Mare grosso']].forEach(function(kind) {
      buttons[kind[0]] = w.button(kind[1], function(button) {
        var context = TB.audio();
        if (!context) { w.say('Questo dispositivo non riproduce suoni'); return; }
        stop();
        source = noise(context, kind[0]);
        source.start(0);
        w.pressed(button, true);
        w.lit(true);
      }, row);
      buttons[kind[0]].classList.add('pad');
      w.pressed(buttons[kind[0]], false);
    });
    w.button('Silenzio', stop, row);
    w.onRemove(stop);
  });

  var UNITS = {
    'Lunghezza': { 'metri': 1, 'chilometri': 1000, 'centimetri': 0.01, 'miglia': 1609.344, 'piedi': 0.3048, 'pollici': 0.0254 },
    'Peso': { 'chili': 1, 'grammi': 0.001, 'libbre': 0.45359237, 'once': 0.028349523125 },
    'Volume': { 'litri': 1, 'millilitri': 0.001, 'galloni USA': 3.785411784, 'tazze': 0.24, 'cucchiai': 0.015 },
    'Velocità': { 'km/h': 1, 'm/s': 3.6, 'miglia/h': 1.609344, 'nodi': 1.852 },
    'Temperatura': { 'Celsius': 1, 'Fahrenheit': 1, 'Kelvin': 1 }
  };

  TB.convert = function(kind, value, from, to) {
    var result;
    if (kind === 'Temperatura') {
      var c = from === 'Fahrenheit' ? (value - 32) / 1.8 : from === 'Kelvin' ? value - 273.15 : value;
      result = to === 'Fahrenheit' ? c * 1.8 + 32 : to === 'Kelvin' ? c + 273.15 : c;
    } else {
      result = value * UNITS[kind][from] / UNITS[kind][to];
    }
    return Math.round(result * 10000) / 10000;
  };

  TB.widget('converter', 'svago', 'Convertitore', function(w) {
    var options = function(names) { return names.map(function(n) { return [n, n]; }); };
    var kind = w.select('Tipo', options(Object.keys(UNITS)), w.get('kind', 'Lunghezza'));
    var value = w.input('Valore', 'text', '1');
    var from = w.select('Da', options(Object.keys(UNITS[kind.value] || UNITS.Lunghezza)));
    var to = w.select('A', options(Object.keys(UNITS[kind.value] || UNITS.Lunghezza)));
    var result = w.big();
    function fill(select, index) {
      TB.clear(select);
      var names = Object.keys(UNITS[kind.value]);
      names.forEach(function(name) {
        var option = document.createElement('option');
        option.value = option.textContent = name;
        select.appendChild(option);
      });
      select.value = names[index];
    }
    function show() {
      var n = parseFloat(String(value.value).replace(',', '.'));
      result.textContent = isNaN(n) ? 'Scrivi un numero' :
        TB.number(TB.convert(kind.value, n, from.value, to.value)) + ' ' + to.value;
    }
    kind.onchange = function() { w.set('kind', kind.value); fill(from, 0); fill(to, 1); show(); };
    value.oninput = from.onchange = to.onchange = show;
    fill(from, 0);
    fill(to, 1);
    show();
  });

  TB.widget('counter', 'svago', 'Contatore', function(w) {
    var count = w.get('count', 0);
    var display = w.quiet(w.big(String(count)));
    w.draw({ count: count });
    function set(n) { count = n; w.set('count', n); display.textContent = String(n); w.draw({ count: n }); w.speak(String(n)); }
    var row = w.row();
    w.button('-1', function() { set(count - 1); }, row, 'Togli uno');
    w.button('+1', function() { set(count + 1); }, row, 'Aggiungi uno');
    w.button('Azzera', function() { set(0); }, row);
  });

  // A whole number from 0 to n - 1, from the system's secure generator, without bias.
  TB.random = function(n) {
    var source = window.crypto || window.msCrypto;
    var box = new Uint32Array(1);
    var limit = Math.floor(4294967296 / n) * n;
    do { source.getRandomValues(box); } while (box[0] >= limit);
    return box[0] % n;
  };

  TB.widget('password', 'svago', 'Password casuale', function(w) {
    var length = w.select('Caratteri', [['12', '12'], ['16', '16'], ['24', '24']], '16');
    var output = w.text('', 'card-code');
    w.button('Genera', function() {
      var letters = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!?#%+-=@';
      if (!(window.crypto || window.msCrypto)) { w.say('Questo dispositivo non sa generare password sicure'); return; }
      var password = '';
      for (var i = 0; i < +length.value; i++) password += letters.charAt(TB.random(letters.length));
      output.textContent = password;
      w.draw({ length: password.length });
      w.say('Password generata');
    });
  });

  TB.widget('dice', 'svago', 'Dado e moneta', function(w) {
    var display = w.big('—');
    var row = w.row();
    function show(text, faces) { display.textContent = text; w.draw({ faces: faces }); w.speak(text); }
    function roll() { return 1 + Math.floor(Math.random() * 6); }
    w.button('Lancia il dado', function() { var a = roll(); show(String(a), [a]); }, row);
    w.button('Due dadi', function() { var a = roll(), b = roll(); show(a + ' e ' + b, [a, b]); }, row);
    w.button('Moneta', function() {
      var heads = Math.random() < 0.5;
      show(heads ? 'Testa' : 'Croce', [heads ? 'T' : 'C']);
    }, row);
  });

  TB.widget('draw', 'svago', 'Estrazione a sorte', function(w) {
    var area = w.area('Un nome per riga', w.get('names', ''));
    var display = w.quiet(w.big('—'));
    area.oninput = area.onchange = function() { w.set('names', area.value); };
    w.button('Estrai', function() {
      var names = area.value.split('\n').filter(function(n) { return n.replace(/\s/g, ''); });
      if (!names.length) { w.say('Scrivi prima i nomi'); return; }
      display.textContent = names[Math.floor(Math.random() * names.length)];
      w.draw({ name: display.textContent });
      w.speak('Estratto: ' + display.textContent);
    });
  });

  TB.widget('metronome', 'svago', 'Metronomo', function(w) {
    var tempo = w.input('Battiti al minuto', 'number', w.get('bpm', 90));
    var timer = null;
    function stop() {
      if (timer) clearInterval(timer);
      timer = null;
      w.draw({ bpm: w.get('bpm', 90), running: false });
      w.lit(false);
    }
    w.draw({ bpm: w.get('bpm', 90), running: false });
    var row = w.row();
    w.button('Avvia', function() {
      var bpm = parseInt(tempo.value, 10);
      if (!(bpm >= 30 && bpm <= 240)) { w.say('Da 30 a 240 battiti'); return; }
      if (!TB.audio()) { w.say('Questo dispositivo non riproduce suoni'); return; }
      w.set('bpm', bpm);
      stop();
      function beat() { TB.beep(1000, 0.05); w.draw({ bpm: bpm, beat: true }); }
      beat();
      w.lit(true);
      timer = setInterval(beat, 60000 / bpm);
    }, row);
    w.button('Ferma', stop, row);
    w.onRemove(stop);
  });

  TB.widget('score', 'svago', 'Segnapunti', function(w) {
    var teams = w.get('teams', [{ name: 'Squadra A', points: 0 }, { name: 'Squadra B', points: 0 }]);
    var shown = [];
    function show() {
      teams.forEach(function(team, n) { shown[n].textContent = String(team.points); });
    }
    function draw() {
      show();
      w.set('teams', teams); // only on a touch: opening the page must not overwrite the saved score
    }
    var body = w.body;
    var halves = w.add(document.createElement('div'));
    halves.className = 'teams';
    teams.forEach(function(team, n) {
      // Each team is built inside its own half of the board.
      w.body = w.add(document.createElement('div'), halves);
      w.body.className = 'team';
      var name = w.input('Nome ' + (n + 1), 'text', team.name);
      name.onchange = function() { team.name = name.value; w.set('teams', teams); };
      shown[n] = w.big();
      var row = w.row();
      w.button('+1', function() { team.points++; draw(); w.speak(team.name + ' ' + team.points); }, row, 'Punto alla squadra ' + (n + 1));
      w.button('-1', function() { team.points--; draw(); w.speak(team.name + ' ' + team.points); }, row, 'Togli un punto alla squadra ' + (n + 1));
    });
    w.body = body;
    w.button('Nuova partita', function() { teams[0].points = teams[1].points = 0; draw(); w.say('Zero a zero'); });
    show();
  });

  var PROVERBS = [
    'Chi va piano va sano e va lontano.', 'Il mattino ha l’oro in bocca.', 'Chi dorme non piglia pesci.',
    'Meglio tardi che mai.', 'L’unione fa la forza.', 'Tra il dire e il fare c’è di mezzo il mare.',
    'Chi cerca trova.', 'Rosso di sera, bel tempo si spera.', 'A caval donato non si guarda in bocca.',
    'Non è tutto oro quel che luccica.', 'La gatta frettolosa fece i gattini ciechi.',
    'Chi la dura la vince.', 'Ogni lasciata è persa.', 'Sbagliando si impara.',
    'Meglio un uovo oggi che una gallina domani.', 'Chi trova un amico trova un tesoro.',
    'Paese che vai, usanza che trovi.', 'Non tutte le ciambelle riescono col buco.',
    'Roma non fu fatta in un giorno.', 'Volere è potere.', 'Una rondine non fa primavera.',
    'Il buon giorno si vede dal mattino.', 'Chi semina vento raccoglie tempesta.',
    'Fidarsi è bene, non fidarsi è meglio.', 'La fortuna aiuta gli audaci.', 'Chi fa da sé fa per tre.',
    'Patti chiari, amicizia lunga.', 'Il lupo perde il pelo ma non il vizio.',
    'Quando il gatto non c’è i topi ballano.', 'Tutto è bene quel che finisce bene.',
    'Impara l’arte e mettila da parte.'
  ];

  TB.widget('proverb', 'svago', 'Proverbio del giorno', function(w) {
    var text = w.text();
    function show() {
      var d = new Date();
      var day = Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
      text.textContent = PROVERBS[day % PROVERBS.length];
    }
    text.className = 'card-text saying';
    show();
    w.refresh(show);
    w.button('Un altro', function() {
      text.textContent = PROVERBS[Math.floor(Math.random() * PROVERBS.length)];
      w.speak(text.textContent);
    });
  });

  // Box breathing: four seconds each.
  TB.widget('breathing', 'svago', 'Respirazione', function(w) {
    var display = w.quiet(w.big('Pronto'));
    var steps = ['Inspira', 'Trattieni', 'Espira', 'Aspetta'];
    var timer = null;
    var second = 0;
    function stop() { if (timer) clearInterval(timer); timer = null; w.lit(false); }
    w.draw({ step: null, word: 'Pronto' });
    var row = w.row();
    w.button('Inizia', function() {
      stop();
      second = 0;
      display.textContent = steps[0];
      w.draw({ step: 0, word: steps[0] });
      w.lit(true);
      w.speak(steps[0]);
      timer = setInterval(function() {
        second++;
        var step = steps[Math.floor(second / 4) % 4];
        display.textContent = step + ' ' + (4 - second % 4);
        w.draw({ step: Math.floor(second / 4) % 4, word: display.textContent });
        if (second % 4 === 0) w.speak(step);
      }, 1000);
    }, row);
    w.button('Basta', function() { stop(); display.textContent = 'Pronto'; w.draw({ step: null, word: 'Pronto' }); }, row);
    w.onRemove(stop);
  });

  TB.widget('breaks', 'svago', 'Pause e acqua', function(w) {
    var every = w.select('Avvisami ogni', [['0', 'Mai'], ['20', '20 minuti'], ['30', '30 minuti'], ['60', 'Un’ora']], String(w.get('every', 0)));
    var next = w.text();
    var due = w.get('due', 0);
    function show() {
      var minutes = +every.value;
      w.draw({ fill: due && minutes ? 1 - (due - Date.now()) / (minutes * 60000) : 0 });
      TB.put(next, due ? 'Prossimo avviso fra ' + Math.max(1, Math.ceil((due - Date.now()) / 60000)) + ' minuti' : 'Avvisi spenti');
    }
    function plan() {
      var minutes = +every.value;
      due = minutes ? Date.now() + minutes * 60000 : 0;
      w.set('due', due);
      w.set('every', minutes);
      show();
    }
    every.onchange = function() { TB.audio(); plan(); w.say(next.textContent); };
    w.onRemove(function() { w.set('due', 0); w.set('every', 0); });
    show();
    w.every(5000, function() {
      if (due && Date.now() >= due) {
        TB.beep(660, 0.4);
        plan();
        w.say('Fai una pausa e bevi un po’ d’acqua');
      } else {
        show();
      }
    });
  });
})();
