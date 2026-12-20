"""Start Branching Networks:  python3 branching_networks.py

    python3 branching_networks.py --check [PRESET]

grows a sample preset (circle_2 unless another is named) with no window
and says whether it worked. The Mac build runs it on the built app.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def check(name):
    import tempfile
    import netgrow_run
    from netgrow_paths import CONTENT
    with tempfile.TemporaryDirectory() as tmp:
        sys.argv = ["netgrow_run", str(CONTENT / "presets" / f"{name}.netgrow.json"),
                    "--png", str(Path(tmp) / f"{name}.png")]
        try:
            netgrow_run.main()
        except SystemExit as exc:
            if exc.code not in (None, 0):
                raise


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        rest = [a for a in sys.argv[1:] if a != "--check"]
        check(rest[0] if rest else "circle_2")
    else:
        from netgrow_app8 import main
        main()
