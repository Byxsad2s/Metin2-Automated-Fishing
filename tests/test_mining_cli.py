# -*- coding: utf-8 -*-
"""CLI des Abbau-Bots: Argumente, Config-Runde, Offline-Replay.

Die Windows-Pfade (``record``/``run``) sind LIVE-only und hier bewusst NICHT
getestet -- sie brauchen ein echtes Spielfenster. Getestet ist alles, was auch
ohne Spiel laeuft: Argumentzerlegung, Laden/Speichern der Einstellungen und
das Offline-Replay, das der Nutzer zum Nachpruefen seiner Aufnahme benutzt.
"""

import json

import pytest

import mining_cli as CLI


def test_parser_knows_every_subcommand():
    p = CLI.build_parser()
    for argv in (['record'], ['calibrate', 'x.jsonl'], ['replay', 'x.jsonl'],
                 ['run']):
        assert p.parse_args(argv).func is not None


def test_main_without_a_subcommand_prints_help_and_fails(capsys):
    assert CLI.main([]) == 1
    assert 'usage' in capsys.readouterr().out.lower()


def test_config_roundtrip(tmp_path):
    path = str(tmp_path / 'cfg.json')
    cfg = CLI.load_config(path)                 # Datei fehlt -> Defaults
    assert cfg['reclick_min_s'] == 1.0 and cfg['reclick_max_s'] == 3.0
    cfg['reclick_max_s'] = 2.5
    assert CLI.save_config(cfg, path)
    assert CLI.load_config(path)['reclick_max_s'] == 2.5


def test_broken_config_falls_back_to_defaults(tmp_path):
    path = tmp_path / 'cfg.json'
    path.write_text('{ kaputt', encoding='utf-8')
    assert CLI.load_config(str(path))['quiet_frames'] >= 1


def _recording(tmp_path, quiet=0.002, active=0.08, cycles=8):
    """Aufnahme mit klar getrennten Phasen -- wie eine gute Live-Aufnahme."""
    rows = [{'event': 'start', 'client': [1024, 768], 'fps': 10.0}]
    for _ in range(cycles):
        rows += [{'activity': active}] * 25 + [{'activity': quiet}] * 20
    path = tmp_path / 'rec.jsonl'
    path.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
    return str(path)


def test_calibrate_writes_the_threshold(tmp_path, capsys):
    cfg = str(tmp_path / 'cfg.json')
    rc = CLI.main(['--config', cfg, 'calibrate', _recording(tmp_path)])
    assert rc == 0
    assert 'OK' in capsys.readouterr().out
    saved = CLI.load_config(cfg)
    assert 0.002 < saved['activity_threshold'] < 0.08
    assert saved['calibrated']['ok'] is True


def test_calibrate_refuses_a_flat_recording(tmp_path, capsys):
    path = _recording(tmp_path, quiet=0.01, active=0.0102)
    assert CLI.main(['--config', str(tmp_path / 'c.json'),
                     'calibrate', path]) == 1
    assert 'UNSICHER' in capsys.readouterr().out


def test_calibrate_on_a_missing_file_is_a_clean_error(tmp_path, capsys):
    assert CLI.main(['calibrate', str(tmp_path / 'nix.jsonl')]) == 2
    assert 'Keine Messwerte' in capsys.readouterr().out


def _click_count(out):
    for line in out.split('\n'):
        if line.endswith('weiter)') and 'Klicks' in line:
            return int(line.split(' ')[0])
    raise AssertionError('keine Klick-Zeile in der Ausgabe:\n' + out)


def test_replay_reports_one_click_per_mining_phase(tmp_path, capsys):
    """8 Abbau-Phasen -> 8 Klicks, alle aus der Bewegungserkennung."""
    cfg = str(tmp_path / 'cfg.json')
    rec = _recording(tmp_path, cycles=8)
    CLI.main(['--config', cfg, 'calibrate', rec])
    # Die Aufnahme hat 2,0-s-Pausen; das Default-Nachklickfenster geht bis 3 s.
    # Beim REPLAY (fester Fahrplan) wuerde ein zu spaeter Klick entfallen --
    # im Spiel nicht, weil die Pause dort bis zum Klick dauert.
    saved = CLI.load_config(cfg)
    saved['reclick_max_s'] = 1.2
    CLI.save_config(saved, cfg)
    capsys.readouterr()

    assert CLI.main(['--config', cfg, 'replay', rec]) == 0
    out = capsys.readouterr().out
    assert _click_count(out) == 8, out
    assert 'davon 0 nur vom Wachhund' in out, out
    assert 'Sieht gut aus' in out, out


def test_replay_names_the_grace_trap_by_name(tmp_path, capsys):
    """Der haeufigste Konfigurationsfehler muss beim Namen genannt werden.

    Schonfrist laenger als die Pause -> der Bot laeuft nur noch ueber den
    Wachhund. Das ist kein Absturz und faellt ohne diesen Hinweis erst nach
    Stunden auf (der Bot "geht ja").
    """
    cfg = str(tmp_path / 'cfg.json')
    rec = _recording(tmp_path, cycles=8)
    CLI.main(['--config', cfg, 'calibrate', rec])
    saved = CLI.load_config(cfg)
    saved['motion_grace_s'] = 3.0          # laenger als die 2,0-s-Pausen
    CLI.save_config(saved, cfg)
    capsys.readouterr()

    CLI.main(['--config', cfg, 'replay', rec])
    out = capsys.readouterr().out
    assert 'Anlauf-Schonfrist' in out and 'Wachhund' in out, out
    assert 'motion_grace_s' in out, out


def test_replay_accepts_an_explicit_threshold(tmp_path, capsys):
    rec = _recording(tmp_path)
    assert CLI.main(['replay', rec, '--threshold', '0.05', '--fps', '10']) == 0
    assert '0.0500' in capsys.readouterr().out


def test_replay_on_a_tiny_recording_is_a_clean_error(tmp_path, capsys):
    path = tmp_path / 'r.jsonl'
    path.write_text('{"activity": 0.1}', encoding='utf-8')
    assert CLI.main(['replay', str(path)]) == 2
    assert 'Zu wenige' in capsys.readouterr().out


@pytest.mark.parametrize('cmd', ['record', 'run'])
def test_windows_only_commands_fail_politely_off_windows(cmd, monkeypatch,
                                                         capsys):
    monkeypatch.setattr(CLI, '_windows_bits', lambda: None)
    assert CLI.main([cmd]) == 2
