"""Testy manifestu stanu instalacji i przywracania systemu.

Testy nie dotykaja prawdziwego rejestru, uslug ani harmonogramu zadan -
wszystkie wywolania systemowe sa podmieniane atrapami, a manifest trafia do
katalogu tymczasowego (``temp_config``).
"""

from __future__ import annotations

import os
import time

import pytest

from sentinel.core import exec as sx
from sentinel.core import install_state, registry
from sentinel.core.exec import Result
from sentinel.core.install_state import (
    ExpectedKey,
    ExpectedService,
    ExpectedValue,
    InstallRecord,
    KeyEntry,
    RegEntry,
    ServiceEntry,
    Status,
    TaskEntry,
    TreeEntry,
    TreeValue,
)

HKLM = registry.HKLM


@pytest.fixture(autouse=True)
def _izolowany_manifest(temp_config, monkeypatch):
    """Kazdy test dostaje wlasny, pusty manifest."""
    sciezka = str(temp_config / "install-state.json")
    monkeypatch.setattr(install_state, "manifest_path", lambda: sciezka)
    return sciezka


class FakeRegistry:
    """Atrapa funkcji modulu ``registry`` uzywanych przez ``install_state``."""

    def __init__(self, values=None, keys=None, services=None):
        self.values = dict(values or {})
        self.keys = set(keys or [])
        self.services = {k.lower(): v for k, v in (services or {}).items()}
        self.written: list[tuple] = []
        self.deleted_values: list[tuple] = []
        self.deleted_keys: list[tuple] = []
        self.created_keys: list[tuple] = []
        self.fail_on_write = False

    def read_value(self, root, subkey, name):
        raw = self.values.get((root, subkey, name))
        if raw is None:
            return None
        data, vtype = raw
        return registry.Value(data, vtype)

    def read_int(self, root, subkey, name, default=None):
        klucz = subkey.lower().rsplit("\\", 1)[-1]
        if klucz in self.services:
            return self.services[klucz]
        raw = self.values.get((root, subkey, name))
        return default if raw is None else int(raw[0])

    def key_exists(self, root, subkey):
        return (root, subkey) in self.keys

    def write(self, root, subkey, name, data, vtype=registry.REG_DWORD):
        if self.fail_on_write:
            return False
        self.written.append((root, subkey, name, data, vtype))
        return True

    def delete_value(self, root, subkey, name):
        if self.fail_on_write:
            return False
        self.deleted_values.append((root, subkey, name))
        return True

    def delete_key(self, root, subkey):
        if self.fail_on_write:
            return False
        self.deleted_keys.append((root, subkey))
        return True

    def create_key(self, root, subkey):
        if self.fail_on_write:
            return False
        self.created_keys.append((root, subkey))
        return True


class FakeShell:
    """Atrapa ``exec.run`` - rejestruje komendy i udaje ``sc``/``schtasks``."""

    def __init__(self, running=None, tasks=None):
        self.running = dict(running or {})
        self.tasks = set(tasks or [])
        self.calls: list[list[str]] = []

    def __call__(self, command, timeout=None, label=None):
        command = list(command)
        self.calls.append(command)
        text = " ".join(command)
        if command[:2] == ["sc.exe", "query"]:
            name = command[2]
            running = self.running.get(name, False)
            state = "STATE : 4 RUNNING" if running else "STATE : 1 STOPPED"
            return Result(True, text, 0, state)
        if command[:1] == ["sc.exe"]:
            return Result(True, text, 0, "")
        if command[:1] == ["schtasks.exe"]:
            if "/query" in command:
                name = command[command.index("/tn") + 1]
                ok = name in self.tasks
                return Result(ok, text, 0 if ok else 1, "")
            if "/delete" in command:
                name = command[command.index("/tn") + 1]
                self.tasks.discard(name)
                return Result(True, text, 0, "")
        return Result(True, text, 0, "")


@pytest.fixture
def rejestr(monkeypatch):
    fake = FakeRegistry()
    for nazwa in (
        "read_value",
        "read_int",
        "key_exists",
        "write",
        "delete_value",
        "delete_key",
        "create_key",
    ):
        monkeypatch.setattr(registry, nazwa, getattr(fake, nazwa))
    monkeypatch.setattr(install_state, "_dump_tree", lambda root, subkey: ((), False))
    return fake


