(() => {
  const clientsDiv = document.getElementById('clients');
  const tokenBadge = document.getElementById('token-badge');
  const modeBadge = document.getElementById('mode-badge');
  const refreshBtn = document.getElementById('refresh');
  const resetCalBtn = document.getElementById('reset-cal');

  const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

  async function loadDevices() {
    const res = await fetch('/api/devices');
    if (!res.ok) return;
    const list = (await res.json()).devices;
    document.getElementById('devices').innerHTML = list.map((d) => `<div class="button-row" style="justify-content: space-between;">
        <div class="subtitle">${escape(d.name)}<br>dal ${new Date(d.added * 1000).toLocaleDateString()}</div>
        <button class="pill" data-forget="${escape(d.id)}">Dimentica</button>
      </div>`).join('') || '<div class="subtitle">Nessuno</div>';
  }

  document.getElementById('devices').onclick = async (ev) => {
    const id = ev.target.getAttribute('data-forget');
    if (!id) return;
    await fetch('/api/devices/forget', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ id }) });
    load();
  };

  const windowsToggle = document.getElementById('windows-toggle');
  const windowsState = document.getElementById('windows-state');
  const windowsPermission = document.getElementById('windows-permission');
  const windowsNote = document.getElementById('windows-note');
  const windowsHint = document.getElementById('windows-hint');
  let windowsEnabled = false;
  let windowsLocal = true; // set to false when the server refuses a change from here

  async function loadWindows() {
    const res = await fetch('/api/windows');
    if (!res.ok) return;
    const w = await res.json();
    windowsEnabled = w.enabled;
    const available = w.supported || w.screen;
    windowsState.textContent = available ? (w.enabled ? 'Acceso' : 'Spento') : 'Non disponibile su questo computer';
    windowsToggle.setAttribute('aria-pressed', w.enabled ? 'true' : 'false');
    windowsToggle.classList.toggle('is-on', w.enabled);
    windowsPermission.textContent = available && w.enabled && !w.permitted
      ? 'Consenti Registrazione schermo al Terminale in Impostazioni di Sistema → Privacy e sicurezza' : '';
    windowsHint.textContent = w.screen && !w.supported ? 'Su Windows mostra solo lo schermo nel Touchscreen' : '';
    windowsToggle.disabled = !available || w.locked || !windowsLocal;
    windowsNote.textContent = w.locked ? 'Spento: Touchbridge è avviato senza codice'
      : !windowsLocal ? 'Si cambia solo dal computer' : '';
  }

  windowsToggle.onclick = async () => {
    const res = await fetch('/api/windows', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ enabled: !windowsEnabled }) });
    if (res.status === 403) windowsLocal = false;
    loadWindows();
  };

  async function load() {
    loadDevices();
    loadWindows();
    const res = await fetch('/api/status');
    const data = await res.json();
    tokenBadge.textContent = data.pairing_token ? `token ${data.pairing_token}` : 'open';
    modeBadge.textContent = data.mode;
    clientsDiv.innerHTML = data.clients.map(renderClient).join('');
  }

  function renderClient(c) {
    const rtt = c.rtt && c.rtt.avg ? `${Math.round(c.rtt.avg*1000)}ms` : '--';
    return `<div class="controls" style="margin-top:8px;">
      <div class="button-row" style="justify-content: space-between;">
        <div>
          <div class="title" style="font-size:1rem;">${c.id.slice(0,8)} · ${c.ip}</div>
          <div class="subtitle">${escape(c.ua || '')}</div>
          <div class="subtitle">screen ${c.screen.w}x${c.screen.h} dpr ${c.screen.dpr}</div>
        </div>
        <div class="button-row">
          <span class="badge">RTT ${rtt}</span>
          <span class="badge">${c.paired ? 'paired' : 'unpaired'}</span>
          <span class="badge">${c.active ? 'active' : ''}</span>
          ${c.paired
            ? `<button class="pill" onclick="setActive('${c.id}')">Grant control</button>`
            : `<button class="pill pill-strong" data-pair="${c.id}" data-who="${escape(c.ip)}">Abbina</button>`}
        </div>
      </div>
    </div>`;
  }

  clientsDiv.onclick = async (ev) => {
    const id = ev.target.getAttribute('data-pair');
    if (!id) return;
    // A paired device controls the whole computer: ask before letting it in.
    const who = ev.target.getAttribute('data-who');
    if (!confirm(`Abbinare il dispositivo ${who}? Potrà comandare questo computer.`)) return;
    const res = await fetch('/api/clients/pair', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ client_id:id }) });
    if (!res.ok) {
      // The page is read from disk, so it can be newer than the program that is running.
      const detail = (await res.json().catch(() => ({}))).detail;
      alert(detail === 'Not Found' ? 'Riavvia Touchbridge: la versione accesa non conosce ancora questo tasto.'
        : 'Non riuscito: il dispositivo si è scollegato.');
    }
    setTimeout(load, 500); // the device asks to be remembered right after
  };

  window.setActive = async (id) => {
    await fetch('/api/active', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ client_id:id }) });
    load();
  };

  resetCalBtn.onclick = async () => {
    await fetch('/api/calibration/reset', { method:'POST' });
    load();
  };

  refreshBtn.onclick = load;
  load();
})();
