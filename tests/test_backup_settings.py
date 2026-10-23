r"""Testy kopii stanu i ustawien aplikacji.

Kopie sa kluczowe: bez nich "wylaczenie" opcji przywracalo wartosc domyslna
Windows, a nie stan sprzed zmiany (tak dzialala wersja 1.x).
"""

from __future__ import annotations

import json
import pathlib

import pytest

from sentinel.core import actions as act, backup, registry, settings
from sentinel.core.actions import TriState


# --------------------------------------------------------------------------- #
# Kopie stanu
# --------------------------------------------------------------------------- #


def test_kopia_zapisuje_istniejaca_wartosc(temp_config, monkeypatch):
    monkeypatch.setattr(
        registry, "read_value", lambda *a, **k: registry.Value(2, registry.REG_DWORD)
    )
    akcje = (act.RegAction(root="HKCU", subkey="X", name="Y", value=1),)

    migawka = backup.create("test", akcje, (), note="test")

    assert len(migawka.entries) == 1
    wpis = migawka.entries[0]
    assert wpis.existed is True
    assert wpis.value == 2
    assert wpis.vtype == registry.REG_DWORD
    assert backup.has("test")


def test_kopia_zapisuje_brak_wartosci(temp_config, monkeypatch):
    """Brak wartosci to tez informacja - przywrocenie musi ja USUNAC, a nie
    ustawic zero."""
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    akcje = (act.RegAction(root="HKCU", subkey="X", name="Y", value=1),)

    migawka = backup.create("test", akcje, (), note="")

    assert migawka.entries[0].existed is False


