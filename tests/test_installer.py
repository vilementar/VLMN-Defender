r"""Testy konfiguratora instalatora (playbook).

Testy dzielą się na dwie grupy:

* **jednostkowe** — model opcji, generowanie ``playbook.conf`` i ``custom.yml``,
  walidacja wyboru. Nie dotykają dysku ani materiałów źródłowych.
* **eksportu** — pełny przepływ na prawdziwym katalogu źródłowym. Są pomijane,
  gdy katalog z materiałami wejściowymi nie istnieje (nie jest częścią repo).
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
import xml.etree.ElementTree as ET

import pytest

from sentinel.core import installer

KORZEN = pathlib.Path(__file__).resolve().parent.parent

# Materiały źródłowe playbooka nie wchodzą do repozytorium — testy eksportu
# są pomijane, gdy katalog nie istnieje.
ZRODLO = next(
    (
        sciezka
        for sciezka in (
            KORZEN / "_xos_extract" / "XOS_full",
            KORZEN / "playbook-source",
            KORZEN / "installer-source",
        )
        if (sciezka / "Configuration" / "custom.yml").is_file()
    ),
    None,
)

wymaga_zrodla = pytest.mark.skipif(
    ZRODLO is None, reason="brak katalogu źródłowego playbooka"
)


def _czytaj(sciezka: pathlib.Path) -> str:
    raw = sciezka.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    return raw.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# Model opcji
# --------------------------------------------------------------------------- #


def test_strony_maja_unikalne_identyfikatory():
    ids = [p.id for p in installer.PAGES]
    assert len(ids) == len(set(ids))


def test_strony_radiowe_maja_dokladnie_jedna_domyslna():
    for page in installer.PAGES:
        if page.kind != "radio":
            continue
        domyslne = [c for c in page.choices if c.default]
        assert len(domyslne) == 1, f"{page.id}: {len(domyslne)} opcji domyślnych"


def test_nazwy_opcji_sa_unikalne_globalnie():
    """Nazwa opcji jest kluczem filtrowania w YAML — kolizja zmieniłaby sens akcji."""

    names = [c.name for c in installer.all_choices()]
    duplikaty = {n for n in names if names.count(n) > 1}
    assert not duplikaty, duplikaty


def test_nazwy_opcji_maja_format_zgodny_z_yaml():
    wzorzec = re.compile(r"^[a-z][a-z0-9-]*$")
    for choice in installer.all_choices():
        assert wzorzec.fullmatch(choice.name), choice.name


def test_opcje_ryzykowne_maja_opis_ryzyka():
    for choice in installer.all_choices():
        if choice.risky:
            assert choice.risk_pl.strip(), choice.name
            assert choice.risk_en.strip(), choice.name


def test_kazda_opcja_ma_opis_w_obu_jezykach():
    for choice in installer.all_choices():
        assert choice.title_pl.strip() and choice.title_en.strip(), choice.name
        assert choice.description_pl.strip(), choice.name
        assert choice.description_en.strip(), choice.name


def test_domyslny_wybor_jest_poprawny():
    assert installer.validate_selection(installer.default_selection()) == []


def test_pusty_wybor_checkboxow_jest_dozwolony():
    """``IsRequired`` oznacza obowiązek pokazania strony, nie zaznaczenia opcji.

    Użytkownik ma prawo nie chcieć usuwać żadnej aplikacji.
    """

    selection = installer.default_selection()
    for page in installer.PAGES:
        if page.kind == "checkbox":
            selection[page.id] = []
    assert installer.validate_selection(selection) == []


def test_brak_wyboru_na_stronie_radiowej_jest_bledem():
    selection = installer.default_selection()
    selection["defender"] = ""
    problems = installer.validate_selection(selection)
    assert problems and "defender" in problems[0]


def test_nieznana_opcja_jest_bledem():
    selection = installer.default_selection()
    selection["uac"] = "nie-ma-takiej-opcji"
    assert installer.validate_selection(selection)


def test_podsumowanie_liczy_akcje_i_ryzyka():
    selection = installer.default_selection()
    summary = installer.selection_summary(selection)
    assert summary["options"] == len(summary["names"])
    assert summary["actions"] == sum(
        installer.CHOICE_BY_NAME[n].action_count for n in summary["names"]
    )
    assert set(summary["risky"]) <= set(summary["names"])
    assert set(summary["restart"]) <= set(summary["names"])


# --------------------------------------------------------------------------- #
# playbook.conf
# --------------------------------------------------------------------------- #


def test_playbook_conf_jest_poprawnym_xml():
    conf = installer.build_playbook_conf(installer.default_selection(), "pl")
    root = ET.fromstring(conf)
    assert root.tag == "Playbook"


def test_playbook_conf_nie_zawiera_starej_marki():
    conf = installer.build_playbook_conf(installer.default_selection(), "pl")
    assert not re.search(r"XOS|imribiy|XTYEjZNPgX|dsc\.gg", conf), conf[:400]


def test_playbook_conf_zawierz_marke_i_wersje():
    conf = installer.build_playbook_conf(installer.default_selection(), "pl")
    root = ET.fromstring(conf)
    assert root.findtext("Name") == installer.BRAND_SHORT
    assert root.findtext("Version") == installer.BRAND_VERSION
    assert installer.BRAND in root.findtext("Title")


def test_playbook_conf_wymagania_sa_zachowane():
    """``DefenderToggled`` jest wymaganiem funkcjonalnym, nie marką.

    Deklaruje kreatorowi, że playbook sam zarządza stanem Defendera — bez tego
    kreator potrafi odmówić uruchomienia albo wymusić ręczne przełączenie.
    """

    conf = installer.build_playbook_conf(installer.default_selection(), "pl")
    root = ET.fromstring(conf)
    wymagania = [r.text for r in root.find("Requirements")]
    assert "DefenderToggled" in wymagania
    assert "NoAntivirus" in wymagania


def test_playbook_conf_odzwierciedla_wybor_uzytkownika():
    selection = installer.default_selection()
    selection["defender"] = "enable-defender"
    selection["uac"] = "disable-uac"
    selection["cleanup"] = ["remove-wsl"]

    root = ET.fromstring(installer.build_playbook_conf(selection, "pl"))
    strony = list(root.find("FeaturePages"))

    assert strony[0].get("DefaultOption") == "enable-defender"
    assert strony[1].get("DefaultOption") == "disable-uac"
    indeks = next(i for i, page in enumerate(installer.PAGES) if page.id == "cleanup")
    zaznaczone = [
        o.findtext("Name")
        for o in strony[indeks].find("Options")
        if o.get("IsChecked") == "true"
    ]
    assert zaznaczone == ["remove-wsl"]


def test_playbook_conf_wszystkie_strony_konfiguratora_sie_pokazuja():
    root = ET.fromstring(installer.build_playbook_conf(installer.default_selection(), "pl"))
    strony = list(root.find("FeaturePages"))
    assert len(strony) == len(installer.PAGES)
    for page, xml_page in zip(installer.PAGES, strony):
        oczekiwany = "RadioPage" if page.kind == "radio" else "CheckboxPage"
        assert xml_page.tag == oczekiwany, page.id
        nazwy = [o.findtext("Name") for o in xml_page.find("Options")]
        assert nazwy == [c.name for c in page.choices]


def test_playbook_conf_uzywa_tylko_elementow_ze_schematu():
    """Element spoza schematu AME mógłby uniemożliwić wczytanie playbooka."""

    dozwolone_strony = {"RadioPage", "CheckboxPage"}
    dozwolone_opcje = {"RadioOption", "CheckboxOption"}
    dozwolone_pola = {"Text", "Name", "Description"}

    root = ET.fromstring(installer.build_playbook_conf(installer.default_selection(), "pl"))
    for xml_page in root.find("FeaturePages"):
        assert xml_page.tag in dozwolone_strony
        for opcja in xml_page.find("Options"):
            assert opcja.tag in dozwolone_opcje
            for pole in opcja:
                assert pole.tag in dozwolone_pola, pole.tag


def test_playbook_conf_po_angielsku():
    root = ET.fromstring(installer.build_playbook_conf(installer.default_selection(), "en"))
    teksty = [o.findtext("Text") for p in root.find("FeaturePages") for o in p.find("Options")]
    assert all(t and not re.search(r"[ąćęłńóśźż]", t) for t in teksty), teksty


def test_playbook_conf_odrzuca_niepoprawny_wybor():
    selection = installer.default_selection()
    selection["edge"] = "nie-ma-takiej"
    with pytest.raises(ValueError):
        installer.build_playbook_conf(selection, "pl")


def test_xml_escape_chroni_przed_znakami_specjalnymi():
    selection = installer.default_selection()
    conf = installer.build_playbook_conf(selection, "pl")
    # apostrofy i cudzysłowy w opisach muszą być albo uniknięte, albo zescapowane
    ET.fromstring(conf)


# --------------------------------------------------------------------------- #
# Parsowanie custom.yml
# --------------------------------------------------------------------------- #

PROBKA_YML = """---
actions:
  - !writeStatus: {status: 'Initializing'}
  - !registryValue: {path: 'HKCU\\Software\\XOSToolkit', value: 'A', type: REG_DWORD, data: 'XOS'}
  - !run: {exe: 'a.bat', option: 'remove-edge'}
  - !powerShell:
      wait: true
      option: 'disable-defender'
      command: >-
        Write-Host 'wiele linii';
        Write-Host 'druga linia'
  - !service: {name: 'Spooler', operation: change, startup: 4, option: 'disable-printing'}
  - !cmd: {command: 'echo zawsze'}