@pytest.fixture
def powloka(monkeypatch):
    fake = FakeShell()
    monkeypatch.setattr(sx, "run", fake)
    return fake


def _record(**kwargs) -> InstallRecord:
    defaults = dict(
        created=time.time(),
        finished=True,
        options=["privacy.telemetry"],
        actions=3,
        succeeded=3,
        version="2.0",
        playbook_sha="abc123",
    )
    defaults.update(kwargs)
    return InstallRecord(**defaults)


# --------------------------------------------------------------------------- #
# Manifest
# --------------------------------------------------------------------------- #


def test_manifest_roundtrip_zachowuje_wpisy(rejestr):
    rekord = _record(
        registry=[
            RegEntry("HKLM", r"SOFTWARE\Test", "Dword", True, 1, registry.REG_DWORD),
            RegEntry("HKLM", r"SOFTWARE\Test", "Bin", True, b"\x01\x02", registry.REG_BINARY),
            RegEntry("HKLM", r"SOFTWARE\Test", "Multi", True, ["a", "b"], registry.REG_MULTI_SZ),
        ],
        keys=[KeyEntry("HKLM", r"SOFTWARE\Test", True)],
        trees=[
            TreeEntry(
                "HKLM",
                r"SOFTWARE\Test\Tree",
                True,
                (TreeValue(r"SOFTWARE\Test\Tree\Sub", "X", 5, registry.REG_DWORD),),
            )
        ],
        services=[ServiceEntry("DiagTrack", 4, True, True)],
        tasks=[TaskEntry(r"\Microsoft\Windows\Test", True)],
        expected_values=[
            ExpectedValue("HKLM", r"SOFTWARE\Test", "Dword", True, 1, registry.REG_DWORD)
        ],
        expected_keys=[ExpectedKey("HKLM", r"SOFTWARE\Test", True)],
        expected_services=[ExpectedService("DiagTrack", 4)],
    )

    assert install_state.save(rekord) is True
    wczytany = install_state.load()

    assert wczytany is not None
    assert wczytany.registry == rekord.registry
    assert wczytany.registry[1].value == b"\x01\x02"
    assert wczytany.registry[2].value == ["a", "b"]
    assert wczytany.keys == rekord.keys
    assert wczytany.trees == rekord.trees
    assert wczytany.services == rekord.services
    assert wczytany.tasks == rekord.tasks
    assert wczytany.expected_values == rekord.expected_values
    assert wczytany.expected_keys == rekord.expected_keys
    assert wczytany.expected_services == rekord.expected_services


def test_uszkodzony_manifest_jest_ignorowany(rejestr, _izolowany_manifest):
    with open(_izolowany_manifest, "w", encoding="utf-8") as uchwyt:
        uchwyt.write("{ to nie jest json")

    assert install_state.load() is None
    assert install_state.detect()[0] is Status.NOT_INSTALLED
    assert install_state.describe()[0] is Status.NOT_INSTALLED
    assert install_state.can_restore() is False


def test_brak_manifestu_oznacza_brak_instalacji(rejestr):
    assert install_state.load() is None
    assert install_state.detect()[0] is Status.NOT_INSTALLED
    assert install_state.can_restore() is False


def test_zapis_i_czyszczenie_manifestu(rejestr, _izolowany_manifest):
    assert install_state.save(_record()) is True
    assert os.path.isfile(_izolowany_manifest)

    assert install_state.clear() is True
    assert not os.path.isfile(_izolowany_manifest)
    assert install_state.load() is None


def test_manifest_przyjmuje_inna_sciezke(rejestr, tmp_path):
    inna = str(tmp_path / "inny.json")
    assert install_state.save(_record(), inna) is True
    assert install_state.load(inna) is not None
    assert install_state.load() is None
# --------------------------------------------------------------------------- #
# Wykrywanie stanu
# --------------------------------------------------------------------------- #


def test_wgrana_modyfikacja_jest_wykrywana(rejestr):
    rejestr.values[(HKLM, r"SOFTWARE\Test", "Dword")] = (1, registry.REG_DWORD)
    install_state.save(
        _record(
            expected_values=[
                ExpectedValue("HKLM", r"SOFTWARE\Test", "Dword", True, 1, registry.REG_DWORD)
            ]
        )
    )

    status, zmienione, wszystkie = install_state.detect()

    assert status is Status.APPLIED
    assert (zmienione, wszystkie) == (0, 1)
    assert install_state.can_restore() is False

    opis_status, opis = install_state.describe()
    assert opis_status is Status.APPLIED
    assert "wgrana" in opis.lower()


