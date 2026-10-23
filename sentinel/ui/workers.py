r"""Watki robocze Qt.

Wersja 1.x miala tu trzy istotne problemy:

* ``QuickActionThread`` odpalal polecenia przez ``shell=True`` z timeoutem 20 s
  i **nie sygnalizowal postepu ani bledow** - emitowal tylko ``finished``,
  wiec UI nie wiedzialo, ktore polecenie sie nie udalo;
* ``StateCheckThread`` uruchamial siedem osobnych procesow ``powershell.exe``
  przy kazdym odswiezeniu (ok. 15 s zablokowanego interfejsu);
* oba watki byly trzymane w ``self.quick_worker`` / ``self.state_checker``,
  wiec **kazde kolejne klikniecie nadpisywalo poprzedni watek** - gdy stary
  watek jeszcze dzialal, Python tracil referencje i Qt mogl usunac obiekt
  w trakcie pracy (``QThread: Destroyed while thread is still running``).

Tu: sygnaly postepu i bledow, jedna partia odczytu stanow na wszystkie opcje,
oraz rejestr aktywnych watkow, ktory trzyma referencje do zakonczenia pracy.
"""

from __future__ import annotations

from typing import Callable, Sequence

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from ..core import catalog, engine, exec as sx, report, shell_ops
from .. import i18n
from ..core import actions as act
from ..core.actions import TriState


class _ThreadRegistry:
    """Trzyma referencje do dzialajacych watkow, zeby GC ich nie usunelo."""

    def __init__(self) -> None:
        self._threads: set[QThread] = set()

    def track(self, thread: QThread) -> None:
        self._threads.add(thread)
        thread.finished.connect(lambda t=thread: self._threads.discard(t))
        thread.destroyed.connect(lambda *_: None)

    @property
    def active(self) -> int:
        return sum(1 for t in self._threads if t.isRunning())


REGISTRY = _ThreadRegistry()


class StateWorker(QObject):
    """Odczytuje stany wielu opcji w tle i raportuje postep.

    Odczyt partiami pozwala pokazac wyniki czesciowe od razu (opcje oparte
    na rejestrze sa natychmiastowe), a kosztowne sondy (Defender, zapora, DNS,
    uslugi) wykonuja sie raz na partie dzieki buforom w :mod:`engine`.
    """

    progress = pyqtSignal(int, int, str)
    states_ready = pyqtSignal(dict)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, options: Sequence[catalog.Option], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._options = list(options)

    def run(self) -> None:
        states: dict[str, TriState] = {}
        total = len(self._options)
        try:
            # Partie: najpierw tanie sondy rejestrowe (natychmiastowy feedback),
            # potem kosztowne (PowerShell / CIM).
            cheap = [o for o in self._options if _is_cheap(o)]
            costly = [o for o in self._options if not _is_cheap(o)]
            for index, option in enumerate(cheap, start=1):
                states[option.id] = engine.read_state(option)
                self.progress.emit(index, total, option.loc_title)
            for index, option in enumerate(costly, start=len(cheap) + 1):
                states[option.id] = engine.read_state(option)
                self.progress.emit(index, total, option.loc_title)
            self.states_ready.emit(states)
        except Exception as exc:  # pragma: no cover - obrona przed crashem watku
            self.failed.emit(str(exc))
        finally:
            self.done.emit()


def _is_cheap(option: catalog.Option) -> bool:
    """Czy sonda opcji czyta tylko rejestr (bez uruchamiania procesow)."""

    from ..core import probes

    probe = option.probe
    if isinstance(probe, probes.RegProbe):
        return True
    if isinstance(probe, (probes.MultiRegProbe, probes.AnyRegProbe)):
        return all(isinstance(sub, probes.RegProbe) for sub in probe.probes)
    return False


