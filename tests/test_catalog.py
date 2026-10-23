r"""Testy katalogu opcji - spojnosc danych i brak bledow wersji 1.x."""

from __future__ import annotations

import re

import pytest

from sentinel.core import catalog, defender
from sentinel.core.actions import RegAction


def test_katalog_jest_niepusty():
    assert len(catalog.ALL_OPTIONS) > 60


def test_identyfikatory_sa_unikalne():
    ids = [o.id for o in catalog.ALL_OPTIONS]
    duplikaty = {i for i in ids if ids.count(i) > 1}
    assert not duplikaty, f"zduplikowane identyfikatory: {duplikaty}"


def test_kazda_opcja_ma_poprawna_kategorie():
    for option in catalog.ALL_OPTIONS:
        assert option.category in catalog.CATEGORY_IDS, option.id


def test_kazda_opcja_ma_tytul_opis_i_grupe():
    for option in catalog.ALL_OPTIONS:
        assert option.title.strip(), option.id
        assert len(option.description.strip()) >= 20, f"{option.id}: opis zbyt krotki"
        assert option.group.strip(), option.id


def test_kazda_przelaczalna_opcja_ma_akcje_wylaczajaca():
    """Opcja ze sonda stanu musi dac sie wylaczyc - inaczej UI pokaze martwy przelacznik."""

    for option in catalog.toggleable_options():
        assert option.off, f"{option.id}: ma sonde, ale brak akcji wylaczajacej"


def test_ryzykowne_opcje_maja_uzasadnienie():
    for option in catalog.ALL_OPTIONS:
        if option.risky:
            assert option.risk_note.strip(), f"{option.id}: oznaczona jako ryzykowna bez opisu ryzyka"


def test_preset_pomija_opcje_ryzykowne():
    """Przycisk 'zastosuj zalecane' nigdy nie wlacza opcji ryzykownych bez zgody."""

    preset = catalog.preset_options()
    assert preset
    assert all(not o.risky for o in preset), [o.id for o in preset if o.risky]


def test_preset_z_flaga_ryzyka_jest_nadzbiorem():
    safe = {o.id for o in catalog.preset_options()}
    full = {o.id for o in catalog.preset_options(include_risky=True)}
    assert safe <= full


def test_wszystkie_kategorie_maja_zawartosc():
    """Kazda zakladka musi miec opcje albo byc strona specjalna.

    Strony specjalne buduja swoja zawartosc poza katalogiem opcji:
    ``installer`` — konfigurator playbooka (decyzje z :mod:`installer`),
    ``dashboard`` — metryki, presety i panele systemowe,
    ``diagnostics`` — raport stanu systemu i audyt reguł ASR.
    """

    strony_specjalne = {"installer", "dashboard", "diagnostics"}
    for category in catalog.CATEGORIES:
        if category.id in strony_specjalne:
            continue
        assert catalog.options_for_category(category.id), f"pusta zakladka: {category.id}"


def test_wyszukiwarka_znajduje_po_slowach_kluczowych():
    wyniki = catalog.search("adguard")
    assert any(o.id.startswith("dns_adguard") for o in wyniki)


def test_wyszukiwarka_znajduje_po_tytule():
    wyniki = catalog.search("rozszerzenia")
    assert any(o.id == "show_extensions" for o in wyniki)


def test_wyszukiwarka_jest_odporna_na_pusty_i_bzdurny_input():
    assert catalog.search("") == list(catalog.ALL_OPTIONS)
    assert catalog.search("   ") == list(catalog.ALL_OPTIONS)
    assert catalog.search("zzzzz-nie-istnieje") == []


def test_wyszukiwarka_nie_wywraca_sie_na_znakach_specjalnych():
    assert isinstance(catalog.search("94.140.*+?"), list)


def test_legacy_id_map_wskazuje_na_istniejace_opcje():
    """Stare identyfikatory z wersji 1.x musza mapowac sie na nowe opcje."""

    for legacy, current in catalog.LEGACY_ID_MAP.items():
        assert current in catalog.OPTIONS_BY_ID, f"{legacy} -> {current}: brak celu"


def test_get_option_obsluguje_stare_nazwy():
    assert catalog.get_option("use_adguard_dns") is not None
    assert catalog.get_option("nie_ma_takiej_opcji") is None


def test_filtr_po_buildzie_windows():
    starsze = catalog.available_for_build(19045)
    nowsze = catalog.available_for_build(26100)
    assert len(starsze) < len(nowsze)
    assert all(o.requires_build <= 19045 for o in starsze)
    tylko_11 = {o.id for o in nowsze} - {o.id for o in starsze}
    assert tylko_11, "filtr buildu nic nie odfiltrowal"


def test_statystyki_sa_spojne():
    stats = catalog.statistics()
    assert stats["options"] == len(catalog.ALL_OPTIONS)
    assert stats["categories"] == len(catalog.CATEGORIES)
    assert sum(stats["per_category"].values()) == len(catalog.ALL_OPTIONS)


# --------------------------------------------------------------------------- #
# Reguly ASR
# --------------------------------------------------------------------------- #

GUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def test_wszystkie_guidy_asr_sa_poprawne():
    for rule in defender.ASR_RULES:
        assert GUID_PATTERN.fullmatch(rule.guid), rule.guid


def test_guidy_asr_sa_unikalne():
    guids = [r.guid for r in defender.ASR_RULES]
    assert len(guids) == len(set(guids))


