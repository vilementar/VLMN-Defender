r"""Strona Siec i DNS z dedykowanym panelem zarzadzania resolverem.

Wersja 1.x miala jeden przelacznik "Uzyj AdGuard DNS (94.140.14.14 /
94.140.15.15)", ktory odpalal ``powershell.exe -Command`` ustawiajacy DNS na
kazdej karcie ze statusem Up - lacznie z Hyper-V, WSL i Bluetooth. Tu panel
pokazuje wszystkie providery, tryb transportu, wybor kart i pozwala wykonac
test lacznosci **przed** zmiana.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core import catalog, dns, netinfo, settings, system
from .. import i18n
from . import theme, widgets, workers

if TYPE_CHECKING:
    from .main_window import MainWindow


class DnsPanel(QFrame):
    """Panel wyboru providera DNS i trybu szyfrowania."""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.window = window
        self.setObjectName("DnsPanel")
        self.setStyleSheet(
            f"QFrame#DnsPanel {{ background-color: {theme.DARK.surface}; "
            f"border: 1px solid {theme.DARK.border}; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        title = QLabel(i18n.t("Szyfrowany DNS"))
        title.setStyleSheet(f"font-size: {theme.SIZE_SECTION}px; font-weight: 600;")
        layout.addWidget(title)

        note = widgets.dim_label(
            i18n.t(
                "Zmiana jest stosowana wyłącznie na kartach fizycznych z bramą domyślną. "
                "Adaptery wirtualne (Hyper-V, WSL, Bluetooth) są pomijane, co zapobiega "
                "utracie łączności. Serwer jest testowany przed zapisem konfiguracji, "
                "a w razie braku odpowiedzi zmiany są wycofywane automatycznie."
            )
        )
        layout.addWidget(note)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        grid.addWidget(widgets.group_title(i18n.t("Resolver")), 0, 0)
        self.provider_combo = QComboBox()
        for provider in dns.PROVIDERS:
            # ``provider.name`` to tekst zrodlowy (msgid) - trzeba go przepuscic
            # przez ``i18n.t()``, inaczej trzy nazwy (Cloudflare/Quad9) zostawaly
            # po polsku takze przy jezyku angielskim.
            self.provider_combo.addItem(i18n.t(provider.name), provider.id)
            self.provider_combo.setItemData(
                self.provider_combo.count() - 1, provider.describe(), Qt.ItemDataRole.ToolTipRole
            )
        grid.addWidget(self.provider_combo, 1, 0, 1, 2)

        grid.addWidget(widgets.group_title(i18n.t("Transport")), 0, 2)
        self.encryption_combo = QComboBox()
        self.encryption_combo.addItem(dns.Encryption.DOH.label, dns.Encryption.DOH.value)
        self.encryption_combo.addItem(dns.Encryption.PLAIN.label, dns.Encryption.PLAIN.value)
        self.encryption_combo.addItem(dns.Encryption.DOT.label, dns.Encryption.DOT.value)
        grid.addWidget(self.encryption_combo, 1, 2)

        layout.addLayout(grid)

        options_row = QHBoxLayout()
        options_row.setSpacing(18)
        self.ipv6_check = QCheckBox(i18n.t("Ustaw także adresy IPv6"))
        self.ipv6_check.setToolTip(
            i18n.t(
                "Bez IPv6 system może preferować resolver z DHCP dla zapytań IPv6, "
                "co powodowałoby mieszanie ruchu między filtrowanym a niefiltrowanym DNS."
            )
        )
        options_row.addWidget(self.ipv6_check)

        self.validate_check = QCheckBox(i18n.t("Testuj serwer przed i po zmianie"))
        self.validate_check.setToolTip(
            i18n.t(
                "Sprawdza, czy resolver odpowiada z tej sieci. Jeśli nie odpowiada — "
                "zmiana nie jest stosowana, a po zmianie następuje automatyczny rollback."
            )
        )
        options_row.addWidget(self.validate_check)

        self.primary_only_check = QCheckBox(i18n.t("Tylko karta z aktywnym połączeniem"))
        self.primary_only_check.setToolTip(
            i18n.t(
                "Ustawia DNS wyłącznie na karcie, przez którą wychodzi ruch domyślny. "
                "Dzięki temu karta zapasowa (Wi-Fi obok kabla, VPN) nie przejmie zapytań DNS."
            )
        )
        options_row.addWidget(self.primary_only_check)
        options_row.addStretch(1)
        layout.addLayout(options_row)

        self.target_label = widgets.faint_label(i18n.t("Karty docelowe: —"))
        self.target_label.setObjectName("HintText")
        layout.addWidget(self.target_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.apply_button = widgets.primary_button(i18n.t("Zastosuj DNS"))
        self.apply_button.clicked.connect(self._apply)
        buttons.addWidget(self.apply_button)

        self.test_button = QPushButton(i18n.t("Testuj resolver"))
        self.test_button.setToolTip(i18n.t("Sprawdza, czy wybrany serwer odpowiada z tej sieci"))
        self.test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_button.clicked.connect(self._test)
        buttons.addWidget(self.test_button)

        self.reset_button = QPushButton(i18n.t("Przywróć DNS z DHCP"))
        self.reset_button.setToolTip(i18n.t("Zdejmuje statyczne adresy i wraca do ustawień automatycznych"))
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.clicked.connect(self._reset)
        buttons.addWidget(self.reset_button)

        self.repair_button = QPushButton(i18n.t("Napraw połączenie"))
        self.repair_button.setToolTip(
            i18n.t(
                "Przywraca DHCP, czyści pamięć DNS i sprawdza łączność. "
                "Użyj, gdy po zmianie DNS internet przestał działać."
            )
        )
        self.repair_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.repair_button.clicked.connect(self._repair)
        buttons.addWidget(self.repair_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self._load_settings()

    # ------------------------------------------------------------------ #

    def _load_settings(self) -> None:
        current = self.window.settings
        index = self.provider_combo.findData(current.dns_provider)
        self.provider_combo.setCurrentIndex(index if index >= 0 else 0)
        enc_index = self.encryption_combo.findData(current.dns_encryption)
        self.encryption_combo.setCurrentIndex(enc_index if enc_index >= 0 else 0)
        self.ipv6_check.setChecked(current.dns_use_ipv6)
        self.validate_check.setChecked(current.dns_validate)
        self.primary_only_check.setChecked(current.dns_primary_only)

    def _persist(self) -> None:
        current = self.window.settings
        current.dns_provider = str(self.provider_combo.currentData() or "adguard_default")
        current.dns_encryption = str(self.encryption_combo.currentData() or "doh")
        current.dns_use_ipv6 = self.ipv6_check.isChecked()
        current.dns_validate = self.validate_check.isChecked()
        current.dns_primary_only = self.primary_only_check.isChecked()
        settings.save(current)

    def _request(self) -> dns.DnsRequest:
        return dns.DnsRequest(
            provider_id=str(self.provider_combo.currentData() or "adguard_default"),
            encryption=dns.Encryption(str(self.encryption_combo.currentData() or "doh")),
            use_ipv6=self.ipv6_check.isChecked(),
            validate=self.validate_check.isChecked(),
            primary_only=self.primary_only_check.isChecked(),
        )

    def _selected_provider(self) -> dns.DnsProvider:
        provider = dns.get_provider(str(self.provider_combo.currentData() or ""))
        return provider or dns.default_provider()

    # ------------------------------------------------------------------ #
    # Akcje
    # ------------------------------------------------------------------ #

    def _apply(self) -> None:
        if not system.is_admin():
            self.window.log(i18n.t("Zmiana DNS wymaga uprawnień administratora."), level="error")
            return
        request = self._request()
        self._persist()
        provider = self._selected_provider()
        self._set_busy(True)
        self.window.log(i18n.t("Stosowanie DNS: {name} ({enc})", name=i18n.t(provider.name), enc=i18n.t(request.encryption.label)))

        def handler():
            outcome = dns.apply_provider(request)
            from ..core import exec as sx

            return sx.Result(
                ok=outcome.ok,
                command=f"dns {provider.id}",
                stdout=" | ".join(outcome.messages)
                or (i18n.t("zastosowano") if outcome.ok else i18n.t("brak szczegółów")),
                error="" if outcome.ok else " | ".join(outcome.messages),
            )

        worker = workers.ActionWorker("DNS", handler)
        worker.finished_with_result.connect(self._on_result)
        worker.done.connect(lambda: (self._set_busy(False), self.window.refresh_states()))
        self.window._threads.append(workers.start(worker))

    def _test(self) -> None:
        provider = self._selected_provider()
        server = (provider.ipv4 or provider.ipv6 or ("",))[0]
        if not server:
            self.window.log(
                i18n.t("{provider}: brak adresu do przetestowania.", provider=i18n.t(provider.name)),
                level="error",
            )
            return
        self._set_busy(True)
        self.window.log(i18n.t("Testowanie resolvera {server}…", server=server))

        def handler():
            from ..core import exec as sx

            reachable, detail = netinfo.resolve_test(server)
            return sx.Result(
                ok=reachable,
                command=f"resolve test {server}",
                stdout=detail if reachable else "",
                error="" if reachable else detail,
            )

        worker = workers.ActionWorker(i18n.t("test {server}", server=server), handler)
        worker.finished_with_result.connect(self._on_result)
        worker.done.connect(lambda: self._set_busy(False))
        self.window._threads.append(workers.start(worker))

    def _reset(self) -> None:
        if not system.is_admin():
            self.window.log(i18n.t("Zmiana DNS wymaga uprawnień administratora."), level="error")
            return
        self._set_busy(True)
        self.window.log(i18n.t("Przywracanie automatycznego DNS (DHCP)…"))

        def handler():
            from ..core import exec as sx

            outcome = dns.use_automatic_dns()
            return sx.Result(
                ok=outcome.ok,
                command="dns auto",
                stdout=" | ".join(outcome.messages) or i18n.t("przywrócono DHCP"),
                error="" if outcome.ok else " | ".join(outcome.messages),
            )

        worker = workers.ActionWorker(i18n.t("DNS automatyczny"), handler)
        worker.finished_with_result.connect(self._on_result)
        worker.done.connect(lambda: (self._set_busy(False), self.window.refresh_states()))
        self.window._threads.append(workers.start(worker))

    def _repair(self) -> None:
        """Naprawia DNS po nieudanej zmianie — bez restartu i bez grzebania w panelu."""

        if not system.is_admin():
            self.window.log(i18n.t("Naprawa połączenia wymaga uprawnień administratora."), level="error")
            return
        self._set_busy(True)
        self.window.log(i18n.t("Naprawa konfiguracji DNS…"))
        primary_only = self.primary_only_check.isChecked()

        def handler():
            from ..core import exec as sx

            outcome = dns.repair_connection(primary_only=primary_only)
            text = " | ".join(outcome.messages)
            return sx.Result(
                ok=outcome.ok,
                command="dns repair",
                stdout=text or i18n.t("naprawiono"),
                error="" if outcome.ok else text,
            )

        worker = workers.ActionWorker(i18n.t("naprawa połączenia"), handler)
        worker.finished_with_result.connect(self._on_result)
        worker.done.connect(lambda: (self._set_busy(False), self.window.refresh_states()))
        self.window._threads.append(workers.start(worker))

    def _on_result(self, label: str, ok: bool, detail: str) -> None:
        self.window.log(i18n.t("{label}: {detail}", label=label, detail=detail), level="ok" if ok else "error")

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self.provider_combo,
            self.encryption_combo,
            self.ipv6_check,
            self.validate_check,
            self.primary_only_check,
        ):
            widget.setEnabled(not busy)
        self.apply_button.setEnabled(not busy)
        self.test_button.setEnabled(not busy)
        self.reset_button.setEnabled(not busy)
        self.repair_button.setEnabled(not busy)

    # ------------------------------------------------------------------ #
    # Odswiezanie
    # ------------------------------------------------------------------ #

    def refresh_targets(self) -> None:
        """Pokazuje, ktore karty zostana objete zmiana (odczyt w tle).

        Wynik jest przekazywany jako **dane strukturalne** (slownik), a nie jako
        sformatowany komunikat. Wczesniejsza wersja sklejala tekst
        ``"<karty> | pominięte: <reszta>"`` i rozcinala go przez
        ``partition("|")`` - po zmianie jezyka interfejsu takie parsowanie
        wlasnego komunikatu przestawalo dzialac.
        """

        self.target_label.setText(i18n.t("Karty docelowe: odczyt…"))

        def handler() -> dict:
            adapters, _ = netinfo.list_adapters(refresh=True)
            internet = netinfo.internet_adapters(adapters)
            # Etykieta musi pokazywać dokładnie te karty, które zmieni
            # „Zastosuj DNS" — z uwzględnieniem trybu „tylko aktywna karta".
            targets = (
                netinfo.primary_adapters(internet)
                if self.primary_only_check.isChecked()
                else internet
            )
            target_indexes = {a.index for a in targets}
            skipped = [a for a in adapters if a.index not in target_indexes]
            return {
                "targets": [f"{a.alias} (#{a.index})" for a in targets],
                "skipped": [a.alias for a in skipped],
            }

        worker = workers.ProbeWorker(handler)
        worker.result_ready.connect(self._on_targets)
        worker.failed.connect(
            lambda message: self.target_label.setText(
                i18n.t("Karty docelowe: {detail}", detail=message)
            )
        )
        self.window._threads.append(workers.start(worker))

    def _on_targets(self, dane: dict) -> None:
        if not isinstance(dane, dict):
            return
        targets = dane.get("targets") or []
        skipped = dane.get("skipped") or []
        if not targets:
            self.target_label.setText(
                i18n.t("Karty docelowe: brak aktywnej karty fizycznej z bramą domyślną")
            )
            return
        self.target_label.setText(
            i18n.t("Karty docelowe: {targets}", targets=", ".join(targets))
            + "\n"
            + i18n.t("Pominięte: {skipped}", skipped=", ".join(skipped) or i18n.t("brak"))
        )

    def set_busy(self, busy: bool) -> None:
        self._set_busy(busy)


class NetworkPage(QWidget):
    """Zakladka Siec i DNS: panel DNS + standardowa lista opcji kategorii."""

    def __init__(self, window: "MainWindow", category: catalog.Category) -> None:
        super().__init__(window)
        self.window = window
        self.category = category

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(0, 0, 8, 0)
        box.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel(category.loc_title.upper())
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        subtitle = widgets.faint_label(category.loc_subtitle)
        subtitle.setObjectName("HintText")
        header.addWidget(subtitle)
        box.addLayout(header)

        self.dns_panel = DnsPanel(window)
        box.addWidget(self.dns_panel)

        self.category_page = _build_category_page(category)
        self.category_page.option_activated.connect(window._on_option_toggled)
        self.category_page.option_selected.connect(window._on_option_selected)
        box.addWidget(self.category_page, stretch=1)

        scroll.setWidget(container)
        layout.addWidget(scroll)

        from PyQt6.QtCore import QTimer

        QTimer.singleShot(200, self.refresh_system_info)

    # Interfejs zgodny z tym, czego oczekuje MainWindow.
    @property
    def rows(self):
        return self.category_page.rows

    def set_states(self, states) -> None:
        self.category_page.set_states(states)

    def set_state(self, option_id, state) -> None:
        self.category_page.set_state(option_id, state)

    def set_busy(self, busy: bool) -> None:
        self.category_page.set_busy(busy)
        self.dns_panel.set_busy(busy)

    def visible_option_ids(self):
        return self.category_page.visible_option_ids()

    def selected_id(self):
        return self.category_page.selected_id()

    def select_option(self, option_id: str) -> None:
        self.category_page.select_option(option_id)

    def refresh_system_info(self) -> None:
        self.dns_panel.refresh_targets()
        self.dns_panel._load_settings()


def _build_category_page(category: catalog.Category):
    """Tworzy standardowa strone kategorii (import opozniony - unikamy cyklu)."""

    from . import pages as pages_module

    return pages_module.CategoryPage(category)
