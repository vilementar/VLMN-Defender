r"""Testy warstwy wykonywania polecen (bezpieczenstwo i kodyfikacja)."""

from __future__ import annotations

import base64

import pytest

from sentinel.core import exec as sx


# --------------------------------------------------------------------------- #
# Kodowanie PowerShell
# --------------------------------------------------------------------------- #


def test_encoded_command_dekoduje_sie_do_utf16le():
    """``-EncodedCommand`` wymaga UTF-16LE. Wersja 1.x skladala skrypty jako
    stringi w ``powershell.exe -Command "..."``, gdzie apostrofy w sciezkach
    i polskie znaki psuly polecenie."""

    skrypt = "Get-ChildItem 'C:\\Program Files' | Where-Object { $_.Name -eq 'Zażółć gęślą jaźń' }"
    zakodowane = sx.encode_command(skrypt)

    zdekodowane = base64.b64decode(zakodowane).decode("utf-16-le")
    assert skrypt in zdekodowane


def test_encoded_command_zawiera_preferencje_bezpieczenstwa():
    zakodowane = sx.encode_command("Write-Output 1")
    tekst = base64.b64decode(zakodowane).decode("utf-16-le")

    assert "$ErrorActionPreference='Stop'" in tekst
    assert "$ProgressPreference='SilentlyContinue'" in tekst
    assert "UTF8" in tekst


def test_encoded_command_normalizuje_koncowe_linii():
    """Windows PowerShell nie akceptuje CRLF wewnatrz -EncodedCommand jako
    czesci payloadu w niektorych buildach, wiec normalizujemy do LF."""

    zakodowane = sx.encode_command("A\r\nB\r\n")
    tekst = base64.b64decode(zakodowane).decode("utf-16-le")
    assert "\r" not in tekst


def test_encoded_command_jest_prawidlowym_base64():
    zakodowane = sx.encode_command("Get-Service")
    assert base64.b64encode(base64.b64decode(zakodowane)) == zakodowane.encode()


# --------------------------------------------------------------------------- #
# Czyszczenie szumu CLIXML
# --------------------------------------------------------------------------- #


def test_clean_stderr_usuwa_rekordy_postepu():
    """PowerShell 5.1 wrzuca na stderr rekordy postepu (``#< CLIXML`` + <Objs>).
    Bez odfiltrowania kazde wywolanie wygladaloby na nieudane."""

    szum = (
        '#< CLIXML\n<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04">'
        "<Obj S=\"progress\"><TN><T>System.Management.Automation.PSCustomObject</T></TN>"
        "<MS><AV>Preparing modules for first use.</AV></MS></Obj></Objs>"
    )
    assert sx.clean_stderr(szum) == ""


def test_clean_stderr_zachowuje_prawdziwe_bledy():
    tekst = "Get-MpPreference : Access denied\r\nAt line:1 char:1"
    assert "Access denied" in sx.clean_stderr(tekst)


def test_clean_stderr_jest_idempotentne():
    tekst = "poczatek #< CLIXML <Objs></Objs> koniec"
    raz = sx.clean_stderr(tekst)
    assert sx.clean_stderr(raz) == raz


def test_is_ps_noise_rozpoznaje_komunikaty_modulow():
    assert sx._is_ps_noise("Preparing modules for first use.") is True
    assert sx._is_ps_noise("") is True
    assert sx._is_ps_noise("The term 'X' is not recognized") is False


# --------------------------------------------------------------------------- #
# Result
# --------------------------------------------------------------------------- #


def test_result_ok_jest_prawdziwy():
    assert bool(sx.Result(True, "x")) is True
    assert bool(sx.Result(False, "x")) is False


def test_result_message_priorytetyzuje_blad():
    r = sx.Result(False, "cmd", returncode=1, stdout="cos", stderr="prawdziwy blad")
    assert r.message == "prawdziwy blad"


def test_result_message_przycina_dlugi_tekst():
    r = sx.Result(False, "cmd", stderr="x" * 1000)
    assert len(r.message) <= 300
    assert r.message.endswith("...")


def test_result_timeout_ma_czytelny_komunikat():
    r = sx.Result(False, "cmd", timed_out=True)
    assert "limit czasu" in r.message


def test_skipped_nie_udaje_sukcesu():
    assert sx.SKIPPED.ok is False
    assert sx.SKIPPED.skipped is True


# --------------------------------------------------------------------------- #
# Wykonywanie polecen (bez narzedzi systemowych - testy na prawdziwych binariach)
# --------------------------------------------------------------------------- #


def test_run_z_lista_argumentow_nie_uzywa_shell(monkeypatch):
    """REGRESJA wersji 1.x: wszystko szlo przez ``subprocess.run(cmd, shell=True)``
    z konkatenacja stringow. Sprawdzamy, ze argv trafia do subprocess jako lista."""

    przechwycone = {}

    class FakeCompleted:
        returncode = 0
        stdout = b"wynik"
        stderr = b""

    def fake_run(argv, **kwargs):
        przechwycone["argv"] = argv
        przechwycone["shell"] = kwargs.get("shell", False)
        przechwycone["flags"] = kwargs.get("creationflags", 0)
        return FakeCompleted()

    import subprocess

    monkeypatch.setattr(subprocess, "run", fake_run)
    wynik = sx.run(["cmd.exe", "/c", "echo", "test & rm -rf /"])

    assert przechwycone["shell"] is False
    assert przechwycone["argv"] == ["cmd.exe", "/c", "echo", "test & rm -rf /"]
    assert wynik.ok is True
    assert przechwycone["flags"] & sx.CREATE_NO_WINDOW, "brak CREATE_NO_WINDOW - migalaby konsola"


