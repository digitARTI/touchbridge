(function() {
  var KEY = 'tb.wintabs';
  var MAX = 6;

  function create(storage) {
    var tabs = [];
    var active = null;
    var viewing = null;   // the tab in view, not saved: null while the grid is open

    function indexOf(id) {
      for (var i = 0; i < tabs.length; i++) {
        if (tabs[i].id === id) return i;
      }
      return -1;
    }

    function save() {
      try {
        if (!storage) return;
        var out = [];
        for (var i = 0; i < tabs.length; i++) {
          out.push({ id: tabs[i].id, app: tabs[i].app, title: tabs[i].title });
        }
        storage.setItem(KEY, JSON.stringify({ tabs: out, active: active }));
      } catch (e) {}
    }

    // Window ids are positive integers, as the server's win_tabs takes them.
    function validId(id) {
      return typeof id === 'number' && isFinite(id) && id > 0 && Math.floor(id) === id;
    }

    function restore() {
      try {
        if (!storage) return;
        var raw = storage.getItem(KEY);
        if (!raw) return;
        var data = JSON.parse(raw);
        if (!data || typeof data !== 'object' || !data.tabs || typeof data.tabs.length !== 'number') return;
        for (var i = 0; i < data.tabs.length && tabs.length < MAX; i++) {
          var t = data.tabs[i];
          if (!t || !validId(t.id) || typeof t.app !== 'string' || typeof t.title !== 'string') continue;
          if (indexOf(t.id) >= 0) continue;
          tabs.push({ id: t.id, app: t.app, title: t.title, changed: false, gone: false });
        }
        if (validId(data.active) && indexOf(data.active) >= 0) active = data.active;
      } catch (e) {
        tabs = [];
        active = null;
      }
    }

    function list() {
      var out = [];
      for (var i = 0; i < tabs.length; i++) {
        var t = tabs[i];
        out.push({ id: t.id, app: t.app, title: t.title, changed: t.changed, gone: t.gone });
      }
      return out;
    }

    function setActive(id) {
      var i = id === null || id === undefined ? -1 : indexOf(id);
      if (i < 0) {
        active = null;
      } else {
        active = id;
        tabs[i].changed = false;
      }
      viewing = active;
      save();
    }

    // No tab in view (id null): the active one stays saved, but it may change too.
    function view(id) {
      var i = id === null || id === undefined ? -1 : indexOf(id);
      viewing = i < 0 ? null : id;
      if (i >= 0) tabs[i].changed = false;
    }

    function add(w) {
      var i = indexOf(w.id);
      if (i >= 0) {
        setActive(w.id);
        return 'present';
      }
      if (tabs.length >= MAX) return 'full';
      tabs.push({ id: w.id, app: w.app, title: w.title, changed: false, gone: false });
      setActive(w.id);
      return 'added';
    }

    function remove(id) {
      var i = indexOf(id);
      if (i < 0) return active;
      tabs.splice(i, 1);
      if (active === id) {
        if (i > 0) active = tabs[i - 1].id;
        else if (tabs.length) active = tabs[0].id;
        else active = null;
        if (active !== null) tabs[indexOf(active)].changed = false;
      }
      if (viewing === id) viewing = active;
      save();
      return active;
    }

    function mark(m) {
      if (!m) return;
      var i = indexOf(m.id);
      if (i < 0) return;
      var t = tabs[i];
      if (m.state === 'changed') {
        if (m.id !== viewing) t.changed = true;
      } else if (m.state === 'gone') {
        t.gone = true;
      } else if (m.state === 'back') {
        t.gone = false;
      } else if (m.state === 'title') {
        if (typeof m.app === 'string') t.app = m.app;
        if (typeof m.title === 'string') t.title = m.title;
      }
      save();
    }

    function sync(windows) {
      var byId = {};
      for (var j = 0; j < windows.length; j++) byId[windows[j].id] = windows[j];
      for (var i = 0; i < tabs.length; i++) {
        var w = byId.hasOwnProperty(tabs[i].id) ? byId[tabs[i].id] : null;
        if (w) {
          tabs[i].gone = false;
          if (typeof w.app === 'string') tabs[i].app = w.app;
          if (typeof w.title === 'string') tabs[i].title = w.title;
        } else {
          tabs[i].gone = true;
        }
      }
      save();
    }

    function ids() {
      var out = [];
      for (var i = 0; i < tabs.length; i++) out.push(tabs[i].id);
      return out;
    }

    function label(tab) {
      var s = tab.app + ', ' + tab.title;
      if (tab.gone) s += ', non disponibile';
      else if (tab.changed) s += ', cambiata';
      return s;
    }

    restore();

    return {
      MAX: MAX,
      list: list,
      active: function() { return active; },
      add: add,
      remove: remove,
      setActive: setActive,
      view: view,
      mark: mark,
      sync: sync,
      has: function(id) { return indexOf(id) >= 0; },
      ids: ids,
      label: label
    };
  }

  window.TBWinTabs = { create: create };
})();