"""


def test_parsowanie_akcji_liczy_bloki():
    blocks = installer.parse_actions(PROBKA_YML)
    assert len(blocks) == 6
    assert [b.tag for b in blocks] == [
        "writeStatus",
        "registryValue",
        "run",
        "powerShell",
        "service",
        "cmd",
    ]


def test_parsowanie_wychwytuje_filtry_opcji():
    blocks = installer.parse_actions(PROBKA_YML)
    assert blocks[2].options == ("remove-edge",)
    assert blocks[3].options == ("disable-defender",)
    assert blocks[4].options == ("disable-printing",)


def test_parsowanie_oznacza_akcje_zawsze_wykonywane():
    blocks = installer.parse_actions(PROBKA_YML)
    assert [b.always for b in blocks] == [True, True, False, False, False, True]


def test_parsowanie_zachowuje_skrypty_wielolinijkowe():
    """Skrypt z ``command: >-`` rozciąga się na kilka wierszy i nie może zostać
    pocięty — to najczęstsze źródło uszkodzeń przy naiwnym podziale."""

    blocks = installer.parse_actions(PROBKA_YML)
    skrypt = blocks[3].text
    assert "wiele linii" in skrypt
    assert "druga linia" in skrypt
    assert skrypt.count("\n") >= 2


def test_parsowanie_wychwytuje_etap():
    blocks = installer.parse_actions(PROBKA_YML)
    assert blocks[0].status == "Initializing"
    assert blocks[1].status == ""


def test_komentarz_licencyjny_nie_nalezy_do_ostatniej_akcji():
    tekst = PROBKA_YML + "\n# MinSudo.exe (NanaRun) by M2Team - Licensed under MIT License\n"
    blocks = installer.parse_actions(tekst)
    assert "MinSudo" not in blocks[-1].text


def test_applies_to_dla_akcji_bez_filtra():
    blocks = installer.parse_actions(PROBKA_YML)
    assert blocks[0].applies_to(set()) is True
    assert blocks[2].applies_to(set()) is False
    assert blocks[2].applies_to({"remove-edge"}) is True


# --------------------------------------------------------------------------- #
# Generowanie custom.yml
# --------------------------------------------------------------------------- #


def _selection(**zmiany):
    selection = {
        "defender": "enable-defender",
        "uac": "enable-uac",
        "edge": "keep-edge",
        "printing": "keep-printing",
        "wallpaper": "keep-wallpaper",
        "cleanup": [],
        "apps": [],
    }
    selection.update(zmiany)
    return selection


def test_generowanie_zachowuje_akcje_bez_filtra():
    yml, stats = installer.build_custom_yml(PROBKA_YML, _selection())
    assert "!writeStatus" in yml
    assert "!registryValue" in yml
    assert "echo zawsze" in yml
    assert stats["actions_kept"] == 3


def test_generowanie_odrzuca_niewybrane_opcje():
    yml, stats = installer.build_custom_yml(PROBKA_YML, _selection())
    assert "remove-edge" not in yml
    assert "Spooler" not in yml
    assert stats["actions_dropped"] == 3


def test_generowanie_zachowuje_wybrane_opcje():
    yml, _ = installer.build_custom_yml(
        PROBKA_YML, _selection(edge="remove-edge", apps=["remove-ai"])
    )
    assert "'remove-edge'" in yml
    assert "a.bat" in yml


def test_generowanie_odrzuca_opcje_przeciwne():
    """Wybranie ``keep-edge`` nie może wciągnąć akcji ``remove-edge``."""

    yml, _ = installer.build_custom_yml(PROBKA_YML, _selection())
    assert "a.bat" not in yml


def test_generowanie_przepisuje_marke():
    yml, _ = installer.build_custom_yml(PROBKA_YML, _selection())
    assert "XOS" not in yml
    assert installer.BRAND_SHORT in yml


def test_generowanie_zachowuje_atrybucje_licencyjne():
    """Usunięcie atrybucji MIT złamałoby licencję biblioteki trzeciej."""

    tekst = PROBKA_YML + "\n# MinSudo.exe (NanaRun) by M2Team - Licensed under MIT License\n"
    yml, _ = installer.build_custom_yml(tekst, _selection())
    assert "M2Team" in yml
    assert "NanaRun" in yml
    assert "MIT License" in yml


def test_generowanie_zachowuje_strukture_yaml():
    yml, _ = installer.build_custom_yml(PROBKA_YML, _selection())
    linie = yml.splitlines()
    assert linie[0].startswith("#"), "plik powinien zaczynać się komentarzem nagłówka"
    assert "actions:" in yml
    akcje = [l for l in linie if re.match(r"^  - !\w+:", l)]
    assert len(akcje) == 3


def test_generowanie_odrzuca_niepoprawny_wybor():
    selection = _selection()
    selection["defender"] = "nie-ma-takiej"
    with pytest.raises(ValueError):
        installer.build_custom_yml(PROBKA_YML, selection)


def test_generowanie_bez_brandingu_dla_testow_porownawczych():
    yml, _ = installer.build_custom_yml(PROBKA_YML, _selection(), apply_branding=False)
    assert "XOS" in yml


# --------------------------------------------------------------------------- #
# Mapowanie marki
# --------------------------------------------------------------------------- #


def test_rebrand_nie_zostawia_pustych_wartosci_w_logice():
    """REGRESJA: usunięcie nazwy marki zostawiło ``findstr /i ""``.

    Pusty wzorzec ``findstr`` dopasowuje każdy wiersz, więc kontrola poprawności
    zapisu nazwy planu zasilania zawsze zwracała sukces — nawet gdy zapis się
    nie udał. Nazwy używane w logice muszą być zastępowane, nie czyszczone.
    """

    wejscie = (
        'reg.exe add "%KEY%" /v FriendlyName /t REG_SZ /d "imribiy Power Plan" /f\n'
        'reg query "%KEY%" /v FriendlyName 2>nul | findstr /i "imribiy" >nul 2>&1\n'
        'reg.exe add "%KEY%" /v Description /t REG_SZ /d "dsc.gg/xos" /f\n'
    )
    wynik, _ = installer.apply_brand_replacements(wejscie)

    assert 'findstr /i ""' not in wynik
    assert f'findstr /i "{installer.BRAND_SHORT}"' in wynik
    assert f'/d "{installer.BRAND_SHORT} Power Plan"' in wynik
    assert "/d \"\"" not in wynik
    assert "imribiy" not in wynik
    assert "dsc.gg" not in wynik


def test_rebrand_zachowuje_spojnosc_nazwy_producenta():
    """``custom.yml`` zapisuje ``OEMInformation.Manufacturer``, a skrypt
    ``RemoveEdge.ps1`` tę wartość **porównuje**, żeby zachować WebView2.
    Rozjazd tych dwóch miejsc psuje logikę instalatora."""

    zapis = "- !registryValue: {value: 'Manufacturer', type: REG_SZ, data: 'XOS'}"
    sprawdzenie = "if ($manufacturer -eq 'XOS') { $preserve = 1 }"

    nowy_zapis, _ = installer.apply_brand_replacements(zapis)
    nowe_sprawdzenie, _ = installer.apply_brand_replacements(sprawdzenie)

    nazwa_zapis = re.search(r"data: '([^']+)'", nowy_zapis).group(1)
    nazwa_sprawdzenie = re.search(r"-eq '([^']+)'", nowe_sprawdzenie).group(1)
    assert nazwa_zapis == nazwa_sprawdzenie == installer.BRAND_SHORT


def test_rebrand_zachowuje_spojnosc_przestrzeni_nazw_csharp():
    """Wszystkie trzy wystąpienia typu C# muszą być zmienione razem."""

    wejscie = (
        "if (-not ([System.Management.Automation.PSTypeName]'XOS.WallpaperHelper').Type) {\n"
        "namespace XOS {\n"
        "    public static class WallpaperHelper { }\n"
        "}\n"
        "[XOS.WallpaperHelper]::Apply($p)\n"
    )
    wynik, _ = installer.apply_brand_replacements(wejscie)
    assert "XOS" not in wynik
    assert wynik.count(f"{installer.BRAND_SHORT}.WallpaperHelper") == 2
    assert f"namespace {installer.BRAND_SHORT} " in wynik


