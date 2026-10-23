r"""Wbudowany instalator: plan i wykonanie bez eksportu playbooka.

Aplikacja **nie generuje** już ``playbook.conf`` ani ``custom.yml``. Playbook
jest dołączony do programu jako dane (``assets/playbook``); instalator czyta
go, przepisuje markę, filtruje akcje według wyboru użytkownika i wykonuje je
bezpośrednio — dokładnie to, co robił kreator AME Wizard, ale bez zewnętrznego
programu i bez katalogu pośredniego.

Ten moduł buduje wyłącznie **plan** (nic nie wykonuje): etapy, liczbę akcji,
ocenę optymalizacji i ostrzeżenia. Wykonanie należy do
:class:`sentinel.ui.workers.NativeInstallWorker`.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

from . import installer, playbook_build

# Waga decyzji w ocenie optymalizacji. Wartości odpowiadają sile wpływu na
# system, a nie liczbie akcji — usunięcie Edge czy wyłączenie Defendera waży
# więcej niż ukrycie jednego przycisku na pasku zadań.
WEIGHTS: dict[str, int] = {
    "disable_defender": 16,
    "disable_uac": 10,
    "remove_edge": 12,
    "disable_printing": 5,
    "cleanup_taskbar": 7,
    "remove_onedrive": 8,
    "remove_teams": 6,
    "remove_wsl": 7,
    "remove_photos": 4,
    "remove_xbox": 5,
    "remove_ai": 12,
}

MAX_WEIGHT = sum(WEIGHTS.values())


def bundled_source() -> str:
    """Katalog z playbookiem dołączonym do aplikacji (źródła i build)."""

    candidates: list[str] = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(os.path.join(meipass, "playbook"))
        candidates.append(os.path.join(meipass, "assets", "playbook"))
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.path.join(here, "assets", "playbook"))
    candidates.append(os.path.join(os.path.dirname(here), "assets", "playbook"))
    candidates.append(os.path.join(os.getcwd(), "assets", "playbook"))
    for path in candidates:
        if os.path.isfile(os.path.join(path, "Configuration", "custom.yml")):
            return path
    return ""


@dataclass(frozen=True)
class Stage:
    """Etap instalacji (odpowiada ``writeStatus`` w playbooku)."""

    title: str
    actions: int = 0


@dataclass
class NativePlan:
    """Plan instalacji zbudowany z wyboru użytkownika."""

    selection: dict[str, dict[str, bool]] = field(default_factory=dict)
    stages: list[Stage] = field(default_factory=list)
    option_names: list[str] = field(default_factory=list)
    actions: int = 0
    total_actions: int = 0
    score: int = 0
    risky: list[str] = field(default_factory=list)
    restarts: list[str] = field(default_factory=list)
    source: str = ""
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.stages) and not self.problems


def optimization_score(selection: dict[str, dict[str, bool]]) -> int:
    """Ocena 0-100: jak dużą część wpływu na system obejmuje wybór."""

    gained = 0
    for page in installer.PAGES:
        states = selection.get(page.id) or {}
        for toggle in page.toggles:
            if bool(states.get(toggle.name, toggle.default)):
                gained += WEIGHTS.get(toggle.name, 0)
    return max(0, min(100, round(gained * 100 / MAX_WEIGHT)))


def _stages(actions: list) -> list[Stage]:
    """Grupuje akcje według etapów ``writeStatus`` (kolejność zachowana)."""

    result: list[Stage] = []
    current_title = ""
    current_count = 0
    for action in actions:
        if action.tag == "writeStatus":
            if current_title:
                result.append(Stage(current_title, current_count))
            current_title = str(action.fields.get("status") or "")
            current_count = 0
            continue
        current_count += 1
    if current_title:
        result.append(Stage(current_title, current_count))
    if not result and actions:
        result.append(Stage("Instalacja", len(actions)))
    return result


def build_plan(selection: dict[str, dict[str, bool]]) -> NativePlan:
    """Buduje plan bez wykonywania czegokolwiek (i bez kopiowania plików)."""

    plan = NativePlan(selection=selection, source=bundled_source())
    if not plan.source:
        plan.problems.append(
            "brak dołączonego playbooka (assets/playbook) — instalator nie ma danych do wykonania"
        )
        return plan

    plan.problems.extend(installer.validate_selection(selection))
    summary = installer.selection_summary(selection)
    plan.option_names = list(summary["option_names"])
    plan.score = optimization_score(selection)
    plan.risky = list(summary["risky"])
    plan.restarts = list(summary["restart"])

    try:
        prepared = playbook_build.prepare(plan.source, selection, stage=False)
    except Exception as exc:  # pragma: no cover - zależy od danych wejściowych
        plan.problems.append(f"nie udało się przygotować instalacji: {exc}")
        return plan

    if not prepared.ok:
        plan.problems.extend(
            prepared.warnings or ["playbook nie zawiera akcji do wykonania"]
        )
        return plan

    plan.stages = _stages(prepared.actions)
    plan.actions = len(prepared.actions)
    plan.total_actions = prepared.total_actions
    return plan


def prepare(
    selection: dict[str, dict[str, bool]], *, stage: bool = True
) -> playbook_build.PreparedPlaybook:
    """Przygotowuje akcje do wykonania (bez zapisywania plików wynikowych).

    ``stage=False`` pomija kopiowanie skryptów do katalogu roboczego — używane
    przy tworzeniu migawki stanu, gdzie liczy się tylko lista akcji.
    """

    source = bundled_source()
    if not source:
        raise FileNotFoundError("brak dołączonego playbooka w assets/playbook")
    return playbook_build.prepare(source, selection, stage=stage)
