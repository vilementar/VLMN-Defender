r"""Okno glowne aplikacji.

Roznice wzgledem wersji 1.x (oprocz braku emoji):

* **kolejnosc startu**: ``run_as_admin()`` bylo wywolywane **po**
  ``QApplication(...)`` i ``app.setStyle('Fusion')``, wiec proces zdazyl
  zainicjowac Qt, po czym wywolywal ``sys.exit(0)`` - na czesci systemow
  zostawialo to wiszacy proces albo migajace okno. Tu sprawdzenie uprawnien
  nastepuje przed utworzeniem ``QApplication``.
* **nawigacja boczna** zamiast ``QTabWidget`` z emoji w nazwach zakladek,
  bo przy 9 kategoriach pasek zakladek przestalby sie miescic;
* **brak blokowania UI**: odczyt stanow i wszystkie zmiany ida w watkach
  (:mod:`sentinel.ui.workers`), a postep jest raportowany w pasku stanu;
* **inspektor** pokazuje rzeczywisty stan i pozwala wycofac pojedyncza zmiane;
* **ikonka** generowana programowo (wersja 1.x ladowala ``vlmn.ico`` z
  katalogu biezacego, ktorego w buildzie PyInstaller nie bylo - ``os.path.exists``
  zwracalo False i okno nie mialo ikony).
"""

from __future__ import annotations

import os
import sys
from typing import Sequence

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, APP_VERSION, i18n
from ..core import backup, catalog, engine, settings, system
from ..core.actions import TriState
from . import pages, theme, workers
from .panels import DashboardPage


# Rozmiary ikon wymagane przez Windows w roznych kontekstach: pasek zadan
# (16, 24), alt-tab i okno (32), eksplorator (48, 256). Musi byc zdefiniowane
# przed pierwszym uzyciem w ``_icon_from_file``.
IKON_SIZES: tuple[int, ...] = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def resource_path(*parts: str) -> str | None:
    """Znajduje plik zasobu w trybie źródeł i w spakowanym buildzie.

    PyInstaller rozpakowuje pliki danych do katalogu tymczasowego wskazywanego
    przez ``sys._MEIPASS``, więc kolejność przeszukiwania jest następująca:

    1. ``sys._MEIPASS`` — spakowany build,
    2. katalog pakietu ``sentinel`` i jego rodzic — uruchomienie ze źródeł,
    3. katalog pliku wykonywalnego i katalog bieżący — build przenośny.
    """

    kandydaci: list[str] = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        kandydaci.append(os.path.join(meipass, *parts))
    pakiet = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    kandydaci.append(os.path.join(pakiet, *parts))
    kandydaci.append(os.path.join(os.path.dirname(pakiet), *parts))
    if getattr(sys, "frozen", False):
        kandydaci.append(os.path.join(os.path.dirname(sys.executable), *parts))
    kandydaci.append(os.path.join(os.getcwd(), *parts))

    for kandydat in kandydaci:
        if os.path.isfile(kandydat):
            return kandydat
    return None


def build_icon(size: int = 64) -> QIcon:
    """Buduje ikonę aplikacji z pliku ``assets/app-icon.png``.

    Ikona jest ładowana z pliku wskazanego przez użytkownika
    (``project sentinel.png``, skopiowany do ``assets/app-icon.png``) i
    skalowana do wielu rozmiarów, bo Windows dobiera je zależnie od kontekstu
    (pasek zadań, alt-tab, eksplorator).

    Gdy pliku nie da się odnaleźć ani wczytać, funkcja rysuje zastępczą tarczę —
    ikona nigdy nie może być pusta, bo wtedy okno i pasek zadań pokazywałyby
    domyślny znak Qt. Dokładnie ten przypadek był błędem wersji 1.x, która
    ładowała ``vlmn.ico`` z katalogu bieżącego, nieobecnego w archiwum
    PyInstaller.
    """

    ikona = _icon_from_file()
    if not ikona.isNull():
        return ikona
    return _drawn_icon(size)


