# Erz-Abbau (Bergbau) — Entwurf, Recherche, Verifikationsplan

**Stand:** 2026-09-06 · gebaut gegen App-Version 1.6.17 · Doktrin: **rein extern**
(Screenshot + OpenCV + simulierte Eingabe), **kein** Memory-Read, **keine** Injection,
**kein** Pathing, **keine** Anti-Detection.

---

## 0. Was gebaut wurde (Kurzfassung)

Der Nutzer sucht die Ader selbst und klickt sie einmal an. Ab da erkennt der Bot,
wann der Abbau aufhört, und klickt binnen 1–3 s nach. Kein Laufen, kein Aufheben.

```
mining/geometry.py     auflösungs-unabhängige Kästen (nur stdlib)
mining/detect.py       Bewegungsmaß + Ader-Wiedersuche (cv2, weich importiert)
mining/state.py        Zustandsmaschine (nur stdlib, Uhr/RNG injizierbar)
mining/calibration.py  Schwelle aus einer echten Aufnahme (nur stdlib)
interface/mining_runner.py   Live-Verdrahtung: Capture, Klick, JSONL-Protokoll
mining_cli.py          record / calibrate / replay / run — ohne GUI
tests/test_mining_*.py 138 Tests, laufen ohne Spiel und ohne Windows
```

Die GUI ist **bewusst noch nicht angefasst.** Erst live verifizieren, dann in die
laufende 1.6.17 integrieren — die Reihenfolge, die die Roadmap für jedes neue
Modul vorschreibt.

---

## 0b. Nachtrag 2026-09-08: der Chat taktet, nicht die Bewegung

Aus dem Live-Versuch kam die entscheidende Vereinfachung. **Der Server sagt
selbst, wann ein Versuch vorbei ist** — und der Spieler hält die Maus ohnehin
über der Ader. Damit braucht der Bot weder Ader-Vorlage noch Bewegungsmaß noch
Klick-Erfassung; er liest, drückt Y und klickt an Ort und Stelle.

### Die Meldungen (deutscher Gameforge-Server, aus dem Chat-Protokoll)

| Zeile | Wann | Reaktion des Bots |
| --- | --- | --- |
| `Der Abbau war erfolgreich.` | Versuch geglückt | 1–2 s warten → **Y** → klicken |
| `Der Abbau ist fehlgeschlagen.` | Versuch daneben (der Normalfall) | 1–2 s warten → klicken |
| `Abbauen beendet.` | Vorgang gestoppt | 1–2 s warten → klicken; 3× am Stück → Schluss |
| `Deine Abbau-Punkte sind gestiegen! (1.093/6.000)` | **nach jedem** Versuch | nichts — sonst zählt jeder Zyklus doppelt |
| `Diamantstein erhalten` | nach dem Aufheben | nichts |

Reihenfolge je Zyklus: **Ergebnis zuerst, dann die Punktezeile.** Bei Erfolg
folgt nach dem Y noch die Drop-Zeile.

### Warum das besser ist als die Bewegungserkennung

* Der Nachklick kommt 1–2 s nach dem **echten** Ende, nicht nach geschätzter Ruhe.
* `motion_grace_s` — die Falle aus §4 — entfällt ersatzlos.
* Nichts hängt mehr an der Auflösung: gefunden werden Zeilen, verglichen werden
  Verhältnisse. Der 1600×1201-Client, an dem Bilderkennung und Klick-Erfassung
  durchgefallen sind, braucht keine Sonderbehandlung.
* Erfolgsquote und Punktefortschritt fallen als Statistik nebenbei ab.

### Wie eine Zeile klassifiziert wird (ohne OCR, ohne Templates)

Der Text wird **nicht gelesen**, nur vermessen — Wortzahl und Wortbreiten
reichen, und beides ist maßstabsfrei:

