# Metin2 MultiTool — Benutzung & Build

Anleitung zur aktuellen Version. Das Werkzeug schaut auf den Bildschirm,
entscheidet und bewegt die echte Maus — wie ein Mensch. Nichts wird ins Spiel
eingeschleust, kein Speicher gelesen, keine Datei verändert. Das ist zugleich
die ehrliche Grenze: solange es läuft, ist der Rechner beschäftigt.

---

## 0. Zwei Einstellungen, an denen alles hängt

Sind diese beiden falsch, funktioniert **nichts** — und zwar so, dass es nach
einem kaputten Programm aussieht statt nach einer falschen Einstellung. Beide
zuerst prüfen.

### Windows-Skalierung auf 100 %

*Einstellungen → System → Anzeige → Skalierung*

Auf einem hochauflösenden Bildschirm schlägt Windows von sich aus 125 % oder
150 % vor. Metin2 weiß davon nichts, also streckt Windows das Spielfenster,
**nachdem** das Spiel es gezeichnet hat. Das Werkzeug liest daraufhin das
**ungestreckte** Bild, klickt aber auf den **gestreckten** Bildschirm.

Das sind zwei Koordinatensysteme, ein Viertel auseinander: Das Brett wird
korrekt gefunden und trotzdem 25 % zu weit links oben angeklickt — bei jedem
einzelnen Klick. **Keine Kalibrierung behebt das**, denn kalibrieren richtet
immer nur eines der beiden Systeme aus.

### Spiel in 800×600, im Fenster

Nicht Vollbild, nicht maximiert, und nachträglich nicht in der Größe verändern.
In dieser Größe sitzt die Standardgeometrie ohne jede Kalibrierung.

---

## 1. Was das Werkzeug kann

- **Angeln** — Köder nachlegen, auswerfen, Minispiel spielen. Einstellbare
  Zeiten, optionales Zeitlimit, optionaler Reittier-Abbruch, optionales
  Köder-Nachlegen aus dem Inventar, optionale Fang-Whitelist.
- **Fischpuzzle** — Brett lesen, Stein setzen, bestätigen, Truhe holen. Zwei
  Löser: der ursprüngliche (Greedy + Eröffnungsbuch) oder **KI optimiert**
  (mathematisch optimale Strategie). Drei Wege, das Brett zu finden: feste
  800×600-Position, Bildsuche oder einmalige Markierung von Hand.
- **Seherwettstreit** — spielt das Kartenevent in Schleife.
- **Energiesplitter** — kauft Hammer-Stapel oder verarbeitet Dolche bei den NPCs.
- **Inventar** — scannt alle vier Seiten, erkennt Gegenstände und handelt nach
  drei Zuständen: behalten, grillen, wegwerfen.
- **Multiclient** — ein bis vier Clients parallel, jeder in seinem Modus. Die
  eine physische Maus wird über einen Leih-Mechanismus geteilt, damit nie zwei
  Clients gleichzeitig daran ziehen.
- **Oberfläche** — ein Fenster, ein großer **START/STOP**-Knopf, Live-Log, alle
  Einstellungen gespeichert. Zwei Farbwelten: **hell** (Standard) und die
  frühere dunkle, umschaltbar über `ui.theme` in der `config.json`.
- **Menschlichere Mausbewegung** — optional: der Zeiger fährt auf einem Bogen
  zum Ziel statt zu springen, jedes Mal auf einem anderen Weg. Standardmäßig
  **aus**, weil Tempo hier mehr wert ist (siehe 4.5).
- **Randomisierter Takt** — die Zeit zwischen den Aktionen wird gestreut, dazu
  gelegentliche Mikropausen, eine Pause zwischen zwei Brettern und eine
  optionale Sitzungslänge (siehe 4.6).
- **Kennzahlen** — gelöste Puzzles gesamt und die durchschnittlichen Versuche
  pro Brett. Letztere sagt als einzige Zahl etwas darüber, ob der Löser besser
  wird.

Die vollständige Versionsgeschichte steht im **`CHANGELOG.md`**.

