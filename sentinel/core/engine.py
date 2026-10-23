"""Silnik aplikacji: laczy katalog opcji z wykonaniem, kopia i dziennikiem.

Oryginal mial klase ``QuickActionThread`` odpalajaca surowe stringi polecen
przez ``shell=True`` i ``StateCheckThread`` wywolujaca **siedem** osobnych
procesow ``powershell.exe`` przy kazdym odswiezeniu (kazdy ~2 s, razem ~15 s
zablokowanego UI). Tu:

* stany opcji czyta sie partiami (Defender raz, zapora raz, DNS raz) i buforuje,
* wykonanie idzie przez :mod:`sentinel.core.actions` (bez ``shell=True``),
* przed zmiana zapisuje sie kopia stanu (:mod:`sentinel.core.backup`),
* kazda operacja trafia do dziennika (:mod:`sentinel.core.settings`),
* po zmianie stan jest weryfikowany odczytem zwrotnym.
"""

from __future__ import annotations

import importlib
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from .. import i18n
from . import actions as act
from . import backup
from . import catalog
from . import probes
from . import settings

TriState = act.TriState


@dataclass
class OptionResult:
    """Wynik zastosowania jednej opcji."""

    option_id: str
    title: str
    enabled: bool | None
    ok: bool
    details: list[str] = field(default_factory=list)
    state: TriState = TriState.UNKNOWN
    requires_restart: bool = False
    restored_from_backup: bool = False

    @property
    def summary(self) -> str:
        if self.details:
            return "; ".join(self.details)
        return i18n.t("zastosowano") if self.ok else i18n.t("nie powiodło się")


@dataclass
class BulkResult:
    """Wynik operacji zbiorczej (preset / zastosuj wszystko)."""

    results: list[OptionResult] = field(default_factory=list)
    restore_point: OptionResult | None = None
    duration_seconds: float = 0.0

    @property
    def succeeded(self) -> int:
        return sum(1 for r in self.results if r.ok)

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if not r.ok)

    @property
    def needs_restart(self) -> bool:
        return any(r.requires_restart for r in self.results)

    @property
    def all_ok(self) -> bool:
        return bool(self.results) and self.failed == 0


class StateCache:
    """Bufor stanow wymagajacych kosztownych wywolan (Defender, zapora, DNS).

    Bez tego odczyt 109 opcji oznaczalby ponad sto wywolan PowerShell.
    Bufor jest wazny ``ttl`` sekund i odswiezany jawnie po zmianach.
    """

    def __init__(self, ttl: float = 120.0) -> None:
        self.ttl = ttl
        self._defender = None
        self._defender_at = 0.0
        self._firewall = None
        self._firewall_at = 0.0
        self._network = None
        self._network_at = 0.0

    def invalidate(self) -> None:
        """Porzuca wszystkie bufory (wlasne i modulow core) po zmianie stanu."""

        self._defender_at = self._firewall_at = self._network_at = 0.0
        self._defender = self._firewall = self._network = None
        probes.invalidate_service_cache()
        probes.invalidate_task_cache()

        # Moduly core buforuja stan, bo jego odczyt przez CIM trwa sekundy.
        # Po zastosowaniu zmiany trzeba wymusic ponowny odczyt.
        for module_name in ("defender", "firewall", "dns", "netinfo"):
            module = importlib.import_module(f"sentinel.core.{module_name}")
            invalidate = getattr(module, "invalidate_cache", None)
            if callable(invalidate):
                invalidate()

    def defender(self):
        from . import defender

        now = time.monotonic()
        if self._defender is None or (now - self._defender_at) > self.ttl:
            self._defender = defender.status()
            self._defender_at = now
        return self._defender

    def firewall(self):
        from . import firewall

        now = time.monotonic()
        if self._firewall is None or (now - self._firewall_at) > self.ttl:
            self._firewall = firewall.state()
            self._firewall_at = now
        return self._firewall

    def network(self) -> dict:
        from . import dns

        now = time.monotonic()
        if self._network is None or (now - self._network_at) > self.ttl:
            self._network = dns.current_state()
            self._network_at = now
        return self._network


CACHE = StateCache()


def read_state(option: catalog.Option) -> TriState:
    """Odczytuje stan jednej opcji (z buforem dla drogich sond)."""

    if option.probe is None:
        return TriState.UNKNOWN
    return probes.read_probe(option.probe)


