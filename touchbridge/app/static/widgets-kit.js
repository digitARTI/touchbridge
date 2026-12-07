// The shapes the widgets are drawn with (design: docs/superpowers/specs, visual design). ES5.
// Each shape builds its nodes once and returns a function or object that only changes them,
// so a refresh never moves VoiceOver. Sizes are in em: a preview is the same drawing, smaller.
(function() {
  var TB = window.TB;
  var K = TB.kit = {};
  var SVG = 'http://www.w3.org/2000/svg';
  var ROUND = 276.46; // circumference of the r=44 circle

  K.el = function(parent, className, text) {
    var el = document.createElement('div');
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    parent.appendChild(el);
    return el;
  };

  K.svg = function(parent, tag, attrs) {
    var el = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach(function(k) { el.setAttribute(k, attrs[k]); });
    parent.appendChild(el);
    return el;
  };

  function drawing(parent, box, className, size) {
    var svg = K.svg(parent, 'svg', { viewBox: box, 'class': className, 'aria-hidden': 'true', focusable: 'false' });
    if (size) { svg.style.width = size + 'em'; svg.style.height = size + 'em'; }
    return svg;
  }
  K.drawing = drawing;

  K.part = function(fraction) { return Math.max(0, Math.min(1, fraction || 0)); };

  // A gauge with room for a number in the middle. sweep 270 makes it a knob.
  K.ring = function(parent, o) {
    var box = K.el(parent, 'k-ring');
    box.style.width = box.style.height = (o.size || 6) + 'em';
    var svg = drawing(box, '0 0 100 100', 'k-fill');
    var width = o.width || 10;
    var knob = o.sweep === 270;
    var length = knob ? ROUND * 0.75 : ROUND;
    var turn = knob ? 'rotate(135 50 50)' : 'rotate(-90 50 50)';
    var circle = function(colour, dash) {
      return K.svg(svg, 'circle', { cx: 50, cy: 50, r: 44, fill: 'none', stroke: colour, 'stroke-width': width,
        'stroke-linecap': 'round', 'stroke-dasharray': dash, transform: turn });
    };
    circle(o.track || 'rgba(255,255,255,.12)', length + ' ' + ROUND);
    var arc = circle(o.ac, '0 ' + ROUND);
    var needle = knob && K.svg(svg, 'line', { x1: 50, y1: 12, x2: 50, y2: 24, stroke: o.ac, 'stroke-width': 5, 'stroke-linecap': 'round' });
    var middle = K.el(box, 'k-middle');
    var set = function(fraction, colour) {
      var f = K.part(fraction);
      arc.setAttribute('stroke-dasharray', (length * f) + ' ' + ROUND);
      arc.setAttribute('stroke', f < 0.01 ? 'none' : (colour || o.ac));
      if (needle) needle.setAttribute('transform', 'rotate(' + (-135 + 270 * f) + ' 50 50)');
    };
    set(0);
    return { el: box, middle: middle, set: set };
  };

  // A horizontal bar, continuous or made of cells.
  K.bar = function(parent, o) {
    var box = K.el(parent, o.cells ? 'k-cells' : 'k-bar');
    var parts = [];
    var fill;
    if (o.cells) for (var i = 0; i < o.cells; i++) parts.push(K.el(box, 'k-cell'));
    else { fill = K.el(box, 'k-barfill'); fill.style.width = '0%'; }
    var set = function(fraction, colour) {
      var f = K.part(fraction);
      if (fill) { fill.style.width = (100 * f) + '%'; fill.style.background = colour || o.ac; return; }
      var lit = Math.round(f * parts.length);
      parts.forEach(function(part, n) {
        part.style.width = (100 / parts.length - 2) + '%';
        part.style.background = n < lit ? (colour || o.ac) : 'rgba(255,255,255,.12)';
      });
    };
    set(0);
    return { el: box, set: set };
  };

  // The recent past as a line.
  K.spark = function(parent, colours) {
    var svg = drawing(parent, '0 0 100 30', 'k-spark');
    svg.setAttribute('preserveAspectRatio', 'none');
    var history = colours.map(function() { return []; });
    var area = K.svg(svg, 'polygon', { fill: colours[0], 'fill-opacity': '.18', points: '' });
    var lines = colours.map(function(colour) {
      return K.svg(svg, 'polyline', { fill: 'none', stroke: colour, 'stroke-width': 1.5, points: '' });
    });
    return function(values) {
      var most = 1;
      values.forEach(function(v, n) { history[n].push(v); if (history[n].length > 20) history[n].shift(); });
      history.forEach(function(h) { h.forEach(function(v) { most = Math.max(most, v); }); });
      history.forEach(function(h, n) {
        var points = h.map(function(v, i) {
          return (h.length < 2 ? 0 : i * 100 / (h.length - 1)).toFixed(1) + ',' + (28 - 26 * v / most).toFixed(1);
        }).join(' ');
        lines[n].setAttribute('points', points);
        if (n === 0) area.setAttribute('points', '0,30 ' + points + ' 100,30');
      });
    };
  };

  // A clock face with hands; seconds are drawn only when asked.
  K.dial = function(parent, o) {
    var svg = drawing(parent, '0 0 100 100', 'k-dial', o.size || 6);
    var face = K.svg(svg, 'circle', { cx: 50, cy: 50, r: 48, fill: o.face });
    var marks = [];
    for (var i = 0; i < 12; i++) {
      marks.push(K.svg(svg, 'line', { x1: 50, y1: 6, x2: 50, y2: 12, stroke: o.hands,
        'stroke-width': i % 3 ? 1.5 : 3, transform: 'rotate(' + (30 * i) + ' 50 50)' }));
    }
    var hand = function(to, width, colour) {
      return K.svg(svg, 'line', { x1: 50, y1: 50, x2: 50, y2: to, stroke: colour, 'stroke-width': width, 'stroke-linecap': 'round' });
    };
    var hours = hand(28, 5, o.hands);
    var minutes = hand(18, 3.5, o.hands);
    var seconds = o.seconds && hand(12, 1.5, o.seconds);
    var pin = K.svg(svg, 'circle', { cx: 50, cy: 50, r: 3, fill: o.hands });
    var set = function(h, m, s) {
      hours.setAttribute('transform', 'rotate(' + ((h % 12) * 30 + m / 2) + ' 50 50)');
      minutes.setAttribute('transform', 'rotate(' + (m * 6) + ' 50 50)');
      if (seconds) seconds.setAttribute('transform', 'rotate(' + ((s || 0) * 6) + ' 50 50)');
    };
    set.colours = function(back, ink) {
      face.setAttribute('fill', back);
      marks.concat([hours, minutes]).forEach(function(line) { line.setAttribute('stroke', ink); });
      pin.setAttribute('fill', ink);
    };
    return set;
  };

  // A number as on a flip board, a liquid crystal or a dotted board.
  K.digits = function(parent, style, text) {
    var el = K.el(parent, 'k-' + style, text);
    return function(value) { TB.put(el, value); };
  };

  var ICONS = {
    bolt: 'M13 2 4 14h7l-1 8 9-12h-7z',
    plug: 'M9 2v6M15 2v6M6 8h12v3a6 6 0 0 1-12 0zM12 17v5',
    wifi: 'M2 9a15 15 0 0 1 20 0M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M12 20h.01',
    bell: 'M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0',
    sun: 'M12 8a4 4 0 1 0 .01 0M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4',
    moon: 'M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z',
    cloud: 'M7 18h10a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.5A3.3 3.3 0 0 0 7 18z',
    rain: 'M7 15h10a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.5A3.3 3.3 0 0 0 7 15zM8 21l1-2M12 21l1-2M16 21l1-2',
    snow: 'M7 15h10a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.5A3.3 3.3 0 0 0 7 15zM8 20h.01M12 21h.01M16 20h.01',
    storm: 'M7 14h10a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.5A3.3 3.3 0 0 0 7 14zM12 15l-2 4h4l-2 4',
    fog: 'M4 10h16M6 14h12M4 18h16',
    drop: 'M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z',
    leaf: 'M5 19C5 10 11 4 20 4c0 9-6 15-15 15zM5 19l8-8',
    power: 'M12 2v9M6.3 6.3a8 8 0 1 0 11.4 0',
    restart: 'M4 12a8 8 0 1 0 2.3-5.7M4 4v4h4',
    cup: 'M4 9h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2',
    steam: 'M8 2q1.5 1.5 0 3M12 2q1.5 1.5 0 3',
    speaker: 'M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 0 1 0 6',
    headphones: 'M4 15v-3a8 8 0 0 1 16 0v3M4 15h3v5H4zM17 15h3v5h-3z',
    globe: 'M12 3a9 9 0 1 0 .01 0M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
    phone: 'M7 2h10v20H7zM11 18h2',
    tablet: 'M4 2h16v20H4zM11 18h2',
    down: 'M12 4v16M6 14l6 6 6-6',
    up: 'M12 20V4M6 10l6-6 6 6',
    left: 'M15 5l-7 7 7 7',
    right: 'M9 5l7 7-7 7'
  };

  K.icon = function(parent, name, size, colour) {
    var svg = drawing(parent, '0 0 24 24', 'k-icon', size || 1.6);
    if (colour) svg.style.color = colour;
    var path = K.svg(svg, 'path', { d: ICONS[name], fill: 'none', stroke: 'currentColor', 'stroke-width': 2,
      'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
    return { el: svg, set: function(other) { path.setAttribute('d', ICONS[other]); } };
  };

  // An icon in front of the words of a button.
  K.mark = function(button, name, size) {
    var icon = K.icon(button, name, size);
    button.insertBefore(icon.el, button.firstChild);
    return button;
  };

  K.sky = function(words) {
    var text = String(words).toLowerCase();
    if (/temporal/.test(text)) return 'storm';
    if (/nev/.test(text)) return 'snow';
    if (/piogg|rovesc|pioviggin/.test(text)) return 'rain';
    if (/nebbi/.test(text)) return 'fog';
    if (/nuvol|copert/.test(text)) return 'cloud';
    return 'sun';
  };

  var PIPS = [[22, 22], [78, 22], [22, 50], [50, 50], [78, 50], [22, 78], [78, 78]];
  var FACES = [[], [3], [0, 6], [0, 3, 6], [0, 1, 5, 6], [0, 1, 3, 5, 6], [0, 1, 2, 4, 5, 6]];

  // A die face (1-6) or, for a letter, a coin.
  K.die = function(parent) {
    var box = K.el(parent, 'k-die');
    var dots = PIPS.map(function(p) {
      var dot = K.el(box, 'k-pip');
      dot.style.left = p[0] + '%';
      dot.style.top = p[1] + '%';
      return dot;
    });
    var letter = K.el(box, 'k-coinletter');
    return { el: box, set: function(face) {
      var coin = typeof face === 'string';
      box.className = coin ? 'k-die k-coin' : 'k-die';
      TB.put(letter, coin ? face : '');
      dots.forEach(function(dot, n) { dot.style.display = !coin && FACES[face].indexOf(n) >= 0 ? 'block' : 'none'; });
    } };
  };

  // The path of the sun, with the sun where it is now (0 sunrise, 1 sunset).
  K.arc = function(parent, colour) {
    var svg = drawing(parent, '0 0 100 52', 'k-arc');
    K.svg(svg, 'path', { d: 'M5 48 A45 45 0 0 1 95 48', fill: 'none', stroke: 'currentColor', 'stroke-opacity': '.5', 'stroke-dasharray': '2 3' });
    K.svg(svg, 'line', { x1: 0, y1: 48, x2: 100, y2: 48, stroke: 'currentColor', 'stroke-opacity': '.4' });
    var sun = K.svg(svg, 'circle', { cx: 5, cy: 48, r: 5, fill: colour });
    return function(f) {
      var up = f >= 0 && f <= 1;
      var at = K.part(f);
      sun.setAttribute('cx', 50 - 45 * Math.cos(Math.PI * at));
      sun.setAttribute('cy', 48 - (up ? 45 * Math.sin(Math.PI * at) : 0));
      sun.setAttribute('fill-opacity', up ? '1' : '.3');
    };
  };

  // Six steps of colour with a pointer on one.
  K.scale = function(parent, colours) {
    var box = K.el(parent, 'k-scale');
    var pointer = K.el(box, 'k-pointer');
    colours.forEach(function(colour) { K.el(box, 'k-step').style.background = colour; });
    return function(step) { pointer.style.left = ((step + 0.5) * 100 / colours.length) + '%'; };
  };
})();