* 2 Wörter, erstes 5–7 Zeichen → `Abbauen beendet.`
* 5 Wörter → Punktezeile
* 4 Wörter → Ergebniszeile; **erfolgreich.** ist kürzer als
  **fehlgeschlagen.** Zwei unabhängige Stimmen entscheiden: Breite des letzten
  Worts geteilt durch Breite von „Abbau“ (gemessen 1,72 vs 2,35 → Grenze 2,05)
  und die Zeichenzahl des letzten Worts (11 vs 14 → Grenze 13). Widersprechen
  sie sich, gilt die Zeile als unsicher — dann wird Y **trotzdem** gedrückt:
  ein überflüssiges Y kostet nichts, ein fehlendes den Drop.

`Diamantstein erhalten` hat dieselbe Form wie `Abbauen beendet.` (2 Wörter) und
wird nur über die Länge des ersten Worts getrennt. Kurze Erznamen
(`Eisenerz erhalten`) bleiben nicht unterscheidbar — der Fehlklick ist
folgenlos, weil ein Klick auf eine laufende Ader nichts tut.

### Was „weiß“ heißt

`fishing_chat` binarisiert über Helligkeit (> 135). Beim Bergbau steht der Chat
vor hellem Steinboden, dort liefert das eine volle Fläche „Tinte“. Deshalb wird
auf hell **und farblos** geprüft. Die Schwellen werden nicht geraten, sondern
von `roi` eingemessen (`calibrate_ink`): im Referenz-Screenshot lief Windows-
Nachtlicht, der Chattext war (255, 200, 200) statt weiß — mit einer festen
Farbschwelle hätte die Erkennung **gar nichts** gesehen.

### Bedienung

```
py mining_chat.py roi        # einmalig: Chatbereich mit zwei F8 markieren
py mining_chat.py lernen     # 60 s von Hand abbauen, nur mitlesen
py mining_chat.py run        # scharf: Ader anklicken, F7, fertig. F6 = Stopp
```

Einstellungen in `mining_chat.json`: `reclick_min_s`/`reclick_max_s` (1–2 s),
`pickup_key` (`y`), `watchdog_s` (Notklick, falls der Chat nicht gelesen wird),
`silence_stop_s` und `stopped_streak_stop` (Ader weg → Schluss),
`click_jitter_px` (0 = die Maus bleibt, wo du sie hingestellt hast).

### Offen (live zu prüfen)

1. Liefert `cap.get_screenshot()` auf deinem Client überhaupt Bilder? Falls
   nicht, hilft auch dieser Weg nicht — `py mining_clickcheck.py` zuerst.
2. Trennt `lernen` Erfolg und Fehlschlag sauber? Die Ausgabe sagt es
   ausdrücklich und nennt die Grenze, die zu deinen Werten passt.
3. Reicht `fps: 12`, damit keine Zeile zwischen zwei Bildern durchrutscht?
   `ChatTail` fängt bis zu 8 Zeilen auf einmal ab, das sollte reichen.

Tests: `tests/test_mining_chat.py`, 27 Stück, darunter ein echter
Chat-Ausschnitt aus dem Spiel (`tests/data/mining_chat_sample.png`).

---

## 1. Recherche: wie Bergbau in Metin2 wirklich funktioniert

Aus den offiziellen Wikis (Quellen unten). Wichtig für den Bau ist vor allem,
dass der Abbau **von Natur aus ein Wiederhol-Loop mit Abbruchbedingung** ist.

| Sache | Wert | Konsequenz für den Bot |
| --- | --- | --- |
| Voraussetzung | Level 30, Spitzhacke von NPC **Deokbae** (80.000 Yang) | nichts zu automatisieren |
| Erfolgsquote je Versuch | Grundchance **20–30 %**; mit Fähigkeit P +10–15 %; mit Spitzhacke +9 +40–50 %; Maximum **75–85 %** | die meisten Versuche gehen daneben → der Loop läuft **oft** durch, Tempo zählt |
| Lebensdauer einer Ader | **~10 Minuten**, dann verschwindet sie | ein Lauf ist naturgemäß **kurz**. Der Bot MUSS das Ende erkennen — sonst hackt er auf leeren Boden |
| Spitzhacke | sammelt Punkte, Aufwertung bis +9 (1.536.000 Punkte); Aufwertung kann fehlschlagen, Hacke geht dabei **nicht** kaputt | keine Haltbarkeits-Logik nötig |
| Fähigkeit „Bergbau“ | 41 Bücher (1–20, M1–M10, G1–G10, P); höhere Stufe = mehr Erz je Ader | reine Spielerentscheidung |
| Erztypen | 23 Adern (Quarz … Kobalt), u. a. Berg Sohan, Bakra, Donnerberge | irrelevant: der Nutzer wählt die Ader |
| Verarbeitung | Alchemist + Geiststeine, 60 % (spezialisiert) bzw. 30 %; veredelt in 3-Slot-Schmuck, Buff 6–24 h | eigenes NPC-Modul, **nicht** in diesem Bau |

