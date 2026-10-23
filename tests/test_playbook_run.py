"""Testy wykonawcy playbooka: przerwanie, błędy i fallback TrustedInstaller.

Każdy test odpowiada objawowi z logu instalacji:

* „Instalacja przerwana przez użytkownika" po błędzie akcji,
* czerwone błędy dla ``errorAction: Ignore``,
* ``kod wyjścia 1`` przy skryptach PowerShell uruchamianych jako TI,
* ``brak uprawnień do zapisu`` dla kluczy WTDS.
"""

from __future__ import annotations

import codecs
import os

import pytest

from sentinel.core import exec as sx
from sentinel.core import playbook, playbook_run


def _action(tag: str = "service", **fields) -> playbook.PlaybookAction:
    return playbook.PlaybookAction(tag, fields)


def _runner(tmp_path, **kwargs) -> playbook_run.PlaybookRunner:
    return playbook_run.PlaybookRunner(str(tmp_path), **kwargs)


# --------------------------------------------------------------------------- #
# Podsumowanie: przerwanie przez użytkownika vs błąd akcji
# --------------------------------------------------------------------------- #


def test_anulowanie_przez_uzytkownika_ma_wlasny_przyczek(tmp_path):
    runner = _runner(tmp_path, should_cancel=lambda: True)

    raport = runner.run([_action("service", name="x", operation="change")])

    assert raport.cancelled is True
    assert raport.cancelled_by_user is True
    assert raport.aborted_by_failure is False


def test_blad_error_action_fail_nie_udaje_anulowania(tmp_path, monkeypatch):
    runner = _runner(tmp_path)
    monkeypatch.setattr(
        runner, "_execute", lambda action: playbook_run.StepResult(action, False, "boom")
    )

    raport = runner.run([_action("service", name="x", operation="change")])

    assert raport.failed == 1
    assert raport.cancelled is True
    assert raport.aborted_by_failure is True
    assert raport.cancelled_by_user is False


def test_error_action_ignore_liczy_sie_jako_pominieta(tmp_path, monkeypatch):
    runner = _runner(tmp_path)
    monkeypatch.setattr(
        runner, "_execute", lambda action: playbook_run.StepResult(action, False, "nieistotne")
    )

    raport = runner.run([_action("service", name="x", operation="change", errorAction="Ignore")])

    assert raport.failed == 0
    assert raport.skipped == 1
    assert raport.cancelled is False


def test_podsumowanie_odroznia_blad_od_anulowania(tmp_path, monkeypatch):
    runner = _runner(tmp_path)
    monkeypatch.setattr(
        runner, "_execute", lambda action: playbook_run.StepResult(action, False, "boom")
    )
    raport = runner.run([_action("service", name="x", operation="change")])

    tekst = raport.summary()

    assert "błędu" in tekst
    assert "użytkownika" not in tekst


# --------------------------------------------------------------------------- #
# Skrypty PowerShell jako TrustedInstaller
# --------------------------------------------------------------------------- #


def test_skrypt_ti_ma_cwd_executables_i_bom(tmp_path, monkeypatch):
    r"""Bez ``cwd`` skrypty ``.\*.ps1`` nie były znajdowane (kod wyjścia 1),
    a bez BOM Windows PowerShell 5.1 psuł polskie znaki."""

    (tmp_path / "MinSudo.exe").write_bytes(b"MZ")
    przechwycone: dict[str, object] = {}

    def fake_run(argv, **kwargs):
        przechwycone["argv"] = list(argv)
        przechwycone["cwd"] = kwargs.get("cwd")
        sciezka = argv[argv.index("-File") + 1]
        with open(sciezka, "rb") as uchwyt:
            przechwycone["bajty"] = uchwyt.read()
        return sx.Result(True, "ok")

    monkeypatch.setattr(playbook_run.sx, "run", fake_run)
    runner = _runner(tmp_path)
    action = _action("powerShell", command="Write-Output 'zażółć'")

    wynik = runner._run_ps_as_trusted_installer(action, "Write-Output 'zażółć'")

    assert wynik.ok is True
    assert os.path.normcase(przechwycone["cwd"]) == os.path.normcase(str(tmp_path))
    assert przechwycone["bajty"].startswith(codecs.BOM_UTF8)
    assert "MinSudo.exe" in przechwycone["argv"][0]
    assert "--TrustedInstaller" in przechwycone["argv"]


