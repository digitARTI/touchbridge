# Touchbridge

![Touchbridge: un iPad con la dashboard dei widget e due telefoni con il catalogo dei widget e i tasti multimediali](assets/glance.jpg)

**Un vecchio iPad, un telefono o qualsiasi browser sulla stessa rete diventa il telecomando del tuo Mac o PC Windows.**

<p align="center"><img src="https://raw.githubusercontent.com/digitARTI/touchbridge/glancecard/glancecard/touchbridge.svg" width="880" alt="touchbridge a colpo d'occhio, aggiornato ogni giorno: commit degli ultimi 30 giorni, release, stelle, segnalazioni e richieste di modifica, un anno di commit, il ritmo della settimana, i linguaggi, gli ultimi commit e le ultime release, chi ha contribuito. Le scritte della scheda sono in inglese." /><br>
<sub>Scheda fatta con <a href="https://github.com/gfazioli/glancecard">glancecard</a> · aggiornata ogni giorno</sub></p>

| A colpo d'occhio | |
|---|---|
| **Cosa fa** | Mouse (touchpad, o touchscreen con lo schermo del computer sotto il dito), tasti multimediali, una dashboard con 50 widget e le finestre del computer |
| **Computer** | macOS, Windows 10/11 |
| **Installazione** | Un comando, senza diritti di amministratore |
| **Dispositivo** | Safari da iOS 9, Chrome da Android 4.4 o un browser recente, senza installare app |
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
- **Mac, per Finestre:** consenti il Terminale anche in **Registrazione schermo**. Serve solo se accendi Finestre; accendendola macOS lo chiede da sé. Senza Accessibilità la finestra non viene portata in primo piano e i tocchi vengono scartati.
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
- Windows non lascia comandare le finestre avviate come amministratore né le richieste di conferma (UAC): da Touchbridge non si usano, né col mouse né col Touchscreen. Se Windows rifiuta del tutto i tocchi, il Touchscreen manda clic del mouse.
- L'installazione porta anche Pillow, che serve a mostrare lo schermo nel Touchscreen.
- Provati su Windows 10 da un tablet: installazione, server, audio, appunti, informazioni di sistema, Touchscreen con lo schermo (tocco, clic destro, trascinamento, scorrimento con inerzia) e Finestre. La pagina Tasti va ancora verificata davanti al PC.

## Collegare un dispositivo
All'avvio il server stampa l'indirizzo, il codice di 6 caratteri e un QR.

1. Sul dispositivo apri l'indirizzo e scrivi il codice. In alternativa, sul computer apri `http://127.0.0.1:8000/admin` e premi **Abbina** accanto al dispositivo.
2. Il dispositivo viene ricordato: il codice non serve più, anche se riavvii il server.

**Schermo intero su iPad e iPhone:** in Safari tocca Condividi → *Aggiungi a Home* e avvia Touchbridge dall'icona. La prima volta chiede di nuovo il codice, perché l'icona non condivide la memoria di Safari. L'icona conserva l'indirizzo: sul Mac usa `http://nome-del-mac.local:8000`, che non cambia.

## Le pagine
Si passa da una all'altra toccando le icone in alto, ognuna col suo nome (o scorrendo la pagina stessa, tranne sul Mouse).

- **Mouse** — a destra in alto scegli fra touchpad (icona del trackpad) e touchscreen (icona dello schermo). Touchpad (trascina, tocca per il clic, due dita per scorrere; alzando le dita lo scorrimento continua e rallenta da solo, un tocco lo ferma) o touchscreen (il cursore va dove tocchi). Tasti Sinistro, Destro, Trascina.
  - **Touchscreen con lo schermo.** Con **Vedere il computer** accesa in `/admin` (anche su Windows), la barra e i tasti spariscono e lo schermo principale del computer occupa tutta la pagina, in diretta. Un tocco va dove lo vedi. I comandi galleggianti sono quelli di Finestre: **Esci** (torna al Touchpad), ⌨, ⋯ (Tasti) e ⤢. Gesti come in Finestre: tocco = clic, doppio tocco = doppio clic, trascina, tieni premuto per il clic destro, pizzica per ingrandire. Mentre sei nel Touchscreen non si cambia pagina scorrendo: si esce con **Esci**. Si vede solo lo schermo principale: gli altri monitor no. Per il vero schermo intero su iPad apri Touchbridge dall'icona sulla schermata Home. Se Vedere il computer è spenta, o sul Mac manca Registrazione schermo, il Touchscreen resta la superficie vuota di prima, con *Calibra* e una riga che dice come accendere lo schermo. Se la spegni mentre sei dentro, si ferma l'immagine e torna la superficie vuota.
  - **Su Windows** i tocchi sono tocchi veri, non clic: la tastiera a schermo si apre toccando un campo di testo, un dito che scorre fa scorrere, la pressione lunga è il clic destro. La modalità tablet di Windows 10 non viene accesa: se la vuoi, accendila tu dal Centro notifiche. Se Windows rifiuta i tocchi, arrivano clic del mouse. I programmi avviati come amministratore non si comandano da Touchbridge, né col mouse né coi tocchi.