---

## 🔮 Seherwettstreit-Autoplayer (neu in 1.2.0, Beta)

Der Reiter mit der **Kristallkugel** (unter „Inventar") spielt das
Seherwettstreit-Karten-Event vollautomatisch — vom Start bis zur Belohnung.

**Voraussetzungen:** Spiel im **800x600-Fenstermodus**, Charakter hat
Tarotsets (Quest, max. 5x/Tag) und 30.000 Yang pro Spiel. Es muss NICHTS
vorbereitet werden — der Bot öffnet die Eventübersicht selbst (Strg+E).

**Bedienung:**

1. Reiter 🔮 öffnen, optional einstellen:
   - **Reihenfolge** der eigenen Karten (absteigend/aufsteigend/zufällig —
     gegen den Zufalls-Computer ist das beweisbar egal, wird aber getrackt).
   - **Durchläufe**: 0 = endlos bis Stop, sonst Anzahl Spiele.
   - **Danach**: nur stoppen / **Charakter wechseln** / **Client schließen**
     — greift, wenn das Limit erreicht ist ODER die Tarotsets/Yang alle sind.
2. **„Seherwettstreit spielen"** drücken. Der Knopf wird zum Stop-Knopf.
3. Zuschauen: der große **Timer** zeigt „Nächster Zug in X s" (4-Sekunden-
   Takt zwischen den Zügen); jede Runde steht live in der Console.

**Was der Bot pro Spiel macht:** Strg+E → Eventübersicht → Zeile
„Seherwettstreit" suchen (steht das Event nicht in der Liste: Abbruch mit
Fehlermeldung) → „Ansehen" → „Start" → „Ja" → 9 Runden spielen (Karte
klicken, Auswertung erkennen: Gegnerfarbe + Sieg/Niederlage/Remis) →
Belohnungs-Popup „OK" → nächstes Spiel.

**Wenn etwas nicht aussieht wie erwartet** (z. B. ein anderes Fenster liegt
davor): Der Bot klickt **nie blind**. Er speichert ein Beweisbild
(`seher_debug_<schritt>.png` neben der `config.json`), schreibt den
fehlgeschlagenen Schritt in die Console und **stoppt**. Bitte das PNG +
die Console-Zeile melden — damit ist die Ursache sofort sichtbar.

**Protokoll:** Jede Runde (eigene Karte, Gegnerfarbe, Ergebnis, Zeiten)
landet zusätzlich in `seherwettstreit_results.jsonl` (neben der Config) —
nützlich, um die Zufälligkeit des Computer-Gegners zu prüfen.

**Hinweis zur Strategie:** Mathematisch bewiesen hat beim Seherwettstreit
(verdeckte Wahl gegen zufälligen Computer) **jede** Spielweise denselben
Erwartungswert (~4,6 Münzen/Spiel). Der Bot gewinnt also nicht „besser" als
ein Mensch — er spielt nur schneller, fehlerfrei und holt die Belohnung
zuverlässig ab.

## 2. Build (auf einem Windows-Rechner)

> Eine Windows-`.exe` muss **auf Windows** gebaut werden (nicht plattform-
> übergreifend). Empfohlen: **Python 3.11 oder 3.12** (64-bit).

**Doppelklick-Weg:** **`build.bat`** ausführen. Das Skript:

1. installiert die **gepinnten** Abhängigkeiten aus `requirements.txt`,
2. baut die **Portable** → `dist_onefile\Metin2MultiTool.exe` (eine einzige Datei,
   mit allen Libraries + eingebetteten Assets im Bundle).

Das ist alles — am Ende liegt **eine** `.exe` bereit, die du direkt weitergeben
kannst.

### Verteilung an Nutzer

- Die **eine** Datei `dist_onefile\Metin2MultiTool.exe` weitergeben — fertig.
  Doppelklick startet sie direkt, keine Installation, keine Begleitdateien.