def read_states(options: Iterable[catalog.Option]) -> dict[str, TriState]:
    """Odczytuje stany wielu opcji z grupowaniem kosztownych wywolan."""

    options = list(options)
    needs_defender = any(isinstance(o.probe, (probes.DefenderProbe, probes.AsrProbe)) for o in options)
    needs_firewall = any(
        isinstance(o.probe, probes.CallbackProbe) and o.probe.describe in ("zapora", "wykrywanie sieci", "udostępnianie")
        for o in options
    )
    needs_network = any(
        isinstance(o.probe, probes.CallbackProbe) and "adguard" in (o.probe.describe or "").lower()
        for o in options
    )
    needs_dns_any = any(
        isinstance(o.probe, probes.CallbackProbe) and "dns" in (o.probe.describe or "").lower()
        for o in options
    )

    # Jedno wywolanie na modul zamiast jednego na opcje.
    if needs_defender:
        CACHE.defender()
    if needs_firewall:
        CACHE.firewall()
    if needs_network or needs_dns_any:
        CACHE.network()

    states: dict[str, TriState] = {}
    for option in options:
        states[option.id] = read_state(option)
    return states


def apply_option(
    option: catalog.Option,
    enabled: bool,
    *,
    use_backup: bool = True,
    log: Callable[[str], None] | None = None,
    store: settings.Settings | None = None,
) -> OptionResult:
    """Stosuje opcje i zwraca wynik wraz ze zweryfikowanym stanem."""

    actions = option.actions_for(enabled)
    result = OptionResult(
        option_id=option.id,
        title=option.title,
        enabled=enabled,
        ok=False,
        requires_restart=option.requires_restart,
    )
    if not actions:
        result.details.append(
            i18n.t(
                "brak akcji dla stanu {state} — ta opcja jest jednokierunkowa (np. operacja jednorazowa)",
                state=i18n.t("włączonego") if enabled else i18n.t("wyłączonego"),
            )
        )
        _log(result, log)
        return result

    if use_backup and enabled:
        # Brak zapisu kopii nie może przerwać operacji zbiorczej: pojedyncza
        # opcja bez kopii jest lepsza niż 55 niezastosowanych pozostałych.
        # Problem trafia do szczegółów wyniku, więc użytkownik go widzi.
        try:
            backup.create(option.id, option.on, option.off, note=option.title)
        except Exception as exc:  # pragma: no cover - zależy od systemu plików
            result.details.append(
                i18n.t("nie udało się zapisać kopii stanu: {exc}", exc=exc)
            )

    failures: list[str] = []
    skipped: list[str] = []
    for action in actions:
        try:
            outcome = act.execute(action)
        except Exception as exc:  # pragma: no cover - obrona przed crashem watku
            # Nieobsłużony wyjątek akcji przerywał całą operację zbiorczą
            # i dawał mylące „0 pomyślnie, 1 z błędem" bez przyczyny.
            failures.append(f"{action.describe()}: {type(exc).__name__}: {exc}")
            continue
        if outcome.ok:
            if outcome.stdout:
                result.details.append(outcome.stdout.strip()[:200])
            else:
                result.details.append(action.describe())
        elif outcome.skipped:
            # Składnik nieobecny w tej edycji Windows (np. usługa Fax, grupa
            # reguł zapory) nie jest błędem — opcja po prostu nie ma czego
            # zmienić. Wcześniej takie akcje liczyły się jako porażka.
            skipped.append(f"{action.describe()}: {outcome.message}")
        else:
            failures.append(f"{action.describe()}: {outcome.message}")

    result.ok = not failures
    if failures:
        result.details.extend(failures)
    if skipped:
        result.details.append(
            i18n.t(
                "pominięto {count} akcji nieobsługiwanych w tym systemie",
                count=len(skipped),
            )
        )
        # Gdy wszystkie akcje zostały pominięte (składnik nie istnieje
        # w tej edycji Windows), opcja jest „nie dotyczy", nie „błąd".
        if not failures and len(skipped) == len(actions):
            result.ok = True

    # Weryfikacja po zmianie: stan musi faktycznie sie zmienic.
    CACHE.invalidate()
    state = read_state(option) if option.probe is not None else TriState.UNKNOWN
    result.state = state
    if option.probe is not None and (failures or skipped):
        # Gdy akcje się nie powiodły, nie dokładamy drugiego, mylącego
        # komunikatu o stanie — prawdziwa przyczyna jest już w szczegółach.
        pass
    elif option.probe is not None:
        expected = TriState.ON if enabled else TriState.OFF
        if state is TriState.UNKNOWN:
            result.details.append(i18n.t("nie udało się odczytać stanu po zmianie"))
        elif state is not expected:
            result.ok = False
            result.details.append(
                i18n.t(
                    "system zgłasza stan {state} mimo wykonania poleceń — "
                    "zmianę prawdopodobnie blokuje zasada grupowa, ochrona systemu lub brak uprawnień",
                    state=i18n.t("WŁĄCZONE" if state is TriState.ON else "WYŁĄCZONE"),
                )
            )

    _persist_state(option.id, state, store)
    _log(result, log)
    return result