class ActionWorker(QObject):
    """Wykonuje jedna akcje w tle (np. DNS z walidacja, raport, skanowanie)."""

    finished_with_result = pyqtSignal(str, bool, str)
    done = pyqtSignal()

    def __init__(
        self,
        label: str,
        handler: Callable[[], sx.Result],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._label = label
        self._handler = handler

    def run(self) -> None:
        try:
            result = self._handler()
            ok = bool(result.ok)
            detail = result.message if not ok else (result.stdout.strip() or "wykonano")
        except Exception as exc:
            ok = False
            detail = i18n.t("wyjątek: {exc}", exc=exc)
        self.finished_with_result.emit(self._label, ok, detail)
        self.done.emit()


class ProbeWorker(QObject):
    """Wykonuje funkcje odczytu i zwraca **dane strukturalne**.

    Róznica wzgledem :class:`ActionWorker`: ten nie formatuje wyniku do tekstu,
    tylko przekazuje obiekt dalej. Dzieki temu warstwa UI nie musi parsowac
    wlasnych komunikatow, zeby odzyskac dane (takie parsowanie rozsypuje sie po
    zmianie jezyka interfejsu).
    """

    result_ready = pyqtSignal(object)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, handler: Callable[[], object], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._handler = handler

    def run(self) -> None:
        try:
            self.result_ready.emit(self._handler())
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.done.emit()


class OptionWorker(QObject):
    """Stosuje liste opcji po kolei, raportujac postep i wyniki kazdej z nich."""

    progress = pyqtSignal(int, int, str)
    option_result = pyqtSignal(str, bool, str, str)
    all_done = pyqtSignal(int, int, bool)
    done = pyqtSignal()

    def __init__(
        self,
        options: Sequence[catalog.Option],
        enabled: bool,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = list(options)
        self._enabled = enabled

    def run(self) -> None:
        total = len(self._options)
        succeeded = 0
        failed = 0
        for index, option in enumerate(self._options, start=1):
            self.progress.emit(index, total, option.loc_title)
            result = engine.apply_option(option, self._enabled)
            if result.ok:
                succeeded += 1
            else:
                failed += 1
            self.option_result.emit(
                option.id,
                result.ok,
                result.summary,
                result.state.value if result.state else "unknown",
            )
        self.all_done.emit(succeeded, failed, self._enabled)
        self.done.emit()


class BulkWorker(QObject):
    """Stosuje preset (zalecane ustawienia), opcjonalnie z punktem przywracania."""

    progress = pyqtSignal(int, int, str)
    restore_point_done = pyqtSignal(bool, str)
    option_result = pyqtSignal(str, bool, str, str)
    all_done = pyqtSignal(int, int, float, bool)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(
        self,
        *,
        include_risky: bool = False,
        create_restore_point: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._include_risky = include_risky
        self._create_restore_point = create_restore_point

    def run(self) -> None:
        try:
            if self._create_restore_point:
                rp = shell_ops.create_restore_point(i18n.t("VLMN Sentinel — przed zmianami zbiorczymi"))
                self.restore_point_done.emit(bool(rp.ok), rp.message or rp.stdout or "utworzono")

            options = catalog.preset_options(include_risky=self._include_risky)
            total = len(options)
            succeeded = 0
            failed = 0
            for index, option in enumerate(options, start=1):
                self.progress.emit(index, total, option.loc_title)
                # Wyjatek jednej opcji nie moze przerwac calej operacji zbiorczej:
                # wczesniej trafial do ogolnego ``except``, ktory raportowal
                # "0 pomyślnie, 1 z błędem" bez wskazania przyczyny i bez
                # zastosowania pozostalych opcji.
                try:
                    result = engine.apply_option(option, True)
                except Exception as exc:  # pragma: no cover - obrona przed crashem watku
                    failed += 1
                    detail = i18n.t("wyjątek: {exc}", exc=exc)
                    self.option_result.emit(option.id, False, detail, "unknown")
                    self.failed.emit(f"{option.id}: {detail}")
                    continue
                if result.ok:
                    succeeded += 1
                else:
                    failed += 1
                self.option_result.emit(
                    option.id,
                    result.ok,
                    result.summary,
                    result.state.value if result.state else "unknown",
                )
            duration = 0.0
            self.all_done.emit(succeeded, failed, duration, True)
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            self.all_done.emit(0, 1, 0.0, False)
        finally:
            self.done.emit()


class ReportWorker(QObject):
    """Zbiera raport diagnostyczny w tle (trwa ~30 s, nie moze blokowac UI)."""

    report_ready = pyqtSignal(object)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def run(self) -> None:
        try:
            result = report.collect()
            self.report_ready.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.done.emit()


class NativeInstallWorker(QObject):
    """Wykonuje wbudowany instalator: akcje playbooka bez eksportu.

    Sygnały są celowo takie same jak w :class:`PlaybookWorker`, bo interfejs
    pokazuje ten sam postęp — zmienia się tylko źródło akcji: zamiast
    generowanego katalogu używany jest playbook dołączony do aplikacji.
    """

    stage = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)
    step_failed = pyqtSignal(str, str)
    # (wykonane, błędy, pominięte, przerwane_przez_użytkownika,
    #  wymaga_restartu, przerwane_z_powodu_błędu)
    finished_run = pyqtSignal(int, int, int, bool, bool, bool)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, selection: dict, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._selection = selection
        self._cancel = False
        # Manifest instalacji tworzony w wątku roboczym — zrzut rejestru
        # i drzew kluczy trwa zbyt długo, żeby robić go w wątku interfejsu.
        self.record = None

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        from ..core import install_state, native_install, playbook_build, playbook_run

        try:
            prepared = native_install.prepare(self._selection)
            if not prepared.ok:
                self.failed.emit(
                    "; ".join(prepared.warnings)
                    or i18n.t("nie udało się przygotować instalatora")
                )
                return

            try:
                self.record = install_state.begin(self._selection, prepared.actions)
            except Exception as exc:  # pragma: no cover - zależy od systemu plików
                self.step_failed.emit(
                    i18n.t("nie udało się zapisać stanu sprzed instalacji"),
                    f"{type(exc).__name__}: {exc}",
                )
                self.record = None

            for warning in prepared.warnings:
                self.step_failed.emit(i18n.t("ostrzeżenie"), warning)

            runner = playbook_run.PlaybookRunner(
                prepared.executables_dir,
                dry_run=False,
                progress=lambda index, total, text: self.progress.emit(index, total, text),
                status=lambda text: self.stage.emit(text),
                should_cancel=lambda: self._cancel,
            )
            result = runner.run(prepared.actions)

            if self.record is not None:
                try:
                    install_state.finish(
                        self.record,
                        actions=len(prepared.actions),
                        succeeded=result.succeeded,
                        failed=result.failed,
                        skipped=result.skipped,
                        restart_required=result.restart_required,
                        cancelled=result.cancelled,
                    )
                except Exception as exc:  # pragma: no cover
                    self.step_failed.emit(
                        i18n.t("nie udało się zapisać manifestu instalacji"),
                        f"{type(exc).__name__}: {exc}",
                    )

            for step in result.steps:
                if not step.ok and not step.skipped:
                    self.step_failed.emit(step.action.description, step.detail)

            self.finished_run.emit(
                result.succeeded,
                result.failed,
                result.skipped,
                result.cancelled_by_user,
                result.restart_required,
                result.aborted_by_failure,
            )
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            # Katalog roboczy zawiera kopie skryptow instalacji (kilka MB)
            # i nie jest potrzebny po zakonczeniu - kolejna instalacja
            # tworzy go od nowa. Usuwamy go tutaj, zeby nie zostawal
            # w profilu uzytkownika.
            try:
                playbook_build.clean_staging()
            except Exception:  # pragma: no cover - sprzatanie nie moze wywrocic watku
                pass
            self.done.emit()


class RestoreWorker(QObject):
    """Przywraca stan sprzed instalacji na podstawie manifestu.

    Praca w tle jest konieczna: przywracanie obejmuje setki wartości rejestru,
    ``sc.exe config`` i ``schtasks /delete`` — w wątku interfejsu okno
    zamarłoby na czas całej operacji.
    """

    progress = pyqtSignal(int, str)
    finished_restore = pyqtSignal(bool, str)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def run(self) -> None:
        from ..core import install_state

        try:
            outcome = install_state.restore(
                progress=lambda step, text: self.progress.emit(step, text)
            )
            self.finished_restore.emit(outcome.ok, outcome.message)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.done.emit()


class PlaybookWorker(QObject):
    """Wykonuje akcje playbooka w tle (wbudowany instalator).

    Sygnały:

    * ``stage``          — nazwa etapu (z akcji ``writeStatus``),
    * ``progress``       — postęp ``(numer, suma, opis akcji)``,
    * ``step_failed``    — pojedyncza akcja zakończona błędem,
    * ``finished_run``   — podsumowanie ``(wykonane, błędy, pominięte, przerwane, dry_run)``,
    * ``done``           — koniec pracy wątku.

    Akcje są wykonywane sekwencyjnie, bo część z nich zależy od poprzednich
    (zatrzymanie procesu przed usunięciem jego plików). Przerwanie jest
    możliwe między akcjami — flagę sprawdza pętla przed każdym krokiem.
    """

    stage = pyqtSignal(str)
    progress = pyqtSignal(int, int, str)
    step_failed = pyqtSignal(str, str)
    finished_run = pyqtSignal(int, int, int, bool, bool)
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(
        self,
        source_dir: str,
        selection: dict,
        *,
        dry_run: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._source_dir = source_dir
        self._selection = selection
        self._dry_run = dry_run
        self._cancel = False

    def cancel(self) -> None:
        """Żąda przerwania po zakończeniu bieżącej akcji."""

        self._cancel = True

    def run(self) -> None:
        from ..core import playbook_build, playbook_run

        try:
            prepared = playbook_build.prepare(self._source_dir, self._selection)
            if not prepared.ok:
                self.failed.emit("; ".join(prepared.warnings) or i18n.t("nie udało się przygotować playbooka"))
                return

            for warning in prepared.warnings:
                self.step_failed.emit(i18n.t("ostrzeżenie"), warning)

            runner = playbook_run.PlaybookRunner(
                prepared.executables_dir,
                dry_run=self._dry_run,
                progress=lambda index, total, text: self.progress.emit(index, total, text),
                status=lambda text: self.stage.emit(text),
                should_cancel=lambda: self._cancel,
            )
            result = runner.run(prepared.actions)

            for step in result.steps:
                if not step.ok:
                    self.step_failed.emit(step.action.description, step.detail)

            self.finished_run.emit(
                result.succeeded,
                result.failed,
                result.skipped,
                result.cancelled,
                result.dry_run,
            )
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            self.done.emit()
class StartupTaskWorker(QObject):
    """Zarzadza zadaniem konserwacji przy starcie systemu."""

    finished_with_result = pyqtSignal(bool, str)
    state_ready = pyqtSignal(bool)
    done = pyqtSignal()

    def __init__(self, enable: bool | None = None, parent: QObject | None = None) -> None:
        """``enable=None`` oznacza tylko odczyt stanu."""

        super().__init__(parent)
        self._enable = enable

    def run(self) -> None:
        try:
            if self._enable is None:
                self.state_ready.emit(shell_ops.is_startup_cleanup_active())
            elif self._enable:
                result = shell_ops.add_startup_cleanup()
                self.finished_with_result.emit(bool(result.ok), result.message or result.stdout)
            else:
                result = shell_ops.remove_startup_cleanup()
                self.finished_with_result.emit(bool(result.ok), result.message or result.stdout)
        except Exception as exc:
            self.finished_with_result.emit(False, str(exc))
        finally:
            self.done.emit()


def start(worker: QObject, *, finished_callback: Callable[[], None] | None = None) -> QThread:
    """Uruchamia workera w nowym watku i zwraca obiekt watku.

    Watek i worker sa rejestrowane w :data:`REGISTRY`, zeby Python nie usunal
    referencji przed zakonczeniem pracy (blad wersji 1.x).
    """

    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    REGISTRY.track(thread)

    def _cleanup() -> None:
        thread.quit()
        thread.wait(5000)
        worker.deleteLater()
        thread.deleteLater()

    worker.done.connect(_cleanup)
    if finished_callback is not None:
        worker.done.connect(finished_callback)
    thread.start()
    return thread