def test_rebrand_nie_dotyka_atrybucji_licencyjnych():
    wejscie = (
        "# MinSudo.exe (NanaRun) by M2Team - Licensed under MIT License (https://github.com/M2Team/NanaRun)\n"
        "# Contains code from LeanAndMean. Copyright (c) 2021 AveAo. Licensed under MIT License\n"
    )
    wynik, _ = installer.apply_brand_replacements(wejscie)
    assert "M2Team" in wynik and "NanaRun" in wynik
    assert "AveAo" in wynik and "LeanAndMean" in wynik
    assert "MIT License" in wynik


def test_rebrand_zmienia_nazwy_plikow_i_zmiennych():
    wejscie = (
        "exe: 'XOS-DD.ps1'\n"
        "taskkill /f /im XOS-CpuService.exe\n"
        "set \"XOSLOG=%ProgramData%\\Logs\\XOS-Scripts.log\"\n"
        "schtasks /create /tn XOS-DefenderDisable\n"
        "$backup = 'HKLM:\\SOFTWARE\\XOSToolkit\\Backup'\n"
        "$mount = 'HKU\\XOS_DefaultUser'\n"
        "label %SystemDrive% XOS\n"
    )
    wynik, _ = installer.apply_brand_replacements(wejscie)
    assert "XOS" not in wynik and "xos" not in wynik.lower()
    assert installer.SCRIPT_DEFENDER_DISABLE in wynik
    assert installer.VAR_LOG in wynik
    assert installer.TASK_DEFENDER_DISABLE in wynik
    assert installer.REG_VENDOR in wynik
    assert installer.MOUNT_DEFAULT_USER in wynik


