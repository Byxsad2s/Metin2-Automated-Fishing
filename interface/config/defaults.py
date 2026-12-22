"""Default-Schema und erlaubte Wertebereiche/Enums fuer die Bot-Konfiguration.

Reine Daten-/Konstanten-Schicht (NUR :mod:`copy` aus der Standardbibliothek fuer
den ``DEFAULTS``-Schutz). Bewusst toolkit-frei, damit ueberall importier- und
testbar -- auch headless und aus der gepackten ``.exe`` heraus.

Diese Konstanten sind die EINE Wahrheit ueber erlaubte Werte; sowohl die
Validierung (:mod:`interface.config.validate`) als auch die UI lesen von hier.
"""

# -- Erlaubte Wertebereiche / Enums (eine einzige Wahrheit) -----------------

DETECTION_MODES = ('default', 'auto', 'mark')

#: Farbwelten der Oberflaeche (s. interface/widgets.py).
UI_THEMES = ('hell', 'dunkel')

#: Streuradius der Mausbewegung um den Zielpunkt (Pixel). 0 = exakt.
#: Nach oben gedeckelt, damit die Streuung nie aus der Zelle laeuft
#: (eine Puzzle-Zelle ist 32 px, der Ja-Knopf 45x17).
MOUSE_JITTER_MIN, MOUSE_JITTER_MAX = 0, 8
# Bewegungsprofile der Maus (human_mouse.py). 'human' = volles Modell,
# 'fast' = kurze Bogenbahn (Verhalten 1.6.15-1.6.19), 'jump' = Direktsprung.
MOUSE_PROFILES = ('human', 'fast', 'jump')
# Gewollte Trefferquote beim Fischklick. Die Untergrenze ist kein Geschmack,
# sondern eine Schutzgrenze: unter 50 % waere der Bot funktionsunfaehig, und
# eine 0 in der Config soll ihn nicht stilllegen.
FISH_HIT_RATE_MIN, FISH_HIT_RATE_MAX = 0.5, 1.0
# Radius des anklickbaren Fisch-Kerns (Vorlage images/fiss.jpg ist 41x32).
FISH_RADIUS_MIN, FISH_RADIUS_MAX = 2, 30
# Obergrenze der Anfahrt auf den Fisch. 0 = kein Deckel (volle Fitts-Zeit).
MOUSE_MOVE_CAP_MIN, MOUSE_MOVE_CAP_MAX = 0.0, 1.0
COLOR_MODES = ('single', 'multi')
SOLVER_MODES = ('standard', 'trained')
APP_MODES = ('fishing', 'puzzle',
             'energiesplitter_hammer', 'energiesplitter_dagger')
COLOR_PATCHES = (3, 5)

# -- Energiesplitter: erlaubte Enums + Wertebereiche (eine einzige Wahrheit) -
# Tempo-Profil -> wirkt auf settle/poll-Skalen (nie unter dem Render-Minimum).
SPEED_PROFILES = ('safe', 'fast')
# Aktion 1: Anzahl 200er-Hammer-Stacks (X), die gekauft werden.
ES_STACK_MIN = 1
ES_STACK_MAX = 1000
# Aktion 2: Dolche pro Runde (so viele Dolche werden je Runde gekauft, bevor sie
# einzeln nacheinander verarbeitet werden).
ES_DAGGERS_MIN = 1
ES_DAGGERS_MAX = 40
# Per-Operation-Pausen (Maus/Tastatur) -- wie der globale pydirectinput.PAUSE.
ES_PAUSE_MIN = 0.03
ES_PAUSE_MAX = 0.3
# Aktions-Obergrenze (Endlos-Schutz). 0 = auto; explizit gesetzt hart geklemmt.
ES_MAXACT_MIN = 1
ES_MAXACT_MAX = 100000
# Stop nach N nicht-verifizierten Aktionen in Folge.
ES_UNVERIF_MIN = 1
ES_UNVERIF_MAX = 20
# Anteiliger Jitter auf ALLE Intervalle (Anti-Cheat-Verschleierung).
ES_JITTER_MIN = 0.0
ES_JITTER_MAX = 0.5

