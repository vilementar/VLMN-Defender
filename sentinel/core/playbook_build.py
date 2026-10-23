r"""Przygotowanie playbooka do wykonania przez wbudowany instalator.

Wbudowany instalator wykonuje akcje **bezpośrednio**, bez zewnętrznego
kreatora i bez generowania plików. To oznacza, że treść akcji musi być
przygotowana dokładnie tak samo, jak przy eksporcie katalogu — w szczególności
musi przejść przez rebrand marki.

Bez tego kroku instalator tworzyłby artefakty ze starą nazwą: klucze rejestru
``SOFTWARE\XOSToolkit``, zadanie harmonogramu ``XOS-DefenderDisable``, skrypt
``%SystemRoot%\XOS-DD.ps1`` i dzienniki ``XOS-Scripts.log``. Rebrand zastosowany
**przed** parsowaniem usuwa wszystkie 13 takich akcji.
"""

from __future__ import annotations

import os
import pathlib
import shutil
from dataclasses import dataclass, field

from . import installer
from . import playbook
from .playbook import PlaybookAction


@dataclass
class PreparedPlaybook:
    """Playbook gotowy do wykonania."""

    actions: list[PlaybookAction] = field(default_factory=list)
    source_dir: str = ""
    executables_dir: str = ""
    selected_options: list[str] = field(default_factory=list)
    total_actions: int = 0
    skipped_actions: int = 0
    missing_programs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.actions) and not self.missing_programs


def prepare(
    source_dir: str | os.PathLike[str],
    selection: dict[str, dict[str, bool]],
    *,
    stage: bool = True,
) -> PreparedPlaybook:
    """Czyta, rebranduje, filtruje i parsuje playbook do wykonania.

    Kolejność kroków jest istotna:

    1. odczyt ``Configuration/custom.yml`` (z obsługą BOM i kodowań OEM),
    2. **rebrand** — zanim cokolwiek zostanie sparsowane, bo inaczej stare
       identyfikatory trafiłyby do rejestru i harmonogramu zadań,
    3. parsowanie na akcje,
    4. filtr po wybranych opcjach i usunięcie akcji kopiujących tapetę.

    ``stage=False`` pomija kopiowanie skryptów do katalogu roboczego. Tryb ten
    służy do budowania **planu** w interfejsie: podgląd liczby etapów i akcji
    nie może kopiować kilku megabajtów przy każdym kliknięciu przełącznika.
    """

    result = PreparedPlaybook(source_dir=str(source_dir))
    root = pathlib.Path(source_dir)
    yml_path = root / "Configuration" / "custom.yml"

    if not yml_path.is_file():
        result.warnings.append(f"brak pliku: {yml_path}")
        return result

    executables = root / "Executables"
    if not executables.is_dir():
        result.warnings.append(f"brak katalogu: {executables}")
        return result

    problems = installer.validate_selection(selection)
    if problems:
        result.warnings.extend(problems)
        return result

    original = _read_text(yml_path)
    rebranded, replacements = installer.apply_brand_replacements(original)
    if not replacements:
        # Playbook dołączony do aplikacji jest już zrebrandowany, więc brak
        # zamian jest stanem **oczekiwanym**, a nie błędem. Ostrzeżenie
        # pojawia się tylko wtedy, gdy tekst nadal zawiera starą markę.
        remnants = installer.find_brand_remnants(original)
        if remnants:
            result.warnings.append(
                "playbook zawiera pozostałości starej marki: "
                + ", ".join(remnants[:3])
            )

    parsed = playbook.parse_playbook(rebranded)
    result.total_actions = len(parsed)

    options = installer.selected_option_names(selection)
    result.selected_options = options
    filtered = playbook.filter_actions(parsed, set(options))
    result.skipped_actions = len(parsed) - len(filtered)

    missing = _missing_programs(filtered, executables)
    result.missing_programs = missing
    if missing:
        result.warnings.append(
            "brak programów wymaganych przez playbook: " + ", ".join(missing)
        )

    # Skrypty pomocnicze też muszą być po rebrandzie — instalator uruchamia je
    # z katalogu źródłowego, więc przygotowujemy ich kopie w katalogu roboczym.
    if stage:
        staging = _stage_executables(root, executables, result)
        result.executables_dir = staging or str(executables)
    else:
        result.executables_dir = str(executables)
    result.actions = filtered
    return result