- **Tasti** — musica, volume, microfono, blocco, screenshot, app, finestre e scrivanie.
- **Widget** — il catalogo, con l'anteprima di ognuno: un tocco lo aggiunge o lo toglie.
- **Dashboard** — i widget scelti. Entrando in Widget e in Dashboard le schede compaiono appena la pagina è arrivata: disegnarle mentre scorre la rallentava sui dispositivi vecchi.
- **Finestre** — sul Mac e su Windows, spenta finché non la accendi da `/admin`. Le finestre che tieni d'occhio stanno in alto come linguette (al massimo 6); la finestra occupa tutta la pagina e i comandi ⌨ ⤢ ⋯ (Tasti) galleggiano in basso a destra, in alto mentre scrivi. **+** apre una griglia di miniature, raggruppate per programma: toccane una e la aggiungi. Toccando una linguetta passi a quella finestra: vedi subito l'ultima immagine, e la finestra non viene portata in primo piano finché non la tocchi. Un punto sulla linguetta dice che la finestra è cambiata mentre era nascosta; grigia, che non c'è più (torna normale se si riapre). Tieni premuta una linguetta e tocca ✕ per toglierla. Le linguette restano sul dispositivo. Gli avvisi compaiono come messaggio che sparisce da solo. Della finestra aperta vedi la diretta e la usi dal dispositivo. Tocco = clic, doppio tocco = doppio clic, trascina per trascinare, tieni premuto per il clic destro. Pizzica per ingrandire fino a 6×, con due dita sposti la vista (oltre il bordo scorri la finestra), ⤢ torna a 1×. ⌨ apre la tastiera; ⋯ apre il pannello Tasti con Esc, Tab, ⏎, ⌫, le frecce, ⌘C, ⌘V, ⌘Z e ⌘A, che resta aperto finché non tocchi di nuovo ⋯ o la finestra. È un flusso di immagini, non un video fluido. **Su Windows** una finestra coperta si vede lo stesso, ma senza i suoi menu: toccandola viene in primo piano e allora si vedono anche menu e finestre di dialogo. Le finestre ridotte a icona e quelle su un'altra scrivania virtuale contano come sparite. ⌘C, ⌘V, ⌘Z e ⌘A del pannello Tasti sono Ctrl+C, Ctrl+V, Ctrl+Z e Ctrl+A. Un programma avviato come amministratore si vede ma non si comanda. Alcuni programmi disegnati dalla scheda video (giochi, video a schermo intero) possono apparire neri finché sono coperti.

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
- **Vedere il computer** accende e spegne due cose insieme: la pagina Finestre e lo schermo nel Touchscreen. È spenta di default e dice se manca il permesso Registrazione schermo. Si cambia solo dal computer, anche con `--admin-open`; con `--insecure-open` resta spenta. Spegnendola, i dispositivi collegati perdono subito la finestra e lo schermo.
- **Reset calibration** azzera la calibrazione del touchscreen.
- **Refresh** aggiorna l'elenco: la pagina non lo fa da sola.

