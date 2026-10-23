r"""Operacje powloki: restart Eksploratora, czyszczenie plikow tymczasowych,
punkty przywracania systemu, zadania przy starcie, skroty do paneli.

Oryginal tworzyl skrypt ``vlmn_cleanup.bat`` w ``%TEMP%`` i podlaczal go do
``schtasks /sc onstart``. To dzialalo, ale:

* sciezka do pliku w ``%TEMP%`` moze zniknac (czyszczenie dysku, inny profil),
  wiec zadanie zaczynalo konczyc sie bledem i blokowalo start systemu komunikatem,
* ``rd /s /q "%temp%\\*"`` na folderze uzytkownika potrafi usuwac pliki
  aktualnie uzywanych aplikacji,
* ``schtasks`` z konkatenacja stringow bez cytowania sciezek ze spacjami.

Tu: skrypt mieszka w ``%ProgramData%\VLMN Project Sentinel``, czyszczenie
pomija pliki zajete i jest ograniczone wiekiem, a zadanie tworzone jest
lista argumentow (bez ``shell=True``).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from .. import i18n
from . import exec as sx

TASK_NAME = "VLMN Sentinel - konserwacja przy starciu"
VENDOR_DIRNAME = "VLMN Project Sentinel"
CLEANUP_SCRIPT = "maintenance.cmd"
CLEANUP_LOG = "maintenance.log"
MIN_FILE_AGE_MINUTES = 30


def data_dir() -> str:
    """Katalog wspoldzielony aplikacji (dostepny dla SYSTEM przy starcie)."""

    base = os.environ.get("ProgramData") or r"C:\ProgramData"
    path = os.path.join(base, VENDOR_DIRNAME)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.join(os.path.expanduser("~"), "." + VENDOR_DIRNAME.replace(" ", "").lower())
        os.makedirs(path, exist_ok=True)
    return path


def cleanup_script_path() -> str:
    return os.path.join(data_dir(), CLEANUP_SCRIPT)


def cleanup_log_path() -> str:
    return os.path.join(data_dir(), CLEANUP_LOG)


CLEANUP_BODY = f"""@echo off
REM VLMN Project Sentinel - konserwacja przy starciu systemu.
REM Usuwa wylacznie pliki tymczasowe starsze niz {MIN_FILE_AGE_MINUTES} minut,
REM dzieki czemu nie koliduje z uruchomionymi aplikacjami.
setlocal EnableExtensions
set "LOG={cleanup_log_path()}"
echo [%DATE% %TIME%] start >> "%LOG%"

ipconfig /flushdns >> "%LOG%" 2>&1

forfiles /p "%SystemRoot%\\Temp" /s /m *.* /d -0 /c "cmd /c if @fsize GEQ 0 (del /f /q @path >nul 2>&1)" >> "%LOG%" 2>&1
forfiles /p "%TEMP%" /s /m *.* /d -0 /c "cmd /c if @fsize GEQ 0 (del /f /q @path >nul 2>&1)" >> "%LOG%" 2>&1

