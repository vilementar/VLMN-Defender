r"""Parser i wykonawca akcji playbooka (format AME Wizard).

Aplikacja ma wbudowany instalator: po wybraniu opcji i naciśnięciu START
wykonuje akcje playbooka **bezpośrednio**, bez zewnętrznego kreatora.

Obsługiwane typy akcji (zgodnie z formatem ``custom.yml``):

=========== ===================================================================
``registryValue``  zapis lub usunięcie wartości rejestru
``registryKey``    usunięcie klucza rejestru
``service``        zmiana trybu startu albo usunięcie usługi
``run``            uruchomienie programu z argumentami
``cmd``            polecenie powłoki ``cmd``
``file``           usunięcie pliku albo katalogu
``taskKill``       zatrzymanie procesu (opcjonalnie po fragmencie ścieżki)
``appx``           wyczyszczenie pamięci podręcznej pakietu
``powerShell``     skrypt PowerShell (także wielolinijkowy)
``writeStatus``    aktualizacja komunikatu postępu
=========== ===================================================================

Poziomy uprawnień (``runas``):

* ``currentUser``          — bieżący użytkownik,
* ``currentUserElevated``  — podwyższone uprawnienia (aplikacja już je ma),
* ``trustedInstaller``     — przez ``MinSudo.exe --TrustedInstaller``.

Pliki wykonywalne wskazane przez ``exeDir: true`` są rozwiązywane względem
katalogu ``Executables`` playbooka.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from typing import Any, Callable

from .. import i18n
from . import exec as sx

# Poziomy startu usług (Windows ``SERVICE_START_*``).
SERVICE_STARTUP = {
    0: "boot",
    1: "system",
    2: "auto",
    3: "demand",
    4: "disabled",
}

REG_TYPES = {"REG_DWORD", "REG_SZ", "REG_EXPAND_SZ", "REG_MULTI_SZ", "REG_QWORD", "REG_BINARY"}


@dataclass(frozen=True)
class PlaybookAction:
    """Jedna sparsowana akcja playbooka."""

    tag: str
    fields: dict[str, Any] = field(default_factory=dict)
    option: str = ""
    line: int = 0

    def get(self, key: str, default: Any = None) -> Any:
        return self.fields.get(key, default)

    @property
    def runas(self) -> str:
        return str(self.fields.get("runas") or "currentUserElevated")

    @property
    def wait(self) -> bool:
        value = self.fields.get("wait")
        return True if value is None else _as_bool(value)

    @property
    def error_action(self) -> str:
        return str(self.fields.get("errorAction") or "Fail")

    @property
    def description(self) -> str:
        """Krótki opis akcji do dziennika (techniczny, neutralny językowo)."""

        tag = self.tag
        if tag == "registryValue":
            operation = str(self.fields.get("operation") or "set")
            return f"registry {operation} {self.fields.get('path')}\\{self.fields.get('value')}"
        if tag == "registryKey":
            return f"registry key {self.fields.get('operation') or 'set'} {self.fields.get('path')}"
        if tag == "service":
            return f"service {self.fields.get('operation')} {self.fields.get('name')}"
        if tag == "run":
            return f"run {self.fields.get('exe')}"
        if tag == "cmd":
            return f"cmd {str(self.fields.get('command'))[:70]}"
        if tag == "file":
            return f"file {self.fields.get('path')}"
        if tag == "taskKill":
            return f"taskkill {self.fields.get('name')}"
        if tag == "appx":
            return f"appx {self.fields.get('operation')} {self.fields.get('name')}"
        if tag == "powerShell":
            return f"powershell {str(self.fields.get('command'))[:60]}"
        if tag == "writeStatus":
            return f"status {self.fields.get('status')}"
        return tag


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "yes", "1", "on")


# --------------------------------------------------------------------------- #
# Parser
# --------------------------------------------------------------------------- #

_ACTION_START = re.compile(r"^(?P<indent>\s*)-\s*!(?P<tag>\w+):\s*(?P<rest>.*)$")
_FIELD_LINE = re.compile(r"^\s+(?P<key>[A-Za-z_][A-Za-z0-9_]*):\s*(?P<value>.*)$")
_BLOCK_START = re.compile(r"^\s+(?P<key>[A-Za-z_][A-Za-z0-9_]*):\s*(?P<marker>[>|]-?)\s*$")

_UNQUOTE = re.compile(r"^(['\"])(.*)\1$", re.S)


def _unquote(text: str) -> str:
    """Zdejmuje cudzysłów i odkodowuje sekwencje ``\\n`` / ``\\t``."""

    match = _UNQUOTE.match(text.strip())
    value = match.group(2) if match else text.strip()
    if match and match.group(1) == "'":
        return value.replace("''", "'")
    if match and match.group(1) == '"':
        return value.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t").replace("\\\\", "\\")
    return value


def _parse_scalar(text: str) -> Any:
    """Przekształca wartość pola na typ Pythona."""

    stripped = text.strip()
    if not stripped:
        return ""
    quoted = _UNQUOTE.match(stripped)
    if quoted:
        return _unquote(stripped)
    lowered = stripped.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if lowered in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", stripped):
        return int(stripped)
    return stripped


def _parse_flow_mapping(text: str) -> dict[str, Any]:
    """Parsuje flow mapping ``{key: 'value', key2: 1}``.

    Format akcji playbooka jest regularny: brak zagnieżdżeń, wartości są
    albo cytowane, albo proste. Parser świadomie nie używa biblioteki YAML,
    bo plik zawiera niestandardowe tagi (``!registryValue``), których
    ``yaml.safe_load`` nie przyjmuje.
    """

    body = text.strip()
    if body.startswith("{"):
        body = body[1:]
    if body.endswith("}"):
        body = body[:-1]

    fields_out: dict[str, Any] = {}
    items = _split_flow(body)
    for item in items:
        if ":" not in item:
            continue
        key, _, value = item.partition(":")
        key = key.strip()
        if not key:
            continue
        fields_out[key] = _parse_scalar(value)
    return fields_out


def _split_flow(body: str) -> list[str]:
    """Dzieli zawartość flow mapping po przecinkach, z poszanowaniem cudzysłowów."""

    parts: list[str] = []
    current: list[str] = []
    quote: str | None = None
    depth = 0
    for char in body:
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in "'\"":
            quote = char
            current.append(char)
            continue
        if char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        if char == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(char)
    if current:
        parts.append("".join(current))
    return [p for p in parts if p.strip()]


def parse_playbook(text: str) -> list[PlaybookAction]:
    """Parsuje ``custom.yml`` na listę akcji.

    Obsługuje zarówno akcje jednowierszowe (``- !tag: {...}``), jak i
    wielolinijkowe z polami w osobnych wierszach, w tym bloki skryptów
    ``command: >-`` oraz ``command: |``.
    """

    lines = text.splitlines()
    actions: list[PlaybookAction] = []
    index = 0
    total = len(lines)

    while index < total:
        line = lines[index]
        match = _ACTION_START.match(line)
        if not match:
            index += 1
            continue

        tag = match.group("tag")
        rest = match.group("rest").strip()
        start_line = index + 1
        index += 1

        fields: dict[str, Any] = {}
        if rest.startswith("{"):
            fields = _parse_flow_mapping(rest)
        elif rest:
            # np. `- !powerShell: '.\x.ps1'` — pojedyncza wartość bez klucza
            fields = {"command": _parse_scalar(rest)}

        # Pola w kolejnych, głębiej wciętych wierszach.
        while index < total:
            next_line = lines[index]
            if not next_line.strip():
                # Pusta linia może być wewnątrz bloku skryptu albo separatorem —
                # sprawdzamy, czy następna niepusta linia jest wcięciem pola.
                lookahead = index + 1
                while lookahead < total and not lines[lookahead].strip():
                    lookahead += 1
                if lookahead < total and _FIELD_LINE.match(lines[lookahead]) and not _ACTION_START.match(lines[lookahead]):
                    index += 1
                    continue
                break
            if _ACTION_START.match(next_line):
                break
            block = _BLOCK_START.match(next_line)
            if block:
                key = block.group("key")
                collected, index = _read_block(lines, index + 1)
                fields[key] = collected
                continue
            field_match = _FIELD_LINE.match(next_line)
            if not field_match:
                break
            key = field_match.group("key")
            value = field_match.group("value").strip()
            if value.startswith("{"):
                fields.update(_parse_flow_mapping(value))
            else:
                fields[key] = _parse_scalar(value)
            index += 1

        actions.append(
            PlaybookAction(
                tag=tag,
                fields=fields,
                option=str(fields.get("option") or ""),
                line=start_line,
            )
        )
    return actions


def _read_block(lines: list[str], index: int) -> tuple[str, int]:
    """Czyta blok skryptu (``>-`` albo ``|``) i zwraca ``(tekst, nowy_indeks)``."""

    collected: list[str] = []
    base_indent: int | None = None
    while index < len(lines):
        line = lines[index]
        if line.strip() and not line.startswith(" "):
            break
        if _ACTION_START.match(line):
            break
        indent = len(line) - len(line.lstrip())
        if line.strip():
            if base_indent is None:
                base_indent = indent
            elif indent < base_indent:
                break
        collected.append(line[base_indent:] if base_indent and line.strip() else line.strip())
        index += 1

    # Blok `>-` łączy wiersze spacją, `|` zachowuje podziały wierszy.
    text = "\n".join(part for part in collected if part.strip())
    return text, index


def filter_actions(
    actions: list[PlaybookAction],
    selected_options: set[str],
    *,
    include_wallpaper: bool = False,
) -> list[PlaybookAction]:
    """Filtruje akcje według wybranych opcji.

    Akcje bez adnotacji ``option:`` są wykonywane zawsze. Akcje kopiujące
    tapetę są pomijane, bo opcja zmiany tapety została usunięta — system ma
    zachować własną tapetę.
    """

    from . import installer

    kept: list[PlaybookAction] = []
    for action in actions:
        if not include_wallpaper and installer._is_wallpaper_copy(
            _action_to_text(action)
        ):
            continue
        if not action.option:
            kept.append(action)
        elif action.option in selected_options:
            kept.append(action)
    return kept


def _action_to_text(action: PlaybookAction) -> str:
    """Odtwarza przybliżony tekst akcji (na potrzeby filtrów po treści)."""

    if action.tag == "cmd":
        return str(action.fields.get("command") or "")
    parts = [f"!{action.tag}:"]
    for key, value in action.fields.items():
        parts.append(f"{key}: {value!r}")
    return " ".join(parts)