def test_asr_office_child_ma_poprawny_guid():
    """REGRESJA wersji 1.x: regula asr_2 miala bledny GUID.

    Oryginal uzywal ``D4F940AB-401B-4EFC-AADC-3A22E3F7B9AA``, a poprawny
    identyfikator konczy sie na ``ad5f3c50688a``. Zly GUID sprawial, ze
    ``Add-MpPreference`` odrzucalo regule i nigdy nie byla stosowana,
    choc interfejs pokazywal ja jako dostepna.
    """

    guids = {r.guid for r in defender.ASR_RULES}
    assert "d4f940ab-401b-4efc-aadc-3a22e3f7b9aa" not in guids
    assert "d4f940ab-401b-4efc-aadc-ad5f3c50688a" in guids


def test_asr_znane_z_orignalu_sa_obsluzone():
    """Cztery reguly z wersji 1.x musza istniec w nowym katalogu."""

    oczekiwane = {
        "be9ba2d9-53ea-4cdc-84e5-9b1eeee46550",  # exe z poczty
        "d4f940ab-401b-4efc-aadc-ad5f3c50688a",  # procesy potomne Office
        "c1db55ab-c21a-4637-bb3f-a12568109d35",  # ransomware
        "5beb7efe-fd9a-4556-801d-275e5ffc04cc",  # zaciemnione skrypty
    }
    assert oczekiwane <= {r.guid for r in defender.ASR_RULES}


def test_katalog_asr_jest_znacznie_szerszy_niz_w_oryginale():
    """Wersja 1.x miala 4 reguly ASR; tu jest pelny zestaw Microsoftu."""

    assert len(defender.ASR_RULES) >= 18


def test_kazda_regula_asr_ma_opcje_w_katalogu():
    for rule in defender.ASR_RULES:
        option = catalog.get_option(f"asr_{rule.key}")
        assert option is not None, rule.key
        assert option.on and option.off


def test_reguly_asr_ryzykowne_sa_oznaczone():
    """Reguly mogace blokowac legalne oprogramowanie musza miec flage ``risky``."""

    ryzykowne = {r.key for r in defender.ASR_RULES if r.risky}
    assert "asr_lsass" in ryzykowne
    assert "asr_prevalence" in ryzykowne
    assert "asr_psexec_wmi" in ryzykowne


# --------------------------------------------------------------------------- #
# Akcje rejestru
# --------------------------------------------------------------------------- #


def test_akcje_rejestru_maja_poprawne_korzenie():
    from sentinel.core.actions import resolve_root

    for option in catalog.ALL_OPTIONS:
        for action in list(option.on) + list(option.off):
            if isinstance(action, RegAction):
                assert action.root.upper() in ("HKLM", "HKCU", "HKU"), (option.id, action.root)
                assert resolve_root(action.root) is not None
                assert action.subkey, f"{option.id}: pusty subkey"
                assert action.name or action.delete, f"{option.id}: pusta nazwa wartosci"


def test_pary_rejestru_nie_zapisuja_i_usuwaja_tego_samego():
    """Wylaczenie nie moze kasowac wartosci, ktora wlaczenie wlasnie ustawilo
    na dokladnie te sama wartosc (martwa opcja)."""

    for option in catalog.ALL_OPTIONS:
        on_values = {
            (a.root, a.subkey, a.name): a.value
            for a in option.on
            if isinstance(a, RegAction) and not a.delete
        }
        for action in option.off:
            if not isinstance(action, RegAction) or action.delete:
                continue
            klucz = (action.root, action.subkey, action.name)
            if klucz in on_values:
                assert on_values[klucz] != action.value, (
                    f"{option.id}: akcje wlacz/wylacz zapisuja ta sama wartosc"
                )


def test_polecenia_powloki_sa_stalymi_zrodlowymi():
    """REGRESJA wersji 1.x: polecenia byly skladane f-stringami i odpalane
    przez ``shell=True``, co dawalo problemy z cytowaniem i otwieralo droge
    do wstrzykniecia polecenia.

    Test sprawdza w drzewie skladni samego katalogu, ze argument ``command``
    kazdej akcji ``ShellAction`` jest stala tekstowa - nie f-stringiem
    (``JoinedStr``) ani konkatenacja (``BinOp``). Nawiasy w GUID-ach sa przy
    tym poprawne, wiec nie szukamy tu wzorca "{...}".
    """

    import ast
    import os

    sciezka = os.path.join(os.path.dirname(catalog.__file__), "catalog.py")
    with open(sciezka, encoding="utf-8") as uchwyt:
        drzewo = ast.parse(uchwyt.read(), filename=sciezka)

    sprawdzone = 0
    for wezel in ast.walk(drzewo):
        if not isinstance(wezel, ast.Call):
            continue
        funkcja = wezel.func
        nazwa = getattr(funkcja, "id", None) or getattr(funkcja, "attr", None)
        if nazwa != "ShellAction":
            continue
        for slowo_kluczowe in wezel.keywords:
            if slowo_kluczowe.arg != "command":
                continue
            sprawdzono_typ = type(slowo_kluczowe.value).__name__
            assert isinstance(slowo_kluczowe.value, ast.Constant), (
                "ShellAction.command musi byc stala zrodlowa, a jest: "
                f"{sprawdzono_typ} (wiersz {wezel.lineno})"
            )
            assert isinstance(slowo_kluczowe.value.value, str)
            sprawdzone += 1

    assert sprawdzone > 0, "test nie znalazl zadnej akcji ShellAction"