**Die entscheidende Zahl ist die Lebensdauer.** Eine Ader ist nach spätestens
~10 Minuten weg. Ein Bot, der stundenlang auf dieselbe Stelle klickt, tut das
also die meiste Zeit ins Leere — und *das* ist es, was einem Mitspieler auffällt,
nicht der Takt. Deshalb sind Ader-Prüfung und Anlauf-Kontrolle keine Kür,
sondern der Kern.

---

## 2. Recherche: was die bestehenden GitHub-Bots machen

| Projekt | Ansatz | Was übernommen wurde |
| --- | --- | --- |
| **bearkillerPT/metinCV** | HSV-Masken statt OCR; ausdrücklich *screenshot-only*, „no code injection or memory manipulation“; rät selbst davon ab, zu viele Stunden am Stück zu laufen | Bestätigung der Doktrin. Die Selbst-Warnung ist im Kern derselbe Punkt wie unsere Sitzungs-Obergrenze |
| **philipp-kurz/Metin2-Bot** | OpenCV/HSV + Haar-Cascades, Zustandsmaschine, mehrere Threads, Tesseract-OCR, **Telegram-Benachrichtigung** | Trennung Vision-Thread / Action-Thread. Die Telegram-Idee ist gut und ist als Folgeschritt notiert („Ader weg“ aufs Handy) |
| **jamnicki/metin2_vision_bot** | YOLOv8-Objekterkennung, Tesseract, Win-API | YOLO wäre hier **Overkill**: es bräuchte einen beschrifteten Datensatz für Erzadern, und unser Anker kommt ohnehin vom Nutzer. Bewusst nicht gebaut |
| **cpu100-PHANTOM/PHANTOM-Metin2-AI-Bot** | YOLO je Metin-Typ, HP-Templates, Ziel-Warteschlange, Dual-Client — **Eingabe über den Interception-Kernel-Treiber**, SendInput nur als Rückfall | **Bewusst abgelehnt.** Ein Kernel-Eingabetreiber ist genau die Eskalation, die die Projekt-Doktrin ausschließt: er verlangt eine Treiberinstallation, hinterlässt also eine dauerhafte, gut sichtbare Spur auf dem Rechner — das Gegenteil von „unauffällig“ |
| **nicoladarius**, **MetinOpenBot**, **predaalex**, **ikevin127** | pyautogui / imagesearch / pytesseract, feste Koordinaten | nichts Neues |

**Die gemeinsame Schwäche aller sechs** — und genau da setzt dieser Bau an:

1. **Feste Schwellenwerte im Code.** Ein Zahlenwert, der auf dem Rechner des
   Autors passte. → Hier wird die Schwelle **gemessen** (`record`).
2. **Feste Auflösung / feste Pixelkoordinaten.** → Hier ist alles ein Bruchteil
   der Client-Fläche; Vorlagen werden maßstab-tolerant gesucht (`scale_match`).
3. **Kein Offline-Test.** Man merkt erst im Spiel, dass die Einstellung falsch
   ist. → Hier gibt es `replay`: die eigene Aufnahme läuft durch dieselbe
   Zustandsmaschine, und man sieht *vorher*, wann der Bot geklickt hätte.
4. **Keine Lebendigkeits-Garantie.** Versagt die Erkennung, steht der Bot.
   → Hier gibt es den Wachhund.