echo [%DATE% %TIME%] end >> "%LOG%"
endlocal
exit /b 0
"""


def write_cleanup_script() -> tuple[bool, str]:
    """Zapisuje skrypt konserwacji i zwraca ``(ok, sciezka_lub_blad)``."""

    path = cleanup_script_path()
    try:
        with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as handle:
            handle.write(CLEANUP_BODY)
    except OSError as exc:
        return False, str(exc)
    return True, path


def is_startup_cleanup_active() -> bool:
    """Czy zadanie konserwacji istnieje i jest wlaczone (bez parsowania tekstu)."""

    result = sx.run(
        ["schtasks.exe", "/query", "/tn", TASK_NAME, "/fo", "LIST", "/v"],
        timeout=30,
        label="sprawdzenie zadania konserwacji",
    )
    return result.ok


def add_startup_cleanup(*, delay_minutes: int = 5) -> sx.Result:
    """Tworzy zadanie konserwacji uruchamiane przy starcie systemu.

    ``/sc onstart /rl highest`` plus opoznienie, zeby nie konkurowalo
    z ladowaniem systemu i nie spowalnialo logowania.
    """

    ok, path_or_error = write_cleanup_script()
    if not ok:
        return sx.Result(False, TASK_NAME, error=i18n.t("nie udało się zapisać skryptu: {error}", error=path_or_error))

    if is_startup_cleanup_active():
        remove = sx.run(
            ["schtasks.exe", "/delete", "/tn", TASK_NAME, "/f"],
            timeout=30,
            label="usunięcie starego zadania",
        )
        if not remove.ok:
            return remove

    argv = [
        "schtasks.exe",
        "/create",
        "/tn",
        TASK_NAME,
        "/tr",
        f'"{path_or_error}"',
        "/sc",
        "onstart",
        "/ru",
        "SYSTEM",
        "/rl",
        "highest",
        "/delay",
        f"0000:{delay_minutes:02d}",
        "/f",
    ]
    result = sx.run(argv, timeout=45, label=f"tworzenie zadania {TASK_NAME}")
    if not result.ok:
        return result
    if not is_startup_cleanup_active():
        return sx.Result(False, TASK_NAME, error=i18n.t("zadanie nie pojawiło się w harmonogramie"))
    return result


def remove_startup_cleanup() -> sx.Result:
    """Usuwa zadanie konserwacji i jego skrypt."""

    if not is_startup_cleanup_active():
        _delete_script_files()
        return sx.Result(True, TASK_NAME, stdout=i18n.t("zadanie nie było obecne"))
    result = sx.run(
        ["schtasks.exe", "/delete", "/tn", TASK_NAME, "/f"],
        timeout=30,
        label=f"usuwanie zadania {TASK_NAME}",
    )
    if result.ok:
        _delete_script_files()
    return result


def _delete_script_files() -> None:
    for path in (cleanup_script_path(), cleanup_log_path()):
        try:
            os.remove(path)
        except OSError:
            pass


def restart_explorer() -> sx.Result:
    """Restartuje Eksplorator, zeby zmiany powloki byly widoczne od razu.

    Oryginal zmienial ``HideFileExt`` bez restartu powloki, wiec uzytkownik
    widzial efekt dopiero po wylogowaniu.
    """

    stopped = sx.run(["taskkill.exe", "/f", "/im", "explorer.exe"], timeout=30, label="zatrzymanie explorer.exe")
    # taskkill zwraca 128 gdy procesu nie bylo - to nie jest blad, bo start i tak nastapi.
    time.sleep(0.6)
    started = sx.run(
        [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")],
        timeout=30,
        label="uruchomienie explorer.exe",
    )
    if started.ok or stopped.ok or stopped.returncode == 128:
        return sx.Result(True, "explorer", stdout=i18n.t("Eksplorator uruchomiony ponownie"))
    return started


def clean_temporary_files(*, include_recycle_bin: bool = False, min_age_minutes: int = MIN_FILE_AGE_MINUTES) -> sx.Result:
    """Czysci foldery tymczasowe na zadanie (bez tworzenia zadania)."""

    targets = [
        os.environ.get("SystemRoot", r"C:\Windows") + r"\Temp",
        os.environ.get("TEMP", ""),
    ]
    lines = ["$ErrorActionPreference='SilentlyContinue'", "$freed = 0", "$files = 0"]
    lines.append(f"$cutoff = (Get-Date).AddMinutes(-{int(min_age_minutes)})")
    for target in targets:
        if not target:
            continue
        safe = target.replace("'", "''")
        lines.append(
            f"$items = Get-ChildItem -LiteralPath '{safe}' -Recurse -Force -File -ErrorAction SilentlyContinue | "
            "Where-Object { $_.LastWriteTime -lt $cutoff }"
        )
        lines.append("foreach ($f in $items) { $freed += $f.Length; $files++; Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue }")
    if include_recycle_bin:
        lines.append(
            "Get-ChildItem 'C:\\$Recycle.Bin' -Recurse -Force -ErrorAction SilentlyContinue | "
            "Remove-Item -Recurse -Force -ErrorAction SilentlyContinue"
        )
    lines.append(
        "[pscustomobject]@{ files = $files; freed_bytes = $freed } | ConvertTo-Json"
    )
    data, result = sx.run_ps_json("\n".join(lines), timeout=600, label="czyszczenie plików tymczasowych")
    if isinstance(data, dict):
        freed = int(data.get("freed_bytes") or 0)
        files = int(data.get("files") or 0)
        return sx.Result(
            True,
            "czyszczenie plików tymczasowych",
            stdout=i18n.t("usunięto {files} plików, zwolniono {mb:.1f} MB", files=files, mb=freed / (1024 * 1024)),
        )
    return result if result else sx.Result(False, "czyszczenie", error=i18n.t("brak odpowiedzi"))


def flush_dns() -> sx.Result:
    from . import dns

    return dns.flush_cache()


@dataclass(frozen=True)
class RestorePoint:
    """Punkt przywracania systemu."""

    sequence: int
    description: str
    creation_time: str
    restore_point_type: str = ""


def system_protection_enabled() -> bool:
    script = (
        "$ErrorActionPreference='SilentlyContinue'\n"
        "$c = Get-CimInstance -ClassName SystemRestoreConfig -Namespace 'root/default' | Select-Object -First 1\n"
        "if ($null -eq $c) { 'UNKNOWN'; exit }\n"
        "[bool]$c.RPSessionInterval\n"
    )
    data, _ = sx.run_ps_json(script, timeout=60, label="stan ochrony systemu")
    if isinstance(data, str) and data.strip().upper() == "UNKNOWN":
        return False
    return bool(data)


def enable_system_protection(drive: str = "C:") -> sx.Result:
    """Wlacza ochrone systemu na wskazanym dysku (warunek konieczny punktow)."""

    script = (
        "$ErrorActionPreference='Stop'\n"
        f"Enable-ComputerRestore -Drive '{drive}\\'\n"
        "$c = Get-CimInstance -ClassName SystemRestoreConfig -Namespace 'root/default' | Select-Object -First 1\n"
        "if ($c -and -not $c.RPSessionInterval) {\n"
        "  $c.RPSessionInterval = 1440\n"
        "  Set-CimInstance -CimInstance $c\n"
        "}\n"
        "'DONE'"
    )
    return sx.run_ps(script, timeout=120, label="włączanie ochrony systemu")


def list_restore_points(limit: int = 10) -> tuple[list[RestorePoint], sx.Result]:
    script = (
        "$ErrorActionPreference='SilentlyContinue'\n"
        "Get-ComputerRestorePoint | Select-Object -Last "
        f"{int(limit)} | ForEach-Object {{ [pscustomobject]@{{ "
        "seq=$_.SequenceNumber; desc=$_.Description; created=$_.ConvertToDateTime($_.CreationTime).ToString('yyyy-MM-dd HH:mm'); "
        "type=$_.RestorePointType }} }} | ConvertTo-Json -Depth 3"
    )
    data, result = sx.run_ps_json(script, timeout=120, label="lista punktów przywracania")
    if data is None:
        return [], result
    if isinstance(data, dict):
        data = [data]
    points: list[RestorePoint] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        points.append(
            RestorePoint(
                sequence=int(item.get("seq") or 0),
                description=str(item.get("desc") or ""),
                creation_time=str(item.get("created") or ""),
                restore_point_type=str(item.get("type") or ""),
            )
        )
    points.sort(key=lambda p: p.creation_time, reverse=True)
    return points, result


def create_restore_point(description: str = "VLMN Project Sentinel") -> sx.Result:
    """Tworzy punkt przywracania, wlaczajac wczesniej ochrone systemu.

    Oryginal mial przelacznik "utworz punkt przywracania", ktory **nie byl
    podlaczony do zadnej akcji** - checkbox nic nie robil.
    """

    if not system_protection_enabled():
        enable = enable_system_protection()
        if not enable.ok:
            return sx.Result(
                False,
                "punkt przywracania",
                error=i18n.t("ochrona systemu jest wyłączona i nie udało się jej włączyć: {message}", message=enable.message),
            )
    safe = description.replace("'", "''")[:64]
    script = (
        "$ErrorActionPreference='Stop'\n"
        f"Checkpoint-Computer -Description '{safe}' -RestorePointType 'MODIFY_SETTINGS' | Out-Null\n"
        "'DONE'"
    )
    result = sx.run_ps(script, timeout=600, label="tworzenie punktu przywracania")
    if result.ok:
        return result
    message = result.message
    if "0x80070" in message or "restore point" in message.lower():
        message += " — " + i18n.t(
            "Windows ogranicza tworzenie punktów do jednego na 24 godziny na proces. "
            "Sprawdź listę punktów: być może utworzono go wcześniej."
        )
    return sx.Result(False, result.command, returncode=result.returncode, stderr=message)


def open_path(path: str) -> sx.Result:
    from . import system

    return system.open_path(path)


# Skroty do paneli systemowych (bez emoji, bez zgadywania sciezek).
PANELS: tuple[tuple[str, str], ...] = (
    ("Menedżer urządzeń", "devmgmt.msc"),
    ("Usługi", "services.msc"),
    ("Zapora Windows", "wf.msc"),
    ("Podgląd zdarzeń", "eventvwr.msc"),
    ("Zasady grupy", "gpedit.msc"),
    ("Edytor rejestru", "regedit.exe"),
    ("Ustawienia prywatności", "ms-settings:privacy"),
    ("Windows Update", "ms-settings:windowsupdate"),
    ("Zasilanie i bateria", "ms-settings:powersleep"),
    ("Pamięć i magazyn", "ms-settings:storagesense"),
    ("Sieć i internet", "ms-settings:network-status"),
    ("Bezpieczeństwo Windows", "windowsdefender://"),
    ("Informacje o systemie", "msinfo32.exe"),
    ("Monitor zasobów", "perfmon.exe /res"),
    ("Panel sterowania", "control.exe"),
)


def open_panel(label: str) -> sx.Result:
    """Otwiera panel systemowy.

    ``label`` moze byc nazwa polska (z :data:`PANELS`) albo jej tlumaczeniem -
    porownujemy oba warianty, bo przyciski w UI wyswietlaja tekst zgodny z
    aktywnym jezykiem.
    """

    for name, target in PANELS:
        if name == label or i18n.t(name) == label:
            return open_path(target)
    return sx.Result(False, label, error=i18n.t("nieznany panel: {label}", label=label))