> Pins prüfen (einmalig vor Release): `py -m pip install -r requirements.txt`
> dann `py -m pip freeze > installed.txt` und die Versionen in
> `requirements.txt` ggf. angleichen (v. a. `pywin32`/`PyDirectInput` hängen am
> Interpreter).

---

## 3. Starten

- **Windows-Skalierung auf 100 %** und Spiel in **800×600 im Fenster** — siehe
  §0. Ohne das klickt der Bot zuverlässig daneben, egal was du sonst einstellst.
- App **als Administrator** starten — die `Metin2MultiTool.exe` **fordert Admin
  automatisch an** (UAC-Abfrage bestätigen).
- Spielfenster **sichtbar** lassen (nicht minimiert).
- Fisch-Skill auf Hotkey `1`, Köder auf `2`, Angel ausgerüstet.
- Im UI Modus **Fishing** oder **Puzzle** wählen, ggf. Settings anpassen,
  **START** drücken. Fürs Puzzle das Minispiel öffnen und das
  Minispiel-Fenster **nicht verschieben**.

> Während der Bot läuft, sind Modus-Umschalter und alle Settings **gesperrt**.
> Zum Ändern erst **STOP** drücken. Deine Einstellungen werden beim Schließen in
> `config.json` gespeichert und beim nächsten Start automatisch geladen.

---

## 4. Alle Einstellungen erklärt (für Einsteiger)

Alles, was du hier umstellst, landet in `config.json` neben der EXE. Wenn du
unsicher bist: Die **Standard-Werte sind sicher** — sie verhalten sich exakt wie
die alte Version. Neue Funktionen musst du bewusst einschalten.

### 4.1 Delays (Sekunden) — gilt fürs Angeln

Drei Schieberegler, jeweils **0,1 s bis 20 s** (in 0,1-Schritten):

- **Wait to put bait** — Wartezeit, bevor der Köder in die Angel kommt.
- **Wait to throw** — Wartezeit, bevor ausgeworfen wird.
- **Wait to start game** — Wartezeit, bevor das Fisch-Minispiel startet.

Höher = mehr Puffer auf langsameren PCs / bei Lags, aber langsamer. Im Zweifel
beim Standard (2 s) bleiben.

Diese drei Zeiten sind aber **nicht** der Hauptteil einer Angel-Runde — die
Wartezeit am Rundenende ist es. Wenn dir der Neustart zu lange dauert, steht die
entscheidende Schraube in **4.7**, nicht hier.

**Stop after time (min):** Häkchen setzen und Minuten eintragen, dann stoppt der
Bot nach Ablauf der Zeit von selbst.

### 4.2 Board Detection — 3 Modi, wie das Spielfeld gefunden wird (Puzzle)

Das Puzzle-Feld muss exakt getroffen werden, sonst klickt der Bot daneben.

- **Default** — feste Standard-Position. Funktioniert, wenn dein Spiel im
  unterstützten 800×600-Fenster an gewohnter Stelle liegt. **Empfohlen zum
  Einstieg.**
- **Auto** — der Bot **sucht das Feld automatisch** per Bildvergleich. Findet er
  es nicht sicher, fällt er **automatisch auf Default zurück** und schreibt den
  Grund ins Log (kein Absturz).
- **Mark** — du markierst das Feld **einmal selbst** (siehe §5). Genau das
  Richtige, wenn Default/Auto bei dir nicht sitzen. Ist keine gültige Markierung
  gespeichert, wird ebenfalls auf Default zurückgefallen.

Der **„Mark board region…"**-Button startet die Markier-Hilfe (§5).

### 4.3 Color Sampling — wie Stein-/Feldfarben gelesen werden (Puzzle)

- **Single** — liest **1 Pixel** pro Zelle (wie bisher, schnell, byte-stabil).
- **Multi** — mittelt einen **kleinen Bereich** (3×3 oder 5×5 Pixel) um den
  Mittelpunkt und ordnet die Farbe der **nächstgelegenen Referenzfarbe** zu. Das
  ist **robuster gegen leichte Farb­abweichungen**. Nutze Multi, wenn im Log
  öfter „Stein-Farbe nicht erkannt" mit ansonsten plausibler Farbe steht.