# --------------------------------------------------------------------------- #
# Fallback zapisu chronionych kluczy rejestru
# --------------------------------------------------------------------------- #


def test_chroniony_rejestr_jest_zapisywany_przez_ti(tmp_path, monkeypatch):
    r"""Klucze własności TrustedInstaller (WTDS, Diagnostics\Performance)
    dają administratorowi odmowę — zapis musi zostać ponowiony przez
    MinSudo, a nie pominięty ani przerywający instalację."""

    sciezka = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WTDS\Components"
    monkeypatch.setattr(playbook_run.registry, "write", lambda *a, **k: False)
    monkeypatch.setattr(playbook_run.registry, "read", lambda *a, **k: 0)

    runner = _runner(tmp_path)
    wywolanie: dict[str, object] = {}

    def fake_ti(action, argv, cwd):
        wywolanie["argv"] = list(argv)
        wywolanie["cwd"] = cwd
        return playbook_run.StepResult(action, True, "ok")

    monkeypatch.setattr(runner, "_run_as_trusted_installer", fake_ti)

    action = _action(
        "registryValue",
        path=sciezka,
        value="ServiceEnabled",
        type="REG_DWORD",
        data="0",
    )
    wynik = runner._do_registryValue(action)

    assert wynik.ok is True
    assert wynik.skipped is False
    assert wywolanie["argv"][0].lower().endswith("reg.exe")
    assert "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WTDS\\Components" in wywolanie["argv"]
    assert wywolanie["cwd"] == str(tmp_path)


def test_diagnostics_tracing_nie_przerywa_instalacji(tmp_path, monkeypatch):
    r"""Klucz z logu 23:52: DisableDiagnosticTracing w HKLM\SYSTEM był
    własnością TrustedInstaller — odmowa zapisu musi być pominięciem,
    nie czerwonym błędem kończącym instalację."""

    sciezka = r"HKLM\SYSTEM\CurrentControlSet\Control\Diagnostics\Performance"
    monkeypatch.setattr(playbook_run.registry, "write", lambda *a, **k: False)
    monkeypatch.setattr(playbook_run.registry, "read", lambda *a, **k: None)
    runner = _runner(tmp_path)
    monkeypatch.setattr(
        runner,
        "_run_as_trusted_installer",
        lambda action, argv, cwd: playbook_run.StepResult(action, False, "odmowa"),
    )

    wynik = runner._do_registryValue(
        _action(
            "registryValue",
            path=sciezka,
            value="DisableDiagnosticTracing",
            type="REG_DWORD",
            data="1",
        )
    )

    assert wynik.ok is False
    assert wynik.skipped is True


def test_chroniony_rejestr_bez_ti_jest_pominiety_nie_blad(tmp_path, monkeypatch):
    """Gdy zapis przez TI też się nie uda, akcja jest pominięta — nie może
    przerwać całej instalacji ani zapalić czerwonego błędu."""

    sciezka = r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WTDS\Components"
    monkeypatch.setattr(playbook_run.registry, "write", lambda *a, **k: False)
    monkeypatch.setattr(playbook_run.registry, "read", lambda *a, **k: None)

    runner = _runner(tmp_path)
    monkeypatch.setattr(
        runner,
        "_run_as_trusted_installer",
        lambda action, argv, cwd: playbook_run.StepResult(action, False, "odmowa"),
    )

    wynik = runner._do_registryValue(
        _action(
            "registryValue",
            path=sciezka,
            value="ServiceEnabled",
            type="REG_DWORD",
            data="0",
        )
    )

    assert wynik.ok is False
    assert wynik.skipped is True


