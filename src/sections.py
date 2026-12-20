"""The control panel (app v4.0): sections with folder tabs that open and close.

The column never scrolls. When the open sections don't fit, the one used longest ago closes. If a
single open section is still too tall for the window, only that section scrolls, inside itself.
"""
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QLabel, QScrollArea, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget,
)

HEADER_H = 27   # a section's tab strip
GAP = 4         # between sections


def is_dark(pal=None):
    """True if the app looks dark now."""
    return (pal or QApplication.palette()).color(QPalette.ColorRole.Window).lightness() < 128


def shades(pal):
    """The panel's colors, from the window color, so they follow a light or dark window."""
    win = pal.color(QPalette.ColorRole.Window)
    if is_dark(pal):
        return {"strip": win.darker(135), "body": win.lighter(118), "closed": win.lighter(104),
                "line": win.lighter(165)}
    return {"strip": win.darker(114), "body": win.lighter(103), "closed": win.darker(105),
            "line": win.darker(132)}


class _Quiet(QObject):
    """Grays a label's text a little, and again whenever the app turns light or dark."""

    def __init__(self, label):
        super().__init__(label)
        self.gray()
        label.installEventFilter(self)

    def gray(self):
        pal = self.parent().palette()
        c = QColor(QApplication.palette().color(QPalette.ColorRole.WindowText))
        c.setAlpha(170)
        pal.setColor(QPalette.ColorRole.WindowText, c)
        self.parent().setPalette(pal)

    def eventFilter(self, _label, e):
        if e.type() == QEvent.Type.ApplicationPaletteChange:
            self.gray()
        return False


def quiet(label):
    """Grays a label's text a little, in light or dark."""
    _Quiet(label)
    return label


class LinkLabel(QLabel):
    """A label with links, in a blue that can be read in light and in dark. (Qt's own link color is the
    same dark blue in both.) The color is part of the text, so it is set again when the look changes."""

    def __init__(self, html):
        super().__init__()
        self.html = html
        self.color()

    def color(self):
        blue = "#7ab8ff" if is_dark() else "#0b57c4"
        self.setText(self.html.replace("<a ", f"<a style='color:{blue}' "))

    def event(self, e):
        if e.type() == QEvent.Type.ApplicationPaletteChange:
            self.color()
        return super().event(e)


