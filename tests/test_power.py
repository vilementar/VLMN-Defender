r"""Testy modulu zasilania.

Najwazniejszy test to regresja bledu wersji 1.x:

.. code-block:: text

    powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61
    powercfg -setactive      e9a42b02-d5df-448d-aa00-03f14749eb61

``-duplicatescheme`` tworzy **kopie** planu i nadaje jej nowy, losowy GUID,
ktory drukuje na stdout. GUID podany jako argument to GUID szablonu, ktory na
czystym systemie nie istnieje na liscie planow - drugie polecenie wiec albo
konczylo sie bledem, albo aktywowalo cos innego, a utworzona kopia zostawala
w systemie jako smiec.
"""

from __future__ import annotations

import pytest

from sentinel.core import exec as sx, power


LISTA_Z_DUPLIKATEM = """
Existing Power Schemes (* Active)
-----------------------------------
Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony)
Power Scheme GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (Wysoka wydajność) *
Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Najwyższa wydajność)
"""

DUPLICATE_OUTPUT = "Power Scheme GUID: 971a9855-20d4-4af5-b982-7610881bf1fa  (Najwyższa wydajność)"


# --------------------------------------------------------------------------- #
# Parsowanie listy planow
# --------------------------------------------------------------------------- #


def test_list_schemes_wydobywa_guid_nazwe_i_aktywnosc(monkeypatch):
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout=LISTA_Z_DUPLIKATEM))

    plany = power.list_schemes()

    assert len(plany) == 3
    assert plany[0].guid == "381b4222-f694-41f0-9685-ff5bb260df2e"
    assert plany[0].active is False
    assert plany[1].guid == "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    assert plany[1].active is True
    assert "Wysoka" in plany[1].name


def test_list_schemes_jest_odporna_na_zlokalizowane_nazwy(monkeypatch):
    """Nazwy planow sa tlumaczone - logika musi dzialac na GUID-ach."""

    english = """
Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced) *
Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Ultimate Performance)
"""
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout=english))
    plany = power.list_schemes()
    assert [p.guid for p in plany] == [
        "381b4222-f694-41f0-9685-ff5bb260df2e",
        "e9a42b02-d5df-448d-aa00-03f14749eb61",
    ]
    assert plany[0].active is True


def test_active_scheme(monkeypatch):
    monkeypatch.setattr(
        sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout="Power Scheme GUID: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (Wysoka wydajność)")
    )
    aktywny = power.active_scheme()
    assert aktywny is not None
    assert aktywny.guid == "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"


def test_active_scheme_zwraca_none_gdy_brak_wyjścia(monkeypatch):
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(False, "powercfg", stdout=""))
    assert power.active_scheme() is None


# --------------------------------------------------------------------------- #
# REGRESJA: aktywacja kopii, nie szablonu
# --------------------------------------------------------------------------- #


def test_create_ultimate_zwraca_guid_nowej_kopii(monkeypatch):
    """REGRESJA wersji 1.x: GUID kopii trzeba odczytac z wyjscia polecenia."""

    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout=DUPLICATE_OUTPUT))

    wynik, guid = power.create_ultimate()

    assert wynik.ok is True
    assert guid == "971a9855-20d4-4af5-b982-7610881bf1fa"
    assert guid != power.ULTIMATE_TEMPLATE


def test_create_ultimate_bez_guida_zgłasza_brak_dostepnosci(monkeypatch):
    monkeypatch.setattr(
        sx,
        "run",
        lambda argv, **kw: sx.Result(False, "powercfg", returncode=1, stderr="Invalid Parameters"),
    )
    wynik, guid = power.create_ultimate()
    assert guid == ""
    assert wynik.ok is False
    assert "nie udostępnia" in wynik.error


