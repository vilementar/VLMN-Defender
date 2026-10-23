r"""Testy NTFS, sond stanu i silnika zmian.

Zawieraja regresje bledow wersji 1.x w rozpoznawaniu stanu.
"""

from __future__ import annotations

import pytest

from sentinel.core import actions as act, engine, exec as sx, ntfs, probes, registry
from sentinel.core.actions import TriState


# --------------------------------------------------------------------------- #
# NTFS - REGRESJA: '1' in stdout lapalo sie na numery wersji
# --------------------------------------------------------------------------- #


def test_last_access_state_czyta_rejestr_a_nie_tekst(monkeypatch):
    """REGRESJA wersji 1.x: ``is_last_access_disabled()`` robila ``'1' in result.stdout``
    na wyjsciu ``fsutil``. Tekst zawiera numer wersji, liczby w nawiasach i etykiety,
    wiec jedynka trafiala sie takze gdy funkcja byla WLACZONA."""

    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 0x80000001)  # user-managed, wylaczone
    assert ntfs.last_access_state() is TriState.ON


def test_last_access_state_wlaczone(monkeypatch):
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 0x80000002)  # user-managed, wlaczone
    assert ntfs.last_access_state() is TriState.OFF


def test_last_access_state_system_managed(monkeypatch):
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 3)  # system-managed, wylaczone
    assert ntfs.last_access_state() is TriState.ON
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 2)  # system-managed, wlaczone
    assert ntfs.last_access_state() is TriState.OFF


def test_last_access_state_brak_wpisu(monkeypatch):
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: None)
    assert ntfs.last_access_state() is TriState.UNKNOWN


def test_8dot3_state(monkeypatch):
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 1)
    assert ntfs.eight_dot_three_state() is TriState.ON
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 0)
    assert ntfs.eight_dot_three_state() is TriState.OFF
    monkeypatch.setattr(registry, "read_int", lambda *a, **k: 3)
    assert ntfs.eight_dot_three_state() is TriState.ON


def test_set_last_access_weryfikuje_odczytem_zwrotnym(monkeypatch):
    """fsutil moga zwrocic sukces, ale rejestr zostanie stary (np. brak uprawnien)."""

    stany = iter([0x80000002])  # po zmianie nadal "wlaczone" - zmiana nie zadzialala
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "fsutil", stdout="OK"))
    monkeypatch.setattr(ntfs, "last_access_state", lambda: TriState.OFF)

    wynik = ntfs.set_last_access(disabled=True)

    assert wynik.ok is False
    assert "wciąż" in wynik.error or "poprzedni stan" in wynik.error


def test_set_last_access_sukces(monkeypatch):
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "fsutil", stdout="OK"))
    monkeypatch.setattr(ntfs, "last_access_state", lambda: TriState.ON)
    wynik = ntfs.set_last_access(disabled=True)
    assert wynik.ok is True


def test_set_last_access_propaguje_blad_fsutil(monkeypatch):
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(False, "fsutil", returncode=5, stderr="Access denied"))
    wynik = ntfs.set_last_access(disabled=True)
    assert wynik.ok is False


# --------------------------------------------------------------------------- #
# RegProbe
# --------------------------------------------------------------------------- #


def test_reg_probe_trafienie(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    p = probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1)
    assert p.read() is TriState.ON


def test_reg_probe_pudlo(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(0, registry.REG_DWORD))
    p = probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1)
    assert p.read() is TriState.OFF


def test_reg_probe_brak_wartosci_uzywa_missing_means(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: None)
    assert probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1, missing_means=TriState.OFF).read() is TriState.OFF
    assert probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=0, missing_means=TriState.ON).read() is TriState.ON


def test_reg_probe_akceptuje_liste_oczekiwanych(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value("3", registry.REG_SZ))
    p = probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=(1, 2, "3"))
    assert p.read() is TriState.ON


def test_reg_probe_invert(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    p = probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1, invert=True)
    assert p.read() is TriState.OFF