---

## 3. Der Entwurf

### 3.1 Woran der Bot „Abbau läuft“ erkennt

Drei Signale, absichtlich verschieden stark. Der Trick dabei: die Fehlerrichtungen
sind **nicht symmetrisch**, und der Entwurf nutzt das aus.

> **Ein erneuter Klick auf eine noch laufende Ader ist im Spiel folgenlos** —
> derselbe Befehl wird nur neu erteilt. *Gar nicht* mehr zu klicken kostet
> dagegen die ganze Sitzung. Also darf die Erkennung ruhig zu oft „fertig“
> sagen; sie darf nur nie dauerhaft „läuft noch“ sagen.

1. **Bewegung** (primär, sorgt für *Promptheit*).
   Bilddifferenz über einen Ausschnitt um Figur + Ader; das Maß ist der *Anteil*
   veränderter Pixel, damit es nicht an der Ausschnittgröße hängt. Vorher wird
   auf 96 px Kante heruntergerechnet — das mittelt Rauschen weg und macht eine
   auf einem Rechner gemessene Schwelle auf einen anderen übertragbar.
   Braucht **keine Vorlage, keine Sprache, keine feste Auflösung**.
2. **Wachhund** (sorgt für *Lebendigkeit*, garantiert).
   Kam `watchdog_s` lang kein Klick, wird trotzdem geklickt. Deshalb ist eine
   mittelmäßige Bewegungserkennung hier nicht schlimm.
3. **Ader-Vorlage** (sorgt für *Sicherheit*).
   Der Ausschnitt an der geklickten Stelle wird gemerkt und maßstab-tolerant
   wiedergesucht. Verschwindet die Ader, hält der Bot an.

   *Der Knackpunkt dabei:* beim Abbau steht die **Figur vor der Ader** und
   verdeckt sie. Eine Vorlage, die nur die freie Ader kennt, fällt dann bei
   jedem Zyklus durch. `VeinRef` hält deshalb **mehrere** Ansichten und lernt
   die verdeckte im Betrieb dazu — aber nur, wenn unabhängig feststeht, dass die
   Ader noch da ist (nämlich während gehackt wird). Sonst merkt sich der Bot
   leeren Boden als „Ader“ und die Sicherung wäre wertlos.

### 3.2 Zustandsmaschine

```
        Nutzer klickt die Ader  ──arm()──►  SWINGING
                                             │
        Bewegung hört auf (quiet_frames)     ▼
                                          COOLDOWN ──Bewegung kommt wieder──► SWINGING
                                             │                                (kein Klick)
        Wartezeit 1–3 s um, Ader geprüft     ▼
                                           KLICK  ──►  SWINGING
                                             │
        Ader weg │ keine Reaktion │ Sitzung um │ F6
                                             ▼
                                          STOPPED
```

Die Maschine ist **rein**: kein `cv2`, kein `pydirectinput`, keine echte Uhr.
Sie bekommt je Bild nur `active` (bewegt sich was?) und optional `vein_ncc`
(passt die Ader-Vorlage noch?) und liefert `nichts` / `click` / `stop`.
Deshalb lässt sich eine Aufnahme offline durch exakt dieselbe Logik schicken.

### 3.3 Auflösungs-Unabhängigkeit („in any resolution“)

* Alle Längen hängen an der Client-**Höhe**, nicht an der Breite — sonst wird
  der Suchbereich auf einem Ultrawide absurd groß, obwohl die Figur gleich groß
  bleibt.
* Die Figur steht in Metin2 kameragebunden **immer ungefähr in der Bildmitte** —
  ein Kasten „um die Mitte“ ist damit per Konstruktion auflösungsunabhängig.
* Der geklickte Punkt wird als **Bruchteil** gespeichert, nicht als Pixel.
* Vorlagen werden über `scale_match` **maßstab-tolerant** gesucht (das Modul
  existierte schon, für Clients mit größer gezeichneter Oberfläche).
* `tests/test_mining_geometry.py` prüft das gegen 800×600 bis 3440×1440.