def test_kopia_zbiera_wpisy_z_obu_kierunkow(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    on = (act.RegAction(root="HKCU", subkey="A", name="X", value=1),)
    off = (act.RegAction(root="HKCU", subkey="B", name="Y", value=0),)

    migawka = backup.create("test", on, off)

    nazwy = {(e.subkey, e.name) for e in migawka.entries}
    assert ("A", "X") in nazwy
    assert ("B", "Y") in nazwy


def test_kopia_pomija_duplikaty(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    akcja = act.RegAction(root="HKCU", subkey="A", name="X", value=1)

    migawka = backup.create("test", (akcja, akcja), (akcja,))

    assert len(migawka.entries) == 1


def test_kopia_ignoruje_akcje_niebedace_rejestrem(temp_config):
    migawka = backup.create("test", (act.ShellAction(command="echo 1"),), ())
    assert migawka.entries == ()


def test_backup_roundtrip_na_dysku(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value("tekst", registry.REG_SZ))
    akcje = (act.RegAction(root="HKCU", subkey="A", name="X", value="nowe", vtype=registry.REG_SZ),)

    backup.create("test", akcje, ())
    odczyt = backup.load("test")

    assert odczyt is not None
    assert odczyt.entries[0].value == "tekst"
    assert odczyt.entries[0].vtype == registry.REG_SZ


def test_backup_serializuje_bajty(temp_config, monkeypatch):
    """UserPreferencesMask to REG_BINARY - JSON nie ma typu bytes."""
    monkeypatch.setattr(
        registry, "read_value", lambda *a, **k: registry.Value(b"\x90\x12\x03\x80", registry.REG_BINARY)
    )
    akcje = (act.RegAction(root="HKCU", subkey="A", name="X", value=b"\x00", vtype=registry.REG_BINARY),)

    backup.create("test", akcje, ())
    odczyt = backup.load("test")

    assert odczyt.entries[0].value == b"\x90\x12\x03\x80"


def test_backup_zapisuje_typ_wartosci(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value("x", registry.REG_EXPAND_SZ))
    akcje = (act.RegAction(root="HKCU", subkey="A", name="X", value="y", vtype=registry.REG_SZ),)

    migawka = backup.create("test", akcje, ())

    assert migawka.entries[0].vtype == registry.REG_EXPAND_SZ


def test_backup_bez_kopii_zwraca_blad(temp_config):
    ok, opis = backup.restore("nie_istnieje")
    assert ok is False
    assert "brak zapisanej kopii" in opis


def test_restore_odtwarza_wartosc(temp_config, monkeypatch):
    zapisane: list[tuple] = []

    def fake_read(hkey, subkey, name):
        return registry.Value(7, registry.REG_DWORD)

    monkeypatch.setattr(registry, "read_value", fake_read)
    monkeypatch.setattr(
        registry,
        "write",
        lambda hk, sk, name, value, vtype=registry.REG_DWORD: (zapisane.append((sk, name, value, vtype)), True)[1],
    )

    backup.create("test", (act.RegAction(root="HKCU", subkey="A", name="X", value=0),), ())
    ok, opis = backup.restore("test")

    assert ok is True
    assert zapisane == [("A", "X", 7, registry.REG_DWORD)]


def test_restore_usuwa_wartosc_ktorej_wczesniej_nie_bylo(temp_config, monkeypatch):
    usuniete: list[tuple] = []
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    monkeypatch.setattr(
        registry, "delete_value", lambda hk, sk, name: (usuniete.append((sk, name)), True)[1]
    )
    zapisane = []
    monkeypatch.setattr(registry, "write", lambda *a, **k: (zapisane.append(a), True)[1])

    backup.create("test", (act.RegAction(root="HKCU", subkey="A", name="X", value=0),), ())
    ok, _ = backup.restore("test")

    assert ok is True
    assert usuniete == [("A", "X")]
    assert zapisane == [], "nie wolno zapisywac wartosci, ktorej wczesniej nie bylo"


def test_restore_raportuje_czesciowe_problemy(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    monkeypatch.setattr(registry, "write", lambda *a, **k: False)

    backup.create("test", (act.RegAction(root="HKCU", subkey="A", name="X", value=0),), ())
    ok, opis = backup.restore("test")

    assert ok is False
    assert "problemy" in opis


def test_forget_usuwa_migawke(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    backup.create("test", (act.RegAction(root="HKCU", subkey="A", name="X", value=0),), ())
    assert backup.has("test") is True
    assert backup.forget("test") is True
    assert backup.has("test") is False


def test_list_backups_sortuje_najnowsze_pierwsze(temp_config, monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    akcja = (act.RegAction(root="HKCU", subkey="A", name="X", value=0),)
    for name in ("a", "b", "c"):
        backup.create(name, akcja, ())

    lista = backup.list_backups()
    assert {s.option_id for s in lista} == {"a", "b", "c"}
    czasy = [s.created for s in lista]
    assert czasy == sorted(czasy, reverse=True)


def test_nazwa_pliku_jest_bezpieczna(temp_config, monkeypatch):
    """Identyfikator z ukośnikami nie moze wyjsc poza katalog kopii."""
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    akcja = (act.RegAction(root="HKCU", subkey="A", name="X", value=0),)

    backup.create("../../etc/passwd", akcja, ())

    import os

    for name in os.listdir(backup.backup_dir()):
        assert os.sep not in name and "/" not in name


# --------------------------------------------------------------------------- #
# Ustawienia
# --------------------------------------------------------------------------- #


def test_domyslne_ustawienia_sa_poprawne(temp_config):
    s = settings.load()
    assert s.dns_provider == "adguard_default"
    assert s.dns_encryption == "doh"
    assert s.dns_validate is True
    assert s.log_to_file is True


def test_zapis_i_odczyt_ustawien(temp_config):
    s = settings.Settings(dns_provider="quad9", window_width=1440, last_tab="security")
    assert settings.save(s) is True

    odczyt = settings.load()
    assert odczyt.dns_provider == "quad9"
    assert odczyt.window_width == 1440
    assert odczyt.last_tab == "security"


def test_zapis_nie_zostawia_plikow_tymczasowych(temp_config):
    settings.save(settings.Settings())
    pliki = [p.name for p in temp_config.iterdir()]
    assert pliki == ["settings.json"], pliki


def test_prune_temp_files_usuwa_osierocone_zapisy(temp_config):
    """Plik ``.settings-*.tmp`` po awarii procesu zostawal w profilu na zawsze."""

    for nazwa in (".settings-abc123.tmp", ".settings-xyz789.tmp"):
        (temp_config / nazwa).write_text("{}", encoding="utf-8")
    (temp_config / "settings.json").write_text("{}", encoding="utf-8")
    (temp_config / "history.jsonl").write_text("", encoding="utf-8")

    assert settings.prune_temp_files() == 2

    pozostale = sorted(p.name for p in temp_config.iterdir())
    assert pozostale == ["history.jsonl", "settings.json"], pozostale


def test_prune_temp_files_nie_rusza_innych_plikow(temp_config):
    """Sprzatanie nie moze usunac manifestu instalacji ani kopii stanu."""

    (temp_config / "install-state.json").write_text("{}", encoding="utf-8")
    (temp_config / "backup").mkdir()
    (temp_config / "backup" / "kopia.json").write_text("{}", encoding="utf-8")
    (temp_config / ".settings-nie-tmp").write_text("", encoding="utf-8")

    assert settings.prune_temp_files() == 0
    assert (temp_config / "install-state.json").is_file()
    assert (temp_config / "backup" / "kopia.json").is_file()
    assert (temp_config / ".settings-nie-tmp").is_file()


def test_uszkodzony_plik_zwraca_domyslne(temp_config):
    (temp_config / "settings.json").write_text("{ to nie json", encoding="utf-8")
    s = settings.load()
    assert s.dns_provider == "adguard_default"


def test_nieznane_klucze_sa_ignorowane(temp_config):
    (temp_config / "settings.json").write_text(
        json.dumps({"dns_provider": "google", "jakis_nowy_klucz": 123}), encoding="utf-8"
    )
    s = settings.load()
    assert s.dns_provider == "google"
    assert not hasattr(s, "jakis_nowy_klucz")


def test_zle_typy_sa_ignorowane(temp_config):
    """Reczne zepsucie pliku nie moze wywrocic aplikacji."""
    (temp_config / "settings.json").write_text(
        json.dumps({"window_width": "szeroko", "log_to_file": "tak"}), encoding="utf-8"
    )
    s = settings.load()
    assert s.window_width == 1180
    assert s.log_to_file is True


def test_schema_version_jest_zapisywana(temp_config):
    settings.save(settings.Settings(schema_version=1))
    surowe = json.loads((temp_config / "settings.json").read_text(encoding="utf-8"))
    assert surowe["schema_version"] == settings.SCHEMA_VERSION


# --------------------------------------------------------------------------- #
# Dziennik
# --------------------------------------------------------------------------- #


def test_log_roundtrip(temp_config):
    wpis = settings.LogEntry(
        timestamp=1_700_000_000.0,
        option_id="dns_adguard_doh",
        title="AdGuard DOH",
        enabled=True,
        ok=True,
        detail="zastosowano",
    )
    assert settings.append_log(wpis) is True

    odczyt = settings.read_log()
    assert len(odczyt) == 1
    assert odczyt[0].option_id == "dns_adguard_doh"
    assert odczyt[0].ok is True


def test_log_odporny_na_uszkodzone_linie(temp_config):
    # ``log_path()`` zwraca str, nie Path - wiec opakowujemy w pathlib.
    path = pathlib.Path(settings.log_path())
    path.write_text('{"ts": 1, "ok": true}\nnie-json\n{"ts": 2, "ok": false}\n', encoding="utf-8")
    odczyt = settings.read_log()
    assert len(odczyt) == 2


def test_log_zwraca_najnowsze_pierwsze(temp_config):
    for index in range(3):
        settings.append_log(
            settings.LogEntry(timestamp=float(index), option_id=f"o{index}", title="", enabled=None, ok=True, detail="")
        )
    odczyt = settings.read_log()
    assert [e.option_id for e in odczyt] == ["o2", "o1", "o0"]


def test_trim_log_przycina_historie(temp_config, monkeypatch):
    monkeypatch.setattr(settings, "MAX_LOG_ENTRIES", 2)
    for index in range(5):
        settings.append_log(
            settings.LogEntry(timestamp=float(index), option_id=f"o{index}", title="", enabled=None, ok=True, detail="")
        )
    settings.trim_log()
    linie = pathlib.Path(settings.log_path()).read_text(encoding="utf-8").strip().splitlines()
    assert len(linie) == 2