def test_rebrand_czysci_linki_spolecznosci():
    wejscie = "data: 'https://discord.gg/XTYEjZNPgX'"
    wynik, _ = installer.apply_brand_replacements(wejscie)
    assert "discord.gg" not in wynik
    assert "XTYEjZNPgX" not in wynik


def test_rebrand_jest_idempotentny():
    wejscie = "XOS-DD.ps1 i XOSToolkit oraz data: 'XOS'"
    raz, _ = installer.apply_brand_replacements(wejscie)
    dwa, zmiany = installer.apply_brand_replacements(raz)
    assert raz == dwa
    assert zmiany == []


def test_find_brand_remnants_ignoruje_atrybucje():
    tekst = (
        "# MinSudo.exe (NanaRun) by M2Team - MIT License\n"
        "# Copyright (c) 2021 AveAo, LeanAndMean\n"
    )
    assert installer.find_brand_remnants(tekst) == []


def test_find_brand_remnants_wykrywa_marke():
    trafione = installer.find_brand_remnants("set XOSLOG=1")
    assert trafione and "XOSLOG" in trafione[0]


def test_filename_renames_pokrywaja_pliki_zrodlowe():
    assert "XOS" in installer.FILENAME_RENAMES


# --------------------------------------------------------------------------- #
# Eksport katalogu (wymaga materiałów źródłowych)
# --------------------------------------------------------------------------- #