# --------------------------------------------------------------------------- #
# Playbook: brak zagnieżdżonych wywołań MinSudo
# --------------------------------------------------------------------------- #


def _playbook_text() -> str:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sciezka = os.path.join(root, "assets", "playbook", "Configuration", "custom.yml")
    if not os.path.isfile(sciezka):
        pytest.skip("brak pliku custom.yml")
    with open(sciezka, encoding="utf-8") as uchwyt:
        return uchwyt.read()


def test_playbook_nie_zagniezdza_minsudo_w_powershell():
    """Blok ``!powerShell`` z ``runas: trustedInstaller`` był już uruchamiany
    przez MinSudo; dodatkowe ``MinSudo.exe`` w środku kończyło się kodem 1."""

    tekst = _playbook_text()

    assert "& '.\\MinSudo.exe'" not in tekst
    assert '& ".\\MinSudo.exe"' not in tekst


def test_playbook_ti_uzywa_reg_exe_bez_powloki():
    tekst = _playbook_text()

    assert "Join-Path $env:SystemRoot 'System32\\reg.exe'" in tekst


# --------------------------------------------------------------------------- #
# sc.exe config: start= musi byc osobnym argumentem (log 00:15)
# --------------------------------------------------------------------------- #


def test_sc_config_start_jest_osobnym_argumentem(tmp_path, monkeypatch):
    r"""``sc.exe`` nie przyjmuje ``"start= disabled"`` jako jednego
    argumentu („Invalid start= field") — wartość musi być osobnym tokenem,
    bo ``subprocess.list2cmdline`` cytowałby spacje."""

    przechwycone: list[list[str]] = []

    def fake_run(argv, **kwargs):
        przechwycone.append(list(argv))
        return sx.Result(True, " ".join(argv))

    monkeypatch.setattr(playbook_run.sx, "run", fake_run)
    runner = _runner(tmp_path)

    wynik = runner._do_service(_action("service", name="dmwappushservice", operation="change", startup=4))

    assert wynik.ok is True
    assert przechwycone[0] == ["sc.exe", "config", "dmwappushservice", "start=", "disabled"]


def test_sc_config_startup_domyslne_demand(tmp_path, monkeypatch):
    przechwycone: list[list[str]] = []

    def fake_run(argv, **kwargs):
        przechwycone.append(list(argv))
        return sx.Result(True, " ".join(argv))

    monkeypatch.setattr(playbook_run.sx, "run", fake_run)
    runner = _runner(tmp_path)

    wynik = runner._do_service(_action("service", name="x", operation="change"))

    assert wynik.ok is True
    assert przechwycone[0] == ["sc.exe", "config", "x", "start=", "demand"]


def test_sc_config_blokada_jest_pominieta_nie_bledem(tmp_path, monkeypatch):
    r"""Odmowa dostępu przy jednej usłudze (np. Tamper Protection) jest
    pominięciem — nie może przerwać 776 akcji ani liczyć się jako błąd."""

    def fake_run(argv, **kwargs):
        return sx.Result(False, " ".join(argv), returncode=5, error="Access is denied")

    monkeypatch.setattr(playbook_run.sx, "run", fake_run)
    runner = _runner(tmp_path)

    wynik = runner._do_service(_action("service", name="x", operation="change", startup=4))

    assert wynik.ok is False
    assert wynik.skipped is True


def test_sc_config_nieistniejaca_usluga_nie_jest_bledem(tmp_path, monkeypatch):
    """1060 = usługa nie istnieje; to normalne na różnych wydaniach Windows."""

    def fake_run(argv, **kwargs):
        return sx.Result(False, " ".join(argv), returncode=1060, error="ERROR: The specified service does not exist")

    monkeypatch.setattr(playbook_run.sx, "run", fake_run)
    runner = _runner(tmp_path)

    wynik = runner._do_service(_action("service", name="x", operation="change", startup=4))

    assert wynik.ok is True