### 4.4 Puzzle Solver — Default oder KI optimiert (Puzzle)

- **Default** — die bewährte Standard-Logik. **Unverändert** und voreingestellt.
- **KI optimiert** — eine **mathematisch optimale** Platzier-Strategie: sie wählt
  Züge so, dass im Schnitt die **wenigsten Steine** verbraucht werden, bis das
  Brett voll ist.
  - **Wichtig — einmalige Wartezeit beim ersten Lauf:** Der allererste KI-Lauf
    berechnet **einmalig ca. 12 Sekunden** eine Strategie-Tabelle und speichert
    sie als **`trained_V.npy`** neben der EXE. **Ab dann startet die KI sofort**
    (die Tabelle wird nur noch geladen). Lösche `trained_V.npy` nicht — sonst
    wird einmalig neu gerechnet.
  - Verläuft die Berechnung oder das Laden schief (z. B. schreibgeschützter
    Ordner), arbeitet der Bot trotzdem weiter; im schlimmsten Fall wird die
    Tabelle pro Start neu berechnet.

### 4.5 Mausbewegung — Sprung oder Bogen

Standardmäßig **springt** der Zeiger direkt zum Ziel und klickt dort exakt.
Das ist das schnellste Verhalten, und Tempo ist beim Puzzle die Kennzahl, die
zählt: pro Stein fallen vier bis fünf Aktionen an.

Optional fährt der Zeiger stattdessen in Zwischenschritten auf einem leicht
anderen Bogen zum Ziel, mit weichem Anfahren und Abbremsen. Das sieht weniger
maschinell aus, kostet aber je Aktion Zeit — in Summe deutlich mehr, als das
Muster einbringt. Version 1.6.15 hatte es an, seit 1.6.16 ist es aus; eine
bestehende `config.json` wird einmalig nachgezogen.

Einschalten in der `config.json`: `human_mouse: true`. Dazu
`mouse_jitter_px` (0–8) — der Streuradius um den Zielpunkt, der **nur** für die
32 px großen Brettzellen gilt.

Knöpfe, gemessene Bildtreffer und das Farb-Sample werden **immer** exakt
angefahren, auch bei eingeschalteter Bahn. Der Ja-Knopf ist 45 × 17 px groß —
dort frisst jede Streuung den Spielraum, und ein danebengegangener Klick sieht
nicht nach einem Fehlklick aus, sondern nach einem kaputten Programm: kein
Stein, Farbe nicht erkannt, Stein verworfen, Stillstand.

### 4.6 Takt — Pausen und Streuung

Was ein Server von einem Client sieht, sind **Aktionen und ihre Zeitpunkte** —
nicht der Weg, den der Mauszeiger genommen hat. Genau dort war der Bot bisher
auffällig: `step_delay` war ein fester Wert, jede Aktion folgte der vorigen im
exakt gleichen Abstand, über Stunden hinweg.

Vier Stellschrauben, alle in der `config.json` unter `puzzle`, alle einzeln
abschaltbar:

| Schlüssel | Standard | Was es tut |
| --------- | -------- | ---------- |
| `pace_jitter_pct` | `35` | Streut jede Wartezeit um ±35 % um denselben Mittelwert. **Kostet nichts** — was eine Aktion länger dauert, holt die nächste herein. `0` = fester Takt wie früher. |
| `micro_pause` + `micro_pause_every_min/_max` + `micro_pause_min_s/_max_s` | an, alle 15–40 Aktionen, 0,4–2 s | Ein kurzes „Aufschauen". Kostet wenige Prozent. |
| `session_minutes` + `session_jitter_pct` | `0` (aus) / `20` | Obergrenze für die Laufzeit. Der Lauf endet **sauber nach dem nächsten fertigen Brett**, nie mittendrin. Die Grenze wird pro Start gestreut. |

