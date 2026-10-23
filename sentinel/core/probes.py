"""Sondy - odczyt aktualnego stanu systemu dla kazdej opcji.

Oryginal rozpoznawal stan przez szukanie podstringow w **zlokalizowanym**
wyjsciu ``netsh``/``sc``/``fsutil``. Na polskim Windows:

* ``is_network_discovery_disabled()`` szukal ``'UnicastResponseToMulticast'``
  w wyjsciu ``netsh advfirewall show currentprofile`` - polski netsh drukuje
  "Odpowiedź skierowana do rozgłaszania", wiec funkcja zawsze zwracala
  ``None``/``False``,
* ``is_remote_registry_disabled()`` szukal ``'DISABLED'``/``'STATE'``/
  ``'STOPPED'`` - polski ``sc query`` drukuje "ZATRZYMANA"/"STAN",
* ``is_last_access_disabled()`` szukal ``'1'`` w calym wyjsciu ``fsutil``,
  wiec lapalo sie na dowolna jedynke w tekscie,
* ``is_pua_enabled()`` szukal ``'2'`` w stdout - lapalo sie tez na ``12``
  albo na numery wersji,
* ``is_adguard_dns_active()`` nie miala ``return`` w jednej galezi, wiec
  zwracala ``None`` i toggle w UI zachowywal sie losowo.

Tu kazda sonda zwraca :class:`TriState`, czyta dane ze zrodel odpornych na
jezyk systemu (rejestr, CIM/PowerShell + JSON, kody wyjscia) i nigdy nie
zwraca ``None``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from . import actions as act
from . import exec as sx
from . import registry


@dataclass(frozen=True)
class Probe:
    """Baza sond."""

    describe: str = ""


@dataclass(frozen=True)
class RegProbe(Probe):
    """Stan z wartosci rejestru.

    ``expect`` moze byc pojedyncza wartoscia lub sekwencja wartosci
    akceptowanych jako "wlaczone". ``missing_means`` okresla stan, gdy
    wartosc w ogole nie istnieje (najczesciej domyslne zachowanie Windows).
    """

    root: str = "HKCU"
    subkey: str = ""
    name: str = ""
    expect: Any = 1
    missing_means: act.TriState = act.TriState.OFF
    invert: bool = False

    def read(self) -> act.TriState:
        value = registry.read_value(act.resolve_root(self.root), self.subkey, self.name)
        if value is None:
            return self.missing_means
        accepted = self.expect if isinstance(self.expect, tuple) else (self.expect,)
        matched = _loose_in(value.data, accepted)
        if self.invert:
            matched = not matched
        return act.TriState.ON if matched else act.TriState.OFF


def _loose_in(actual: Any, accepted: Sequence[Any]) -> bool:
    """Porownanie odporne na typy rejestru (DWORD vs napis vs lista)."""

    if actual is None:
        return False
    normalized = _normalize(actual)
    for candidate in accepted:
        if _normalize(candidate) == normalized:
            return True
    return False


def _normalize(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, (list, tuple)):
        return tuple(_normalize(v) for v in value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text.isdigit():
            return int(text)
        return text
    return value



# --------------------------------------------------------------------------- #
# Bufor uslug
# --------------------------------------------------------------------------- #
#
# Sondy uslug wywolywane osobno oznaczaly jedno uruchomienie PowerShell na
# kazda usluge (przy 20 sondach = 20 procesow po ~1,5 s). Ponizej czytamy
# wszystkie uslugi naraz i buforujemy wynik; ``invalidate_service_cache()``
# wywolywane jest przez silnik po kazdej zmianie.

_SERVICE_CACHE: dict[str, dict[str, Any]] | None = None

_SERVICES_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$rows = @()
foreach ($s in Get-CimInstance Win32_Service) {
    $rows += [pscustomobject]@{ Name = $s.Name; StartMode = $s.StartMode; State = $s.State }
}
[pscustomobject]@{ services = $rows } | ConvertTo-Json -Depth 4
'''


def service_snapshot(*, refresh: bool = False) -> dict[str, dict[str, Any]]:
    """Zwraca ``{nazwa_uslugi(malymi): {StartMode, State}}`` dla wszystkich uslug."""

    global _SERVICE_CACHE
    if _SERVICE_CACHE is not None and not refresh:
        return _SERVICE_CACHE

    data, _ = sx.run_ps_json(_SERVICES_SCRIPT, timeout=180, label="stan uslug systemowych")
    snapshot: dict[str, dict[str, Any]] = {}
    if isinstance(data, dict):
        rows = data.get("services") or []
        if isinstance(rows, dict):  # ConvertTo-Json zwija pojedynczy element do obiektu
            rows = [rows]
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = str(row.get("Name") or "").strip()
            if not name:
                continue
            snapshot[name.lower()] = {
                "StartMode": str(row.get("StartMode") or ""),
                "State": str(row.get("State") or ""),
            }
    _SERVICE_CACHE = snapshot
    return snapshot


def invalidate_service_cache() -> None:
    """Wymusza ponowny odczyt uslug przy nastepnej sondzie."""

    global _SERVICE_CACHE
    _SERVICE_CACHE = None



@dataclass(frozen=True)
class MultiRegProbe(Probe):
    """Wszystkie wskazane sondy musza zwrocic ON (albo wszystkie OFF)."""

    probes: tuple[Probe, ...] = ()

    def read(self) -> act.TriState:
        if not self.probes:
            return act.TriState.UNKNOWN
        states = [p.read() for p in self.probes]
        if all(s is act.TriState.ON for s in states):
            return act.TriState.ON
        if all(s is act.TriState.OFF for s in states):
            return act.TriState.OFF
        return act.TriState.UNKNOWN


@dataclass(frozen=True)
class AnyRegProbe(Probe):
    """Wystarczy jedna sonda ON (np. policy albo biezace ustawienie)."""

    probes: tuple[Probe, ...] = ()

    def read(self) -> act.TriState:
        states = [p.read() for p in self.probes]
        if any(s is act.TriState.ON for s in states):
            return act.TriState.ON
        if all(s is act.TriState.OFF for s in states):
            return act.TriState.OFF
        return act.TriState.UNKNOWN


@dataclass(frozen=True)
class ServiceProbe(Probe):
    """Stan uslugi systemowej (tryb startu + czy dziala).

    Uzywa CIM zamiast parsowania ``sc query``, wiec nie zalezy od jezyka.
    """

    service: str = ""
    expect_start: str = "Disabled"
    expect_running: bool | None = None

    def read(self) -> act.TriState:
        data = service_snapshot().get(self.service.lower())
        if data is None:
            return act.TriState.UNKNOWN
        if isinstance(data, str) and data.strip().upper() == "MISSING":
            return act.TriState.UNKNOWN
        if not isinstance(data, dict):
            return act.TriState.UNKNOWN
        start_mode = str(data.get("StartMode") or "").strip()
        state = str(data.get("State") or "").strip()
        if not start_mode and not state:
            return act.TriState.UNKNOWN
        matches = start_mode.lower() == self.expect_start.lower()
        if self.expect_running is not None:
            running = state.lower() == "running"
            matches = matches and (running == self.expect_running)
        return act.TriState.ON if matches else act.TriState.OFF


# --------------------------------------------------------------------------- #
# Bufor zadan harmonogramu
# --------------------------------------------------------------------------- #

_TASK_CACHE: dict[str, str] | None = None

_TASKS_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
$rows = @()
foreach ($t in Get-ScheduledTask) {
    $rows += [pscustomobject]@{ Path = $t.TaskPath; Name = $t.TaskName; State = "$($t.State)" }
}
[pscustomobject]@{ tasks = $rows } | ConvertTo-Json -Depth 4
'''


def _task_key(task_path: str, task_name: str) -> str:
    path = (task_path or "\\").strip()
    if not path.endswith("\\"):
        path += "\\"
    return (path + (task_name or "")).lower()


def task_snapshot(*, refresh: bool = False) -> dict[str, str]:
    """Zwraca ``{"sciezka\\nazwa": "stan"}`` dla wszystkich zadan harmonogramu."""

    global _TASK_CACHE
    if _TASK_CACHE is not None and not refresh:
        return _TASK_CACHE

    data, _ = sx.run_ps_json(_TASKS_SCRIPT, timeout=240, label="stan zadan harmonogramu")
    snapshot: dict[str, str] = {}
    if isinstance(data, dict):
        rows = data.get("tasks") or []
        if isinstance(rows, dict):
            rows = [rows]
        for row in rows:
            if not isinstance(row, dict):
                continue
            key = _task_key(str(row.get("Path") or "\\"), str(row.get("Name") or ""))
            snapshot[key] = str(row.get("State") or "").strip().lower()
    _TASK_CACHE = snapshot
    return snapshot


def invalidate_task_cache() -> None:
    """Wymusza ponowny odczyt zadan przy nastepnej sondzie."""

    global _TASK_CACHE
    _TASK_CACHE = None


@dataclass(frozen=True)
class TaskProbe(Probe):
    """Stan zaplanowanego zadania (istnieje + wlaczone)."""

    task_path: str = "\\"
    task_name: str = ""
    expect_enabled: bool = True

    def read(self) -> act.TriState:
        """Stan zadania z buforowanej listy (jedno wywolanie na wszystkie sondy)."""

        states = task_snapshot()
        key = _task_key(self.task_path, self.task_name)
        state = states.get(key)
        if state is None:
            # Zadania moze nie byc w tej sciezce - szukamy po samej nazwie.
            candidates = [v for k, v in states.items() if k.endswith("\\" + self.task_name.lower())]
            state = candidates[0] if candidates else None
        if state is None:
            return act.TriState.OFF if self.expect_enabled else act.TriState.ON
        enabled = state in ("ready", "running", "queued")
        return act.TriState.ON if enabled == self.expect_enabled else act.TriState.OFF


@dataclass(frozen=True)
class PsProbe(Probe):
    """Stan z wyrazenia PowerShell zwracajacego JSON ``true``/``false``."""

    script: str = ""
    timeout: float = 60.0

    def read(self) -> act.TriState:
        data, result = sx.run_ps_json(self.script, timeout=self.timeout, label=self.describe or "sonda")
        if isinstance(data, bool):
            return act.TriState.ON if data else act.TriState.OFF
        if isinstance(data, str):
            text = data.strip().lower()
            if text in ("true", "1", "yes", "enabled", "on"):
                return act.TriState.ON
            if text in ("false", "0", "no", "disabled", "off"):
                return act.TriState.OFF
            if text in ("unknown", "missing", ""):
                return act.TriState.UNKNOWN
        if isinstance(data, int):
            return act.TriState.ON if data else act.TriState.OFF
        return act.TriState.UNKNOWN


@dataclass(frozen=True)
class DefenderProbe(Probe):
    """Stan pola Microsoft Defender (odczyt przez buforowany :mod:`defender`)."""

    field: str = ""
    expect: Any = True

    def read(self) -> act.TriState:
        from . import defender

        status = defender.status()
        if not status.available:
            return act.TriState.UNKNOWN
        actual = getattr(status, self.field, None)
        if actual is None:
            return act.TriState.UNKNOWN
        accepted = self.expect if isinstance(self.expect, tuple) else (self.expect,)
        matched = any(_normalize(actual) == _normalize(candidate) for candidate in accepted)
        return act.TriState.ON if matched else act.TriState.OFF


@dataclass(frozen=True)
class AsrProbe(Probe):
    """Stan reguly ASR (0 wylaczona, 1 audyt, 2 blokowanie)."""

    rule: str = ""
    expect: tuple[int, ...] = (2,)

    def read(self) -> act.TriState:
        from . import defender

        status = defender.status()
        if not status.available:
            return act.TriState.UNKNOWN
        action = status.asr.get(self.rule)
        if action is None:
            return act.TriState.OFF
        return act.TriState.ON if action.value in self.expect else act.TriState.OFF


@dataclass(frozen=True)
class CallbackProbe(Probe):
    """Sonda wykonujaca dowolna funkcje Pythona zwracajaca :class:`TriState`."""

    handler: Callable[[], act.TriState] | None = None

    def read(self) -> act.TriState:
        if self.handler is None:
            return act.TriState.UNKNOWN
        try:
            value = self.handler()
        except Exception:
            return act.TriState.UNKNOWN
        if isinstance(value, act.TriState):
            return value
        if value is None:
            return act.TriState.UNKNOWN
        return act.TriState.ON if value else act.TriState.OFF


def read_probe(probe: Probe | None) -> act.TriState:
    """Bezpieczny odczyt dowolnej sondy (nigdy nie rzuca wyjatku)."""

    if probe is None:
        return act.TriState.UNKNOWN
    try:
        state = probe.read()  # type: ignore[attr-defined]
    except Exception:
        return act.TriState.UNKNOWN
    return state if isinstance(state, act.TriState) else act.TriState.UNKNOWN
