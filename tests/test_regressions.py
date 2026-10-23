"""Testy regresji dla błędów zgłoszonych po wersji 1.0.

Każdy test odpowiada konkretnemu objawowi z aplikacji, nie abstrakcyjnemu
API — dzięki temu wiadomo, jaki problem chroni przed powrotem.
"""

from __future__ import annotations

import os

import pytest

from sentinel.core import catalog, dns, installer
from sentinel.core.actions import TriState


# --------------------------------------------------------------------------- #
# „Zastosuj zalecany zestaw" nie robi nic
# --------------------------------------------------------------------------- #


def test_worker_zbiorczy_nie_przerywa_operacji_po_bledzie_jednej_opcji(monkeypatch):
    """Jeden wyjątek nie może zostawić 55 niezastosowanych opcji.

    Wcześniej wyjątek pierwszej opcji trafiał do ogólnego ``except`` i cała
    operacja kończyła się komunikatem „0 pomyślnie, 1 z błędem".
    """

    from sentinel.ui import workers

    wywolane: list[str] = []
    wyniki: list[tuple[str, bool]] = []
    podsumowanie: list[tuple[int, int]] = []

    class FakeResult:
        ok = True
        summary = "ok"
        state = TriState.ON

    def fake_apply(option, enabled, **_kwargs):
        wywolane.append(option.id)
        if len(wywolane) == 1:
            raise RuntimeError("symulowany błąd")
        return FakeResult()

    monkeypatch.setattr(workers.engine, "apply_option", fake_apply)
    monkeypatch.setattr(workers.shell_ops, "create_restore_point", lambda *_: None)

    worker = workers.BulkWorker(include_risky=False, create_restore_point=False)
    worker.option_result.connect(lambda oid, ok, *_rest: wyniki.append((oid, ok)))
    worker.all_done.connect(lambda ok, failed, *_: podsumowanie.append((ok, failed)))
    worker.run()

    oczekiwana = len(catalog.preset_options(include_risky=False))
    assert len(wywolane) == oczekiwana, "wszystkie opcje muszą zostać przetworzone"
    assert len(wyniki) == oczekiwana
    assert wyniki[0][1] is False, "błąd pierwszej opcji musi być zaraportowany"
    assert podsumowanie == [(oczekiwana - 1, 1)]


def test_apply_option_zapisuje_blad_kopii_bez_przerywania(monkeypatch):
    """Awaria kopii stanu nie może przerwać samej zmiany."""

    from sentinel.core import actions as act, backup, engine

    option = catalog.get_option("disable_advertising_id")
    assert option is not None

    class FakeResult:
        ok = True
        stdout = "ok"
        message = ""

    monkeypatch.setattr(act, "execute", lambda _action: FakeResult())
    monkeypatch.setattr(engine, "read_state", lambda _option: TriState.ON)
    monkeypatch.setattr(engine.CACHE, "invalidate", lambda: None)

    def fail_backup(*_args, **_kwargs):
        raise OSError("dysk pełny")

    monkeypatch.setattr(backup, "create", fail_backup)
    monkeypatch.setattr(engine, "_persist_state", lambda *_args, **_kwargs: None)

    wynik = engine.apply_option(option, True)

    assert wynik.ok is True, "zmiana ma się udać mimo braku kopii"
    assert any("kopii stanu" in detail for detail in wynik.details)


# --------------------------------------------------------------------------- #
# Konfigurator instalatora — zgodność formatów wyboru
# --------------------------------------------------------------------------- #


def test_wybor_w_starym_formacie_jest_nadal_obslugiwany():
    """Zapisane ustawienia z wersji 1.x (nazwy opcji) nie mogą wysypać UI."""

    stary = {
        "defender": "enable-defender",
        "uac": "disable-uac",
        "edge": "keep-edge",
        "printing": "keep-printing",
        "cleanup": ["remove-wsl"],
        "apps": [],
    }
    assert installer.validate_selection(stary) == []
    podsumowanie = installer.selection_summary(stary)
    assert "enable-defender" in podsumowanie["option_names"]
    assert "remove-wsl" in podsumowanie["option_names"]
    assert "remove-photos" not in podsumowanie["option_names"]


def test_nowy_format_wyboru_tez_jest_obslugiwany():
    nowy = installer.default_selection()
    assert installer.validate_selection(nowy) == []
    assert installer.selection_summary(nowy)["problems"] == []