def _icon_from_file() -> QIcon:
    """Ładuje ikonę z pliku graficznego, jeśli jest dostępny."""

    for sciezka in (
        resource_path("assets", "app-icon.png"),
        resource_path("assets", "vlmn.ico"),
    ):
        if not sciezka:
            continue
        ikona = QIcon(sciezka)
        if not ikona.isNull():
            # PNG ma jeden obraz w dużym rozmiarze, a Windows prosi o konkretne
            # wymiary (16 px na pasku zadań, 32 px w alt-tab, 48 px w
            # eksploratorze). Przy braku wariantu Qt skaluje samodzielnie w dół,
            # co daje rozmyty obraz, więc dodajemy własne, przeskalowane
            # z zachowaniem proporcji i wygładzaniem.
            obraz = QPixmap(sciezka)
            if not obraz.isNull():
                for wymiar in IKON_SIZES:
                    ikona.addPixmap(
                        obraz.scaled(
                            wymiar,
                            wymiar,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    )
            return ikona
    return QIcon()


def _drawn_icon(size: int = 64) -> QIcon:
    """Rysuje zastępczą ikonę (tarcza z paskami) — używana tylko awaryjnie."""

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    palette = theme.DARK
    margin = size * 0.12
    width = size - 2 * margin
    height = size - 2 * margin

    # Tarcza: prostokat z zaokraglonym dolem, zwężający się ku dolowi.
    from PyQt6.QtGui import QPainterPath

    path = QPainterPath()
    top_left = margin
    top_right = margin + width
    top = margin
    bottom = margin + height
    radius = width * 0.16
    path.moveTo(top_left, top + radius)
    path.quadTo(top_left, top, top_left + radius, top)
    path.lineTo(top_right - radius, top)
    path.quadTo(top_right, top, top_right, top + radius)
    path.lineTo(top_right, top + height * 0.55)
    path.quadTo(top_right, bottom, size / 2, bottom)
    path.quadTo(top_left, bottom, top_left, top + height * 0.55)
    path.closeSubpath()

    painter.fillPath(path, QBrush(QColor(palette.surface_alt)))
    pen = QPen(QColor(palette.accent), max(1.0, size * 0.035))
    painter.setPen(pen)
    painter.drawPath(path)

    # Trzy poziome kreski w srodku tarczy (motyw "listy kontrolnej").
    painter.setPen(QPen(QColor(palette.accent_bright), max(1.0, size * 0.045), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    bar_left = margin + width * 0.26
    bar_right = margin + width * 0.74
    for index, ratio in enumerate((0.38, 0.54, 0.70)):
        y = margin + height * ratio
        painter.drawLine(int(bar_left), int(y), int(bar_right), int(y))

    painter.end()
    return QIcon(pixmap)


class MainWindow(QMainWindow):
    """Glowne okno aplikacji."""

    def __init__(self) -> None:
        super().__init__()
        self.settings = settings.load()
        self.setWindowTitle(self._base_title())
        self.setWindowIcon(build_icon())
        self.resize(max(900, self.settings.window_width), max(640, self.settings.window_height))
        self.setMinimumSize(900, 620)

        self._states: dict[str, TriState] = dict(engine.cached_states())
        self._busy = False
        self._category_pages: dict[str, pages.CategoryPage] = {}
        self._current_option_id: str | None = None
        self._needs_restart = False
        self._threads: list = []

        root = QFrame()
        root.setObjectName("RootFrame")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Okno ma natywna ramke systemowa, wiec nie budujemy wlasnego paska
        # tytulu z imitowanymi przyciskami - systemowe dzialaja poprawnie
        # (przeciaganie, snap layouts na Windows 11, animacje).

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, stretch=1)

        self.nav = QListWidget()
        self.nav.setObjectName("NavList")
        self.nav.setFixedWidth(206)
        self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Lista zakladek jest krotka i miesci sie w calosci, wiec paski
        # przewijania sa wylaczone - zabieraly miejsce i sugerowaly, ze czesc
        # pozycji jest ukryta.
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setUniformItemSizes(True)
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        rail = QFrame()
        rail.setObjectName("NavRail")
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(0, 0, 0, 0)
        rail_layout.setSpacing(0)
        # Bez etykiety z nazwa produktu nad nawigacja - tytul okna systemowego
        # juz ja zawiera, a powtarzanie jej zajmuje miejsce w waskim panelu.
        rail_layout.setContentsMargins(0, 10, 0, 0)
        rail_layout.addWidget(self.nav)
        rail_layout.addStretch(1)
        body.addWidget(rail)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(18, 14, 18, 12)
        content_layout.setSpacing(10)

        self.pages_widget = QStackedWidget()
        self.pages_widget.setObjectName("Pages")
        content_layout.addWidget(self.pages_widget, stretch=1)

        self.inspector = pages.Inspector()
        self.inspector.apply_requested.connect(self._on_apply_requested)
        self.inspector.revert_requested.connect(self._on_revert_requested)
        content_layout.addWidget(self.inspector)

        self.console = pages.ConsolePanel()
        self.console.view.setMaximumHeight(124)
        content_layout.addWidget(self.console)

        body.addWidget(content, stretch=1)

        self._build_pages()

        QTimer.singleShot(60, self.refresh_states)

    # ------------------------------------------------------------------ #
    # Budowa UI
    # ------------------------------------------------------------------ #

    def _build_pages(self) -> None:
        for index, category in enumerate(catalog.CATEGORIES):
            page = self._make_page(category)
            self._category_pages[category.id] = page
            self.pages_widget.addWidget(page)
            item = QListWidgetItem(category.loc_title)
            if index == 0:
                # Pierwsza zakładka to wizytówka aplikacji: wyróżniamy ją
                # kolorem akcentu i pogrubieniem, żeby nie ginęła w liście
                # pozostałych kategorii.
                item.setForeground(QColor(theme.DARK.accent_bright))
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)

    def _fit_nav_to_items(self) -> None:
        """Ustawia wysokosc listy tak, by wszystkie zakladki byly widoczne.

        Dzieki temu nie ma paska przewijania ani pustej przestrzeni pod lista -
        panel nawigacji zajmuje dokladnie tyle miejsca, ile potrzebuje na
        wszystkie pozycje.
        """

        if self.nav.count() == 0:
            return
        # Wysokosc wiersza wynika z QSS (padding 9px + font), a arkusz jest
        # nakladany po konstrukcji okna - pomiar w __init__ dawal ~16 px zamiast
        # ~33 px i lista byla za niska. Dlatego metoda jest wywolywana
        # z showEvent, gdy metryki sa juz poprawne.
        self.nav.reset()  # wymusza przeliczenie metryk po zmianie stylu
        rows = sum(self.nav.sizeHintForRow(i) for i in range(self.nav.count()))
        margins = self.nav.contentsMargins()
        self.nav.setFixedHeight(rows + 2 * self.nav.frameWidth() + margins.top() + margins.bottom())

    def _make_page(self, category: catalog.Category) -> QWidget:
        if category.id == "installer":
            # Zakładka priorytetowa — konfigurator instalatora playbooka.
            from .installer_page import InstallerPage

            return InstallerPage(self)
        if category.id == "dashboard":
            return DashboardPage(self)
        if category.id == "network":
            # Zakladka sieci ma dedykowany panel DNS nad lista opcji.
            from .network_page import NetworkPage

            return NetworkPage(self, category)
        page = pages.CategoryPage(category)
        page.option_activated.connect(self._on_option_toggled)
        page.option_selected.connect(self._on_option_selected)
        return page

    # ------------------------------------------------------------------ #
    # Nawigacja
    # ------------------------------------------------------------------ #

    def _on_nav_changed(self, row: int) -> None:
        if row < 0:
            return
        self.pages_widget.setCurrentIndex(row)
        category = catalog.CATEGORIES[row]
        self.settings.last_tab = category.id
        page = self._category_pages.get(category.id)
        if isinstance(page, pages.CategoryPage):
            selected = page.selected_id()
            if selected:
                self._select_option(selected)

    def _on_option_selected(self, option_id: str) -> None:
        self._select_option(option_id)

    def _select_option(self, option_id: str) -> None:
        option = catalog.get_option(option_id)
        self._current_option_id = option_id
        state = self._states.get(option_id, TriState.UNKNOWN)
        self.inspector.set_option(option, state)
        self.inspector.set_has_backup(backup.has(option_id))

    # ------------------------------------------------------------------ #
    # Odczyt stanow
    # ------------------------------------------------------------------ #

    def refresh_states(self) -> None:
        """Odczytuje stany wszystkich opcji w tle."""

        if self._busy:
            return
        options = catalog.toggleable_options()
        self._set_busy(True, i18n.t("Odczyt stanu systemu…"))
        self.log(i18n.t("Odczyt stanu systemu…"))

        worker = workers.StateWorker(list(options))
        worker.progress.connect(self._on_state_progress)
        worker.states_ready.connect(self._on_states_ready)
        worker.failed.connect(
            lambda message: self.log(i18n.t("Odczyt stanów nie powiódł się: {message}", message=message), level="error")
        )
        worker.done.connect(lambda: self._set_busy(False, i18n.t("Gotowe")))
        self._threads.append(workers.start(worker))

    def _on_state_progress(self, current: int, total: int, title: str) -> None:
        # Pasek stanu zostal usuniety - postep pokazuje tytul okna (widoczny
        # na pasku zadan) i dziennik operacji.
        self._show_progress(current, total, title)

    def _on_states_ready(self, states: dict) -> None:
        self._states.update(states)
        for page in self._category_pages.values():
            if isinstance(page, pages.CategoryPage):
                page.set_states(states)
        dashboard = self._category_pages.get("dashboard")
        if isinstance(dashboard, DashboardPage):
            dashboard.refresh_system_info()
        on_count = sum(1 for state in states.values() if state is TriState.ON)
        unknown = sum(1 for state in states.values() if state is TriState.UNKNOWN)
        if unknown:
            text = i18n.t(
                "Wczytano stan {total} opcji: {on} włączonych, {unknown} nieznanych",
                total=len(states), on=on_count, unknown=unknown,
            )
        else:
            text = i18n.t(
                "Wczytano stan {total} opcji: {on} włączonych",
                total=len(states), on=on_count,
            )
        self.log(text, level="ok")
        self._clear_progress()
        if self._current_option_id:
            self._select_option(self._current_option_id)

    # ------------------------------------------------------------------ #
    # Zmiany
    # ------------------------------------------------------------------ #

    def _on_option_toggled(self, option_id: str, enabled: bool) -> None:
        if self._busy:
            return
        option = catalog.get_option(option_id)
        if option is None:
            return
        if not system.is_admin() and _needs_admin(option):
            self.log(i18n.t("{title}: wymagane uprawnienia administratora.", title=option.loc_title), level="error")
            self._sync_row_state(option_id)
            return
        self._apply_options([option], enabled)

    def _on_apply_requested(self, option_id: str, enabled: bool) -> None:
        option = catalog.get_option(option_id)
        if option is None or self._busy:
            return
        self._apply_options([option], enabled)

    def _on_revert_requested(self, option_id: str) -> None:
        option = catalog.get_option(option_id)
        if option is None or self._busy:
            return
        self._set_busy(True, i18n.t("Przywracanie: {title}", title=option.loc_title))
        self.log(i18n.t("Przywracanie stanu poprzedniego: {title}", title=option.loc_title))

        def handler():
            return _revert_as_result(option)

        worker = workers.ActionWorker(i18n.t("przywracanie {title}", title=option.loc_title), handler)
        worker.finished_with_result.connect(
            lambda label, ok, detail: self._on_option_finished(option_id, ok, detail, None)
        )
        worker.done.connect(lambda: self._set_busy(False, i18n.t("Gotowe")))
        self._threads.append(workers.start(worker))

    def _apply_options(self, options: Sequence[catalog.Option], enabled: bool) -> None:
        if not options:
            return
        self._set_busy(True, i18n.t("Zmiana {count} opcji…", count=len(options)))
        verb = "Włączanie: {title}" if enabled else "Wyłączanie: {title}"
        for option in options:
            self.log(i18n.t(verb, title=option.loc_title))

        worker = workers.OptionWorker(list(options), enabled)
        worker.progress.connect(lambda i, n, title: self._on_apply_progress(i, n, title))
        worker.option_result.connect(self._on_option_finished)
        worker.all_done.connect(self._on_apply_all_done)
        worker.done.connect(lambda: self._set_busy(False, i18n.t("Gotowe")))
        self._threads.append(workers.start(worker))

    def _on_apply_progress(self, current: int, total: int, title: str) -> None:
        self._show_progress(current, total, title)

    def _on_option_finished(self, option_id: str, ok: bool, detail: str, state_value: object) -> None:
        option = catalog.get_option(option_id)
        title = option.loc_title if option else option_id
        self.log(i18n.t("{title}: {detail}", title=title, detail=detail), level="ok" if ok else "error")
        if state_value and isinstance(state_value, str):
            try:
                self._states[option_id] = TriState(state_value)
            except ValueError:
                pass
        self._sync_row_state(option_id)
        if option is not None and option.requires_restart and ok:
            self._needs_restart = True
        self.inspector.set_has_backup(backup.has(option_id))
        if self._current_option_id == option_id:
            self._select_option(option_id)

    def _on_apply_all_done(self, succeeded: int, failed: int, _duration: float, _flag: bool) -> None:
        self._clear_progress()
        if failed:
            text = i18n.t(
                "Zakończono: {ok} pomyślnie, {failed} z błędem", ok=succeeded, failed=failed
            )
        else:
            text = i18n.t("Zakończono: {ok} pomyślnie", ok=succeeded)
        self.log(text, level="ok" if not failed else "warn")
        if self._needs_restart:
            self.log(i18n.t("Część zmian wymaga ponownego uruchomienia komputera."), level="warn")

    def _sync_row_state(self, option_id: str) -> None:
        state = self._states.get(option_id, TriState.UNKNOWN)
        for page in self._category_pages.values():
            if isinstance(page, pages.CategoryPage) and option_id in page.rows:
                page.set_state(option_id, state)

    # ------------------------------------------------------------------ #
    # Operacje zbiorcze (wywolywane z Pulpitu)
    # ------------------------------------------------------------------ #

    def apply_preset(self, *, include_risky: bool, create_restore_point: bool) -> None:
        if self._busy:
            # Wcześniej kliknięcie w trakcie odczytu stanów (kilkanaście sekund
            # po starcie) kończyło się **cichym** powrotem: przycisk wyglądał
            # na sprawny, ale nic się nie działo. Teraz użytkownik dostaje
            # informację, że operacja jest w toku.
            self.log(
                i18n.t(
                    "Trwa inna operacja — poczekaj na jej zakończenie i spróbuj ponownie."
                ),
                level="warn",
            )
            return
        if not system.is_admin():
            self._warn_admin()
            return
        options = catalog.preset_options(include_risky=include_risky)
        if not options:
            self.log(i18n.t("Brak opcji w wybranym zestawie."), level="warn")
            return
        # Komunikat budowany z calych zdan (nie doklejanych fragmentow), zeby
        # dalo sie go przetlumaczyc - w jezyku angielskim szyk zdania jest inny.
        message = i18n.t("Zostanie zastosowanych {count} opcji.", count=len(options))
        if create_restore_point:
            message += " " + i18n.t("Utworzony będzie punkt przywracania systemu.")
        if include_risky:
            message += " " + i18n.t("Zestaw obejmuje opcje oznaczone jako ryzykowne.")
        message += " " + i18n.t("Kontynuować?")
        if self.settings.confirm_bulk_changes:
            box = QMessageBox(self)
            box.setWindowTitle(self._base_title())
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(i18n.t("Zastosować zalecany zestaw ustawień?"))
            box.setInformativeText(message)
            box.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(QMessageBox.StandardButton.Ok)
            # ``exec()`` zwraca int, a nie instancje enuma - porownanie przez
            # ``is`` bylo zawsze prawdziwe i kazde potwierdzenie konczylo sie
            # komunikatem "Anulowano operacje zbiorcza".
            if box.exec() != int(QMessageBox.StandardButton.Ok):
                self.log(i18n.t("Anulowano operację zbiorczą."), level="warn")
                return

        self._set_busy(True, i18n.t("Stosowanie zalecanego zestawu…"))
        self.log(i18n.t("Stosowanie zalecanego zestawu ({count} opcji)…", count=len(options)))

        worker = workers.BulkWorker(
            include_risky=include_risky,
            create_restore_point=create_restore_point,
        )
        worker.progress.connect(self._on_apply_progress)
        worker.restore_point_done.connect(self._on_restore_point_done)
        worker.option_result.connect(self._on_option_finished)
        worker.all_done.connect(self._on_apply_all_done)
        worker.failed.connect(
            lambda message: self.log(
                i18n.t("Błąd opcji w operacji zbiorczej: {message}", message=message), level="error"
            )
        )
        worker.done.connect(lambda: self._set_busy(False, i18n.t("Gotowe")))
        self._threads.append(workers.start(worker))

    def _on_restore_point_done(self, ok: bool, detail: str) -> None:
        self.log(i18n.t("Punkt przywracania: {detail}", detail=detail), level="ok" if ok else "error")

    def apply_selected_visible(self, enabled: bool) -> None:
        """Stosuje wszystkie opcje widoczne na biezacej stronie (po filtrze)."""

        page = self._current_category_page()
        if not isinstance(page, pages.CategoryPage):
            self.log(i18n.t("Bieżąca strona nie zawiera listy opcji."), level="warn")
            return
        if self._busy:
            return
        ids = page.visible_option_ids()
        options = [catalog.OPTIONS_BY_ID[i] for i in ids if i in catalog.OPTIONS_BY_ID]
        options = [o for o in options if (o.on if enabled else o.off)]
        if not options:
            self.log(i18n.t("Brak opcji do zastosowania na tej stronie."), level="warn")
            return
        if not system.is_admin():
            self._warn_admin()
            return
        self._apply_options(options, enabled)

    # ------------------------------------------------------------------ #
    # Pomocnicze
    # ------------------------------------------------------------------ #

    def _current_category_page(self):
        row = self.nav.currentRow()
        if row < 0 or row >= len(catalog.CATEGORIES):
            return None
        return self._category_pages.get(catalog.CATEGORIES[row].id)

    def open_category(self, category_id: str, option_id: str = "") -> None:
        """Przechodzi do zakładki (i opcjonalnie zaznacza w niej opcję).

        Używane przez listę problemów na Pulpicie: kliknięcie problemu ma
        prowadzić dokładnie do przełącznika, który go rozwiązuje, zamiast
        zmuszać użytkownika do ręcznego szukania w zakładkach.
        """

        for row, category in enumerate(catalog.CATEGORIES):
            if category.id != category_id:
                continue
            self.nav.setCurrentRow(row)
            page = self._category_pages.get(category_id)
            target = getattr(page, "category_page", page)
            if option_id and isinstance(target, pages.CategoryPage):
                target.select_option(option_id)
                self._select_option(option_id)
            return

    def open_category_for_option(self, option_id: str) -> None:
        """Przechodzi do zakładki zawierającej daną opcję."""

        option = catalog.get_option(option_id)
        if option is None:
            return
        self.open_category(option.category, option.id)

    def _set_busy(self, busy: bool, status: str = "") -> None:
        self._busy = busy
        if not busy:
            self._clear_progress()
        elif status:
            self.setWindowTitle(i18n.t("{status} — {app}", status=status, app=self._base_title()))
        for page in self._category_pages.values():
            if isinstance(page, pages.CategoryPage):
                page.set_busy(busy)
            elif hasattr(page, "set_busy"):
                page.set_busy(busy)
        self.inspector.set_busy(busy)

    def log(self, message: str, *, level: str = "info") -> None:
        self.console.append(message, level=level)
        if self.settings.log_to_file and level in ("ok", "error", "warn"):
            import time as _time

            settings.append_log(
                settings.LogEntry(
                    timestamp=_time.time(),
                    option_id="",
                    title="",
                    enabled=None,
                    ok=(level == "ok"),
                    detail=f"{level}: {message}",
                )
            )

    def _base_title(self) -> str:
        """Tytul okna bez komunikatu operacji (nazwa + wersja)."""

        return i18n.t("{app} {version}", app=APP_NAME, version=APP_VERSION)

    def set_status(self, text: str) -> None:
        """Ustawia komunikat biezacej operacji (tytul okna).

        Zastepuje usuniety pasek stanu: komunikat jest widoczny na pasku zadan
        i w dzienniku operacji, bez zajmowania miejsca w oknie.
        """

        self.setWindowTitle(
            i18n.t("{status} — {app}", status=text, app=self._base_title()) if text else self._base_title()
        )

    def _show_progress(self, current: int, total: int, title: str) -> None:
        """Pokazuje postep operacji zbiorczej w tytule okna."""

        if total <= 0:
            return
        percent = int(current * 100 / total)
        self.setWindowTitle(
            i18n.t("{title} ({percent}%) — {app}", title=title[:48], percent=percent, app=self._base_title())
        )

    def _clear_progress(self) -> None:
        self.setWindowTitle(self._base_title())

    def show_state(self, states: dict) -> None:
        self._states.update(states)
        for page in self._category_pages.values():
            if isinstance(page, pages.CategoryPage):
                page.set_states(states)

    def refresh_pages(self) -> None:
        """Odswieza strony, ktore same odczytuja dane systemowe.

        Informacja o wersji Windows jest pokazywana w naglowku Pulpitu; nie ma
        juz paska stanu ani paska tytulu, wiec nie ma czego aktualizowac tutaj.
        """

        for page in self._category_pages.values():
            if hasattr(page, "refresh_system_info"):
                page.refresh_system_info()

    def _warn_admin(self) -> None:
        self.log(i18n.t("Ta operacja wymaga uprawnień administratora."), level="error")
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(i18n.t("Wymagane uprawnienia administratora"))
        box.setInformativeText(
            i18n.t(
                "Aplikacja działa bez podwyższonych uprawnień, więc zmiany systemowe nie zostaną zapisane.\n\n"
                "Zamknij aplikację i uruchom ją ponownie z menu kontekstowego: Uruchom jako administrator."
            )
        )
        relaunch = box.addButton(
            i18n.t("Uruchom ponownie jako administrator"), QMessageBox.ButtonRole.AcceptRole
        )
        box.addButton(i18n.t("Zamknij"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is relaunch:
            ok, message = system.restart_elevated()
            if ok:
                QApplication.instance().quit()
            else:
                self.log(
                    i18n.t("Nie udało się uruchomić ponownie: {message}", message=message), level="error"
                )

    # ------------------------------------------------------------------ #
    # Zamkniecie
    # ------------------------------------------------------------------ #

    def showEvent(self, event) -> None:  # noqa: N802 - nazwa wymagana przez Qt
        """Dopasowuje wysokosc nawigacji przy pierwszym pokazaniu okna.

        Metryki wierszy zaleza od arkusza stylow, ktory jest nakladany po
        konstrukcji okna, wiec pomiar musi nastapic dopiero tutaj - inaczej
        lista mialaby za mala wysokosc i pojawilby sie pasek przewijania.
        """

        super().showEvent(event)
        self._fit_nav_to_items()

    def closeEvent(self, event) -> None:  # noqa: N802 - nazwa wymagana przez Qt
        self.settings.window_width = self.width()
        self.settings.window_height = self.height()
        settings.save(self.settings)
        for thread in self._threads:
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(2500)
            except RuntimeError:
                continue
        event.accept()


def _needs_admin(option: catalog.Option) -> bool:
    """Czy opcja wymaga podwyzszonych uprawnien (zapis HKLM, uslugi, zapora)."""

    from ..core import actions as act

    for action in option.on:
        if isinstance(action, act.RegAction) and action.root.upper() == "HKLM":
            return True
        if isinstance(action, (act.ServiceAction, act.CallbackAction, act.DefenderAction, act.AsrAction)):
            return True
        if isinstance(action, act.ShellAction):
            head = (action.command or "").strip().lower()
            if head.startswith(("reg add", "reg delete", "netsh", "fsutil", "sc ", "schtasks", "dism", "powercfg")):
                return True
    return False


def _revert_as_result(option: catalog.Option):
    """Adapter: ``engine.revert_option`` -> ``sx.Result`` (dla ActionWorker)."""

    from ..core import exec as sx

    result = engine.revert_option(option)
    return sx.Result(
        ok=result.ok,
        command=f"revert {option.id}",
        stdout=result.summary,
        error="" if result.ok else result.summary,
    )

