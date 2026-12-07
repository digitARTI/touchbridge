// News from outside. The computer fetches it: old Safari cannot reach many sites. ES5.
(function() {
  var TB = window.TB;

  function day(text) {
    var p = text.split('-');
    var d = new Date(+p[0], p[1] - 1, +p[2]);
    return TB.dateText(d).replace(/ \d{4}$/, '');
  }

  // A widget about a city, shared by the weather ones: the city is written once.
  function place(id, title, name, show) {
    TB.widget(id, 'mondo', title, function(w) {
      var city = w.input('Città', 'text', cityName());
      var search;
      var chip;
      // Once a city is chosen the field folds away behind one button.
      function fold(open) {
        var name = cityName();
        city.parentNode.classList.toggle('hidden', !open);
        search.classList.toggle('hidden', !open);
        chip.textContent = 'Città: ' + name;
        chip.classList.toggle('hidden', !name);
        chip.setAttribute('aria-expanded', open ? 'true' : 'false');
      }
      var out = w.add(document.createElement('div'));
      out.className = id === 'forecast' ? 'facts spoken' : 'facts';
      function load(loud) {
        var wanted = cityName();
        city.value = wanted;
        if (!wanted) return;
        w.ask(name, { city: wanted }, function(d) {
          var texts = [d.place].concat(show(d));
          w.draw(d);
          w.lines(out, texts);
          if (loud) w.speak(texts.join('. '));
        }, loud);
      }
      function choose() {
        TB.save('tbw.city', city.value);
        fold(!city.value);
        load(true);
      }
      search = w.button('Cerca', choose);
      chip = w.button('', function() { fold(chip.getAttribute('aria-expanded') !== 'true'); });
      fold(!cityName());
      city.onkeydown = function(ev) { if (ev.keyCode === 13) choose(); };
      w.refresh(function() { load(false); }, 900000);
    });
  }

  function cityName() { return TB.load('tbw.city', ''); }

  place('weather', 'Meteo di adesso', 'weather', function(d) {
    return [Math.round(d.temperature) + ' gradi, ' + d.sky,
      'Percepiti ' + Math.round(d.feels) + ' gradi',
      'Umidità ' + d.humidity + '%, vento ' + Math.round(d.wind) + ' km/h'];
  });

  place('forecast', 'Previsioni della settimana', 'forecast', function(d) {
    return d.days.map(function(x) {
      return day(x.date) + ': ' + x.sky + ', da ' + Math.round(x.min) + ' a ' + Math.round(x.max) + ' gradi' +
        (x.rain === null ? '' : ', pioggia ' + x.rain + '%');
    });
  });

  place('sun', 'Alba e tramonto', 'sun', function(d) {
    return ['Alba alle ' + d.sunrise, 'Tramonto alle ' + d.sunset];
  });

  place('air', 'Qualità dell’aria', 'air', function(d) {
    return ['Indice europeo ' + d.index + ': ' + d.quality,
      'Polveri PM10 ' + TB.number(d.pm10) + ', PM2,5 ' + TB.number(d.pm25)];
  });

  TB.widget('news', 'mondo', 'Notizie', function(w) {
    var source = w.select('Fonte', [['ansa', 'ANSA'], ['rainews', 'Rai News'], ['bbc', 'BBC (in inglese)']], w.get('source', 'ansa'));
    var list = w.list();
    function load(loud) {
      var names = { ansa: 'ANSA', rainews: 'Rai News', bbc: 'BBC' };
      w.draw({ source: names[source.value] });
      w.ask('news', { source: source.value }, function(d) {
        if (w.changed(list, d.titles)) d.titles.forEach(function(title) { w.line(list, title); });
        if (loud) w.speak('Notizie aggiornate');
      }, loud);
    }
    source.onchange = function() { w.set('source', source.value); load(true); };
    w.refresh(function() { load(false); }, 600000);
  });

  var CURRENCIES = [['EUR', 'Euro'], ['USD', 'Dollaro USA'], ['GBP', 'Sterlina'], ['CHF', 'Franco svizzero'],
    ['JPY', 'Yen'], ['CNY', 'Yuan'], ['CAD', 'Dollaro canadese'], ['AUD', 'Dollaro australiano']];

  TB.widget('rates', 'mondo', 'Cambio valute', function(w) {
    var amount = w.input('Quanto', 'text', w.get('amount', '1'));
    var base = w.select('Valuta', CURRENCIES, w.get('base', 'EUR'));
    var list = w.list();
    var date = w.text('', 'card-hint');
    var rates = null;
    function draw() {
      var n = parseFloat(String(amount.value).replace(',', '.'));
      var texts = !rates || isNaN(n) ? [] : CURRENCIES.filter(function(c) { return rates[c[0]]; }).map(function(c) {
        return c[1] + ': ' + TB.number(Math.round(n * rates[c[0]] * 100) / 100);
      });
      if (w.changed(list, texts)) texts.forEach(function(text) { w.line(list, text); });
    }
    function load(loud) {
      w.ask('rates', { base: base.value }, function(d) {
        rates = d.rates;
        TB.put(date, 'Cambi BCE del ' + day(d.date));
        draw();
        if (loud) w.speak('Cambi aggiornati');
      }, loud);
    }
    amount.oninput = function() { w.set('amount', amount.value); draw(); };
    base.onchange = function() { w.set('base', base.value); rates = null; draw(); load(true); };
    w.refresh(function() { load(false); }, 3600000);
  });
})();