def test_wariant_zachowania_nie_dodaje_akcji():
    """``enable-defender`` oznacza „zostaw domyślne" i nie wnosi akcji."""

    zachowaj = installer.CHOICE_BY_NAME["enable-defender"]
    wylacz = installer.CHOICE_BY_NAME["disable-defender"]
    assert zachowaj.action_count == 0
    assert wylacz.action_count > 0
    assert zachowaj.risky is False


def test_karty_interfejsu_udostepniaja_warianty_radiowe():
    """Karta decyzji ma oba warianty, choć rysuje jeden kwadracik."""

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PyQt6.QtWidgets")
    from PyQt6.QtWidgets import QApplication

    from sentinel.ui.installer_page import ToggleCard

    app = QApplication.instance() or QApplication([])
    strona = installer.PAGE_BY_ID["defender"]
    karta = ToggleCard(strona)
    try:
        assert set(karta.buttons) == {"disable-defender", "enable-defender"}
        karta.buttons["enable-defender"].setChecked(True)
        assert karta.states()["disable_defender"] is False
    finally:
        karta.deleteLater()
        app.processEvents()


# --------------------------------------------------------------------------- #
# DNS — przyczyny „AdGuard psuje internet"
# --------------------------------------------------------------------------- #


def test_ipv4_i_ipv6_w_jednym_wywolaniu():
    """Dwa wywołania ``Set-DnsClientServerAddress`` kasują się nawzajem."""

    skrypt = dns._set_dns_script([10], ["94.140.14.14"], ["2a10:50c0::ad1:ff"])
    assert skrypt.count("Set-DnsClientServerAddress") == 1
    assert "94.140.14.14" in skrypt
    assert "2a10:50c0::ad1:ff" in skrypt


def test_karta_bez_ipv6_nie_dostaje_adresu_ipv6():
    skrypt = dns._set_dns_script(
        [10, 11],
        ["94.140.14.14"],
        ["2a10:50c0::ad1:ff"],
        ipv6_indices=[11],
    )
    wywolania = [line for line in skrypt.splitlines() if "Set-DnsClientServerAddress" in line]
    assert len(wywolania) == 2
    assert any("2a10:" in line for line in wywolania)
    assert any("2a10:" not in line for line in wywolania)


def test_zmiana_dns_domyslnie_tylko_na_karcie_z_trasa():
    """Karta zapasowa nie może przejąć zapytań DNS."""

    assert dns.DnsRequest().primary_only is True


def test_polityka_doh_jest_w_kluczu_dnsclient():
    """Poprzednia ścieżka ``...\\Windows NT\\DNS`` była ignorowana."""

    from sentinel.core import registry

    zapisane: list[tuple[str, str, object]] = []

    def fake_write(root, subkey, name, data, vtype):
        zapisane.append((subkey, name, data))
        return True

    oryginal = registry.write
    registry.write = fake_write
    try:
        dns.enable_encrypted_dns_support()
    finally:
        registry.write = oryginal

    assert zapisane, "polityka DoH powinna być zapisana"
    for subkey, _name, _data in zapisane:
        assert subkey.lower().endswith("dnsclient"), subkey


# --------------------------------------------------------------------------- #
# Wykonanie: usługi, zapora, ASR, zadania, typy rejestru
# --------------------------------------------------------------------------- #


def test_sc_config_uzywa_dwoch_argumentow():
    """``sc.exe`` wymaga ``start=`` i wartości jako **osobnych** argumentów.

    Wcześniejsze ``"start= disabled"`` w jednym argumencie kończyło się
    ``Invalid start= field`` i żadna usługa nie zmieniała trybu.
    """

    from sentinel.core import actions as act

    wywolania: list[list[str]] = []

    class FakeResult:
        ok = True
        returncode = 0
        command = "sc"
        message = ""
        stdout = ""

    def fake_run(argv, **_kwargs):
        wywolania.append(list(argv))
        return FakeResult()

    oryginal = act.sx.run
    act.sx.run = fake_run
    try:
        act._execute_service(
            act.ServiceAction(service="DiagTrack", start="disabled", stop=False)
        )
    finally:
        act.sx.run = oryginal

    assert wywolania, "oczekiwano wywołania sc config"
    argv = wywolania[0]
    assert argv[:3] == ["sc.exe", "config", "DiagTrack"]
    assert argv[3:] == ["start=", "disabled"], argv