def test_czesc_wpisow_zmieniona_recznie_daje_status_czesciowy(rejestr):
    rejestr.values[(HKLM, r"SOFTWARE\Test", "A")] = (1, registry.REG_DWORD)
    rejestr.values[(HKLM, r"SOFTWARE\Test", "B")] = (0, registry.REG_DWORD)
    install_state.save(
        _record(
            expected_values=[
                ExpectedValue("HKLM", r"SOFTWARE\Test", "A", True, 1, registry.REG_DWORD),
                ExpectedValue("HKLM", r"SOFTWARE\Test", "B", True, 1, registry.REG_DWORD),
            ]
        )
    )

    status, zmienione, wszystkie = install_state.detect()

    assert status is Status.PARTIAL
    assert (zmienione, wszystkie) == (1, 2)
    assert "poza instalatorem" in install_state.describe()[1].lower()


def test_wszystkie_wpisy_zmienione_daje_status_przywrocony(rejestr):
    install_state.save(
        _record(
            expected_values=[
                ExpectedValue("HKLM", r"SOFTWARE\Test", "A", True, 1, registry.REG_DWORD)
            ]
        )
    )

    assert install_state.detect()[0] is Status.REVERTED
    # Manifest bez migawki nie ma czego cofac, mimo statusu REVERTED.
    assert install_state.can_restore() is False


def test_nieudana_instalacja_daje_status_czesciowy(rejestr):
    install_state.save(_record(failed=2, succeeded=1))
    assert install_state.detect()[0] is Status.PARTIAL
    assert "częściowa" in install_state.describe()[1].lower()


def test_przerwana_instalacja_jest_czesciowa(rejestr):
    install_state.save(_record(finished=False))
    assert install_state.detect()[0] is Status.PARTIAL
    assert "przerwana" in install_state.describe()[1].lower()


def test_po_przywroceniu_status_to_przywrocona(rejestr):
    moment = time.mktime((2026, 10, 23, 11, 0, 0, 0, 0, -1))
    install_state.save(_record(restored=moment))

    status, opis = install_state.describe()

    assert status is Status.REVERTED
    assert "przywrocony" in opis.lower().replace("\u00f3", "o")
    assert "11:00" in opis
    assert install_state.can_restore() is False


