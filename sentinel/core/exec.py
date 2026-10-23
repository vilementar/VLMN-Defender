"""Bezpieczne wykonywanie polecen systemowych.

Zasady, ktorych trzyma sie ten modul (oryginal je lamal):

* nigdy ``shell=True`` z konkatenacja stringow - argumenty ida jako listy,
  wiec nie ma problemow z cytowaniem i nie ma ryzyka wstrzykniecia polecenia,
* ``CREATE_NO_WINDOW`` - w aplikacji GUI nie migaja okna konsoli,
* kazde wywolanie ma limit czasu i zwraca kod wyjscia oraz przechwycony blad,
* PowerShell wywolywany przez ``-EncodedCommand`` (UTF-16LE) - apostrofy,
  cudzyslowy i polskie znaki przestaja byc problemem,
* ``-NoProfile -NonInteractive`` - start jest kilkukrotnie szybszy.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess

from .. import i18n
from dataclasses import dataclass
from typing import Any, Sequence

CREATE_NO_WINDOW = 0x0800_0000
CREATE_NEW_PROCESS_GROUP = 0x0000_0200
SW_HIDE = 0
STARTF_USESHOWWINDOW = 0x01

DEFAULT_TIMEOUT = 30
PS_TIMEOUT = 90


@dataclass(frozen=True)
class Result:
    """Rezultat pojedynczego wywolania zewnetrznego polecenia."""

    ok: bool
    command: str
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    error: str = ""
    skipped: bool = False
    reason: str = ""

    @property
    def message(self) -> str:
        if self.skipped:
            return self.reason or i18n.t("pominięto")
        if self.timed_out:
            return i18n.t("przekroczono limit czasu")
        if self.error:
            return self.error
        text = (self.stderr or self.stdout).strip()
        text = " ".join(text.split())
        if len(text) > 300:
            text = text[:297] + "..."
        return text or i18n.t("kod wyjścia {code}", code=self.returncode)

    def __bool__(self) -> bool:
        return self.ok


SKIPPED = Result(False, "", skipped=True, reason="niedostepne w tym srodowisku")


# PowerShell 5.1 wrzuca na stderr rekordy postepu w formacie CLIXML
# ("#< CLIXML" + dokument <Objs>). To nie jest blad i trzeba go odfiltrowac,
# inaczej kazde wywolanie wygladaloby na nieudane.
_CLIXML_RE = re.compile(r"#<\s*CLIXML\s*<Objs\b.*?</Objs>", re.S | re.I)
_OBJS_RE = re.compile(r"<Objs\b[^>]*>.*?</Objs>", re.S | re.I)


def clean_stderr(text: str) -> str:
    """Usuwa ze strumienia bledow PowerShell rekordy postepu CLIXML."""

    if not text:
        return ""
    cleaned = _CLIXML_RE.sub(" ", text)
    cleaned = _OBJS_RE.sub(" ", cleaned)
    cleaned = cleaned.replace("#< CLIXML", " ")
    return " ".join(cleaned.split()).strip()


def _is_ps_noise(text: str) -> bool:
    """Rozpoznaje komunikaty PowerShell, ktore nie oznaczaja bledu."""

    stripped = text.strip()
    if not stripped:
        return True
    lowered = stripped.lower()
    markers = ("preparing modules for first use", "loading personal", "warning:")
    return any(m in lowered for m in markers) and "error" not in lowered


def _startupinfo() -> tuple[int, Any | None]:
    if os.name != "nt":  # pragma: no cover - aplikacja celuje w Windows
        return 0, None
    info = subprocess.STARTUPINFO()
    info.dwFlags |= STARTF_USESHOWWINDOW
    info.wShowWindow = SW_HIDE
    return CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, info


def _text(data: Any) -> str:
    if data is None:
        return ""
    if isinstance(data, str):
        return data
    if isinstance(data, bytes):
        for enc in ("utf-8", "cp1250", "cp852", "cp437"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="replace")
    return str(data)


def run(
    argv: Sequence[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
    cwd: str | None = None,
    label: str | None = None,
    env: dict[str, str] | None = None,
) -> Result:
    """Uruchamia program z lista argumentow i zwraca :class:`Result`."""

    argv = [str(a) for a in argv]
    display = label or subprocess.list2cmdline(argv)
    if not argv:
        return Result(False, display, error=i18n.t("puste polecenie"))

    flags, startupinfo = _startupinfo()
    run_env = None
    if env:
        run_env = dict(os.environ)
        run_env.update({str(k): str(v) for k, v in env.items()})
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            timeout=timeout,
            cwd=cwd,
            env=run_env,
            creationflags=flags,
            startupinfo=startupinfo,
        )
    except FileNotFoundError as exc:
        return Result(
            False,
            display,
            returncode=127,
            error=i18n.t("nie znaleziono programu: {name}", name=exc.filename or argv[0]),
        )
    except subprocess.TimeoutExpired:
        return Result(False, display, timed_out=True)
    except OSError as exc:
        return Result(False, display, error=str(exc))

    return Result(
        ok=proc.returncode == 0,
        command=display,
        returncode=proc.returncode,
        stdout=_text(proc.stdout),
        stderr=_text(proc.stderr),
    )


def run_shell(command: str, *, timeout: float = DEFAULT_TIMEOUT) -> Result:
    """Uruchamia polecenie przez ``cmd.exe /c``.

    Uzywane wylacznie dla wbudowanych polecen Windows (``reg``, ``netsh``,
    ``fsutil``, ``powercfg``), ktore same obsluguja cudzyslowy. Nigdy nie
    laczy danych od uzytkownika.
    """

    return run(["cmd.exe", "/d", "/s", "/c", command], timeout=timeout, label=command)


_POWERSHELL: str | None = None


def powershell_exe() -> str:
    """Zwraca sciezke do Windows PowerShell (5.1) - ma modul Defender."""

    global _POWERSHELL
    if _POWERSHELL:
        return _POWERSHELL
    candidates = [
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
        shutil.which("powershell.exe") or "",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            _POWERSHELL = cand
            return cand
    _POWERSHELL = "powershell.exe"
    return _POWERSHELL


def encode_command(script: str) -> str:
    """Koduje skrypt PowerShell do postaci ``-EncodedCommand``."""

    normalized = script.replace("\r\n", "\n")
    preamble = (
        "$ErrorActionPreference='Stop';"
        "$ProgressPreference='SilentlyContinue';"
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        "$OutputEncoding=[System.Text.Encoding]::UTF8;"
    )
    payload = preamble + normalized
    return base64.b64encode(payload.encode("utf-16-le")).decode("ascii")


def run_ps(script: str, *, timeout: float = PS_TIMEOUT, label: str | None = None) -> Result:
    """Uruchamia skrypt PowerShell i zwraca :class:`Result` z surowym stdoutem."""

    argv = [
        powershell_exe(),
        "-NoProfile",
        "-NonInteractive",
        "-NoLogo",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        encode_command(script),
    ]
    result = run(argv, timeout=timeout, label=label or "powershell")
    stderr = clean_stderr(result.stderr)
    # PowerShell 5.1 zwraca kod 0 rowniez wtedy, gdy polecenie w srodku sie
    # wysypalo, wiec o niepowodzeniu decyduje tresc stderr po odfiltrowaniu
    # szumu (rekordy postepu, ostrzezenia o modulach).
    failed = result.returncode != 0 or (bool(stderr) and not _is_ps_noise(stderr))
    return Result(
        ok=not failed,
        command=result.command,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=stderr,
        timed_out=result.timed_out,
        error=result.error,
    )


def run_ps_json(script: str, *, timeout: float = PS_TIMEOUT, label: str | None = None) -> tuple[Any | None, Result]:
    """Uruchamia skrypt PowerShell drukujacy JSON i deserializuje wynik.

    Zwraca pare ``(dane, rezultat)``. Gdy JSON nie da sie sparsowac, ``dane``
    jest ``None``, a ``rezultat.error`` opisuje przyczynę - dzieki temu
    parser nie zgaduje formatu wyjścia (oryginal polegala na substringach
    w zlokalizowanym tekscie ``netsh``, co na polskim Windows zawsze
    dawalo zly wynik).
    """

    import json

    result = run_ps(script, timeout=timeout, label=label)
    raw = result.stdout.strip()
    if not raw:
        return None, result

    # PowerShell drukuje wartosci bool jako "True"/"False" (styl .NET), a nie
    # JSON-owe "true"/"false". Sondy zwracajace pojedyncza wartosc bez
    # ConvertTo-Json konczylyby sie na None i UI pokazywalby "nieznany stan".
    scalar = _parse_scalar(raw)
    if scalar is not _NO_SCALAR:
        return scalar, result

    # PowerShell moze dokleic ostrzezenia przed/po JSON-ie - szukamy zwartego
    # fragmentu zaczynajacego sie od '{' lub '['.
    for opener, closer in (("{", "}"), ("[", "]")):
        start = raw.find(opener)
        if start < 0:
            continue
        end = raw.rfind(closer)
        if end <= start:
            continue
        try:
            return json.loads(raw[start : end + 1]), result
        except json.JSONDecodeError:
            continue

    try:
        return json.loads(raw), result
    except json.JSONDecodeError:
        pass

    return None, Result(
        ok=False,
        command=result.command,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
        error=i18n.t("nie udało się odczytać odpowiedzi JSON"),
    )


class _NoScalar:
    """Wartownik odrozniajacy 'brak skalaru' od poprawnego ``None``."""


_NO_SCALAR = _NoScalar()

_PS_LITERALS = {
    "true": True,
    "false": False,
    "null": None,
    "$true": True,
    "$false": False,
    "yes": True,
    "no": False,
    "unknown": "unknown",
    "missing": "missing",
    "done": "done",
    "started": "started",
}


def _parse_scalar(raw: str) -> Any:
    """Interpretuje jednowartosciowe wyjscie PowerShell (bool, liczba, napis)."""

    text = raw.strip()
    if not text or "\n" in text:
        return _NO_SCALAR
    lowered = text.lower()
    if lowered in _PS_LITERALS:
        return _PS_LITERALS[lowered]
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return _NO_SCALAR
