r"""Ustawienia aplikacji i dziennik operacji (trwale, w profilu uzytkownika).

Oryginal nie zapisywal niczego - kazde uruchomienie zaczynalo od zera,
a stan przelacznikow byl odczytywany z systemu wolnymi wywolaniami
powershell.exe (siedem osobnych procesow przy starcie).

Tu: ustawienia i historia zmian trafiaja do ``%APPDATA%\VLMN Project Sentinel``
w formacie JSON z atomowym zapisem (plik tymczasowy + podmiana), zeby przerwanie
zapisu nie uszkodzilo danych.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from typing import Any

APP_DIRNAME = "VLMN Project Sentinel"
SETTINGS_FILE = "settings.json"
LOG_FILE = "history.jsonl"
SCHEMA_VERSION = 2
MAX_LOG_ENTRIES = 2000


def config_dir() -> str:
    """Katalog ustawien w profilu uzytkownika."""

    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_DIRNAME)
    os.makedirs(path, exist_ok=True)
    return path


def settings_path() -> str:
    return os.path.join(config_dir(), SETTINGS_FILE)


def log_path() -> str:
    return os.path.join(config_dir(), LOG_FILE)


@dataclass
class Settings:
    """Preferencje interfejsu i ostatnio wybrane opcje."""

    schema_version: int = SCHEMA_VERSION
    dns_provider: str = "adguard_default"
    dns_encryption: str = "doh"
    dns_use_ipv6: bool = True
    dns_validate: bool = True
    #: Zmieniaj DNS tylko na karcie z trasą domyślną. Ustawianie resolvera na
    #: kartach zapasowych (Wi-Fi obok kabla, VPN, drugi Ethernet) było jedną
    #: z przyczyn „AdGuard psuje internet".
    dns_primary_only: bool = True
    theme: str = "dark"
    accent: str = "#4fc3f7"
    window_width: int = 1180
    window_height: int = 840
    maximized: bool = False
    last_tab: str = "dashboard"
    show_risky: bool = True
    create_restore_point_before_bulk: bool = True
    auto_refresh_on_start: bool = True
    log_to_file: bool = True
    confirm_bulk_changes: bool = True
    # --- konfigurator instalatora (zakładka priorytetowa) ---
    # Wybór opcji playbooka, katalog źródłowy i docelowy eksportu.
    installer_selection: dict[str, object] = field(default_factory=dict)
    installer_source: str = ""
    installer_target: str = ""

    # Ostatnio znane stany opcji - pozwalaja pokazac UI natychmiast,
    # a dopiero potem odswiezyc dane z systemu.
    last_states: dict[str, str] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


def load() -> Settings:
    """Wczytuje ustawienia; przy bledzie lub starszym schemacie zwraca domyslne."""

    path = settings_path()
    if not os.path.isfile(path):
        return Settings()
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return Settings()
    if not isinstance(raw, dict):
        return Settings()

    defaults = Settings()
    known = {f for f in defaults.__dict__}
    kwargs: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in known or key == "schema_version":
            continue
        expected = getattr(defaults, key)
        if isinstance(expected, dict) and isinstance(value, dict):
            # ``installer_selection`` przechowuje listy (strony z polami wyboru),
            # wiec nie mozna tu spłaszczac wartosci do napisow.
            if key == "installer_selection":
                kwargs[key] = {
                    str(k): (list(v) if isinstance(v, (list, tuple)) else str(v))
                    for k, v in value.items()
                }
            else:
                kwargs[key] = {str(k): str(v) for k, v in value.items()}
        elif isinstance(expected, bool) and isinstance(value, bool):
            kwargs[key] = value
        elif isinstance(expected, int) and not isinstance(value, bool) and isinstance(value, int):
            kwargs[key] = value
        elif isinstance(expected, str) and isinstance(value, str):
            kwargs[key] = value
    try:
        return Settings(**kwargs)
    except TypeError:
        return defaults


def save(settings: Settings) -> bool:
    """Zapisuje ustawienia atomowo (plik tymczasowy + podmiana).

    Uwaga na kolejnosc: ``os.replace`` musi byc wywolane PO zamknieciu pliku
    tymczasowego. Wczesniejsza wersja robila to wewnatrz bloku ``with``, gdzie
    na Windows plik byl jeszcze otwarty - podmiana konczyla sie bledem
    ``PermissionError`` i ustawienia nigdy nie byly zapisywane.
    """

    settings.schema_version = SCHEMA_VERSION
    path = settings_path()
    directory = os.path.dirname(path)
    tmp_path = ""
    try:
        payload = settings.to_json()
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=directory, prefix=".settings-", suffix=".tmp", delete=False
        ) as handle:
            tmp_path = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        return True
    except OSError:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def prune_temp_files() -> int:
    """Usuwa osierocone pliki tymczasowe zapisu ustawien.

    ``save()`` tworzy plik ``.settings-*.tmp`` i podmienia go przez
    ``os.replace``. Po awarii procesu (albo wymuszonym zamknieciu) plik
    tymczasowy zostaje w katalogu ustawien na zawsze — nikt go juz nie
    odczyta. Sprzatanie jest bezpieczne, bo aplikacja dziala w jednej
    instancji, wiec zaden zapis nie jest w tym momencie w toku.
    """

    directory = config_dir()
    try:
        names = os.listdir(directory)
    except OSError:
        return 0

    removed = 0
    for name in names:
        if not (name.startswith(".settings-") and name.endswith(".tmp")):
            continue
        try:
            os.remove(os.path.join(directory, name))
            removed += 1
        except OSError:
            continue
    return removed


@dataclass(frozen=True)
class LogEntry:
    """Jeden wpis historii zmian."""

    timestamp: float
    option_id: str
    title: str
    enabled: bool | None
    ok: bool
    detail: str

    def when(self) -> str:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.timestamp))


def append_log(entry: LogEntry) -> bool:
    """Dopisuje wpis do historii (plik JSONL - jeden wpis w linii)."""

    path = log_path()
    payload = {
        "ts": entry.timestamp,
        "option": entry.option_id,
        "title": entry.title,
        "enabled": entry.enabled,
        "ok": entry.ok,
        "detail": entry.detail,
    }
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except OSError:
        return False
    return True


def read_log(limit: int = 200) -> list[LogEntry]:
    """Zwraca ostatnie wpisy historii, najnowsze pierwsze."""

    path = log_path()
    if not os.path.isfile(path):
        return []
    entries: list[LogEntry] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                entries.append(
                    LogEntry(
                        timestamp=float(raw.get("ts") or 0.0),
                        option_id=str(raw.get("option") or ""),
                        title=str(raw.get("title") or ""),
                        enabled=raw.get("enabled") if isinstance(raw.get("enabled"), bool) else None,
                        ok=bool(raw.get("ok")),
                        detail=str(raw.get("detail") or ""),
                    )
                )
    except OSError:
        return []
    entries.reverse()
    return entries[:limit]


def trim_log() -> bool:
    """Przycina historie do ``MAX_LOG_ENTRIES`` wpisow."""

    path = log_path()
    if not os.path.isfile(path):
        return True
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return False
    if len(lines) <= MAX_LOG_ENTRIES:
        return True
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines(lines[-MAX_LOG_ENTRIES:])
    except OSError:
        return False
    return True
