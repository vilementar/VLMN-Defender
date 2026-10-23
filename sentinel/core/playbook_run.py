r"""Wykonawca akcji playbooka.

Każda akcja jest mapowana na konkretne wywołanie systemowe. Wszystkie idą przez
:mod:`sentinel.core.exec`, więc bez ``shell=True`` z konkatenacją danych
użytkownika, z limitami czasu i bez migających okien konsoli.

**Tryb ``dry_run``** jest kluczowy: instalator zmienia stan żywego systemu
(wyłącza usługi, usuwa pliki i klucze rejestru), więc przed rzeczywistym
uruchomieniem użytkownik może przejrzeć dokładnie, co zostanie wykonane.
W tym trybie żadna akcja nie dotyka systemu — zwracany jest tylko opis.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import tempfile
import winreg
from dataclasses import dataclass, field
from typing import Callable

from .. import i18n
from . import exec as sx
from . import registry
from .playbook import SERVICE_STARTUP, PlaybookAction

HIVES = {
    "HKLM": registry.HKLM,
    "HKEY_LOCAL_MACHINE": registry.HKLM,
    "HKCU": registry.HKCU,
    "HKEY_CURRENT_USER": registry.HKCU,
    "HKU": registry.HKU,
    "HKEY_USERS": registry.HKU,
    "HKCR": winreg.HKEY_CLASSES_ROOT,
    "HKEY_CLASSES_ROOT": winreg.HKEY_CLASSES_ROOT,
    "HKCC": winreg.HKEY_CURRENT_CONFIG,
    "HKEY_CURRENT_CONFIG": winreg.HKEY_CURRENT_CONFIG,
}

REG_TYPE_VALUES = {
    "REG_SZ": registry.REG_SZ,
    "REG_EXPAND_SZ": registry.REG_EXPAND_SZ,
    "REG_DWORD": registry.REG_DWORD,
    "REG_QWORD": registry.REG_QWORD,
    "REG_MULTI_SZ": registry.REG_MULTI_SZ,
    "REG_BINARY": registry.REG_BINARY,
}

# Typy wartości, które można zapisać przez ``reg.exe`` w fallbacku
# TrustedInstaller.  Wartości binarne i wielociągowe wymagają innego
# kodowania argumentów, więc ich nie obsługujemy w ten sposób.
REG_TI_TYPES = ("REG_DWORD", "REG_QWORD", "REG_SZ", "REG_EXPAND_SZ")

# Kanoniczne nazwy gałęzi dla ``reg.exe`` (przyjmuje ``HKLM``, nie ``HKLM:``).
REG_HIVES = {
    "HKLM": "HKLM",
    "HKEY_LOCAL_MACHINE": "HKLM",
    "HKCU": "HKCU",
    "HKEY_CURRENT_USER": "HKCU",
    "HKU": "HKU",
    "HKEY_USERS": "HKU",
    "HKCR": "HKCR",
    "HKEY_CLASSES_ROOT": "HKCR",
}

# Rozszerzenie ścieżek w stylu ``HKLM:\SOFTWARE\...`` i ``Registry::HKEY_USERS``.
_PREFIXES = ("Registry::", "Microsoft.PowerShell.Core\\Registry::")


@dataclass
class StepResult:
    """Wynik pojedynczej akcji."""

    action: PlaybookAction
    ok: bool
    detail: str = ""
    skipped: bool = False
    dry_run: bool = False


@dataclass
class RunReport:
    """Podsumowanie wykonania instalatora."""

    total: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    steps: list[StepResult] = field(default_factory=list)
    dry_run: bool = False
    cancelled: bool = False
    cancelled_by_user: bool = False
    aborted_by_failure: bool = False
    restart_required: bool = False

    @property
    def ok(self) -> bool:
        return not self.failed

    def summary(self) -> str:
        mode = i18n.t("[podgląd] ") if self.dry_run else ""
        if self.cancelled:
            if self.aborted_by_failure:
                return mode + i18n.t(
                    "przerwano z powodu błędu po {done} z {total} akcji",
                    done=len(self.steps),
                    total=self.total,
                )
            return mode + i18n.t(
                "przerwano po {done} z {total} akcji", done=len(self.steps), total=self.total
            )
        return mode + i18n.t(
            "akcje: {ok} wykonane, {failed} z błędem, {skipped} pominięte (z {total})",
            ok=self.succeeded,
            failed=self.failed,
            skipped=self.skipped,
            total=self.total,
        )


class PlaybookRunner:
    """Wykonuje listę akcji playbooka, raportując postęp."""

    def __init__(
        self,
        executables_dir: str,
        *,
        dry_run: bool = False,
        progress: Callable[[int, int, str], None] | None = None,
        status: Callable[[str], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> None:
        self.executables_dir = os.path.abspath(executables_dir)
        self.dry_run = dry_run
        self._progress = progress
        self._status = status
        self._should_cancel = should_cancel or (lambda: False)

    # ------------------------------------------------------------------ #

    def run(self, actions: list[PlaybookAction]) -> RunReport:
        report = RunReport(total=len(actions), dry_run=self.dry_run)
        for index, action in enumerate(actions, start=1):
            if self._should_cancel():
                report.cancelled = True
                report.cancelled_by_user = True
                break

            if action.tag == "writeStatus":
                message = str(action.fields.get("status") or "")
                if self._status:
                    self._status(i18n.t(message) if message else "")
                continue

            if self._progress:
                self._progress(index, len(actions), action.description)

            result = self._execute(action)
            # ``errorAction: Ignore`` w playbooku oznacza, że porażka tej
            # akcji jest spodziewana i nie powinna zatrzymywać ani zaśmiecać
            # raportu czerwonym błędem (np. ``sc stop`` nieistniejącej usługi).
            # Wcześniej każdy ``not result.ok`` trafiał do ``failed``.
            if not result.ok and action.error_action.lower() == "ignore":
                result.skipped = True
            report.steps.append(result)
            if result.skipped:
                report.skipped += 1
            elif result.ok:
                report.succeeded += 1
            else:
                report.failed += 1
                if action.error_action.lower() == "fail":
                    report.cancelled = True
                    report.aborted_by_failure = True
                    break
        return report

    # ------------------------------------------------------------------ #
    # Wykonanie pojedynczej akcji
    # ------------------------------------------------------------------ #

    def _execute(self, action: PlaybookAction) -> StepResult:
        handler = getattr(self, f"_do_{action.tag}", None)
        if handler is None:
            return StepResult(action, False, i18n.t("nieobsługiwany typ akcji: {tag}", tag=action.tag))
        try:
            return handler(action)
        except Exception as exc:  # pragma: no cover - obrona przed crashem wątku
            return StepResult(action, False, f"{type(exc).__name__}: {exc}")

    # --- rejestr ---

    def _split_registry_path(self, path: str) -> tuple[int | None, str]:
        text = str(path).strip()
        for prefix in _PREFIXES:
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix) :]
                break
        text = text.rstrip("\\").replace("/", "\\")
        head, _, rest = text.partition("\\")
        return HIVES.get(head.upper().rstrip(":")), rest

    def _do_registryValue(self, action: PlaybookAction) -> StepResult:
        path = str(action.fields.get("path") or "")
        name = str(action.fields.get("value") or "")
        operation = str(action.fields.get("operation") or "set").lower()

        hive, subkey = self._split_registry_path(path)
        if hive is None:
            return StepResult(action, False, i18n.t("nieznany klucz główny: {path}", path=path))

        if operation == "delete":
            if self.dry_run:
                return StepResult(action, True, f"delete {path}\\{name}", dry_run=True)
            ok = registry.delete_value(hive, subkey, name)
            return StepResult(action, ok, "" if ok else i18n.t("brak uprawnień do usunięcia wartości"))

        raw_type = str(action.fields.get("type") or "REG_SZ").upper()
        vtype = REG_TYPE_VALUES.get(raw_type, registry.REG_SZ)
        data = self._coerce(action.fields.get("data", ""), vtype)

        if self.dry_run:
            return StepResult(action, True, f"set {path}\\{name} = {data!r} ({raw_type})", dry_run=True)

        ok = registry.write(hive, subkey, name, data, vtype)
        if not ok:
            # Część kluczy (WTDS, Defender, Diagnostics\Performance) jest
            # własnością TrustedInstaller albo chroni je Tamper Protection —
            # administrator dostaje wtedy odmowę.  Zamiast przerywać całą
            # instalację (55 etapów), ponawiamy zapis przez MinSudo jako
            # TrustedInstaller, a gdy i to się nie uda, pomijamy akcję.
            detail = _registry_write_error(path)
            if self._ti_registry_write(action, path, name, raw_type, data):
                return StepResult(
                    action, True, f"{path}\\{name} = {data!r} (TrustedInstaller)"
                )
            # Pojedyncza odrzucona zmiana nie może blokować pozostałych
            # akcji (usługi, zaplanowane zadania, ustawienia użytkownika).
            # UI jasno raportuje ten element jako pominięty.
            return StepResult(action, False, detail, skipped=True)
        actual = registry.read(hive, subkey, name, None)
        if not _same_value(actual, data):
            return StepResult(
                action,
                False,
                i18n.t(
                    "zapisano, ale odczyt zwraca {actual} (oczekiwano {expected})",
                    actual=repr(actual),
                    expected=repr(data),
                ),
            )
        return StepResult(action, True, f"{path}\\{name} = {data!r}")

    def _ti_registry_write(
        self, action: PlaybookAction, path: str, name: str, raw_type: str, data: object
    ) -> bool:
        """Ponawia zapis wartości jako TrustedInstaller i weryfikuje odczytem."""

        if self.dry_run:
            return False
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        reg_exe = os.path.join(system_root, "System32", "reg.exe")
        argv = [
            reg_exe,
            "add",
            _reg_exe_path(path),
            "/v",
            name,
            "/t",
            raw_type,
            "/d",
            str(data),
            "/f",
        ]
        result = self._run_as_trusted_installer(action, argv, self.executables_dir)
        if not result.ok:
            return False
        hive, subkey = self._split_registry_path(path)
        if hive is None:
            return False
        return _same_value(registry.read(hive, subkey, name, None), data)

    def _do_registryKey(self, action: PlaybookAction) -> StepResult:
        path = str(action.fields.get("path") or "")
        operation = str(action.fields.get("operation") or "").lower()
        hive, subkey = self._split_registry_path(path)
        if hive is None:
            return StepResult(action, False, i18n.t("nieznany klucz główny: {path}", path=path))
        if operation == "delete":
            if self.dry_run:
                return StepResult(action, True, f"delete key {path}", dry_run=True)
            ok = registry.delete_key(hive, subkey)
            return StepResult(action, ok, "" if ok else i18n.t("nie udało się usunąć klucza"))

        # Brak ``operation`` (albo ``create``) oznacza utworzenie klucza —
        # to domyślne zachowanie formatu playbooka. Wcześniejsza wersja
        # pomijała takie akcje jako „nieobsługiwane", przez co dwa klucze
        # ``HKCR\.ps1\OpenWithProgids`` nie były tworzone.
        if operation and operation != "create":
            return StepResult(action, True, i18n.t("pominięto: operacja nieobsługiwana"), skipped=True)
        if self.dry_run:
            return StepResult(action, True, f"create key {path}", dry_run=True)
        ok = registry.create_key(hive, subkey)
        return StepResult(action, ok, "" if ok else i18n.t("nie udało się utworzyć klucza"))

    @staticmethod
    def _coerce(data: object, vtype: int) -> object:
        """Dopasowuje typ danych do deklarowanego typu wartości rejestru."""

        if vtype == registry.REG_DWORD:
            try:
                return int(str(data).strip(), 0)
            except (TypeError, ValueError):
                return 0
        if vtype == registry.REG_QWORD:
            try:
                return int(str(data).strip(), 0)
            except (TypeError, ValueError):
                return 0
        if vtype == registry.REG_MULTI_SZ:
            text = str(data)
            return [part for part in re.split(r"[\r\n]+", text) if part]
        if vtype == registry.REG_BINARY:
            text = str(data).strip()
            try:
                return bytes.fromhex(text.replace(" ", ""))
            except ValueError:
                return text.encode()
        return str(data)

    # --- usługi ---

    def _do_service(self, action: PlaybookAction) -> StepResult:
        name = str(action.fields.get("name") or "")
        operation = str(action.fields.get("operation") or "change").lower()
        if not name:
            return StepResult(action, False, i18n.t("brak nazwy usługi"))

        if operation == "delete":
            if self.dry_run:
                return StepResult(action, True, f"sc delete {name}", dry_run=True)
            result = sx.run(["sc.exe", "delete", name], timeout=60, label=f"sc delete {name}")
            if result.ok or result.returncode == 1060:  # 1060 = usługa nie istnieje
                return StepResult(action, True, result.stdout or "ok")
            return StepResult(action, False, result.message)

        startup = action.fields.get("startup")
        try:
            startup_value = SERVICE_STARTUP.get(int(startup), "demand")
        except (TypeError, ValueError):
            startup_value = "demand"

        if self.dry_run:
            return StepResult(action, True, f"sc config {name} start= {startup_value}", dry_run=True)

        # ``start=`` i wartość muszą być osobnymi argumentami: ``sc.exe``
        # sam składa je w ``start= disabled`` i odrzuca wersję w cudzysłowie
        # („Invalid start= field") — tak padła instalacja na
        # ``dmwappushservice``.  ``subprocess.list2cmdline`` cytuje każdy
        # argument ze spacją, więc pojedynczy token ``"start= disabled"``
        # trafiał do sc.exe jako jeden parametr.
        config = sx.run(
            ["sc.exe", "config", name, "start=", startup_value],
            timeout=60,
            label=f"sc config {name} start= {startup_value}",
        )
        # 1060 = usługa nie istnieje, 1072 = usługa oznaczona do usunięcia —
        # dla playbooka debloatującego to normalny stan, nie błąd.  Pojedyncza
        # zablokowana usługa (np. przez Tamper Protection) jest pomijana,
        # a nie przerywa całej instalacji.
        if not config.ok and config.returncode not in (1060, 1072):
            return StepResult(action, False, config.message, skipped=True)

        if startup_value == "disabled":
            stop = sx.run(["sc.exe", "stop", name], timeout=60, label=f"sc stop {name}")
            # 1062 = już zatrzymana; to nie błąd.
            if not stop.ok and stop.returncode not in (1060, 1062):
                return StepResult(action, True, i18n.t("tryb startu ustawiony; zatrzymanie: {msg}", msg=stop.message))
        return StepResult(action, True, f"{name} start={startup_value}")

    # --- procesy ---

    def _do_taskKill(self, action: PlaybookAction) -> StepResult:
        name = str(action.fields.get("name") or "")
        path_contains = str(action.fields.get("pathContains") or "")
        if not name:
            return StepResult(action, False, i18n.t("brak nazwy procesu"))
        argv = ["taskkill.exe", "/f", "/im", f"{name}.exe" if not name.lower().endswith(".exe") else name]
        label = " ".join(argv)
        if path_contains:
            label += f" (ścieżka zawiera {path_contains})"
        if self.dry_run:
            return StepResult(action, True, label, dry_run=True)
        result = sx.run(argv, timeout=60, label=label)
        if result.ok or result.returncode == 128:  # 128 = procesu nie było
            return StepResult(action, True, result.stdout.strip() or i18n.t("proces nie działał"))
        return StepResult(action, True, result.message, skipped=True)

    def _do_run(self, action: PlaybookAction) -> StepResult:
        exe = str(action.fields.get("exe") or "")
        if not exe:
            return StepResult(action, False, i18n.t("brak programu do uruchomienia"))
        exe_path = self._resolve_exe(exe, _as_bool(action.fields.get("exeDir")))
        args = _split_args(str(action.fields.get("args") or ""))
        argv = [exe_path, *args]

        if not os.path.isfile(exe_path):
            # Program systemowy (explorer.exe, bcdedit.exe, rundll32.exe…) —
            # szukamy w PATH zamiast zgłaszać błąd.
            resolved = _which(os.path.basename(exe_path))
            if resolved:
                argv[0] = resolved
            else:
                return StepResult(action, False, i18n.t("nie znaleziono programu: {exe}", exe=exe))

        if self.dry_run:
            return StepResult(action, True, subprocess.list2cmdline(argv), dry_run=True)

        # ``runas`` is part of the playbook contract too.  Previously !run
        # silently ignored ``runas: trustedInstaller`` and started MinSudo
        # itself as a normal process, which caused the Defender service and
        # registry operations to fail with exit code 1/Access denied.
        if action.runas == "trustedInstaller":
            return self._run_as_trusted_installer(action, argv, os.path.dirname(argv[0]) or None)

        result = sx.run(argv, timeout=900, cwd=os.path.dirname(argv[0]) or None, label=subprocess.list2cmdline(argv))
        if action.wait is False:
            return StepResult(action, True, i18n.t("uruchomiono (bez oczekiwania)"))
        return StepResult(action, result.ok, result.message)

    def _do_cmd(self, action: PlaybookAction) -> StepResult:
        command = str(action.fields.get("command") or "")
        if not command:
            return StepResult(action, False, i18n.t("brak polecenia"))
        cwd = self.executables_dir if _as_bool(action.fields.get("exeDir")) else None

        if action.runas == "trustedInstaller" and not self.dry_run:
            return self._run_as_trusted_installer(action, ["cmd.exe", "/d", "/c", command], cwd)
        if self.dry_run:
            prefix = "TI: " if action.runas == "trustedInstaller" else ""
            return StepResult(action, True, f"{prefix}cmd /c {command}", dry_run=True)
        result = sx.run(["cmd.exe", "/d", "/c", command], timeout=900, cwd=cwd, label=command)
        return StepResult(action, result.ok, result.message)

    def _do_powerShell(self, action: PlaybookAction) -> StepResult:
        script = str(action.fields.get("command") or "")
        if not script:
            return StepResult(action, False, i18n.t("brak skryptu"))
        use_exe_dir = _as_bool(action.fields.get("exeDir"))

        # Polecenie może być wywołaniem skryptu z katalogu Executables.
        invoked = _resolve_script_invocation(script, self.executables_dir) if use_exe_dir else None

        if self.dry_run:
            # ``invoked`` to pelne argv [powershell.exe, ..., -File, skrypt, args...],
            # wiec pokazujemy elementy po ``-File``, a nie sama sciezke interpretera.
            if invoked:
                znacznik = invoked.index("-File") if "-File" in invoked else len(invoked) - 1
                shown = subprocess.list2cmdline(invoked[znacznik + 1 :]) or invoked[-1]
            else:
                shown = " ".join(script.split())[:120]
            prefix = "TI: " if action.runas == "trustedInstaller" else ""
            return StepResult(action, True, f"{prefix}powershell {shown}", dry_run=True)

        if invoked:
            argv = list(invoked)
            if action.runas == "trustedInstaller":
                return self._run_as_trusted_installer(action, argv, self.executables_dir)
            result = sx.run(argv, timeout=1800, cwd=self.executables_dir, label=" ".join(argv))
            return StepResult(action, result.ok, result.message)

        if action.runas == "trustedInstaller":
            return self._run_ps_as_trusted_installer(action, script)

        result = sx.run_ps(script, timeout=1800, label=action.description)
        return StepResult(action, result.ok, result.message)

    # --- pliki ---

    def _do_file(self, action: PlaybookAction) -> StepResult:
        path = os.path.expandvars(str(action.fields.get("path") or ""))
        if not path:
            return StepResult(action, False, i18n.t("brak ścieżki"))
        operation = str(action.fields.get("operation") or "delete").lower()
        if operation not in ("delete", "remove"):
            return StepResult(action, True, i18n.t("pominięto: operacja nieobsługiwana"), skipped=True)
        if self.dry_run:
            return StepResult(action, True, f"delete {path}", dry_run=True)
        if not os.path.exists(path):
            return StepResult(action, True, i18n.t("ścieżka już nie istnieje"), skipped=True)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                _remove_tree(path)
            else:
                os.remove(path)
        except OSError as exc:
            return StepResult(action, False, str(exc))
        return StepResult(action, True, f"usunięto {path}")

    def _do_appx(self, action: PlaybookAction) -> StepResult:
        operation = str(action.fields.get("operation") or "").lower()
        name = str(action.fields.get("name") or "")
        if operation != "clearcache":
            return StepResult(action, True, i18n.t("pominięto: operacja nieobsługiwana"), skipped=True)
        if self.dry_run:
            return StepResult(action, True, f"appx clearCache {name}", dry_run=True)
        script = (
            "$ErrorActionPreference='SilentlyContinue'\n"
            f"Get-AppxPackage -Name '{name}' | ForEach-Object {{ "
            "Remove-Item -Path (Join-Path $_.InstallLocation 'AppxManifest.xml') -ErrorAction SilentlyContinue }}\n"
            "'DONE'"
        )
        result = sx.run_ps(script, timeout=300, label=f"appx clearCache {name}")
        return StepResult(action, result.ok, result.message)

    # --- TrustedInstaller ---

    def _run_as_trusted_installer(
        self, action: PlaybookAction, argv: list[str], cwd: str | None
    ) -> StepResult:
        """Uruchamia polecenie jako TrustedInstaller przez ``MinSudo.exe``."""

        sudo = os.path.join(self.executables_dir, "MinSudo.exe")
        if not os.path.isfile(sudo):
            return StepResult(
                action, False, i18n.t("brak MinSudo.exe w katalogu Executables — pominięto akcję"), skipped=True
            )
        full = [sudo, "--TrustedInstaller", "--NoLogo", *argv]
        result = sx.run(full, timeout=900, cwd=cwd, label=subprocess.list2cmdline(full))
        return StepResult(action, result.ok, result.message)

    def _run_ps_as_trusted_installer(self, action: PlaybookAction, script: str) -> StepResult:
        """Zapisuje skrypt do pliku tymczasowego i uruchamia go jako TI."""

        sudo = os.path.join(self.executables_dir, "MinSudo.exe")
        if not os.path.isfile(sudo):
            return StepResult(
                action, False, i18n.t("brak MinSudo.exe w katalogu Executables — pominięto akcję"), skipped=True
            )
        handle, path = tempfile.mkstemp(prefix="sentinel-ti-", suffix=".ps1")
        try:
            # ``utf-8-sig`` dodaje BOM — Windows PowerShell 5.1 bez niego
            # odczytuje plik jako ANSI i psuje polskie znaki w komunikatach.
            with os.fdopen(handle, "w", encoding="utf-8-sig") as stream:
                stream.write(script)
            full = [
                sudo,
                "--TrustedInstaller",
                "--NoLogo",
                sx.powershell_exe(),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                path,
            ]
            # Skrypty playbooka używają ścieżek względnych (``.\DefenderOFF.ps1``),
            # więc proces musi startować z katalogu Executables.  Bez ``cwd``
            # MinSudo/powershell dziedziczyły katalog aplikacji i akcje
            # kończyły się kodem wyjścia 1.
            result = sx.run(
                full,
                timeout=1800,
                cwd=self.executables_dir,
                label="powershell (TrustedInstaller)",
            )
            return StepResult(action, result.ok, result.message)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    # --- pomocnicze ---

    def _resolve_exe(self, exe: str, exe_dir: bool) -> str:
        if os.path.isabs(exe):
            return os.path.expandvars(exe)
        if exe_dir:
            return os.path.join(self.executables_dir, exe)
        return exe


# --------------------------------------------------------------------------- #
# Pomocnicze
# --------------------------------------------------------------------------- #


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "yes", "1", "on")


def _split_args(text: str) -> list[str]:
    r"""Dzieli argumenty z poszanowaniem cudzysłowów, **bez** obsługi backslashy.

    ``shlex.split(posix=True)`` traktowałby backslash jako znak ucieczki i
    pociąłby ścieżki Windows (``HKLM\\SOFTWARE`` → ``HKLMSOFTWARE``), dlatego
    używamy ``posix=False`` i zdejmujemy cudzysłowy ręcznie.
    """

    if not text.strip():
        return []
    tokens = shlex.split(text, posix=False)
    cleaned: list[str] = []
    for token in tokens:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
            token = token[1:-1]
        cleaned.append(token)
    return cleaned


def _which(name: str) -> str | None:
    """Znajduje program w PATH albo w katalogach systemowych."""

    found = sx.shutil.which(name)
    if found:
        return found
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    for candidate in (
        os.path.join(system_root, "System32", name),
        os.path.join(system_root, "Sysnative", name),
        os.path.join(system_root, name),
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _reg_exe_path(path: str) -> str:
    """Zamienia ścieżkę rejestru z formatu playbooka na format ``reg.exe``.

    Playbook używa ``HKLM\\SOFTWARE\\...`` albo ``HKLM:\\SOFTWARE\\...``;
    ``reg.exe`` oczekuje skróconej nazwy gałęzi bez dwukropka.  Nieznana
    gałąź jest zwracana bez zmian — ``reg.exe`` zgłosi wtedy własny błąd.
    """

    text = str(path).strip()
    for prefix in _PREFIXES:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix) :]
            break
    text = text.replace("/", "\\")
    head, separator, rest = text.partition("\\")
    canonical = REG_HIVES.get(head.upper().rstrip(":"))
    if canonical is None:
        return text
    return canonical + separator + rest


def _resolve_script_invocation(command: str, executables_dir: str) -> list[str] | None:
    r"""Rozpoznaje ``.\Skrypt.ps1 -Argument`` i zwraca argv do uruchomienia."""

    text = command.strip()
    match = re.match(r"^\.\s*\\?\s*(?P<file>[^\s]+\.ps1)(?P<rest>.*)$", text, re.I)
    if not match:
        return None
    script = os.path.join(executables_dir, match.group("file"))
    if not os.path.isfile(script):
        return None
    argv = [
        sx.powershell_exe(),
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        script,
        *_split_args(match.group("rest")),
    ]
    return argv


def _remove_tree(path: str) -> None:
    """Usuwa katalog, zdejmując atrybut tylko-do-odczytu z plików."""

    import shutil
    import stat

    def on_error(function, target, _exc_info):
        try:
            os.chmod(target, stat.S_IWRITE)
            function(target)
        except OSError:
            raise

    shutil.rmtree(path, onexc=on_error)


def _same_value(actual: object, expected: object) -> bool:
    """Porównuje wartość rejestru odporne na różnice typów."""

    if actual == expected:
        return True
    if isinstance(expected, int) and isinstance(actual, str):
        try:
            return int(actual, 0) == expected
        except ValueError:
            return False
    if isinstance(actual, int) and isinstance(expected, str):
        try:
            return actual == int(expected, 0)
        except ValueError:
            return False
    if isinstance(expected, list) and isinstance(actual, str):
        return [expected] == [actual]
    return str(actual).strip().lower() == str(expected).strip().lower()


def _registry_write_error(path: str) -> str:
    """Human-readable reason for protected registry writes.

    WTDS and Defender keys are commonly blocked by Windows Defender Tamper
    Protection.  The operation must still be reported as failed (so the
    summary is truthful), but the user should know how to unblock it.
    """

    lowered = path.lower()
    if "windows\\currentversion\\wtds" in lowered or "windows defender" in lowered:
        return i18n.t(
            "brak uprawnień do zapisu — Ochrona przed modyfikacją (Tamper Protection) "
            "lub aktywny antywirus blokuje tę zmianę. Wyłącz ją tymczasowo w "
            "Zabezpieczeniach Windows i uruchom instalację ponownie."
        )
    return i18n.t("brak uprawnień do zapisu — uruchom aplikację jako administrator")


import re  # noqa: E402  (używane w _coerce i _resolve_script_invocation)
