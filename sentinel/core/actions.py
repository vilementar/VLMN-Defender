"""Akcje (zmiany) i sondy (odczyt stanu) uzywane przez rejestr opcji.

Oryginal trzymal dwie sztywne mapy: ``OPTION_DESCRIPTIONS`` i ``ACTION_MAP``
z gotowymi stringami polecen. To uniemozliwialo:

* wycofanie zmiany (brak informacji co bylo przed),
* rozroznienie "opcja wylaczona" od "nie da sie sprawdzic",
* dodanie opcji bez kopiowania stringow polecen.

Tu kazda opcja opisuje liste akcji (``RegAction``, ``PsAction``, ...) i sonde
(``RegProbe``, ``ServiceProbe``, ...). Wszystko jest wykonywane przez
:mod:`sentinel.core.exec`, wiec bez ``shell=True`` i z timeoutami.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any, Callable, Sequence

from .. import i18n
from . import exec as sx
from . import registry


class TriState(enum.Enum):
    """Stan opcji: wlaczona, wylaczona, albo nieznany/niedostepny."""

    ON = "on"
    OFF = "off"
    UNKNOWN = "unknown"

    def __bool__(self) -> bool:  # pragma: no cover - wygoda w UI
        return self is TriState.ON


ROOTS = {"HKLM": registry.HKLM, "HKCU": registry.HKCU, "HKU": registry.HKU}


def resolve_root(name: str) -> int:
    root = ROOTS.get(name.upper())
    if root is None:
        raise ValueError(f"nieznany glowny klucz rejestru: {name}")
    return root


# --------------------------------------------------------------------------- #
# Akcje
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Action:
    """Baza dla wszystkich rodzajow zmian.

    ``describe()`` zwraca **techniczny** opis operacji (sciezka rejestru, nazwa
    uslugi, GUID reguly, polecenie). Jest on celowo neutralny jezykowo: do
    dziennika trafja konkretna informacja "co zostalo zmienione", a nie zdanie
    w jednym jezyku, ktore trzeba by tlumaczyc i ktore mowi mniej niz sama
    sciezka klucza. Komunikaty skierowane do uzytkownika tlumaczy
    :mod:`sentinel.i18n`.
    """

    label: str = ""

    def describe(self) -> str:
        return self.label or self.__class__.__name__


@dataclass(frozen=True)
class RegAction(Action):
    """Zapis (lub usuniecie) pojedynczej wartosci rejestru."""

    root: str = "HKCU"
    subkey: str = ""
    name: str = ""
    value: Any = None
    vtype: int = registry.REG_DWORD
    delete: bool = False

    def describe(self) -> str:
        target = registry.key_path(resolve_root(self.root), self.subkey, self.name)
        return f"delete {target}" if self.delete else f"set {target} = {self.value!r}"


@dataclass(frozen=True)
class PsAction(Action):
    """Skrypt PowerShell (wykonywany przez ``-EncodedCommand``)."""

    script: str = ""
    timeout: float = sx.PS_TIMEOUT

    def describe(self) -> str:
        return self.label or "powershell"


@dataclass(frozen=True)
class ShellAction(Action):
    """Polecenie wbudowane Windows (``reg``, ``netsh``, ``fsutil``, ``powercfg``)."""

    command: str = ""
    timeout: float = sx.DEFAULT_TIMEOUT

    def describe(self) -> str:
        return self.label or self.command


@dataclass(frozen=True)
class ServiceAction(Action):
    """Zmiana trybu startu / zatrzymanie uslugi systemowej."""

    service: str = ""
    start: str = "disabled"  # disabled | auto | demand
    stop: bool = True

    def describe(self) -> str:
        prefix = "stop + " if self.stop else ""
        return f"{prefix}service {self.service} start={self.start}"


@dataclass(frozen=True)
class DefenderAction(Action):
    """Zmiana pojedynczej preferencji Microsoft Defender."""

    preference: str = ""
    value: Any = None

    def describe(self) -> str:
        return f"Set-MpPreference -{self.preference} {self.value!r}"


@dataclass(frozen=True)
class AsrAction(Action):
    """Wlaczenie/wylaczenie reguly Attack Surface Reduction."""

    rule: str = ""
    action: int = 0  # 0 wylaczone, 1 audyt, 2 blokowanie

    def describe(self) -> str:
        modes = {0: "Disabled", 1: "Audit", 2: "Block"}
        from . import defender

        guid = (defender.ASR_BY_KEY.get(self.rule).guid if self.rule in defender.ASR_BY_KEY else self.rule)
        return f"ASR {guid} = {modes.get(self.action, self.action)}"


@dataclass(frozen=True)
class TaskAction(Action):
    """Wlaczenie/wylaczenie zaplanowanego zadania systemowego."""

    task: str = ""
    enable: bool = True

    def describe(self) -> str:
        return f"schtasks {'/enable' if self.enable else '/disable'} {self.task}"


@dataclass(frozen=True)
class CallbackAction(Action):
    """Dowolna funkcja Pythona (np. caly modul DNS z walidacja)."""

    handler: Callable[[], sx.Result] | None = None

    def describe(self) -> str:
        return self.label or "callback"


def execute(action: Action) -> sx.Result:
    """Wykonuje pojedyncza akcje i zwraca :class:`sentinel.core.exec.Result`."""

    if isinstance(action, RegAction):
        return _execute_reg(action)
    if isinstance(action, PsAction):
        return sx.run_ps(action.script, timeout=action.timeout, label=action.describe())
    if isinstance(action, ShellAction):
        return sx.run_shell(action.command, timeout=action.timeout)
    if isinstance(action, ServiceAction):
        return _execute_service(action)
    if isinstance(action, DefenderAction):
        from . import defender

        return defender.set_preference(action.preference, action.value)
    if isinstance(action, AsrAction):
        from . import defender

        return defender.set_asr_rule(action.rule, defender.AsrAction(action.action))
    if isinstance(action, TaskAction):
        return _execute_task(action)
    if isinstance(action, CallbackAction):
        if action.handler is None:
            return sx.Result(False, action.describe(), error=i18n.t("brak implementacji"))
        try:
            return action.handler()
        except Exception as exc:  # pragma: no cover - obrona przed crashem UI
            return sx.Result(False, action.describe(), error=str(exc))
    return sx.Result(False, str(action), error=i18n.t("nieobsługiwana akcja: {name}", name=type(action).__name__))


def execute_all(actions: Sequence[Action]) -> list[sx.Result]:
    """Wykonuje akcje po kolei, zwraca liste rezultatow (bez przerywania)."""

    return [execute(action) for action in actions]


def _execute_reg(action: RegAction) -> sx.Result:
    root = resolve_root(action.root)
    target = registry.key_path(root, action.subkey, action.name)
    if action.delete:
        ok = registry.delete_value(root, action.subkey, action.name)
        return sx.Result(ok, target, error="" if ok else i18n.t("brak uprawnień do usunięcia wartości"))
    ok = registry.write(root, action.subkey, action.name, action.value, action.vtype)
    if not ok:
        return sx.Result(False, target, error=i18n.t("brak uprawnień do zapisu"))
    # Weryfikacja przez odczyt zwrotny - rejestr moze byc chroniony przez
    # Tamper Protection albo zasloniety przez policy, wtedy zapis "udaje sie",
    # ale wartosc pozostaje stara.
    actual = registry.read(root, action.subkey, action.name, None)
    if actual != action.value:
        return sx.Result(
            False,
            target,
            returncode=1,
            error=i18n.t(
                "zapisano, ale odczyt zwraca {actual} (oczekiwano {expected}) — prawdopodobnie "
                "blokuje to zasada grupowa lub ochrona systemu",
                actual=repr(actual),
                expected=repr(action.value),
            ),
        )
    return sx.Result(True, target, stdout=f"{target} = {action.value!r}")


def _execute_service(action: ServiceAction) -> sx.Result:
    """Zmienia tryb startu usługi i opcjonalnie ją zatrzymuje.

    ``sc.exe`` wymaga **dwóch** argumentów: ``start=`` i wartość. Podanie
    jednego napisu ``"start= disabled"`` kończyło się błędem
    ``Invalid start= field`` — dlatego żadna usługa nie zmieniała trybu.
    Brak usługi (kod 1060) traktujemy jako pominięcie, nie błąd: część
    składników jest po prostu nieobecna w danej edycji Windows.
    """

    service = action.service
    results: list[sx.Result] = []
    if action.stop:
        stop = sx.run(["sc.exe", "stop", service], timeout=30, label=f"sc stop {service}")
        # 1062 = usługa już zatrzymana, 1060 = usługa nie istnieje.
        if stop.ok or stop.returncode in (1060, 1062):
            results.append(sx.Result(True, stop.command, stdout=i18n.t("usługa zatrzymana")))
        else:
            results.append(stop)

    config = sx.run(
        ["sc.exe", "config", service, "start=", action.start],
        timeout=30,
        label=f"sc config {service} start= {action.start}",
    )
    if not config.ok:
        # Niektóre wersje przyjmują ``start=disabled`` bez spacji.
        config = sx.run(
            ["sc.exe", "config", service, f"start={action.start}"],
            timeout=30,
            label=f"sc config {service} start={action.start}",
        )
    if config.returncode == 1060:
        return sx.Result(
            False,
            config.command,
            skipped=True,
            reason=i18n.t("usługa {name} nie istnieje w tym systemie", name=service),
        )
    if config.returncode == 5:
        return sx.Result(
            False,
            config.command,
            error=i18n.t(
                "brak uprawnień do zmiany usługi {name} — uruchom aplikację jako administrator",
                name=service,
            ),
        )
    results.append(config)
    failed = next((r for r in results if not r.ok), None)
    return failed or results[-1]


def _execute_task(action: TaskAction) -> sx.Result:
    verb = "/enable" if action.enable else "/disable"
    result = sx.run(
        ["schtasks.exe", "/change", "/tn", action.task, verb],
        timeout=30,
        label=f"schtasks {verb} {action.task}",
    )
    if result.ok:
        return result
    # Część zadań systemowych jest chroniona albo ma inną ścieżkę — wtedy
    # szukamy po nazwie w całym harmonogramie i zmieniamy stan przez cmdlet.
    verb_ps = "Enable-ScheduledTask" if action.enable else "Disable-ScheduledTask"
    script = (
        "$ErrorActionPreference='Stop'\n"
        f"$t = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object {{ $_.TaskName -eq '{action.task}' }})\n"
        "if (-not $t) { 'NOT_FOUND'; exit 0 }\n"
        f"$t | {verb_ps} | Out-Null\n"
        "'DONE'"
    )
    fallback = sx.run_ps(script, timeout=60, label=f"ustawianie zadania {action.task}")
    if "NOT_FOUND" in (fallback.stdout or ""):
        return sx.Result(
            False,
            fallback.command,
            skipped=True,
            reason=i18n.t("zadanie {name} nie istnieje w tym systemie", name=action.task),
        )
    return fallback