def test_enable_ultimate_aktywuje_kopie_a_nie_szablon(monkeypatch):
    """Gdy szablon nie istnieje na liscie, aktywowany musi zostac GUID kopii."""

    wywolania: list[list[str]] = []
    stan = {"listy": 0}

    def fake_run(argv, **kwargs):
        wywolania.append(list(argv))
        joined = " ".join(argv)
        if "/list" in joined:
            # pierwszy odczyt: brak szablonu; po duplikacji: szablon + kopia
            stan["listy"] += 1
            if stan["listy"] == 1:
                return sx.Result(True, "powercfg", stdout="Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony) *\n")
            return sx.Result(True, "powercfg", stdout=LISTA_Z_DUPLIKATEM)
        if "/getactivescheme" in joined:
            return sx.Result(True, "powercfg", stdout="Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony)")
        if "-duplicatescheme" in joined:
            return sx.Result(True, "powercfg", stdout=DUPLICATE_OUTPUT)
        return sx.Result(True, "powercfg", stdout="OK")

    monkeypatch.setattr(sx, "run", fake_run)

    wynik = power.enable_ultimate_performance()

    assert wynik.ok is True
    aktywacje = [a for a in wywolania if "/setactive" in " ".join(a)]
    assert aktywacje, "oczekiwano wywolania powercfg /setactive"
    aktywowany_guid = aktywacje[-1][-1]
    assert aktywowany_guid == "971a9855-20d4-4af5-b982-7610881bf1fa"
    assert aktywowany_guid != power.ULTIMATE_TEMPLATE, (
        "aktywowano GUID szablonu zamiast GUID kopii - blad wersji 1.x"
    )


def test_enable_ultimate_nic_nie_robi_gdy_juz_aktywny(monkeypatch):
    wywolania: list[list[str]] = []

    def fake_run(argv, **kwargs):
        wywolania.append(list(argv))
        joined = " ".join(argv)
        if "/getactivescheme" in joined:
            return sx.Result(True, "powercfg", stdout="Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Najwyższa wydajność)")
        if "/list" in joined:
            return sx.Result(True, "powercfg", stdout=LISTA_Z_DUPLIKATEM)
        return sx.Result(True, "powercfg", stdout="OK")

    monkeypatch.setattr(sx, "run", fake_run)

    wynik = power.enable_ultimate_performance()

    assert wynik.ok is True
    assert "już aktywny" in wynik.stdout
    assert not any("-duplicatescheme" in " ".join(a) for a in wywolania)


def test_enable_ultimate_uzywa_istniejacego_szablonu(monkeypatch):
    """Jesli plan juz istnieje na liscie, nie tworzymy duplikatu."""

    wywolania: list[list[str]] = []

    def fake_run(argv, **kwargs):
        wywolania.append(list(argv))
        joined = " ".join(argv)
        if "/getactivescheme" in joined:
            return sx.Result(True, "powercfg", stdout="Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony)")
        if "/list" in joined:
            return sx.Result(True, "powercfg", stdout=LISTA_Z_DUPLIKATEM)
        return sx.Result(True, "powercfg", stdout="OK")

    monkeypatch.setattr(sx, "run", fake_run)

    wynik = power.enable_ultimate_performance()

    assert wynik.ok is True
    assert not any("-duplicatescheme" in " ".join(a) for a in wywolania)
    aktywacje = [a for a in wywolania if "/setactive" in " ".join(a)]
    assert aktywacje[-1][-1] == power.ULTIMATE_TEMPLATE


def test_disable_ultimate_wraca_do_zrownowazonego(monkeypatch):
    wywolania: list[list[str]] = []
    monkeypatch.setattr(
        sx,
        "run",
        lambda argv, **kw: (
            wywolania.append(list(argv)),
            sx.Result(True, "powercfg", stdout="Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony) *\n" if "/list" in " ".join(argv) else "OK"),
        )[1],
    )

    wynik = power.disable_ultimate_performance()

    assert wynik.ok is True
    aktywacje = [a for a in wywolania if "/setactive" in " ".join(a)]
    assert aktywacje and aktywacje[0][-1] == power.BALANCED


