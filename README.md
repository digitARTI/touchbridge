# Touchbridge

![Touchbridge: un iPad con la dashboard dei widget e due telefoni con il catalogo dei widget e i tasti multimediali](assets/glance.jpg)

**Un vecchio iPad, un telefono o qualsiasi browser sulla stessa rete diventa il telecomando del tuo Mac o PC Windows.**

| A colpo d'occhio | |
|---|---|
| **Cosa fa** | Mouse (touchpad o touchscreen), tasti multimediali e una dashboard con 50 widget |
| **Computer** | macOS, Windows 10/11 · Python 3.11 o 3.12 |
| **Dispositivo** | Safari da iOS 9 o un browser recente, senza installare app |
| **Privacy** | Nessun account e nessun cloud: il server gira sul tuo computer |
| **Accessibilità** | Tasti, Widget e Dashboard sono pensati anche per VoiceOver; touchpad e touchscreen no |
| **Lingua** | Interfaccia in italiano |
| **Licenza** | [MIT](LICENSE) |

[Installazione](#installazione) · [Collegare un dispositivo](#collegare-un-dispositivo) · [Le pagine](#le-pagine) · [Sicurezza](#sicurezza)

> **Attenzione.** Un dispositivo abbinato comanda davvero il computer: muove il mouse, scrive, legge gli appunti, lo spegne. Usa Touchbridge solo su reti di cui ti fidi e leggi la sezione [Sicurezza](#sicurezza).

## Cosa serve
- macOS o Windows 10/11 (per Linux c'è solo lo scheletro).
- **Python 3.11 o 3.12.** Le versioni più recenti non vanno: alcune librerie fissate non le supportano.
- Computer e dispositivo sulla stessa rete.

## Installazione

### Mac
```bash
git clone https://github.com/digitARTI/touchbridge.git
cd touchbridge
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python run.py --port 8000
```
La prima volta macOS chiede il permesso **Accessibilità** (Impostazioni di Sistema → Privacy e sicurezza → Accessibilità) per il Terminale: senza, mouse e tasti non fanno nulla.

### Windows (PowerShell)
```powershell
git clone https://github.com/digitARTI/touchbridge.git
cd touchbridge
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py --port 8000
```
- Quando il firewall lo chiede, consenti l'accesso solo sulle **reti private**.
- Windows non lascia comandare le finestre avviate come amministratore né le richieste di conferma (UAC).
- Il supporto Windows è nuovo: installazione, server, audio, appunti e informazioni di sistema sono provati; mouse e tasti vanno ancora verificati davanti al PC.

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

Limiti: la luminosità si regola solo sugli schermi integrati; su Windows *casse o cuffie* apre il pannello di scelta di Windows; sul Mac *in riproduzione* vede solo Musica e Spotify.

**Preferiti.** Il widget apre le voci di `~/.touchbridge/favorites.json`, che si scrive a mano sul computer. Senza il file offre Download, Documenti, Immagini e Scrivania.
```json
{ "Posta": "https://mail.example.com", "Foto": "/Users/nome/Pictures" }
```

**Servizi esterni.** Solo se usi quei widget, il computer (non il dispositivo) contatta: Open‑Meteo (gli invia il nome della città che scrivi), Frankfurter per i cambi, ANSA, Rai News e BBC per i titoli. Il widget *internet* apre una connessione a `1.1.1.1`.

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
```
--port 8000          porta
--bind 0.0.0.0       indirizzo su cui ascoltare
--token ABC123       codice fisso invece di uno nuovo
--debug              scrive ogni evento
--admin-open         pannello admin raggiungibile dalla rete
--insecure-open      nessun codice (sconsigliato)
```

## Sviluppo
```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m unittest
node --test tests/*.test.js
```
Il codice è in `touchbridge/app/`: il server in `main.py`, le richieste dei widget in `hostwidgets.py` (con `host_mac.py`, `host_windows.py`, `netwidgets.py`), la pagina in `static/`. `client.js` e `widgets*.js` restano **ES5** e il CSS evita `gap`, `inset` e `grid`, per Safari 9: un test lo controlla.

I test non muovono il mouse e non toccano il sistema. Su Windows quelli specifici del Mac vengono saltati.

## Problemi comuni
- **La pagina non si apre:** stessa rete? il firewall consente la porta?
- **Il cursore non si muove (Mac):** togli e rimetti il permesso Accessibilità.
- **Dopo un aggiornamento qualcosa non risponde:** riavvia il server.

## Licenza
[MIT](LICENSE) © 2026 digitARTI
