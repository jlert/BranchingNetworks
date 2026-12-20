# Branching Networks

A Mac app that grows branching networks inside a shape you draw: blood vessels, airways, capillary beds, trees. Each branch is as thick as the flow it carries, so the networks look the way real ones do. Flat pictures or 3D tubes, still or animated.

By Joe Lertola.

![Five networks grown with Branching Networks](docs/images/examples.jpg)

**[Download for Mac](https://github.com/jlert/BranchingNetworks/releases/latest)** (Apple silicon, M1 or later) · [Gallery of pictures made with it](https://branching.joelertola.com)

## How it came about

I've been an illustrator my whole career, and since the late 1990s my main tool has been 3D software. I've made many kinds of illustrations, but medical illustration is my favorite. On one job I was commissioned to illustrate a pair of lungs, and I tried to build a detailed branching network of bronchi for it. I couldn't make one that looked as detailed and realistic as I wanted. (I did finish the illustration, with simpler bronchi.) That struggle left me wanting a way to create interesting branching networks.

Now that AI can help people write software, I've built that tool with the help of Claude Code: an application that grows branching networks to fill a shape or a volume. It has a lot of settings, and the 2D and 3D images it makes can be quite surprising. I've had a lot of fun exploring the pictures and 3D objects it creates, and I hope you will too.

![The Branching Networks window, with a network grown in a lung outline](docs/images/app_window.png)

## What it does

- **Shapes.** Grow a network inside an SVG drawing, inside a 3D mesh, or on the skin of one.
- **One tree, or arteries and veins.** A single tree from one trunk, or an artery and a vein joined by capillaries.
- **Where the tips go.** Fill the shape, or keep the tips to a line, an edge, or a colour in your drawing.
- **A second network** woven through the first.
- **Pictures** as PNG, SVG or a layered Photoshop file.
- **3D tubes** as LightWave (LWO), OBJ or USD, with UV maps and weight maps.
- **Animations** of a network growing.
- **Presets.** Save every setting and the shape in one file, and grow the same network again.

## Install on a Mac

1. Download `BranchingNetworks-1.0.dmg` from the [latest release](https://github.com/jlert/BranchingNetworks/releases/latest), open it, and drag Branching Networks to the Applications folder.
2. Double-click it. The first time, the Mac says it can't check the app for malware, because it isn't signed by Apple. Click Done.
3. Open System Settings, Privacy & Security. Near the bottom it says "Branching Networks" was blocked. Click Open Anyway, then Open Anyway again, and enter your Mac's password.

After that it opens like any other app. It needs a Mac with Apple silicon (M1 or later) and macOS 12 or later.

To start, choose a sample from File > Load Preset and press Render Final. The "?" on each section of the panel explains that section, and Help > Control Atlas shows every control in pictures, at three settings each.

## Not on a Mac with Apple silicon?

Run it from the source code. It is plain Python, so on an Intel Mac this works as it is:

```
git clone https://github.com/jlert/BranchingNetworks.git
cd BranchingNetworks
pip3 install -r requirements.txt
python3 branching_networks.py
```

It is made and tested on a Mac. It may well run on Windows or Linux too, untested; if it doesn't, your friendly AI partner can doubtless brew up a version that does.

## Your files

The app's own shapes and sample presets are only read. What you make goes in a folder of yours, so a new version of the app leaves it alone:

- your settings and the presets you save: `~/Library/Application Support/Branching Networks`
- pictures and 3D files: wherever you save them. The first export of one of the app's own shapes offers your Pictures folder.

A preset remembers its shape, so keep your own shapes where they are, or the app will ask you to find them.

## Your own shapes

Draw a shape in Illustrator (or anything that writes SVG) and save it as SVG. One colour is the shape. Draw in a second colour, in the same file, to say where the tips should go: a line, a spot, an edge. A PNG works too: dark pixels are inside.

Clipping masks are ignored when the app reads an SVG, so release them (Object > Clipping Mask > Release) before you save. If you have `rsvg-convert` installed (`brew install librsvg`), the app uses it when run from source, and then clipping masks work.

3D shapes are OBJ or LWO meshes. The app grows a network inside a closed mesh, or on its skin.

## Without the window

`src/netgrow_run.py` grows a network from a preset and saves a picture, with no window. Handy for batches, and for an AI assistant working with the app:

```
python3 src/netgrow_run.py content/presets/circle_2.netgrow.json --png circle_2.png
```

Add `--final` for the full network, `--set key=value` to change a setting, and `--list` to see the settings. `docs/SETTINGS.md` lists every setting with its range and meaning, and `docs/settings.json` is the same list for programs.

## How it works

Points are scattered through the shape and joined to their neighbours. Every tip finds its cheapest path to the trunk, and a branch is simply where many paths travel together: the number of paths along an edge is the flow, and the flow sets the width (Murray's law). Busy edges are made cheaper and the paths found again, many times over, and that turns a starburst into a tree. The capillary method follows Zhang and Lorente, "The growth of capillary networks by branching for maximum fluid access", Scientific Reports, 2023.

## In this folder

- `branching_networks.py` starts the app.
- `src/` is the code. `netgrow_app8.py` is the window, `netgrow.py` grows a single tree, `netgrow_cap2.py` arteries and veins, `netgrow_mesh.py` makes the 3D tubes.
- `content/` holds the shapes (`svg/`), test meshes (`meshes/`) and sample presets (`presets/`).
- `docs/` has the list of settings and the control atlas (`docs/slider_atlas/index.html`, one page with every picture in it).
- `tests/smoke_app8.py` tests the whole app with no window.
- `packaging/build_mac.py` makes the Mac app and the disk image.

## Licence

Free to use, change and share under the GNU General Public License, version 3. See `LICENSE`.