def revert_option(option: catalog.Option, *, log: Callable[[str], None] | None = None) -> OptionResult:
    """Wycofuje zmiane, odtwarzajac zapisana migawke stanu (a nie domyslne Windows)."""

    result = OptionResult(option_id=option.id, title=option.title, enabled=None, ok=False)
    ok, message = backup.restore(option.id)
    result.ok = ok
    result.restored_from_backup = True
    result.details.append(message)
    if not ok:
        # Jesli nie ma migawki, probujemy zwyklego wylaczenia opcji.
        fallback = apply_option(option, False, use_backup=False, log=None)
        result.ok = fallback.ok
        result.details.extend(fallback.details)
        result.details.append(i18n.t("brak kopii — użyto domyślnych wartości wyłączających"))
    CACHE.invalidate()
    state = read_state(option) if option.probe is not None else TriState.UNKNOWN
    result.state = state
    _persist_state(option.id, state, None)
    _log(result, log)
    return result


def apply_preset(
    *,
    include_risky: bool = False,
    create_restore_point: bool = True,
    progress: Callable[[int, int, catalog.Option], None] | None = None,
    log: Callable[[str], None] | None = None,
) -> BulkResult:
    """Stosuje zestaw zalecanych opcji (bez ryzykownych, chyba ze zaznaczono)."""

    started = time.monotonic()
    bulk = BulkResult()
    options = catalog.preset_options(include_risky=include_risky)
    # Jeden obiekt ustawien na cala operacje - bez 50 zapisow pliku po drodze.
    store = settings.load()

    if create_restore_point:
        from . import shell_ops

        rp = shell_ops.create_restore_point("VLMN Sentinel — przed zmianami zbiorczymi")
        bulk.restore_point = OptionResult(
            option_id="create_restore_point",
            title="Punkt przywracania systemu",
            enabled=True,
            ok=rp.ok,
            details=[rp.message or rp.stdout or "utworzono"],
        )
        _log(bulk.restore_point, log)

    total = len(options)
    for index, option in enumerate(options, start=1):
        if progress:
            progress(index, total, option)
        result = apply_option(option, True, log=log, store=store)
        bulk.results.append(result)

    settings.save(store)
    CACHE.invalidate()
    bulk.duration_seconds = round(time.monotonic() - started, 2)
    return bulk


def apply_many(
    options: Sequence[catalog.Option],
    enabled: bool,
    *,
    progress: Callable[[int, int, catalog.Option], None] | None = None,
    log: Callable[[str], None] | None = None,
) -> BulkResult:
    """Stosuje dowolna liste opcji (uzywane przez 'zaznaczone' w zakladce)."""

    started = time.monotonic()
    bulk = BulkResult()
    total = len(options)
    store = settings.load()
    for index, option in enumerate(options, start=1):
        if progress:
            progress(index, total, option)
        bulk.results.append(apply_option(option, enabled, log=log, store=store))
    settings.save(store)
    CACHE.invalidate()
    bulk.duration_seconds = round(time.monotonic() - started, 2)
    return bulk


def _persist_state(option_id: str, state: TriState, store: settings.Settings | None = None) -> None:
    """Zapamietuje stan opcji. Przy operacjach zbiorczych ``store`` jest wspolny,
    a zapis na dysk nastepuje raz na koncu."""

    if store is None:
        store = settings.load()
        store.last_states[option_id] = state.value
        settings.save(store)
    else:
        store.last_states[option_id] = state.value


def _log(result: OptionResult, log: Callable[[str], None] | None) -> None:
    text = result.summary
    if log:
        prefix = i18n.t("OK") if result.ok else i18n.t("BŁĄD")
        direction = ""
        if result.enabled is True:
            direction = " " + i18n.t("[włącz]")
        elif result.enabled is False:
            direction = " " + i18n.t("[wyłącz]")
        elif result.restored_from_backup:
            direction = " " + i18n.t("[przywróć]")
        log(f"{prefix}{direction} {result.title}: {text}")
    current = settings.load()
    if current.log_to_file:
        settings.append_log(
            settings.LogEntry(
                timestamp=time.time(),
                option_id=result.option_id,
                title=result.title,
                enabled=result.enabled,
                ok=result.ok,
                detail=text,
            )
        )
        settings.trim_log()


def cached_states() -> dict[str, TriState]:
    """Stany zapamietane przy ostatnim uruchomieniu (UI pokazuje je od razu)."""

    current = settings.load()
    states: dict[str, TriState] = {}
    for option_id, value in current.last_states.items():
        try:
            states[option_id] = TriState(value)
        except ValueError:
            continue
    return states