### 3.4 Menschlicher Takt

Die Linie aus dem Projekt (Entscheidung 1.6.16/1.6.17) wird beibehalten:
**gestreut wird die ZEIT, nicht der Weg.** Was über die Leitung geht, sind
Aktionen und ihre Zeitpunkte — nicht die Pixel, über die der Cursor gefahren ist.

* Nachklick-Zeit gleichverteilt im 1–3-s-Fenster, danach durch den vorhandenen
  `pacing.Pacer` (Takt-Jitter, Mikropausen alle 15–40 Aktionen).
* Klickpunkt um wenige Pixel gestreut — bei einer Ader risikolos, anders als
  beim 45×17-„Ja“-Knopf des Puzzles.
* Maus springt direkt (deine Entscheidung: Tempo vor Bewegungsmuster);
  `"mouse_path": "arc"` schaltet die Bogenbahn zu, wenn du sie doch willst.
* Optionale Sitzungs-Obergrenze mit Streuung.

---

## 4. Bedienung

```
py mining_cli.py record     # 1× ~90 s von Hand abbauen — misst die Schwelle
py mining_cli.py replay mining_record_....jsonl    # prüft die Einstellung offline
py mining_cli.py run        # scharf: Ader anklicken, Bot übernimmt. F6 = Stopp
```

`record` und `run` warten beide darauf, dass **du** die Ader anklickst; der Klick
wird nur mitgehört (`GetAsyncKeyState` + `GetCursorPos` — dieselben rein lesenden
`user32`-Aufrufe wie bei der bestehenden Fenster-Markierung, kein globaler Hook).

### Einstellungen (`mining_config.json`)

| Schlüssel | Default | Bedeutung |
| --- | --- | --- |
| `reclick_min_s` / `reclick_max_s` | 1.0 / 3.0 | dein Nachklick-Fenster |
| `activity_threshold` | gemessen | ab wann gilt das Bild als „bewegt“ |
| `quiet_frames` | gemessen (4) | so viele ruhige Bilder = Abbau vorbei |
| `motion_grace_s` | gemessen (1.2) | **die wichtigste Zahl**, siehe unten |
| `watchdog_s` | 12.0 | Notklick, falls die Erkennung versagt. 0 = aus |
| `max_missed_starts` | 3 | so viele Klicks ohne Reaktion → Stopp |
| `vein_strict` | false | true = bei „Ader weg“ hart anhalten |
| `mouse_path` | `jump` | `arc` für die Bezier-Bahn |
| `session_minutes` | 0 | Sitzungs-Obergrenze (0 = aus) |

> ### Die eine Falle, auf die du achten musst
>
> **`motion_grace_s` darf nicht länger sein als die echte Pause zwischen zwei
> Schwüngen.** Diese Schonfrist setzt die Ruhe-Zählung nach jedem Klick kurz
> aus (die Figur muss ausholen). Ist sie zu lang, sieht der Bot *nie* Ruhe und
> läuft nur noch über den Wachhund: er klickt dann alle 12 s statt 1–3 s nach
> dem Ende. Er *funktioniert* dabei — er ist nur um ein Vielfaches langsamer,
> und der Takt wird ausgerechnet dadurch wieder gleichmäßig.
>
> `record` misst den richtigen Wert automatisch, und `replay` sagt es dir
> ausdrücklich, wenn der Wachhund den Lauf trägt.

---

## 5. Live-Verifikation — was ICH nicht prüfen konnte

Headless getestet ist die gesamte Logik (138 Tests, inkl. einer synthetischen
Abbau-Szene durch die volle Kette). **Nicht** prüfbar war alles, was ein
laufendes Spiel braucht. Bitte in dieser Reihenfolge:

1. **Schlägt die Schwungbewegung überhaupt messbar aus?**
   `record` laufen lassen. Sagt es `[OK]` mit deutlichem Abstand → Grundlage
   steht. Sagt es `[UNSICHER]` → die Bewegungserkennung trägt an dieser Stelle
   nicht (zu weit weg gezoomt, zu viel Fremdbewegung), dann melde dich mit der
   Ausgabe, dann bauen wir das zweite Signal (Chat-OCR über den vorhandenen
   Glyphen-Atlas aus `fishing_chat`).
