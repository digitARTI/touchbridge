// How each widget looks. One drawing serves the card and its preview in the catalogue:
//   hero(box, K) draws it and returns paint(data);  sample is what the preview paints.
//   preview(box, K) replaces both where the card is made of real controls.
// Drawings are hidden from VoiceOver: the same facts are written as text in the card. ES5.
(function() {
  var TB = window.TB;
  var K = TB.kit;
  var looks = TB.looks = {};

  var MONTHS = ['GENNAIO', 'FEBBRAIO', 'MARZO', 'APRILE', 'MAGGIO', 'GIUGNO', 'LUGLIO', 'AGOSTO',
    'SETTEMBRE', 'OTTOBRE', 'NOVEMBRE', 'DICEMBRE'];

  // size s/m/l, frame, surface, surface 2, accent, ink
  function look(id, size, frame, sf, sf2, ac, ink, more) {
    var item = { size: size, frame: frame, sf: sf, sf2: sf2, ac: ac, ink: ink };
    Object.keys(more || {}).forEach(function(k) { item[k] = more[k]; });
    looks[id] = item;
  }

  function tiles(box, className, labels) {
    var row = K.el(box, 'pv-row');
    return labels.map(function(label, n) { return K.el(row, className + (n ? '' : ' is-first'), label); });
  }

  function lines(box, className, texts) {
    texts.forEach(function(text) { K.el(box, className, text); });
  }

  // A bar for every row of data, built again only when the names change.
  function bars(box, draw) {
    var key = null;
    var rows = [];
    return function(items) {
      var names = JSON.stringify(items.map(function(i) { return i.name; }));
      if (names !== key) {
        key = names;
        TB.clear(box);
        rows = items.map(function() { return draw(K.el(box, 'k-row')); });
      }
      items.forEach(function(item, n) { rows[n](item, n); });
    };
  }

  // ---- the computer ----

  look('battery', 's', 'panel', '#0f1f17', '#0a140f', '#4ade80', '#e5e7eb', {
    live: true,
    hero: function(box) {
      var top = K.el(box, 'k-line');
      var bolt = K.icon(top, 'bolt', 1.5, '#4ade80');
      var value = K.digits(top, 'num', '—');
      var shell = K.el(box, 'k-battery');
      var cells = K.bar(shell, { cells: 5, ac: '#4ade80' });
      return function(d) {
        var p = d.percent;
        value(p === null ? 'Rete' : p + '%');
        bolt.set(p === null ? 'plug' : 'bolt');
        bolt.el.style.visibility = p === null || d.charging ? 'visible' : 'hidden';
        cells.set(p === null ? 0 : p / 100, p < 10 ? '#f87171' : p < 20 ? '#fbbf24' : '#4ade80');
      };
    },
    sample: { percent: 82, charging: true }
  });

  look('cpu', 's', 'panel', '#1a1030', '#0f0a1f', '#a78bfa', '#ede9fe', {
    live: true,
    hero: function(box) {
      var ring = K.ring(box, { ac: '#a78bfa', size: 6 });
      var value = K.digits(ring.middle, 'num', '—');
      var spark = K.spark(box, ['#a78bfa']);
      return function(d) {
        value(d.percent + '%');
        ring.set(d.percent / 100, d.percent > 85 ? '#f87171' : null);
        (d.past || [d.percent]).forEach(function(v) { spark([v]); });
      };
    },
    sample: { percent: 37, past: [12, 30, 22, 45, 28, 52, 37] }
  });

  look('memory', 's', 'panel', '#0e1a2b', '#08111d', '#38bdf8', '#e0f2fe', {
    live: true,
    hero: function(box) {
      var value = K.digits(box, 'num', '—');
      var chip = K.el(box, 'k-ram');
      var cells = K.bar(chip, { cells: 8, ac: '#38bdf8' });
      K.el(box, 'k-pins');
      return function(d) {
        var f = d.used / d.total;
        value(Math.round(100 * f) + '%');
        cells.set(f);
      };
    },
    sample: { used: 64, total: 100 }
  });

  look('disks', 'm', 'panel', '#1c1917', '#110f0e', '#f59e0b', '#f5f5f4', {
    live: true,
    hero: function(box) {
      var draw = bars(box, function(row) {
        var name = K.el(row, 'k-name');
        var bar = K.bar(row, { ac: '#f59e0b' });
        bar.el.className = 'k-bar k-tall';
        return function(disk) {
          var used = 1 - disk.free / disk.total;
          TB.put(name, disk.name + ' · ' + Math.round(100 * used) + '%');
          bar.set(used, used > 0.9 ? '#f87171' : null);
        };
      });
      return function(d) { draw(d.disks); };
    },
    sample: { disks: [{ name: 'Disco interno', free: 30, total: 100 }, { name: 'Archivio', free: 70, total: 100 }] }
  });

  look('net_speed', 'm', 'panel', '#031b1f', '#021114', '#22d3ee', '#ecfeff', {
    live: true,
    hero: function(box) {
      var top = K.el(box, 'k-line');
      K.icon(top, 'down', 1.2, '#22d3ee');
      var down = K.digits(top, 'rate', '—');
      K.icon(top, 'up', 1.2, '#f472b6');
      var up = K.digits(top, 'rate', '—');
      var spark = K.spark(box, ['#22d3ee', '#f472b6']);
      return function(d) {
        down(TB.size(d.down) + '/s');
        up(TB.size(d.up) + '/s');
        (d.past || [[d.down, d.up]]).forEach(spark);
      };
    },
    sample: { down: 2400000, up: 120000, past: [[8, 2], [14, 3], [9, 5], [22, 4], [18, 7], [30, 5], [24, 6]] }
  });

  look('network', 's', 'panel', '#0b1d3a', '#071226', '#60a5fa', '#dbeafe', {
    live: true,
    hero: function(box) {
      var icon = K.icon(box, 'wifi', 3.6, '#60a5fa');
      var name = K.el(box, 'k-name', '—');
      var address = K.el(box, 'k-tag', '—');
      return function(d) {
        icon.el.style.opacity = d.wifi ? '1' : '.4';
        TB.put(name, d.wifi || 'Rete locale');
        TB.put(address, d.ip);
      };
    },
    sample: { wifi: 'Casa', ip: '192.168.1.20' }
  });

  look('uptime', 's', 'panel', '#1f1a0e', '#141008', '#facc15', '#fef9c3', {
    live: true,
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var parts = ['g', 'h', 'm'].map(function(unit) {
        var cell = K.el(row, 'k-unit');
        var value = K.digits(cell, 'flip', '—');
        K.el(cell, 'k-caption', unit);
        return value;
      });
      return function(d) {
        parts[0](String(Math.floor(d.seconds / 86400)));
        parts[1](TB.pad(Math.floor(d.seconds % 86400 / 3600)));
        parts[2](TB.pad(Math.floor(d.seconds % 3600 / 60)));
      };
    },
    sample: { seconds: 3 * 86400 + 4 * 3600 + 12 * 60 }
  });

  look('processes', 'l', 'panel', '#111827', '#0b1220', '#fb923c', '#f3f4f6', {
    live: true,
    hero: function(box) {
      var draw = bars(box, function(row) {
        row.className = 'k-row k-line';
        var rank = K.el(row, 'k-rank');
        var name = K.el(row, 'k-name');
        var bar = K.bar(row, { ac: '#fb923c' });
        bar.el.className = 'k-bar k-short';
        var memory = K.el(row, 'k-caption');
        return function(p, n) {
          TB.put(rank, String(n + 1));
          TB.put(name, p.name);
          bar.el.style.visibility = p.cpu === null ? 'hidden' : 'visible';
          bar.set((p.cpu || 0) / 100);
          TB.put(memory, TB.size(p.memory));
        };
      });
      return function(d) { draw(d.processes); };
    },
    sample: { processes: [{ name: 'Browser', cpu: 64, memory: 1200000000 }, { name: 'Musica', cpu: 28, memory: 300000000 },
      { name: 'Posta', cpu: 9, memory: 180000000 }] }
  });

  look('internet', 's', 'panel', '#052e2b', '#031c1a', '#34d399', '#d1fae5', {
    live: true,
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var post = K.el(row, 'k-lights');
      var lamps = ['#f87171', '#fbbf24', '#34d399'].map(function(colour) {
        var lamp = K.el(post, 'k-lamp');
        lamp.style.background = colour;
        return lamp;
      });
      var value = K.digits(row, 'num', '—');
      return function(d) {
        var lit = d.ms === null ? 0 : d.ms > 80 ? 1 : 2;
        lamps.forEach(function(lamp, n) { lamp.style.opacity = n === lit ? '1' : '.18'; });
        value(d.ms === null ? '—' : d.ms + ' ms');
      };
    },
    sample: { ms: 28 }
  });

  look('clients', 'm', 'panel', '#18181b', '#0f0f11', '#e879f9', '#fafafa', {
    live: true,
    hero: function(box) {
      var draw = bars(box, function(row) {
        row.className = 'k-row k-line';
        var icon = K.icon(row, 'phone', 1.8);
        var name = K.el(row, 'k-name');
        return function(c) {
          icon.set(/iPad/.test(c.name) ? 'tablet' : 'phone');
          icon.el.style.color = c.active ? '#e879f9' : '#a1a1aa';
          TB.put(name, c.name + (c.you ? ' (questo)' : ''));
        };
      });
      return function(d) { draw(d.clients); };
    },
    sample: { clients: [{ name: 'iPad', active: true }, { name: 'iPhone', active: false }] }
  });

  // ---- time ----

  look('clock', 'm', 'panel', '#1c1917', '#0c0a09', '#f97316', '#fafaf9', {
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var dial = K.dial(row, { size: 6.5, face: '#fafaf9', hands: '#1c1917', seconds: '#f97316' });
      var time = K.digits(row, 'num', '');
      return function(d) { dial(d.h, d.m, d.s); time(TB.pad(d.h) + ':' + TB.pad(d.m)); };
    },
    sample: { h: 10, m: 9, s: 30 }
  });

  look('world_clock', 'l', 'panel', '#0f172a', '#0a1020', '#fde68a', '#e2e8f0', {
    hero: function(box) {
      var grid = K.el(box, 'k-grid');
      var dials = [];
      return function(d) {
        d.cities.forEach(function(city, n) {
          if (!dials[n]) {
            var cell = K.el(grid, 'k-unit');
            dials[n] = { set: K.dial(cell, { size: 3.6, face: '#f8fafc', hands: '#0f172a' }), name: K.el(cell, 'k-caption') };
          }
          var day = city.h >= 7 && city.h < 19;
          dials[n].set(city.h, city.m);
          dials[n].set.colours(day ? '#f8fafc' : '#1e293b', day ? '#0f172a' : '#fde68a');
          TB.put(dials[n].name, city.name);
        });
      };
    },
    sample: { cities: [{ name: 'Roma', h: 14, m: 5 }, { name: 'New York', h: 8, m: 5 }, { name: 'Tokyo', h: 22, m: 5 }] }
  });

  look('timer', 'm', 'device', '#2a0a0a', '#1a0505', '#ef4444', '#fee2e2', {
    hero: function(box) {
      var ring = K.ring(box, { ac: '#ef4444', size: 8, width: 8 });
      var time = K.digits(ring.middle, 'lcd', '00:00');
      return function(d) { time(TB.clockText(d.left)); ring.set(d.total ? d.left / d.total : 0); };
    },
    sample: { left: 180, total: 300 }
  });

  look('stopwatch', 'm', 'device', '#e5e7eb', '#d1d5db', '#2563eb', '#111827', {
    light: true,
    hero: function(box) {
      var time = K.digits(box, 'lcd', '00:00.0');
      return function(d) { time(d.text); };
    },
    sample: { text: '01:23.4' }
  });

  look('pomodoro', 'm', 'panel', '#3b0d0c', '#1f0706', '#f87171', '#fff1f2', {
    hero: function(box) {
      var wrap = K.el(box, 'k-ring');
      wrap.style.width = wrap.style.height = '7.5em';
      var svg = K.drawing(wrap, '0 0 100 100', 'k-fill');
      var fruit = K.svg(svg, 'circle', { cx: 50, cy: 55, r: 42, fill: '#dc2626' });
      K.svg(svg, 'path', { d: 'M50 16c-6-8-14-6-18-2 8 0 12 3 18 8 6-5 10-8 18-8-4-4-12-6-18 2z', fill: '#16a34a' });
      var time = K.digits(K.el(wrap, 'k-middle'), 'num', '25:00');
      return function(d) {
        time(d.text);
        fruit.setAttribute('fill', d.working ? '#dc2626' : '#15803d');
      };
    },
    sample: { text: '25:00', working: true }
  });

  look('countdown', 'm', 'ticket', '#fef3c7', '#fde68a', '#b45309', '#1c1917', {
    light: true,
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var stub = K.el(row, 'k-stub', '?');
      var label = K.el(row, 'k-typewriter', 'giorni');
      return function(d) {
        TB.put(stub, d.days === null ? '?' : d.days === 0 ? '★' : String(Math.abs(d.days)));
        TB.put(label, d.days === null ? 'scegli una data' : d.days < 0 ? 'giorni fa' : d.days === 0 ? 'è oggi' : 'giorni');
      };
    },
    sample: { days: 12 }
  });

  look('notes', 'm', 'note', '#fde68a', '#fcd34d', '#b45309', '#1f2937', {
    light: true,
    preview: function(box) { lines(box, 'k-hand', ['Comprare il latte', 'Chiamare Luca']); }
  });

  look('todo', 'm', 'ruled', '#ffffff', '#f8fafc', '#16a34a', '#111827', {
    light: true,
    preview: function(box) { lines(box, 'k-ruledline', ['☑ Bollette', '☐ Spesa', '☐ Palestra']); }
  });

  look('calculator', 'm', 'device', '#1f2937', '#111827', '#f59e0b', '#f9fafb', {
    hero: function(box) {
      var screen = K.digits(box, 'lcd', '0');
      return function(d) { screen(d.text); };
    },
    preview: function(box) {
      K.digits(box, 'lcd', '50');
      tiles(box, 'k-key', ['+', '−', '×', '÷']);
    }
  });

  look('reminder', 'm', 'panel', '#1e1b4b', '#13113a', '#818cf8', '#e0e7ff', {
    hero: function(box) {
      var bell = K.icon(box, 'bell', 3, '#818cf8');
      return function(d) { bell.el.style.opacity = d.count ? '1' : '.5'; };
    },
    preview: function(box) {
      K.icon(box, 'bell', 3, '#818cf8');
      K.el(box, 'k-tag', 'Riunione · tra 10 min');
    }
  });

  // ---- commands ----

  function knob(colour, sample) {
    return {
      live: true,
      hero: function(box) {
        var ring = K.ring(box, { ac: colour, size: 7.5, sweep: 270 });
        var value = K.digits(ring.middle, 'num', '—');
        return function(d) {
          value(d.level === null ? '—' : d.level + '%');
          ring.set((d.level || 0) / 100);
        };
      },
      sample: sample
    };
  }

  look('volume', 'm', 'device', '#18181b', '#09090b', '#10b981', '#fafafa', knob('#10b981', { level: 60 }));

  look('brightness', 's', 'panel', '#422006', '#1c1404', '#fde047', '#fef9c3', {
    live: true,
    hero: function(box) {
      K.icon(box, 'sun', 4, '#fde047');
      var value = K.digits(box, 'num', '—');
      var bar = K.bar(box, { ac: '#fde047' });
      return function(d) {
        value(d.level === null ? '—' : d.level + '%');
        bar.el.style.visibility = d.level === null ? 'hidden' : 'visible';
        bar.set((d.level || 0) / 100);
      };
    },
    sample: { level: 70 }
  });

  look('power', 'm', 'device', '#0a0a0a', '#000000', '#ef4444', '#fafafa', {
    preview: function(box) {
      var row = K.el(box, 'pv-row');
      ['moon', 'restart', 'power'].forEach(function(name) {
        K.icon(K.el(row, 'k-round'), name, 2.2, name === 'power' ? '#ef4444' : '#fafafa');
      });
    }
  });

  look('awake', 'm', 'panel', '#0c1445', '#070c2e', '#fbbf24', '#e0e7ff', {
    live: true,
    hero: function(box) {
      var steam = K.icon(box, 'steam', 2.2, '#e0e7ff');
      var cup = K.icon(box, 'cup', 3.6, '#fbbf24');
      return function(d) {
        steam.el.style.visibility = d.on ? 'visible' : 'hidden';
        cup.el.style.opacity = d.on ? '1' : '.5';
      };
    },
    sample: { on: true }
  });

  look('clipboard', 'm', 'panel', '#78350f', '#5b2a0b', '#fbbf24', '#fef3c7', {
    hero: function(box) { K.el(box, 'k-clip'); },
    preview: function(box) {
      K.el(box, 'k-clip');
      K.el(box, 'k-sheet', 'Via Roma 1, Milano');
    }
  });

  look('type_text', 'm', 'paper', '#e7e5e4', '#d6d3d1', '#0f766e', '#1c1917', {
    light: true,
    preview: function(box) {
      K.el(box, 'k-typed', 'Ciao a tutti_');
      tiles(box, 'k-key', ['Q', 'W', 'E', 'R', 'T']);
    }
  });

  look('open_url', 'm', 'panel', '#0f172a', '#0a1020', '#38bdf8', '#e0f2fe', {
    hero: function(box) {
      var bar = K.el(box, 'k-window');
      ['#f87171', '#fbbf24', '#4ade80'].forEach(function(colour) { K.el(bar, 'k-light').style.background = colour; });
      K.icon(bar, 'globe', 1.4, '#38bdf8');
    },
    preview: function(box) {
      var bar = K.el(box, 'k-window');
      ['#f87171', '#fbbf24', '#4ade80'].forEach(function(colour) { K.el(bar, 'k-light').style.background = colour; });
      K.el(box, 'k-address', 'wikipedia.org');
      K.icon(box, 'globe', 3, '#38bdf8');
    }
  });

  TB.tint = function(name) {
    var colours = ['#db2777', '#ea580c', '#a16207', '#15803d', '#0369a1', '#6d28d9'];
    var sum = 0;
    for (var i = 0; i < name.length; i++) sum += name.charCodeAt(i);
    return colours[sum % colours.length];
  };

  look('favorites', 'm', 'panel', '#2e1065', '#1e0a45', '#c084fc', '#f3e8ff', {
    preview: function(box) {
      tiles(box, 'k-app', ['P', 'M', 'D']).forEach(function(tile, n) { tile.style.background = ['#db2777', '#0369a1', '#15803d'][n]; });
    }
  });

  look('shortcuts', 'm', 'paper', '#d4d4d8', '#a1a1aa', '#2563eb', '#18181b', {
    light: true,
    preview: function(box) {
      tiles(box, 'k-key', ['⌘C', '⌘X', '⌘V']);
      tiles(box, 'k-key', ['⌘Z', '⌘S', '⌘A']);
    }
  });

  look('slides', 'm', 'device', '#1e1e1e', '#0e0e0e', '#f97316', '#fafafa', {
    preview: function(box) {
      var row = K.el(box, 'pv-row');
      K.icon(K.el(row, 'k-pad'), 'left', 3, '#f97316');
      K.icon(K.el(row, 'k-pad'), 'right', 3, '#f97316');
      tiles(box, 'k-pad', ['Nero', 'Esci']);
    }
  });

  // ---- media and the world ----

  look('now_playing', 'm', 'panel', '#4c0519', '#1e1b4b', '#fb7185', '#fff1f2', {
    live: true,
    hero: function(box) {
      var svg = K.drawing(box, '0 0 100 100', 'k-disc', 7);
      K.svg(svg, 'circle', { cx: 50, cy: 50, r: 48, fill: '#0a0a0a' });
      [40, 32, 24].forEach(function(r) { K.svg(svg, 'circle', { cx: 50, cy: 50, r: r, fill: 'none', stroke: 'rgba(255,255,255,.1)' }); });
      var label = K.svg(svg, 'circle', { cx: 50, cy: 50, r: 16, fill: '#fb7185' });
      K.svg(svg, 'circle', { cx: 50, cy: 50, r: 3, fill: '#0a0a0a' });
      return function(d) { label.setAttribute('fill', d.playing ? '#fb7185' : '#52525b'); };
    },
    sample: { playing: true }
  });

  look('outputs', 'm', 'panel', '#111827', '#0b1220', '#2dd4bf', '#ecfeff', {
    preview: function(box) {
      var row = K.el(box, 'pv-row');
      K.icon(K.el(row, 'k-pad is-first'), 'speaker', 3);
      K.icon(K.el(row, 'k-pad'), 'headphones', 3, '#2dd4bf');
    }
  });

  look('weather', 'm', 'panel', '#1e3a8a', '#1d4ed8', '#fde047', '#ffffff', {
    city: true,
    live: true,
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var icon = K.icon(row, 'sun', 4.4, '#fde047');
      var degrees = K.digits(row, 'thin', '—');
      return function(d) {
        icon.set(K.sky(d.sky));
        degrees(Math.round(d.temperature) + '°');
      };
    },
    sample: { temperature: 18, sky: 'sereno' }
  });

  look('forecast', 'l', 'panel', '#0c4a6e', '#082f49', '#fdba74', '#f0f9ff', {
    city: true,
    live: true,
    hero: function(box) {
      var week = K.el(box, 'k-week');
      var columns = [];
      var NAMES = ['dom', 'lun', 'mar', 'mer', 'gio', 'ven', 'sab'];
      return function(d) {
        var low = Math.min.apply(null, d.days.map(function(x) { return x.min; }));
        var high = Math.max.apply(null, d.days.map(function(x) { return x.max; }));
        d.days.forEach(function(x, n) {
          if (!columns[n]) {
            var column = K.el(week, 'k-day');
            var c = { name: K.el(column, 'k-caption'), icon: K.icon(column, 'sun', 1.7), max: K.el(column, 'k-max') };
            var track = K.el(column, 'k-range');
            c.fill = K.el(track, 'k-rangefill');
            c.min = K.el(column, 'k-min');
            columns[n] = c;
          }
          var p = x.date.split('-');
          var col = columns[n];
          var span = Math.max(1, high - low);
          TB.put(col.name, NAMES[new Date(+p[0], p[1] - 1, +p[2]).getDay()]);
          col.icon.set(K.sky(x.sky));
          TB.put(col.max, Math.round(x.max) + '°');
          TB.put(col.min, Math.round(x.min) + '°');
          col.fill.style.top = (100 * (high - x.max) / span) + '%';
          col.fill.style.bottom = (100 * (x.min - low) / span) + '%';
        });
      };
    },
    sample: { days: ['sole', 'nuvoloso', 'pioggia', 'sereno', 'temporale'].map(function(sky, n) {
      return { date: '2026-12-0' + (n + 1), sky: sky, min: 2 + n % 3, max: 9 + (n * 2) % 5 };
    }) }
  });

  look('sun', 's', 'panel', '#431407', '#1e1b4b', '#fb923c', '#ffedd5', {
    city: true,
    live: true,
    hero: function(box) {
      var arc = K.arc(box, '#fb923c');
      var row = K.el(box, 'k-line k-between');
      var rise = K.el(row, 'k-caption', '—');
      var set = K.el(row, 'k-caption', '—');
      var minutes = function(text) { var p = text.split(':'); return +p[0] * 60 + +p[1]; };
      return function(d) {
        TB.put(rise, '↑ ' + d.sunrise);
        TB.put(set, '↓ ' + d.sunset);
        var now = d.now === undefined ? new Date().getHours() * 60 + new Date().getMinutes() : d.now;
        arc((now - minutes(d.sunrise)) / (minutes(d.sunset) - minutes(d.sunrise)));
      };
    },
    sample: { sunrise: '07:30', sunset: '16:40', now: 700 }
  });

  look('air', 's', 'panel', '#064e3b', '#022c22', '#a7f3d0', '#ecfdf5', {
    city: true,
    live: true,
    hero: function(box) {
      var row = K.el(box, 'k-line');
      K.icon(row, 'leaf', 2.4, '#a7f3d0');
      var value = K.digits(row, 'num', '—');
      var scale = K.scale(box, ['#50f0e6', '#50ccaa', '#f0e641', '#ff5050', '#960032', '#7d2181']);
      return function(d) {
        value(String(d.index));
        scale(Math.min(5, Math.max(0, Math.ceil(d.index / 20) - 1)));
      };
    },
    sample: { index: 34 }
  });

  look('news', 'l', 'paper', '#f5f5f0', '#ecebe4', '#b91c1c', '#111111', {
    light: true,
    hero: function(box) {
      var head = K.el(box, 'k-masthead', 'Notizie');
      return function(d) { TB.put(head, d.source); };
    },
    preview: function(box) {
      K.el(box, 'k-masthead', 'ANSA');
      lines(box, 'k-headline', ['Il titolo di apertura', 'Seconda notizia del giorno', 'In breve dal mondo']);
    }
  });

  look('rates', 'm', 'board', '#052e16', '#031d0e', '#86efac', '#dcfce7', {
    preview: function(box) { lines(box, 'k-led', ['USD 1,08', 'GBP 0,85', 'CHF 0,94']); }
  });

  look('holidays', 'm', 'calendar', '#ffffff', '#fafafa', '#dc2626', '#1f2937', {
    light: true,
    hero: function(box) {
      var month = K.el(box, 'k-month');
      var day = K.el(box, 'k-date');
      return function(d) { TB.put(month, MONTHS[d.month]); TB.put(day, String(d.day)); };
    },
    sample: { month: 11, day: 7 }
  });

  look('noise', 'm', 'panel', '#0f2a2e', '#081a1d', '#5eead4', '#ccfbf1', {
    preview: function(box) {
      var svg = K.drawing(box, '0 0 60 20', 'k-wave');
      K.svg(svg, 'path', { d: 'M0 10 Q5 0 10 10 T20 10 T30 10 T40 10 T50 10 T60 10', fill: 'none', stroke: '#5eead4', 'stroke-width': 2 });
      tiles(box, 'k-pad', ['Fruscio', 'Pioggia', 'Mare']);
    }
  });

  // ---- small things ----

  look('converter', 'm', 'panel', '#1e293b', '#111827', '#a3e635', '#f1f5f9', {
    hero: function(box) { K.el(box, 'k-tape'); },
    preview: function(box) {
      K.el(box, 'k-tape');
      K.el(box, 'k-result', '1,6093 km');
      K.el(box, 'k-caption', '1 miglio');
    }
  });

  look('counter', 's', 'panel', '#111111', '#000000', '#fafafa', '#fafafa', {
    hero: function(box) {
      var value = K.digits(box, 'flip', '0');
      return function(d) { value(String(d.count)); };
    },
    sample: { count: 42 }
  });

  look('password', 'm', 'panel', '#0a0a0a', '#000000', '#22c55e', '#d1fae5', {
    hero: function(box) {
      var strength = K.bar(box, { cells: 3, ac: '#22c55e' });
      return function(d) { strength.set(d.length ? (d.length > 12 ? 1 : 0.67) : 0, d.length > 12 ? '#22c55e' : '#fbbf24'); };
    },
    preview: function(box) {
      K.el(box, 'k-terminal', '$ k7#Rm2Q-pX9!vT4a');
      K.bar(box, { cells: 3, ac: '#22c55e' }).set(1);
    }
  });

  look('dice', 'm', 'felt', '#166534', '#14532d', '#fafafa', '#f0fdf4', {
    hero: function(box) {
      var row = K.el(box, 'k-line k-centre');
      var first = K.die(row);
      var second = K.die(row);
      first.set(1);
      second.set(1);
      return function(d) {
        first.set(d.faces[0]);
        second.el.style.display = d.faces.length > 1 ? 'block' : 'none';
        if (d.faces.length > 1) second.set(d.faces[1]);
      };
    },
    sample: { faces: [3, 5] }
  });

  look('draw', 'm', 'panel', '#312e81', '#1e1b4b', '#fbbf24', '#eef2ff', {
    hero: function(box) {
      var ticket = K.el(box, 'k-golden', '—');
      return function(d) { TB.put(ticket, d.name); };
    },
    sample: { name: 'Giulia' }
  });

  look('metronome', 'm', 'panel', '#44403c', '#292524', '#fcd34d', '#fafaf9', {
    hero: function(box) {
      var row = K.el(box, 'k-line');
      var svg = K.drawing(row, '0 0 100 100', 'k-metro', 6);
      K.svg(svg, 'path', { d: 'M24 96 L38 8 H62 L76 96 Z', fill: '#78350f', stroke: '#a16207', 'stroke-width': 3 });
      var rod = K.svg(svg, 'line', { x1: 50, y1: 86, x2: 50, y2: 18, stroke: '#fcd34d', 'stroke-width': 4, 'stroke-linecap': 'round' });
      var value = K.digits(row, 'num', '90');
      var side = 1;
      return function(d) {
        value(String(d.bpm));
        if (d.beat) side = -side;
        rod.setAttribute('transform', 'rotate(' + (d.running === false ? 0 : 14 * side) + ' 50 86)');
      };
    },
    sample: { bpm: 90, beat: true }
  });

  look('score', 'l', 'board', '#050505', '#050505', '#f59e0b', '#fafafa', {
    preview: function(box) { K.el(box, 'k-score', '3 : 2'); K.el(box, 'k-caption', 'Casa · Ospiti'); }
  });

  look('proverb', 'm', 'paper', '#fdf6e3', '#f6ecd0', '#9a3412', '#3b2f1e', {
    light: true,
    hero: function(box) { K.el(box, 'k-quote', '“'); },
    preview: function(box) {
      K.el(box, 'k-quote', '“');
      K.el(box, 'k-saying', 'Chi va piano va sano e va lontano.');
    }
  });

  look('breathing', 'm', 'panel', '#082f49', '#051c2c', '#7dd3fc', '#e0f2fe', {
    hero: function(box) {
      var circle = K.el(box, 'k-breath');
      var word = K.el(circle, 'k-middle', 'Pronto');
      return function(d) {
        var big = d.step === 0 || d.step === 1;
        circle.style.webkitTransform = circle.style.transform = 'scale(' + (big ? 1 : 0.65) + ')';
        TB.put(word, d.word);
      };
    },
    sample: { step: 0, word: 'Inspira' }
  });

  look('breaks', 'm', 'paper', '#ecfeff', '#cffafe', '#0891b2', '#164e63', {
    light: true,
    hero: function(box) {
      var glass = K.el(box, 'k-glass');
      var water = K.el(glass, 'k-water');
      return function(d) { water.style.height = (100 * K.part(d.fill)) + '%'; };
    },
    sample: { fill: 0.6 }
  });
})();