@wymaga_zrodla
def test_eksport_tworzy_strukture(tmp_path):
    report = installer.export_playbook(
        ZRODLO, tmp_path / "out", installer.default_selection(), language="pl"
    )
    assert report.ok, report.errors
    assert (tmp_path / "out" / "playbook.conf").is_file()
    assert (tmp_path / "out" / "Configuration" / "custom.yml").is_file()
    assert (tmp_path / "out" / "Executables").is_dir()


@wymaga_zrodla
def test_eksport_nie_zostawia_sladow_marki(tmp_path):
    report = installer.export_playbook(
        ZRODLO, tmp_path / "out", installer.default_selection(), language="pl"
    )
    assert report.remnants == [], report.remnants[:10]


@wymaga_zrodla
def test_eksport_zachowuje_atrybucje_licencyjne(tmp_path):
    installer.export_playbook(ZRODLO, tmp_path / "out", installer.default_selection())
    yml = _czytaj(tmp_path / "out" / "Configuration" / "custom.yml")
    assert "M2Team" in yml and "NanaRun" in yml


@wymaga_zrodla
def test_eksport_zmienia_nazwy_plikow_binarnych(tmp_path):
    installer.export_playbook(ZRODLO, tmp_path / "out", installer.default_selection())
    executables = tmp_path / "out" / "Executables"
    assert not any(p.name.startswith("XOS") for p in executables.rglob("*"))