In 1.6.17 stand hier zusätzlich eine Pause von 20–90 s nach jedem gelösten
Brett. Sie ist seit 1.6.19 **entfernt**: nach dem Abholen der Belohnung schließt
das Spiel das Brett, und der Bot prüft die Brett-Region, bevor seine
Zustandsmaschine läuft. Während der Pause sah er „kein Brett", öffnete das Spiel
neu und stoppte nach drei Versuchen — es sah aus, als bliebe er nach jedem
gelösten Puzzle stehen.

Keine der Pausen blockiert. Sie laufen über dieselbe Zustandsmaschine wie alles
andere, der **STOP**-Knopf greift also jederzeit sofort.

Und die ehrliche Einordnung: das macht den Bot **unauffälliger**, nicht
unsichtbar. Gegen einen Mitspieler, der jemanden stundenlang am selben Fleck
stehen sieht, hilft kein Takt.

### 4.7 Rundenende beim Angeln — wann neu ausgeworfen wird

Zwei Zeiten, beide in der `config.json` unter `fishing`. Sie entscheiden, wann
eine Angel-Runde als beendet gilt — und sie sind bewusst getrennt, weil dahinter
zwei völlig verschiedene Situationen stecken:

| Schlüssel | Standard | Wann es greift |
| --------- | -------- | -------------- |
| `end_debounce_s` | `0.4` | **Nach einem Biss.** So lange muss die Minispiel-Uhr verschwunden sein, bis die Runde als beendet gilt. Das ist reine Entprellung gegen ein einzelnes verlorenes Bild — der Fisch hängt zu dem Zeitpunkt längst am Haken. |
| `no_bite_wait_s` | `5.0` | **Ohne jeden Biss.** So lange wird gewartet, bevor neu ausgeworfen wird. Hier ist Warten der Zweck: zu früh auswerfen schneidet den Biss selbst ab. Kann nicht unter 1 s. |

Bis 1.6.17 gab es dafür **eine** Zahl: fünf Sekunden ab Beginn der
Minispiel-Phase, egal ob längst gefangen war. Am Log gemessen lag der letzte
Fischklick im Median genau null Sekunden vor dem Rundenende — der Bot saß also
praktisch immer nur noch die Uhr ab. Seit 1.6.18 wird nach einem Fang rund
viereinhalb Sekunden früher neu geködert.

Wann du `end_debounce_s` **hoch**setzen solltest: wenn der Client im Chat
„Du kannst diese Aktion nicht ausführen, während du angelst" meldet, weil die
Fang-Animation noch läuft. Meist erledigt das schon der Mount-Cancel (4.1).

### 4.8 Farbwelt — hell oder dunkel

`ui.theme` in der `config.json`: `hell` (Standard) oder `dunkel` (die frühere
Teal-auf-Navy-Oberfläche). Wird beim Start gelesen — ein Wechsel wirkt nach
einem Neustart des Programms.

---

## 5. Mark-Kalibrierung: Spielfeld einmal selbst markieren

Wähle **Board Detection = Mark** oder klicke **„Mark board region…"**. Es öffnet
sich ein **halbtransparentes Overlay über dem ganzen Bildschirm**.

**So markierst du das Raster:**

1. Du siehst zwei eckige **Griffe „TL"** (oben-links) und **„BR"** (unten-rechts)
   sowie ein vorgezeichnetes 4×6-Punkteraster dazwischen.
2. Ziehe **TL** auf die **Mitte der Zelle oben-links** und **BR** auf die
   **Mitte der Zelle unten-rechts** deines Puzzle-Felds. Die 24 Vorschau-Punkte
   sollten dann auf den Zellmitten liegen.

**Optionale Sonderpunkte** (nur nötig, wenn nötig): Über die Kästchen oben kannst
du vier Spezial-Punkte einzeln aktivieren und an die richtige Stelle ziehen:

| Marker    | Bedeutung                                       |
| --------- | ----------------------------------------------- |
| **Color** | Stelle, an der die Stein-**Farbe** gelesen wird |
| **Piece** | Stelle „neuer Stein / Feld voll"                |
| **OK**    | **Bestätigen / Wegwerfen**-Punkt                |
| **Cake**  | **Belohnungs**-Punkt                            |