2. **Sitzt der Figur-Kasten?** Nur relevant, wenn 1. schiefgeht. Falls dein
   Kamera-Zoom die Figur nicht mittig zeigt: `CHAR_CENTER_FRAC` in
   `mining/geometry.py` ist die einzige Stellschraube.
3. **`replay` auf deiner Aufnahme** — klickt er an den richtigen Stellen?
4. **`run` an einer echten Ader**, ~2 Minuten, danebenstehen. Prüfen:
   trifft der Klick die Ader, hält er beim Verschwinden der Ader an, greift F6.
5. **Ader-Prüfung**: erst nach 4. `"vein_strict": true` setzen und schauen, ob
   sie ohne Fehlalarm durchhält.

Erst danach lohnt sich die GUI-Integration (eigener Reiter, `config`-Abschnitt,
`worker_modes.run_mining` für Multiclient, i18n, `.spec`-Einträge). Der
Eingabe-Seam (`set_input_backend`) ist schon drin, damit der Tripwire-Test
`test_no_direct_input` später nicht anschlägt.

---

## 6. Ehrlicher ToS-/Bann-Hinweis

Unverändert gültig, und in deinem Fall nicht theoretisch — dein letzter Account
ist nach Tool-Nutzung gesperrt worden.

* **Jede** Automation auf offiziellen Gameforge-Servern verstößt gegen die
  Metin2-ToS, auch rein extern.
* **Rein extern erspart** die Injection-/Memory-/Treiber-Fläche (siehe die
  Absage an den Interception-Ansatz in §2). Das ist der einzige verteidigbare
  Weg — aber es ist eine Reduktion der Angriffsfläche, **keine Tarnung**.
* **Was bleibt**, greift methodenunabhängig: Verhaltens-Heuristiken und vor
  allem **Meldungen durch Mitspieler**. Bergbau ist dafür ein besonders
  exponierter Fall — man steht sichtbar in der offenen Welt, an einem Ort, den
  andere Spieler gezielt aufsuchen, weil sie dieselbe Ader wollen.
* Takt-Streuung hilft **gegen maschinelle Auswertung von Aktionsabständen, und
  gegen sonst nichts.** Wer neun Stunden am selben Fleck steht, fällt trotzdem
  auf. Die wirksamsten Einstellungen in diesem Modul sind deshalb nicht der
  Jitter, sondern `session_minutes` und der harte Stopp bei erschöpfter Ader.

---

## Quellen

- [Bergbau — Metin2 Wiki (DE)](https://de-wiki.metin2.gameforge.com/index.php/Bergbau)
- [Spitzhacke — Metin2 Wiki (DE)](https://de-wiki.metin2.gameforge.com/index.php/Spitzhacke)
- [Kategorie: NPC/Erzader — Metin2 Wiki (DE)](https://de-wiki.metin2.gameforge.com/index.php/Kategorie:NPC/Erzader)
- [Mining Guide — Metin2 Wiki (EN)](https://en-wiki.metin2.gameforge.com/index.php/Mining_Guide)
- [Mining — Metin2 Wiki (EN)](https://en-wiki.metin2.gameforge.com/index.php/Mining)
- [bearkillerPT/metinCV](https://github.com/bearkillerPT/metinCV)
- [philipp-kurz/Metin2-Bot](https://github.com/philipp-kurz/Metin2-Bot)
- [jamnicki/metin2_vision_bot](https://github.com/jamnicki/metin2_vision_bot)
- [cpu100-PHANTOM/PHANTOM-Metin2-AI-Bot](https://github.com/cpu100-PHANTOM/PHANTOM-Metin2-AI-Bot)
- [nicoladarius/Metin2-Automatic-Farming-Bot](https://github.com/nicoladarius/Metin2-Automatic-Farming-Bot)
- [github.com/topics/metin2](https://github.com/topics/metin2)