def test_nieistniejaca_usluga_jest_pominieciem():
    """Kod 1060 = usługa nie istnieje w tej edycji Windows."""

    from sentinel.core import actions as act

    class FakeResult:
        def __init__(self, code):
            self.returncode = code
            self.ok = code == 0
            self.command = "sc"
            self.message = "OpenService FAILED 1060"
            self.stdout = ""

    def fake_run(argv, **_kwargs):
        return FakeResult(1060)

    oryginal = act.sx.run
    act.sx.run = fake_run
    try:
        wynik = act._execute_service(
            act.ServiceAction(service="Fax", start="disabled", stop=False)
        )
    finally:
        act.sx.run = oryginal

    assert wynik.skipped is True
    assert "nie istnieje" in wynik.message


def test_regula_asr_uzywa_nazwy_enumeracji():
    """``BLOCK`` nie jest poprawną nazwą — PowerShell zna ``Enabled``."""

    from sentinel.core import defender

    skrypt = defender._asr_script(
        [("be9ba2d9-53ea-4cdc-84e5-9b1eeee46550", defender.AsrAction.BLOCK)]
    )
    assert "Enabled" in skrypt
    assert "BLOCK" not in skrypt

    audyt = defender._asr_script(
        [("be9ba2d9-53ea-4cdc-84e5-9b1eeee46550", defender.AsrAction.AUDIT)]
    )
    assert "AuditMode" in audyt


def test_zapora_przekazuje_tekstowa_wartosc_enabled():
    """``Set-NetFirewallRule -Enabled`` przyjmuje ``'True'``/``'False'``."""

    from sentinel.core import firewall

    przechwycone: list[str] = []

    class FakeResult:
        ok = True
        stdout = "DONE"
        command = "ps"
        message = ""
        returncode = 0

    def fake_run_ps(skrypt, **_kwargs):
        przechwycone.append(skrypt)
        return FakeResult()

    oryginal = firewall.sx.run_ps
    firewall.sx.run_ps = fake_run_ps
    try:
        firewall.set_group_enabled("@FirewallAPI.dll,-28752", False)
    finally:
        firewall.sx.run_ps = oryginal

    assert przechwycone
    skrypt = przechwycone[0]
    assert "-Enabled 'False'" in skrypt
    assert "$false" not in skrypt


def test_registry_normalizuje_typy():
    """Zapis ``"1"`` jako ``REG_DWORD`` nie może kończyć się ``ValueError``."""

    from sentinel.core import registry

    assert registry.coerce("1", registry.REG_DWORD) == 1
    assert registry.coerce("0", registry.REG_DWORD) == 0
    assert registry.coerce(True, registry.REG_DWORD) == 1
    assert registry.coerce(2, registry.REG_SZ) == "2"
    assert registry.coerce("High", registry.REG_SZ) == "High"
    assert registry.coerce("nie-liczba", registry.REG_DWORD) is None


def test_katalog_nie_zawiera_niezgodnych_typow_rejestru():
    """Regresja: 17 akcji zapisywało napis jako DWORD albo liczbę jako SZ."""

    from sentinel.core import catalog, registry
    from sentinel.core.actions import RegAction

    niezgodne = []
    for option in catalog.ALL_OPTIONS:
        for action in list(option.on) + list(option.off):
            if not isinstance(action, RegAction) or action.delete:
                continue
            if isinstance(action.value, str) and action.vtype in (
                registry.REG_DWORD,
                registry.REG_QWORD,
            ):
                niezgodne.append((option.id, action.name, action.value))
            if isinstance(action.value, int) and action.vtype in (
                registry.REG_SZ,
                registry.REG_EXPAND_SZ,
            ):
                niezgodne.append((option.id, action.name, action.value))
    assert not niezgodne, niezgodne


# --------------------------------------------------------------------------- #
# Wbudowany instalator
# --------------------------------------------------------------------------- #