def test_can_restore_wymaga_wpisow_do_cofniecia(rejestr):
    install_state.save(_record())
    assert install_state.can_restore() is False

    install_state.save(
        _record(registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", False)])
    )
    assert install_state.can_restore() is True


# --------------------------------------------------------------------------- #
# Przywracanie
# --------------------------------------------------------------------------- #


def test_przywracanie_wartosci_i_kluczy_rejestru(rejestr, powloka):
    install_state.save(
        _record(
            registry=[
                RegEntry("HKLM", r"SOFTWARE\Test", "Nowy", False),
                RegEntry("HKLM", r"SOFTWARE\Test", "Stary", True, 7, registry.REG_DWORD),
            ],
            keys=[KeyEntry("HKLM", r"SOFTWARE\Test\Pusty", False)],
        )
    )

    wynik = install_state.restore()

    assert wynik.ok is True
    assert rejestr.deleted_values == [(HKLM, r"SOFTWARE\Test", "Nowy")]
    assert rejestr.written == [(HKLM, r"SOFTWARE\Test", "Stary", 7, registry.REG_DWORD)]
    assert rejestr.deleted_keys == [(HKLM, r"SOFTWARE\Test\Pusty")]
    assert wynik.restored == 3


def test_przywracanie_odtwarza_klucz_ktory_istnial(rejestr, powloka):
    install_state.save(_record(keys=[KeyEntry("HKLM", r"SOFTWARE\Test\Stary", True)]))

    wynik = install_state.restore()

    assert wynik.ok is True
    assert rejestr.created_keys == [(HKLM, r"SOFTWARE\Test\Stary")]
    assert rejestr.deleted_keys == []


def test_przywracanie_przywraca_tryb_uslugi(rejestr, powloka):
    install_state.save(_record(services=[ServiceEntry("DiagTrack", 4, False, True)]))

    wynik = install_state.restore()

    assert wynik.ok is True
    assert ["sc.exe", "config", "DiagTrack", "start= disabled"] in powloka.calls


def test_przywracanie_uruchamia_usluge_ktora_dzialala(rejestr, powloka):
    install_state.save(_record(services=[ServiceEntry("DiagTrack", 2, True, True)]))

    wynik = install_state.restore()

    assert wynik.ok is True
    assert ["sc.exe", "config", "DiagTrack", "start= auto"] in powloka.calls
    assert ["sc.exe", "start", "DiagTrack"] in powloka.calls


def test_usunieta_usluga_jest_raportowana_jako_problem(rejestr, powloka):
    install_state.save(_record(services=[ServiceEntry("DiagTrack", -1, False, False)]))

    wynik = install_state.restore()

    assert wynik.ok is False
    assert "DiagTrack" in wynik.message


def test_przywracanie_usuwa_zadanie_ktorego_wczesniej_nie_bylo(rejestr, powloka):
    powloka.tasks.add(r"\Microsoft\Windows\Test")
    install_state.save(_record(tasks=[TaskEntry(r"\Microsoft\Windows\Test", False)]))

    wynik = install_state.restore()

    assert wynik.ok is True
    assert ["schtasks.exe", "/delete", "/tn", r"\Microsoft\Windows\Test", "/f"] in powloka.calls
    assert r"\Microsoft\Windows\Test" not in powloka.tasks


def test_przywracanie_nie_rusza_zadania_ktore_istnialo(rejestr, powloka):
    install_state.save(_record(tasks=[TaskEntry(r"\Microsoft\Windows\Test", True)]))

    wynik = install_state.restore()

    assert wynik.ok is True
    assert not [wywolanie for wywolanie in powloka.calls if "/delete" in wywolanie]


def test_przywracanie_bez_manifestu_konczy_sie_bledem(rejestr):
    wynik = install_state.restore()

    assert wynik.ok is False
    assert wynik.message


def test_drugie_przywracanie_nic_nie_zmienia(rejestr, powloka):
    install_state.save(_record(registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", False)]))
    assert install_state.restore().ok is True
    rejestr.deleted_values.clear()

    drugi = install_state.restore()

    assert drugi.ok is True
    assert rejestr.deleted_values == []
    assert install_state.detect()[0] is Status.REVERTED


def test_blad_zapisu_jest_raportowany(rejestr, powloka):
    rejestr.fail_on_write = True
    install_state.save(
        _record(
            registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", True, 1, registry.REG_DWORD)]
        )
    )

    wynik = install_state.restore()

    assert wynik.ok is False
    assert wynik.problems
    assert install_state.detect()[0] is not Status.REVERTED


def test_postep_przywracania_jest_raportowany(rejestr, powloka):
    install_state.save(_record(registry=[RegEntry("HKLM", r"SOFTWARE\Test", "X", False)]))
    kroki: list[tuple[int, str]] = []

    install_state.restore(progress=lambda krok, tekst: kroki.append((krok, tekst)))

    assert [krok for krok, _ in kroki] == [1, 2, 3, 4, 5]
    assert all(tekst for _, tekst in kroki)


# --------------------------------------------------------------------------- #
# Porownywanie stanu
# --------------------------------------------------------------------------- #


def test_expected_value_matches(rejestr):
    rejestr.values[(HKLM, r"SOFTWARE\Test", "X")] = (1, registry.REG_DWORD)

    assert ExpectedValue("HKLM", r"SOFTWARE\Test", "X", True, 1, registry.REG_DWORD).matches()
    assert not ExpectedValue(
        "HKLM", r"SOFTWARE\Test", "X", True, 2, registry.REG_DWORD
    ).matches()
    assert ExpectedValue("HKLM", r"SOFTWARE\Test", "Brak", False).matches()
    assert not ExpectedValue(
        "HKLM", r"SOFTWARE\Test", "Brak", True, 1, registry.REG_DWORD
    ).matches()


def test_expected_key_matches(rejestr):
    rejestr.keys.add((HKLM, r"SOFTWARE\Test"))

    assert ExpectedKey("HKLM", r"SOFTWARE\Test", True).matches()
    assert not ExpectedKey("HKLM", r"SOFTWARE\Test", False).matches()
    assert ExpectedKey("HKLM", r"SOFTWARE\Inny", False).matches()


def test_expected_service_matches(rejestr):
    rejestr.services["diagtrack"] = 2

    assert ExpectedService("DiagTrack", 2).matches()
    assert not ExpectedService("DiagTrack", 4).matches()
    assert ExpectedService("Nieistnieje", -1).matches()


# --------------------------------------------------------------------------- #
# Migawka akcji playbooka
# --------------------------------------------------------------------------- #


class FakeAction:
    def __init__(self, tag, **fields):
        self.tag = tag
        self.fields = fields


def test_snapshot_akcji_zapisuje_stan_przed_zmiana(rejestr, powloka):
    rejestr.values[(HKLM, r"SOFTWARE\Test", "A")] = (5, registry.REG_DWORD)
    rejestr.keys.add((HKLM, r"SOFTWARE\Test\B"))
    rejestr.services["diagtrack"] = 2

    akcje = [
        FakeAction(
            "registryValue",
            operation="set",
            path=r"HKLM:\SOFTWARE\Test",
            value="A",
            data=1,
            type="REG_DWORD",
        ),
        FakeAction(
            "registryValue",
            operation="delete",
            path=r"HKLM:\SOFTWARE\Test",
            value="Nowy",
        ),
        FakeAction("registryKey", operation="delete", path=r"HKLM:\SOFTWARE\Test\B"),
        FakeAction("service", operation="disable", name="DiagTrack"),
    ]

    wartosci, klucze, drzewa, uslugi, zadania, nieodwracalne = install_state.snapshot_actions(akcje)

    assert [(e.name, e.existed, e.value) for e in wartosci] == [
        ("A", True, 5),
        ("Nowy", False, None),
    ]
    assert klucze == [KeyEntry("HKLM", r"SOFTWARE\Test\B", True)]
    # Klucz usuwany w calosci trafia tez do kopii drzewa (do odtworzenia).
    assert drzewa == [TreeEntry("HKLM", r"SOFTWARE\Test\B", True, (), False)]
    assert uslugi == [ServiceEntry("DiagTrack", 2, False, True)]
    assert zadania == []
    assert nieodwracalne == 0


def test_snapshot_liczy_zmiany_nieodwracalne(rejestr, powloka):
    akcje = [
        FakeAction("file", operation="delete", path=r"C:\Temp\x.txt"),
        FakeAction("appx", operation="remove", package="X"),
        FakeAction("service", operation="delete", name="DiagTrack"),
    ]

    _, _, _, _, _, nieodwracalne = install_state.snapshot_actions(akcje)

    assert nieodwracalne == 3


def test_expected_actions_zbiera_stan_docelowy(rejestr, powloka):
    akcje = [
        FakeAction(
            "registryValue",
            operation="set",
            path=r"HKLM:\SOFTWARE\Test",
            value="A",
            data=1,
            type="REG_DWORD",
        ),
        FakeAction(
            "registryValue",
            operation="delete",
            path=r"HKLM:\SOFTWARE\Test",
            value="B",
        ),
        FakeAction("registryKey", operation="delete", path=r"HKLM:\SOFTWARE\Test\C"),
        FakeAction("service", operation="disable", name="DiagTrack", startup="4"),
    ]

    wartosci, klucze, uslugi = install_state.expected_actions(akcje)

    assert [(e.name, e.exists, e.value) for e in wartosci] == [
        ("A", True, 1),
        ("B", False, None),
    ]
    assert klucze == [ExpectedKey("HKLM", r"SOFTWARE\Test\C", False)]
    assert uslugi == [ExpectedService("DiagTrack", 4)]


def test_nazwy_zadan_sa_wyciagane_z_polecen():
    akcje = [
        FakeAction("cmd", command=r'schtasks /create /tn "Sentinel Test" /tr x /sc onlogon'),
        FakeAction("powerShell", command="schtasks.exe /create /tn 'Inne' /tr y"),
        FakeAction("cmd", command="echo bez zadania"),
        FakeAction("cmd", command=r'schtasks /create /tn "Sentinel Test" /tr x'),
    ]

    assert install_state._task_names(akcje) == ["Sentinel Test", "Inne"]


def test_digest_playbooka_jest_stabilny():
    pierwszy = install_state.playbook_digest()
    drugi = install_state.playbook_digest()

    assert pierwszy == drugi
    assert isinstance(pierwszy, str)