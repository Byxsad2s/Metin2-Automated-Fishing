# -*- coding: utf-8 -*-
"""Erz-Abbau (Bergbau): Wiederanklicken einer Ader, sobald der Abbau endet.

AUFGABENSTELLUNG (vom Nutzer, 2026-09-06)
-----------------------------------------
    "no pathing, i will relog find ores and click it the first time, the bot
     should be able to notice when the mining stops and should repress the ore
     within 1-3 seconds, also doesnt have to pick up"
    "in any resolution"

Daraus folgt ein sehr eng geschnittenes Modul -- und das ist die gute
Nachricht. Was die Roadmap als C-Tier abgelehnt hat ("Vein-Discovery + Welt-
Navigation = Architektur-Sprung, fragil"), faellt hier komplett weg: der Nutzer
sucht die Ader selbst und klickt sie einmal an. Uebrig bleibt genau der Teil,
den dieselbe Roadmap als "Abbau trivial" bezeichnet hat -- und der passt sauber
in die bestehende Doktrin: **extern, Screenshot + simulierte Eingabe, kein
Prozess-Speicher, kein Pathing, keine Welt-Logik.**

AUFBAU (dieselbe Trennung wie ``seher``/``energiesplitter``)
------------------------------------------------------------
* :mod:`mining.geometry`     -- reine Geometrie, aufloesungs-unabhaengig (stdlib)
* :mod:`mining.detect`       -- Bilderkennung auf BGR-Arrays (cv2, weich importiert)
* :mod:`mining.state`        -- reine Zustandsmaschine (stdlib, injizierbare Uhr/RNG)
* :mod:`mining.calibration`  -- Schwellen aus einer echten Aufnahme ableiten (stdlib)
* ``interface.mining_runner`` -- Live-Verdrahtung (Capture/Klick/Log)
* ``tools_mining/``          -- Aufnahme + Offline-Replay zur Verifikation

WIE DER BOT "ABBAU LAEUFT" ERKENNT
----------------------------------
Drei Signale, absichtlich unterschiedlich stark:

1. **Bewegung (primaer, Promptheit).** Waehrend des Abbaus schwingt die Figur.
   In einem Ausschnitt um Figur + Ader aendern sich dabei laufend Pixel; steht
   die Figur still, wird derselbe Ausschnitt ruhig. Ein Bilddifferenz-Mass
   ueber diesen Ausschnitt braucht **keine Vorlage, keine Sprache, keine feste
   Aufloesung** -- deshalb ist es das Hauptsignal.
2. **Wachhund (Lebendigkeit, garantiert).** Kam seit ``watchdog_s`` kein Klick,
   wird trotzdem geklickt. Das ist der Grund, warum eine mittelmaessige
   Bewegungserkennung hier nicht schlimm ist: ein erneuter Klick auf eine noch
   laufende Ader ist im Spiel **folgenlos** (dasselbe Ziel wird neu befohlen).
   Der gefaehrliche Fehler ist der andere -- gar nicht mehr klicken -- und
   genau den schliesst der Wachhund aus.
3. **Ader-Vorlage (Sicherheit).** Der Ausschnitt an der angeklickten Stelle
   wird beim Scharfschalten als Vorlage gemerkt (massstab-tolerant gesucht,
   siehe :mod:`scale_match`). Verschwindet die Ader, matcht sie nicht mehr ->
   der Bot haelt an, statt stundenlang auf leeren Boden zu hacken. Das ist
   Detect-before-Action wie in den anderen Modulen -- und zugleich der Teil,
   der am meisten gegen eine Meldung durch Mitspieler hilft.

EHRLICHE EINORDNUNG (unveraendert zur Roadmap, §6)
--------------------------------------------------
Automation verstoesst auch rein extern gegen die Metin2-ToS. Takt-Streuung
macht den Bot **unauffaelliger, nicht unsichtbar**: stundenlanges Stehen am
selben Fleck faellt Mitspielern auf, egal wie der Takt aussieht. Deshalb hat
dieses Modul eine Sitzungs-Obergrenze und einen harten Stopp bei erschoepfter
Ader -- und **keine** Evasion (kein Treiber-Input, kein Prozess-Speicher,
keine Anti-Detection). Die Linie bleibt: extern bleiben + aufklaeren.
"""

__all__ = ['geometry', 'detect', 'state', 'calibration']