def test_playbook_jest_dolaczony_do_aplikacji():
    """Instalator nie może zależeć od katalogu źródłowego użytkownika."""

    from sentinel.core import installer, native_install, playbook_build

    zrodlo = native_install.bundled_source()
    assert zrodlo, "brak assets/playbook z Configuration/custom.yml"
    assert os.path.isfile(os.path.join(zrodlo, "Configuration", "custom.yml"))
    assert os.path.isdir(os.path.join(zrodlo, "Executables"))

    # Regresja: brakujący plik wymagany przez akcję ``!run``/``exeDir``
    # ujawniał się dopiero w trakcie instalacji jako „nie znaleziono programu”,
    # po wykonaniu setek wcześniejszych akcji. Plan musi wykryć to przed startem.
    prepared = playbook_build.prepare(
        zrodlo, installer.default_selection(), stage=False
    )
    brakujace = {
        str(action.fields.get("exe") or "")
        for action in prepared.actions
        if action.tag == "run"
        and str(action.fields.get("exeDir") or "").lower() in ("true", "1", "yes", "on")
        and not os.path.isfile(
            os.path.join(zrodlo, "Executables", str(action.fields.get("exe") or ""))
        )
    }
    assert not brakujace, f"brak plików w assets/playbook/Executables: {sorted(brakujace)}"


def test_plan_instalacji_liczy_etapy_i_akcje():
    from sentinel.core import installer, native_install

    plan = native_install.build_plan(installer.default_selection())
    assert plan.stages, plan.problems
    assert plan.actions > 0
    assert plan.actions <= plan.total_actions
    assert 0 <= plan.score <= 100
    assert plan.risky
    assert plan.restarts


def test_brakujacy_program_playbooka_jest_wykryty_przed_instalacja(tmp_path):
    """Brak pliku z akcji ``!run``/``exeDir`` musi blokować plan, nie wykonanie.

    Wcześniej brakujący plik ujawniał się dopiero po setkach wykonanych akcji,
    komunikatem „nie znaleziono programu”. Kopia playbooka z pustym katalogiem
    ``Executables`` odtwarza dokładnie ten stan.
    """

    import shutil

    from sentinel.core import native_install, playbook_build

    zrodlo = native_install.bundled_source()
    assert zrodlo, "brak assets/playbook"
    shutil.copytree(os.path.join(zrodlo, "Configuration"), tmp_path / "Configuration")
    (tmp_path / "Executables").mkdir()

    prepared = playbook_build.prepare(
        tmp_path, installer.default_selection(), stage=False
    )
    assert not prepared.ok
    assert prepared.missing_programs
    assert any("brak programów" in warning for warning in prepared.warnings)


def test_staging_nie_przenosi_plikow_z_poprzedniej_wersji(tmp_path, temp_config):
    """Katalog roboczy musi być budowany od zera przy każdej instalacji.

    Wcześniej ``_stage_executables`` kopiował pliki *obok* starych, więc
    ``Sentinel-Toolkit-Setup.exe`` z poprzedniej wersji aplikacji zostawał
    w katalogu roboczym mimo usunięcia akcji z playbooka.
    """

    from sentinel.core import playbook_build

    zrodlo = tmp_path / "zrodlo"
    (zrodlo / "Executables").mkdir(parents=True)
    (zrodlo / "Executables" / "skrypt.ps1").write_text("Write-Host 1", encoding="utf-8")

    katalog = temp_config / "staging"
    katalog.mkdir()
    (katalog / "Sentinel-Toolkit-Setup.exe").write_bytes(b"MZ")

    prepared = playbook_build.PreparedPlaybook()
    playbook_build._stage_executables(
        zrodlo, zrodlo / "Executables", prepared
    )

    assert not (katalog / "Sentinel-Toolkit-Setup.exe").exists()
    assert (katalog / "skrypt.ps1").is_file()


def test_clean_staging_usuwa_katalog_roboczy(temp_config):
    """Po instalacji i po zamknięciu aplikacji nie zostają skrypty w profilu."""

    from sentinel.core import playbook_build

    katalog = temp_config / "staging"
    katalog.mkdir()
    (katalog / "skrypt.ps1").write_text("Write-Host 1", encoding="utf-8")

    playbook_build.clean_staging()

    assert not katalog.exists()


def test_ocena_rosnie_wraz_z_zakresem_zmian():
    from sentinel.core import installer, native_install

    minimalny = installer.default_selection()
    for page in installer.PAGES:
        minimalny[page.id] = {t.name: False for t in page.toggles}
    pelny = installer.default_selection()
    for page in installer.PAGES:
        pelny[page.id] = {t.name: True for t in page.toggles}

    assert native_install.optimization_score(minimalny) == 0
    assert native_install.optimization_score(pelny) == 100
    assert (
        native_install.optimization_score(installer.default_selection())
        < native_install.optimization_score(pelny)
    )