@wymaga_zrodla
def test_eksport_nie_instaluje_tapety(tmp_path):
    """Tapeta systemowa ma pozostać nietknięta.

    Opcja zmiany tapety została usunięta, więc eksport nie może kopiować
    obrazu do ``%windir%`` — ani przez katalog ``Executables\\Windows``, ani
    przez akcję ``xcopy``. Wcześniejsza wersja kopiowała tapetę niezależnie
    od wyboru użytkownika.
    """

    installer.export_playbook(ZRODLO, tmp_path / "out", installer.default_selection())

    oryginaly = list((pathlib.Path(ZRODLO) / "Executables").rglob("img0.jpg"))
    kopie = list((tmp_path / "out" / "Executables").rglob("img0.jpg"))
    assert oryginaly, "materiał źródłowy powinien zawierać tapetę"
    assert not kopie, "tapeta nie może trafić do eksportu"
    assert not any(p.name == "SetWallpaper.ps1" for p in (tmp_path / "out").rglob("*"))


@wymaga_zrodla
def test_eksport_spójny_miedzy_conf_a_yml(tmp_path):
    """Opcje wybrane w ``playbook.conf`` muszą pokrywać się z użytymi w YAML."""

    selection = installer.default_selection()
    selection["cleanup"] = ["remove-wsl", "cleanup-taskbar"]
    installer.export_playbook(ZRODLO, tmp_path / "out", selection, language="pl")

    conf = _czytaj(tmp_path / "out" / "playbook.conf")
    yml = _czytaj(tmp_path / "out" / "Configuration" / "custom.yml")

    root = ET.fromstring(conf)
    wybrane = set()
    for page in root.find("FeaturePages"):
        if page.get("DefaultOption"):
            wybrane.add(page.get("DefaultOption"))
        for option in page.find("Options"):
            if option.get("IsChecked") == "true":
                wybrane.add(option.findtext("Name"))

    uzyte = set(re.findall(r"option:\s*'([a-z0-9-]+)'", yml))
    assert uzyte <= wybrane, f"YAML używa opcji spoza conf: {uzyte - wybrane}"


@wymaga_zrodla
def test_eksport_nie_zawiera_sciezek_tapety(tmp_path):
    """W YAML nie może zostać akcja kopiująca tapetę do ``%windir%``."""

    installer.export_playbook(ZRODLO, tmp_path / "out", installer.default_selection())
    yml = _czytaj(tmp_path / "out" / "Configuration" / "custom.yml")
    assert "Wallpaper\\" not in yml
    assert "img0.jpg" not in yml
    assert "SetWallpaper" not in yml