def _missing_programs(
    actions: list[PlaybookAction], executables: pathlib.Path
) -> list[str]:
    """Pliki z akcji ``!run`` (``exeDir: true``), których brakuje w playbooku.

    Bez tego sprawdzenia brakujący plik ujawniał się dopiero w trakcie
    instalacji jako „nie znaleziono programu”, po wykonaniu wcześniejszych
    akcji. Plan instalacji ma pokazywać taki błąd **przed** startem.
    """

    # Playbook w ``assets`` jest już zrebrandowany, ale katalog źródłowy może
    # mieć pliki pod starą nazwą — staging i tak je zmieni, więc brak pliku
    # zgłaszamy tylko wtedy, gdy nie ma żadnego z wariantów nazwy.
    original_names = {
        renamed: original for original, renamed in installer.FILENAME_RENAMES.items()
    }

    missing: set[str] = set()
    for action in actions:
        if action.tag != "run":
            continue
        if str(action.fields.get("exeDir") or "").strip().lower() not in (
            "true",
            "1",
            "yes",
            "on",
        ):
            continue
        exe = str(action.fields.get("exe") or "").strip()
        if not exe:
            continue
        candidates = {exe, original_names.get(exe, exe)}
        if not any((executables / name).is_file() for name in candidates):
            missing.add(exe)
    return sorted(missing)


def _stage_executables(
    root: pathlib.Path, executables: pathlib.Path, result: PreparedPlaybook
) -> str:
    """Kopiuje przepisywane skrypty do katalogu roboczego.

    Skrypty ``.ps1`` i ``.bat`` zawierają nazwy dzienników, kluczy rejestru i
    funkcji pomocniczych ze starą marką, więc muszą zostać przepisane przed
    uruchomieniem. Pliki binarne (``MinSudo.exe``) są kopiowane bez zmian,
    a katalog tapety i skrypt ją ustawiający są pomijane.

    Katalog roboczy jest czyszczony **przed** kopiowaniem, więc zawiera
    wyłącznie pliki z bieżącej wersji aplikacji.
    """

    staging = pathlib.Path(_staging_dir())
    try:
        # Katalog roboczy jest zawsze budowany od zera. Bez tego pliki ze
        # starej wersji aplikacji (np. dawny instalator zewnętrznego
        # narzędzia) zostawały w nim i były widoczne dla akcji ``!run``.
        if staging.is_dir():
            shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        result.warnings.append(f"nie udało się utworzyć katalogu roboczego: {exc}")
        return ""

    for path in sorted(executables.rglob("*")):
        relative = path.relative_to(executables)
        if installer.is_excluded_path(str(pathlib.Path("Executables") / relative)):
            continue
        # Nazwy plików i katalogów ze starą marką są zmieniane tak samo jak
        # przy eksporcie — inaczej akcja ``!run`` szukałaby pliku pod nazwą,
        # której w katalogu roboczym nie ma.
        parts = tuple(installer.FILENAME_RENAMES.get(p, p) for p in relative.parts)
        destination = staging.joinpath(*parts)
        try:
            if path.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix.lower() in installer.TEXT_SUFFIXES:
                content, _ = installer.apply_brand_replacements(_read_text(path))
                destination.write_text(content, encoding="utf-8", newline="\r\n")
            else:
                destination.write_bytes(path.read_bytes())
        except OSError as exc:
            result.warnings.append(f"{relative}: {exc}")
    return str(staging)


def _staging_dir() -> str:
    """Katalog roboczy z przepisanymi skryptami."""

    from . import settings

    return os.path.join(settings.config_dir(), "staging")


def _read_text(path: pathlib.Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    for encoding in ("utf-8", "cp1250", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def clean_staging() -> None:
    """Usuwa katalog roboczy (po instalacji i na zakończenie pracy aplikacji)."""

    path = _staging_dir()
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
