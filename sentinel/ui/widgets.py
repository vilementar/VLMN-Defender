r"""Widgety wlasne: pasek tytulu, przelacznik i wskaznik stanu.

Bledy wersji 1.x poprawione w tym module:

Okno uzywa natywnej ramki systemu, wiec nie ma wlasnego paska tytulu z
imitowanymi przyciskami minimalizacji/maksymalizacji/zamkniecia. W wersji 1.x
wlasny pasek mial kilka wad: ``self.parent = parent`` przeslanialo metode
``QWidget.parent()``, ``mouseMoveEvent`` przeliczal ``setGeometry`` przy kazdej
klatce (drganie), a okno dalo sie przeciagnac poza ekran i "zgubic".

``ToggleSwitch``
    * brak obslugi klawiatury (Space/Enter) i ``focusPolicy`` - przelacznik
      byl niedostepny dla nawigacji tabulatorem;
    * zmiana stanu nastepowala w ``mousePressEvent``, wiec klikniecie i
      przesuniecie (drag) tez przelaczalo - a na pasku tytulu to byl gest
      przesuwania okna;
    * animacja ustawiala ``setEndValue`` bez ``setStartValue`` od biezacej
      pozycji, wiec przy szybkim klikaniu kulka "skakala";
    * brak wizualnego stanu ``disabled`` i ``hover``.
"""

from __future__ import annotations

from PyQt6.QtCore import (
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QEasingCurve,
    pyqtProperty,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PyQt6.QtWidgets import (
    QFrame,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from . import theme

TOGGLE_WIDTH = 40
TOGGLE_HEIGHT = 20
TOGGLE_MARGIN = 2
ANIMATION_MS = 140


class ToggleSwitch(QWidget):
    """Przelacznik z animacja, dostepny z klawiatury i z stanami hover/disabled.

    Emisja ``toggled`` nastepuje dopiero po zwolnieniu przycisku (albo po
    nacisnieciu Space/Enter), wiec klikniecie z przesunieciem nie zmienia stanu.
    """

    toggled = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(TOGGLE_WIDTH, TOGGLE_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._checked = False
        self._knob_x = float(TOGGLE_MARGIN)
        self._pressed = False
        self._hover = False

        self._animation = QPropertyAnimation(self, b"knobPosition", self)
        self._animation.setDuration(ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    # ------------------------------------------------------------------ #
    # Stan
    # ------------------------------------------------------------------ #

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, *, animate: bool = True) -> None:
        """Ustawia stan; sygnal jest emitowany tylko przy faktycznej zmianie."""

        checked = bool(checked)
        if self._checked == checked:
            self._move_knob(animate=False)
            return
        self._checked = checked
        self._move_knob(animate=animate)
        self.toggled.emit(checked)

    def _move_knob(self, *, animate: bool) -> None:
        target = float(TOGGLE_WIDTH - TOGGLE_HEIGHT + TOGGLE_MARGIN) if self._checked else float(TOGGLE_MARGIN)
        self._animation.stop()
        if not animate or not self.isVisible():
            self._knob_x = target
            self.update()
            return
        self._animation.setStartValue(self._knob_x)
        self._animation.setEndValue(target)
        self._animation.start()

    def get_knob_position(self) -> float:
        return self._knob_x

    def set_knob_position(self, value: float) -> None:
        self._knob_x = float(value)
        self.update()

    knobPosition = pyqtProperty(float, get_knob_position, set_knob_position)

    # ------------------------------------------------------------------ #
    # Zdarzenia
    # ------------------------------------------------------------------ #

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() is Qt.MouseButton.LeftButton and self.isEnabled():
            self._pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() is Qt.MouseButton.LeftButton and self._pressed:
            self._pressed = False
            if self.rect().contains(event.position().toPoint()) and self.isEnabled():
                self.setChecked(not self._checked)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802 - nazwa wymagana przez Qt
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - nazwa wymagana przez Qt
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.isEnabled():
            self.setChecked(not self._checked)
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ #
    # Rysowanie
    # ------------------------------------------------------------------ #

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        palette = theme.DARK
        enabled = self.isEnabled()

        if not enabled:
            track_color = QColor(palette.surface_alt)
            knob_color = QColor(palette.text_faint)
        elif self._checked:
            track_color = QColor(palette.toggle_on)
            knob_color = QColor(palette.toggle_knob)
        else:
            track_color = QColor(palette.toggle_off)
            knob_color = QColor(palette.text_dim)

        if self._hover and enabled:
            track_color = track_color.lighter(118)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(track_color))
        radius = self.height() / 2
        painter.drawRoundedRect(QRect(0, 0, self.width(), self.height()), radius, radius)

        diameter = self.height() - 2 * TOGGLE_MARGIN
        knob_rect = QRect(int(self._knob_x), TOGGLE_MARGIN, int(diameter), int(diameter))
        painter.setBrush(QBrush(knob_color))
        painter.drawEllipse(knob_rect)

        if self._pressed and enabled:
            pen = QPen(QColor(palette.accent_bright), 1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRect(0, 0, self.width() - 1, self.height() - 1), radius, radius
            )
        painter.end()

    def sizeHint(self) -> QSize:
        return QSize(TOGGLE_WIDTH, TOGGLE_HEIGHT)


class StateBadge(QLabel):
    """Etykieta stanu opcji - zastepuje kolorowe emoji z wersji 1.x."""

    def set_state(self, state_value: str) -> None:
        text = theme.state_label(state_value)
        color = theme.state_color(state_value)
        self.setText(text)
        self.setStyleSheet(
            f"color: {color}; font-size: {theme.SIZE_TINY}px; font-weight: 600; letter-spacing: 0.8px;"
        )


class Separator(QFrame):
    """Cienka linia podzialu (zamiast ``<hr>`` w HTML)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("class", "separator")
        self.setFixedHeight(1)
        self.setStyleSheet(f"background-color: {theme.DARK.border};")


def section_title(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("SectionTitle")
    return label


def group_title(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("GroupTitle")
    return label


def dim_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("class", "dim")
    label.setWordWrap(True)
    return label


def faint_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("class", "faint")
    label.setWordWrap(True)
    return label


def mono_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("class", "mono")
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def primary_button(text: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setProperty("class", "primary")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def quiet_button(text: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setProperty("class", "quiet")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def danger_button(text: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setProperty("class", "danger")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button