@wymaga_zrodla
def test_eksport_filtruje_akcje_wg_wyboru(tmp_path):
    selection = installer.default_selection()
    _, pelne = installer.build_custom_yml(_czytaj(pathlib.Path(ZRODLO) / "Configuration" / "custom.yml"), selection)

    oszczedny = dict(selection)
    oszczedny["edge"] = "keep-edge"
    oszczedny["apps"] = []
    oszczedny["cleanup"] = []
    _, mniej = installer.build_custom_yml(
        _czytaj(pathlib.Path(ZRODLO) / "Configuration" / "custom.yml"), oszczedny
    )
    assert mniej["actions_kept"] < pelne["actions_kept"]
    assert mniej["actions_total"] == pelne["actions_total"]


def test_eksport_z_blednym_katalogiem_zrodlowym(tmp_path):
    report = installer.export_playbook(
        tmp_path / "nie-istnieje", tmp_path / "out", installer.default_selection()
    )
    assert not report.ok
    assert report.errors


def test_eksport_z_blednym_wyborem(tmp_path):
    selection = installer.default_selection()
    selection["uac"] = "nie-ma-takiej"
    report = installer.export_playbook(ZRODLO or tmp_path, tmp_path / "out", selection)
    assert not report.ok
    assert report.errors


# --------------------------------------------------------------------------- #
# Wykrywanie katalogu źródłowego
# --------------------------------------------------------------------------- #


def test_is_playbook_source(tmp_path):
    from sentinel.ui.installer_page import is_playbook_source

    assert is_playbook_source(str(tmp_path)) is False
    (tmp_path / "Configuration").mkdir()
    (tmp_path / "Configuration" / "custom.yml").write_text("actions:\n", encoding="utf-8")
    assert is_playbook_source(str(tmp_path)) is False
    (tmp_path / "Executables").mkdir()
    assert is_playbook_source(str(tmp_path)) is True


def test_find_playbook_sources(tmp_path):
    from sentinel.ui.installer_page import find_playbook_sources

    cel = tmp_path / "zasoby" / "playbook"
    (cel / "Configuration").mkdir(parents=True)
    (cel / "Configuration" / "custom.yml").write_text("actions:\n", encoding="utf-8")
    (cel / "Executables").mkdir()

    znalezione = find_playbook_sources(str(tmp_path))
    assert [str(cel)] == znalezione


def test_find_playbook_sources_pomija_build_i_dist(tmp_path):
    from sentinel.ui.installer_page import find_playbook_sources

    for nazwa in ("dist", "build", ".git", "__pycache__"):
        katalog = tmp_path / nazwa / "playbook"
        (katalog / "Configuration").mkdir(parents=True)
        (katalog / "Configuration" / "custom.yml").write_text("actions:\n", encoding="utf-8")
        (katalog / "Executables").mkdir()

    assert find_playbook_sources(str(tmp_path)) == []


def test_find_playbook_sources_nie_wymaga_konkretnej_nazwy(tmp_path):
    """Katalog źródłowy jest rozpoznawany po strukturze, nie po nazwie."""

    from sentinel.ui.installer_page import find_playbook_sources

    cel = tmp_path / "dowolna-nazwa-123"
    (cel / "Configuration").mkdir(parents=True)
    (cel / "Configuration" / "custom.yml").write_text("actions:\n", encoding="utf-8")
    (cel / "Executables").mkdir()

    assert find_playbook_sources(str(tmp_path)) == [str(cel)]


def test_kod_aplikacji_nie_zawiera_starej_marki():
    """Nazwa katalogu z materiałami wejściowymi nie może być zaszyta w kodzie."""

    podejrzane = []
    for sciezka in pathlib.Path(KORZEN, "sentinel").rglob("*.py"):
        tekst = sciezka.read_text(encoding="utf-8")
        for numer, linia in enumerate(tekst.splitlines(), 1):
            if re.search(r"_xos_extract|XOS_full", linia, re.I):
                podejrzane.append(f"{sciezka.name}:{numer}: {linia.strip()[:70]}")
    assert not podejrzane, podejrzane