def test_reg_probe_porownuje_typy_odpornie(monkeypatch):
    """DWORD 1 i napis '1' musza byc traktowane jako to samo (Windows zapisuje roznie)."""

    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value("1", registry.REG_SZ))
    assert probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1).read() is TriState.ON
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    assert probes.RegProbe(root="HKCU", subkey="X", name="Y", expect="1").read() is TriState.ON


def test_reg_probe_bool_vs_int(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(True, registry.REG_DWORD))
    assert probes.RegProbe(root="HKCU", subkey="X", name="Y", expect=1).read() is TriState.ON


# --------------------------------------------------------------------------- #
# Sondy zlozone
# --------------------------------------------------------------------------- #


def test_multi_reg_probe_wszystkie_on(monkeypatch):
    monkeypatch.setattr(registry, "read_value", lambda *a, **k: registry.Value(1, registry.REG_DWORD))
    p = probes.MultiRegProbe(probes=(
        probes.RegProbe(root="HKCU", subkey="A", name="X", expect=1),
        probes.RegProbe(root="HKCU", subkey="B", name="Y", expect=1),
    ))
    assert p.read() is TriState.ON


def test_multi_reg_probe_mieszany_daje_unknown(monkeypatch):
    """Czesciowo zastosowana zmiana nie jest ani ON ani OFF - UI pokazuje 'nieznane'."""

    wartosci = {"X": 1, "Y": 0}
    monkeypatch.setattr(
        registry, "read_value", lambda hk, sk, name: registry.Value(wartosci.get(name, 0), registry.REG_DWORD)
    )
    p = probes.MultiRegProbe(probes=(
        probes.RegProbe(root="HKCU", subkey="A", name="X", expect=1),
        probes.RegProbe(root="HKCU", subkey="B", name="Y", expect=1),
    ))
    assert p.read() is TriState.UNKNOWN


def test_any_reg_probe(monkeypatch):
    wartosci = {"X": 0, "Y": 1}
    monkeypatch.setattr(
        registry, "read_value", lambda hk, sk, name: registry.Value(wartosci.get(name, 0), registry.REG_DWORD)
    )
    p = probes.AnyRegProbe(probes=(
        probes.RegProbe(root="HKCU", subkey="A", name="X", expect=1),
        probes.RegProbe(root="HKCU", subkey="B", name="Y", expect=1),
    ))
    assert p.read() is TriState.ON


def test_read_probe_nigdy_nie_rzuca_wyjatku():
    class Wybuchowa(probes.Probe):
        def read(self):
            raise RuntimeError("boom")

    assert probes.read_probe(Wybuchowa()) is TriState.UNKNOWN
    assert probes.read_probe(None) is TriState.UNKNOWN


def test_callback_probe_normalizuje_wartosci():
    assert probes.CallbackProbe(handler=lambda: True).read() is TriState.ON
    assert probes.CallbackProbe(handler=lambda: False).read() is TriState.OFF
    assert probes.CallbackProbe(handler=lambda: None).read() is TriState.UNKNOWN
    assert probes.CallbackProbe(handler=None).read() is TriState.UNKNOWN
    assert probes.CallbackProbe(handler=lambda: TriState.ON).read() is TriState.ON


def test_service_probe_z_bufora(monkeypatch):
    monkeypatch.setattr(probes, "service_snapshot", lambda **kw: {"remoteregistry": {"StartMode": "Disabled", "State": "Stopped"}})
    p = probes.ServiceProbe(service="RemoteRegistry", expect_start="Disabled")
    assert p.read() is TriState.ON


def test_service_probe_brak_uslugi(monkeypatch):
    monkeypatch.setattr(probes, "service_snapshot", lambda **kw: {})
    assert probes.ServiceProbe(service="NieMa", expect_start="Disabled").read() is TriState.UNKNOWN


def test_task_probe_z_bufora(monkeypatch):
    monkeypatch.setattr(probes, "task_snapshot", lambda **kw: {"\\microsoft\\windows\\x\\consolidator": "disabled"})
    p = probes.TaskProbe(task_path="\\Microsoft\\Windows\\X\\", task_name="Consolidator", expect_enabled=False)
    assert p.read() is TriState.ON


# --------------------------------------------------------------------------- #
# Silnik - wykonywanie i weryfikacja
# --------------------------------------------------------------------------- #