# Golden-Tuna-Dialog: welcher der 3 senkrecht gestapelten Knoepfe geklickt
# wird. 1 = Freilassen, 2 = Aufschneiden, 3 = Als Koeder benutzen (Default).
GOLDEN_TUNA_ACTIONS = (1, 2, 3)

# Zeitlimit-Aktionen (fishing.timer_action): Stoppen ODER Inventar-Cleanup
# mit Auto-Neustart (siehe DEFAULTS['fishing']['timer_action']).
TIMER_ACTIONS = ('stop', 'cleanup')

# Erlaubte Sonderpunkt-Schluessel fuer ``mark_keypoints`` (Overrides der
# geometry-Defaults). Jeder Wert ist ein [x, y]-Integer-Paar (Referenzkoordinate
# auf dem 260x170-Board). Unbekannte Schluessel werden bei der Validierung
# verworfen.
KEYPOINT_KEYS = ('color', 'getpiece', 'confirm', 'cake')

# Slider-Grenzen fuer die drei Fishing-Timings (Spec: 0.1s - 20s).
DELAY_MIN = 0.1
DELAY_MAX = 20.0

# Grenzen fuer die Overlay-Deckkraft (Mark-/Vorschau-Overlay). 0.4 = noch klar
# durchscheinend (pixelgenaues Platzieren), 1.0 = voll deckend. Default bewusst
# deckender als der historische 0.45-Wert, weil das alte Overlay zu transparent
# war. Wird via Tk-Attribut '-alpha' auf beide Overlays angewandt; kein Bot-Wert
# (taucht NICHT in to_values auf).
OVERLAY_OPACITY_MIN = 0.4
OVERLAY_OPACITY_MAX = 1.0
# Wartezeit zwischen den Puzzle-State-Schritten (Sekunden), einstellbar.
PUZZLE_DELAY_MIN = 0.01
PUZZLE_DELAY_MAX = 1.0

# Erlaubte Hotkey-Tokens fuer Angeln (pydirectinput-Keynamen). Einzelne
# Ziffern/Buchstaben + eine Whitelist gebraeuchlicher Sondertasten. Ungueltige
# Eingaben fallen auf den Default zurueck -> kein Crash mitten im Lauf.
HOTKEY_TOKENS = (
    'space', 'enter', 'tab', 'esc', 'shift', 'ctrl', 'alt',
    'f1', 'f2', 'f3', 'f4', 'f5', 'f6', 'f7', 'f8', 'f9', 'f10', 'f11', 'f12',
)

# -- Fish-Event-Fenster + Telemetrie (Run 1) --------------------------------
# Wochentage 0..6 (Montag=0 .. Sonntag=6, wie datetime.weekday()).
WEEKDAYS = (0, 1, 2, 3, 4, 5, 6)
# "Warnung N Minuten vor Ende" -- 0 = aus, max 24h.
EVENT_WARN_MIN_MAX = 1440
# Telemetrie-Sendeintervall (Sekunden): nicht zu aggressiv (Server-Last) und
# nicht laenger als ~1h. Default 120s (Spec).
TELEMETRY_INTERVAL_MIN = 30
TELEMETRY_INTERVAL_MAX = 3600
TELEMETRY_INTERVAL_DEFAULT = 120
# Laengenkappen (defensiv -- ein kaputtes Feld darf nichts Riesiges erzeugen).
USERNAME_MAXLEN = 32
URL_MAXLEN = 300
# Random install-id (uuid4 hex = 32 Zeichen; str-Form 36) -- defensiv gekappt.
# Mirrort telemetry.hwid.INSTALL_ID_MAXLEN + server HWID_MAXLEN.
INSTALL_ID_MAXLEN = 64
# Plausibilitaets-Obergrenzen fuer die Statistik (nur zur Konsistenz; der Server
# validiert hart -- hier nur, damit die UI/der Sender nichts Absurdes anzeigt).
STATS_MAX_COUNT = 100_000_000        # 100 Mio Faenge/Puzzles
STATS_MAX_RUNTIME_S = 100_000_000.0  # ~3 Jahre Laufzeit in Sekunden

