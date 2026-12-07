# Touchbridge

![Touchbridge: un iPad con la dashboard dei widget e due telefoni con il catalogo dei widget e i tasti multimediali](assets/glance.jpg)

**Un vecchio iPad, un telefono o qualsiasi browser sulla stessa rete diventa il telecomando del tuo Mac o PC Windows.**

| A colpo d'occhio | |
|---|---|
| **Cosa fa** | Mouse (touchpad o touchscreen), tasti multimediali e una dashboard con 50 widget |
| **Computer** | macOS, Windows 10/11 |
| **Installazione** | Un comando, senza diritti di amministratore |
| **Dispositivo** | Safari da iOS 9 o un browser recente, senza installare app |
| **Privacy** | Nessun account e nessun cloud: il server gira sul tuo computer |
| **Accessibilità** | Tasti, Widget e Dashboard sono pensati anche per VoiceOver; touchpad e touchscreen no |
| **Lingua** | Interfaccia in italiano |
| **Licenza** | [MIT](LICENSE) |

[Installazione](#installazione) · [Collegare un dispositivo](#collegare-un-dispositivo) · [Le pagine](#le-pagine) · [Pannello admin](#pannello-admin) · [Sicurezza](#sicurezza) · [Problemi comuni](#problemi-comuni) · [Sviluppo](#sviluppo)

> **Attenzione.** Un dispositivo abbinato comanda davvero il computer: muove il mouse, scrive, legge gli appunti, lo spegne. Usa Touchbridge solo su reti di cui ti fidi e leggi la sezione [Sicurezza](#sicurezza).

## Installazione
Serve un Mac o un PC Windows (per Linux c'è solo lo scheletro), sulla stessa rete del dispositivo.

**Mac**, nel Terminale:
```bash
curl -LsSf https://raw.githubusercontent.com/digitARTI/touchbridge/main/install.sh | sh
```

**Windows**, in PowerShell:
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/digitARTI/touchbridge/main/install.ps1 | iex"
```

Alla fine sulla scrivania c'è **Touchbridge**: doppio clic, e si apre una finestra con l'indirizzo, il codice e il QR. Chiudendola il server si ferma.

La prima volta:
- **Mac:** consenti il Terminale in Impostazioni di Sistema → Privacy e sicurezza → **Accessibilità**. Senza, mouse e tasti non fanno nulla.
- **Windows:** quando il firewall lo chiede, consenti solo le **reti private**.

Sul Mac alcuni widget fanno comparire altre richieste la prima volta che li usi: **Automazione** per riavviare, spegnere e leggere il brano di Musica o Spotify, e **Notifiche** per i promemoria.

**Cosa fa lo script.** Se manca, scarica [uv](https://docs.astral.sh/uv/) da astral.sh; con uv scarica Python 3.12 (se serve) e le librerie, nella cartella del tuo utente. Non chiede diritti di amministratore. Stai eseguendo un programma preso da internet: se preferisci, leggi prima [install.sh](install.sh) o [install.ps1](install.ps1).

**Aggiornare:** chiudi Touchbridge e ripeti lo stesso comando.

**Disinstallare.** Esegui il comando del tuo sistema, poi elimina l'icona dalla scrivania e, se vuoi cancellare anche i tuoi dati, la cartella `.touchbridge` nella cartella del tuo utente.

Mac:
```bash
~/.local/bin/uv tool uninstall touchbridge
```
Windows (PowerShell):
```powershell
& "$env:USERPROFILE\.local\bin\uv.exe" tool uninstall touchbridge
```
Se avevi già `uv` installato per conto tuo, basta `uv tool uninstall touchbridge`.

### Installazione a mano
Serve **Python 3.11 o 3.12**: le versioni più recenti non vanno, alcune librerie fissate non le supportano.
```bash
git clone https://github.com/digitARTI/touchbridge.git
cd touchbridge
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --port 8000
```
Su Windows: `py -3.12 -m venv .venv`, poi `.venv\Scripts\python` al posto di `.venv/bin/python` (e `-m pip` per installare).

### Note su Windows
- Windows non lascia comandare le finestre avviate come amministratore né le richieste di conferma (UAC).
- Il supporto è nuovo: installazione, server, audio, appunti e informazioni di sistema sono provati; mouse e tasti vanno ancora verificati davanti al PC.

## Collegare un dispositivo
All'avvio il server stampa l'indirizzo, il codice di 6 caratteri e un QR.

1. Sul dispositivo apri l'indirizzo e scrivi il codice. In alternativa, sul computer apri `http://127.0.0.1:8000/admin` e premi **Abbina** accanto al dispositivo.
2. Il dispositivo viene ricordato: il codice non serve più, anche se riavvii il server.

**Schermo intero su iPad e iPhone:** in Safari tocca Condividi → *Aggiungi a Home* e avvia Touchbridge dall'icona. La prima volta chiede di nuovo il codice, perché l'icona non condivide la memoria di Safari. L'icona conserva l'indirizzo: sul Mac usa `http://nome-del-mac.local:8000`, che non cambia.

## Le pagine
Si passa da una all'altra scorrendo la barra in alto (o la pagina stessa, tranne sul Mouse).

- **Mouse** — touchpad (trascina, tocca per il clic, due dita per scorrere) o touchscreen (il cursore va dove tocchi; *Calibra* lo affina). Tasti Sinistro, Destro, Trascina.
- **Tasti** — musica, volume, microfono, blocco, screenshot, app, finestre e scrivanie.
- **Widget** — il catalogo, con l'anteprima di ognuno: un tocco lo aggiunge o lo toglie.
- **Dashboard** — i widget scelti.

### I 50 widget
| Gruppo | Widget |
|---|---|
| Stato del computer | batteria, processore, memoria, dischi, velocità di rete, Wi‑Fi e indirizzo, acceso da, programmi più pesanti, internet, dispositivi collegati |
| Tempo | promemoria sul computer, orologio, orologi del mondo, timer, cronometro, pomodoro, giorni mancanti, note, cose da fare, calcolatrice |
| Comandi | volume, luminosità, sospendi e spegni, tieni sveglio, appunti, scrivi sul computer, apri un sito, preferiti, copia e incolla, presentazioni |
| Media e mondo | in riproduzione, casse o cuffie, meteo, previsioni, alba e tramonto, qualità dell'aria, notizie, cambi, ricorrenze, suoni rilassanti |
| Utilità | convertitore, contatore, password, dado e moneta, estrazione, metronomo, segnapunti, proverbio, respirazione, pause e acqua |

**Limiti**
- La luminosità si regola solo sugli schermi integrati.
- Su Windows *casse o cuffie* apre il pannello di scelta di Windows.
- Sul Mac *in riproduzione* vede solo Musica e Spotify, e le versioni recenti di macOS non rivelano il nome della rete Wi‑Fi.
- Promemoria sul computer, spegnimento programmato e *tieni sveglio* vivono nel server: se lo chiudi si perdono.
- Uno spegnimento programmato che il computer salta perché era in stop viene annullato.

**Preferiti.** Il widget apre le voci di `~/.touchbridge/favorites.json`, che si scrive a mano sul computer. Senza il file offre Download, Documenti, Immagini e Scrivania.
```json
{ "Posta": "https://mail.example.com", "Foto": "/Users/nome/Pictures" }
```

**Servizi esterni.** Solo se usi quei widget, il computer (non il dispositivo) contatta: Open‑Meteo (gli invia il nome della città che scrivi), Frankfurter per i cambi, ANSA, Rai News e BBC per i titoli. Il widget *internet* apre una connessione a `1.1.1.1`.

## Pannello admin
Sul computer dove gira Touchbridge apri `http://127.0.0.1:8000/admin`. Mostra il codice e i dispositivi collegati, con indirizzo, browser e tempo di risposta.

- **Abbina** fa entrare un dispositivo in attesa, senza scrivere il codice.
- **Grant control** passa il controllo a un altro dispositivo abbinato.
- **Dimentica** toglie un dispositivo ricordato: dovrà abbinarsi di nuovo, e il codice cambia.
- **Reset calibration** azzera la calibrazione del touchscreen.
- **Refresh** aggiorna l'elenco: la pagina non lo fa da sola.

## Cosa resta salvato sul computer
Nella cartella `~/.touchbridge/`:
- `devices.json` — i dispositivi ricordati (solo l'impronta delle loro chiavi). Si tolgono da `/admin`.
- `dashboard.json` — la Dashboard: widget scelti, note, liste, città e impostazioni, in chiaro. Una per computer, condivisa dai dispositivi abbinati.
- `favorites.json` — i tuoi preferiti, se lo crei.

## Sicurezza
- **Il traffico è in chiaro (HTTP).** Chi controlla o intercetta la rete può leggere codice, chiavi e ciò che scrivi, o alterare la pagina. È il prezzo del funzionare su iPad vecchi: non usarlo su Wi‑Fi pubblici e non esporlo a internet.
- La chiave di un dispositivo ricordato non scade. Se sospetti che qualcuno l'abbia intercettata, toglilo da `/admin`.
- Il codice cambia a ogni avvio, e anche quando fai dimenticare un dispositivo (salvo se l'hai scelto con `--token`: in quel caso chi lo conosce può rientrare). Quello nuovo si legge in `/admin`.
- Dopo 10 tentativi sbagliati in un minuto un indirizzo viene bloccato (100 in tutta la rete).
- Le pagine di altri siti non possono collegarsi né inviare richieste. Il server risponde solo se lo raggiungi con un indirizzo IP o un nome di rete locale (`nome`, `nome.local`, `.lan`, `.home`).
- Comanda un dispositivo alla volta. La scelta si cambia da `/admin`.
- Il pannello `/admin` risponde solo dal computer stesso. `--admin-open` lo apre alla rete, ma il codice, l'abbinamento senza codice e i dispositivi ricordati restano solo locali.
- Il dispositivo può chiedere solo azioni di un elenco fisso: non può eseguire comandi né scegliere percorsi.
- `--insecure-open` toglie il codice: **chiunque sulla rete comanda il computer**. Da non usare.

## Opzioni
Si aggiungono al comando di avvio. Con l'installazione automatica si passano all'icona da terminale, per esempio sul Mac `~/Desktop/Touchbridge.command --port 9000`.
```
--port 8000          porta
--bind 0.0.0.0       indirizzo su cui ascoltare
--token ABC123       codice fisso invece di uno nuovo (almeno 6 caratteri)
--pair-length 8      lunghezza del codice generato (almeno 6)
--debug              scrive ogni evento
--admin-open         pannello admin raggiungibile dalla rete
--insecure-open      nessun codice (sconsigliato)
```

## Sviluppo
Dopo l'[installazione a mano](#installazione-a-mano):
```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m unittest
node --test tests/*.test.js
```
I test non muovono il mouse e non toccano il sistema. Su Windows quelli specifici del Mac vengono saltati.

`client.js` e `widgets*.js` restano **ES5** e il CSS evita `gap`, `inset` e `grid`, per Safari 9: un test lo controlla. Se cambi `requirements.txt`, aggiorna anche `pyproject.toml` (un altro test lo ricorda).

### Dove sta cosa
| File in `touchbridge/app/` | Contenuto |
|---|---|
| `main.py`, `session.py`, `devices.py`, `dashboard.py` | server, abbinamento, dispositivi ricordati, Dashboard salvata |
| `input/` | mouse per macOS e Windows |
| `actions.py`, `windows_actions.py`, `desktop.py`, `win32.py` | pagina Tasti e chiamate di sistema |
| `hostwidgets.py` | elenco fisso delle richieste dei widget e controllo degli argomenti |
| `host_mac.py`, `host_windows.py`, `netwidgets.py` | cosa fanno davvero quelle richieste |
| `static/client.js` | connessione, mouse, tasti, pagine |
| `static/widgets.js` | schede, catalogo, copia della Dashboard |
| `static/widgets-*.js` | i 50 widget; `widgets-kit.js` e `widgets-looks.js` ne disegnano l'aspetto |

### Protocollo
Messaggi JSON sul WebSocket `/ws`. Un dispositivo non abbinato può solo abbinarsi (`hello`, `auth`, `pong`).

| Dal dispositivo | Risposta del server |
|---|---|
| `hello {device_id, screen_w, screen_h, dpr}` | |
| | `config {paired, active, client_id, token_required, apps, widgets, …}` |
| `auth {key}` | `auth {ok}` |
| `remember` | `remember {key}` |
| `touch {mode, dx, dy, x, y, action}`, `buttons {button, action}`, `scroll {dx, dy}` | |
| `action {name}` | `state {volume, muted, mic_muted}` oppure `state {error}` |
| `widget {req, name, args}` | `widget {req, data}` oppure `widget {req, error}` |
| `dashboard_get` | `dashboard {saved}` |
| `dashboard_set {values}` | agli altri abbinati: `dashboard_changed {values}` |
| `pong {id, t0}` | in risposta al `ping` periodico |

| Richiesta HTTP | Chi può |
|---|---|
| `GET /` | chiunque in rete |
| `POST /api/pair`, `POST /api/calibration` | la pagina di Touchbridge (codice, o dispositivo già abbinato) |
| `GET /admin`, `GET /api/status`, `POST /api/active`, `POST /api/calibration/reset` | il computer (la rete solo con `--admin-open`) |
| `POST /api/clients/pair`, `GET /api/devices`, `POST /api/devices/forget`, `GET /qr.png` | solo il computer |

## Problemi comuni
- **La pagina non si apre:** stessa rete? il firewall consente la porta?
- **Il cursore non si muove (Mac):** togli e rimetti il permesso Accessibilità.
- **L'icona si apre e dà subito un errore sulla porta già in uso:** Touchbridge è già acceso, o un altro programma usa la porta. Chiudi l'altra finestra o usa `--port`.
- **I widget restano vuoti o dicono di riavviare:** il server è acceso da prima di un aggiornamento. Chiudilo e riaprilo.
- **Chiede di nuovo il codice a ogni visita:** Safari è in navigazione privata, o cancella i dati dei siti.
- **Dopo un cambio di rete l'indirizzo non va più:** guarda quello nuovo nella finestra di Touchbridge.

## Licenza
[MIT](LICENSE) © 2026 digitARTI
