r"""Stan wgranych modyfikacji i przywracanie stanu sprzed instalacji.

Instalator wykonuje akcje playbooka bezpośrednio (bez kreatora AME), więc po
zakończeniu musi zostawić po sobie **dowód**, że system rzeczywiście został
zmieniony. Moduł zapisuje manifest
``%APPDATA%\VLMN Project Sentinel\install-state.json``:

* wybrane opcje, liczbę i wynik akcji oraz czas instalacji,
* migawkę wartości rejestru, kluczy, trybów usług i zadań harmonogramu
  **sprzed** instalacji (potrzebną do przywrócenia stanu),
* wartości, które instalacja miała ustawić — dzięki nim interfejs odróżnia
  „modyfikacja wgrana" od „system został przywrócony ręcznie".

Przycisk „Przywróć stan sprzed modyfikacji" nie potrzebuje playbooka ani
zewnętrznego kreatora: zapisuje z powrotem dokładnie te wartości, które były
w systemie przed instalacją. Zmiany nieodwracalne (usunięte pliki, pakiety
AppX, usunięte usługi) są liczone osobno i raportowane użytkownikowi.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import winreg
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable

from .. import APP_VERSION, i18n
from . import exec as sx
from . import registry, settings

MANIFEST_FILE = "install-state.json"
SCHEMA_VERSION = 2

# Gałęzie rejestru, które playbook może zmieniać.
ROOT_NAMES = {
    registry.HKLM: "HKLM",
    registry.HKCU: "HKCU",
    registry.HKU: "HKU",
    winreg.HKEY_CLASSES_ROOT: "HKCR",
}
ROOTS = {name: value for value, name in ROOT_NAMES.items()}

_HIVES = {
    "HKLM": "HKLM",
    "HKEY_LOCAL_MACHINE": "HKLM",
    "HKCU": "HKCU",
    "HKEY_CURRENT_USER": "HKCU",
    "HKU": "HKU",
    "HKEY_USERS": "HKU",
    "HKCR": "HKCR",
    "HKEY_CLASSES_ROOT": "HKCR",
}
_PREFIXES = ("Registry::", "Microsoft.PowerShell.Core\\Registry::")

# Tryb startu usługi (wartość ``Start`` w rejestrze) → nazwa dla ``sc.exe``.
SERVICE_START = {0: "boot", 1: "system", 2: "auto", 3: "demand", 4: "disabled"}

# Zadania harmonogramu tworzone przez playbook (``schtasks /create /tn ...``).
_TASK_RE = re.compile(
    r"schtasks(?:\.exe)?\b[^\r\n]*?/tn\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))",
    re.IGNORECASE,
)

# Budżet kopii klucza rejestru — chroni przed zrzucaniem ogromnych gałęzi
# (np. całego drzewa Edge), zanim instalacja je usunie.
MAX_TREE_VALUES = 1500
MAX_TREE_DEPTH = 6


class Status(Enum):
    """Stan modyfikacji widziany przez interfejs."""

    NOT_INSTALLED = "not_installed"
    APPLIED = "applied"
    PARTIAL = "partial"
    REVERTED = "reverted"


# --------------------------------------------------------------------------- #
# Serializacja wartości rejestru
# --------------------------------------------------------------------------- #


def _value_to_json(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return {"bytes": bytes(value).hex()}
    if isinstance(value, (list, tuple)):
        return [_value_to_json(item) for item in value]
    return value


def _value_from_json(value: Any) -> Any:
    if isinstance(value, dict) and "bytes" in value:
        try:
            return bytes.fromhex(str(value["bytes"]))
        except ValueError:
            return b""
    if isinstance(value, list):
        return [_value_from_json(item) for item in value]
    return value


def _split_path(text: str) -> tuple[str | None, str]:
    """Dzieli ``HKLM:\\SOFTWARE\\...`` na nazwę gałęzi i podklucz."""

    raw = str(text or "").strip()
    for prefix in _PREFIXES:
        if raw.lower().startswith(prefix.lower()):
            raw = raw[len(prefix) :]
            break
    raw = raw.replace("/", "\\").rstrip("\\")
    head, _, rest = raw.partition("\\")
    return _HIVES.get(head.rstrip(":").upper()), rest


# --------------------------------------------------------------------------- #
# Migawka sprzed instalacji
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RegEntry:
    """Wartość rejestru sprzed instalacji."""

    root: str
    subkey: str
    name: str
    existed: bool
    value: Any = None
    vtype: int = registry.REG_SZ

    def to_json(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "subkey": self.subkey,
            "name": self.name,
            "existed": self.existed,
            "value": _value_to_json(self.value),
            "vtype": self.vtype,
        }

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "RegEntry":
        return RegEntry(
            root=str(raw.get("root") or "HKLM"),
            subkey=str(raw.get("subkey") or ""),
            name=str(raw.get("name") or ""),
            existed=bool(raw.get("existed")),
            value=_value_from_json(raw.get("value")),
            vtype=int(raw.get("vtype") or registry.REG_SZ),
        )


@dataclass(frozen=True)
class KeyEntry:
    """Istnienie klucza rejestru sprzed instalacji."""

    root: str
    subkey: str
    existed: bool

    def to_json(self) -> dict[str, Any]:
        return {"root": self.root, "subkey": self.subkey, "existed": self.existed}

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "KeyEntry":
        return KeyEntry(
            root=str(raw.get("root") or "HKLM"),
            subkey=str(raw.get("subkey") or ""),
            existed=bool(raw.get("existed")),
        )


@dataclass(frozen=True)
class TreeValue:
    """Pojedyncza wartość w kopii całego klucza (akcja ``registryKey delete``)."""

    subkey: str
    name: str
    value: Any
    vtype: int

    def to_json(self) -> list[Any]:
        return [self.subkey, self.name, _value_to_json(self.value), self.vtype]

    @staticmethod
    def from_json(raw: Any) -> "TreeValue | None":
        if not isinstance(raw, list) or len(raw) < 4:
            return None
        return TreeValue(
            subkey=str(raw[0] or ""),
            name=str(raw[1] or ""),
            value=_value_from_json(raw[2]),
            vtype=int(raw[3] or registry.REG_SZ),
        )


@dataclass(frozen=True)
class TreeEntry:
    """Kopia klucza rejestru, który instalacja usuwa w całości."""

    root: str
    subkey: str
    existed: bool
    values: tuple[TreeValue, ...] = ()
    truncated: bool = False

    def to_json(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "subkey": self.subkey,
            "existed": self.existed,
            "truncated": self.truncated,
            "values": [item.to_json() for item in self.values],
        }

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "TreeEntry":
        items = raw.get("values")
        values: list[TreeValue] = []
        if isinstance(items, list):
            for item in items:
                parsed = TreeValue.from_json(item)
                if parsed is not None:
                    values.append(parsed)
        return TreeEntry(
            root=str(raw.get("root") or "HKLM"),
            subkey=str(raw.get("subkey") or ""),
            existed=bool(raw.get("existed")),
            values=tuple(values),
            truncated=bool(raw.get("truncated")),
        )


@dataclass(frozen=True)
class ServiceEntry:
    """Tryb startu usługi sprzed instalacji."""

    name: str
    start: int = -1
    running: bool = False
    existed: bool = True

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "start": self.start,
            "running": self.running,
            "existed": self.existed,
        }

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "ServiceEntry":
        return ServiceEntry(
            name=str(raw.get("name") or ""),
            start=int(raw.get("start") if raw.get("start") is not None else -1),
            running=bool(raw.get("running")),
            existed=bool(raw.get("existed", True)),
        )


@dataclass(frozen=True)
class TaskEntry:
    """Istnienie zadania harmonogramu sprzed instalacji."""

    name: str
    existed: bool = False

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "existed": self.existed}

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "TaskEntry":
        return TaskEntry(str(raw.get("name") or ""), bool(raw.get("existed")))


# --------------------------------------------------------------------------- #
# Stan, który instalacja powinna była ustawić
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ExpectedValue:
    """Wartość rejestru, którą instalacja miała ustawić (do weryfikacji)."""

    root: str
    subkey: str
    name: str
    exists: bool
    value: Any = None
    vtype: int = registry.REG_SZ

    def matches(self) -> bool:
        root = ROOTS.get(self.root)
        if root is None:
            return True
        current = registry.read_value(root, self.subkey, self.name)
        if not self.exists:
            return current is None
        if current is None:
            return False
        expected = registry.coerce(self.value, self.vtype)
        return current.data == expected and int(current.type) == int(self.vtype)

    def to_json(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "subkey": self.subkey,
            "name": self.name,
            "exists": self.exists,
            "value": _value_to_json(self.value),
            "vtype": self.vtype,
        }

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "ExpectedValue":
        return ExpectedValue(
            root=str(raw.get("root") or "HKLM"),
            subkey=str(raw.get("subkey") or ""),
            name=str(raw.get("name") or ""),
            exists=bool(raw.get("exists")),
            value=_value_from_json(raw.get("value")),
            vtype=int(raw.get("vtype") or registry.REG_SZ),
        )


@dataclass(frozen=True)
class ExpectedKey:
    """Istnienie klucza, które instalacja miała ustawić."""

    root: str
    subkey: str
    exists: bool

    def matches(self) -> bool:
        root = ROOTS.get(self.root)
        if root is None:
            return True
        return registry.key_exists(root, self.subkey) == self.exists

    def to_json(self) -> dict[str, Any]:
        return {"root": self.root, "subkey": self.subkey, "exists": self.exists}

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "ExpectedKey":
        return ExpectedKey(
            str(raw.get("root") or "HKLM"),
            str(raw.get("subkey") or ""),
            bool(raw.get("exists")),
        )


@dataclass(frozen=True)
class ExpectedService:
    """Tryb startu usługi, który instalacja miała ustawić (``-1`` = usunięta)."""

    name: str
    start: int = -1

    def matches(self) -> bool:
        current = _service_start(self.name)
        if self.start < 0:
            return current < 0
        return current == self.start

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "start": self.start}

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "ExpectedService":
        return ExpectedService(
            str(raw.get("name") or ""),
            int(raw.get("start") if raw.get("start") is not None else -1),
        )


# --------------------------------------------------------------------------- #
# Manifest
# --------------------------------------------------------------------------- #


@dataclass
class InstallRecord:
    """Manifest jednej instalacji (migawka sprzed + wynik + stan docelowy)."""

    created: float = 0.0
    finished: bool = False
    options: list[str] = field(default_factory=list)
    actions: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    restart_required: bool = False
    cancelled: bool = False
    version: str = APP_VERSION
    playbook_sha: str = ""
    registry: list[RegEntry] = field(default_factory=list)
    keys: list[KeyEntry] = field(default_factory=list)
    trees: list[TreeEntry] = field(default_factory=list)
    services: list[ServiceEntry] = field(default_factory=list)
    tasks: list[TaskEntry] = field(default_factory=list)
    expected_values: list[ExpectedValue] = field(default_factory=list)
    expected_keys: list[ExpectedKey] = field(default_factory=list)
    expected_services: list[ExpectedService] = field(default_factory=list)
    irreversible: int = 0
    restored: float = 0.0
    schema_version: int = SCHEMA_VERSION

    def when(self) -> str:
        if not self.created:
            return "?"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(self.created))

    def restored_when(self) -> str:
        """Czas przywrócenia stanu sprzed instalacji (albo czas instalacji)."""

        moment = self.restored or self.created
        if not moment:
            return "?"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(moment))

    @property
    def verifiable(self) -> int:
        return (
            len(self.expected_values)
            + len(self.expected_keys)
            + len(self.expected_services)
        )

    @property
    def partial(self) -> bool:
        return bool(self.failed or self.cancelled)

    def to_json(self) -> str:
        return json.dumps(
            {
                "schema_version": self.schema_version,
                "created": self.created,
                "finished": self.finished,
                "options": list(self.options),
                "actions": self.actions,
                "succeeded": self.succeeded,
                "failed": self.failed,
                "skipped": self.skipped,
                "restart_required": self.restart_required,
                "cancelled": self.cancelled,
                "version": self.version,
                "playbook_sha": self.playbook_sha,
                "registry": [entry.to_json() for entry in self.registry],
                "keys": [entry.to_json() for entry in self.keys],
                "trees": [entry.to_json() for entry in self.trees],
                "services": [entry.to_json() for entry in self.services],
                "tasks": [entry.to_json() for entry in self.tasks],
                "expected_values": [entry.to_json() for entry in self.expected_values],
                "expected_keys": [entry.to_json() for entry in self.expected_keys],
                "expected_services": [entry.to_json() for entry in self.expected_services],
                "irreversible": self.irreversible,
                "restored": self.restored,
            },
            ensure_ascii=False,
            indent=2,
        )

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "InstallRecord":
        def _items(key: str) -> list[dict[str, Any]]:
            value = raw.get(key)
            if not isinstance(value, list):
                return []
            return [item for item in value if isinstance(item, dict)]

        return InstallRecord(
            created=float(raw.get("created") or 0.0),
            finished=bool(raw.get("finished")),
            options=[str(item) for item in raw.get("options") or [] if str(item)],
            actions=int(raw.get("actions") or 0),
            succeeded=int(raw.get("succeeded") or 0),
            failed=int(raw.get("failed") or 0),
            skipped=int(raw.get("skipped") or 0),
            restart_required=bool(raw.get("restart_required")),
            cancelled=bool(raw.get("cancelled")),
            version=str(raw.get("version") or ""),
            playbook_sha=str(raw.get("playbook_sha") or ""),
            registry=[RegEntry.from_json(item) for item in _items("registry")],
            keys=[KeyEntry.from_json(item) for item in _items("keys")],
            trees=[TreeEntry.from_json(item) for item in _items("trees")],
            services=[ServiceEntry.from_json(item) for item in _items("services")],
            tasks=[TaskEntry.from_json(item) for item in _items("tasks")],
            expected_values=[
                ExpectedValue.from_json(item) for item in _items("expected_values")
            ],
            expected_keys=[
                ExpectedKey.from_json(item) for item in _items("expected_keys")
            ],
            expected_services=[
                ExpectedService.from_json(item) for item in _items("expected_services")
            ],
            irreversible=int(raw.get("irreversible") or 0),
            restored=float(raw.get("restored") or 0.0),
            schema_version=int(raw.get("schema_version") or SCHEMA_VERSION),
        )


@dataclass(frozen=True)
class RestoreOutcome:
    """Wynik przywracania stanu sprzed instalacji."""

    ok: bool
    restored: int = 0
    failed: int = 0
    problems: tuple[str, ...] = ()
    message: str = ""


def manifest_path() -> str:
    return os.path.join(settings.config_dir(), MANIFEST_FILE)


def load(path: str | None = None) -> InstallRecord | None:
    """Wczytuje manifest; uszkodzony plik traktuje jak brak manifestu."""

    target = path or manifest_path()
    if not os.path.isfile(target):
        return None
    try:
        with open(target, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    try:
        return InstallRecord.from_json(raw)
    except (TypeError, ValueError):
        return None


def save(record: InstallRecord, path: str | None = None) -> bool:
    """Zapisuje manifest atomowo (plik tymczasowy + ``os.replace``)."""

    target = path or manifest_path()
    directory = os.path.dirname(target) or "."
    tmp = f"{target}.tmp"
    try:
        os.makedirs(directory, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(record.to_json())
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def clear(path: str | None = None) -> bool:
    try:
        os.remove(path or manifest_path())
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


# --------------------------------------------------------------------------- #
# Odczyt stanu systemu
# --------------------------------------------------------------------------- #


def _service_start(name: str) -> int:
    """Tryb startu usługi (``-1`` gdy usługa nie istnieje)."""

    value = registry.read_int(
        registry.HKLM, f"SYSTEM\\CurrentControlSet\\Services\\{name}", "Start", None
    )
    return -1 if value is None else int(value)


def _service_running(name: str) -> bool:
    result = sx.run(["sc.exe", "query", name], timeout=15, label=f"sc query {name}")
    return "RUNNING" in (result.stdout or "").upper()


def _dump_tree(hive: int, subkey: str) -> tuple[tuple[TreeValue, ...], bool]:
    """Kopiuje wartości klucza i podkluczy; zwraca ``(wartości, obcięto)``."""

    values: list[TreeValue] = []
    truncated = False

    def walk(path: str, depth: int) -> None:
        nonlocal truncated
        if truncated or depth > MAX_TREE_DEPTH:
            truncated = True
            return
        try:
            with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                subkeys, count, _ = winreg.QueryInfoKey(key)
                for index in range(count):
                    if len(values) >= MAX_TREE_VALUES:
                        truncated = True
                        return
                    name, data, vtype = winreg.EnumValue(key, index)
                    values.append(TreeValue(path, name, data, int(vtype)))
                for index in range(subkeys):
                    child = winreg.EnumKey(key, index)
                    walk(f"{path}\\{child}", depth + 1)
        except OSError:
            return

    walk(subkey, 0)
    return tuple(values), truncated


def _task_exists(name: str) -> bool:
    result = sx.run(
        ["schtasks.exe", "/query", "/tn", name],
        timeout=20,
        label=f"schtasks query {name}",
    )
    return bool(result.ok)


def _task_names(actions: Iterable[Any]) -> list[str]:
    names: list[str] = []
    for action in actions:
        tag = getattr(action, "tag", "")
        if tag not in ("cmd", "powerShell"):
            continue
        text = str((getattr(action, "fields", {}) or {}).get("command") or "")
        for match in _TASK_RE.finditer(text):
            name = next((group for group in match.groups() if group), "").strip()
            if name and name not in names:
                names.append(name)
    return names


def snapshot_actions(
    actions: Iterable[Any],
) -> tuple[
    list[RegEntry],
    list[KeyEntry],
    list[TreeEntry],
    list[ServiceEntry],
    list[TaskEntry],
    int,
]:
    """Zapisuje stan rejestru, usług i zadań, które zmienią podane akcje.

    Zwraca ``(wartości, klucze, drzewa, usługi, zadania, zmiany_nieodwracalne)``.
    """

    reg_entries: list[RegEntry] = []
    key_entries: list[KeyEntry] = []
    tree_entries: list[TreeEntry] = []
    service_entries: list[ServiceEntry] = []
    task_entries: list[TaskEntry] = []
    irreversible = 0

    seen_values: set[tuple[str, str, str]] = set()
    seen_keys: set[tuple[str, str]] = set()
    seen_services: set[str] = set()

    collected = list(actions)

    for action in collected:
        tag = getattr(action, "tag", "")
        fields = getattr(action, "fields", {}) or {}
        operation = str(fields.get("operation") or "").lower()

        if tag == "registryValue":
            root_name, subkey = _split_path(str(fields.get("path") or ""))
            name = str(fields.get("value") or "")
            if root_name is None:
                continue
            key = (root_name, subkey, name)
            if key in seen_values:
                continue
            seen_values.add(key)
            current = registry.read_value(ROOTS[root_name], subkey, name)
            if current is None:
                reg_entries.append(RegEntry(root_name, subkey, name, False))
            else:
                reg_entries.append(
                    RegEntry(root_name, subkey, name, True, current.data, int(current.type))
                )
        elif tag == "registryKey":
            root_name, subkey = _split_path(str(fields.get("path") or ""))
            if root_name is None:
                continue
            key = (root_name, subkey)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            existed = registry.key_exists(ROOTS[root_name], subkey)
            key_entries.append(KeyEntry(root_name, subkey, existed))
            if operation == "delete" and existed:
                values, truncated = _dump_tree(ROOTS[root_name], subkey)
                tree_entries.append(TreeEntry(root_name, subkey, True, values, truncated))
                if truncated:
                    irreversible += 1
        elif tag == "service":
            name = str(fields.get("name") or "").strip()
            if not name or name.lower() in seen_services:
                continue
            seen_services.add(name.lower())
            start = _service_start(name)
            existed = start >= 0
            running = _service_running(name) if existed else False
            service_entries.append(ServiceEntry(name, start, running, existed))
            if operation == "delete":
                irreversible += 1
        elif tag in ("file", "appx"):
            irreversible += 1

    for name in _task_names(collected):
        task_entries.append(TaskEntry(name, _task_exists(name)))

    return (
        reg_entries,
        key_entries,
        tree_entries,
        service_entries,
        task_entries,
        irreversible,
    )


def expected_actions(
    actions: Iterable[Any],
) -> tuple[list[ExpectedValue], list[ExpectedKey], list[ExpectedService]]:
    """Wartości, które instalacja ma ustawić — podstawa weryfikacji stanu."""

    from .playbook_run import REG_TYPE_VALUES

    values: list[ExpectedValue] = []
    keys: list[ExpectedKey] = []
    services: list[ExpectedService] = []
    seen_values: set[tuple[str, str, str]] = set()
    seen_keys: set[tuple[str, str]] = set()
    seen_services: set[str] = set()

    for action in actions:
        tag = getattr(action, "tag", "")
        fields = getattr(action, "fields", {}) or {}
        operation = str(fields.get("operation") or "").lower()

        if tag == "registryValue":
            root_name, subkey = _split_path(str(fields.get("path") or ""))
            name = str(fields.get("value") or "")
            if root_name is None:
                continue
            key = (root_name, subkey, name)
            if key in seen_values:
                continue
            seen_values.add(key)
            if operation == "delete":
                values.append(ExpectedValue(root_name, subkey, name, False))
                continue
            raw_type = str(fields.get("type") or "REG_SZ").upper()
            vtype = REG_TYPE_VALUES.get(raw_type, registry.REG_SZ)
            values.append(
                ExpectedValue(
                    root_name,
                    subkey,
                    name,
                    True,
                    fields.get("data", ""),
                    vtype,
                )
            )
        elif tag == "registryKey":
            root_name, subkey = _split_path(str(fields.get("path") or ""))
            if root_name is None:
                continue
            key = (root_name, subkey)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            keys.append(ExpectedKey(root_name, subkey, operation != "delete"))
        elif tag == "service":
            name = str(fields.get("name") or "").strip()
            if not name or name.lower() in seen_services:
                continue
            seen_services.add(name.lower())
            if operation == "delete":
                services.append(ExpectedService(name, -1))
                continue
            try:
                start = int(fields.get("startup"))
            except (TypeError, ValueError):
                continue
            services.append(ExpectedService(name, start))

    return values, keys, services


def playbook_digest() -> str:
    """Skrót ``custom.yml`` do diagnostyki (który playbook wykonano)."""

    try:
        from . import native_install

        source = native_install.bundled_source()
        if not source:
            return ""
        path = os.path.join(source, "Configuration", "custom.yml")
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()[:16]
    except OSError:
        return ""


# --------------------------------------------------------------------------- #
# Cykl życia instalacji
# --------------------------------------------------------------------------- #


def begin(
    selection: dict, actions: Iterable[Any], *, path: str | None = None
) -> InstallRecord:
    """Tworzy manifest **przed** wykonaniem akcji.

    Zapis następuje od razu, żeby przerwana instalacja (awaria, zamknięcie
    aplikacji) nadal miała punkt odniesienia do przywrócenia.
    """

    from . import installer

    collected = list(actions)
    values, keys, trees, services, tasks, irreversible = snapshot_actions(collected)
    exp_values, exp_keys, exp_services = expected_actions(collected)
    record = InstallRecord(
        created=time.time(),
        finished=False,
        options=installer.selected_option_names(selection),
        playbook_sha=playbook_digest(),
        registry=values,
        keys=keys,
        trees=trees,
        services=services,
        tasks=tasks,
        expected_values=exp_values,
        expected_keys=exp_keys,
        expected_services=exp_services,
        irreversible=irreversible,
    )
    save(record, path)
    return record


def finish(
    record: InstallRecord,
    *,
    actions: int,
    succeeded: int,
    failed: int,
    skipped: int,
    restart_required: bool,
    cancelled: bool = False,
    path: str | None = None,
) -> InstallRecord:
    """Uzupełnia manifest wynikiem instalacji."""

    record.finished = True
    record.actions = int(actions)
    record.succeeded = int(succeeded)
    record.failed = int(failed)
    record.skipped = int(skipped)
    record.restart_required = bool(restart_required)
    record.cancelled = bool(cancelled)
    save(record, path)
    return record


# --------------------------------------------------------------------------- #
# Wykrywanie stanu
# --------------------------------------------------------------------------- #


def detect(record: InstallRecord | None = None) -> tuple[Status, int, int]:
    """Zwraca ``(stan, wpisy_odbiegające, wszystkie_wpisy)``.

    Porównanie z wartościami docelowymi odróżnia „wgrana" od „system
    przywrócony ręcznie" i od instalacji częściowej. Część wartości Windows
    nadpisuje po restarcie, dlatego stan uznajemy za wgrany, gdy zgadza się
    co najmniej 80% wpisów.
    """

    current = record if record is not None else load()
    if current is None:
        return Status.NOT_INSTALLED, 0, 0
    if current.restored:
        return Status.REVERTED, 0, 0

    checks = [entry.matches() for entry in current.expected_values]
    checks.extend(entry.matches() for entry in current.expected_keys)
    checks.extend(entry.matches() for entry in current.expected_services)
    total = len(checks)
    matched = sum(1 for check in checks if check)
    changed = total - matched

    if not current.finished:
        return Status.PARTIAL, changed, total
    if total == 0:
        return (Status.PARTIAL if current.failed else Status.APPLIED), 0, 0
    if matched == 0:
        return Status.REVERTED, changed, total
    if changed == 0:
        return (Status.PARTIAL if current.failed else Status.APPLIED), 0, total
    if current.failed:
        return Status.PARTIAL, changed, total
    if matched * 100 >= total * 80:
        return Status.APPLIED, changed, total
    return Status.PARTIAL, changed, total


def describe(record: InstallRecord | None = None) -> tuple[Status, str]:
    """Gotowy opis stanu dla interfejsu (przetłumaczony)."""

    current = record if record is not None else load()
    status, changed, total = detect(current)

    if current is None or status is Status.NOT_INSTALLED:
        return Status.NOT_INSTALLED, i18n.t("Brak wgranych modyfikacji.")
    if status is Status.REVERTED:
        return status, i18n.t(
            "Stan sprzed modyfikacji został przywrócony ({when}).",
            when=current.restored_when(),
        )
    if not current.finished:
        return Status.PARTIAL, i18n.t(
            "Instalacja przerwana ({when}) — stan można przywrócić.",
            when=current.when(),
        )
    if current.failed:
        return Status.PARTIAL, i18n.t(
            "Instalacja częściowa: {failed} akcji z błędem — stan można przywrócić.",
            failed=current.failed,
        )
    if status is Status.PARTIAL:
        return status, i18n.t(
            "Modyfikacja wgrana, ale {changed} z {total} wpisów zmieniono poza instalatorem.",
            changed=changed,
            total=total,
        )
    return Status.APPLIED, i18n.t(
        "Modyfikacja wgrana: {when} · {actions} akcji",
        when=current.when(),
        actions=current.actions,
    )


def can_restore(record: InstallRecord | None = None) -> bool:
    """Czy jest co przywracać: manifest istnieje i nie został już cofnięty."""

    current = record if record is not None else load()
    if current is None or current.restored:
        return False
    return bool(
        current.registry
        or current.keys
        or current.trees
        or current.services
        or current.tasks
    )


# --------------------------------------------------------------------------- #
# Przywracanie
# --------------------------------------------------------------------------- #


def _restore_registry(entries: Iterable[RegEntry]) -> tuple[int, list[str]]:
    restored = 0
    problems: list[str] = []
    for entry in entries:
        root = ROOTS.get(entry.root)
        label = f"{entry.root}\\{entry.subkey}\\{entry.name}"
        if root is None:
            problems.append(label)
            continue
        if entry.existed:
            ok = registry.write(root, entry.subkey, entry.name, entry.value, entry.vtype)
        else:
            ok = registry.delete_value(root, entry.subkey, entry.name)
        if ok:
            restored += 1
        else:
            problems.append(label)
    return restored, problems


def _restore_keys(entries: Iterable[KeyEntry]) -> tuple[int, list[str]]:
    restored = 0
    problems: list[str] = []
    for entry in entries:
        root = ROOTS.get(entry.root)
        label = f"{entry.root}\\{entry.subkey}"
        if root is None:
            problems.append(label)
            continue
        ok = (
            registry.create_key(root, entry.subkey)
            if entry.existed
            else registry.delete_key(root, entry.subkey)
        )
        if ok:
            restored += 1
        else:
            problems.append(label)
    return restored, problems


def _restore_trees(entries: Iterable[TreeEntry]) -> tuple[int, list[str]]:
    restored = 0
    problems: list[str] = []
    for entry in entries:
        root = ROOTS.get(entry.root)
        label = f"{entry.root}\\{entry.subkey}"
        if root is None or entry.truncated:
            problems.append(label)
            continue
        if not entry.existed:
            ok = registry.delete_key(root, entry.subkey)
        else:
            ok = registry.create_key(root, entry.subkey)
            for value in entry.values:
                if not registry.write(root, value.subkey, value.name, value.value, value.vtype):
                    ok = False
        if ok:
            restored += 1
        else:
            problems.append(label)
    return restored, problems


def _restore_services(entries: Iterable[ServiceEntry]) -> tuple[int, list[str]]:
    restored = 0
    problems: list[str] = []
    for entry in entries:
        if not entry.existed or entry.start < 0:
            # Usługa została usunięta przez instalację — nie da się jej odtworzyć
            # bez nośnika instalacyjnego; raportujemy to jako nieodwracalne.
            problems.append(entry.name)
            continue
        start = SERVICE_START.get(entry.start, "demand")
        result = sx.run(
            ["sc.exe", "config", entry.name, f"start= {start}"],
            timeout=30,
            label=f"sc config {entry.name} start= {start}",
        )
        if not result.ok and result.returncode != 1060:
            problems.append(entry.name)
            continue
        if entry.running and start != "disabled":
            sx.run(["sc.exe", "start", entry.name], timeout=30, label=f"sc start {entry.name}")
        restored += 1
    return restored, problems


def _restore_tasks(entries: Iterable[TaskEntry]) -> tuple[int, list[str]]:
    restored = 0
    problems: list[str] = []
    for entry in entries:
        if entry.existed:
            restored += 1
            continue
        result = sx.run(
            ["schtasks.exe", "/delete", "/tn", entry.name, "/f"],
            timeout=30,
            label=f"schtasks delete {entry.name}",
        )
        if result.ok or not _task_exists(entry.name):
            restored += 1
        else:
            problems.append(entry.name)
    return restored, problems


def restore(
    record: InstallRecord | None = None,
    *,
    path: str | None = None,
    progress: Callable[[int, str], None] | None = None,
) -> RestoreOutcome:
    """Przywraca rejestr, usługi i zadania do stanu sprzed instalacji.

    ``progress`` to opcjonalny callable ``(krok, opis)`` wywoływany przed
    kolejnymi etapami — dzięki temu praca w wątku może raportować postęp.
    """

    current = record if record is not None else load(path)
    if current is None:
        return RestoreOutcome(False, message=i18n.t("brak manifestu instalacji"))
    if current.restored:
        return RestoreOutcome(True, message=i18n.t("stan został już przywrócony"))

    restored = 0
    problems: list[str] = []

    steps = (
        (
            i18n.t("przywracanie wartości rejestru ({count})", count=len(current.registry)),
            lambda: _restore_registry(current.registry),
        ),
        (
            i18n.t("przywracanie kluczy rejestru ({count})", count=len(current.keys)),
            lambda: _restore_keys(current.keys),
        ),
        (
            i18n.t("przywracanie usuniętych kluczy ({count})", count=len(current.trees)),
            lambda: _restore_trees(current.trees),
        ),
        (
            i18n.t("przywracanie trybów usług ({count})", count=len(current.services)),
            lambda: _restore_services(current.services),
        ),
        (
            i18n.t("przywracanie zadań harmonogramu ({count})", count=len(current.tasks)),
            lambda: _restore_tasks(current.tasks),
        ),
    )

    for index, (label, step) in enumerate(steps, start=1):
        if progress is not None:
            progress(index, label)
        count, issues = step()
        restored += count
        problems.extend(issues)

    if problems:
        return RestoreOutcome(
            False,
            restored=restored,
            failed=len(problems),
            problems=tuple(problems[:10]),
            message=i18n.t(
                "przywrócono {restored} wpisów; problemy: {problems}",
                restored=restored,
                problems=", ".join(problems[:5]),
            ),
        )

    current.restored = time.time()
    save(current, path)
    return RestoreOutcome(
        True,
        restored=restored,
        message=i18n.t("przywrócono {count} wpisów sprzed instalacji", count=restored),
    )