# Live-Telemetrie-Endpoint (eigene Subdomain auf dem netcup-Server, isolierter
# Container hinter kilab-nginx + Let's-Encrypt). Der anonyme Zaehler sendet erst,
# wenn eine echte URL gesetzt ist (hier immer der Fall).
DEFAULT_SUBMIT_URL = 'https://telemetry.musketier.net/submit'
DEFAULT_LEADERBOARD_URL = 'https://telemetry.musketier.net/leaderboard'

# Stabile Position: NEBEN der EXE (frozen/Portable) bzw. 'config.json' im CWD
# (Dev/Test). Der frueher nackte CWD-Pfad liess die Portable-EXE bei jedem Start
# die Config verlieren (Re-Onboarding + neue install_id). Siehe paths.py.
from .paths import config_path as _config_path  # noqa: E402

DEFAULT_CONFIG_PATH = _config_path()

# Vollstaendiges Default-Schema. Entspricht exakt dem heutigen Verhalten:
#   * Fishing-Timings 2.0s (wie FishingBot.bait_time/throw_time/game_time = 2),
#   * Puzzle Detection 'default' (feste Position 270,227),
#   * Color 'single' (1 Pixel/Zelle), Solver 'standard' (Greedy).
DEFAULTS = {
    'version': 1,
    'language': 'en',
    'mode': 'fishing',
    'fishing': {
        'bait_time': 2.0,
        'throw_time': 2.0,
        'start_game_time': 2.0,
        'stop_after_enabled': False,
        'stop_after_minutes': 0,
        # Was beim Ablauf des Zeitlimits passiert (entweder/oder):
        #   'stop'    = Bot stoppt (historisches Verhalten, Default/byte-stabil)
        #   'cleanup' = Bot stoppt -> Inventar-Offen-Check -> Scan -> Managen
        #               (Grillen/Wegwerfen laut Markierungen) -> nach 40s-
        #               Countdown startet das Angeln automatisch neu.
        'timer_action': 'stop',
        'golden_tuna_action': 3,
        'bait_key': '2',          # In-Game-Taste, die Koeder wirft
        'cast_key': '1',          # In-Game-Taste, die die Angel auswirft
        # Mount-Animation-Cancel (opt-in): nach jedem Minispiel auf-/absteigen,
        # um die Fang-Animation abzubrechen -> schnelleres Neu-Auswerfen.
        # Default AUS + Taste '3' -> Verhalten byte-stabil.
        'mount_enabled': False,
        'mount_key': '3',
        # Angel-Whitelist (opt-in): liest beim Biss den Chat-Streifen und bricht
        # das Minispiel ab, wenn der Fang im Inventar als "entfernen" markiert ist
        # (oder eine Niete). Default AUS -> angelt ALLES -> byte-stabil. Welche
        # Fische gewollt sind, kommt aus den Inventar-3-Zustaenden (KEEP/CAMPFIRE
        # = angeln, REMOVE = abbrechen), die der RunLoop auf die Bot-Instanz
        # injiziert (kein eigener Config-Block noetig).
        'whitelist_enabled': False,
        # Koeder-Nachlegen (opt-in): erkennt der Bot waehrend des Angelns den
        # Koeder-Quickslot (= der bait_key-Slot) leer, legt er EINEN Koeder aus
        # dem Inventar nach (refill.refill_from_inventory). Ist kein Koeder mehr
        # da, stoppt der Bot mit klarem Hinweis. Default AUS -> byte-stabil (der
        # Bot prueft den Slot dann nie). Reuse der fertigen Engine interface/
        # refill.py; der RunLoop injiziert wincap/db/calib analog zur Whitelist.
        'bait_refill_enabled': False,
        # -- Rundenende (s. fishingbot.py) ---------------------------------
        # Frueher EIN fester 5-s-Wert ab Beginn der Minispiel-Phase, egal ob
        # laengst gefangen war. Am Live-Log gemessen war die Runde im Median
        # schon vorbei, wenn der Bot noch wartete -> jede Runde mindestens 5 s.
        # Jetzt zwei getrennte Zeiten:
        #
        # Nach einem Biss: so lange muss die Minispiel-Uhr WEG sein, bis die
        # Runde als beendet gilt (Entprellung gegen ein verlorenes Einzelbild).
        # Groesser stellen, falls der Client den naechsten Koeder ablehnt, weil
        # die Fang-Animation noch laeuft.
        'end_debounce_s': 0.4,
        # Ohne jeden Biss: so lange wird gewartet, bevor neu ausgeworfen wird.
        # Das ist der alte 5-s-Wert -- hier hat er seinen Sinn, denn zu frueh
        # auswerfen schneidet den Biss selbst ab.
        'no_bite_wait_s': 5.0,
        # -- Menschliche Maus beim Angeln (v1.6.20) ------------------------
        # Bis 1.6.19 kannte das Angeln UEBERHAUPT KEINE Mausbewegung: jeder
        # Fischklick war ein absoluter Setz-Klick, der Cursor stand im
        # naechsten Bild auf dem Fisch, ohne je dazwischen gewesen zu sein.
        # Ueber eine Nacht ergibt das eine Spur aus lauter Sprungpunkten --
        # das auffaelligste Merkmal, das dieser Bot hatte.
        #
        # 1.6.21: auf Wunsch wieder AUS -- Direktsprung, exakter Klick auf den
        # Fischmittelpunkt. Die Bahn bleibt ueber True zuschaltbar.
        'human_mouse': False,
        # 'human' = volles Bewegungsmodell (Fitts-Zeiten, Anlauf +
        # Korrekturen, Tremor), 'fast' = kurze Bogenbahn wie 1.6.15-1.6.19,
        # 'jump' = Direktsprung wie frueher.
        'mouse_profile': 'human',
        # Klick mit menschlicher Haltedauer (50-110 ms statt 0 ms).
        'mouse_click_hold': True,
        # Obergrenze der Anfahrt auf den Fisch in Sekunden. Der Fisch BEWEGT
        # sich -- eine Hand, die ihn verfolgt, ist schneller als eine, die
        # neu zielt. Groesser = menschlicher, aber mehr verpasste Fische;
        # kleiner = flinker, aber die Bahn wird kurz.
        'mouse_move_cap_s': 0.18,
        # Winziger Cursor-Versatz waehrend der Wartezeiten (Koedern/Auswerfen).
        # Ein Cursor, der minutenlang auf exakt demselben Pixel klebt, ist
        # eindeutiger als jede Klickfolge.
        'mouse_idle_drift': True,
        # GEWOLLTE Trefferquote beim Fischklick (0,5..1,0). 1,0 = immer exakt
        # der Fischmittelpunkt (Verhalten bis 1.6.19). 0,95 heisst: jeder
        # zwanzigste Klick geht KNAPP daneben, wie bei einer Hand. Die
        # tatsaechliche Quote schwankt je nach gezogener Hand um rund +-2
        # Prozentpunkte -- gewollt, sonst waere sie wieder eine Konstante.
        # Default seit 1.6.21: 1,0 (keine absichtlichen Fehlklicks).
        'fish_hit_rate': 1.0,
        # Radius des anklickbaren Fisch-Kerns in Pixeln. Bestimmt zusammen
        # mit fish_hit_rate, wie weit gestreut wird. Die Vorlage
        # images/fiss.jpg misst 41x32 px; der wirklich treffende Kern ist
        # kleiner. Wer die Quote genau treffen will, misst nach.
        'fish_target_radius_px': 12,
        # Einmalige Marke: Rueckkehr zum Direktsprung in 1.6.21 (s. puzzle).
        'mouse_jump_migrated': False,
    },
    'puzzle': {
        # Auto erkennt das Puzzlefeld im gesamten Metin2-Fenster. Dadurch
        # funktioniert der Puzzle-Modus auch bei größeren Fensterauflösungen;
        # bei einem unsicheren Treffer fällt detection.py weiterhin sicher auf
        # die alte 800x600-Referenz zurück. "Mark" bleibt für Sonderlayouts.
        'detection_mode': 'auto',
        # EINMALIGE Umstellung bestehender Installationen: eine config.json aus
        # einer aelteren Version traegt noch 'default' (feste 800x600-Position).
        # Genau dieser Wert war die Ursache dafuer, dass der Puzzle-Modus auf
        # einem groesseren Metin2-Fenster daneben klickte -- der neue Default
        # 'auto' greift bei einem Upgrade sonst NIE, weil er nur fuer FEHLENDE
        # Schluessel gilt. ``io.load`` hebt 'default' deshalb EINMAL auf 'auto'
        # und setzt danach diese Marke; eine spaeter im UI bewusst gewaehlte
        # Einstellung (auch 'default') bleibt ab dann unangetastet.
        'detection_auto_migrated': False,
        'mark_offset': None,
        'mark_size': None,
        'mark_keypoints': {},
        'color_mode': 'single',
        'color_patch': 3,
        'solver_mode': 'standard',
        # Force Deluxe ('Deluxe SOFORT'): setzt die Gold-/Deluxe-Box frueh aufs
        # (fast) leere Brett, max 1x pro Brett -> beste 10er-Truhe. Nur wirksam
        # bei 'trained' + vorhandener Deluxe-Box. Default AUS -> Verhalten
        # unveraendert (byte-stabil).
        'force_deluxe': False,
        # -- Menschliche Mausbewegung (v1.6.20) ----------------------------
        # Der Cursor FAEHRT zum Ziel statt dorthin zu springen: ballistischer
        # Anlauf, ein bis drei Korrekturen, Tremor, Streuung am Ziel,
        # menschliche Klick-Haltedauer (siehe human_mouse.py).
        #
        # HISTORIE: 1.6.15 eingefuehrt, 1.6.16 wieder ausgeschaltet (eine
        # glatte Bezierkurve ohne Korrekturen kostete Durchsatz und war
        # trotzdem keine Hand), 1.6.20 mit einem echten Bewegungsmodell
        # wieder an. Der Preis ist jetzt bewusst bezahlt: rund 0,2-0,5 s je
        # Aktion. Wer den alten Durchsatz will, nimmt mouse_profile 'fast'
        # oder schaltet ab. 1.6.21: auf Wunsch wieder AUS (Direktsprung).
        'human_mouse': False,
        # 'human' = volles Modell, 'fast' = kurze Bogenbahn (1.6.15-1.6.19),
        # 'jump' = Direktsprung.
        'mouse_profile': 'human',
        # Klick mit menschlicher Haltedauer (50-110 ms statt 0 ms).
        'mouse_click_hold': True,
        # Obergrenze der Anfahrt in Sekunden (0 = kein Deckel). Das ist DER
        # Tempo-Regler des Puzzles: gemessen kostet die Bewegung mit Deckel
        # 0,30 rund 0,45 s je Aktion, ohne Deckel rund 0,54 s. Wer den alten
        # Durchsatz braucht, nimmt besser mouse_profile 'fast' -- der ist
        # eine Groessenordnung schneller und immer noch keine Sprungspur.
        'mouse_move_cap_s': 0.30,
        # Streuradius am Zielpunkt in Pixeln (0 = immer exakt derselbe Punkt).
        # 3 px sind auf einer 32-px-Zelle folgenlos. KNOEPFE STREUEN NIE --
        # der Ja-Knopf misst 45x17 px, dort frisst jede Streuung den Rand auf;
        # puzzle._click_board_point faehrt sie ausdruecklich exakt an.
        # Default seit 1.6.21: 0 (immer exakt die Zellmitte).
        'mouse_jitter_px': 0,
        # Einmalige Marke fuer die Umstellung auf Direktsprung in 1.6.16.
        'human_mouse_speed_migrated': False,
        # Einmalige Marke fuer die Rueckkehr zum Direktsprung in 1.6.21: eine
        # config.json, die 1.6.20 auf die Bahn gezogen hat, wird genau EINMAL
        # zurueckgestellt (Defaults gelten nur fuer FEHLENDE Schluessel). Wer
        # die Bahn danach bewusst einschaltet, behaelt sie. Loest die Marke
        # 'human_mouse_v2_migrated' aus 1.6.20 ab.
        'mouse_jump_migrated': False,
        # -- Takt-Randomisierung (pacing.py) -------------------------------
        # Was ein Server sehen kann, sind Aktionen und ihre ZEITPUNKTE -- nicht
        # der Weg des Cursors. Ein fester step_delay erzeugt ueber Stunden eine
        # vollkommen gleichmaessige Aktionsdichte; die folgenden Werte streuen
        # sie. Alles einzeln abschaltbar; alles auf 0/False = exakt der
        # bisherige feste Takt.
        #
        # Streuung der Wartezeit je Aktion in Prozent (0..80). Kostet im Mittel
        # NICHTS -- was eine Aktion laenger dauert, holt die naechste herein.
        'pace_jitter_pct': 35,
        # Mikropause: alle N Aktionen einmal kurz "aufschauen".
        'micro_pause': True,
        'micro_pause_every_min': 15,
        'micro_pause_every_max': 40,
        'micro_pause_min_s': 0.4,
        'micro_pause_max_s': 2.0,
        # (Bis 1.6.18 stand hier zusaetzlich eine Pause von 20-90 s nach jedem
        # geloesten Brett. Sie ist entfernt: sie kollidierte mit dem Selbststart
        # des Puzzles -- waehrend der Pause ist das Brett zu, der Bot hielt das
        # fuer einen Fehler und stoppte nach drei Oeffnungsversuchen. Details in
        # pacing.py.)
        # Sitzungslaenge in Minuten (0 = unbegrenzt). Der Lauf endet sauber
        # nach dem naechsten FERTIGEN Brett, nie mittendrin. Die Grenze wird je
        # Start um 'session_jitter_pct' gestreut, damit nicht jeder Lauf exakt
        # gleich lang ist.
        'session_minutes': 0,
        'session_jitter_pct': 20,
        'overlay_opacity': 0.85,  # Deckkraft Mark-/Vorschau-Overlay (0.4..1.0)
        'step_delay': 0.1,        # Wartezeit zwischen Puzzle-Schritten (0.01..1.0 s)
        # -- Haertung (puzzle_safety): Schutz-Schichten --------------------
        'verify_placements': True,   # ① Platzierungs-Audit: Soll/Ist-Brett loggen
        'board_plausibility': True,  # ④ Garbage-Zellen erkennen -> Brett neu lesen
        'color_stat': 'mean',        # ② Patch-Statistik im 'multi'-Modus (mean|median); median = robust, erst live testen
        # (Box-Nachlegen-Schalter entfernt in v1.3: leere Boxen werden jetzt per
        # Spiel-Neustart ueber die Eventuebersicht behandelt, kein Inventar-Scan.)
    },
    # Energiesplitter: ZWEI Aktionen (Hammer-Kauf @ Alchemist / Dolch-Kauf +
    # sequenzielle Verarbeitung @ Waffenhaendler) unter einer Reiter-Ansicht.
    # Drei Sub-Dicts: hammer / dagger / shared. Sicherer Erststart: dry_run=True
    # (arm-Flag) -> der Bot erkennt nur, kauft/draggt NICHT, bis Phase-0 + die
    # User-Bestaetigung gruen sind. YANG spielt KEINE Rolle (kein Preis, kein
    # Kontostand). Backstops: max_actions + consecutive_unverified_stop +
    # Erkennung-vor-Aktion (siehe energiesplitter/bot.py).
    'energiesplitter': {
        'hammer': {
            'stack_count': 1,             # Aktion 1: ANZAHL 200er-Stacks (X)
            'energie_freischalten': True,  # Aktion 1: Freischalt-Story bei Bedarf
        },
        'dagger': {
            'daggers_per_round': 20,      # Aktion 2: Dolche pro Runde (Default 20)
            # Kauf-Verifikation: 'chat' = Chat-Quittung lesen (Default), 'click' =
            # rein klickbasiert mit Delay (kein OCR; robust bei mehreren Seiten).
            'buy_mode': 'chat',
            'buy_delay_s': 0.35,          # Pause zw. Kaufklicks / Backoff bei Retry
            # AN = vor dem Kauf zuerst die bereits auf Seite 1 liegenden Dolche
            # einzeln verarbeiten (nur Dolche), dann normaler Kauf-Ablauf.
            'process_first': False,
            # Verarbeiten-Tempo (Sek.): Pause zwischen Aufnehmen & Setzen bzw.
            # nach 'Ja' bis zur Re-Read-Pruefung. Das 'Ja'-Klicken selbst ist
            # erkennungsgesteuert (kein fester Timer).
            'process_pickup_s': 0.15,
            'process_confirm_s': 0.4,
        },
        'shared': {
            'speed_profile': 'fast',
            'mouse_pause': 0.05,
            'keyboard_pause': 0.10,
            'max_actions': 0,             # 0 = auto
            'consecutive_unverified_stop': 3,
            'jitter_pct': 0.15,
            # Freigegebene Inventar-Seiten (I-IV als 1-4): der Bot fasst NUR
            # markierte Seiten an (Frei-Slot-Suche/Verarbeitung), unmarkierte
            # bleiben unberuehrt. Default = alle 4 -> byte-identisch zu frueher
            # (Bot nutzt die offene Seite, die immer in der Menge liegt).
            'inventory_pages': [1, 2, 3, 4],
            # Default = SCHARF/Live (User-Entscheidung 2026-06-16: Tester sollen
            # direkt testen koennen). Der 'Scharf/Live'-Schalter bleibt; die
            # Erkennung-vor-Aktion + das Phase-0-GATE stoppen weiterhin sauber,
            # wenn etwas nicht verifiziert ist (kein Blind-Klick).
            'dry_run': False,
        },
    },
    'ui': {
        # Farbwelt der Oberflaeche: 'hell' (Pergament, gewaehlt) oder 'dunkel'
        # (die bisherige Teal-auf-Navy-Welt). Wird beim Start gelesen -- ein
        # Wechsel wirkt nach einem Neustart des Programms.
        'theme': 'hell',
    },
    'log': {
        'show_in_ui': True,
    },
    'window': {                   # Fenster-/Lifecycle-Optionen (alle Default aus)
        'always_on_top': False,
        'minimize_to_tray': False,
        'close_on_metin2_close': False,
        'close_on_timer_expire': False,
    },
    'inventory': {                # Inventar-Scan: Hotkey + (gestubbter) Auto-Scan
        'hotkey': 'i',            # In-Game-Taste, die das Inventar oeffnet
        'auto_scan_after_fishing': False,  # vorerst nur Setting + Roadmap
        # Freigegebene Inventar-SEITEN (1..4). Unmarkierte Seiten fasst der Bot
        # NIRGENDS an -- weder beim Scan noch beim Lagerfeuer, Wegwerfen oder
        # Koeder-Nachlegen: kein Reiter-Klick, kein Screenshot, keine Erkennung.
        # Wer Seite IV dauerhaft leer laesst, spart damit ein Viertel jeder
        # Scanzeit; beim Lagerfeuer zaehlt das mehrfach, weil dort nach JEDEM
        # Feuer neu gescannt wird. Leere Auswahl ist unzulaessig und faellt auf
        # alle vier zurueck (siehe inventory.pages).
        'pages': [1, 2, 3, 4],
        # Vektorisierte Erkennung -- jetzt der EINZIGE Pfad (kein UI-Schalter mehr).
        # Statt die 45 Slots/Seite einzeln in einer Python-Schleife zu matchen,
        # wird die maskierte Differenz fuer ALLE Slots einer Seite in EINER
        # gebatchten numpy-Operation berechnet (s. inventory.itemdb.
        # match_page_distances) und die 4 Seiten ueberlappen im Thread-Pool.
        # Ergebnis ist BIT-IDENTISCH zum Schleifen-Pfad (gleiche InventoryMap),
        # nur schneller -> als Default sicher. Die Validierung migriert ein
        # frueheres False stillschweigend auf True (es war nie eine bewusste
        # User-Wahl); der Schluessel bleibt nur als interner Debug-Default
        # erhalten, falls man den Schleifen-Pfad je wieder einschalten will.
        'fast_recognition': True,
    },
    # Selbstgewaehlter Ranking-Name (einzige "PII"). Leer = anonym (man erscheint
    # unter dem generierten Anon-Namen). Setzen = Opt-in, diesen Namen zu zeigen.
    # Wird NICHT in to_values gereicht -- die Telemetrie liest ihn direkt aus der
    # Config.
    'username': '',
    # Ranking-Telemetrie: ANONYMER, IMMER-AN Zaehler (keine Opt-out-Wahl mehr).
    #   * install_id: zufaellige uuid4, EINMAL beim ersten Lauf erzeugt + hier
    #     gespeichert (leer = noch nicht erzeugt; wird beim ersten Senden lazy
    #     gefuellt). KEINE Hardware-/Geraete-Ableitung.
    #   * enabled: VESTIGIAL (Rueckwaerts-Kompat alter config.json) -- default
    #     True, wird NICHT mehr als Opt-out-Gate gelesen. Das echte "senden wir?"
    #     ist: install_id + submit_url vorhanden UND nicht blockiert.
    #   * consented: merkt, dass das Onboarding entschieden wurde -> Dialog nur
    #     EINMAL.
    'telemetry': {
        'install_id': '',
        'enabled': True,
        'consented': False,
        'submit_url': DEFAULT_SUBMIT_URL,
        'leaderboard_url': DEFAULT_LEADERBOARD_URL,
        'interval_s': TELEMETRY_INTERVAL_DEFAULT,
        # One-shot: the "rate this on GitHub" prompt is shown ONCE after the
        # 10th solved puzzle; this flag (set then) keeps it from re-appearing.
        'rating_prompted': False,
    },
    # Fish-Event-Fenster (zwei). Defaults laut Spec: Sonntag(6) 12:00-16:00 und
    # Mittwoch(2) 00:00-12:00, Zeitzone Europe/Berlin (DST-korrekt). warn_minutes
    # = Warnung N Minuten vor Ende (0 = aus). Die Zeitlogik liegt PUR in
    # event_window.py.
    'events': {
        'windows': [
            {'weekday': 6, 'start': '12:00', 'end': '16:00'},
            {'weekday': 2, 'start': '00:00', 'end': '12:00'},
        ],
        'warn_minutes': 0,
        'timezone': 'Europe/Berlin',
    },
    # Bot-Stop-Hotkey -- global gepollt (GetAsyncKeyState) im Tick, wirkt auch
    # wenn das Spiel den Fokus hat. Default F6, in den Einstellungen aenderbar
    # und im laufenden Stop-Button angezeigt.
    'controls': {
        'stop_hotkey': 'f6',
    },
    'multiclient': {              # Mehrere Spiel-Clients (1-4); Default = Single
        'count': 1,               # leere 'clients' => Single-Client, byte-identisch
        'auto_restart': False,
        'clients': [],            # je Eintrag {'mode': <enum>, 'hwnd': int|None}
    },
}