def _proba_opcja(monkeypatch, stan_przed=TriState.OFF, stan_po=TriState.ON):
    from sentinel.core import catalog

    option = catalog.Option(
        id="testowa",
        title="Testowa opcja",
        description="Opis testowy o wystarczajacej dlugosci zeby przeszedl walidacje katalogu.",
        category="privacy",
        group="Test",
        on=(act.CallbackAction(label="test on", handler=lambda: sx.Result(True, "on", stdout="zrobione")),),
        off=(act.CallbackAction(label="test off", handler=lambda: sx.Result(True, "off", stdout="cofniete")),),
        probe=probes.CallbackProbe(handler=lambda: stan_po),
    )
    return option


def test_apply_option_sukces_z_weryfikacja(monkeypatch, temp_config):
    monkeypatch.setattr(engine, "read_state", lambda option: TriState.ON)
    monkeypatch.setattr(engine.CACHE, "invalidate", lambda: None)
    option = _proba_opcja(monkeypatch)

    wynik = engine.apply_option(option, True, use_backup=False)

    assert wynik.ok is True
    assert wynik.state is TriState.ON
    assert any("zrobione" in d for d in wynik.details)


def test_apply_option_wykrywa_brak_efektu(monkeypatch, temp_config):
    """REGRESJA: polecenie moze zwrocic kod 0, ale system i tak nie zmieni stanu
    (blokada policy/Tamper Protection). Silnik musi to wykryc odczytem zwrotnym."""

    monkeypatch.setattr(engine, "read_state", lambda option: TriState.OFF)  # stan sie NIE zmienil
    monkeypatch.setattr(engine.CACHE, "invalidate", lambda: None)
    option = _proba_opcja(monkeypatch, stan_po=TriState.OFF)

    wynik = engine.apply_option(option, True, use_backup=False)

    assert wynik.ok is False
    assert any("blokuje" in d or "nie udało się" in d for d in wynik.details)


def test_apply_option_bez_akcji(monkeypatch, temp_config):
    from sentinel.core import catalog

    option = catalog.Option(
        id="pusta",
        title="Bez akcji",
        description="Opcja testowa bez przypisanych akcji dla wybranego stanu kierunku.",
        category="privacy",
        group="Test",
        on=(),
        off=(),
        probe=None,
    )
    wynik = engine.apply_option(option, True)
    assert wynik.ok is False
    assert any("brak" in d.lower() for d in wynik.details)


def test_apply_option_zapisuje_kopie(monkeypatch, temp_config):
    from sentinel.core import backup

    zapisane = []
    monkeypatch.setattr(backup, "create", lambda *a, **k: zapisane.append(a))
    monkeypatch.setattr(engine, "read_state", lambda option: TriState.ON)
    monkeypatch.setattr(engine.CACHE, "invalidate", lambda: None)
    option = _proba_opcja(monkeypatch)

    engine.apply_option(option, True, use_backup=True)

    assert zapisane, "wlaczenie opcji powinno zapisac kopie stanu"


def test_apply_many_liczy_sukcesy(monkeypatch, temp_config):
    monkeypatch.setattr(engine, "read_state", lambda option: TriState.ON)
    monkeypatch.setattr(engine.CACHE, "invalidate", lambda: None)
    options = [_proba_opcja(monkeypatch), _proba_opcja(monkeypatch)]

    wynik = engine.apply_many(options, True)

    assert wynik.succeeded == 2
    assert wynik.failed == 0


def test_cached_states_zapisuje_i_odczytuje(temp_config):
    engine._persist_state("testowa", TriState.ON)
    stany = engine.cached_states()
    assert stany.get("testowa") is TriState.ON


def test_state_cache_deleguje_do_modulow(monkeypatch):
    """CACHE.invalidate musi czyszczyc bufory wszystkich modulow core."""

    wywolane = []
    monkeypatch.setattr(probes, "invalidate_service_cache", lambda: wywolane.append("services"))
    monkeypatch.setattr(probes, "invalidate_task_cache", lambda: wywolane.append("tasks"))

    cache = engine.StateCache()
    cache.invalidate()

    assert "services" in wywolane
    assert "tasks" in wywolane