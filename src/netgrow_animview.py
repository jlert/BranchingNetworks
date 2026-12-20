"""
netgrow_animview.py

Watch an animation instead of writing it to disk first.

Feature request 38. Until now the only way to see an animation was to
export it, find the file and open it in something else, which is a long
way round when the thing you are judging is a slider on the Animation
tab. This is a window that shows the frames.

It does two jobs with one class:

  * Preview animation, which renders nothing to disk at all. The frames
    are made small (`render_growth(kind="preview")`) and arrive here as
    they are drawn, so the network appears growing straight away and is
    then played back, looped, at the frame rate the Animation tab says,
    with a slider to scrub. Changing that rate on the tab reaches an
    open window at once, through `set_fps`, because it is the playback
    clock and not the film.

  * Watching an export. The same window, fed the same small frames, while
    the full-size ones are written to disk beside them. What it costs to
    watch is measured in netgrow_anim.frame_rgb: one extra draw at about
    a third the width, which is 2 percent of a growth export and a sixth
    of a solver one.

Nothing here knows how a frame was made, and neither animator knows this
exists: they are handed a callback and a width. The Qt half stays in this
file so the renderers can still be imported without a display.

The frames are kept as QImages so the playback can loop and scrub without
re-rendering. That is the one real cost, so `preview_width` sizes them to
fit a memory budget: at the default 480 px a frame is about 0.9 MB, and a
1200-frame animation would be a gigabyte, so a long one is previewed
smaller rather than filling memory.
"""

import numpy as np

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSlider, QVBoxLayout,
)

BUDGET_MB = 320.0       # how much memory the kept frames may use
WANT_PX = 480           # how wide a preview frame is when there is room
FLOOR_PX = 240          # ... and the narrowest it is ever made


def preview_width(n_frames, aspect, want=WANT_PX, budget_mb=BUDGET_MB,
                  floor=FLOOR_PX):
    """How wide to draw preview frames so the whole animation fits in
    memory.

    A preview is worth keeping: looping and scrubbing it is most of the
    point, and re-rendering to scrub would make the window useless. So
    the frames are held, and the width follows from how many there are
    rather than being a constant that happens to be fine at 120 frames
    and a gigabyte at 1200.
    """
    n = max(int(n_frames), 1)
    a = max(float(aspect), 1e-3)
    px = (budget_mb * 1e6 / (3.0 * n * a)) ** 0.5
    return int(max(min(px, float(want)), float(floor)))


def to_qimage(rgb):
    """A QImage owning its own copy of an (h, w, 3) uint8 array.

    The copy is not optional: the array a renderer hands over is a view
    of a canvas buffer it is about to draw over, and QImage does not take
    ownership of the bytes it is given.
    """
    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w = a.shape[:2]
    return QImage(a.tobytes(), w, h, 3 * w,
                  QImage.Format.Format_RGB888).copy()


