"""Grow a network from a preset and save a PNG, with no window.

For scripts, batches and AI assistants (request 51). It runs app 8
itself, offscreen, so the picture is exactly what the app would draw:
the same controls, both networks, the same colours. Each run starts from
fresh settings, as the app does the first time it is opened, so the same
preset grows the same network whatever you last had open; --settings FILE
starts from a copy of that file instead. Your own settings file is never
touched.

    python3 python_code/netgrow_run.py PRESET --png out.png
    python3 python_code/netgrow_run.py PRESET --png out.png --final --width 3000
    python3 python_code/netgrow_run.py PRESET --set seed=7 --set murray=2.6 --png s7.png
    python3 python_code/netgrow_run.py PRESET --list        # the control keys and values
    python3 python_code/netgrow_run.py PRESET --png out.png --save-preset out.netgrow.json

--set takes a control key from --list and a value; numbers, true/false
and text are read the obvious way. A key the preset does not have is
refused, so a misspelling cannot pass silently. Without --final the
draft is drawn, which is quick; --final grows the full network, which
can take minutes on a big preset.

Exit status: 0 when the PNG was written, 1 on any failure, with the
reason printed.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from netgrow_paths import CONTENT    # the one place a data folder is named


def parse_value(text, old):
    low = text.strip().lower()
    if isinstance(old, bool):
        if low in ("true", "on", "yes", "1"):
            return True
        if low in ("false", "off", "no", "0"):
            return False
        raise ValueError(f"wants true or false, got {text!r}")
    if isinstance(old, int):
        return int(float(text))
    if isinstance(old, float):
        return float(text)
    try:
        return json.loads(text)
    except ValueError:
        return text


def fingerprint(net):
    """A SHA-1 of the network's own arrays, the same one
    presets_same.py records, so a run can be compared with the app's."""
    import hashlib
    import numpy as np
    h = hashlib.sha1()
    for k in ("pos", "parent", "edges", "flow", "side"):
        v = getattr(net, k, None)
        if v is None:
            continue
        v = np.ascontiguousarray(v)
        h.update(k.encode()); h.update(str(v.dtype).encode()); h.update(v.tobytes())
    return h.hexdigest()[:16]


def find_shape(shape):
    """The shape where the preset says, or the one file of that name in
    the content folder, as the app's own Find it... does."""
    if Path(shape).exists():
        return True, shape
    if CONTENT.exists():
        found = [f for f in CONTENT.rglob(Path(shape).name)
                 if "Backup" not in f.parts]
        if len(found) > 1:
            found = [f for f in found
                     if f.parent.name == Path(shape).parent.name]
        if len(found) == 1:
            return True, str(found[0])
    return False, shape


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("preset")
    ap.add_argument("--png", help="where to write the picture")
    ap.add_argument("--width", type=int, default=2000, help="PNG width in px")
    ap.add_argument("--final", action="store_true",
                    help="grow the full network, not the draft")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--list", action="store_true",
                    help="print the preset's control keys and values")
    ap.add_argument("--save-preset", help="also write the preset as used")
    ap.add_argument("--settings", metavar="FILE",
                    help="start from a copy of this settings file instead "
                         "of fresh ones (the file itself is never written)")
    ap.add_argument("--timeout", type=float, default=1800,
                    help="seconds to wait for a grow (default 1800)")
    a = ap.parse_args()

    data = json.load(open(a.preset))
    if not isinstance(data, dict) or "params" not in data:
        sys.exit(f"{a.preset} is not a Branching Networks preset")
    params = data["params"]

    if a.list:
        for k in sorted(params):
            if not isinstance(params[k], dict):
                print(f"{k} = {json.dumps(params[k])}")
        return
    if not a.png:
        sys.exit("say where the picture goes: --png out.png")

    for item in a.set:
        if "=" not in item:
            sys.exit(f"--set wants KEY=VALUE, got {item!r}")
        k, v = item.split("=", 1)
        k = k.strip()
        if k not in params:
            sys.exit(f"no control called {k!r}; --list shows them")
        try:
            params[k] = parse_value(v, params[k])
        except ValueError as exc:
            sys.exit(f"{k}: {exc}")

    # Fresh settings, as the app has the first time it is opened, unless
    # --settings names a file to start from. Until 20 December 2026 every
    # run started from a copy of Joe's own settings, so a lung preset grew
    # one network when the lung was the last shape he had open and another
    # when it was not.
    scratch = Path(tempfile.mkdtemp(prefix="netgrow_run_"))
    settings = scratch / "settings.json"
    if a.settings:
        shutil.copy(a.settings, settings)
    else:
        settings.write_text("{}")
    os.environ["NETGROW_SETTINGS"] = str(settings)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    preset = scratch / Path(a.preset).name
    preset.write_text(json.dumps(data, indent=1))

    sys.path.insert(0, str(CODE))
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import QTimer
    from matplotlib.figure import Figure
    import netgrow_app8 as A

    said = []
    for name in ("warning", "critical", "information"):
        setattr(A.QMessageBox, name, staticmethod(
            lambda *x, _n=name, **k: said.append(f"{_n}: {x[2] if len(x) > 2 else x}")))
    A.QMessageBox.question = staticmethod(
        lambda *x, **k: A.QMessageBox.StandardButton.Yes)
    A.QFileDialog.getOpenFileName = staticmethod(lambda *x, **k: (str(preset), ""))

    app = QApplication(sys.argv)
    w = A.Main()
    w.resize(1512, 945)
    w.show()
    w._ask_about_shape = lambda _name, shape: find_shape(shape)

    st = {"phase": "load", "t0": time.time(), "began": time.time(), "ok": False}

    def busy():
        return (w.worker is not None or w._pending is not None
                or w.debounce2.isActive())

    def finish(msg, ok):
        print(msg, flush=True)
        for s in said:
            print("  the app said:", s)
        st["ok"] = ok
        app.quit()

    def write_png():
        if w.net is None or w.domain is None:
            return finish("no network grew: " + (getattr(w, "status_text", "")
                                                  or "no shape?"), False)
        aspect = w.view_aspect()
        dpi = a.width / A.PAGE_INCHES
        fig = Figure(figsize=(A.PAGE_INCHES, A.PAGE_INCHES * aspect), dpi=dpi)
        w.draw_into(fig.add_axes([0, 0, 1, 1]))
        Path(a.png).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(a.png, dpi=dpi, facecolor="white")
        if a.save_preset:
            out = w._preset_data()
            out["made_by"] = "netgrow_run.py"
            Path(a.save_preset).write_text(json.dumps(out, indent=1))
        kind = "final" if a.final else "draft"
        finish(f"wrote {a.png} ({kind}, {len(w.net.pos):,} nodes, "
               f"fingerprint {fingerprint(w.net)}, "
               f"{time.time() - st['began']:.0f}s)", True)

    def tick():
        if st["phase"] == "load":
            st["phase"] = "draft"
            w.load_preset()
            return
        if time.time() - st["t0"] > a.timeout:
            if w.worker is not None:
                w.worker.cancel()
            return finish(f"gave up after {a.timeout:.0f}s in the {st['phase']}", False)
        if busy():
            return
        if st["phase"] == "draft" and a.final and w.domain is not None:
            st["phase"], st["t0"] = "final", time.time()
            w.solve(final=True)
            return
        write_png()

    t = QTimer()
    t.timeout.connect(tick)
    t.start(150)
    app.exec()
    shutil.rmtree(scratch, ignore_errors=True)
    sys.exit(0 if st["ok"] else 1)


if __name__ == "__main__":
    main()