def test_run_lapie_brak_programu():
    wynik = sx.run(["nie_ma_takiego_programu_xyz.exe", "arg"], timeout=10)
    assert wynik.ok is False
    assert wynik.returncode == 127
    assert "nie znaleziono" in wynik.error


def test_run_lapie_timeout(monkeypatch):
    import subprocess

    def fake_run(argv, **kwargs):
        raise subprocess.TimeoutExpired(cmd=argv, timeout=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    wynik = sx.run(["cmd.exe", "/c", "echo"], timeout=1)
    assert wynik.ok is False
    assert wynik.timed_out is True


def test_run_puste_polecenie_zwraca_blad():
    wynik = sx.run([])
    assert wynik.ok is False
    assert "puste" in wynik.error


def test_run_zwraca_stdout_jako_tekst(monkeypatch):
    import subprocess

    class FakeCompleted:
        returncode = 0
        stdout = "za\u017c\u00f3\u0142\u0107 g\u0119\u015bl\u0105 ja\u017a\u0144".encode("utf-8")
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeCompleted())
    wynik = sx.run(["x"])
    assert "za\u017c\u00f3\u0142\u0107" in wynik.stdout


def test_run_dekoduje_cp1250_gdy_utf8_zawiedzie(monkeypatch):
    """Narzedzia Windows (netsh, fsutil) drukuja w kodowaniu OEM/ANSI, nie UTF-8."""

    import subprocess

    tekst = "Za\u017c\u00f3\u0142\u0107 g\u0119\u015bl\u0105 ja\u017a\u0144"

    class FakeCompleted:
        returncode = 0
        stdout = tekst.encode("cp1250")
        stderr = b""

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeCompleted())
    wynik = sx.run(["x"])
    assert "Za\u017c\u00f3\u0142\u0107" in wynik.stdout


def test_powershell_exe_wskazuje_na_windows_powershell():
    """Modul Defender istnieje tylko w Windows PowerShell 5.1, nie w PowerShell 7
    zainstalowanym ze Sklepu - sciezka musi byc wybrana swiadomie."""

    sciezka = sx.powershell_exe()
    assert sciezka.lower().endswith("powershell.exe")
    assert "WindowsPowerShell" in sciezka or "windowspowershell" in sciezka.lower()


def test_run_ps_flaguje_blad_w_stderr(monkeypatch):
    """PowerShell zwraca kod 0 takze przy bledzie polecenia wewnatrz skryptu,
    wiec o niepowodzeniu musi decydowac tresc stderr."""

    monkeypatch.setattr(
        sx,
        "run",
        lambda argv, **kw: sx.Result(True, "ps", returncode=0, stdout="", stderr="Cannot bind argument"),
    )
    wynik = sx.run_ps("Get-X")
    assert wynik.ok is False
    assert "Cannot bind" in wynik.stderr


def test_run_ps_sukces_gdy_stderr_pusty(monkeypatch):
    monkeypatch.setattr(sx, "run", lambda argv, **kw: sx.Result(True, "ps", stdout="DONE", stderr=""))
    assert sx.run_ps("Write-Output DONE").ok is True


def test_run_ps_json_parsuje_obiekt(monkeypatch):
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "ps", stdout='{"a": 1, "b": "x"}'))
    dane, wynik = sx.run_ps_json("x")
    assert dane == {"a": 1, "b": "x"}
    assert wynik.ok is True


def test_run_ps_json_wycina_json_sposrod_szumu(monkeypatch):
    """PowerShell doklei ostrzezenia przed/po JSON-ie - parser musi znalezc zwarty fragment."""

    brudne = 'WARNING: cos tam\n{"x": true}\njakis smiec'
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "ps", stdout=brudne))
    dane, _ = sx.run_ps_json("x")
    assert dane == {"x": True}


def test_run_ps_json_zwraca_none_dla_pustego(monkeypatch):
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "ps", stdout=""))
    dane, _ = sx.run_ps_json("x")
    assert dane is None


def test_run_ps_json_raportuje_nieparsowalny_wynik(monkeypatch):
    monkeypatch.setattr(sx, "run_ps", lambda skrypt, **kw: sx.Result(True, "ps", stdout="to nie jest json"))
    dane, wynik = sx.run_ps_json("x")
    assert dane is None
    assert wynik.ok is False
    assert "JSON" in wynik.error


def test_run_shell_uzywa_cmd_z_flaga_d():
    """``cmd /d`` pomija AutoRun z rejestru - bez tego zlosliwy wpis AutoRun
    wykonywalby sie przy kazdym poleceniu aplikacji."""

    przechwycone = {}
    oryginal = sx.run
    sx.run = lambda argv, **kw: (przechwycone.setdefault("argv", argv), sx.Result(True, "x"))[1]
    try:
        sx.run_shell("reg query HKLM")
    finally:
        sx.run = oryginal

    argv = przechwycone["argv"]
    assert argv[0] == "cmd.exe"
    assert "/d" in argv
    assert "/s" in argv