class HelpPopup(QFrame):
    """A help text in a small box beside its "?" button. A click anywhere else closes it."""

    def __init__(self, text, at):
        super().__init__(at.window(), Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setFixedWidth(380)
        lay.addWidget(self.label)
        self.label.setFixedHeight(self.label.heightForWidth(380))
        self.adjustSize()
        spot = at.mapToGlobal(QPoint(0, 0))
        area = at.screen().availableGeometry()
        x = spot.x() - self.width() - 8
        if x < area.left():
            x = min(spot.x() + at.width() + 8, area.right() - self.width())
        y = max(area.top(), min(spot.y() - 8, area.bottom() - self.height()))
        self.move(x, y)


class HelpWindow(QWidget):
    """The whole help in a window of its own, which can stay open beside the app."""

    def __init__(self, title, html, parent):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(title)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.text = QTextBrowser()
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.document().setDocumentMargin(20)
        self.text.setHtml(html)
        lay.addWidget(self.text)
        self.resize(560, 720)


class HelpButton(QAbstractButton):
    """A small round "?"."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.text_shown = text
        self.popup = None
        self.setFixedSize(18, 18)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("What these controls do")
        self.setAccessibleName("Help")
        self.clicked.connect(self.show_help)

    def show_help(self):
        self.popup = HelpPopup(self.text_shown, self)
        self.popup.destroyed.connect(self._closed)
        self.popup.show()

    def _closed(self, *_):
        self.popup = None

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.palette().color(QPalette.ColorRole.WindowText))
        c.setAlpha(230 if self.underMouse() else 140)
        p.setPen(QPen(c, 1.2))
        p.drawEllipse(QRectF(1.5, 1.5, 15, 15))
        f = p.font()
        f.setPointSizeF(11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "?")

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class Header(QAbstractButton):
    """A section's folder tab, with an arrow. A click anywhere on the strip opens or closes it."""

    def __init__(self, title, parent):
        super().__init__(parent)
        self.setText(title)
        self.setAccessibleName(title)
        self.open = False
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # the arrow keys and space bar stay with Run

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = shades(self.palette())
        w, h = self.width(), self.height()
        f = p.font()
        f.setBold(True)
        p.setFont(f)
        tab_w = p.fontMetrics().horizontalAdvance(self.text()) + 40
        p.fillRect(QRectF(0, 5, w, h - 5), c["strip"])
        p.setPen(QPen(c["line"], 1))
        p.drawLine(QPointF(0, h - 0.5), QPointF(w, h - 0.5))
        r = 7
        tab = QPainterPath(QPointF(0.5, h + 1))
        tab.lineTo(0.5, r)
        tab.quadTo(0.5, 0.5, r, 0.5)
        tab.lineTo(tab_w - r, 0.5)
        tab.quadTo(tab_w, 0.5, tab_w, r)
        tab.lineTo(tab_w, h + 1)
        fill = c["body"] if self.open else c["closed"]
        if self.underMouse() and not self.open:
            fill = c["body"]
        p.fillPath(tab, fill)
        p.drawPath(tab)
        if not self.open:
            p.drawLine(QPointF(0, h - 0.5), QPointF(tab_w, h - 0.5))
        text = QColor(self.palette().color(QPalette.ColorRole.WindowText))
        arrow = QColor(text)
        arrow.setAlpha(170)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(arrow)
        x, y = 14.0, h / 2
        if self.open:
            p.drawPolygon(QPolygonF([QPointF(x - 5, y - 3), QPointF(x + 5, y - 3), QPointF(x, y + 4)]))
        else:
            p.drawPolygon(QPolygonF([QPointF(x - 3, y - 5), QPointF(x - 3, y + 5), QPointF(x + 4, y)]))
        p.setPen(text)
        p.drawText(QRectF(26, 0, tab_w, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class Section(QWidget):
    """A tab strip and, when open, its controls."""

    def __init__(self, key, title, content, help_text="", preferred=None):
        super().__init__()
        self.key, self.content = key, content
        self._preferred = preferred   # gives the height it likes when there is room (the Recipe's list)
        self.header = Header(title, self)
        self.help = HelpButton(help_text, self) if help_text else None
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidget(content)
        self.scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        self.scroll.hide()

    @property
    def is_open(self):
        return self.header.open

    def min_height(self):
        """The height that shows everything in it."""
        if not self.is_open:
            return HEADER_H
        lay = self.content.layout()
        for w in reversed(self.content.findChildren(QWidget)):   # inner layouts first, so a change just
            if w.layout():                                       # made inside is counted now
                w.layout().activate()
        lay.activate()
        width = max(self.width() - 2, 50)
        h = lay.minimumHeightForWidth(width) if lay.hasHeightForWidth() else lay.totalMinimumSize().height()
        return HEADER_H + h + 1

    def preferred_height(self):
        m = self.min_height()
        return max(m, m + self._preferred()) if self.is_open and self._preferred else m

    def resizeEvent(self, e):
        self.header.setGeometry(0, 0, self.width(), HEADER_H)
        if self.help:
            self.help.move(self.width() - 25, 6)
        self.scroll.setGeometry(1, HEADER_H, self.width() - 2, max(0, self.height() - HEADER_H - 1))
        super().resizeEvent(e)

    def paintEvent(self, _e):
        if self.is_open:
            c = shades(self.palette())
            p = QPainter(self)
            p.setPen(QPen(c["line"], 1))
            p.setBrush(c["body"])
            p.drawRect(QRectF(0.5, HEADER_H - 0.5, self.width() - 1, self.height() - HEADER_H))


class SectionPanel(QWidget):
    """The column of sections."""

    changed = pyqtSignal()   # a section opened or closed

    def __init__(self):
        super().__init__()
        self.sections = {}
        self.recent = []      # section keys, the one used last first
        self._tidy = QTimer(self)   # one relayout for a burst of changes
        self._tidy.setSingleShot(True)
        self._tidy.setInterval(0)
        self._tidy.timeout.connect(self._settle)
        # After a change by hand, for a moment, a relayout may also close sections: new controls
        # show up a little later than they are added, so the first relayout can be too early.
        self._fitting = QTimer(self)
        self._fitting.setSingleShot(True)
        self._fitting.setInterval(60)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

    def minimumSizeHint(self):
        return QSize(100, 200)   # the window may be made smaller than the sections need

    sizeHint = minimumSizeHint

    def add(self, section):
        section.setParent(self)
        self.sections[section.key] = section
        self.recent.append(section.key)
        section.header.clicked.connect(lambda: self.toggle(section.key))
        section.content.installEventFilter(self)
        self.watch(section)
        section.show()

    def watch(self, section):
        """Notice clicks and typing in a section's controls, to know which was used last. Call again
        after adding controls to it."""
        for w in section.content.findChildren(QWidget):
            w.installEventFilter(self)

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress):
            w = obj
            while w is not None and not isinstance(w, Section):
                w = w.parentWidget() if isinstance(w, QWidget) else None
            if w is not None:
                self.used(w.key)
        elif t == QEvent.Type.LayoutRequest and isinstance(obj, QWidget):
            self._tidy.start()   # a section's contents got taller or shorter
        return False

    def used(self, key):
        self.recent.remove(key)
        self.recent.insert(0, key)

    def open_keys(self):
        """Open sections, the one used last first."""
        return [k for k in self.recent if self.sections[k].is_open]

    def restore(self, keys):
        """Open these and close the rest (keys: the one used last first)."""
        keys = [k for k in keys if k in self.sections]
        self.recent = keys + [k for k in self.recent if k not in keys]
        for k in self.sections:
            self._set(k, k in keys)
        self.relayout()

    def _set(self, key, on):
        s = self.sections[key]
        s.header.open = on
        s.scroll.setVisible(on)
        s.header.update()
        s.update()

    def toggle(self, key):
        if self.sections[key].is_open:
            self._set(key, False)
            self.relayout()
            self.changed.emit()
        else:
            self.open(key)

    def open(self, key):
        """Open a section (if it isn't) and make room for it."""
        was = self.sections[key].is_open
        self.used(key)
        self._set(key, True)
        self.fit()
        if not was:
            self.changed.emit()

    def needed(self):
        return sum(s.min_height() for s in self.sections.values()) + GAP * (len(self.sections) - 1)

    def fit(self):
        """Close sections, the one used longest ago first, until the rest show completely. The one
        used last always stays open."""
        closed = False
        while len(self.open_keys()) > 1 and self.needed() > self.height():
            self._set(self.open_keys()[-1], False)
            closed = True
        self.relayout()
        if closed:
            self.changed.emit()

    def fit_soon(self):
        """fit() once the changes being made now are done."""
        self._fitting.start()
        self._tidy.start()

    def _settle(self):
        if self._fitting.isActive() and self.isVisible():
            self.fit()
        else:
            self.relayout()

    def relayout(self):
        """Place the sections. Spare room goes to the Recipe's list. If they don't fit (a key changed the
        controls while a movie plays), the tallest one scrolls inside itself; nothing closes."""
        secs = list(self.sections.values())
        if not secs:
            return
        room = self.height() - GAP * (len(secs) - 1)
        for s in secs:   # the width first: heights depend on it
            if s.width() != self.width():
                s.resize(self.width(), s.height())
        heights = [s.min_height() for s in secs]
        spare = room - sum(heights)
        if spare > 0:
            for i, s in enumerate(secs):
                more = min(spare, s.preferred_height() - heights[i])
                heights[i] += more
                spare -= more
        elif spare < 0:
            i = heights.index(max(heights))
            heights[i] = max(HEADER_H, heights[i] + spare)
        y = 0
        for s, h in zip(secs, heights):
            s.setGeometry(0, y, self.width(), h)
            y += h + GAP

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()
        self.fit_soon()

    def showEvent(self, e):
        super().showEvent(e)
        self.fit_soon()