## Cosa resta salvato sul computer
Nella cartella `~/.touchbridge/`:
- `devices.json` — i dispositivi ricordati (solo l'impronta delle loro chiavi). Si tolgono da `/admin`.
- `dashboard.json` — la Dashboard: widget scelti, note, liste, città e impostazioni, in chiaro. Una per computer, condivisa dai dispositivi abbinati.
- `favorites.json` — i tuoi preferiti, se lo crei.
- `settings.json` — le impostazioni del computer: se Vedere il computer è accesa.

## Sicurezza
- **Il traffico è in chiaro (HTTP).** Chi controlla o intercetta la rete può leggere codice, chiavi e ciò che scrivi, o alterare la pagina. È il prezzo del funzionare su iPad vecchi: non usarlo su Wi‑Fi pubblici e non esporlo a internet.
- La chiave di un dispositivo ricordato non scade. Se sospetti che qualcuno l'abbia intercettata, toglilo da `/admin`.
- Il codice cambia a ogni avvio, e anche quando fai dimenticare un dispositivo (salvo se l'hai scelto con `--token`: in quel caso chi lo conosce può rientrare). Quello nuovo si legge in `/admin`.
- Dopo 10 tentativi sbagliati in un minuto un indirizzo viene bloccato (100 in tutta la rete).
- Le pagine di altri siti non possono collegarsi né inviare richieste. Il server risponde solo se lo raggiungi con un indirizzo IP o un nome di rete locale (`nome`, `nome.local`, `.lan`, `.home`).
- Comanda un dispositivo alla volta. La scelta si cambia da `/admin`.
- Il pannello `/admin` risponde solo dal computer stesso. `--admin-open` lo apre alla rete, ma il codice, l'abbinamento senza codice e i dispositivi ricordati restano solo locali.
- Il dispositivo può chiedere solo azioni di un elenco fisso: non può eseguire comandi né scegliere percorsi.
- **Finestre** mostra a ogni dispositivo abbinato e attivo tutte le finestre aperte, e il traffico è in chiaro: chi intercetta la rete vede la finestra e ciò che scrivi. Per questo è spenta di default e si accende solo dal computer.
- **Lo schermo nel Touchscreen** vale lo stesso: con **Vedere il computer** accesa, ogni dispositivo abbinato e attivo vede l'intero schermo principale, e il traffico è in chiaro. Chi intercetta la rete vede tutto ciò che c'è sullo schermo.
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
| `input/` | mouse per macOS e Windows; `windows_touch.py` manda a Windows tocchi veri, con il mouse come ripiego |
| `momentum.py`, `calibration.py` | lo scorrimento che continua dopo aver alzato le dita; la calibrazione del touchscreen |
| `actions.py`, `windows_actions.py`, `desktop.py`, `win32.py` | pagina Tasti e chiamate di sistema |
| `hostwidgets.py` | elenco fisso delle richieste dei widget e controllo degli argomenti |
| `host_mac.py`, `host_windows.py`, `netwidgets.py` | cosa fanno davvero quelle richieste |
| `static/client.js` | connessione, mouse, tasti, pagine |
| `windowview/`, `settings_store.py` | Finestre: elenco, cattura e input della finestra (`mac.py` per il Mac), flusso e controlli; impostazioni salvate |
| `windowview/winscreen.py` | Finestre su Windows: elenco, cattura delle finestre e dello schermo principale (GDI, PrintWindow e Pillow), primo piano |
| `windowview/watch.py` | guarda le finestre delle linguette ogni 2 secondi e dice quali sono cambiate, sparite o tornate |
| `static/windows.js` | la pagina Finestre: griglia, immagine, gesti, tastiera |
| `static/wintabs.js` | le linguette, salvate sul dispositivo (`tb.wintabs`) |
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
| `touch {mode, dx, dy, x, y, action}`, `buttons {button, action}`, `scroll {dx, dy}`, `scroll_end {vx, vy}` (px/s, stesso segno di `scroll`), `scroll_stop {}` | |
| `action {name}` | `state {volume, muted, mic_muted}` oppure `state {error}` |
| `widget {req, name, args}` | `widget {req, data}` oppure `widget {req, error}` |
| `dashboard_get` | `dashboard {saved}` |
| `dashboard_set {values}` | agli altri abbinati: `dashboard_changed {values}` |
| `pong {id, t0}` | in risposta al `ping` periodico |
| `win_list {thumbs}` | `win_list {windows: [{id, app, title}], enabled, permitted, supported}`, poi una miniatura binaria per finestra. `thumbs` è la larghezza: 0 (nessuna) o da 120 a 480 |
| `win_tabs {ids, active}` | nessuna risposta subito. `ids` sono le linguette (al massimo 6), `active` quella aperta o `null`; con `ids` vuoto il computer smette di guardarle e di mandare miniature. Poi, a ogni cambiamento, `win_mark {id, state, app?, title?}` con `state` = `changed`, `gone`, `back` o `title` |
| `screen {on}` | `screen {on, enabled, permitted, available, touch}`: `on` dice se si è davvero entrati nel Touchscreen con lo schermo, `enabled` se Vedere il computer è accesa, `permitted` il permesso Registrazione schermo, `available` se il computer sa catturare lo schermo, `touch` se i tocchi sono veri (Windows). Con `on: false` esce e ferma tutto |
| `win_open {id, maxw}` | fotogrammi binari, oppure `win_error {text}`. Accetta solo un `id` che il computer elenca in quel momento; `id` 0 è lo schermo principale, ammesso solo dopo `screen {on: true}` e mai nell'elenco |
| `win_view {x, y, w, h, s}`, `win_size {maxw}`, `win_ack {n}` | i fotogrammi seguenti portano `s` |
| `win_input {kind, x, y, clicks, nx, ny, text, k, cmd}` | `win_error {text}` se la finestra non viene in primo piano |
| `win_close` | nessuna risposta: ferma il flusso e l'input, non la sorveglianza delle linguette. `win_closed {text}` arriva da solo, senza che il dispositivo chieda nulla, quando la finestra sparisce o non si può più catturare, si perde il controllo o Finestre viene spenta; il dispositivo risponde con `win_close` |
| qualunque `win_*` | `win_error {text: "Errore del computer, riprova"}` se il computer non riesce a rispondere |

`win_input.kind` è `tap`, `down`, `drag`, `up`, `rclick`, `scroll`, `text` o `key`. Con `clicks: 2` un `tap` è il secondo clic di un doppio clic: va nel punto del tocco precedente. I tasti ammessi sono `esc tab enter backspace left right up down a c v z`, e `cmd` solo con `a c v z`. Coordinate e vista sono frazioni della finestra (da 0 a 1).

**Fotogramma binario:** 10 byte big-endian (`uint32` numero, `uint16` larghezza, `uint16` altezza, `uint16` numero della vista `s`), poi il JPEG. Il successivo parte solo dopo `win_ack`.

**Miniatura binaria:** 14 byte big-endian (`uint32` 0, `uint16` larghezza, `uint16` altezza, `uint16` 0, `uint32` id della finestra), poi il JPEG. Si distingue dal fotogramma perché il numero iniziale è 0 (nei fotogrammi è almeno 1).

| Richiesta HTTP | Chi può |
|---|---|
| `GET /` | chiunque in rete |
| `POST /api/pair`, `POST /api/calibration` | la pagina di Touchbridge (codice, o dispositivo già abbinato) |
| `GET /admin`, `GET /api/status`, `POST /api/active`, `POST /api/calibration/reset` | il computer (la rete solo con `--admin-open`) |
| `GET /api/windows` | il computer (la rete solo con `--admin-open`) |
| `POST /api/windows` | solo il computer |
| `POST /api/clients/pair`, `GET /api/devices`, `POST /api/devices/forget`, `GET /qr.png` | solo il computer |

## Problemi comuni
- **La pagina non si apre:** stessa rete? il firewall consente la porta?
- **Finestre dice di consentire Registrazione schermo:** in Impostazioni di Sistema → Privacy e sicurezza → **Registrazione schermo** consenti il Terminale, poi chiudi e riapri Touchbridge.
- **Finestre dice "La finestra non viene in primo piano":** manca l'Accessibilità, o un'altra finestra la copre. Controlla il permesso.
- **Finestre dice di accenderla:** accendila da `/admin` sul computer.
- **Il Touchscreen non mostra lo schermo:** accendi **Vedere il computer** in `/admin` sul computer (e sul Mac consenti Registrazione schermo). Senza, resta la superficie vuota con *Calibra*.
- **Su Windows un programma non risponde né al mouse né al Touchscreen:** è avviato come amministratore, e Windows non lascia comandarlo da Touchbridge. Chiudilo e riaprilo senza diritti di amministratore.
- **Il cursore non si muove (Mac):** togli e rimetti il permesso Accessibilità.
- **L'icona si apre e dà subito un errore sulla porta già in uso:** Touchbridge è già acceso, o un altro programma usa la porta. Chiudi l'altra finestra o usa `--port`.
- **I widget restano vuoti o dicono di riavviare:** il server è acceso da prima di un aggiornamento. Chiudilo e riaprilo.
- **Chiede di nuovo il codice a ogni visita:** Safari è in navigazione privata, o cancella i dati dei siti.
- **Dopo un cambio di rete l'indirizzo non va più:** guarda quello nuovo nella finestra di Touchbridge.

## Licenza
[MIT](LICENSE) © 2026 digitARTI

---

<p align="center">
  <a href="https://digitarti.github.io">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://digitarti.github.io/assets/brand/logo-orizzontale-negativo.svg" />
      <img src="https://digitarti.github.io/assets/brand/logo-orizzontale.svg" alt="digitARTI" width="150" />
    </picture>
  </a>
  <br>
  <sub>Un progetto digitARTI. Human in the loop, agents in the build.</sub>
</p>
