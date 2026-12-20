# Branching Networks

A Mac app that grows branching networks inside a shape you draw: blood vessels, airways, capillary beds. Each branch is as thick as the flow it carries, so the networks look the way real ones do. Made for medical illustration and 3D work.

By Joe Lertola.

## What it does

- **Shapes.** Grow a network inside an SVG drawing, inside a 3D mesh, or on the skin of one.
- **One tree, or arteries and veins.** A single tree from one trunk, or an artery and a vein joined by capillaries.
- **Where the tips go.** Fill the shape, or keep the tips to a line, an edge, or a colour in your drawing.
- **A second network** woven through the first.
- **Pictures** as PNG, SVG or a layered Photoshop file.
- **3D tubes** as LightWave (LWO), OBJ or USD, with UV maps and weight maps.
- **Animations** of a network growing.
- **Presets.** Save every setting and the shape in one file, and grow the same network again.

## Run it

You need a Mac with Python 3.10 or later, and Homebrew. In Terminal, in this folder:

```
brew install librsvg
pip3 install -r requirements.txt
python3 branching_networks.py
```

The "?" on each section of the panel explains it. `docs/SETTINGS.md` lists every setting.

A Mac app you can double-click, with no Python needed, is being prepared.

## Without the window

`src/netgrow_run.py` grows a network from a preset and saves a picture, with no window:

```
python3 src/netgrow_run.py content/presets/circle_2.netgrow.json --png circle_2.png
```

Add `--final` for the full network, `--set key=value` to change a setting, and `--list` to see the settings. `docs/settings.json` is the same list for programs.

## How it works

Points are scattered through the shape and joined to their neighbours. Every tip finds its cheapest path to the trunk, and a branch is simply where many paths travel together: the number of paths along an edge is the flow, and the flow sets the width (Murray's law). Busy edges are made cheaper and the paths found again, many times over, and that turns a starburst into a tree. The capillary method follows Zhang and Lorente, "The growth of capillary networks by branching for maximum fluid access", Scientific Reports, 2023.

## In this folder

- `branching_networks.py` starts the app.
- `src/` is the code. `netgrow_app8.py` is the window, `netgrow.py` grows a single tree, `netgrow_cap2.py` arteries and veins, `netgrow_mesh.py` makes the 3D tubes.
- `content/` holds the shapes (`svg/`), test meshes (`meshes/`) and sample presets (`presets/`).
- `docs/` has the list of settings.
- `tests/smoke_app8.py` tests the whole app with no window.

## Licence

GPL version 3. See `LICENSE`.