class AnimPlayer(QDialog):
    """The window: a picture and a transport, and nothing else.

    It holds no settings of its own. What the animation is, frames and
    speed included, is the Animation tab, and this window plays what it
    is handed: two homes for one number is a control arguing with
    itself, which this project has paid for before.

    Signals
    -------
    cancelled   the window was closed, or Stop pressed, while frames were
                still being made. The app cancels its worker.
    rerender    Re-render pressed. The app reads the Animation tab again
                and feeds this same window, so the loop is: move a
                slider, press Re-render, watch. It carries no arguments
                because the window holds no settings: everything about
                the animation, frames and speed included, is on the tab.
    """

    cancelled = pyqtSignal()
    rerender = pyqtSignal()

    def __init__(self, parent, title="Animation preview",
                 fps=24, hold=24, px=WANT_PX, live=True, owns=True):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setWindowTitle(title)
        self.setModal(False)
        self.frames = []            # the QImages, in order
        self.hold = int(hold)
        self.fps = max(int(fps), 1)
        self.px = int(px)
        self.rendering = bool(live)
        # Whose render is this? A preview is the window's own, and
        # closing it means stop. An EXPORT is not: the frames are being
        # written to disk and closing the window means stop watching, or
        # shutting the lid would throw away the file you asked for.
        self.owns_render = bool(owns)
        self._i = 0
        self._scrubbing = False
        self._held = 0

        lay = QVBoxLayout(self)
        self.view = QLabel("")
        self.view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.view.setMinimumSize(320, 320)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding,
                                QSizePolicy.Policy.Expanding)
        self.view.setStyleSheet("background:#ffffff; border:1px solid #bbb")
        lay.addWidget(self.view, 1)

        self.note = QLabel("")
        self.note.setStyleSheet("color:#555")
        self.note.setWordWrap(True)
        lay.addWidget(self.note)

        row = QHBoxLayout()
        self.btn_play = QPushButton("Play")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self.toggle)
        row.addWidget(self.btn_play)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self._scrub)
        row.addWidget(self.slider, 1)
        self.counter = QLabel("0 / 0")
        self.counter.setMinimumWidth(78)
        self.counter.setAlignment(Qt.AlignmentFlag.AlignRight
                                  | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.counter)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        # No frames or speed box here. They are on the Animation tab,
        # where they belong to the export as well, and one number with
        # two homes is a control arguing with itself.
        self.chk_loop = QCheckBox("loop")
        self.chk_loop.setChecked(True)
        row2.addWidget(self.chk_loop)
        row2.addStretch(1)
        self.btn_again = QPushButton("Re-render")
        self.btn_again.setToolTip(
            "Make the preview again from the Animation tab as it is now. "
            "Move a slider, press this, watch: the window stays where "
            "you put it.\n\n"
            "Speed does not need this. Change frames per second on the "
            "tab and what you are watching changes at once.")
        self.btn_again.clicked.connect(self._again)
        row2.addWidget(self.btn_again)
        self.btn_close = QPushButton("Stop")
        self.btn_close.clicked.connect(self.close)
        row2.addWidget(self.btn_close)
        lay.addLayout(row2)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.resize(560, 760)
        self.set_rendering(live)

    # ------------------------------------------------------------------
    # taking frames in
    # ------------------------------------------------------------------
    def set_rendering(self, on, what=""):
        """Rendering or not: the transport waits until there is something
        to play, and Stop means cancel while frames are still coming."""
        self.rendering = bool(on)
        self.btn_again.setEnabled(not on)
        self.btn_close.setText(
            ("Stop" if self.owns_render else "Hide") if on else "Close")
        if on:
            self.timer.stop()
            self.btn_play.setEnabled(False)
            self.btn_play.setText("Play")
            if what:
                self.note.setText(what)

    def set_fps(self, fps):
        """The playback clock, from the tab. Takes effect at once, on
        the frames already here: nothing is rendered again."""
        self.fps = max(int(fps), 1)
        if self.timer.isActive():
            self.timer.start(int(round(1000.0 / self.fps)))
        if not self.rendering and self.frames:
            self._say_ready()

    def reset(self, px=None, hold=None, owns=True):
        """Empty it for a new take, keeping the window where it is."""
        self.timer.stop()
        self.frames = []
        self._i = 0
        self._held = 0
        if px is not None:
            self.px = int(px)
        if hold is not None:
            self.hold = int(hold)
        self.owns_render = bool(owns)
        self.slider.setEnabled(False)
        self.slider.setRange(0, 0)
        self.counter.setText("0 / 0")
        self.set_rendering(True)

    def add_frame(self, i, total, rgb):
        """One frame, as it is drawn. Shown at once, and kept."""
        img = to_qimage(rgb)
        self.frames.append(img)
        n = len(self.frames)
        self._i = n - 1
        self._set_slider(n)
        self._paint(img)
        self.counter.setText(f"{n} / {max(int(total), n)}")
        mb = sum(f.sizeInBytes() for f in self.frames) / 1e6
        self.note.setText(
            f"drawing frame {n} of {max(int(total), n)} at {self.px} px "
            f"wide  ({mb:.0f} MB held)")

    def finished(self, secs=None, extra=""):
        """No more frames. Play it."""
        self.set_rendering(False)
        n = len(self.frames)
        if not n:
            self.note.setText("no frames were made" + (f"  {extra}" if extra
                                                       else ""))
            return
        self._made = secs
        self._extra = extra
        self._say_ready()
        self.slider.setEnabled(True)
        self.btn_play.setEnabled(True)
        self._i = 0
        self._held = 0
        self._show(0)
        self.play()

    def _say_ready(self):
        """The line under the picture, once there is one to play."""
        n = len(self.frames)
        run = (n + self.hold) / self.fps
        made = f" in {self._made:.0f}s" if getattr(self, "_made", None) else ""
        extra = getattr(self, "_extra", "")
        self.note.setText(
            f"{n} frames at {self.px} px wide{made}; plays for {run:.1f} "
            f"seconds at {self.fps} fps"
            f"{f' (holding {self.hold} at the end)' if self.hold else ''}"
            f"{'  ' + extra if extra else ''}")

    def failed(self, msg):
        self.set_rendering(False)
        self.note.setText(f"the preview failed: {msg}")
        if self.frames:
            self.slider.setEnabled(True)
            self.btn_play.setEnabled(True)

    # ------------------------------------------------------------------
    # playback
    # ------------------------------------------------------------------
    def play(self):
        if not self.frames:
            return
        self.btn_play.setText("Pause")
        self.timer.start(int(round(1000.0 / self.fps)))

    def pause(self):
        self.timer.stop()
        self.btn_play.setText("Play")

    def toggle(self):
        self.pause() if self.timer.isActive() else self.play()

    def _tick(self):
        n = len(self.frames)
        if n == 0:
            return
        if self._i >= n - 1:
            # The hold is played, not stored: the last frame simply stays
            # up for as long as the export's extra frames would have.
            if self._held < self.hold:
                self._held += 1
                return
            self._held = 0
            if not self.chk_loop.isChecked():
                self.pause()
                return
            self._i = 0
        else:
            self._i += 1
        self._show(self._i)

    def _scrub(self, v):
        if self._scrubbing or not self.frames:
            return
        self.pause()
        self._i = max(0, min(int(v), len(self.frames) - 1))
        self._show(self._i)

    def _again(self):
        self.rerender.emit()

    # ------------------------------------------------------------------
    # the picture
    # ------------------------------------------------------------------
    def _set_slider(self, n):
        self._scrubbing = True
        self.slider.setRange(0, max(n - 1, 0))
        self.slider.setValue(n - 1)
        self._scrubbing = False

    def _show(self, i):
        if not self.frames:
            return
        i = max(0, min(int(i), len(self.frames) - 1))
        self._paint(self.frames[i])
        self._scrubbing = True
        self.slider.setValue(i)
        self._scrubbing = False
        self.counter.setText(f"{i + 1} / {len(self.frames)}")

    def _paint(self, img):
        self.view.setPixmap(QPixmap.fromImage(img).scaled(
            self.view.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.frames:
            self._paint(self.frames[min(self._i, len(self.frames) - 1)])

    def closeEvent(self, ev):
        self.timer.stop()
        if self.rendering:
            # The app decides what that means: stopping a preview, or
            # merely stopping the watching of an export.
            self.cancelled.emit()
        super().closeEvent(ev)