def test_disable_ultimate_usuwa_zbedne_kopie(monkeypatch):
    """Kopie planu utworzone przez wersje 1.x zostawaly w systemie na zawsze."""

    lista = (
        "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Zrównoważony)\n"
        "Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Najwyższa wydajność)\n"
        "Power Scheme GUID: 971a9855-20d4-4af5-b982-7610881bf1fa  (Najwyższa wydajność)\n"
    )
    wywolania: list[list[str]] = []

    def fake_run(argv, **kwargs):
        wywolania.append(list(argv))
        joined = " ".join(argv)
        if "/list" in joined:
            return sx.Result(True, "powercfg", stdout=lista)
        return sx.Result(True, "powercfg", stdout="OK")

    monkeypatch.setattr(sx, "run", fake_run)

    wynik = power.disable_ultimate_performance()

    assert wynik.ok is True
    usuniecia = [a for a in wywolania if "/delete" in " ".join(a)]
    assert usuniecia, "kopia planu powinna zostac usunieta"
    assert usuniecia[0][-1] == "971a9855-20d4-4af5-b982-7610881bf1fa"
    # szablon i plan zrównoważony musza zostac nienaruszone
    usuniete_guidy = {a[-1] for a in usuniecia}
    assert power.ULTIMATE_TEMPLATE not in usuniete_guidy
    assert power.BALANCED not in usuniete_guidy


def test_activate_odrzuca_nieprawidlowy_guid():
    wynik = power.activate("nie-guid")
    assert wynik.ok is False
    assert "nieprawidłowy GUID" in wynik.error


def test_activate_nie_wywola_polecenia_dla_pustego_guid(monkeypatch):
    wywolania = []
    monkeypatch.setattr(sx, "run", lambda argv, **kw: (wywolania.append(argv), sx.Result(True, "x"))[1])
    power.activate("")
    assert wywolania == []


# --------------------------------------------------------------------------- #
# Limity procesora
# --------------------------------------------------------------------------- #


def test_processor_limits_parsuje_hex(monkeypatch):
    wyjscie = """
Power Setting GUID: 893dee8e-2bef-41e0-89c6-b55d0929964c  (Minimalny stan procesora)
  GUID Alias: PROCTHROTTLEMIN
  Current AC Power Setting Index: 0x00000005
  Current DC Power Setting Index: 0x00000005
Power Setting GUID: bc5038f7-23e0-4960-96da-33abaf5935ec  (Maksymalny stan procesora)
  GUID Alias: PROCTHROTTLEMAX
  Current AC Power Setting Index: 0x00000063
  Current DC Power Setting Index: 0x00000063
"""
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout=wyjscie))
    minimum, maksimum = power.processor_limits()
    assert minimum == 5
    assert maksimum == 99


def test_processor_limits_na_angielskim_windows(monkeypatch):
    """Etykiety sa zlokalizowane - dopasowanie po aliasie GUID dziala w obu jezykach."""

    wyjscie = """
  GUID Alias: PROCTHROTTLEMIN
  Current AC Power Setting Index: 0x00000000
  GUID Alias: PROCTHROTTLEMAX
  Current AC Power Setting Index: 0x00000064
"""
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "powercfg", stdout=wyjscie))
    minimum, maksimum = power.processor_limits()
    assert minimum == 0
    assert maksimum == 100


def test_set_processor_maximum_klampi_wartosc():
    """Nie wolno zapisac >100% ani ujemnego limitu."""

    wywolania: list[list[str]] = []
    oryginal = sx.run
    sx.run = lambda argv, **kw: (wywolania.append(list(argv)), sx.Result(True, "powercfg"))[1]
    try:
        power.set_processor_maximum(500)
        power.set_processor_maximum(-20)
    finally:
        sx.run = oryginal
    assert wywolania[0][-1] == "100"
    assert wywolania[1][-1] == "1"


def test_fast_startup_zapisuje_hiberboot(monkeypatch):
    from sentinel.core import registry

    zapisane: list[tuple] = []
    monkeypatch.setattr(
        registry,
        "write",
        lambda hkey, subkey, name, value, vtype=registry.REG_DWORD: (
            zapisane.append((subkey, name, value)),
            True,
        )[1],
    )

    wynik = power.disable_fast_startup()

    assert wynik.ok is True
    assert zapisane == [("SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Power", "HiberbootEnabled", 0)]