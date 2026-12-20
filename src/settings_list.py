"""Every setting, read off the running app 8: one list for people and AIs.

Request 51, step 2. Writes two files from the SAME walk, so they cannot
disagree with each other or with the panel:

    documentation/SETTINGS.md     a table per section, to read
    documentation/settings.json   the same, for programs and AIs

For each setting: its key (what a preset and `netgrow_run.py --set`
use), its label on screen, its section and whether it sits under More,
its kind, the slider's range and the wider range the box accepts, the
choices of a menu, its value in a fresh app, the units from its label,
and its tooltip. Run it again whenever a control changes:

    python3 python_code/settings_list.py
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from netgrow_paths import DOCS       # the one place a data folder is named

UNIT_WORDS = ("pt", "mm", "%", "degrees", "px", "frames", "seconds", "s",
              "fps", "tip spacings", "widths")


def main():
    os.environ["NETGROW_SETTINGS"] = tempfile.mktemp(suffix=".json")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(CODE))
    from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox,
                                 QFormLayout, QGroupBox, QSpinBox)
    import netgrow_app8 as A

    app = QApplication(sys.argv)
    w = A.Main()

    # which page and section each widget is in, and whether under More
    pages = [(w.tabs.tabText(i), w.pages[w.tabs._keys[i]])
             for i in range(w.tabs.count())]

    def where(x):
        for title, pg in pages:
            if pg.w.isAncestorOf(x):
                more = bool(pg.more_body is not None
                            and pg.more_body.isAncestorOf(x))
                return title, more
        return "", False

    def holds(L, x):
        """Whether layout L holds widget x, at any depth of layouts."""
        for i in range(L.count()):
            it = L.itemAt(i)
            if it.widget() is x or (it.layout() and holds(it.layout(), x)):
                return True
        return False

    def label_of(x):
        if isinstance(x, QCheckBox) and x.text():
            return x.text()
        if isinstance(x, QGroupBox):
            return x.title()
        node = x
        while node is not None and node.parentWidget() is not None:
            par = node.parentWidget()
            L = par.layout()
            if isinstance(L, QFormLayout):
                # a row's field is a widget, or a layout of several
                # (the seed beside its dice, the colour beside its chip)
                for r in range(L.rowCount()):
                    li = L.itemAt(r, QFormLayout.ItemRole.LabelRole)
                    fi = L.itemAt(r, QFormLayout.ItemRole.FieldRole)
                    if li is None or fi is None or li.widget() is None:
                        continue
                    if fi.widget() is node or (
                            fi.layout() and holds(fi.layout(), x)):
                        return li.widget().text()
            node = par
        return ""

    def tip_of(x):
        t = x.toolTip()
        if not t and isinstance(x, A.Knob):
            t = x.spin.toolTip() or x.slider.toolTip()
        return re.sub(r"<[^>]+>", "", t or "").strip()

    def units(label):
        if "," in label:
            tail = label.rsplit(",", 1)[1].strip()
            if any(tail == u or tail.endswith(" " + u) for u in UNIT_WORDS) \
                    or len(tail.split()) <= 3:
                return tail
        return ""

    out = []
    for key, x, kind, cast in w._control_table():
        sec, more = where(x)
        lab = label_of(x)
        row = {"key": key, "label": lab, "section": sec, "under_more": more,
               "kind": {"knob": "number", "spin": "whole number",
                        "combo": "choice", "check": "on or off"}.get(kind, kind),
               "default": w._get(x, kind, cast)}
        if isinstance(x, A.Knob):
            row["slider"] = [x.lo, x.hi]
            row["box"] = [x.spin.minimum(), x.spin.maximum()]
            if cast is int:
                row["kind"] = "whole number"
        elif isinstance(x, QSpinBox):
            row["box"] = [x.minimum(), x.maximum()]
        elif isinstance(x, QComboBox):
            row["choices"] = [x.itemText(i) for i in range(x.count())]
        u = units(lab)
        if u:
            row["units"] = u
        old = A.old_label(lab) if lab else ""
        if old and old != lab:
            row["app7_label"] = old
        row["tooltip"] = tip_of(x)
        out.append(row)

    DOCS.mkdir(exist_ok=True)
    (DOCS / "settings.json").write_text(json.dumps(
        {"about": "Every setting of Branching Networks app 8, read off the "
                  "running app by python_code/settings_list.py. 'key' is "
                  "the name in a preset and for netgrow_run.py --set.",
         "settings": out}, indent=1, default=str))

    def num(v):
        if isinstance(v, float):
            return f"{v:g}"
        return str(v)

    lines = ["# Every setting", "",
             "Read off the running app by `python_code/settings_list.py`; "
             "rerun it when a control changes. The same list for programs "
             "is `settings.json`. **Key** is the name in a preset and for "
             "`netgrow_run.py --set KEY=VALUE`. **Range** is the slider's; "
             "the box beside it accepts the wider range in brackets. "
             "Pictures of each control are in `slider_atlas/`.", ""]
    order = [t for t, _ in pages] + [""]
    for sec in order:
        rows = [r for r in out if r["section"] == sec]
        if not rows:
            continue
        lines += [f"## {sec or 'Not in a section (menus and hidden)'}", "",
                  "| key | label | kind | range or choices | fresh app | what it does |",
                  "|---|---|---|---|---|---|"]
        for r in sorted(rows, key=lambda r: r["under_more"]):
            if "choices" in r:
                rng = " / ".join(r["choices"])
            elif "slider" in r:
                rng = f"{num(r['slider'][0])} to {num(r['slider'][1])}"
                if r["box"] != r["slider"]:
                    rng += f" ({num(r['box'][0])} to {num(r['box'][1])})"
            elif "box" in r:
                rng = f"{num(r['box'][0])} to {num(r['box'][1])}"
            else:
                rng = "on / off"
            lab = r["label"] + (" (More)" if r["under_more"] else "")
            tip = r["tooltip"].replace("\n", " ").replace("|", "/")
            lines.append(f"| `{r['key']}` | {lab} | {r['kind']} | {rng} | "
                         f"{num(r['default'])} | {tip} |")
        lines.append("")
    (DOCS / "SETTINGS.md").write_text("\n".join(lines))
    no_tip = [r["key"] for r in out if not r["tooltip"]]
    no_label = [r["key"] for r in out if not r["label"]]
    print(f"{len(out)} settings in {len(order) - 1} sections -> "
          f"documentation/SETTINGS.md and settings.json")
    print(f"no label: {len(no_label)} {no_label[:12]}")
    print(f"no tooltip: {len(no_tip)} {no_tip[:12]}")


if __name__ == "__main__":
    main()