__all__ = [
    'UI_THEMES',
    'MOUSE_JITTER_MIN',
    'MOUSE_JITTER_MAX',
    'MOUSE_PROFILES',
    'FISH_HIT_RATE_MIN',
    'FISH_HIT_RATE_MAX',
    'FISH_RADIUS_MIN',
    'FISH_RADIUS_MAX',
    'MOUSE_MOVE_CAP_MIN',
    'MOUSE_MOVE_CAP_MAX',
    'DETECTION_MODES', 'COLOR_MODES', 'SOLVER_MODES', 'APP_MODES',
    'COLOR_PATCHES', 'GOLDEN_TUNA_ACTIONS', 'KEYPOINT_KEYS',
    'SPEED_PROFILES',
    'ES_STACK_MIN', 'ES_STACK_MAX', 'ES_DAGGERS_MIN', 'ES_DAGGERS_MAX',
    'ES_PAUSE_MIN', 'ES_PAUSE_MAX', 'ES_MAXACT_MIN', 'ES_MAXACT_MAX',
    'ES_UNVERIF_MIN', 'ES_UNVERIF_MAX', 'ES_JITTER_MIN', 'ES_JITTER_MAX',
    'DELAY_MIN', 'DELAY_MAX', 'OVERLAY_OPACITY_MIN', 'OVERLAY_OPACITY_MAX',
    'PUZZLE_DELAY_MIN', 'PUZZLE_DELAY_MAX',
    'HOTKEY_TOKENS', 'WEEKDAYS', 'EVENT_WARN_MIN_MAX',
    'TELEMETRY_INTERVAL_MIN', 'TELEMETRY_INTERVAL_MAX',
    'TELEMETRY_INTERVAL_DEFAULT', 'USERNAME_MAXLEN', 'URL_MAXLEN',
    'INSTALL_ID_MAXLEN',
    'STATS_MAX_COUNT', 'STATS_MAX_RUNTIME_S',
    'DEFAULT_SUBMIT_URL', 'DEFAULT_LEADERBOARD_URL', 'DEFAULT_CONFIG_PATH',
    'DEFAULTS',
]