**Abschließen:** **Enter** (oder **„Confirm"**) speichert die Markierung und
schaltet automatisch auf den Modus **Mark**. **Esc** (oder **„Cancel"**) bricht
ab, ohne etwas zu ändern. Die Markierung wird **auflösungsunabhängig** gespeichert.

> **Referenzbild als Vorlage:** Unter `images/calibration_reference.png` liegt ein
> annotiertes Beispielbild, das die **24 Rasterpunkte** und die **4 Sonderpunkte**
> auf einem sauberen Puzzle-Screenshot zeigt — schau es dir an, dann ist klar,
> was wohin gehört. (Das Bild lässt sich mit `python make_reference.py` neu
> erzeugen.)

> **Hinweis:** Das Overlay braucht eine echte Windows-Oberfläche. Auf einem
> System ohne Anzeige (z. B. reine Test-/Build-Umgebung) öffnet es sich nicht.

---

## 6. Wenn etwas nicht funktioniert

### Zuerst: die zwei Startbilder anschauen

Beim Start legt das Werkzeug zwei Bilder neben die Logdatei, in
`%APPDATA%\Metin2MultiTool\`:

| Datei                     | Was es zeigt                                             |
| ------------------------- | -------------------------------------------------------- |
| `puzzle_start_frame.png`  | was das Werkzeug vom Spielfenster tatsächlich aufnimmt    |
| `puzzle_start_board.png`  | der Ausschnitt, den es für das Brett hält                 |

Die beantworten in einem Blick die Frage, die sonst stundenlanges Raten kostet:
**Sieht das Werkzeug dasselbe wie du?** Ist die Aufnahme **größer als das
Spielbild und hat schwarze Ränder**, steht die Windows-Skalierung nicht auf
100 % — siehe §0. Das ist mit Abstand die häufigste Ursache dafür, dass
scheinbar „gar nichts" geht.

Zwei schnelle Proben im Programm: Die Erkennung einmal auf **Standard** stellen
zeigt fünf Sekunden lang ein Overlay mit den 24 Rasterpunkten — du siehst
sofort, ob sie in den Zellen sitzen, **bevor** irgendwo geklickt wird. Und das
Live-Log zeigt beim Laufen dieselben Zeilen wie die Logdatei.

### Dann: das Log lesen

Das Live-Log steht direkt im Fenster; zusätzlich liegt `puzzle_debug.log` im
Datenordner. Achte auf:

| Logzeile                                                               | Bedeutung / Maßnahme                                                                                                                                                                                |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Stein-Farbe erkannt \| piece_type=...`                                | Alles gut — Stein wurde erkannt.                                                                                                                                                                    |
| `Stein-Farbe nicht erkannt \| ... b=.. g=.. r=..` + `PIECE_COLOR_MISS` | Stein **nicht** erkannt. **b=g=r nahe 0** → Fenster falsch positioniert / Auflösung falsch. **Plausible Farbe** → Color-Sampling auf **Multi** stellen, sonst BGR-Bereiche in `puzzle.py` anpassen. |
| `Detection fallback \| mode=... reason=...`                            | Auto/Mark-Detection hat nicht gegriffen → es wird die **Default-Position** genutzt. Modus prüfen oder neu **Mark**-en.                                                                              |
| `Puzzle-Region ungueltig -> Stop. Ursachen: ...`                       | Positions-/Auflösungsproblem. Auflösung 800×600? Fenster verschoben?                                                                                                                                |
| `Match zu schwach ... das Brett IST da, wird aber in einer anderen Größe gezeichnet` | Die Oberfläche des Clients ist größer als die Vorlage. Erkennung auf **Markieren** stellen und einmal kalibrieren.                                                                     |
| `Spielfeld voll, aber Truhe NICHT gefunden`                            | `images/fish_jigsaw_chest.png` passt nicht zum Client, oder keine Truhe im Inventar.                                                                                                                |
| `Puzzle-Crash in runHack` + Traceback                                  | Unerwarteter Fehler mit vollem Stacktrace — diesen Block melden.                                                                                                                                    |

---

## 7. Tests selbst laufen lassen (optional)

```bash
python -m pytest tests
```

**Bitte mit `pytest`, nicht mit `unittest discover`.** Die Datei
`tests/conftest.py` legt die Windows-Eingabemodule still und schaltet die
Telemetrie ab — sie wird ausschließlich von pytest geladen. Läuft die Suite
anders, senden die Tests, die ein echtes App-Fenster bauen, an den
**Live-Ranglisten-Server**.

Erwartung: **580 Tests grün**. Sie prüfen reine Logik — Solver, KI-Solver,
Config, Farb- und Board-Erkennung, die maßstab-tolerante Bildsuche, die
Mausbahn, Event-Zeitfenster inklusive Sommer-/Winterzeit, Statistik-Zähler und
Telemetrie — ohne GUI und ohne laufendes Spiel.

---

## 8. Virenwarnung (False Positive) — Nutzer-Aufgaben & ehrliches Restrisiko

Selbstgebaute Bots aus PyInstaller werden von Microsoft Defender & anderen
Scannern **regelmäßig generisch geflaggt** (z. B. `Trojan:Win32/Wacatac.*`,
`Sabsik`, `Wacapew`). Das ist **fast immer ein False Positive**: PyInstaller-
Stubs, fehlende Code-Signatur und Eingabe-/Screen-Capture-Verhalten triggern
die Heuristik — **nicht** tatsächlicher Schadcode.

### Was dieser Build bereits dagegen tut

- **Kein UPX** (`upx=False`) — UPX-gepackte EXEs sind ein Haupt-Trigger.
- **Echte PE-Metadaten** (Firmenname, Produkt, Version, Copyright).
- **Gepinnte, reproduzierbare** Abhängigkeiten.

Das senkt die FP-Rate, **eliminiert sie aber nicht garantiert** (siehe
Restrisiko unten). Die Portable ist eine **Single-File-EXE** (entpackt sich beim
Start selbst) — der bequemste Weg für Nutzer, kann aber etwas eher die Heuristik
triggern als ein entpackter Ordner; die Gegenmaßnahmen unten gelten.

### Deine Aufgaben als Verteiler/Nutzer

1. **Selbst gegenprüfen — VirusTotal.** Lade die `Metin2MultiTool.exe` hoch:
   <https://www.virustotal.com/gui/home/upload> — so siehst du, **welche**
   Engines anschlagen. Bei reinen FPs sind es meist nur wenige, namhafte
   Engines bleiben sauber.

2. **False Positive bei Microsoft melden** (entfernt die Warnung für alle
   Nutzer, meist binnen Tagen). Formular „Submit a file for malware analysis":
   <https://www.microsoft.com/en-us/wdsi/filesubmission>
   - Dort **„Microsoft Defender" / „Incorrectly detected as malware (False
     Positive)"** wählen, Datei hochladen, kurzen Hinweis ergänzen
     („Open-source PyInstaller-built game helper, no malicious payload").
   - Fehlklassifikationen anderer Hersteller ggf. analog über deren
     FP-Meldeformulare einreichen (Link je Hersteller).

3. **Optional, aber am wirksamsten: Code-Signing.** Ein **Code-Signing-
   Zertifikat** (idealerweise **EV**, für sofortige SmartScreen-Reputation)
   signiert die EXE und lässt die meisten Warnungen sofort verschwinden:
   `signtool sign /fd sha256 /a /tr http://timestamp.digicert.com /td sha256 dist_onefile\Metin2MultiTool.exe`
   Zertifikate gibt es bei den bekannten CAs (DigiCert, Sectigo, …).

4. **Falls du die Warnung lokal überstimmen musst:** den Programmordner in
   Defender als **Ausnahme** hinzufügen (_Windows-Sicherheit ▸ Viren- &
   Bedrohungsschutz ▸ Einstellungen verwalten ▸ Ausschlüsse_). Nur tun, wenn du
   der Quelle vertraust (eigener Build).

### Ehrliches Restrisiko

- **Eine FP-Warnung kann trotz aller Maßnahmen auftreten.** Ohne gültige
  Code-Signatur bleibt insbesondere **SmartScreen** („unbekannter Herausgeber")
  möglich; manche AV-Heuristiken flaggen PyInstaller-EXEs prinzipbedingt.
- **Garantierte FP-Freiheit gibt es nur mit (EV-)Code-Signing** und – bei
  SmartScreen – erst nach aufgebauter Reputation. Das kostet (Zertifikat) und
  liegt außerhalb dessen, was der Build allein leisten kann.
- **Die Detection-Module** (Screen-Capture, Mausklicks, Auto-Detection) sind
  Windows-abhängig und konnten in der Build-Umgebung nur **kompiliert**, nicht
  am laufenden Spiel getestet werden → bitte **einmal real verifizieren**
  (loggt jeder Stein `Stein-Farbe erkannt`? Laufen Angeln **und** Puzzle?).
- **Eine Datei:** Die Portable ist **eine** `.exe` — einfach genau diese Datei
  weitergeben (keine Begleitdateien nötig).
- **`config.json`** liegt neben der EXE und merkt sich deine Einstellungen.
  **`puzzle_debug.log`** wird pro Start neu angelegt — zum Festhalten eines
  Fehlers vorher wegkopieren.

## 9. Anonyme Nutzungs-Statistik & Rangliste

Die App führt einen kleinen, **immer aktiven anonymen** Nutzungs-Zähler für eine
Online-**Rangliste**. Das ist ein **Hinweis**, keine Zustimmungs-Abfrage.

- **Was erfasst wird:** eine **zufällige Pro-Installation-ID** (einmalig erzeugte
  `uuid4`, lokal in `config.json` gespeichert — _kein_ Geräte-Fingerabdruck) +
  **Zähler** (Fänge, gelöste Puzzles, Angel- / Puzzle-Laufzeit) + **App-Version**.
  **Keine personenbezogenen Daten.**
- **Alle erscheinen anonym** unter einem generierten lustigen Namen aus der
  zufälligen ID (gleiche ID → gleicher Name, z. B. `TapfererThunfisch#4711`).
- **Mit Namen erscheinen (optional):** Trägst du im Willkommens-Dialog oder unter
  _Einstellungen → Rangliste_ einen Namen ein, wird **nur dieser Name** auf der
  Rangliste sichtbar. Feld leeren → zurück zum anonymen Namen. Der Name ist das
  **einzige** potenziell identifizierende Datum und freiwillig.
- **Anti-Cheat:** Eine Installations-ID kann von der Rangliste **gesperrt** und
  ein Name **ausgeblendet** werden (zeigt dann den anonymen Namen). Keines ist
  eine dauerhafte Personen-Sperre — die ID ist durch Editieren des Open-Source-
  Clients austauschbar (nur Massenschutz).
- **Keine rohe IP** wird gespeichert (nur ein gesalzener Hash, dann verworfen).
- **Löschung:** über die Projektseite anfragen (nach Installations-ID oder Name).

---

_Build-Härtung: upx=False, Portable (onefile), PE-Versions-Ressource, gepinnte
Deps. Angel-Teil bewusst byte-stabil._

---

## Verfasser

Betreut und entwickelt von **noecluez**.

Das Projekt ist keine Neuentwicklung, sondern eine überarbeitete und stark
erweiterte Fassung des quelloffenen
**[Metin2FishBot](https://github.com/vncsms/Metin2FishBot)** von **vncsms** und
Mitwirkenden. Aus dem Original wurde nichts entfernt; was übernommen und was neu
ist, steht dateigenau in **`NOTICE`**.

Große Teile der 1.6er-Arbeit — die maßstab-tolerante Bilderkennung, die
menschlichere Mausbewegung, die neue Oberfläche und ein Großteil der Tests —
sind zusammen mit **Claude** (Anthropic) entstanden.
