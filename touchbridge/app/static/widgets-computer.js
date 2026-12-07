// What the computer is doing, and what it can be told to do. ES5.
// Every name asked here is in the fixed list of touchbridge/app/hostwidgets.py.
(function() {
  var TB = window.TB;

  TB.size = function(bytes) {
    var units = ['B', 'KB', 'MB', 'GB', 'TB'];
    var n = 0;
    while (bytes >= 1000 && n < units.length - 1) { bytes /= 1000; n++; }
    return TB.number(Math.round(bytes * 10) / 10) + ' ' + units[n];
  };

  function duration(seconds) {
    var days = Math.floor(seconds / 86400);
    var hours = Math.floor(seconds % 86400 / 3600);
    var minutes = Math.floor(seconds % 3600 / 60);
    return (days ? days + (days === 1 ? ' giorno, ' : ' giorni, ') : '') + hours + ' ore e ' + minutes + ' minuti';
  }

  // A widget that shows one answer and keeps it fresh.
  function reading(id, title, name, ms, show) {
    TB.widget(id, 'computer', title, function(w) {
      var lines = w.add(document.createElement('div'));
      lines.className = 'facts';
      w.refresh(function() {
        w.ask(name, {}, function(data) {
          w.draw(data);
          w.lines(lines, show(data));
        });
      }, ms);
    });
  }

  reading('battery', 'Batteria', 'battery', 30000, function(d) {
    if (d.percent === null) return ['Questo computer non ha una batteria'];
    return [d.percent + '%' + (d.charging ? ', in carica' : ''),
      d.minutes ? 'Restano ' + duration(d.minutes * 60) : ''];
  });

  reading('cpu', 'Processore', 'cpu', 3000, function(d) { return ['In uso al ' + d.percent + '%']; });

  reading('memory', 'Memoria', 'memory', 5000, function(d) {
    return ['In uso ' + TB.size(d.used) + ' di ' + TB.size(d.total),
      Math.round(100 * d.used / d.total) + '%'];
  });

  reading('disks', 'Spazio sui dischi', 'disks', 60000, function(d) {
    return d.disks.map(function(disk) {
      return disk.name + ': liberi ' + TB.size(disk.free) + ' di ' + TB.size(disk.total);
    });
  });

  TB.widget('net_speed', 'computer', 'Velocità di rete', function(w) {
    var down = w.text('Misuro...');
    var up = w.text();
    var last = null;
    w.refresh(function() {
      w.ask('net_speed', {}, function(d) {
        if (last && d.at > last.at && d.at - last.at < 30) {
          var seconds = d.at - last.at;
          var received = Math.max(0, d.received - last.received) / seconds;
          var sent = Math.max(0, d.sent - last.sent) / seconds;
          w.draw({ down: received, up: sent });
          w.quiet(down);
          w.quiet(up);
          TB.put(down, 'In arrivo ' + TB.size(received) + ' al secondo');
          TB.put(up, 'In uscita ' + TB.size(sent) + ' al secondo');
        }
        last = d;
      });
    }, 3000);
  });

  reading('network', 'Wi-Fi e indirizzo', 'network', 60000, function(d) {
    return ['Rete: ' + (d.wifi || 'nome non disponibile'), 'Indirizzo: ' + d.ip];
  });

  reading('uptime', 'Acceso da', 'uptime', 60000, function(d) { return [duration(d.seconds)]; });

  reading('processes', 'Programmi più pesanti', 'processes', 10000, function(d) {
    return d.processes.map(function(p) {
      return p.name + ': ' + (p.cpu === null ? '' : TB.number(p.cpu) + '% processore, ') + TB.size(p.memory);
    });
  });

  reading('internet', 'Internet', 'internet', 15000, function(d) {
    return [d.ms === null ? 'Internet non risponde' : 'Funziona, risponde in ' + d.ms + ' millisecondi'];
  });

  reading('clients', 'Dispositivi collegati', 'clients', 5000, function(d) {
    return d.clients.map(function(c) {
      return c.name + (c.active ? ': ha il controllo' : ': collegato') + (c.you ? ' (questo)' : '');
    });
  });

  // ---- commands ----

  TB.widget('reminder', 'tempo', 'Promemoria sul computer', function(w) {
    var text = w.input('Cosa ricordare', 'text');
    var minutes = w.input('Tra quanti minuti', 'number', 10);
    var list;
    var texts = [];
    function draw(data) {
      w.draw({ count: data.reminders.length });
      if (w.changed(list, data.reminders.map(function(r) { return r.id; }))) {
        texts = data.reminders.map(function(r) {
          var line = w.line(list, '');
          w.button('Annulla', function() { w.act('reminder_cancel', { id: r.id }, draw); }, line, 'Annulla: ' + r.text);
          return line.firstChild;
        });
      }
      data.reminders.forEach(function(r, n) {
        TB.put(texts[n], r.text + ', tra ' + Math.max(1, Math.ceil(r.seconds / 60)) + ' min');
      });
    }
    w.button('Programma', function() {
      w.act('reminder_add', { text: text.value, minutes: +minutes.value }, function(data) { text.value = ''; draw(data); });
    });
    list = w.list();
    w.refresh(function() { w.ask('reminder_list', {}, draw); }, 30000);
  });

  TB.widget('volume', 'comandi', 'Cursore del volume', function(w) {
    var shown = w.quiet(w.big('—'));
    var slider = w.input('Volume', 'range', 50);
    slider.setAttribute('min', '0');
    slider.setAttribute('max', '100');
    slider.setAttribute('step', '5');
    var dragging = false;
    function draw(d) {
      w.draw({ level: d.volume });
      if (d.volume === null) { shown.textContent = 'Non regolabile'; shown.classList.remove('spoken'); return; }
      slider.value = d.volume;
      TB.put(shown, d.volume + '%');
    }
    slider.oninput = function() { dragging = true; shown.textContent = slider.value + '%'; w.draw({ level: +slider.value }); };
    slider.onchange = function() { dragging = false; w.act('volume_set', { level: +slider.value }, draw); };
    w.refresh(function() { if (!dragging) w.ask('volume_get', {}, draw); }, 5000);
  });

  TB.widget('brightness', 'comandi', 'Luminosità', function(w) {
    var shown = w.quiet(w.big('—'));
    var slider = w.input('Luminosità', 'range', 50);
    slider.setAttribute('min', '0');
    slider.setAttribute('max', '100');
    slider.setAttribute('step', '5');
    var dragging = false;
    function draw(d) {
      w.draw(d);
      if (d.level === null) { shown.classList.remove('spoken'); TB.put(shown, 'Il livello non si può leggere'); return; }
      slider.value = d.level;
      TB.put(shown, d.level + '%');
    }
    function read() { w.ask('brightness_get', {}, draw); }
    slider.oninput = function() { dragging = true; shown.textContent = slider.value + '%'; w.draw({ level: +slider.value }); };
    slider.onchange = function() { dragging = false; w.act('brightness_set', { level: +slider.value }, draw); };
    var row = w.row();
    w.button('Meno luce', function() { w.act('brightness', { direction: 'down' }, read); }, row);
    w.button('Più luce', function() { w.act('brightness', { direction: 'up' }, read); }, row);
    w.refresh(function() { if (!dragging) read(); }, 5000);
  });

  TB.widget('power', 'comandi', 'Sospendi e spegni', function(w) {
    var when = w.select('Quando', [['0', 'Subito'], ['10', 'Tra 10 minuti'], ['30', 'Tra 30 minuti'], ['60', 'Tra un’ora']]);
    var row = w.row();
    var armed = null;
    function disarm() {
      if (armed) { armed.words.textContent = armed.label; armed.button.classList.remove('is-armed'); }
      armed = null;
    }
    [['sleep', 'Sospendi', 'moon'], ['restart', 'Riavvia', 'restart'], ['shutdown', 'Spegni', 'power']].forEach(function(what) {
      var words = document.createElement('span');
      words.textContent = what[1];
      var round = w.button('', function(button) {
        // The first touch only asks for confirmation.
        if (!armed || armed.button !== button) {
          disarm();
          armed = { button: button, words: words, label: what[1] };
          words.textContent = 'Confermi? ' + what[1];
          button.classList.add('is-armed');
          w.say('Tocca ancora per confermare: ' + what[1]);
          return;
        }
        disarm();
        w.act('power', { what: what[0], minutes: +when.value, confirm: true });
      }, row);
      round.classList.add('round');
      round.appendChild(words);
      TB.kit.mark(round, what[2], 2);
    });
    w.button('Annulla', function() { disarm(); w.act('power_cancel', {}); });
    var pendingText = w.text();
    var told = null;
    var verbs = { sleep: ['Sospendo', 'sospendere'], restart: ['Riavvio', 'riavviare'], shutdown: ['Spengo', 'spegnere'] };
    w.refresh(function() {
      w.ask('power_state', {}, function(d) {
        TB.put(pendingText, d.seconds === null ? '' : verbs[d.what][0] + ' tra ' + duration(d.seconds));
        if (d.failed && told !== d.failed) w.say('Non sono riuscito a ' + verbs[d.failed][1] + ' il computer');
        told = d.failed;
      });
    }, 5000);
  });

  TB.widget('awake', 'comandi', 'Tieni sveglio', function(w) {
    var state = w.text();
    function draw(d) {
      w.draw({ on: !!d.seconds });
      w.lit(d.seconds);
      TB.put(state, d.seconds ? 'Sveglio ancora per ' + duration(d.seconds) : 'Il computer può andare in stop');
    }
    var row = w.row();
    w.button('1 ora', function() { w.act('awake', { minutes: 60 }, draw); }, row, 'Sveglio per un’ora');
    w.button('4 ore', function() { w.act('awake', { minutes: 240 }, draw); }, row, 'Sveglio per quattro ore');
    w.button('Basta', function() { w.act('awake', { minutes: 0 }, draw); }, row, 'Lascia andare in stop');
    w.refresh(function() { w.ask('awake_state', {}, draw); }, 60000);
  });

  TB.widget('clipboard', 'comandi', 'Appunti', function(w) {
    var area = w.area('Testo');
    var row = w.row();
    w.button('Leggi dal computer', function() {
      w.act('clipboard_get', {}, function(d) { area.value = d.text; });
    }, row);
    w.button('Copia sul computer', function() { w.act('clipboard_set', { text: area.value }); }, row);
  });

  TB.widget('type_text', 'comandi', 'Scrivi sul computer', function(w) {
    var area = w.area('Testo da scrivere dove sta il cursore');
    var row = w.row();
    w.button('Scrivi', function() { w.act('type_text', { text: area.value }, function() { area.value = ''; }); }, row);
    w.button('Scrivi e premi Invio', function() {
      w.act('type_text', { text: area.value + '\n' }, function() { area.value = ''; });
    }, row);
  });

  TB.widget('open_url', 'comandi', 'Apri un sito', function(w) {
    var url = w.input('Indirizzo, per esempio wikipedia.org', 'url');
    url.setAttribute('autocapitalize', 'off');
    url.setAttribute('autocorrect', 'off');
    function open() { w.act('open_url', { url: url.value }); }
    w.button('Apri sul computer', open);
    url.onkeydown = function(ev) { if (ev.keyCode === 13) open(); };
  });

  TB.widget('favorites', 'comandi', 'Preferiti', function(w) {
    var row = w.row();
    row.classList.add('apps');
    w.text('Si scelgono sul computer, nel file .touchbridge/favorites.json', 'card-hint');
    w.refresh(function() {
      w.ask('favorites', {}, function(d) {
        if (!w.changed(row, d.names)) return;
        d.names.forEach(function(name) {
          var app = w.button(name, function() { w.act('open_favorite', { name: name }); }, row, 'Apri ' + name);
          app.classList.add('shortcut-app');
          app.setAttribute('data-initial', name.charAt(0).toUpperCase());
          app.style.setProperty('--tint', TB.tint(name));
        });
      });
    });
  });

  function keys(id, title, name, buttons) {
    TB.widget(id, 'comandi', title, function(w) {
      var row = w.row();
      row.classList.add('keys-' + name);
      buttons.forEach(function(b) {
        var key = w.button(b[1], function() { w.act(name, { name: b[0] }); }, row, b[1]);
        key.classList.add('cap');
        if (b[2]) key.setAttribute('data-key', b[2]);
        if (b[0] === 'previous') TB.kit.mark(key, 'left', 2.4);
        if (b[0] === 'next') TB.kit.mark(key, 'right', 2.4);
      });
    });
  }

  keys('shortcuts', 'Copia e incolla', 'shortcut', [['copy', 'Copia', 'C'], ['cut', 'Taglia', 'X'], ['paste', 'Incolla', 'V'],
    ['undo', 'Annulla', 'Z'], ['save', 'Salva', 'S'], ['select_all', 'Seleziona tutto', 'A']]);
  keys('slides', 'Presentazioni', 'slides', [['previous', 'Diapositiva prima'], ['next', 'Diapositiva dopo'],
    ['black', 'Schermo nero'], ['end', 'Esci']]);

  TB.widget('now_playing', 'mondo', 'In riproduzione', function(w) {
    var title = w.text();
    var artist = w.text();
    w.refresh(function() {
      w.ask('now_playing', {}, function(d) {
        w.draw({ playing: !!d.title });
        TB.put(title, d.title || 'Non sta suonando niente');
        TB.put(artist, d.artist || '');
      });
    }, 10000);
  });

  TB.widget('outputs', 'mondo', 'Casse o cuffie', function(w) {
    var row = w.row();
    var buttons = [];
    function draw(d) {
      var names = d.outputs && d.outputs.map(function(out) { return [out.id, out.name]; });
      if (w.changed(row, names)) {
        if (!d.outputs) {
          TB.kit.mark(w.button('Apri la scelta sul computer', function() { w.act('output_set', {}); }, row), 'speaker', 2);
        } else {
          buttons = d.outputs.map(function(out) {
            var button = w.button(out.name, function() { w.act('output_set', { id: out.id }, draw); }, row);
            return TB.kit.mark(button, /cuffi|airpods|headphone|headset/i.test(out.name) ? 'headphones' : 'speaker', 2);
          });
        }
      }
      if (d.outputs) d.outputs.forEach(function(out, n) { w.pressed(buttons[n], out.current); });
    }
    w.refresh(function() { w.ask('outputs', {}, draw); });
  });
})();
