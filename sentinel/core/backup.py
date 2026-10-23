r"""Kopia stanu przed zmiana - pozwala wycofac pojedyncza opcje.

Oryginal nie zapisywal niczego przed zmiana, wiec "wylaczenie" opcji
przywracalo **wartosc domyslna Windows**, a nie to, co bylo ustawione
wczesniej. Jesli uzytkownik mial np. wlasny plan zasilania albo specyficzne
DNS od ISP, po wylaczeniu opcji te ustawienia byly tracone.

Tu: przed kazda zmiana zapisujemy migawke wartosci rejestru do
``%APPDATA%\VLMN Project Sentinel\backup\<option_id>.json``, a przy
wycofywaniu odtwarzamy dokladnie poprzedni stan (typ wartosci wlacznie).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from .. import i18n
from . import actions as act
from . import registry
from . import settings

BACKUP_DIRNAME = "backup"

ROOT_NAMES = {registry.HKLM: "HKLM", registry.HKCU: "HKCU"}
ROOT_BY_NAME = {"HKLM": registry.HKLM, "HKCU": registry.HKCU}


@dataclass(frozen=True)
class Entry:
    """Zapisana wartosc rejestru (albo fakt jej braku)."""

    root: str
    subkey: str
    name: str
    existed: bool
    value: Any = None
    vtype: int = registry.REG_DWORD

    def to_json(self) -> dict[str, Any]:
        value = self.value
        if isinstance(value, bytes):
            value = {"__bytes__": value.hex()}
        return {
            "root": self.root,
            "subkey": self.subkey,
            "name": self.name,
            "existed": self.existed,
            "value": value,
            "vtype": self.vtype,
        }

    @staticmethod
    def from_json(raw: dict[str, Any]) -> "Entry":
        value = raw.get("value")
        if isinstance(value, dict) and "__bytes__" in value:
            try:
                value = bytes.fromhex(str(value["__bytes__"]))
            except ValueError:
                value = None
        return Entry(
            root=str(raw.get("root", "HKCU")),
            subkey=str(raw.get("subkey", "")),
            name=str(raw.get("name", "")),
            existed=bool(raw.get("existed")),
            value=value,
            vtype=int(raw.get("vtype") or registry.REG_DWORD),
        )


@dataclass(frozen=True)
class Snapshot:
    """Migawka stanu opcji wraz z czasem utworzenia."""

    option_id: str
    created: float
    entries: tuple[Entry, ...]
    note: str = ""

    def to_json(self) -> str:
        return json.dumps(
            {
                "option_id": self.option_id,
                "created": self.created,
                "note": self.note,
                "entries": [entry.to_json() for entry in self.entries],
            },
            ensure_ascii=False,
            indent=2,
        )

    def when(self) -> str:
        if not self.created:
            return "?"
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(self.created))


def backup_dir() -> str:
    path = os.path.join(settings.config_dir(), BACKUP_DIRNAME)
    os.makedirs(path, exist_ok=True)
    return path


def _snapshot_path(option_id: str) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in option_id)
    return os.path.join(backup_dir(), f"{safe}.json")


def collect_reg_targets(actions: Iterable[act.Action] | None) -> list[tuple[int, str, str]]:
    """Zbiera klucze rejestru, ktore dane akcje zmienia (tylko ``RegAction``)."""

    unique: list[tuple[int, str, str]] = []
    seen: set[tuple[int, str, str]] = set()
    for action in actions or ():
        if not isinstance(action, act.RegAction):
            continue
        try:
            root = act.resolve_root(action.root)
        except ValueError:
            continue
        item = (root, action.subkey, action.name)
        if item in seen:
            continue
        seen.add(item)
        unique.append(item)
    return unique


def create(option_id: str, actions_on: Sequence[act.Action], actions_off: Sequence[act.Action], *, note: str = "") -> Snapshot:
    """Zapisuje biezacy stan wartosci, ktore opcja moze zmienic."""

    entries: list[Entry] = []
    seen: set[tuple[str, str, str]] = set()
    for root, subkey, name in collect_reg_targets(actions_on) + collect_reg_targets(actions_off):
        key = (ROOT_NAMES.get(root, str(root)), subkey, name)
        if key in seen:
            continue
        seen.add(key)
        current = registry.read_value(root, subkey, name)
        if current is None:
            entries.append(Entry(key[0], subkey, name, existed=False))
        else:
            entries.append(Entry(key[0], subkey, name, existed=True, value=current.data, vtype=current.type))

    snapshot = Snapshot(option_id=option_id, created=time.time(), entries=tuple(entries), note=note)
    try:
        with open(_snapshot_path(option_id), "w", encoding="utf-8") as handle:
            handle.write(snapshot.to_json())
    except OSError:
        pass
    return snapshot


def load(option_id: str) -> Snapshot | None:
    """Wczytuje migawke opcji, jesli istnieje."""

    path = _snapshot_path(option_id)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    entries = [Entry.from_json(item) for item in raw.get("entries", []) if isinstance(item, dict)]
    return Snapshot(
        option_id=str(raw.get("option_id") or option_id),
        created=float(raw.get("created") or 0.0),
        entries=tuple(entries),
        note=str(raw.get("note") or ""),
    )


def has(option_id: str) -> bool:
    return os.path.isfile(_snapshot_path(option_id))


def restore(option_id: str) -> tuple[bool, str]:
    """Przywraca stan sprzed zmiany. Zwraca ``(ok, opis)``."""

    snapshot = load(option_id)
    if snapshot is None:
        return False, i18n.t("brak zapisanej kopii stanu dla tej opcji")
    if not snapshot.entries:
        return True, i18n.t("opcja nie modyfikowała rejestru — kopia nie zawiera wpisów")

    applied = 0
    problems: list[str] = []
    for entry in snapshot.entries:
        root = ROOT_BY_NAME.get(entry.root)
        if root is None:
            problems.append(i18n.t("nieznany klucz główny: {root}", root=entry.root))
            continue
        if entry.existed:
            value = entry.value
            if isinstance(value, bytes):
                ok = registry.write(root, entry.subkey, entry.name, value, registry.REG_BINARY)
            elif isinstance(value, str):
                ok = registry.write(root, entry.subkey, entry.name, value, entry.vtype or registry.REG_SZ)
            else:
                ok = registry.write(root, entry.subkey, entry.name, value, entry.vtype or registry.REG_DWORD)
        else:
            ok = registry.delete_value(root, entry.subkey, entry.name)
        if ok:
            applied += 1
        else:
            problems.append(f"{entry.root}\\{entry.subkey}\\{entry.name}")

    if problems:
        return False, i18n.t("przywrócono {applied} z {total}; problemy: {problems}", applied=applied, total=len(snapshot.entries), problems=", ".join(problems[:5]))
    return True, i18n.t("przywrócono poprzedni stan ({applied} wartości rejestru)", applied=applied)


def forget(option_id: str) -> bool:
    """Usuwa migawke (np. gdy uzytkownik zaakceptowal nowy stan)."""

    path = _snapshot_path(option_id)
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def list_backups() -> list[Snapshot]:
    """Zwraca wszystkie zapisane migawki, najnowsze pierwsze."""

    results: list[Snapshot] = []
    directory = backup_dir()
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return results
    for name in names:
        if not name.endswith(".json"):
            continue
        snapshot = load(name[:-5])
        if snapshot is not None:
            results.append(snapshot)
    results.sort(key=lambda item: item.created, reverse=True)
    return results
