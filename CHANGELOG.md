# Changelog

## 2.6.5 (unreleased)

**A portable version for Windows, and portable copies look after themselves.** The new ZIP needs no installing: extract it,
run it, and everything it saves stays in its folder. A copy with an `AtlasToolkit-data` folder beside it (portable mode, on every
OS) now says what can go wrong with it, and keeps more of its data inside. Installed copies work as before.

- **The portable ZIP,** `AtlasToolkit-<version>-windows-x64-portable.zip`, is the same app as the installer's. Read its
  `READ ME FIRST.txt` or the [install guide](docs/install/windows.md#portable-version) first: moving the folder can stop the depth
  environment, and updating means deleting everything except `AtlasToolkit-data`.
- **A moved copy says what the move broke,** once: the depth environment, Blender or a folder you chose. It says nothing
  when all is well.
- **On Windows, a depth environment that moved with its folder works again by itself.** It named its own Python by the
  old path, so it did not start. When it can't be repaired, Atlas says to install it again.
- **Installing the depth environment in a portable copy warns first** that a move, or another drive letter, may stop it,
  and how much it adds to the folder.
- **Depth models stay in the portable folder** (`AtlasToolkit-data/models`), not in the user profile. Models already in the
  shared cache are still used, with no new download, and `HF_HOME` or `HF_HUB_CACHE` still win.
- **A folder Atlas can't write to is said at the start,** as settings, presets and history would be lost. A few actions
  that failed with an error there no longer do.
- **Atlas no longer freezes on Windows when it saves into a protected folder** (such as one in Program Files). Python kept
  trying two thousand million file names there; now the refusal comes back at once. This one is for installed copies too.
- **It also says when it runs from a temporary folder** (started from inside WinRAR or 7-Zip), when its `AtlasToolkit-data`
  folder is missing, and when it is in OneDrive, which locks files and would upload the depth environment. The notice about a new
  version says how to update a portable copy.
- **Setup › Storage** says how to move and update a portable copy, and why not to share its data folder. Qt's cache of
  compiled shaders no longer goes into the profile.
- **Packaging refuses a build folder that holds `AtlasToolkit-data`.** A portable copy that had run there would have put its
  owner's history and presets into the installer.
- For developers: `scripts/package.py --portable` makes the ZIP from the installer's folder. CI proves it in a job of its own
  and, for releases, moves a copy that holds a real depth environment (`docs/PACKAGING.md`).

## 2.6.4 (2026-12-16)

- **Get preset packs, Get the Basic pack and the empty preset list's link open the new presets page**,
  atlas-toolkit.org/support/presets/, after the site's redesign (the old address still redirects there). The README,
  `docs/PRESETS.md`, `docs/TOOLS.md` and the issue forms' contact links follow the new addresses too.

## 2.6.3 (2026-12-12)

**Atlas on Intel Macs.** A disk image for Intel Macs with macOS 15 or later (2018 to 2020 models), built and tested on
GitHub's Intel Mac machines beside the Apple Silicon one. Nobody has run it on a real Intel Mac yet.

- **The Intel Mac disk image**, `AtlasToolkit-<version>-macos-x86_64.dmg`, beside `…-macos-arm64.dmg`. Every tool
  works, with the same results; the install guide says which one your Mac needs.
- **No depth environment on Intel Macs, and the app says so up front.** PyTorch, which the depth models run on, has
  not been made for Intel Macs since 2024. **Setup › Components** explains it instead of offering Install, and so do the
  command line and Photo Hatching, which still draws with depth from a depth-map file or a rough depth from the
  photo's tones. The Intel version run through Rosetta on Apple Silicon points to the Apple Silicon one instead.
- **Melt on Intel Macs** needs Blender 4.2 up to 4.5 LTS, the last Blender made for them.
- **Surface Texture gives exactly the same result every time on Intel Macs.** Its normal smoothing used SciPy's
  solver, whose dot products there (Accelerate) changed in the last digit with where an array sat in memory. It
  now takes the same steps with sums that do not; results elsewhere are the same to within 1e-15.
- For developers: PyNanoInstantMeshes publishes no Intel Mac wheel, and its PyPI source can't be built, so
  `wheels.yml` builds one from upstream's matching commit (proven equal to the sdist, file for file), checks it, attests
  it and keeps it on the pre-release `wheels-3`, pinned by hash in `uv.lock`. It carries one fix of Atlas's
  (`0.0.3+atlas.2`): Instant Meshes' optimizer thread could miss its wake-up and leave a call waiting for ever, which
  once stopped a test run, so every build now makes 6000 calls, four processes at once, and fails if one hangs. CI
  runs the suite, the freeze, the gates and the install test on `macos-15-intel` too, and installs and tests the
  Intel disk image on Apple Silicon through Rosetta. The native helpers build each Mac architecture in its own tree
  (`native/build.py --arch`), the native cache names the processor, the bundle audit checks the build's architecture,
  and one list of installers in `scripts/release_notes.py` feeds the release check, `release.py` and the server.
  `docs/PLATFORMS.md` says how long Intel support can last: GitHub's last Intel runner goes in fall 2027.

## 2.6.2 (2026-12-07)

**Lighter on the computer.** A long session of previews, setting changes and 3D work could leave the whole Windows
desktop dragging, even after Atlas was closed, until the graphics driver was reset (**Win+Ctrl+Shift+B**) or the
computer restarted. Atlas now asks much less of the graphics driver and the processor, and quits for good.

- **Quitting with a Model viewer open quits.** Atlas stayed running out of sight, with its memory, its 3D views and
  their graphics memory, until the computer was restarted or the process ended in Task Manager. Quitting now
  closes the viewers and ends Atlas.
- **Space closes the Model viewer.** It emptied the window but left it open (and its memory and 3D view with it), so
  the next Space opened a second one.
- **A settings change no longer sends the model to the graphics card again.** A page shows its selection again after
  every change; the model on show, in the same display, now stays as it is. Items taken out of a 3D view free their
  graphics memory at once instead of when Python gets round to it, the plane and shape editors keep their shader
  programs instead of compiling new ones for every file, and the face-paint window frees what it used when it closes.
- **Several jobs at once share the processor.** Each worker gets its share of the cores for its maths libraries
  instead of a thread per core each (with four jobs at once, four times as many busy threads as cores), and workers
  and the helpers they start run below the window and the rest of the desktop, which stay responsive during heavy
  runs. Values you set yourself (`OMP_NUM_THREADS` and the like) are kept.
- For developers: `scripts/dev/gl_stress.py` replays a long, heavy session in the real app (tool pages, workflows,
  Model viewers, a 3D view turned all the time, dense models, the window moving between screens) and
  `scripts/dev/desktop_probe.py` measures, beside it, how quickly the Windows desktop draws, opens and moves windows.

## 2.6.1 (2026-12-04)

**More room for the work.** The workflow controls fold away or float, many workflows are easy to move between, the
Library shows a model in a viewer of its own, and Setup orders the tool groups.

- **Fold the workflow controls, or give them a window of their own.** The tinted controls under a step's settings
  (Check, Run, New variation, Cancel, Open folder) fold to one line with the arrow on their title row, keeping the
  next thing to do (Check, Run, or Cancel while it runs) at hand. The other button (or **Ctrl+Shift+D**) moves them
  to a small window that stays above Atlas, anywhere on any screen, so the step settings get the inspector's whole
  height; it shows only with the Workflows page, remembers its place, and closing it puts the controls back. Both
  are remembered, and so is the width you give the step settings.
- **Move between many workflows.** With two or more open, arrows beside the strip of tabs step to the previous and
  next one (as Ctrl+PgUp / Ctrl+PgDn), and the list button with their number (**Ctrl+Shift+W**) shows them all:
  the one shown ticked, a running one dotted, a filter above eight, and New workflow. Long names are shortened on
  their tabs (whole in the tip) and a crowded strip scrolls to the one shown, instead of squeezing every tab to a few
  letters.
- **See a 3D model in full: the Library's Model viewer.** Double-click a 3D model in the Library (a catalogue card or
  one of My assets), press **Space**, right-click › **View in 3D…** (the catalogue's cards now have a right-click menu
  too) or use the **View in 3D…** button in its details; a catalogue model is fetched or unpacked first. In a file
  chooser double-click still chooses, and **Enter** and the footer's button do what they did. One window per file,
  several at once, beside the Library: Front, Back, Left, Right, Top, Bottom and Iso views, Fit, perspective or
  orthographic, the tool pages' Display styles, Upright (as the tools see it) or As stored, **Save image…**, full
  screen and an axis gizmo (click an axis to look along it). Drag orbits, right- or middle-drag pans, the wheel zooms;
  1, 3 and 7 look from the front, right and top (Ctrl for the other side), 5 switches to orthographic, W changes the
  style and F fits.
- **Big models open fast.** The viewer picks **Draft**, **Balanced** or **Full** from the model's size: its numbers
  and a quick preview show first, then the finer level takes its place without moving the camera, and levels already
  made come back at once. The side panel shows the source, file, triangles, size, area and volume, and a **health
  check** made in the background (up to 2 million triangles by itself, a button above that): open edges, pieces,
  non-manifold edges and the rest, with **Show problems** in the view and **Open in Repair Mesh**.
- **Put the tool groups in your order.** **Setup › General › Tool groups** orders the groups (Mesh → Mesh, Mesh → SVG,
  Image → SVG, Image → Mesh, SVG · post-process) by dragging or with the arrows (Alt+Up, Alt+Down), separately for the **Tools tab**
  (side bar, top bar, Home, search, Alt+1…9, Send output to, Open with / Open in…) and the **Workflows tab** (the
  step list and Tab's quick add). Workflows follow the Tools order until you untick **Same order as the Tools tab**;
  **Default order** puts the usual one back. Changes show at once, and Reset, export and import include them.
- **Mesh tools come first.** The tool groups now stand Mesh → Mesh, Mesh → SVG, Image → SVG, Image → Mesh, then SVG ·
  post-process, everywhere tools are listed (Setup › General › Tool groups can still change it).
- **Loading shows.** While a model loads in an Aim view (on the tool's page, or from a workflow's Aim in tool…), a card
  over the view says so: a turning arc, "Loading the model…", the file and its size, and the seconds so far. The same
  card shows while a tool page first reads a file, while a workflow prepares a preview, and while it prepares a step's
  input for Aim in tool….
- **A quieter tick box on workflow steps.** The on/off box on each step's card is smaller, a soft tint with the tick in
  the highlight colour rather than a bright filled square; it takes clicks as far round as before.
- **The tool list stays on the tools' pages.** The side bar or top bar of tools no longer shows on Project, Home,
  Library or Activity, which get the whole width; `[` and its button work on the tool pages (and on Workflows, for
  the step list).
- **Nefertiti is back on the welcome window.** Its plate is again the Bust of Nefertiti in contour lines, as in 2.5.

## 2.6.0 (2026-12-02)

**Projects and the Library.** This version also brings what was made as 2.5.3 (the welcome window, file names of your own), which was
never published on its own.

- **Save the whole session as a project, and open it again.** An Atlas project (`.atlasproject`) keeps the tools in
  use with their files, settings, each file's own view (Aim, plane, painted area) and output settings, and the open
  workflow with its files. The files are referenced, not copied. The new **Project** tab (left of Home) has New,
  Open…, Save, Save as… and Back-ups…, the recent projects (ten, plus the ones you pin), what the project holds, its
  files, and its author and notes. **Ctrl+S**, **Ctrl+Shift+S** and **Ctrl+Shift+O** save, save as and open from any page; the
  Workflows page now saves its workflow in the library with **Ctrl+Alt+S**. The title shows the project's name and
  `*` while there are changes to save. Opening a project replaces the session, after asking about unsaved changes.
  A tool joins the project when you use it (files, a changed setting, Output or preset), never by being opened; it
  leaves when its list is empty and its settings are back, or by right-click › Remove from project. Output folders
  are listed apart, and only those in use.
  Each save keeps the version before it (the last ten), and an unsaved session is offered back after a crash.
  Setup › General › Open at start can reopen the last project, and the installers register the file type.
- **Files that moved or went missing.** A project keeps each file's full path and its path from the project's
  folder, so a folder moved or copied with its project opens as it is. Files still not found are listed before the
  project opens: **Locate…** one and those that moved with it are found too, or **Search a folder…** for all of them.
  A file still missing stays in its list as **Missing** and is never run (Run says so); a file setting that names a
  missing file keeps Run off until it is chosen again; a workflow's missing batch files are skipped. Right-click ›
  Locate… or the Project tab finds them later.
- **The Library: the catalogue and your own files in one place.** A new **Library** tab after Workflows (**Ctrl+4**)
  holds two sections kept apart: the **Atlas catalogue** of ready-made models, as before, and **My assets**, your own
  3D models, images, DEMs (a GeoTIFF with a coordinate system) and SVG drawings. Drop files or folders on it, or **Add
  files…** / **Add folder…**: they stay where they are (the Library links to them, never copies or deletes them), and
  each gets a picture made in the background (a clay render, the picture, a hillshade, the drawing) with its numbers
  (triangles and size, pixels, CRS and elevation range, sheet and pens). Give an asset a name, tags, notes and a star;
  the rail has All assets, Favourites, Recently used and Missing, the bar filters by type, and the search looks through
  names, files, folders, tags and notes (`type:dem`, `tag:…`, `ext:stl`), saying when the other section has matches
  too. A file that moved is flagged **Missing** (on a drive that is not connected, **Offline**): **Locate…** finds it
  and those that moved with it, **Find missing…** searches a folder, and the open tools and workflow follow. **Remove
  from Library** (Del) leaves the files alone. **Open in…** hands files to a tool made for their type, or to the
  workflow. Every file chooser now opens the Library (**Library…**), for every input kind, not only 3D models, showing
  what that tool takes; a tool page's right-click adds an input or an output to the Library. Tools say which asset
  types they take (`Inputs.assets`): Raster DEM to Mesh shows DEMs first.
- **Library folders, folding sections and tags for several.** My assets holds a tree of Library folders under All
  assets (New folder…, rename with F2, Move to, Remove folder from Library…), for any kind of asset; the files on disk
  never move.
  Drag cards or a folder onto a folder, or drop files from disk on one to add them there; a folder shows what it and
  its subfolders hold, and the search finds folder names. Files you add go into the folder you are viewing, and a
  folder from disk asks whether its subfolders become Library folders. **Remove from Library** in the details takes
  the chosen cards, or, with none chosen, the Library folder chosen in the rail (**Remove folder from Library…**: it
  asks first and says what goes with it; never off the disk). All assets, Favourites, Recently used and Missing are
  views and are never removed: the button is greyed there. Choosing a rail row no longer chooses a card by itself, so
  the button always means what is shown. The rail's **ATLAS CATALOGUE** and **MY ASSETS** fold with a
  click, and stay folded. With several assets chosen, the tags they all have can be edited for all of them, a tag only
  some have can be given to all or taken from all, and a line can be added to all their notes.
- **Sort the Library, and search by numbers.** A sort menu above the cards, with a button for its direction: the
  catalogue by its own order, name, triangles, download size, category or ready first (on this computer, then in the
  app, then to download); My assets by name (2 before 10), date added, last used, file modified, file size,
  triangles, resolution, type or Library folder. Each section remembers its choice; Recently used keeps its own order,
  newest first. Assets without that number yet come last either way, and move into place once their numbers are
  read. The cards show the value sorted by (a size, a date, megapixels). The search takes number words too:
  `tris>100k`, `size<20mb`, `px>12`, `added>2026-11`, `added>7d` (the last seven days), `used:today`, `modified<30d`.
- **Show a 3D model better, and stand it upright.** Two buttons in the Library's details of one 3D model of My assets.
  **Adjust preview…** opens it to orbit, with the card's picture made beside it from that view; **Frame the main
  piece** leaves a scan's loose crumbs out of the framing; **Use this view** keeps it. **Stand upright…** turns a
  model stored lying down or facing away into Atlas's frame (Z up, front toward −Y, as every catalogue model): pick
  its up and front, turn it in steps of 90° to 1°, or **Stand on its base** for a scan at a slant, then **Save
  upright copy** writes `<name>_upright` beside the original, centred with its base on the floor, polygons and units
  kept. The original stays exactly as it was, as the backup; the asset, the open tools, the workflow and the project
  use the copy from then on, every tool's Auto takes it as it is, and **Use the original** goes back. A picture now
  also turns a model by the frame written in its file, not only by the guess.
- **3D views in windows of their own draw again after another one closed.** Every 3D view now shares one set of
  OpenGL resources, so a viewer window (a tool's, the Library's) no longer comes up black.
- **Tick the files to run.** Every file list (a tool's inputs, a workflow's Inputs) has a tick box per file, and
  only ticked files run, so files that are already fine can stay in the list. The header's box ticks all or none;
  right-click ticks only the selected files, ticks or unticks them, and Space toggles them. With only some ticked,
  Run counts them out of the whole (**Run · 2 / 5 files**). Ticks last for the session.
- **Several workflows in a project.** The Workflows page holds every workflow of the project, one per tab in a
  slim strip above its name: **+** (or New, Ctrl+N) adds one, Open… adds a saved one or shows it if it is open,
  Ctrl+PgUp / Ctrl+PgDn switch, a tab's right-click renames, duplicates, saves in the library or removes it, and ×
  removes it after asking when it has steps or files. Each keeps its own steps, files, undo and results; one runs at a
  time while the others can be shown and edited (the running one's tab has a dot). The Project tab lists each one:
  double-click opens it, and right-click › Remove from project…, the trash button or Del takes it out after asking.
  Projects save every workflow and the one shown (`active_workflow`); one this version cannot read is kept as it is.
- **Choose the Workflows canvas's background.** Right-click empty canvas › **Canvas background**: eight tones for
  each theme, chosen so cards, arrows and text stay readable, your recent colours, and **Custom colour…**, a picker that
  previews on the canvas as you choose (Cancel puts the old colour back). The grid can be **Dots**, **Lines** (every
  fifth stronger) or none. On a custom colour the grid and hints take a light or dark ink to suit it, and a colour the
  cards barely stand out on gets a note. Dark and light each keep their own choice, in the app's settings.
- **Turn workflow steps off, or bypass them.** Every card on the Workflows canvas has a tick box (**M**): a step that
  is off does not run, nor does anything after it, so one branch, one Save or one optional step can be left out
  without rewiring; right-click › **Only the Saves after this step** runs one branch and **Turn everything on**
  restores the rest. **Bypass** (right-click or **B**) skips a tool step and hands its input on: a mesh → mesh or
  SVG → SVG step always can be, a step that changes kind only where what follows takes its input (the menu says why
  not). Check, the run, the cache and the file names all work on the graph that is left (`core/workflow.py`:
  `activity`, `Workflow.active`, `bypass_problem`); a bypassed run's files leave that step's part out of their names.
  Preview and Aim treat the step itself as on. Workflows with a step off or bypassed are saved as format 2, which
  older versions refuse rather than run everything.
- **In a workflow, each file keeps its own settings.** A step used to hold one set of settings for every file of a
  run, so aiming one model in **Aim in tool…** moved every other model's view too. Now the step shows and takes the
  selected file's settings: its view (Aim, Up / Front, plane, painted area) is always that file's own, and
  right-click › **This file only** makes any other setting its own (spacing, seed, density …). Its own settings are
  marked; **Back to the step's value** and **Use this value for every file** undo or share them. Back to workflow
  returns the view to the file that was aimed. Runs, previews, the step cache and Check use each file's settings; a
  new file starts from the step's; a file removed from the list takes its own along. They are kept in the workflow's
  draft and in projects, not in the library's `.atlasflow`, which stays a recipe with no file paths
  (`core/workflow.py`: `Workflow.per_file`, `for_file`).
- **Made to grow.** The format keeps what it does not know, loads each tool's values through the tool's own
  migration and renamed settings (a value that no longer fits gets the default, and the log says so), keeps tools
  this version does not have, and refuses a file only when a newer version says it must. `atlas-toolkit project
  check` lists a project's files and which are missing. The specification is `docs/PROJECTS.md`
  (`core/project.py`, `ui/project.py`; `Tool.load_values`, which presets now use too).

- **A welcome window opens with the app.** It says that Atlas is still under development and what that means (unexpected
  issues, your own risk, tools that can be slow or give strange results), with buttons for feedback on GitHub and support
  on Ko-fi; then what's new in the latest versions, and tips, three at a time, the next three at each start. **Don't show
  this window at start** turns it off, as does Setup › General › Welcome window; the search box (Help on macOS) opens
  it at any time. Opening the app with a file, a tool or a page goes straight there.
- **Outputs can have a name of your own.** Under Output, beside Next to each file and In a folder, a tool now has
  **File name**: the tool's own name (`{name}`) until you type yours, with the fields `{name}`, `{stem}` (the input's
  name), `{index}` (its number in the list), `{date}` and any setting's key; **Save as…** picks the folder and the name
  at once. One name for several files numbers them in the list's order (plot-1.svg, plot-2.svg …; padded from ten
  files on). The line under it shows the selected file's name or what is wrong with the name, and Run waits for a
  valid one. Two inputs with the same name from different folders saved into one folder used to write one file, the
  second over the first; each now gets its number. Setup's rule for files that exist applies as before. The command
  line has the same option: `--out-name` (`core/io.py`: `plan_outputs`).
- **The same paper sizes in every tool, a custom size in each, and inches if you like.** Every tool that lays a
  drawing out on paper (the six Mesh → SVG tools, Photo Hatching, Image to Mesh and Raster DEM to Mesh) offers one
  list of sheets: A5 to A1, 30 × 40 and 50 × 70 cm, and now Letter, Tabloid and the 9 × 12, 11 × 14 and 18 × 24 in
  art pads, plus **Custom size**, which Sketch Hatching, Stipple, Hatch Maker, FlowRep Sketch and Photo Hatching
  lacked. Custom shows Width and Height with a unit menu (mm or cm), shared by both and remembered. **Setup › General ›
  Units** switches to imperial: sheets are listed US sizes first with their sizes in inches, and custom sizes and
  margins are typed in inches. Values are still kept in mm, so presets, projects, workflows and the command line read
  the same in either, and nothing is rounded by being shown in other units. Tool versions: Contour Lines 1.2.1,
  Plotter Vision 1.7.1, Sketch Hatching 1.3.0, Stipple 1.3, Hatch Maker 7.2.0, FlowRep Sketch 0.4.0, Photo Hatching
  1.3.0, Image to Mesh 0.1.3, Raster DEM to Mesh 0.3.3.
- **The repair messages say where Repair Mesh is now.** A tool that needs a closed solid pointed to "Mesh · Prepare and
  cut", the list's name before 2.5.2; it now says Mesh → Mesh › Prepare and cut.
- **Motion Sculpture 0.6.3 sweeps models with hollows.** A closed hollow within one layer (a bubble in a sphere, the
  sinuses of Human skull) was taken for a piece that had not stayed closed, and the model was refused. The wall of a
  hollow is now swept with the piece around it, so it stays inside; one that no piece holds bounds no material and is
  left out. A model whose bones or folds cross themselves was refused too when the part that is inside out came to
  outweigh the rest under the wake; such a piece is now kept as it is. Any other model comes out exactly as before
  (`geom/cutting.py`: `solid_pieces`, `folds_through_itself`).
- **Shape Crop 0.2.0: prisms, Platonic solids, faceted stones and any model as the shape.** The Shape menu, now in
  groups, adds a **Prism** of 3 to 64 sides, a **Pyramid** of any number of sides (4 is the square one, as before),
  the **Tetrahedron**, **Octahedron**, **Dodecahedron** and **Icosahedron**, a **Faceted solid** (4 to 64 flat faces,
  with Irregularity and Seed: from an even ball of faces to a chipped stone) and **From a file**: any closed model, from
  the Library, the catalogue or a workflow step, keeping its proportions or stretched to the size, and **Place as in
  file** puts it where it was modelled. Every built-in shape is cut exactly and crops live in the Shape tab; a shape
  from a file is drawn over the model and Preview shows its cut. Box is still the default, and saved settings keep
  their meaning. A tool's menu can now have separators between groups (`None` in a `Choice`'s choices). New tests
  run the tool on catalogue models from 15k to 1M faces (`tests/test_mesh_crop_catalogue.py`).
- **A Guide to the app, in the About window.** A new **Guide** tab, before Tools, has a page for each part of the app:
  Project, Home, Tools, Workflows, Library and Activity. Each says what it is for, gives the first steps, a tip and
  what is good to know, shows its shortcuts as keys, and has a button that goes there; its links lead to the other
  pages. The pages are text files shipped with the app (`help/guide/*.md`, `core/guide.py`), so they are easy to
  keep up with the app; a top tab without one fails the tests. **Guide** in the search box opens it.
- **Every tool's settings, as a table.** On the About window's Tools tab, **Settings** under a tool unfolds what it
  does, takes and writes and what it needs, then its own settings by section: what each does, its values or range,
  its default, whether it is advanced and which other setting shows it. Settings many tools share word for word (Up,
  Front, Seed, Paper, Save pens as …) are named once under the table. It is made from the tools' own definitions, so
  it covers plug-ins too (`core/tool_help.py`).
- **The About window opens faster.** Each tab is built the first time it is shown, a guide page when it is chosen
  and a settings table when it is asked for, instead of all of it at once.
- **A file written two ways is one file to projects and the Library.** Tool pages name a file by its full real
  path, while workflows and the Library keep it as it was given, so a folder reached through a short Windows name
  (`PROGRA~1`) or a link could count twice: a project opened from such a folder thought it had moved and listed its
  files twice as missing, and relinking skipped the tools' copies. Paths are now compared by the file they lead to
  (`core/project.py`: `real_key`, `PathMap`).
- **The documentation is up to date:** tool versions in the user guide (Shape Outline 2.0.1, Image to Mesh 0.1.3,
  Raster DEM to Mesh 0.3.3), Setup › Components where some guides still said About › Setup, and the Activity and
  About sections of `docs/TOOLS.md`.
- **For contributors: every pull request runs everything.** The repository is public, so the label `full-ci` is
  gone: each pull request runs the suites on Linux, Windows and macOS and on the oldest Python, and freezes, checks
  and test-installs the app on all three (`ci.yml`, `build.yml`). `scripts/dev/preset_sample.py` runs a seeded,
  stratified sample of the official presets (an `essentials` one and another per tool) as a release check.

## 2.5.2 (2026-11-25)

**The first public release since 2.4.7.** It also brings 2.5.0 and 2.5.1 (below), which were never published on their
own: the new Shape Crop, Save pens as, the side-by-side workflow layout, and a much quicker FlowRep Sketch. This
version groups the tool lists and makes the sculpting tools work on dense models.

- **Tools come in subgroups.** The side bar, Home, the Workflows step list, About and `atlas-toolkit list` group the
  tools as the README does: Mesh → Mesh (was "Mesh · model prep") in six foldable families, Mesh → SVG and SVG in two
  each. Headers fold with a click and are remembered; Mesh → Mesh starts folded to its six headers, and opening a tool
  from elsewhere unfolds its group. Developable Surfaces moves to Surface and relief.
- **The tool list can sit along the top.** Setup › General › Tool list (or the button at the top of the side bar)
  swaps the side bar for a bar whose categories drop down as panels, every subgroup in view: point at another category
  to switch, arrow keys, Enter and Esc. It switches at once and leaves the whole width to the page.
- **Notices where they help.** A warning by the name of tools that can be slow (a small clock in the lists), an ⓘ
  beside Preview (tools and workflow steps) saying how a draft can differ, and a strip on every Aim tab saying that it
  is a simplified view and the drawing has more detail (it was only "light trace" in the read-out).
- **Dilate 0.2.0 finishes on dense models, and reaches its inflation.** On the 259k-face David head it ran for over
  ten minutes; now 1.6, with 79.5 % of the 80 % asked. Three causes: the contact search tested triangle pairs one by
  one (now a grid, with the same exact test and the same answers) and stopped at the first 128 crossings; the sliver
  fan that closes a bust's flat base crossed itself at the slightest bend (it is re-triangulated first); and one face
  left after twelve local corrections held the whole model back (now up to 48, all local). The light David head goes
  from 30 % to 79 %, Weeping Lady from 28 % to 77 %. Models that met no contact (Spot, Bob) come out byte for byte the
  same in half the time; those that did now inflate further.
- **Cuts stay closed.** A cap that the triangulation left with a gap made a block or layer an open shell: Grid Slicer
  left most of the blocks of an intricate model open, and Strata's connectors refused Doryphoros. The cut is now made
  again by manifold3d, which keeps a solid closed; a cut that already closed is unchanged (`geom/cutting.py`). Each
  block and layer is also checked as a float32 file holds it. Grid Slicer 3.2.0 (also keeps the hole of a ring-shaped
  section), Strata Sculpt 1.2.1, Plane Cut 0.1.2 (a cut it refused as not closed).
- **Compress 0.1.1 and Dilate 0.2.1 keep a dense model closed.** Simplifying to the Output face limit pinched thin
  parts of Laocoön and Discobolus together, so the result had edges four faces share, and Dilate took the model for
  an open one. The pinches are separated; where nothing was pinched the simplified model is the same as before.
  Where it was, the result changes: Dilate now inflates those models by volume, up to where they touch (it swelled
  their surface instead), and Compress's morph smooths over a coarse copy that stays closed.
- **Surface Stripes 0.3.0 and Surface Eject 0.5.0 take dense models.** A model too dense for the Band face budget
  (Laocoön, Discobolus) or for Maximum faces once its pieces are cut (Discobolus) was refused. **Simplify to fit** (on
  by default) works on a lighter copy of it, as Disintegrate and Motion Sculpture do, and the report says so; a model
  that fits is unchanged. Stripes splits the copy's longest edges first, so the budget goes where the surface is
  coarsest. A painted region is never simplified.
- **Motion Sculpture 0.6.2 sweeps thin slivers.** One sliver a cut left could turn inside out under the curl and stop
  the whole sculpture (Shattered slipstream on Doryphoros, Laocoön and Discobolus): the wake's straight edges cut its
  bend by more than the sliver's thickness. Such a piece is swept with shorter edges; every other one is unchanged.
  The check that a shell stays closed in a file, shared with Grid Slicer and Strata Sculpt, also fixes a few more.
- For tool authors: `group`, `slow` and `draft_note` in the spec, and an optional `stage_note()` on a viewer
  (docs/ADDING_A_TOOL.md); `scripts/dev/tool_times.py` measures which tools are slow.

## 2.5.1 (2026-11-24, first released in 2.5.2)

- **Plot time shows what stroke ordering saved.** Every Mesh → SVG tool that orders its strokes now shows the plot
  time the drawing would take unordered as "was …" next to **Plot time**, as Pen-up travel already did (Stipple on a
  ball: 3 h 44 → 42 min). Sketch Hatching and Stipple now report their travel before ordering too, and Depth Hatching
  uses the shared tiles. The estimate counts the travel only, not lifts saved by joining, so it never overstates the
  saving. A "was" that reads the same as the value (ordering off) is left out.
- **FlowRep Sketch 0.3.1 is several times quicker, most of all on big meshes, with the same drawings.** On the sculpted
  head (524k triangles), extraction with loading takes 47 s at 6000 quads and 70 s at 10,000 (before: about 2.5 and
  11 minutes), 2.5 minutes at 20,000 (was about 13) and 5 at 40,000: it now grows about linearly. Profiling showed the
  simplifier measuring the same patches over and over (1.45 million measures at 10,000 quads): they are now cached
  under exactly what they read, whole assessments too, and the local search recomputes only the curve costs a swap
  can change. Clustering builds its graph with array operations and refines each pair of clusters near the border
  they share, not over both whole clusters (86 s → 9 s at 20,000 quads; the step that grew as faces^1.5). Uniform
  meshes (scans, sculpts, STL) load with array operations: 32 s → 2 s for the head's faces.
- Only the clustering window can change a result: with full refinement the networks are bit for bit the old ones
  (checked on the head and on each benchmark model whose drawing changed). The window's clustering score on the head
  at 20,000 quads matches the full refinement's (slightly higher on the second stage). At 6000 quads 10 of 14
  benchmark drawings are byte-identical; the others differ by a curve or two (the wine glass and bottle lose their
  last loose ends, spot gains three strokes).
- The bar no longer sits at 9 % while clustering: it has its own steps (merging, then each refinement pass), and the
  local search and decluttering report as they go. *Remesh resolution*'s help says what each range costs.
- **A preset saved before a parameter was renamed keeps its value.** Loading one put the new parameter's default in
  first, so the old name was never read: a Hatch Maker 7.0 preset with *Everything on one pen* loaded as a layer per
  pen, without a word. Saved settings and workflows already converted; presets now do too.
- **Shape Outline 2.0.1 outlines big, intricate drawings.** On a dense Contour Lines drawing (a 259k-face head) the
  inward step of *Envelope* could come back self-intersecting from GEOS, and the union after it failed with "unable to
  assign free hole to a shell". Such a shape is now repaired first (`make_valid`, keeping every lobe).
- **Disintegrate, Motion Sculpture and Form Replicator work on catalogue-sized models.** On the catalogue (median
  200k faces) every Disintegrate and Motion essential failed on Thinker (600k) and Venus de Milo (1M), and Form
  Replicator's on Venus and one on Thinker; all now finish on both, in about a minute or less:
  - *Disintegrate 1.2.0*: a model too dense for its steps is simplified just enough that every stage fits the
    2-million-face budget (**Simplify to fit**, on: about 95,000 faces for two steps, 23,500 for three). Three-step
    presets used to fail on every catalogue model, even the 30k light copies.
  - *Motion Sculpture 0.6.0*: when the wake would exceed **Maximum faces**, a closed copy with half the faces is
    sculpted, and half again, until it fits (**Simplify to fit**, on). A dense model's section caps are what the wake
    refinement multiplies: a 259k head made over 2 million faces.
  - *Form Replicator 1.0.3*: decimating Venus or Thinker pinched the drapery at every target, so the source stayed at
    full detail and Sea Urchin, Sunflower and Toroidal Wreath were refused (96–216 copies × 1M faces). When no target
    gives a solid, the safe tidy now closes what decimation pinched. One working result changes: a model that kept its
    full detail because every target pinched (the light Venus, 40k faces a copy) now gets the Source detail asked.
  - New `geom.repair.simplified_solid`: a lighter copy of a solid that is still a solid (decimation, then the tidy).
- **Motion Sculpture 0.6.1 saves every shell closed.** A wake draws a few triangles thinner than float32 resolves, so
  some files held flattened triangles and non-manifold edges, and one shell (Shattered slipstream on Thinker) a hole.
  Only a shell that does not come through float32 intact is changed (`solid_connectors.stabilize`: closed, volume to
  one part per million).
- **Strata Sculpt 1.2.0 and Surface Eject 0.4.0 no longer stop a whole run over one connector.** On the catalogue,
  Airy Roots, Square Supports and Pinned Strata failed on both David heads ("No safe connector"), and Fine Veins on
  the heads, Thinker and the skull; changing the seed rarely helped. The 25
  connected results that worked before (both heads, and Strata on Thinker and Venus) are byte-identical; the first
  change below could in principle admit a support or branch that used to be rejected:
  - A joint that float32 welds (two vertices a cut left closer than it resolves) is accepted as written: every export
    writes float32, and the copy must still be closed, with the same pieces and volume (`solid_connectors.stabilize`,
    for both tools). This was the whole failure of Square Supports and Airy Roots on the 30k head.
  - *Strata*: a small piece a cut clips off a curl got its candidates only on its tapering rim; a pair that connects
    from none of them now tries points inside its own facing caps, the most interior first. A speck narrower than six
    of the thinnest connector, which no support fits, is left out and counted. When the fused solid cannot be
    stabilized even without branches, the support that breaks it is found by halving and left out if its gap keeps
    another (Airy Roots on Thinker).
  - *Surface Eject*: a fragment no bridge can reach (one from the base of a bust thrown up past the head) floats free
    like an unselected one, and so does one whose joint breaks the fused solid next to the others; the report names
    them. Fine Veins: one floats on each David head, two of 22 on Thinker, seven on the thin-walled skull.
- **Surface Stripes 0.2.2 makes a solid of sheets that touch.** On Venus de Milo (both sizes) Plotter broad and Plotter
  dense failed "closed-solid validation": two band sheets met along an edge once float32 welded their vertices (an
  edge four faces share, no hole), and each coarser simplification only made holes of it. Such an edge is now
  separated first (Repair Mesh's split, whose copies stay apart through every format's reload); a mesh with a real
  hole is refused as before.
- **Image to Mesh 0.1.2 and Raster DEM to Mesh 0.3.2 finish dense terraced reliefs.** Terraced relief on the gallery
  photo failed with "Collapsed terrain triangles" at 0.25, 0.35 and 0.5 mm pitch: simplifying millions of planar treads left zero-area
  triangles, boolean specks and edges that float32 welding opens. Only where that happens, the float32 copy is tidied
  and corners lying on an edge are flipped away, and it is kept
  only when it is one closed solid of the same volume. At 0.25 mm that relief has 6.5 million faces, so it still
  needs a larger export budget or a coarser pitch.

## 2.5.0 (2026-11-23, first released in 2.5.2)

**Shape Crop: keep the part of a model inside a box, sphere, cylinder or pyramid, quickly, even on large scans**
- **Shape Crop** 0.1.0 (Mesh · Prepare and cut), a new tool. Place a box, sphere, cylinder or pyramid on a model and
  keep what is inside it (**Keep inside**, the default), or **Cut away** the region, **Add the shape** to the model
  (a plinth, a block), or keep **Both remainders** (the model without the shape and the shape without the model, as one
  file or two). Each size is set on its own, so the shapes also give blocks, ellipsoids and rectangular pyramids.
- The **Shape** tab crops the model live as you move (arrows), turn (rings) and size (square handles) the shape, or
  drag a rectangle over the view and the shape fills it through the model's depth. It draws the model's light copy, so
  it stays instant on any model; Preview computes the exact result. Sizes are % of the model or model units; each file
  keeps its own placement, and presets leave it alone (the tool has no official presets).
- Closed models get closed cuts (manifold3d booleans, the shape's surface filling the cut). Open scans are clipped
  exactly along the shape, with no cracks, and stay open; Add the shape and Both remainders ask for Repair Mesh, but
  only while one of them is chosen. A scan with a real opening is no longer tidied first for nothing (that took 40 s at
  1.3 million faces).
- **Quick on big meshes**, for every mesh tool: reading and cleaning a mesh is about twice as quick (5.2 million faces:
  18 s → 8–9 s), adding a file to a tool that checks its input reads it once instead of twice (an open 1.3-million-face
  scan: 32 s → 4.5 s), the solid and watertight checks are two sorts instead of a grouping, and mesh previews come
  back about three times sooner. Shape Crop on 1.3 million faces takes 2–4.5 s, on 5.2 million 8–15 s, file and
  preview included (`scripts/dev/validate_mesh_crop.py`, 48 runs); see `docs/SHAPE_CROP.md`.
- For tool authors, three new contract fields: `Tool.needs_if` (a need for some settings only, like `requires_if`),
  `Tool.official_presets` (False: the packs carry none) and `Tool.per_input_label` (what the file list calls the
  per-file values). Plane Cut's and Mirror's plane editor and Shape Crop's shape editor now share one gizmo base,
  `ui/widgets/gizmo.py`; they behave as before.
- For developers: `geom/region.py` (placed shapes with exact crossings), `geom.mesh.first_rows` / `merge_vertices` /
  `unique_faces` / `reuse_loads`, `geom.repair.solid_body` / `closed_and_consistent` / `open_half_edges` /
  `beyond_tidy`, and `scripts/dev/validate_mesh_crop.py` (every shape and operation up to 5 million faces, timed by
  stage). `readme_gallery.py --publish --only <id>` publishes just those images.

**Save pens as: every drawing tool with several pens saves them the same way, and you choose how**
- Six tools draw with more than one pen (widths, dashes, colours): **Hatch Maker** 7.1.0, **Plotter Vision** 1.7.0,
  **Sketch Hatching** 1.2.0, **Stipple** 1.2, **FlowRep Sketch** 0.3.0 and **Photo Hatching** 1.2.0. Each now has
  **Save pens as** in its Pens section, shown once the settings give more than one pen: **A layer per pen** (the
  default, as before), **A group per pen, one layer** (apart for editing, one plotting pass), **A file per pen** (each
  pen alone on the same sheet beside the whole drawing, `name-1-fine.svg` …, all signed, so they line up) or **All
  on one pen** (one layer at the first pen's width, ordered together). The preview, the report and the travel figure
  show the pens as saved; the report lists every file written.
- Hatch Maker's *Everything on one pen* became *All on one pen*; older settings, presets and workflows carry over.
  Photo Hatching's *One layer per direction* is now *A pen per direction*.
- **FlowRep Sketch's hidden curves are dashed strokes** (1.5 mm on, 1.5 mm off), as Plotter Vision's always were.
  They were a `stroke-dasharray`, which plotters draw as a solid line. Its SVG now comes from the shared writer:
  pens are labelled `1 features`, `2 silhouette` … and the curves keep their fitted Béziers and network record.
- For tool authors: `pen_output_param()` in `atlas_toolkit.core`, and `geom.svgout.write_pens`, `arrange`,
  `pen_mode`, `pen_file` and `dashed` (moved from Plotter Vision); `drawing.saved_lines` words the files for a
  report. `docs/ADDING_A_TOOL.md` explains them.

**Workflows: a side-by-side layout with a full-height preview, foldable tabs and clear workflow controls**
- **Side by side**, a new layout beside **Stacked** (the switch is in the head, and the page remembers it). The
  pipeline sits on the left and is drawn top to bottom, with the tabs under it. The preview is on the right, at full
  height. Lay out and Fit follow the layout, and switching never changes the workflow (no edit, nothing to undo).
- **Inputs · Problems · Log · Report fold away** with the arrow beside Inputs, as the tool pages' file list does,
  for a wider preview or a taller pipeline. A slim strip keeps a button per tab, and the Problems button turns red
  or amber after a Check. A picker beside the preview's title still chooses the file. A Check with errors brings
  the tabs back on Problems, and Run or Preview without a file brings them back on Inputs.
- **Workflow controls** is now a panel of its own under the step settings: tinted, with a title and the workflow's
  status beside the buttons. Check and Run sit side by side, and the next step is always the bright button (Check,
  then Run once it passes). It uses the design tokens, so it suits the light and dark themes.
- **A run skips files its input cannot take.** The file list stays when you open another workflow, and a run used to
  try every file on it, so an image left from an image workflow failed in a mesh one. Such files now stay listed,
  marked **Not used**, and Run counts only the others. Preview and Aim say why when one is selected, and the mark
  goes when a workflow can take the file again.

## 2.4.7 (2026-11-23)

**Surface Texture 0.2.0: every run finishes, the relief survives, and it shows in the drawing**
- **No more "Texture refinement needs at least … faces".** Maximum output faces is now a budget, not a wall:
  refinement spends it on the places that miss the heightmap most and, when the next pass would not fit, refines the
  worst faces that do and stops, saying how much of the surface met the tolerance. A source already at the budget is
  textured on its own vertices. The default budget is 1,000,000 faces (up to 3,000,000; it was 400,000, capped near
  2.1 million by a hidden memory check), and presets no longer set it: it belongs to your computer.
- **Taller relief no longer needs more faces.** Displacement tolerance (% of the model's height) is now **Detail
  tolerance**, a share of the relief itself (10%), so raising the relief to make the texture visible no longer
  multiplied the faces (relief 1% h needed 2.7 times the faces of 0.4%, 2% needed 6 times). Old settings, workflows
  and presets convert. Refinement stops at 1/24 of an element (High: 1/40), so a crisp heightmap edge or a dense
  scan no longer ends in "did not converge".
- **Collision protection keeps the relief.** It used to look at 128 contacts at a time and, when there were more,
  scale the whole relief down: at 1.5% h it kept 12% of it (0.19% h, less than the 0.4% default), at 3% h 3%. Now it
  finds every crossing at once and restrains the relief only around it, fading out over a quarter of an element:
  at 1.5% h, 4% of the displacement is restrained and the full height is reached elsewhere. Relief follows normals
  smoothed over a quarter of an element, so it does not follow scan noise. With protection off, triangles are still
  kept valid instead of the run failing with "Relief creates flipped or collapsed triangles".
- **Much faster.** Crossings are found with a vectorised grid (shared with Plotter Vision's crossing lines, which
  are unchanged) instead of one triangle at a time, and refinement re-samples only what changed: the 15,000-face
  David bust takes 6–14 s with every wrapping instead of 32–91 s, and 8–13 s at 1.5% h instead of 168–311 s.
- **Large scans and cropped busts work.** The 260,000-face catalogue David head failed with every wrapping; it now
  takes 18–42 s, saving included. A model with a few self-intersections (the head has one pair) is textured around them, with a
  warning, instead of refused. A cut closed by a fan of long slivers (the catalogue's cropped busts) is
  re-triangulated first, shape unchanged: refined as it was, it took half the face budget.
- **Follow surface: fewer seams, and no relief holes at them.** Charts are made on a simplified, smoothed copy of the
  model (tens of charts instead of hundreds, in a second instead of a minute on a large scan), and at each seam the
  two charts' patterns cross-fade over **Seam blend** instead of fading to the bare skin, which left 29–51% of a head
  with little relief. The texture helper is 0.3.0 (protocol 3); charts cached by 0.1 are made again.
- **Cylindrical: caps.** Where the skin faces along the axis (a crown, under a chin), the texture is projected along
  the axis instead of crowding into a pinwheel: it looks better there and needs fewer faces (the default bust no
  longer fails at 407,600 faces).
- **Relief 1% h by default** (was 0.4%), which reads clearly in Contour Lines, Sketch Hatching and Plotter Vision at
  A3; the bundled texture workflows use it too.
- For developers: `geom/contact.py` (vectorised triangle crossings), `geom.repair.refill_flat_slivers`, and
  `scripts/dev/validate_surface_texture.py`, which now runs every wrapping at several reliefs on the ellipsoid, the
  15k bust and the catalogue head, draws each with three drawing tools and scores how much of the texture shows.

## 2.4.6 (2026-11-21)

**Several files in a tool: each keeps its own Aim and its own preview**
- **Aiming one file no longer aims them all.** With several files in a tool's list, the camera you set in the Aim
  tab (and the Camera settings) belonged to the tool, so turning, moving or zooming one file turned every file.
  Now each file keeps its own view, and the form shows the selected file's. Draw writes each file with its own.
  The same goes for every setting that belongs to a model rather than to the tool: Up, Front and Extra turn (every
  3D tool), Hatch Maker's Roll, Plane Cut's and Mirror's plane, and the painted area of Crumble, Stairs and
  Surface Eject. Their tooltips say so.
- **A new file starts from the selected file's view**, so the stages of a sequence still start alike, or from the
  view it had when you last aimed it in that tool (the last 200 files are remembered).
- **Share a view on purpose:** right-click a file › **Use its Aim for every file** (or for the selected files).
- **A preview stays with its file.** Previewing another file, or aiming it, no longer throws away or cancels the
  first file's preview: each file keeps its own until its own settings change. A file whose preview no longer
  matches says *Outdated*; going back to the settings it was made with (a preset, the same value again) shows it
  again at once, without running it again. Each file keeps its last four previews.
- **A camera still settling lands on its own file.** Selecting another file within a moment of aiming no longer
  hands the last move to the next file.
- For tool authors: a parameter's `per_input=True` (set by `camera_params()` and `frame_params()`) is what makes a
  value each file's own; see `docs/ADDING_A_TOOL.md`.

**Aim: roll the model like a clock hand**
- **New Roll in every drawing tool's camera** (Plotter Vision 1.6.0, Contour Lines 1.2.0, Sketch Hatching 1.1.0,
  Stipple 1.1, FlowRep Sketch; Hatch Maker had one already). Roll turns the model about the line of sight through
  the look-at point, clockwise positive, so it leans on the paper. It turns the model, not the paper: Contour
  Lines' slices stay level across a leaning head, Hatch Maker's hatching stays level, a light set on the model
  turns with it and a camera light stays put. Like the rest of the camera it is kept per file and never in presets.
- **The ring:** a ring round the frame in every Aim tab; drag its grip round to roll (Ctrl snaps to 15°). The
  lines already drawn just turn with it, so rolling is instant even on heavy models.
- **The dial** in the top-right corner shows where the model's top points; click it (or press `0`) to set the
  model upright again. `R` (the start view) sets it upright too.
- **Keys:** `Q` / `E` roll 5° anticlockwise / clockwise (Shift: 1°); Shift+`↑` / `↓` tilt by 5° (there was no
  tilt key); hold Ctrl while orbiting to snap Tilt and Turn to 15°.
- **Plotter Vision's Exact lines moves from `E` to `X`**, since `E` now rolls.

**The same result tiles for every Mesh → SVG tool, in a shorter bar**
- Every drawing tool now shows Ink, Pen-up travel, Plot time, at most one tile of its own, and Computed in, in
  that order (`geom/drawing.plot_tiles`). FlowRep Sketch showed only its region error; it now shows them all,
  with Region error as its own tile (amber when it is over Descriptiveness). Hatch Maker gains Computed in,
  Sketch Hatching and Contour Lines gain Pen-up travel, and Stipple gains Ink.
- The tiles are about 40% shorter: the label sits over the value, and "was …" goes beside the value
  when the tile has room, otherwise in its tooltip. A tile with a "was …" gets twice the width when there is
  room to share.

**FlowRep Sketch 0.2.0: drawings closer to the paper's, and where you aimed them**
- **The drawing now lands exactly where the Aim tab shows the model.** The Aim tab places a model the way every
  drawing tool does: with the Up and Front stored in the file (every catalogue model has them), its stage set's, or
  a guess. FlowRep Sketch's engine ignored a stored frame and made its own guess, which differs for flat or wide
  models: the catalogue's Torus and Figure-eight knot were drawn turned and up to 41 mm away from where they were
  aimed. Now both take Up and Front from the same place; on those two models the drawing and the Aim tab agree to
  0.1 mm.
- **Only real sharp features become feature curves.** A remeshed model's coarse quads made every tight but
  smooth fold (nostrils, lids, lips, ears) look sharp, and each became a short feature curve drawn as a stray
  fleck. Now a crease must also be sharp on the original surface. Small clusters of creases that touch nothing
  are left out (*Shortest sharp feature*, advanced). On *Sculpted head_flow*, 228 feature curves became 13.
- **No flowline ends in mid-air.** The paper's last step is back: a dangling end reaches the nearest curve
  when it is at most three edges away, or is shortened to its last junction, whenever the shape is still
  described within Descriptiveness.
- **Declutter parallel curves** (new, on): of two flowlines running side by side (within two edges), the one
  whose removal costs least goes, within the paper's 20 % allowance. Curves that cross the removed line stay
  whole: curves meeting head-on keep going as one, and a staggered one reaches across to the next line. On the
  sculpted head at 20°, 64 of 292 flowlines go; it used to be off, and only looked at directly adjacent lines.
- **Smooth curves and silhouettes.** Curves are smoothed between junctions (*Curve smoothing*, 0.5), so
  they no longer kink at every quad corner. The silhouette is a smooth contour that follows the surface
  between its vertices, and follows the mesh exactly along real creases such as a cut base. It used to be a
  chain of mesh edges that broke into hundreds of dashes on sculpted models. *Silhouette style › Mesh edges*
  (advanced) keeps the old look.
- **Tubes and round forms draw like the paper's.** Bottles, glasses, handles and remeshed rounded shapes came
  out as stacks of parallel rings. A one-quad strip between two rings counted as perfectly described, so
  the meridians were stripped away first and the rings could never go. Such strips are now judged by
  their boundary, as the paper judges a region's inside. Tested against the authors' own networks for six
  of the paper's models: the bottle went from 109 strokes to 49 (theirs: 38), the phone from 54 to 16
  (theirs: 20), the wineglass from 82 to 57. Spiralling flowlines from the remesher (a rounded cube wound by
  one coil) become rings, and a few faces round a remesh singularity no longer pin the curves next to them
  (a teapot kept a dense grid).
- **Fewer loose ends.** A line that stops just short of another (within 0.8 mm) is drawn on to meet it,
  floating flecks under 3 mm are left out, and short sharp-feature spurs are pruned. On the catalogue's
  David head, loose stroke ends went from 183 to 87 and floating flecks from 22 to 7.
- **Long strokes.** Short hidden gaps from grazing rays are drawn, and strokes that continue each other across
  a junction are joined. One view of the sculpted head (6000 quads, 20°) went from 1611 strokes (691 under
  2 mm) to 217 (44), with 231 flowlines and 13 feature curves instead of 190 and 228. At 30°, the paper's
  setting for organic models (now suggested in the Descriptiveness help), it draws about 190 strokes. The README's
  FlowRep picture is drawn again.

**FlowRep Sketch: remeshed models that used to fail now draw**
- **Remeshed models no longer stop with "non-manifold edges remain".** Instant Meshes leaves small defects in
  its quads: near-duplicate vertices, quads that repeat a corner, folded pairs of quads, "fin" edges shared by
  four quads, and holes in closed surfaces. Which defect appeared depended on the Remesh resolution, so a model
  failed at one value and passed at the next. FlowRep now heals the remesh before its strict checks. It welds
  the duplicates, rebuilds the faces around a defect, patches every hole the original model does not have
  (with Repair Mesh's patcher, laid back onto the surface), and keeps real openings as boundaries. If a remesh
  still cannot be used, it tries again at ±4 % before saying so. *Sculpted head_flow* (524k triangles) now
  extracts at 3000, 6000, 10000 and 20000 quads; it used to fail at 6000 and 10000.
- **No more stray loops from remesh holes.** The holes used to become boundaries, drawn as small closed
  squiggles on the face, with flowlines forced to end there. The report lists the repairs (*Remesh repairs: 3
  holes filled, 13 broken faces rebuilt*). Remeshes are cached again when they mix quads and triangles. The
  cache revision changed, so the first run after updating remeshes once more.


## 2.4.3 (2026-11-21)

**Updates**
- **Setup › General › Updates** has **Check now**: under New versions, this version with a badge (*latest*, or
  the newer version that is out), when the app last checked, and a button that asks at once, whatever the schedule.

**Aim keeps up**
- **Aim no longer freezes on scaled displays.** Every Aim tab drew its lines with round caps: Plotter Vision, Hatch
  Maker, Contour Lines, Sketch Hatching, Stipple, FlowRep Sketch, and Workflows' **Aim in tool…**. When a display
  is scaled above 100 % (125 %, 150 %, 175 %…), or Setup › UI scale is above 1, Qt strokes round caps 50 to 100 times
  slower. A frame of *Head of Michelangelo's David · light_stairs* (8 300 lines) took 1.4 s at 175 %. A paint also
  holds Python's lock, so the hidden lines waited too, and after every stop the window froze for seconds. Lines now
  have flat caps (the caps never showed at these widths). They are drawn once into layers shown inside and outside
  the frame, and the hidden lines are added batch by batch as they come. On that laptop, for the David head:

  | | before | after |
  |---|---|---|
  | frames while dragging | 2 per second | 46 per second |
  | longest freeze | 0.5–1.1 s | under 0.05 s |
  | lines done after a stop | 6.0 s | 1.0 s |

  On *Sculpted head_strata*, dragging went from under 1 frame per second (2 s behind the mouse) to 39, and lines
  are done 1.7 s after a stop instead of 31 s. At 100 % nothing changes but the speed.
- **The view keeps up with the mouse.** A move only turns the camera, and what the camera sees is worked out once
  per frame; it used to be worked out for every move, so the view trailed the hand. When a frame would still take
  over 33 ms (Exact lines on big models), it draws the outline and an even share of the other edges until you stop,
  and the read-out says how many.
- **Pause lines** (`P`, or the button beside Always fit) stops the black lines from being worked out after every
  stop. Turn, move and zoom over the trace as long as you like, and the view still goes into the settings. Then
  **Resume lines** draws them once, for the view you landed on. It helps most on heavy models, where those lines
  take a few seconds and every nudge started them again. Like Always fit, it is never saved.
- **The light trace is always light.** Decimation could stall far above the 20 000 faces asked: *Head of Pierre de
  Wissant · light_motion* (480 000 faces) stayed at 327 000, and Aim showed no lines within 90 s. Vertex clustering
  now finishes the job (17 000 faces), and that model's lines come about 4 s after a stop, with the window answering
  meanwhile. The copy is made once per file, so a new Up, Front or turn only places it again: 9 s to 1.1 s on the
  David. Only Aim uses this copy; what Preview and Draw make is unchanged, and no tool's version changes.
- `scripts/dev/aim_perf.py` drives the real Aim tab at mouse speed (drag, Shift-drag, wheel, a new Up) on a sphere,
  on stepped spheres of 4 000 to 256 000 faces (every step a crease, like Stair Sculpt's output) and on your own
  models. It reports freezes, lag, frames per second and the time to final lines, PASS or FAIL per model, and
  `--scale` tries another display scaling. `tests/test_aim_view.py` draws at 2x on purpose, since CI runs at 100 %,
  where round caps were never slow.

**More room for the preview**
- **The file list and Report / Log fold away.** The chevron left of **INPUTS** on every tool page folds them to the
  left, so the preview (Aim, Before / After, the 3D view) takes their width; the chevron brings them back at the width
  they had. While folded, a compact picker beside INPUTS selects the input, with up / down arrows for the previous
  and next file and the input's status (Ready, Saved, Error…) next to it. The choice holds for every tool and is
  remembered.
- **A one-line tool header.** The name (a size smaller), its version right beside it, a hairline and the summary
  now share one line; the summary ends in "…" when the window is narrow and shows in full, with the description,
  on hover. The category line above the name is gone (the tool list and Home show it; the name's tooltip has it),
  and the page's top margin is smaller: the preview gains about 60 px of height on every tool.

**A 3D view made for each mode**
- **The floor grid shows in every mode.** In the light theme it was drawn in a dark line colour on the dark backdrop,
  and all but vanished. The 3D view now has a look per theme and art mode:
  - *Paper, light theme:* a light studio (white fading to pale blue-grey) with a clay-toned model, so lit faces still
    stand off the backdrop, and slate grid lines. It used to be navy, almost the same as blueprint.
  - *Paper, dark theme:* the theme's navy fading to near black, the paper-toned model, grey-blue grid lines.
  - *Blueprint, both themes:* the blueprint sheet's navy and the blue of its grid, as in the 2D previews.
- The backdrop is a soft vertical gradient with a light vignette. The grid fades out towards its edge instead of
  ending in a hard square, with fainter minor lines between the major ones when they are not too dense. The
  wireframe takes each mode's colour too.
- **The Paint area window has the same look** (Surface Eject, Crumble and Stair Sculpt's painted areas): the
  backdrop, floor grid and model tone of the mode the app is in, instead of a flat panel colour and a model in the
  text colour. The painted area is the accent blue on paper, and cyan on blueprint, where blue would sink into the
  navy. Picking which faces the brush touches is unchanged: the backdrop and grid stay out of it.

**Display modes for the 3D view**
- **A Display menu** (the sphere beside the face count) replaces the edges toggle. It offers the views mesh
  software has (after MeshLab's and Meshmixer's), in one menu, remembered for every tool:
  - *Styles:* **Shaded**; **Shaded with edges**; **Hidden line**, edges only where the surface is seen, on a plain
    fill, close to how a plotter draws a mesh; **Wireframe**, every edge front and back, so density shows;
    **See-through**, the lit surface half transparent over the floor; **X-ray**, a ghost where faces turned to you
    fade and silhouettes and folds remain; **Points**, the vertices.
  - *Show:* **Smooth shading** (by vertex normals); **Back faces in orange**, so inside-out parts and the inside
    of open shells stand out; **Open edges**, the edges with a face on one side only, outlined and counted beside
    the face count; **Bounding box**; **Floor grid**.
- Open edges are counted on the full mesh when its preview is made, not on the lighter copy the view draws, so
  the count is right for big models too (up to 3 million faces; the drawing keeps 60 000 of them).
- Edges on the surface are drawn as smooth lines in a colour for each mode, and no longer break up into dots where
  they met the surface at the same depth.
- **Fixed:** a 3D view opened in blueprint mode showed paper until the mode was switched.

## 2.4.2 (2026-11-20)

**Painting on big models**
- **Painting an area is fast on big models.** The paint window of Surface Eject, Crumble and Stair Sculpt used to cast a ray for every face under the brush, so it slowed down above ~10 000 faces and froze above
  ~100 000: one click on a 330 000-face model took 77 s. It now picks what the screen shows, from a face-id image
  drawn once per view, and paints a stroke at most once a frame. One click takes about 0.03 s on 330 000 faces and
  0.04 s on 1.3 million, and the window keeps answering while you paint. Hidden faces still stay unpainted. The
  selection is saved exactly as before, so earlier selections, presets and workflows are unchanged.
- **A large painted area works.** The settings form cut text at 32 767 characters (Qt's default), so a big selection
  arrived as broken JSON: Stair Sculpt and Crumble said *Invalid selection JSON*, and Surface
  Eject went back to *Whole surface*. Text settings are never cut now, and a selection is stored as packed bits
  (`atlas.surface-selection.v2`): a painted cap on 330 000 faces is under 1 KB. Selections saved before (v1) still
  load; selections and exported selection files saved by 2.4.2 do not load in older versions.
- **Stair Sculpt** 0.1.2 exports big painted areas. On a 500 000-face head, the weld before saving could fold a
  sliver into two faces back to back, which a loader halves into a hole; the pair is now dropped (*edges too fine to
  export* before). Outputs that already saved are unchanged.
- **Motion Sculpture** 0.5.0 no longer has *Painted area* under Region › Acts on (nor the Selection tab, Painted
  geometry, Paint feather and the selection settings): it ran, but its wakes did not look right. Whole model, Height
  band and Sphere are unchanged. A preset, history entry or workflow saved with a painted area now acts on the whole
  model, and the form notes the painting settings it no longer uses.
- **Repair Mesh** 1.0.1 rebuilds again: *Always rebuild*, and *Repair, rebuild only if needed* on a model that
  needed it, stopped with a TypeError (the resampler's progress message). `test_mesh_repair` now runs a rebuild
  through the tool.
- `tests/test_painted_selection.py` checks that each of the three tools changes the model where it was painted and
  not elsewhere, and follows the paint to the other side.
- The paint window is now one shared widget (`ui/widgets/face_paint.py`, picking in `geom/screen_pick.py`);
  `scripts/dev/paint_perf.py` measures it on spheres of 20 000 to 5 million faces or on your own models.

## 2.4.1 (2026-11-20)

**One Aim for every Mesh → SVG tool**
- **The same Aim tab everywhere:** Plotter Vision, Hatch Maker, Contour Lines, Sketch Hatching, Stipple and FlowRep
  Sketch all open on an **Aim** tab, marked with a crosshair, where the drawing's view is set. It shows a light
  trace of the model (at most 20 000 faces, outline and creases), so it turns smoothly on big models and in
  Workflows' **Aim in tool…**.
- **Plotter Vision** 1.5.0: its *Vision* tab is now **Aim**, with the light trace by default (Sketch's look) instead
  of drawing every edge of the full model on every stop. **Exact lines** (`E`) brings back the live exact
  drawing, stereo included, when you want it; it is never saved.
- **Hatch Maker** 7.0.0: aims in its own **Aim** tab at last, with the same camera and controls as the other tools
  (Tilt, Turn, Distance, Look at; drag, Shift-drag, wheel, `1`-`5`, `F`, `R`), always orthographic, plus Roll. The
  drawing is no longer squeezed onto the paper whatever the view: it is drawn as framed and cut at the paper's
  drawing area, like the others (too close says so instead of drawing for ever). Azimuth and Elevation in saved
  settings and workflows carry over as Tilt and Turn; on the command line use `--theta` / `--psi`. The
  *Use the 3D view* and *Show this view* buttons are gone.
- **F fits tighter, and Always fit:** `F` now centres the model's picture and makes it as large as the frame allows
  (it used to fit a sphere around it). `A`, or the **Always fit** button, keeps doing that after every move, in
  every Aim tab; `A` again, Shift-drag or the wheel goes back to framing by hand. It is never saved.
- **Which window counts is plain:** the Input tab says *Inspect only · view set in Aim* (click it to go
  back), turns to the side you are aiming at when you open it, and never changes the drawing. Camera and View
  settings say they are set in the Aim tab (a new `note` on a settings section).

**Repair Mesh, and models that every tool takes**
- **Repair Mesh** 1.0.0 (Mesh · Prepare and cut), a new tool: it finds and fixes what stops the sculpting tools.
  That covers back-to-back faces and crumbs left by decimation, holes, non-manifold edges, parts touching at a point,
  and flipped or inside-out faces. It repairs in place (no vertex moves), fills holes flat or smooth with even
  triangles, and rebuilds by resampling only if the model is still not a solid. A rebuilt model comes back in one
  piece, at about its own face count. Light models take under two seconds; a model of a million faces takes
  about half a minute, and the log warns before a long rebuild. The report gives a before/after table
  and the tools the result is **Ready for**; **Problems** marks the bad edges in red.
- **The solid tools tidy small defects themselves:** Motion Sculpture 0.4.0, Crumble 0.1.1, Stair Sculpt 0.1.1, Surface
  Eject 0.3.3, Pipe Fill 0.1.1, Surface Stripes 0.2.1 and Developable Surfaces 0.1.1 (also Strata Sculpt's connectors
  1.1.1, Form Replicator 1.0.2). When an input fails, they first remove debris, separate non-manifold edges, wind faces
  outward and close pin-holes, without changing the surface. They say so in the Log and at the top of the Report.
  *Head of Pierre de Wissant · light* and the other light models now run with default settings.
- **When that is not enough, they say what to do:** the input is marked *Needs repair* as soon as it is added. The
  error names what is wrong (for example *457 open edges in 15 holes*) and says to run Repair Mesh, or the tool's own
  resampling option, and it shows no traceback. The Report has an **Open in Repair Mesh** button, which a toast offers
  too. On the command line, the tool prints the Repair Mesh command to run. Motion Sculpture gains *Open input ›
  Repair by resampling* like the others. Remesh/Decimate points to Repair Mesh too.
- **Surface Eject** starts on the whole surface when the remembered painted area belongs to another model.
- **Motion Sculpture** no longer stops on the slivers a layer cut leaves where it grazes the surface (*A motion piece
  could not be kept closed…*, or *refinement exceeds Maximum faces*): they hold no material and are left out.
  **Surface Stripes** tidies the mesh it decimates to its field budget, which could leave the same debris.
- **The model catalogue, revision 2:** 46 models had shipped with such damage, most of it left by decimation. Every
  model is now repaired when it is built, and `check` fails any that is not a clean closed solid (the Klein bottle
  and Boy's surface are non-orientable and stay as they are). Six more had parts touching at a single vertex, which
  a solid may have but Remesh/Decimate and Developable Surfaces refuse: those vertices are split too. The fossil whale
  is gone: once its holes were closed, the thinness check could see it was mostly thin bone (96%), which the catalogue
  does not take. 132 models, now on the `catalogue-2` release.
- **Remesh/Decimate** 0.2.0: *Uniform* and *Adaptive triangles* take seconds, not minutes or hours. There were three
  causes. On a scan, *Keep sharp features* took the noise's sharp edges as creases the remesher may not touch, so faces
  multiplied and every iteration slowed. Projecting onto the source scanned huge leaves of its search tree around a
  model's poles. And a tolerance the method could not meet doubled the density five times before failing. Now noise is
  told apart from real creases (a cube's, a chess piece's, which are kept) and set aside, which the log says. The
  search uses a bounding-volume hierarchy. A tolerance out of reach stops after the first try and says which
  tolerance or face target works. A 25 000-face bust went from minutes to 2 s, a chess pawn from 150 s to 2 s, and
  David's head from a 24-minute failure to under 2 s. A million-face scan (Ugolino) takes about 3 minutes instead
  of 7½, and the log says so up front. *Adaptive triangles* on a million-face scan used to stall for over ten minutes
  before its first iteration: PMP smoothed its curvature estimate through a million-row matrix even with no smoothing
  asked for. That is skipped now, and the same run takes under a minute. A run that would need more than Remesh/Decimate
  makes (two million faces) stops and says which setting to change, rather than retrying denser.
- **Remesh/Decimate no longer leaves flat faces** ("caps": a corner on the line of the opposite edge). They broke the
  run near creases, on Adaptive triangles on a scan, Uniform on a chess rook and Decimate on a gyroid. Decimation now
  refuses collapses that make one, which also makes it faster: the rook went from 160 s to 52 s. A last pass removes
  any left by remeshing. When a remesh still comes out broken, the tool stops at once and suggests another method;
  a denser retry only made more broken faces, over minutes. It is no longer reported as an input to repair. (Remesh
  helper 0.1.2, protocol 2.)
- For tool authors: `Tool.needs`, `core.errors.ToolError` (message, hint, a tool to open), `ctx.note()` and
  `Result.notes`, `geom/repair.py`; mesh previews can mark segments in red (`MeshData.marks`).

## 2.4.0 (2026-11-18)

**The model catalogue: models to try every 3D tool with**
- **No model at hand?** A new **Model catalogue** window offers about 130 ready-made models in nine categories:
  Light & quick, Natural heads, Busts & heads, Statues & figures, Animals, Hands, faces & masks, Natural history, Objects & test
  classics, and Shapes & forms. It opens from **Catalogue…** beside a mesh tool's inputs (and the link in its empty queue), the
  catalogue icon beside a mesh file setting, a workflow's Inputs tab and fixed-input steps, and Home's **Open the model
  catalogue…**.
- **Fluid browsing:** categories on the left, cards with clear clay previews in the middle (search, a filter for *In the app*,
  *To download* or *Local*, card size), and the chosen model's picture on the right, large, with its maker,
  date, scanner, licence and source. Ctrl or Shift picks several. **Use model** adds them like dropped files.
- **Natural heads:** realistic, modern-looking heads: Blender Studio's sculpted head, forensic facial
  reconstructions (St. Valentine, Girolamo Fracastoro, a Lagoa Santa woman, a man of Cáceres, Homo longi) and portrait
  busts (Ramón y Cajal, Claes Lindhardt, Laurana's young woman, an 18th-century singing woman).
- **Light & quick:** 24 heads, busts and statues of 15,000 to 50,000 triangles (David, the Venus de Milo,
  Nefertiti, the Thinker, the Discobolus…), lighter copies of the full scans, all in the app: every tool runs on them
  in seconds.
- **Chosen for Atlas:** solid, readable forms that draw and sculpt well; no scale bars or labels, nothing mostly
  thin (skeletons, wires, hollow vessels), no fractal clutter. The build measures thinness and refuses what fails.
- **In the app or a download away:** the simple shapes (sphere, cube, the Platonic solids, pyramid, cylinder, cone,
  capsule, torus, rounded cube) and a few favourites (David's head, a Venus de Milo bust, Nefertiti, the Doryphoros,
  Lincoln's hand and life mask, an ammonite, Spot, the Utah teapot) come inside the app, about 27 MB. The rest, the
  knots, Möbius band, Klein bottle, Boy's surface, gyroid and Menger sponge among them, download on first use from the
  catalogue's release, checked against their SHA-256, with progress on the card, Stop, and a plain message offline.
- **Where they go:** `Documents/Atlas Toolkit/Catalogue/<category>`, each model with a text file of its credits, so
  tools write their outputs beside them. Setup › Storage › **Model catalogue** changes the folder, opens it and removes
  the downloads. The command line has `atlas-toolkit catalogue list | get | remove`.
- **Licences:** only models free to use, share and change ship: CC0 / public domain, CC BY 4.0 and CC BY-SA 4.0, each
  credited in the window, beside the file and in `licenses/catalogue-models.txt` (CC BY and CC BY-SA texts added).
  Museum scans come from SMK's Royal Cast Collection, the Musée Saint-Raymond, the Smithsonian, the University of
  Pisa's natural history museum and Scan the World, via Wikimedia Commons; graphics classics from Keenan Crane's
  repository.
- **Hosting:** the downloadable models live on the public repository's `catalogue-1` GitHub release (133 files,
  369 MB), never in git.
- **Releasing in five checked steps:** `scripts/release.py check | prepare | tag | status | publish` takes a version
  from the changelog entry to the published GitHub release, the server's download folder and the website's roadmap,
  asking before each outward step (docs/PACKAGING.md, "Releasing"). The install guides no longer list file sizes,
  which went stale between releases.
- **For developers:** `catalogue/recipes.toml` + `scripts/catalogue.py` build it all (fetch, prepare, thumbnails,
  index, starter set, checks); [docs/CATALOGUE.md](docs/CATALOGUE.md) shows how to add a model.
  `native/build.py` starts a build tree afresh when the compiler it was configured with is gone (a CI cache
  restored on a runner whose Visual Studio moved on stopped the 2.4.0 release build). Downloads now share
  `core/download.py` with the depth environment's installer and the update check.

## 2.3.2 (2026-11-17)


**The app says when a new version is out**
- **It asks first, once:** a strip under the top bar asks *Hear about new versions?* **Check once a day** or **No
  thanks**; Setup › General › **New versions** changes the answer later (ask me, check once a day, never check).
- **The check** (new `core/updates.py`) asks atlas-toolkit.org for the latest public version number, at most once a
  day, off the UI thread; GitHub's latest release is asked if the site does not answer. The request carries no
  identifier, no version and nothing about the person; any failure is silent.
- **When one is out:** *Atlas Toolkit X.Y.Z is out*, with **Download**, **What's new**, **Skip this version** (a later
  version is offered again) and **×** (until the next start). An early-access build ahead of the public one is
  never told to go back.
- **About › Check for updates** asks at any time and says what it found, even a version that was skipped.
- `ATLAS_TOOLKIT_NO_UPDATE_CHECK=1` turns checking off (tests, screenshots, managed computers). The check's state
  stays on the computer: Export settings carries the choice, not the dates or versions seen.

**The free Basic pack is one click away**
- **A tool with no presets says where to get some:** the hint under its preset drop-down now links to the official
  packs' page (atlas-toolkit.org/presets/), where the free Basic pack gives every tool a preset to start from. The app
  still ships no presets.
- **Setup › Presets** gains **Get preset packs**, which opens the same page.
- Links in hints take the theme's accent colour, not Qt's default blue.

## 2.3.1 (2026-11-14)

**The depth environment installs on hardened Windows machines**
- **The fix:** on managed work computers the installer stopped at "Get Python" with *os error 448* ("untrusted mount
  point"). `uv python install` makes a folder link (a junction) for each Python version, and a security policy there
  refuses to follow links made by the user's account ([uv#19616](https://github.com/astral-sh/uv/issues/19616)). The
  installer now downloads the standalone Python itself:
  - pinned in `depth_runtime.json` and checked by SHA-256, like uv;
  - unpacked into `ml-runtime-base/python-3.13.18`;
  - handed to `uv venv` as an ordinary interpreter.

  uv never installs Python, so no link is made, on any OS.
- **Clean-up:** the folder that 2.3.0's uv used (`ml-runtime-base/python`, with its link) is deleted once a new
  environment is in place. An environment made by 2.3.0 keeps working until then.
- **The error has a name:** if Windows still refuses a link, the installer says so in plain words (a security policy
  on this computer), instead of "See the details below".

## 2.3.0 (2026-11-13)

**The depth environment installs from the app**
- **One button:** Setup › Components › **Install…** sets up Photo Hatching's depth environment (PyTorch and the
  model libraries) for anyone, including people who installed Atlas from an installer. They no longer need Python of
  their own, a terminal, or the source tree. Before anything is downloaded, the installer window shows:
  - the graphics card it found and the build it chose, with the reason;
  - the download size, the disk space needed and kept, and the expected time;
  - the folder it installs into;
  - a tick, note or cross for disk space, the folder, and the download sites;
  - any other environment that would be used instead.
- **While it installs:** each stage and one progress bar with the size, speed and time left. Details shows uv's own
  output, and everything goes to a log file. Cancel removes what was begun. The app stays usable, and the
  Components card shows the progress.
- **When it ends:** it says what it proved (the PyTorch version and the device it runs on), where the environment
  is, its size and the time it took. A failure says why, in plain words: the network, a proxy's certificate, a full
  disk, a locked file, or a GPU check that failed (with the next build to try). It also offers Copy details and Try
  again. **Check** proves the environment still works, and **Remove** deletes everything the installer put there.
- **The card is found automatically** (new `core/gpu.py`): `nvidia-smi` gives the card, its driver and compute
  capability. Without it, Windows' display adapters or Linux's PCI devices still tell a card with a missing driver
  (or the nouveau driver) from no card at all. The build:
  - **CUDA 13.0** for Turing and newer with driver 580 or newer;
  - **CUDA 12.6** for Maxwell to Volta, or drivers 528 to 579;
  - **CPU** otherwise, with what would allow the GPU build;
  - **PyTorch for macOS** on a Mac.
- **The environment has to prove itself first.** It is built in `ml-runtime.partial` and must show that PyTorch sees
  the GPU, has code for its architecture and calculates correctly on it, or it is not put in place. A half-made
  environment is never where the app looks, and the old one stays until the new one works. Before the swap, an idle
  worker is restarted (`Runner.recycle_process_lane`), so the running depth server lets go of its files.
- **Pinned:** `geom/depth_runtime.json` pins uv 0.13.6 (checked by SHA-256), Python 3.13, PyTorch 2.14.1 for each
  build, and the model libraries at exact versions. uv and its Python stay in `ml-runtime-base`, beside the
  environment.
- **Command line:** `atlas-toolkit components` lists what is found and the card, and `components install / check /
  remove depth` do the same as the window. This works on a server or over SSH, with the same summary, stages and
  result.
- `scripts/setup_ml.py` now runs this installer (into `.venv-ml`, or `--user`). The pasted commands in Setup are gone
  (on Windows they only worked in Command Prompt), and so is the duplicated package list.
- `ml/depth_server.py` gains `--probe` (versions, device, a sanity check on the GPU, with nothing downloaded) and
  `--fetch MODEL`.
- **Tests:** `tests/test_depth_runtime.py` tests detection, the build table, the plan and the whole install against
  a stand-in uv, in seconds. The real download runs only for releases: `scripts/dev/depth_install_test.py` runs on all
  three OSes on the frozen app (`build.yml` with `depth: true`, which `release.yml` passes), and by hand on an NVIDIA
  machine.

**Setup › Components folds each component's details**
- A component's card shows its name, status, buttons and where it was found; **Details** unfolds which tools use it,
  why, how to install it and the notes. Cards start folded, and the ones left open are remembered.

**Photo Hatching 1.1.0: a depth model's first download shows its progress**
- When a model's weights (about 1.3 GB) download on first use, the status bar shows how much has arrived, the speed
  and the time left, or that it is waiting for the network. Before, it stayed at 5 % "depth". The log says where the
  model goes, and when it is done that it will not download again.
- A failed download says how far it got and what to check (the connection, a proxy, a full disk). Cancel stops the
  download and deletes its partial file, which Hugging Face never reuses. Partial files left by an earlier killed
  download are cleared before the next one. A download that keeps going no longer gives up after 30 minutes; one
  that receives nothing for 4 minutes stops and says so.
- Quick previews never start a download. Until the model is there they use the rough depth, with a warning, and
  Hatch downloads it.
- The installer's **Check with a model** shows the same download's progress, a line every few seconds.
- Models download over plain HTTPS, not Hugging Face's Xet transfer, which writes in bursts and left the bar
  standing still. The installer's "download the model now" uses the same method. A user's own `HF_HUB_DISABLE_XET`
  setting still wins.

## 2.2.0 (2026-11-12)

**Open source: Atlas Toolkit is free software under GPL-3.0-or-later**
- **The licence:** `LICENSE` holds the GPL version 3, and `COPYRIGHT.md` the notice ("João Gonçalves (sci.co.plot)
  and contributors") and what the licence does not cover: third-party parts, preset packs, your own outputs, and the
  name and logo (`TRADEMARKS.md`).
- **The metadata agrees:** `pyproject.toml` (an SPDX licence expression, license files, project URLs), the deb and rpm
  packages, the Windows installer's publisher and copyright, and the About window. `tests/test_licence.py` checks that
  they agree.
- **About:**
  - A new **Licence and support** card, with links to Ko-fi and atlas-toolkit.org.
  - The footer names the licence.
- **Leaner bundles:** libigl's GPL and AGPL modules (CGAL, TetGen) and Shewchuk's Triangle, which is not open source,
  stay out of every bundle. Atlas never used them. `scripts/audit_bundle.py` also fails a build that carries them, or
  one that lacks the app's own `LICENSE`.
- **Notices:**
  - `THIRD_PARTY_NOTICES.md` turns its licence audit into a compliance section.
  - The developable helper is confirmed GPL-2.0-or-later, from its upstream file headers.
- **Presets:** `docs/PRESETS.md` describes the tiers (Basic free; Essentials and Complete paid), the official packs'
  licence, and where to get them. Paid preset values never enter the repository.
- **Preset leak check:** `scripts/dev/preset_leak_check.py`, also run by `tests/test_private_presets.py` when the
  packs are configured, finds paid preset values in any tracked file. What it found is now out:
  - 19 example workflows held a paid preset's settings. Each keeps its choices, and its tuned numbers are back to
    the tool's defaults.
  - A Bend command line equalled a preset.
  - Five docs spelled out presets' values (Line Simplify, Line Smooth, Raster DEM, Developable Surfaces, 3D
    parameters) and now describe them in words.
  - A dev validation script reproduced a preset.
- **Ready to publish:**
  - The exe's company name is sci.co.plot.
  - The agent notes and the dev config example no longer name private repositories or folders.
  - CI comments no longer speak of a private, billed repository.
  - The guard tests no longer hold personal identifiers. The machine-path check now finds any user or home
    folder.
  - `.claude/` and `.ruff_cache/` are ignored.
- **CI for a public repository:** every pull request ends in one required check, `ci-ok`.
  - Markdown-only pull requests run the documentation tests in a couple of minutes instead of the full suites.
  - `cache.yml` keeps the native helpers' build cache warm on `main`, so pull requests stop compiling them from
    scratch.
- **New files:** `CONTRIBUTING.md` (DCO sign-off), `CODE_OF_CONDUCT.md`, `SECURITY.md`, `TRADEMARKS.md` and
  `.github/FUNDING.yml` (Ko-fi). CI reads the presets repository's name from a variable only.
- **The public repository:** github.com/atlas-toolkit-org/AtlasToolkit.
  - Pull requests need a DCO sign-off (`.github/dco.yml`) and a green `ci-ok`.
  - The README shows CI, licence and Ko-fi badges, and counts 48 tools.
  - The install guides say where to download each package.

## 2.1.1 (2026-11-10)

**Preset packs: manage, sign and install them; Setup and About narrow with the window**
- **Setup › Presets** manages it all:
  - The preset packs, with each one's tier, version and status.
  - Every preset, by tool group and tool, with search. Each is marked Mine, Official, Outdated or Hidden.
  - Filters that combine: tool group, type (Mine, Official, Trusted publisher, Not verified), source (My presets or one pack), state (Outdated, Hidden, Copied from a pack, In several tiers, Has notes) and tag. Search also reads tips and tags; a count says how many presets the filters let through, and Clear filters resets them. Each choice shows how many presets it would list, and one that would list none is greyed out, so a filter such as In several tiers (with one tier installed) no longer empties the list without a word.
  - Actions: save yours to a file, copy a pack's preset to yours, rename or delete yours, hide or show a pack's, remove a pack.
  - Deleting a pack preset hides it instead (it belongs to the pack), and both ask first.
  - Each preset menu has **Manage presets and packs…**, which opens the tab on that tool.
- Official packs are signed. A pack signed by a publisher key the app trusts, and unchanged since, shows **Official**; an edited copy shows **Modified**. The check is a pure-Python Ed25519, so nothing locks and nothing goes online, and the bundle gains no new dependency.
- The installers register `.atlaspreset` and `.atlaspack` on Windows, Linux and macOS, so opening one loads it (after asking).
- A pack is one file that holds everything needed to install and check it: its presets, licence, signature and the signer's public key. A `.zip` of a pack's folder, or a `.zip` holding packs and preset files (a store download with a readme), loads the same way, from the preset menu, Setup › Presets, a drop or the command line.
- Loading shows what the files hold and what loading them would do before anything changes:
  - install, update (version 1 → 2) or replace;
  - already installed, or older than the installed copy;
  - already included in a higher tier you have;
  - cannot install, because it needs a newer app.
  
  Unsigned or modified packs, and replacing an Official copy with a lesser one, need **Install anyway**. `atlas-toolkit presets inspect` shows the same without installing, and `presets import --force` overrides.
- Packs signed by other publishers install as **Signed, publisher not trusted**. Setup › Presets (**Trust publisher…**), the load dialog and `presets import --trust` can trust their key, shown as a fingerprint to compare with the publisher's site. Their packs then show **Trusted publisher**.
- Official packs can move to a new signing key without an app update: a key the app knows endorses the new one, and the endorsement travels inside each pack.
- Fixed: About › Credits did not narrow with the window. The Built with list stayed two parts a row on one line each, so a narrow window cut off its right side. It is now one part a row and wraps, and the header's tagline wraps too.
- Fixed: Setup › Components and Setup › Presets did not narrow with the window either: long button rows cut off their right side. Their buttons now wrap onto a second line, and a component's buttons sit under its name.
- For developers: `scripts/dev/preset_sheet.py` renders a tool's pack presets and draft candidates side by side, with how far apart they look, for authoring and reviewing pack presets.
- Tool versions are unchanged: no tool's settings, outputs or defaults changed.

## 2.1.0 (2026-11-07)

**Presets are data: save and load preset files, load preset packs**
- Presets are files now, not part of the app. Your own presets live in `presets/mine/<tool>.atlaspreset` in the settings folder. Preset packs (`.atlaspack`, one file per tier of a collection such as Essentials or Complete) add their own heading to each tool's Presets drop-down, and owning two tiers lists each preset once. See `docs/PRESETS.md`.
- The Presets drop-down gains a menu: **Save these settings to a file**, **Save my presets to a file**, **Load presets from a file** (an `.atlaspreset` joins My presets, renaming a clash; an `.atlaspack` installs the pack), **Copy this preset to My presets** (pack presets are copied before they can be changed or saved to a file) and **Delete a preset of mine**, which now asks first, as saving over one of yours does. Dropping preset files on the window loads them too.
- The app ships with no presets, so every drop-down starts empty. Every tool starts from the same values as before: the 23 tools that started from a suggested preset now have its values as their defaults.
- Presets survive tool changes. A renamed setting declares its old name (`former=`) and a renamed choice its old values (`former_values=`), for presets, saved settings and workflows alike. A preset from another version applies what still fits, and the page names what did not.
- The command line: `--preset` names a preset from your own or a pack (`source:name` when two share a name), `--preset-file` takes one from a file, and `atlas-toolkit presets list | import` shows and loads them.
- Upgrading moves the presets you saved in 2.0 (inside `tools/<id>.json`) into the new store once, and imports of 2.0 settings bundles bring theirs along. Exported settings now carry your presets but never packs.
- Fixed: saving a preset dropped choice values that read "auto" (Up axis, Front).
- Tool versions are unchanged on purpose: no tool's settings, outputs or defaults changed, so saved workflows open without a version warning.

## 2.0.5 (2026-11-05)

**Skeleton Shell: a new tool empties a model and keeps only a structure on its skin**
- Skeleton Shell 0.1.0 (mesh to mesh) turns a model into a wire or plate sculpture with nothing inside, so a drawing sees through the near side to the far one. It reads the model as a surface, so the input need not be closed.
- Five structures: **Wire Cells** (geodesic Voronoi walls), **Trimesh** (regular to organic triangles), **Flow Strands** (along the form's curvature, upright or in spirals), **Ribs & Stringers** (flat ring frames with lightening holes, straps, fins or rods, with stringers and a keel) and **Cut Plate** (a pierced sheet, sharp or rounded).
- A **Second layer** adds another structure, and **Acts on** keeps part of the skin as a thin shell that lets go cell by cell across the feather. Straps, fins or rods; joint swell, taper, hand wobble and overrun. **Fuse into one solid** makes it printable.
- Eighteen presets, from Wire Dancer to Airframe. No Blender or new dependencies. See `docs/SKELETON_SHELL.md`.

## 2.0.4 (2026-11-04)

**Crumble: a new tool brings part of a model down like a building**
- Crumble 0.1.0 (mesh to mesh) fractures a side, a round patch, a painted area or the whole model into closed blocks of rock, shards, slabs or bricks. The body keeps a jagged crater as deep as **Hollow depth**, with tapered cracks spreading around it.
- The blocks let go in a staggered order and fall in a new built-in rigid-body solver, colliding with each other, the body and the floor. **Collapse** picks the moment, from just cracked to settled rubble, and the same seed gives the same event.
- Output is loose closed solids where the collapse left them, or with **Fuse into one solid** one printable solid, with thin bridges to anything floating and an optional base plate.
- Ten presets, from Rock Cluster to Demolition. No Blender or new dependencies. See `docs/CRUMBLE.md`.

## 2.0.3 (2026-11-04)

**Mesh Shatter: hub connectors tie the shards to one central point**
- Mesh Shatter 4.1: **Connect shards to a hub** ties a chosen percentage of shards (random, largest, smallest, nearest or farthest) to one point; the others float free as debris. It is off by default, and shards land in the same places either way.
- Connectors are cylinders, square bars or organic limbs. Organic ones form a **Shared tree**, whose trunks fork again and again, or **Radial stems**, with optional extra branches that grip each shard.
- **Hub position** defaults to the roomiest point near the middle of a closed model, which is always inside it, unlike a centroid. **Hub core** is a gnarled knot, a clean sphere, a miniature of the model or nothing visible.
- **Shard thickness** above 0 makes every shard a solid and fuses the connected ones with the hub into one closed piece, ready to print. At 0 shards stay open surfaces and the connectors only touch them.
- New presets: **Living Roots** and **Taut Tethers**.

## 2.0.2 (2026-11-04)

**Stair Sculpt: a new tool turns a model into a staircase**
- Stair Sculpt 0.1.0 (mesh to mesh) makes linear, turning (quarter turns or switchbacks) or helical stairs in three modes. **Carve** opens a cavity on a chosen side or where you paint and builds one staircase, or an ensemble of flights, landings, piers and arches. **Treads** keeps only the model inside the steps, so its silhouette outlines each tread. **Cut** cuts the steps into the body, as a flight up it, a groove around it or a square ramp.
- Fifteen presets. Lips, parapets and four kinds of underside give crisp parallel edges for Plotter Vision. Every result is one closed solid, in the model's own units. See `docs/STAIR_SCULPT.md`.

## 2.0.1 (2026-11-04)

**Surface Texture: automatic wrapping no longer depends on the size of the model**
- Surface Texture 0.1.1: a model of a few hundred units took minutes or crashed the unwrap helper, and a very small one could end in "Some faces could not be unwrapped". xatlas's limits are absolute, so the helper (0.2.0, protocol 2) now centres every model and unwraps it at one working size and resolution, returning UVs in the model's own units. Graphic Scales on a closed 15,000-face head now takes about 50 s. UV charts cached by earlier versions are not reused.

**A new README**
- `README.md` is now the front page and a catalogue of every tool, with a gallery of examples. The old text moved to the user guide, `docs/TOOLS.md`, and `tests/test_readme.py` keeps the catalogue complete.
- `test_procs` and `scripts/install_test.py` no longer fail at random on Windows when they read a file at the moment it is renamed into place.

## 2.0.0 (2026-11-04)

**Atlas Toolkit runs on Windows, Linux and macOS, with an installer for each**

One codebase now builds, tests and installs on all three. 1.19.3 to 1.24.0 did the work, and this release completes the documentation. See `docs/PLATFORMS.md` for what has really been proven on each OS.
- **Windows and Linux are fully supported.** macOS is built and tested automatically but not by hand: nobody has tried it on a real Mac, so `docs/dev/macos-verification.md` is the checklist for doing that.
- **Instructions:** `docs/install/` for each OS, `docs/BUILDING.md` from a clean machine to a tested build, and `docs/PACKAGING.md` for how installers are made and tested.
- **About:** Command line now says how to start it on each OS, a built app is called that instead of a "one-file app", and the credits add Python and PyInstaller's bootloader.
- **Linux notices:** a build now records the package and licence of each system library it carries, with their licence texts, in `licenses/linux-system-libraries.txt`. `THIRD_PARTY_NOTICES.md` also lists the libraries that come inside the Python packages.
- **Draft releases:** pushing a version tag runs every gate and makes a private draft release with all the installers. It never publishes (`docs/PACKAGING.md`).
- `requirements.lock.txt` no longer records the folder of the machine that made it, and `test_portability` now also checks the documents and the lock for machine paths.

Nothing is signed by a trusted certificate yet, so Windows may warn and macOS asks for **Open Anyway**. That waits for the decision on how the app will be distributed.

## 1.24.0 (2026-11-04)

**A disk image for macOS, and an AppImage for Linux**
- **macOS:** a DMG to drag into Applications, ad-hoc signed. `docs/install/macos.md` explains the first start, which macOS
  blocks until you choose Open Anyway, and how to add the command-line link. It is tested automatically on GitHub's Macs but
  not by hand yet: `docs/dev/macos-verification.md` is the checklist for a real Mac.
- **Linux:** an AppImage with the same folder the deb and rpm install, for running with no administrator rights. It goes
  through the same install test on the same six distributions.
- `LICENSE` and the third-party notices are now inside every bundle, so even a dragged `.app` or a single exe has them.

## 1.23.0 (2026-11-04)

**Real installers for Windows and Linux**
- **Windows:** an installer that needs no administrator by default, with an option to install for all users. It adds a Start
  Menu entry, opens `.atlasflow` files, and can add `atlas-toolkit` to PATH. It upgrades in place, and uninstalling leaves
  your settings alone.
- **Linux:** deb and rpm packages that install to `/opt/atlas-toolkit` with a menu entry, icon, the `.atlasflow` file type and
  the `atlas-toolkit` command. They declare the system libraries the app needs, so the package manager brings them.
- **Each installer is tested by really installing it** (`scripts/install_test.py`): every tool's self-test, the 3D view on X11
  and Wayland, nothing left running after the window is killed, a clean uninstall, and on Linux that the declared
  dependencies are complete. It runs on clean Ubuntu, Debian, Fedora and Rocky systems.
- Instructions are in `docs/install/`, and how the installers are made is in `docs/PACKAGING.md`.

## 1.22.0 (2026-11-04)

**At home on each desktop**
- **Opening files from the system works on macOS:** Finder's Open With and a drop on the Dock icon arrive as events, at start
  or later. A workflow opens as a workflow, and other files go to the tool that takes them.
- **A real macOS menu bar,** with About, Setup and Quit where people look for them, and Close Window. Other systems keep the
  window's own header, with no menu bar.
- **Shortcuts are written the Mac way there** (⌘K instead of Ctrl+K) in tooltips and the About window's list.
- **Trackpads:** a pinch zooms the 3D views, and on macOS a two-finger swipe orbits and with Shift pans. Windows and Linux
  touchpads keep what they do today. Not tried on real hardware yet.
- **Blender is found in more places:** on macOS any `Blender*.app` in Applications or `~/Applications`; on Linux also
  `/usr/local/bin`, Flatpak and unpacked tarballs. Locate accepts a whole `Blender.app`.
- **Workflows made on another OS keep their file names:** a Windows path no longer comes out whole on Linux. Two Saves that
  differ only by case count as different files on Linux, where they are.
- **PyTorch on macOS:** the setup installs PyPI's build and the commands stop asking for CUDA. Apple's GPU is opt-in with
  `ATLAS_DEPTH_DEVICE=mps`, because these models are untested on it. They run on the CPU until someone tries it on a Mac.
- The Linux window now ties to its desktop entry and icon under Wayland.

## 1.21.0 (2026-11-04)

**The app builds and runs frozen on macOS and Linux, and proves it draws**
- **`packaging/atlas_toolkit.spec` is the one recipe for every OS.** `scripts/build.py` now publishes a real
  `Atlas Toolkit.app` on macOS and an `atlas-toolkit` folder on Linux. On Windows the published exe and companion are
  unchanged, and `--onedir` still makes a folder. A build is staged and replaces the old one only once it passes.
- **3D views work on current Linux desktops.** The frozen app bundled a C++ runtime that stopped Mesa from loading: it
  crashed on 3D pages on Ubuntu 24.04 and Fedora, and left them blank on Debian 12 and Ubuntu 22.04. Those libraries now
  come from the system, and the 3D views pick EGL or GLX to match what Qt is really using, under X11 and Wayland.
- **`scripts/check_frozen_gui.py` proves a build really draws:** it opens a mesh tool and counts the colours in the 3D pane,
  because a broken OpenGL leaves everything else looking right.
- **`self-test --strict`** is what a release must pass: every bundled helper starts, a missing one fails instead of being
  skipped, and tools run their `test_variants`, which is how Surface Texture's xatlas helper finally gets exercised.
- **`scripts/audit_bundle.py`** reads a build without starting it: helpers and notices are there, no file needs a glibc above
  2.34 or a macOS above 15, everything runs on Apple Silicon, and the signature verifies.
- `scripts/setup_ml.py` starts again: 1.20.0 gave `core/paths.py` an import that fails when the script loads it alone.
- `check_frozen_raster.py` and `check_frozen_dem_code.py` now work on every OS. The spec no longer needs embreex to be
  installed. A build without a splash no longer logs a splash error at startup.
- **3D views work on Windows with no graphics driver,** such as a virtual machine or some Remote Desktop sessions. Qt falls
  back to its bundled software renderer there, but the views were calling a different OpenGL library, so every frame failed
  and error dialogs stacked up with no way out. Now they draw.
- **When OpenGL really cannot work, a 3D view shows a message in its place** (Plane Cut's editor and Surface Eject 0.3.2's
  painter too). The crash dialog no longer repeats the same error or opens over itself, and a `--snapshot` run never waits
  for a click: it logs the error and exits with a failure.
- **Plotter Vision 1.4.2:** moving the camera again right after a previous move could lose the new move, because a settings
  update already on its way put the old camera back. Slow machines were most likely to see it.

## 1.20.0 (2026-11-04)

**Nothing is left running, on any OS**
- **Cancel, a crashed worker and a closed or crashed window now stop everything a job started,** on macOS and Linux as on
  Windows. Before, a native helper or the depth model could run on by itself on macOS and Linux, and a worker could wait
  for its next job forever once the window had gone. All of it goes through `core/procs.py`, and `tests/test_procs.py`
  proves each case on all three OSes with a job stuck inside native code.
- **Closing the app no longer risks hanging it:** two threads could stop the same worker at once, which raised an error
  inside the window's close. The depth runtime now also dies with its worker on Windows.
- **Programs started from a frozen app get a clean environment** (helpers, Blender, the depth runtime, the browser and
  file manager), so they no longer load the app's own libraries on Linux. A frozen app ignores the GDAL and PROJ settings
  another install left in the environment, such as QGIS or conda.
- **Finding a helper is one rule for all four:** the environment variable, then a path you picked, then the bundled one,
  then the PATH. A picked path that no longer exists now falls through to the bundled helper, so settings from another
  machine cannot disable it. Each helper is started once with `--version` before its first job, so one from another OS or
  CPU gets a clear message instead of a failed job.
- **The portable data folder sits beside a macOS app or an AppImage,** never inside it.
- **macOS and Linux details:** the memory check before a large terrain uses what the system can really free; install
  commands and "Locate" dialogs say the right names instead of `.exe`; the install commands no longer create a folder
  literally named `~`.

## 1.19.4 (2026-11-04)

**The C++ helpers build and run on macOS and Linux**
- **Remesh helper 0.1.1.** It no longer needs `vcomp140.dll` or `libgomp`: PMP linked OpenMP when it found it, without
  using it. Its peak memory report now works on macOS and Linux.
- **Linux helpers link `libstdc++` statically,** so they run on any supported distribution and never depend on what the
  app bundles. **macOS helpers target macOS 15.**
- **`native/build.py --check`** and **`doctor.py`** now compile a small program to prove the toolchain works, and say which
  helpers actually start on this OS, so a helper from another OS shows up as one.
- **`packaging/linux/Dockerfile`** is the Linux build environment, on the glibc 2.34 floor.
- CI requires the helpers: a missing one is now a failure, not a quiet skip.

## 1.19.3 (2026-11-04)

**Foundations for macOS and Linux**
- **One lock for every OS.** `uv.lock` replaces the Windows-only freeze, and a supported target without a wheel now
  fails when locking. `requirements.lock.txt` is exported from it with hashes and platform markers, so `setup_env.py`
  still works with plain pip. It now asks for Python 3.12 to 3.14, as the pinned packages do.
- **`scripts/doctor.py`** checks what this machine needs to develop and build Atlas, and prints the command for each gap.
- **`ATLAS_TOOLKIT_HOME`** keeps settings, presets, history and caches in one chosen folder on any OS. An empty `XDG_*`
  variable now counts as unset on Linux, as the XDG spec says, instead of meaning the current folder.
- **Tests run on all three OSes.** Every test module keeps its settings and caches in a temporary folder on every OS, and
  test bugs tied to Windows behaviour are fixed.
- **`tests/test_portability.py`** catches on Windows what would only break elsewhere: text files without an encoding,
  Windows-only calls outside their modules, imports with the wrong case, and machine paths.
- **CI** runs on GitHub Actions: Linux and Windows on pull requests, macOS and the oldest Python on demand.
- The helpers' notices are now the same bytes on every OS: hashes use LF, and file lists have one fixed order.
- **Placement editor:** in a small window the round rotate handle could not be grabbed, because the plate's top square
  sits almost on it and took the click. The nearest handle now wins, for DEM Terrain and Image to Mesh alike.

## 1.19.2 (2026-11-03)

**Number fields with step triangles, everywhere**
- Every number field in the app (tool settings, workflow steps, the plane and placement editors, Surface Eject's
  brush, Setup) now has up and down triangles inside its right edge: click to step, hold to repeat. A triangle
  fades at the limit. Up / Down keys and the wheel (with the field focused) do the same; **Shift** steps ten times
  as far, **Ctrl** a tenth as far. One shared field, `ui/widgets/spin.py`; a test refuses plain Qt spin boxes.
- **Steps fit the parameter.** A spec's own step stays where it suits the range. A very wide range follows the value
  in round numbers (150000 faces step to 152000, not 150001); a small size that cannot reach zero steps by part of
  itself (an edge of 0.02 no longer jumps by 0.1). Integers stay integers, decimals never go finer than the field shows.
- **Typing no longer fights you.** A click selects the value, so typing replaces it. A comma or a point both work,
  extra decimals are rounded and out-of-range values clamped when you press Enter or leave the field (they used to
  be refused keystroke by keystroke), `2e-5` works, and an empty field goes back to its value. Numbers read the same on
  every computer: point decimals, no thousands separators.
- Fields beside a slider are as wide as their longest value, so it is never clipped.

## 1.19.1 (2026-11-03)

**Workflows: New variation**
- **New variation** (dice, under Run) runs a checked workflow again with a new random value for every seed of its
  steps and every other setting as it is: a new design from established settings. The steps keep their own seeds
  (nothing changes on the canvas, the Check stays valid), every file gets the run's date and time
  (`<name>_YYYYMMDD-HHMMSS`), so no variation overwrites another, and the log and Activity record the seeds drawn.
  Steps before the first seeded one come from the cache. Shown only when a step has a seed.

## 1.19.0 (2026-11-03)

**Strata Sculpt 1.1 — connected layers and organic roots**
- Optional cylinders, square bars and organic branching supports fuse neighbouring strata into real closed
  joints. Supports are randomly spaced across facing cut surfaces, respect holes and concavities, fit thin
  slabs, and follow the slabs through dislocation and stage sequences. Existing floating results stay unchanged.
- Supports per gap (1–20, default 3), an independent Connection seed, thickness ranges, taper, curvature and
  irregularity; fixed or random extra branches (0–100), origin zones, up to four generations, spread and extent.
  Reports give fitted support/branch counts; required joints, face limits, cancellation and export reloads are
  validated before any files are published. Connected previews compute the same geometry as Sculpt.
- Three new presets: **Pinned Strata**, **Square Supports**, and **Airy Roots**. The primary and stage files
  contain the fused sculpture. CLI, saved settings and Workflows use the same controls.
- Surface Eject 0.3.1 shares its solid connector primitives and branch planning with Strata; its existing
  geometry, defaults, helper imports and connector behavior are preserved. No new runtime dependency.
- Added connector topology, seed, stage, export/rollback and Workflow tests, plus repeatable primitive and
  reference-sculpture plates (`scripts/dev/validate_strata_connectors.py`).

## 1.18.0 (2026-11-03)

**Setup window**
- A new **Setup** window (gear button in the top bar, `Ctrl+,`, or the palette) for the app's own options, saved as
  they change (`core/prefs.py`, in `app.json`). Tabs: General, Outputs, Components, Storage.
- **When an output file exists**, for tool pages and workflows: overwrite without asking (the new default), ask
  first (the old behaviour), or keep both: the new file is named `<name>_YYYYMMDD-HHMMSS.<ext>` with one stamp per
  run, for random variations and new designs. The command line gains `--suffix` for the same.
- **Theme and artwork at start:** the last one used, dark, light or the system's (followed live); **interface
  scale** (next start); **open at start** Home or the last tool / workflow; **ask before quitting** during a run;
  **preview delay**.
- **Heavy jobs at once:** the worker-process lane can run up to four jobs side by side (default one). The workflow
  cache no longer clears another worker's fresh partial entries.
- **Where outputs go** for tools not run yet, and **when a run ends:** show the first output, flash the taskbar, play
  a sound.
- **Storage:** where the app keeps its files with the cache's size (moved from About), clear the cache or the run
  history, export / import every option, tool setting and preset as one file, reset the options.
- About's Setup tab moves here as **Components**; About keeps the toolkit, its tools, the command line, shortcuts,
  changelog and credits. New `gear` and `sliders` glyphs.

## 1.17.0 (2026-11-03)

**Disintegrate (formerly Mesh Morph) and generic preset names**
- Mesh Morph is now **Disintegrate** 1.1.0 (`mesh-disintegrate`): the name says what it does, and "Morph" stays
  free for the morph modes of Shape Fusion and Compress. Outputs are `<name>_disintegrate_…` signed
  `atlas-toolkit:mesh-disintegrate`. The old id `mesh-morph` keeps working on the command line, in workflows and
  in history, its saved settings carry over, and earlier `_morph_` outputs are still skipped as inputs.
- New contract field `Tool.aliases` (former ids of a renamed tool); the registry, CLI and settings honour it.
- Presets are named for what they do, not for the studio pieces they were first tuned on (values unchanged):
  - Twist 1.1: *v17 torsion sequence* → **Torsion sequence**, *Twist plate* → **Single twist**.
  - Contour Lines 1.1.0: *Plate* → **Classic**, *Sequence* → **Stage set**, *Melt sequence* → **Fine detail**.
  - Melt 1.1: *v17 dissolution sequence* → **Dissolution sequence**.
  - Disintegrate: *Sketch progression* → **Long progression**.
- Taglines, help texts and preset tips of Twist, Melt, Contour Lines, Sketch Hatching (1.0.2) and Disintegrate no
  longer refer to the studio's own models and projects.

## 1.16.3 (2026-11-03)

**Standalone repository**
- Atlas Toolkit leaves the studio repository: its own git repository with the full history (git-filter-repo,
  tag `v1.16.2` = studio commit `608c93e`), its own README, licence placeholder and third-party notices with a
  licence audit, `.gitattributes` / `.editorconfig`, and `AGENTS.md` beside `CLAUDE.md` for other coding agents.
- Native helpers move into `native/` with one cross-platform driver, `native/build.py`: pinned upstreams in
  `deps.lock.json` fetched into a shared `_deps/` (Eigen once), toolchain discovery (vswhere/vcvars on Windows,
  the system compiler elsewhere), a CMake superbuild with Windows/Linux/macOS presets, install into the package,
  regenerated notices and the developable GPL source archive. The Remesh/Decimate and Developable Surfaces
  sources, built since 1.10 but never committed, are now tracked. PMP's patched sources are generated at
  configure time. Rebuilt helpers give byte-identical results to 1.16.2's.
- `scripts/build.py` publishes to `dist/`, builds the helpers through the driver, and says so when it packages
  existing helpers (`--skip-native`) instead of silently reusing them.
- The GPU depth runtime can live in a per-user folder (`setup_ml.py --user`;
  `%LOCALAPPDATA%\AtlasToolkit\ml-runtime` on Windows) that any installed exe finds; About › Setup gives those
  commands. The old `code/Python/atlas_toolkit/.venv-ml` lookup is gone.
- No machine paths in tests or scripts: `atlas_toolkit.devpaths` reads optional dev folders (studio workspace,
  design system) from `dev.local.toml` or environment variables; tests that need them skip without them.
  Validation scripts move to `scripts/dev/` and write to `build/qa/`; label fonts are the bundled Geist.
- FlowRep: the obsolete installer (`flowrep3d/install.py`) is retired, the library's own tests are ported to
  `tests/flowrep_tests/` with generated meshes, and its docs describe the in-repository layout.

## 1.16.2 (2026-11-02)

**Motion Sculpture 0.3.0 — stronger painted wakes and real stratification**
- Painted geometry defaults to Sliced layers: actual section polygons, selected outward-edge sweeps, tapered
  wakes and closed plate/bar extrusion with real layer/bar gaps. The silhouette follows layer resolution;
  the previous connected-surface method remains selectable for strict unpainted-skin preservation.
- Polygon unions on a bounded precision grid avoid fragile 3D boolean seams and dense skin refinement.
  Painted masks no longer receive whole-shape leading-side suppression or global motion backtracking.
- Connected mode now limits offending vertex neighbourhoods locally instead of weakening every painted point.
  Retained-motion statistics and measured extension/section reports make the achieved result inspectable.
- Layer previews use shape-preserving reduction so thin fins and gaps survive. Mesh-bound selection,
  cancellation, budgets, staged file validation and unpainted-mode algorithms remain intact.
- Regressions cover stronger reach response, local protection, true gaps, single-face selection, section holes,
  STL/OBJ/PLY closure and workflow reuse; real-model comparison and source/frozen release checks.

## 1.16.1 (2026-11-02)

**Motion Sculpture 0.2.0 — painted motion areas**
- Region → Painted area and a Selection tab reuse Surface Eject's exact-source visible-face painter, including
  erase/orbit, Undo, Clear, Select all and compatible selection JSON load/export. No Surface Eject changes.
- Mesh-bound masks persist in settings, history and Workflows; optional selection-file input supports CLI and
  cache invalidation. Artistic presets preserve the current painted selection unless explicitly overridden.
- Exact selected/unselected triangle distance fields feather motion and gaps inside the painted area, leaving
  unpainted source skin fixed. Local triangle orientation backtracking limits unsafe boundary deformation.
- Painted mode blends layer gestures on the connected source surface, guards file precision, and validates staged files by reload
  before publication. Existing unpainted modes retain their algorithms and separate-shell output.
- Dedicated mask/geometry/export/UI/workflow tests and full Atlas regression/release checks.

## 1.16.0 (2026-11-02)

**Motion Sculpture 0.1.0**
- Experimental mesh tool inspired by layered motion sculptures: real capped laminae or source-cut bars,
  monotone directional wake stretching, finite tapered tails and planar curl. Stream, Pulse, Gust and Vortex.
- Seven presets; leading-form preservation, base hold, whole/band/sphere regions, layer axes and tilt,
  independent seeded per-piece variation, conforming wake refinement and a hard face budget.
- Identical Preview/Run geometry, signed STL/OBJ/PLY with retained frame and source units, unique icon,
  batch/CLI/Workflows, two drawing workflows and a usage/method guide. No new dependencies or Blender.
- Closed oriented solids required. Separate shells, without boolean fusion; curled bars may intersect.

## 1.15.1 (2026-11-02)

**Line Smooth 0.1.0**
- New SVG post-processing tool for jagged, zigzag and sawtooth line art, including Surface Stripes drawings.
  Whittaker–Henderson curvature smoothing and spectral compensated Taubin filtering move geometry without
  simplification or vertex decimation. Physical arc-length grids and exact box-integration anti-aliasing.
- Smoothing span, strength, continuous physical displacement cap, persistent corner support/angle, loop
  area and stroke length limits. Fixed endpoints, all-pen contact anchors, swept-region obstacle checks
  and earlier-result constraints; whole-stroke backtracking avoids clipping-induced kinks.
- Five presets, unique icon, live Before/After, batch/CLI/Workflows, signed SVG and restorable metadata.
  Optional shared-reader shape selection includes retained circles/rectangles in this tool's previews.
  Layers, styles, transforms, stroke order and closed paths retained; curves stay original by default.
  Dense vector polyline output, identical preview/final geometry and bounded sample budgets.
- Geometry/integration regressions, research and usage guide, reusable workflow and visual/timing validation
  on synthetic line art and an existing Surface Stripes SVG. No new dependencies.

## 1.15.0 (2026-11-02)

**Line Simplify 0.1.0 — controlled SVG line-art reduction**
- New SVG post-processing tool: compiled GEOS Douglas–Peucker and heap-based Visvalingam–Whyatt,
  with physical distance, corner, reversal, local arc-length and signed-loop-area limits.
- Conservative swept-region constraints protect crossings, junctions and enclosed motifs across pens;
  static original-segment STRtree plus dynamic accepted-shortcut R-tree, with closed-loop rollback.
- Original curves by default; optional bounded adaptive flattening reserves part of the displacement budget.
  Round-trip coordinates, same element types, transforms, layers, styles, stroke order and endpoints.
- Four presets, unique icon, equal Preview/Run geometry, before/after statistics, metadata/signature,
  worker cancellation, CLI/Workflow integration, research guide, reusable workflow and benchmark script.
- Overlap Cleaner 1.2.1: backwards-compatible optional curve-flattener hooks in the shared parser;
  cleaner defaults unchanged.

## 1.14.4 (2026-11-01)

**Surface Eject 0.3.0 — organic branching**
- Raise extra branches to 100. Fixed counts or inclusive seeded min–max draws per connected fragment;
  separate Branch seed rerolls counts/origins/parent choices without changing extraction or connection share.
- Roots at the previous split position, near the cavity, in the middle, near the fragment, randomly along
  the visible parent span, or balanced across all three zones. Up to four generations of finer branches
  grow from earlier branches; thickness ratio, tip spread and the existing extent envelope bound every level.
- Dense interior tip sampling, adaptive fine branches, per-branch cancellation and face-budget checks.
  Validate candidate trees at their joints and trim newest optional leaves if precision prevents a safe export;
  retain the main cavity-to-fragment bridge. Report actual/requested counts, origin metadata and achieved levels.
- Four new tree presets, drawing workflow and visual acceptance cases. Preserve full connector/fragment
  geometry in previews, simplifying only the body when needed. UI/CLI/Workflow controls and cache keys,
  100-branch closed STL/OBJ/PLY regression checks, guide, About and README updated. Existing split presets
  and default settings retain their geometry; no Blender or new dependency.

## 1.14.3 (2026-11-01)

**Surface Eject 0.2.1 — connection percentage**
- Connected fragments percentage, 0–100% with 100% preserving previous behavior. Applies to successfully
  extracted pieces; exact nearest whole count, with half rounded up. Unselected fragments stay floating.
- Seeded random subset with a separate Connection seed, plus Largest first / Smallest first by extracted
  volume. Stable rankings preserve earlier selections when the percentage grows; sampling, ejection and
  per-fragment connector shapes remain unchanged.
- Selected assembly joints are validated independently from deliberately floating pieces. Reports and
  statistics show actual count/share and fragment IDs. At zero selected pieces, export omits empty connectors.
- Shared UI/CLI/Workflow parameters and cache keys, Half-Rooted preset and mixed drawing workflow; About,
  README and usage guide updated. Count/rounding/subset/topology/export/cache regressions and visual checks.

## 1.14.2 (2026-11-01)

**Surface Eject 0.2.0 — cavity connectors**
- Optional solid connectors, off by default, join each ejected fragment to its matching final cavity.
  Cylinders, square bars, or organic stems with taper, curvature and seeded irregularity; independent
  thickness ranges. Controls bound fork count, split position, tip spread and all lateral centreline offsets.
- Containment-tested fragment interiors handle centroids outside concave pieces. Final cut interfaces,
  embedded joints, local contact and positive-volume attachment checks; combined output is boolean-fused.
  Bounded joint-sliver stabilization checks closed double/float32 copies, component count and volume.
  Thin fragments limit thickness and available forks, with achieved values in the report. No loose ends.
- Three-file separate export retains the cavity body, fragments and named connectors, with common placement,
  signed staged STL/OBJ/PLY and saved-copy validation. Generic mesh publication supports distinct extra labels.
- Six new plotter presets and connected drawing workflows. Shared UI/CLI/Workflow schema; default extraction
  geometry and previous presets remain unchanged. About, README, usage guide, geometry/export/cache tests
  and repeatable real-model connector plates updated. No new libraries or Blender requirement.

## 1.14.1 (2026-11-01)

**Surface Eject 0.1.0**
- New independent mesh tool extracts actual model volumes with surface-aligned cube, box, sphere,
  ellipsoid or cylinder samplers. Matching cavities and original surface detail; area-weighted outward
  normals, preserved fragment orientation and independent seeded size, penetration and ejection ranges.
- Full detachment certifies clearance against the original body and earlier fragments. Whole surface,
  exactly clipped height bands, or a mesh-bound painted face mask. Modal orbit/paint/erase editor,
  undo, clear/select-all and portable selection JSON; hidden faces are protected by exact ray picking.
- Eight graphic presets, combined or separate cavity-body/fragments exports, signed staged STL/OBJ/PLY,
  source units and frames, saved-copy validation, volume conservation, face budgets and cancellation.
  Strict closed input by default; explicit optional resampling repair. No Blender or new dependencies.
- Shared UI/CLI/Workflow contract, selection through Aim in tool / Back to workflow, drawing workflows,
  controls/method guide and repeatable visual acceptance. Preview uses final extraction geometry.

## 1.14.0 (2026-11-01)

**Bend 0.1.0**
- New mesh tool carries sections along an arc-length spine: circular/soft arcs, S-bends and feathered waves.
  Signed angle and direction, active axis range, fixed start/middle/end section, neutral-axis offsets,
  spatial plane sweep and independent section roll; ten artistic presets and intact-to-bent stage sets.
- Interactive two-projection Spine editor writes shared schema settings. Conforming linear refinement
  preserves source detail and open/closed topology; Preview and Run use the same final geometry.
- Conservative local fold protection reports achieved angle; face/memory limits, cancellation, reloaded-copy
  validation and staged publication. Signed STL/OBJ/PLY preserve source units, placement and frame axes.
  No Blender or new dependencies. UI, CLI and Workflows share the standard Atlas integration contract.
- Drawing workflows, controls/method guide, repeatable real-model visual acceptance and geometry, export,
  workflow/cache, contour-rendering and editor regressions in both themes.

## 1.13.1 (2026-11-01)

**Surface Texture 0.1.0**
- New mesh tool applies raised, engraved or balanced relief using twelve bundled CC0 heightmaps or a local
  grayscale PNG/TIFF, including 16-bit data. Scales, rock, sand, soil, veins, leaves, bricks, bark, leather,
  cracked earth, cobbles and wood grain; provenance, preparation settings and checksums are bundled.
- Pinned MIT xatlas helper for surface-following charts; cylindrical periodic wrapping and triplanar blending.
  Welded, conforming local refinement with sampled displacement error, chart-seam feathering, border protection,
  whole-model/band/sphere controls and collision limiting including swept normal clearances.
- Fourteen graphic relief presets, A3 / 0.3 mm drawing workflows, cached charts/height preparation, face/memory
  guards, cancellation, staged validated STL/OBJ/PLY exports, final-geometry previews and material swatches.
  Same controls in UI, CLI and Workflows; native helper and textures bundled, no Blender or network required.
- Usage/research guides, repeatable visual acceptance and matched-resolution Blender benchmark scripts,
  geometry/export/cache tests and UI/Workflow regressions. Existing drawing-tool defaults are unchanged.

## 1.13.0 (2026-10-31)

**Pipe Fill 0.1.0**
- Replace a closed model with volumetric organic curves or orthogonal pipes with circular elbows.
  Independent strands and closed loops; solid tubes or hollow pipes with annular mouths; no retained body.
- Seeded routing, thickness variation, packing rotation, diameter, spacing and finite-radius clearance.
  Cached libigl boundary queries, conservative segment containment, exact segment separation and transported
  tube frames. Explicit optional resampling repair; grid/site/face budgets and measured routing coverage.
- Eight artistic presets, including airy/dense plotter sculptures, looping cords and architectural pipes.
  UI, CLI and Workflows share the standard contract. Signed staged STL/OBJ/PLY exports preserve source units;
  saved-copy validation precedes publication. Previews use final geometry, with display-only proxies as needed.
- Research/usage guides, drawing workflows, repeatable visual acceptance script and geometry/export/cache tests.
  Existing bundled dependencies suffice. Independent packing inspired by Repulsive Curves, not its original solver.

## 1.12.0 (2026-10-31)

**Voxelize Fill 0.1.0**
- New independent mesh tool classifies full volumetric occupancy with winding numbers. Cell-centre sampling
  preserves oriented cavities; open scans are explicitly inferred, with a strict closed-input option.
- Separate cubes, adaptive octree blocks and directional bars; joined occupied boundaries omit internal faces.
  Combine cutaways with exploded filled layers, nested depth bands or seeded erosion. Nine artistic presets.
- Native quad OBJ/PLY, triangulated STL, signed staged exports, original units, final-geometry previews and
  grid/face budget checks. Shared schema supplies UI, CLI and Workflows; no new dependencies or Blender required.
- Add research and usage guides, example drawing workflows and volume/export/drawing regression coverage.

## 1.11.1 (2026-10-31)

**Heightfield robustness — Raster DEM to Mesh 0.3.1 / Image to Mesh 0.1.1**
- Placement, drafts and final DEM builds share the authoritative source outline, including native and
  reprojected inputs. Fit/lock/resize wait for authoritative preparation; explicit Preview and Build reject
  known conflicts before starting workers. Locked errors show physical terrain, plate and padding dimensions.
- Replace closed-volume simplification/top-face extraction with local link-safe precision repair for open
  heightfields. Safe surfaces retain their vertices; short-edge repairs preserve local winding, boundaries
  and manifold vertex fans. Printable cleanup returns the mesh actually validated, with saved-copy checks.
  Boolean-built planar terraces retain a validated closed-solid fallback, without extracting an open skin.
- Add explicit Automatic safe clearance alongside existing manual values. Placement shows source contacts,
  physical source-cell limits and a valid suggestion. Remove the invalid fixed 0.02 mm recommendation.
- Mask-aware grid allocation and early clipped-face budget checks replace the full-rectangle rejection.
  Printable preflight includes walls/deck/bottom; error guidance names controls active in the selected method.
- Built-in artistic presets retain input/preparation/mask settings unless a preset explicitly overrides them;
  user presets remain complete snapshots. Hide inactive adaptive/grid/target-height controls in both tools.
- Heightfield logs include job mode/ID, versions, parameters, resolved units, counts, phase and elapsed time;
  failed run history retains actual duration and submitted values. Expected validation errors use concise
  guidance while unexpected geometry defects retain traces.
- Regression and frozen checks cover both tools, alpha holes/islands, contact policy, native/preview fitting,
  precision repair, sparse-mask budgets, preset preservation and UI preflight. Repeatable real-DEM export
  acceptance script added. No C++ source changes or new dependencies.

## 1.11.0 (2026-10-31)

**Image to Mesh 0.1.0 and Raster DEM to Mesh 0.3.0**
- Split geographic DEM processing from non-geographic image reliefs. DEM requires a source/override CRS;
  explicit legacy heightmap settings report migration to Image to Mesh. Geographic presets remain terrain-focused.
- New image tool reads PNG/JPEG/TIFF/BMP/WebP, including numeric 16-bit and floating-point heights. Weighted,
  average and lightness grayscale or RGB channel selection; EXIF orientation, quarter turns and mirroring.
- Brightness, contrast, gamma, invert, levels, optional Auto levels and mask-aware noise smoothing. Black/white
  height calibration survives mesh smoothing and sampling; grayscale preparation is neutral by default.
- Alpha silhouettes and holes, optional background compositing/exclusion, shared plate fitting and scale locking.
  Neutral Image top rotation replaces north controls. Original, Prepared heightmap, Placement and Relief mesh views.
- Shared heightfield geometry, adaptive triangulation, placement editor and atomic validated STL/OBJ/PLY exports.
  Fix highest terrace treads at exact step boundaries. Seven image presets include three open A3 drawing surfaces;
  new image contours/faceted-network workflows, with the same controls in UI, CLI and Workflows.
- Updated About, README, guides and release checks; image preparation, calibrated geometry, UI, CLI/workflow cache
  and frozen-build regression coverage. Existing dependencies suffice; no Blender requirement.

## 1.10.6 (2026-10-30)

**Raster DEM to Mesh 0.2.0 — responsive placement and faithful detail**
- Bounded 1,024-pixel display, tiled statistics, dependency-aware raster/outline caches and convex-hull
  fitting replace repeated coastline buffering. Cancellable preparation workers and cached drawing paths
  keep placement responsive. Named build phases include elapsed time.
- Independent Fast / Balanced / Detailed drafts target 25k / 100k / 250k terrain triangles. Drafts and
  display proxies are labelled. Native boundaries retain holes and tiny islands at coarse export pitch.
- Placement adds symmetric plate handles, numeric dimensions, aspect locking, Custom plate, terrain-scale
  locking, explicit Fit terrain, Reset plate and an expandable editor with accept/cancel. Locked rotation
  conflicts are shown without silent scaling. All settings work through CLI and Workflow Aim in tool.
- Faithful and Smooth add Adaptive TIN sampling with conforming maximum-edge refinement, mask clipping
  and independently measured maximum/RMS source-height error. New grid default 0.25 mm; saved pitches stay
  unchanged. Detailed faithful, Fine faithful and Large-region draft presets.
- Direct solid stitching, sparse vertex-fan validation and topology-preserving file-precision cleanup.
  Memory preflight replaces the 25M source-cell ceiling. Export budgets default to 2M triangles with an
  advanced maximum of 8M; quality is never silently relaxed to fit.
- Bundle pydelatin 0.4.0 and native dependency notices; update guides, workflow examples and repeatable
  high-resolution acceptance/render checks. No C++ source changes.

## 1.10.5 (2026-10-30)

**Raster DEM to Mesh 0.1.1 — terrain placement**
- Automatic draft completion keeps the Placement tab active. Dragging the north handle edits exported terrain
  rotation relative to the page-aligned plate; drafts wait for the drag to finish.
- Shaded elevations rotate with the footprint, an inline numeric rotation control shares the Terrain turn setting,
  and a fixed page scale keeps the handle stable as the snug plate refits. The guide explains fixed versus snug plates.
- Superseded previews are cancelled immediately and stale worker results cannot replace newer geometry or clear
  an active preview. Export reports include the terrain angle. Regression checks cover handle-to-worker-to-export
  placement, all four surface methods, signed STL/OBJ/PLY orientation and preview replacement races.

## 1.10.4 (2026-10-30)

**Raster DEM to Mesh 0.1.0 — Image → Mesh**
- Numeric GeoTIFF and grayscale heightmap input, band/CRS/unit controls, masks, background exclusion and missing-data handling.
- Faithful, smooth, boundary-preserving faceted and contour-terraced relief; seven presets and millimetre sampling controls.
- Complete-model paper/custom fit, padding, independent plate thickness/basal lift/z-factor, percentage thickness and rounded corners.
- Top-view rotation handle, grid-north reset, best-fit alignment and cancellable draft mesh previews; shared UI/CLI/Workflow contract.
- Double-precision solid fusion, manifold edge/vertex validation and staged export reloading before publication. Optional open terrain skins
  for drawing; explicit point-contact clearance for masked raster outlines. Signed STL/OBJ/PLY with embedded Z-up frames.
- Contour Lines 1.0.1 and Plotter Vision 1.4.1 add custom paper dimensions; two terrain-to-SVG workflow examples.
- Generic tool input-dependency discovery invalidates workflow caches when raster sidecars change. Rasterio/GDAL/PROJ resources and
  third-party notices are bundled; method guide, synthetic tests and repeatable Viana acceptance examples added.

## 1.10.3 (2026-10-30)

**Remesh/Decimate 0.1.0**
- New mesh preparation and artistic topology tool: constrained quadric decimation, uniform/adaptive triangles,
  aligned quads (Instant Meshes or optional Blender QuadriFlow), directional triangles, dual cells, planar
  dissolve and voxel reconstruction. Ten complete presets; regional detail protection/density and source-unit preservation.
- Bundled double-precision PMP helper, pinned source, boundary/feature constraints, zero-area collapse guard,
  topology checks and deterministic sampled surface error. Cancellable processing and staged atomic signed exports.
- Native OBJ/PLY polygons and explicit STL triangulation; native-edge wireframes, CLI, presets, history and Workflows.
  Generic conditional runtime requirements keep Blender optional until its methods are selected.
- Plotter Vision 1.4 adds Features / Mesh edges and the Remeshed network preset; polygon diagonals stay out of
  line art while triangles retain occlusion and silhouettes. FlowRep Sketch 0.1.2 reads native PLY/OFF polygons;
  Hatch Maker 6.0.2 and Sketch Hatching 1.0.1 suppress artificial polygon creases.
- Method guide, example drawing workflows, validation script, About research/setup credits and third-party notices.

## 1.10.2 (2026-10-30)

**Mirror 0.1.0**
- New mesh tool: reflect the whole model across a manually placed plane, retaining the original or exporting
  only the reflection. The initial plane is on the +X side, creating an adjacent copy; Other side mirrors its
  placement around the model centre. Correct reflected winding, unchanged source units and surface detail.
- Live original/reflection preview with shared screen-line drawing, XYZ/normal dragging, rotation rings,
  snapping, orthographic views, numeric position/angles and a maximizable editor with accept/cancel/preview.
- Combined unjoined shells or separate signed STL/OBJ/PLY files; staged publication, safe extra filenames,
  CLI, presets, history and workflow support. No cutting, automatic welding or solid union.
- Plane Cut 0.1.1 retains its behavior and viewer entry point while sharing plane math, controls, shaders and
  export transactions. Both tools have geometry, interaction, workflow, export and cancellation regression tests.

## 1.10.1 (2026-10-30)

**Plane Cut 0.1.0**
- Draw a screen line to define an infinite cutting plane, then refine it with XYZ translation arrows, rotation
  rings, a normal-slide handle, numeric position/angles/offset, axis alignment and orthographic camera views.
- Dedicated Plane tab and a resizable, maximizable editor with Use settings, Preview cut and Cancel. Explicit
  kept-side selection, discarded-side ghost, flip, gesture undo, fine movement and snapping.
- Cut/discard one side or Slice/keep both; open, minimal, remeshed and fixed-size fills. Signed STL/OBJ/PLY in
  original units; combined or separate slice outputs, optional separation, staged saving and safe sibling names.
- Uses the existing tool/viewer contract for UI, CLI, presets, history and Workflows. Geometry/topology, export,
  cancellation, workflow cache, projection and editor-interaction regression tests.

## 1.10.0 (2026-10-29)

**Developable Surfaces 0.1.0**
- New mesh tool adapting Stein, Grinspun and Crane (2018): field-aligned triangle preparation, coarse-to-fine developability flow, fixed open boundaries and component-wise source-unit preservation.
- Five aesthetic presets, cancellable standalone C++ helper, diagnostics, validated cache, signed STL/OBJ/PLY and atomic exports. Invalid field remeshing uses a reported, topology-checked coarsening fallback.
- Available through the common UI, CLI and Workflow contracts; unique icon, previews, About research credits and Setup information. GPL/LGPL notices and corresponding helper source are bundled.
- Plotter Vision 1.3: Developable rulings and Developable creases presets retain generated topology. Example ruling and contour workflows, method/build guide and repeatable validation script.


## 1.9.2 (2026-10-29)

**Presets drop-down, steadier**
- It always opens on "Custom settings": no preset is selected by matching values, and none is remembered from an
  earlier session (the values still are). A preset picked now stays shown while the values match it and goes back
  to "Custom settings" as soon as a setting changes. A tool that starts from a suggested preset (Overlap Cleaner's
  Standard) says so in the line under it.
- Tools without presets show the same "Custom settings" box.
- Two icons beside the heading replace the ☰ menu: save the current settings as a preset, and reset to the
  defaults. Deleting one of your presets, and a workflow step's "Use the tool page's current settings", are lines
  at the end of the list.

**Cubic Replicator 3.1**
- Presets: Neat grid (3 × 3), Turning crowd (4 × 4, turned about the up axis, some mirrored, spaced so none touch)
  and Tumbling cube (3 × 3 × 3, turned freely on every axis).

## 1.9.1 (2026-10-29)

**Presets as a drop-down**
- The right-hand panel's presets (tool pages and workflow steps) are a drop-down instead of rows of buttons: one
  line high however many presets a tool has (Dual Fusion's 19 took eight rows), names shown in full in the open
  list, each with its description as a tooltip, and the chosen preset's description under it as before. It reads
  "Custom settings" when the values match no preset.
- Your own presets are in the same drop-down under "My presets" (the ☰ menu keeps Save, Delete and Reset), and a
  preset saved in a workflow step appears on the tool's page at once.
- The section is called "Presets".

## 1.9.0 (2026-10-29)

**Dilate 0.1.0** (new, Mesh → mesh)
- Inflate a model with pressure, elastic stretching and bending resistance, or swell a feathered height band
  or spherical region. All directions or around an axis, adjustable softness, roundness, retained relief and
  seeded broad lobes. Free, Keep base and Keep open boundary anchors. One final signed STL/OBJ/PLY per run.
- Closed parts have independent volume targets. Open parts preserve their openings and use area-equivalent
  outward swelling with a warning. Component-aware detail transfer, triangle contact checks and backtracking
  limit new crossings and report when the requested inflation could not be reached.
- Six plotter-oriented presets: Sculptural Swell, Rotund Bronze (Botero-inspired), Flowing Goddess
  (Miriam Lenk-inspired), Balloon, Inflated Clownfish and Local Bulge. Pair with Contour Lines or Plotter Vision.
- Shared tool contract integration across the UI, CLI, presets, history and Workflows; About lists Dilate and
  its method. Uses the bundled Python libraries; no Blender dependency.

## 1.8.3 (2026-10-29)

**Surface Stripes 0.2.0**
- Export stripes only (off by default): replace the output with closed, solid ribbons and leave out the body.
  Raised height becomes ribbon thickness. STL/OBJ/PLY, previews, CLI and workflows share the same option.
- Plotter broad and Plotter dense presets enable ribbon-only output, with broad smooth coverage or more, finer
  form-following stripes, higher field/surface resolution and preserved model orientation.
- Report measured skin coverage and ribbon volume. Reuse the existing cached field and packaged native helper;
  the helper and its protocol are unchanged.
- Ribbon-only previews use the export field resolution and cache to preserve closed topology and a stable pattern.

## 1.8.2 (2026-10-29)

**Tools that need a missing program**
- A tool whose required program cannot be found (Blender for Melt, the stripes helper for Surface Stripes) is faded
  in every list, with an amber warning mark right of its name and the reason in the tooltip: the side bar (full and
  icons only), Home (an amber "needs Blender" badge in place of input → output, cards and list), About › Tools,
  the Workflows step list and quick add, and the search palette.
- Its page shows the amber notice below the tool's name (Locate, Get, Setup guide → About › Setup); Run and Preview
  wait, as before. A missing optional program only adds a quiet note (Ribbon Wrap without Blender: Settle in
  Blender is unavailable; the tool still runs).
- Workflows: such a step turns amber with a "needs Blender" chip as soon as it is added, before Check, and its
  inspector shows a compact notice; Check still stops the run.
- One shared state (AppContext.lacking), refreshed when a program is located anywhere and whenever the window
  comes back into focus (after installing Blender, say), so every list and page updates together.

## 1.8.1 (2026-10-29)

**Home**
- Cards or List: the list shows each tool (and workflow) on one 44 px line with its icon, input → output, a line of
  summary and its version, about a quarter of a card's height.
- Every section folds under its header (Workflows, SVG · post-process, Mesh → SVG, Mesh · model prep,
  Image → SVG), with Fold all / Unfold all. The view and the folded sections are remembered.
- Saved workflows show by the name stored in them (the file name in the tooltip).
- The subtitle no longer mentions the gallery.

**About window**
- The cache folder's size and file count, added up in the background when the window opens.
- Where each optional component was found, relative to the app's folder or a standard folder, never a drive or
  user name: `<app>\.venv-ml\…`, `%ProgramFiles%\Blender…`, or "bundled with the app" (Setup tab and the Version
  card).

## 1.8.0 (2026-10-29)

**Atlas Toolkit 1.8**, the release that closes the 1.7 series. Since 1.7.0:
- New tools: Surface Stripes and Compress (below), FlowRep Sketch, Form Replicator, Rods, Holes, Dual Fusion,
  Ribbon Wrap and the other mesh tools of 1.7.x.
- Interface: foldable tool list with an icons-only rail; the About window with Tools, Setup (optional components),
  Command line, Shortcuts, Changelog and Credits, showing nothing of the computer it runs on.
- Command line in a terminal through the console companion `atlas-toolkit`.
- Review of 1.7.22-1.7.23: both tools pass their suites and a run on a sample (signed, watertight). The helper's
  `CMakeLists.txt` is now kept in git (the repository ignored *.txt); help texts name `cpp/atlas_stripes/build.py`
  without this repository's layout. About › Credits adds Projective Dynamics (Compress) and libigl.

## 1.7.23 (2026-10-29)

**Compress 0.1.0** (new, Mesh → mesh)
- Compress any model in a single step. Free compression: two plates (any axis, tilted shear press, or onto the
  floor), a tube tightening around an axis, or pressure from every side. Into a shape: a cube, sphere, cylinder,
  cone, pyramid, prism (3-12 sides), octahedron, icosahedron or dodecahedron with an aspect ratio, as a mould that
  closes in (fill, final volume, centred or standing on the floor) or a morph that keeps the relief.
- Quasi-static projective dynamics on a near-uniform, watertight copy (libigl shortest-edge decimation): elastic or
  plastic skin, bending stiffness, internal pressure for compressibility, friction, approximate self-collision and
  seeded imperfections. The full-detail model follows by blended one-ring rotations, so its detail is kept.
- 13 presets tuned for Contour Lines and Plotter Vision; own icon (`press`).

## 1.7.22 (2026-10-29)

**Surface Stripes 0.1.0** (new, Mesh → mesh)
- Generate curvature-aligned or smoothest surface stripes with a pinned, headless Geometry Central/Eigen helper.
- Fuse flat-topped raised bands to the detailed source body; spacing, width, relief, rotation, orthogonal families
  and seeded repeatability. Signed STL/OBJ/PLY outputs feed Plotter Vision or Hatch Maker.
- Separate curve cache, source-unit preservation, component-wise processing, explicit optional open-mesh repair,
  process previews and native-child cancellation. Bundle the helper in the frozen app.

## 1.7.21 (2026-10-28)

**FlowRep Sketch 0.1.1**
- Integrate descriptive 3D curve extraction and visible SVG sketches, cached camera redraws,
  Clean/Detailed/Sparse presets, Aim view, process previews and cancellation.
- Bundle deterministic quad preparation and native remeshing in frozen builds.
- Portable source installer, implementation notes and repeatable install/build instructions: docs/flowrep/.
- Review on integration: the 3D network cache now lives in the toolkit's cache folder (portable mode and Clear
  cache include it; FLOWREP_CACHE still overrides), the report cites the method instead of the installer, the icon
  sits in the icon table with the others. About › Credits names the FlowRep paper, Instant Meshes and NetworkX;
  ChatGPT's card mentions the tool. The installer's backups (.flowrep-install/) stay out of git.

## 1.7.20 (2026-10-28)

**Form Replicator 1.0.1**
- Own icon (`rosette`, a four-petal flower); it shared Cubic Replicator's.

## 1.7.19 (2026-10-28)

**Form Replicator 1.0** (new, Mesh → mesh)
- Sculptural replication of figurative and abstract models: planar and spatial crosses and stars (five Platonic
  symmetries), clock rings and arcs, lobed rosettes, golden-angle sea urchins and sunflower disks, helices,
  toroidal wreaths, an arc-length-sampled trefoil knot and a half-twisted Möbius wreath. Twelve starting presets.
- Shared source Up / Front / Extra turn; composition plane and phase; outward, inward, tangent, surface-normal
  or upright copies; aim by model up or front; centre or base anchors, stretch, taper, roll and progressive roll.
  Seeded variation and thinning keep surviving placements stable. Curve frames avoid abrupt orientation flips.
- Touching copies are always exact boolean unions, removing internal faces; deliberate gaps remain. Shared open
  source repair is reported explicitly. Pinched sources are repaired, reductions that pinch retry at higher detail,
  and export precision is checked before publication; cavity shells are not counted as extra solids.
  A reported 0.1% Contact weld retry resolves exact point/edge contacts without remeshing; 0 requires exact sizes.
  Source detail and copy/face budgets bound work; Preview reduces source
  detail while keeping every placement. Signed STL / OBJ / PLY, original units, atomic export on cancel/failure.
- Discovered through the existing tool contract alone: generated inspector and CLI, presets and saved settings,
  workflow library, typed mesh connections and versioned cache. Feed its mesh to the existing drawing tools.
- Tests cover every layout, symmetry, orientation frames, exact overlap volumes, source safety, all exports,
  preview/dry run, repair, limits, failed/cancelled publication, CLI and a cached workflow through Plotter Vision
  and Overlap Cleaner. No tool-specific changes to the framework or UI.

## 1.7.18 (2026-10-28)

**About window: nothing of this computer**
- The window is the same on every computer: no resolved paths, user name, drives or operating system. Folders are
  named generically (%APPDATA%\AtlasToolkit …, or the portable folder) and still open with Open; Blender and the
  depth environment show only found / not installed; the install commands use a placeholder for the app's folder;
  the Command line tab says `atlas-toolkit`, the console companion, with no path. Copy diagnostics, asked for to
  report a problem, is the one place with real paths.
- A test reads every text and tooltip of every tab, and the changelog, and fails on this computer's home folder,
  user name, app folder, Python path or any drive path.

## 1.7.17 (2026-10-28)

**Command line in a terminal**
- Fixed: `"Atlas Toolkit.exe" --version` (or any command) typed in cmd or PowerShell printed nothing. The one-file
  exe runs as a child of its own unpacker, which has no console, so the app attached to none. It now finds the
  console of the nearest process above it that has one, and closes the splash screen at once.
- New: `atlas-toolkit.exe`, a small console companion (9 MB) built next to the app: `atlas-toolkit list` (in
  PowerShell `.\atlas-toolkit list`). The terminal waits, the output streams as it comes (progress included), the
  exit code comes back and redirection works. No splash screen. The build checks it (--version, list, exit codes).
- `describe` with an unknown tool id says so (exit code 2) instead of a traceback.
- About › Command line and the README use `atlas-toolkit`. In PowerShell a quoted path needs `&` before it
  (`& ".\Atlas Toolkit.exe" --version`); without it PowerShell only prints the string.

## 1.7.16 (2026-10-28)

**About window: Command line**
- A new tab for running tools from a terminal: how to start it here (the exe, or `python -m atlas_toolkit`), the
  commands (list, describe, run, self-test), the options of run, examples with real tool ids taken from the
  installed tools (Copy examples; a test parses every one), and what to know: runs start from the tool's defaults
  or a preset, progress on stderr and outputs on stdout, exit codes 0 / 1 / 2, runs recorded in Activity, and no
  command for Workflows yet.

## 1.7.15 (2026-10-28)

**About window: Setup**
- A new Setup tab for the optional components: Blender and the depth environment (PyTorch in `.venv-ml`). For
  each: found or not, its path, Locate and download buttons, which tools need it or can use it, why, how to install
  it (numbered steps and commands to copy, filled in for this computer) and what to know: model weights (about
  1.3 GB each) download on first use into the Hugging Face cache, and Depth Anything V2 is non-commercial.
- Tools declare the programs they can use but run without (`optional`, in the tool contract): Ribbon Wrap 1.0.1
  and Surface Peel 1.0.1 (Blender), Photo Hatching 1.0.1 (the depth environment). The Tools tab shows them.
- The window describes the toolkit as a standalone app: no gallery or studio-only references; the System card and
  Copy diagnostics list every runtime. Credits list the optional parts and their licences.

## 1.7.14 (2026-10-28)

**Rods 1.0** (new, Mesh → mesh)
- The mirror of Holes: rods are added to a closed model in one exact union (manifold3d), so the line where a rod
  meets the skin stays crisp on paper. Rods run Through the model (sticking out at both ends, each end's Reach drawn
  on its own) or grow Outward from it (rooted a little inside, Root depth).
- Kinds: rods of any profile (circle, an n-sided polygon, pillow or blob; End size tapers them); hollow pipes (Wall,
  open mouths; the bore Open through the model, so you see through the head, or Plugged at the skin); cables that
  wander (Irregularity), wave and swell, and droop under gravity (a fixed rate per height, so long cables hang; one
  pointing up tips over first); spikes narrowing to a point with a thorn's curve. Ends flat, round, pointed or flared
  like a bell; collars of the rod's own profile where it crosses the skin.
- Holes' placement, reused: lattice (one to three axes, square or hex, woven; outward rods from one or both faces),
  radial (spokes round an axis with a spiral per row, or a burst from a point), random through points inside the
  model, or spread over its surface (aimed out of the surface, along axes, away from the centre or anywhere). Width and
  Reach in % of the height, fixed or drawn from a range; a minimum gap measured only between the parts outside the
  model; Acts on keeps rods to a band or sphere, thinner and shorter across the feather.
- Cable steering is one clamped turn per step (wander, wave and droop together), so a bend is never tighter than the
  cable at its widest. Pipe bores keep no ring in the plane of an end cap, and a plugged bore starts above the
  buried cap, so the cut leaves no pinched edges.
- Output `<name>_rods.stl`, and the rods alone as `<name>_rods_tubes.stl` (same frame, for a second pen or style).
  Presets checked through Sketch Hatching on the v17 head: Pin Cushion, Skewered, Sea Urchin, Crown of Thorns,
  Scaffold, Organ Pipes, Exhausts, Hanging Cables, Tendrils, Hex Pencils, Starburst. About 1-4 s a run.

**Holes 1.0.2**
- Wormholes are swept in pieces that overlap by two rings, each piece's seam ring shrunk 2% inside its neighbour
  (`sweep_chunks`, shared with Rods): a shared ring left coincident faces, which the cut turned into pinched edges.

## 1.7.13 (2026-10-28)

**About window** (the ⓘ button)
- A real window instead of a message box: resizable, with minimise and maximise buttons, every tab scrolls, and
  it stays open beside the app.
- Tabs: About (what the toolkit is, where its files live with Open buttons, system and Blender), Tools (every
  tool with its icon, version, input → output and summary, grouped, with a filter), Shortcuts, Changelog (one
  release at a time; CHANGELOG.md now ships inside the exe) and Credits (sci.co.plot, Claude Code, ChatGPT, and
  the open-source parts with their licences). The logo heads the window and the Changelog and Credits tabs.
- Copy diagnostics: version, Python and Qt, system, folders, Blender and the tool versions, for a bug report.
- The settings path is the running user's own (%APPDATA%\AtlasToolkit, or the portable folder), never a fixed one.
- In the search palette: About, Changelog, All tools and Credits open the window on that tab.

## 1.7.12 (2026-10-28)

**Tool list**
- Groups fold and unfold: click a header (Mesh → SVG, Mesh · model prep …); a fold-all button above the list. A
  folded group that holds the open tool turns cyan. Headers are bolder: Geist semibold, a step larger, with a count.
- Icons only (`]` or the arrow above the list): a 58 px rail of tool icons, the groups split by hairlines, the
  names in tooltips.
- Hide it completely with the new button at the top left of the window, or `[`, on every tab.
- The Workflows step list does the same (foldable headers, icons-only rail, hide), and both remember their state.

## 1.7.11 (2026-10-28)

**Plotter Vision 1.2**
- Sketch preset: the look of the Aim tab of Contour Lines, Sketch Hatching and Stipple as a drawing of its own. The
  model decimated to 20K faces, only creases sharper than 35° and outlines, one pen: a loose, faceted sketch with
  moderate detail. A test keeps it equal to the Aim view's settings.

## 1.7.10 (2026-10-27)

**Dual Fusion 1.1**
- Disintegration: a front (left, right, up, down, front, back, centre, outside) crosses the first model, which
  crumbles behind it into explicit fragments, seeded cubes or convex shards, that drift (rise, on with the front, or
  scatter), shrink and tumble with their age; behind the front the second model stands (or nothing). Fragment
  cells, size, thinning and a fragment budget.
- Motion echo: moments of the passage from the first model's place to the second's (straight, arc or spiral, with a
  twist), each the morph between them at that point, the oldest thinner, smooth-unioned into one sculpture.
- Cellular patchwork: seeded Voronoi cells filled from either model, the second's share spreading with Fusion (at
  random or swept); exact walls only between cells of different models; grout and explode.
- Chrysalis shell: the second model as a shell round the first, unioned with the first inflated by a clearance so it
  always encloses it; Fusion cracks it into Voronoi plates or opens gyroid or round windows, swept from the crown.
- Stages can carry loose meshes (the fragments) and skip void filling (the cocoon's air).
- Presets: Dust to Form, Shattered Ascension, Continuity in Space, Spiral Echo, Mosaic Hybrid, Exploded Mosaic,
  Chrysalis, Cracked Cocoon. Two heads at 256: 10-46 s.

## 1.7.9 (2026-10-27)

**Ribbon Wrap 1.0** (new, Mesh → mesh)
- Wraps a model in a ribbon of silk, satin, velvet, cotton or gauze, partly or wholly, its two free ends falling
  outside the form. Output: model and ribbon in one mesh (or the ribbon alone), the fabric's grain in the geometry, so
  Sketch Hatching, Plotter Vision or Contour Lines draw it.
- Spiral (a bandage): a helix about an axis (Up, Front, Side, tipped by Tilt and Lean) between two heights, the pitch
  measured along the skin's profile so turns spread out where the form rounds over; Overlap from fully covering (30%)
  to skin showing between turns (negative); more passes come back on a steeper pitch, crossing in X's; Hand-wound
  wobble. Bands: loops where planes meet the outer skin (meridians through the axis, rings across it, seeded planes),
  each running past its start, tails leaving from the knot. Drape: a seeded walk over the skin, drawn round the axis.
- The path rides on the outer skin (rays from outside); the strip is shrink-wrapped along its own normal; Tension
  smooths it along its normal only, so it bridges hollows (eye sockets, under the chin) without sliding or narrowing;
  where it passes over itself or an earlier ribbon it is lifted a layer and ramps over the edge below.
- Tails: start and end lengths, Lift off the skin, Gravity, Sway, Twist; they slide flat over the body and rest on
  the floor; Curl winds the end into a corkscrew round the falling spine (curled gift ribbon). Tips cut, tapered to a
  point or frayed into loose threads.
- Fabric: thickness, pillowed edges (velvet), lengthwise threads (silk, grosgrain), a woven grain (cotton, gauze),
  ripples strongest at the edges and on the tails; closed, outward solids. Covered % of the skin is reported.
- Settle in Blender (optional): Blender's cloth on the ribbon (Hold pins the wrapped part, the tails fall and fold),
  through a new `cloth` operation of the Blender worker. Presets: Mummy bandage, Loose bandage, Silk scarf, Gift
  ribbon, Velvet straps.

## 1.7.8 (2026-10-27)

**Dual Fusion 1.0** (new, Mesh → mesh)
- Two models fused into one sculpture. The second model (a FileRef: a file or a workflow side port; none = the first
  one mirrored) is set upright by its own Up / Front, normalised to the first one's height and scaled by Size ratio
  (0.2-5), standing on the same base; Arrangement (side by side, face to face, back to back, stacked, overlaid), Gap,
  Turn / Move / Mirror second, Swap roles.
- Each model's signed distance is sampled once on its own padded grid (Porous Forms' libigl sampler, exact within a
  band sized by the fusion type) and read through a pose, so models move between stages with no new distance pass
  and keep their detail in a wide scene. Each stage is evaluated on its own grid, coarse first and exact only near
  the surface, then extracted, sealed pockets filled, specks dropped, smoothed and simplified.
- Convergence: eased approach, a smooth union whose radius grows as they near (bridges before contact), then past
  Melt from a blend toward the overlaid hybrid at a Balance; face-to-face pairs turn to the viewer as they melt.
- Emergence: the second model out of the first's front, or both through a wall or up from the floor, under a
  membrane (Gaussian-blurred, inflated field, smooth rim), with Breach tearing it open around the leading point.
- Split with seam: overlaid halves along a seam (left | right, front | back, horizontal, tilted, optionally wavy)
  that wipes across with Fusion; blend, carved groove, raised suture, or split open with capped sections.
- Interleaved strata: exact slabs of each model (height, width or depth), the second model's share graded across
  the model; optional gaps.
- Liquid bridge: seeded filaments between the facing sides, sagging and wavering, thinnest at the middle; they reach
  out as tapering tendrils up to Fusion 0.5, join, then thicken.
- Stage 0 returns the models themselves (exactly); strata and split return the second model exactly at Fusion 1.
- Presets, checked on v17 + David, Venus + Discobolus and two kiss sculptures: First Contact, Merging Twins, Face in
  the Wall, Emerging Self, Two-Face, Split Open, Fault Line, Interleaved Strata, Dithered Metamorphosis, Liquid Metal,
  Molten Strands. Two heads at 256: 15-40 s; Preview 4-10 s.

## 1.7.7 (2026-10-27)

**Holes 1.0.1**
- Opening the tool no longer fails with "object of type 'NoneType' has no len()": its visibility rules read a choice
  with nothing picked yet (Axes, while the page is built) as the default instead of crashing.

**Tests**
- Contract: every tool's visibility rules are evaluated with each choice unpicked, from the defaults and every preset,
  against every option of the other choices.

## 1.7.6 (2026-10-27)

**Holes 1.0** (new, Mesh → mesh)
- Pierces a closed model with solid cutters taken away in one exact boolean (manifold3d): through tubes, blind bores
  (flat, round or pointed end, optional taper), bubbles (sphere, faceted crystal, superellipsoid or lumpy blob; craters
  where they meet the skin, voids inside it) and wormholes (a heading that wanders, a regular wave, a swelling radius,
  bends kept wider than the tunnel, built in pieces so a path that crosses itself stays valid).
- Layouts: lattice (lines along 1-3 axes on a square or hex grid, woven so the families never meet; cubic or
  close-packed bubbles), radial (spokes around an axis with a spiral per row, or from a point; rings or shells of
  bubbles), random inside the model, or spread evenly over the surface (aimed along the normal, the lattice axes, at
  the centre or anywhere; surface bubbles sunk by a share of their radius).
- Profiles: circle, polygon, pillow (superellipse) or a seeded blob (flower lobes plus noise), all of the circle's
  area so Size means the same for each; stretch, turn, twist along the hole. Sizes in % of the height, fixed or drawn
  from a range (even, mostly small, mostly large); bore depth and wormhole length ranges.
- Irregularity (0-1) scales draws made once from separate seeded streams, so the same seed goes smoothly from a
  regular lattice to chaos (position, direction and shape weights in the advanced settings); Leave out drops a share.
- Minimum wall: holes are accepted largest first and kept that far apart (segment distance of their skeletons),
  shrinking down to Size before they are dropped; 0 lets them merge. Acts on clips the cutters to a band or sphere.
  Loose pieces counts bodies (a void's shell is not a piece) and keeps the voids of the bodies it keeps.
- Models that are not closed are closed by resampling first. Preview cuts a simplified model with fewer segments; a
  Cutters view shows what was taken away. Presets: Swiss Cheese, Cratered Rind, Perforated Mask, Woven Block, Lantern,
  Drilled Surface, Honeycomb Bores, Wormholes, Wavy Channels, Cloud Tunnels, Pierced Crown.

## 1.7.5 (2026-10-27)

**Reaction-Diffusion Growth 1.0** (new, Mesh → mesh)
- Grows a Gray-Scott pattern over the model's surface and turns it into relief: coral ridges, fingerprint channels,
  a maze, cells that divide, a honeycomb of pits, pebbles, lichen plateaus, or custom feed and kill. The chemicals
  diffuse over the mesh itself (nonnegative cotangent weights over lumped areas), so the pattern follows the form
  and separate pieces never exchange anything; open rims are no-flux and the relief eases out at them.
- Diffusion is semi-implicit, solved by Jacobi sweeps that are each a weighted average: bounded at any step, slivers
  included, with no factorisation (about 3 ms a step for 120k vertices). Each regime's wavelength was measured once
  on a grid; the diffusion is set from the wavelength asked for (% of the height) and the surface is refined, or a
  dense scan simplified, to ~7 samples per wavelength, so the scale holds across models and mesh densities (tested).
- Seeded spots, scattered or planted by a wave from the crown, face or base so a colony creeps over the model.
  Channels can wrap around the model or run up it (anisotropic diffusion); a second pattern can take over up the
  height; outside Acts on (band, sphere) the kill rate rises so the pattern stops at a natural edge.
- Relief raised, engraved or both, Depth in % of the height, Sharpness from soft swells to terraces, Balance for
  thicker or thinner ridges, along smoothed rest normals; the output is refined to 10 samples per wavelength.
  1-8 stages are moments of one simulation (closer together early on, normalised by the last), stage 0 the source.
- Presets, checked on the v17 head through Sketch Hatching and Contour Lines: Coral Ridges, Fingerprint Marble,
  Cellular Skin, Brain Coral, Pitted Mask, Lichen Crown, Coral to Cells, Creeping Coral sequence. Preview
  simplifies and simulates at 5 samples per wavelength; Run refuses over 800 000 simulation vertices and says what
  to raise. Works as a Workflows step like any tool.

## 1.7.4 (2026-10-27)

**Shape Fusion 1.0** (new, Mesh → mesh)
- Transformations between different shapes without matching vertices: both are sampled as signed distances on one
  padded grid over their joint bounds (Porous Forms' libigl sampler), so the result can change topology. Modes:
  Morph (the surface between the two fields), Fuse (smooth union), Carve (smooth difference), Intersect (smooth
  intersection), with a smooth radius in % h, and Swell to keep shapes that overlap little from thinning half way.
- Targets: another model (a FileRef, so a workflow's side port), placed at the same height on the same base, at the
  same size, or where its file puts it (target up / front for its own axes); the model itself, sampled from its own
  field (fast); or a built-in torus, sphere, block or column (exact distances). Turn, scale, offset and copies
  evenly about the vertical axis (Janus heads, three faces, armillary rings).
- Sweep moves the change across the model as a soft front (from the base, top, front, back, sides, centre or
  outside); Acts on limits it to a band or a sphere. 1-8 stages; stage 0 is the source and Morph's last stage the
  placed target, both returned exactly (not remeshed). Sealed pockets of air between overlapping shapes are filled
  and single-cell specks dropped, so fused results are one closed solid. Empty results and poorly overlapping
  morphs name the controls that fix them (Offset, Fit, Scale, Swell).
- Presets, checked through Contour Lines on the v17 head: Halfway Hybrid, Directional Metamorphosis, Organic Union
  (with a target model), Ring Metamorphosis, Haloed Bust, Janus, Three Faces, The Kiss, Bored Through, Hewn
  Crystal. Run at 256: 8-25 s on the 127k-face head; Preview (128) 2-15 s.

**Workflows**
- A FileRef chosen in a step's settings (not fed by a side port) now keys the step's cache by the file's size and
  modification time, so changing that file re-runs the step.

## 1.7.3 (2026-10-27)

**Surface Peel 1.0** (new, Mesh → mesh)
- Cuts a model's skin into panels and peels each one back about a root that stays attached: a head opening like a
  flower, a figure shedding curled plates. Petals are sectors about a bloom axis (crown, base, face, back, sides)
  in rows, staggered by half a petal, with wavy edges and scalloped tips; Scales are Mesh Shatter's seeded
  geodesic patches. Panels are split into connected pieces, slivers merged, and their seams relaxed from triangle
  zig-zags into curves without folding a face.
- Every panel gets its distance along the surface from its root (Bloom: the edge far from the pole, so the tips
  fall open; Peel: the edge at the pole, so the far ends lift) and a smooth spine of rotation-minimising frames.
  The spine is rebuilt with Unroll (straightening out of the body's curvature), Open (a hinge turn past the root)
  and Curl (rolling back, tightening toward the tip, over 360° into a scroll); the root share never moves.
  Per-panel variation and opening order (together, pole first, far side first, random) are seeded at rest, so the
  stages of a sequence are one motion; stage 0 is the source.
- Panels become closed shells (built in: offset inward along smoothed normals plus rims; or Blender's Complex
  Solidify through the existing worker's new `solidify` op). Layers nest smaller copies that open less, a rose of
  heads, with an optional intact core. Acts on (whole model, height band, sphere) leaves whole panels shut, and the
  shut ones stay one piece without seams. Long edges are split first so low-poly models curl smoothly; Preview
  simplifies and skips that; Run refuses over 6 M faces a stage and says what to lower.
- Presets, checked through Plotter Vision (flat angle 25°) on the v17 head: Marble Blossom, Unfurling Shell,
  Armored Scales, Rose of Heads, Opening Mask, Shedding Crown, Blossom sequence (four stages, the crown first).
  About 3-4 s for the 127k-face head (9 s for three layers). Works as a Workflows step like any tool.

## 1.7.2 (2026-10-27)

**Porous Forms 1.0** (new, Mesh → mesh)
- Turns a closed model into a continuous labyrinth inside its own silhouette. The model is sampled as a signed
  distance on a padded grid (libigl, fast winding number sign; exact near the surface, interpolated from a coarse
  grid elsewhere), filled with a periodic pattern, cut by the envelope and extracted closed (Lewiner marching cubes).
- Patterns: gyroid, diamond, Schwarz P and Neovius walls (first-order distance to the zero set, so thickness is in
  model units) or struts (rods around each channel's skeleton, a space frame), and seeded Voronoi cells (walls,
  optional windows, or edge struts). Cell and wall in % of the height; pattern turn, shift and geometric cell
  grading from base to top.
- Porosity from solid (0: the model itself) to the full pattern; Porous depth keeps a solid core behind the
  openings. Acts on (whole model, height band, sphere) keeps the rest solid, the walls thickening across the
  feather until they close. 1-8 stages share one set of fields; stage 0 is the source.
- Walls need three grid samples: Run refuses thinner ones and names the Resolution or thickness that works (Preview
  warns). Open meshes warn, volumeless ones are refused; the report gives the sample spacing, pieces and volume
  kept. Loose pieces are kept unless asked otherwise; Taubin smoothing and an output face budget (600k).
- Presets, checked through Sketch Hatching on the v17 head: Porous Marble, Exposed Labyrinth, Solid to Cellular
  (four stages opening from the top down), Open Skull (the face kept solid), Trabecular Bone, Cellular Foam,
  Diamond Lattice.
- New dependency: libigl 2.6.3 (bundled in the exe).

## 1.7.1 (2026-10-27)

**Flow Warp 1.0** (new, Mesh → mesh)
- Pulls a model through turbulent currents. Every vertex is carried along one smooth velocity field by Runge-Kutta 4
  integration, so the surface folds and stretches but stays connected. The field has three parts: curl noise
  (divergence-free eddies, with Swirl size, Turbulence over up to four octaves, and a seed), a Lamb-Oseen vortex
  (axis through the front, up or side, centre, core radius, reach, and a draw-in that winds it into spiral arms), and
  a directional pull combed into strands by Streaks. Travel and lengths are % of the model's height.
- Anchor base keeps a plinth fixed, with a smooth blend. Acts on (whole model, height band, sphere) uses the shared
  influence controls. Weights are taken at rest, so the stages of a sequence are samples of the same trajectories.
- Step size depends on the field only, so a stage shared by two sequences has the same shape and tighter steps
  converge. Long edges are split conformingly (no T-junctions) to the flow's finest feature, capped at 2 M faces;
  Preview skips the splitting and says so. The report gives edge stretch and collapsed slivers, with warnings.
- Presets: Marble Current, Vortex Portrait, Windblown Figure, Breaking Wave, Rising Smoke, Current sequence (four
  stages). Tuned on the v17 head through Contour Lines, its best pairing. Works as a Workflows step like any tool.

## 1.7.0 (2026-10-27)

**Strata Sculpt 1.0** (new, Mesh → mesh)
- Cuts a model into an ordered stack of capped slabs along one direction (horizontal, front to back, side to side,
  tilted up to 80°) and dislocates them as a stack. Amount grows everything together: the slabs thin from the full
  model to the retained thickness, lift apart from an anchor (base, centre, top), follow a sideways wave (back and
  forth, or orbiting into a helix), turn about the stack axis, and, seeded, a share of them slip, spin and tilt.
  Amount 0 is the untouched model; full-thickness slabs that stay in place rebuild its volume; ring sections keep
  their holes; separate parts and oblique cuts stay capped. One stage or 1-8 stages published as a stage set.
- Presets: Floating Marble, Spiral Dislocation, Seismic Shift, Gallery Sections, Ruined Crown. Draw it with Plotter
  Vision (a 20-30° edge angle keeps the slab rims and the outline) or Contour Lines. Usable as a workflow step.
- `<name>_strata.stl`, signed `atlas-toolkit:mesh-strata`; about 3 s for a 127k-face head.

**Shared**
- `influence_params()` (core) and `geom/influence.py`: a mesh tool can act on the whole model, a feathered height band
  or a sphere, with Invert.
- `geom/cutting.py`: capped plane cuts (`split`, bisecting `partition`), taken out of Grid Slicer. The manifold3d cap
  triangulation (`best_engine()`) keeps the holes of ring-shaped sections, which earcut loses.

**Grid Slicer 3.1.1**
- Cuts through the shared `geom/cutting.split`; same blocks as before.

## 1.6.2 (2026-10-27)

**Workflows**
- The left panel lists saved workflows by their name (the one set on the canvas), not by their file name; two with
  the same name show their file names too, and search finds either. The tooltip still gives the file.

## 1.6.1 (2026-10-27)

**Grid Slicer 3.1**
- Shuffle: a share of the blocks trade cells with each other (anywhere, within their layer so the stack still stands,
  or within their column), and every block shifts at random by up to a share of a cell along X Y Z, X Y or Z. Seeded;
  both at 0 (the default) give the same blocks as before. Presets Shuffled 4 × 4 and Scattered layers.

## 1.6.0 (2026-10-27)

The 3D tools of the earlier Blender pieces (the melting and twisting heads; the Augustus sketch; Digital divide's
stipple), for any model. `docs/PARAMETERS_3D.md` ranks their
settings by measured effect and gives the recipes that reproduce the pieces.

**Contour Lines 1.0** (new, Mesh → SVG)
- Horizontal slices seen through a camera, hidden lines removed by ray casting: the heads' line language. Spacing in
  mm on paper (at the look-at point), short hidden gaps bridged, converging lines tapered off (`min_gap`), strokes
  chained per contour and across, fragments dropped; the pieces' functions, vectorised (v17 head: ~1 s, Augustus
  319k faces: ~1.5 s, where Blender took minutes).
- A stage set (Twist, Melt, Mesh Morph) gets one frame: every plate the same scale, position and slice heights.
- Aim in the **Aim** tab (Plotter Vision's live view). Presets: Plate, Sequence, Melt sequence, Dense, Open.

**Sketch Hatching 1.0** (new, Mesh → SVG)
- The Augustus sketch: unbroken lost-and-found outline, inner and suggestive contours, valleys and accents, creases;
  hatching along the form's main curvature in tone bands (Jobard & Lefer), crossing in the darks; key light with
  soft cast shadows and ambient occlusion; a focus point with its own portrait light; hand wobble and a tapered
  double-pass outline; two pens; complexity knob, ink budget, coverage check. Presets Minimal, Classic, Engraving
  (the Augustus plates' values), Portrait focus. Complementary to Hatch Maker (perspective camera, shadows, AO,
  curvature lines).

**Stipple 1.0** (new, Mesh → SVG)
- Digital divide's sphere for any model: blue-noise variable-radius dots (random sequential adsorption) from the
  ray-cast tone (wrap light, bounce, cast shadows, optional ambient occlusion, edge darkening), empty highlights,
  noise patches, a dot budget, an optional outline pen. Presets Soft, Solid (the two spheres), Engraved shadow, Airy.

**Twist 1.0** (new, Mesh → mesh)
- The pieces' twist field with numpy, no Blender: torsion about the up axis, S-sway, (spiral) ripple; amplitudes in
  % of the height and degrees, frequencies in waves over the height. One stage or 1-8 stages from intact to the
  amount, ramped as the v17 sequence (exactly its values at four stages), saved in place with `stages.json`.
- New: ripple pushed out from the axis (cannot tear thin parts; the pieces' "along the surface" kept as an option),
  a pivot along the model's spine, Up/Front/extra turn for any model. Presets: v17 torsion sequence, Twist plate,
  Serpentine (Augustus), Gentle.

**Melt 1.0** (new, Mesh → mesh, needs Blender 4.2+)
- The pieces' Geometry Nodes melt (softening, voxel dissolve, sag, pool, drips and rivulets) evaluated in the
  installed Blender, headless and warm. One master Amount along the v17 four-stage melt (exact at 0, 1/3, 2/3, 1)
  and character multipliers (sag, pool, drips, drip size, dissolve, softening); generic by default, Head or bust
  adds the face terms, scaled to the head's own size and height band; smoothing counted for the mesh's density;
  stages seeded on the rest shape so drips grow in place. Presets: v17 dissolution sequence, Melting head, Any
  object, Thin figure, Gentle.

**Plotter Vision 1.1**
- Its camera and live view are shared: `geom/camera.py`, `camera_params()`, and the Aim tab of the new tools
  (`aim.py`). Drawings are unchanged (byte-identical paths on the reference scene).

**Mesh Morph 1.0.1**
- Publishes its stages with the shared `geom/stages.py` (same files, same all-or-nothing behaviour).

**Framework**
- `Tool.requires` and `core/runtimes.py`: external programs a tool needs. The tool page shows a notice with
  "Locate …" and keeps Run off until it is found; self-test and contract tests skip such a tool with the reason;
  the command line refuses with the hint.
- The Blender runtime (`geom/blender.py`, `blender/`): JSON lines tagged on stdout, meshes as `.npz`, cancel between
  steps or kill, a Windows job object so Blender dies with the worker, exit on stdin EOF.
- Shared 3D geometry: `geom/frame3d.py` (up/front/turn, stage-set frames), `geom/stages.py`, `geom/raycast.py`
  (embree driven directly, batched visibility with bisection), `geom/curvature.py`, `geom/shading.py`,
  `geom/sketch.py`; `camera_params()`, `frame_params()`; `svgout.order_indices`; `mesh.simplify_faces`.
- `scripts/param_sweep.py` (dev): sweeps every setting of a tool on several models (blur and metric per tool, seed
  noise floor), contact sheets and a ranking. Its findings set the forms: Ambient (Sketch Hatching, Stipple) and
  Dissolve grain (Melt) became primary; Outline weight, Hand wobble and Stipple's Edge darkening advanced. It also
  caught Melt failing on the largest seed (Blender's int sockets), fixed.

## 1.5.0 (2026-10-26)

**Workflows** (new: a visual pipeline builder, in the style of the QGIS model designer and Dinamica EGO)
- **Build:** a Workflows tab (Ctrl+3) with a canvas of steps joined by arrows. Inputs (the files of a run, or a
  fixed file), every tool, and Save nodes come from a searchable list, by drag or double-click, connected to the
  selected step when the kinds match. Tab adds a step at the cursor; letting go of an arrow on empty canvas offers
  only the steps that take it. Branches and side inputs work: a tool's file parameters (Shape Cutter's shape,
  Photo Hatching's depth) are ports another step can feed.
- **Steps are their tools:** the same presets (yours included) and the same form as the tool's page; nothing is
  special-cased, so new tools and plug-ins appear on their own. **Aim in tool…** prepares a step's input, opens it in
  the tool's own page (Hatch Maker's view, Plotter Vision's live camera) and brings the settings back.
- **Check, then Run:** Check lists problems (loops, kinds that do not fit, missing files or tools, unknown name
  placeholders, two Saves on one file, tool versions) on the canvas and in Problems; Run is enabled only once it
  passes, and any edit asks for a new Check. One job per input file, in the worker process; Cancel always works.
- **Temporary unless saved:** intermediates live in a content-addressed cache (default 5 GB, oldest dropped first),
  so a step whose tool, settings and inputs did not change is not run again; only Save nodes write to your folders,
  named by the chain of tool suffixes (`head_shattered_25pcs_hatch--nooverlap.svg`) or a template.
- **Preview up to here** (P, double-click) shows any step's result: the real output when cached, else a draft.
- **Workflow parameters:** right-click a setting's name in a step to show it on the workflow's own panel.
- **Files:** `.atlasflow` (JSON) in the settings folder's `workflows`, listed in the step library, Home and the
  command palette; undo and redo; the current workflow is kept as a draft across restarts; runs go to Activity.

**Framework**
- `core/workflow.py` (graph, Check, cache, runner) and `Job.workflow`/`run_job()`: the lanes run workflow jobs
  like tool jobs. The self-test runs a workflow in the worker process.
- `PresetBar` shared by tool pages and workflow steps; one `ToolSettings` per tool for the whole app;
  `Tool.matching_preset()`; `ParamForm` label menus and marks; tool pages can be borrowed by a workflow step.

## 1.4.1 (2026-10-26)

**Hatch Maker 6.0.1**
- Presets keep the view: azimuth, elevation and roll stay where you put them, and changing them no longer shows
  "Custom settings".

## 1.4.0 (2026-10-26)

**Plotter Vision 1.0** (new: plotter.vision by Trammell Hudson, reimplemented from its method, no code copied)
- **Live Vision tab, plotter.vision's interface:** drag to orbit at its speed, Shift/right-drag to move the look-at
  point, wheel for distance (Ctrl: field of view), keys 1-5, arrows, F fit, R start view, T stereo. Candidate edges
  while moving, with its XYZ marker; hidden lines removed in the background as soon as you stop, filling in from
  the middle. The frame is the paper's drawing area (WYSIWYG); the camera returns to the settings on release.
- **Same lines as plotter.vision:** its camera (θ, ψ, distance, look-at, 60°, the model scaled to 100), back-face
  culling and coplanar-edge removal. A reference scene, rendered by its own JavaScript, matches line for line.
- **Exact hidden lines** (closed-form intervals per edge and face, numpy): fixes edges inside other solids drawn,
  hidden lines leaking at the window edge (faces with all corners off screen were skipped) and under tiny faces
  (< 2 px² were skipped), faces crossing the near plane dropped, endpoints moved by in-place clipping, and edges
  drawn twice. 347K faces in 4 s.
- **Improvements:** one angle chooses the edges (0.01° plotter.vision, a few degrees cleans quads, 30°+ keeps
  creases and outlines); lines where separate parts cross; decimation to a face budget (fast_simplification);
  consistent winding; open meshes hide from both sides; outline, depth (near/middle/far, far dashed) and hidden
  (dashed back edges) pens; red/blue stereo layers; orthographic; shortest piece and stroke filters; mm output
  joined, simplified and ordered.

**Framework**
- A tool may bring an interactive preview widget (`viewer`): the stage hosts it as the first tab and passes it
  theme, art mode, Fit and settings changes.
- `preset_skip`: keys presets neither set nor compare (a camera stays where you put it).

## 1.3.0 (2026-10-26)

**Mesh Morph 1.0** (new, from Processing's shape_mesh_morph_MULTI_v03)
- Import any supported mesh instead of generating a primitive. Each stage subdivides triangles into four and
  independently distorts their corners, preserving detached fragments and cumulative deformation.
- Seeded random, normal or radial displacement; model-unit or original-diagonal strength; growth and XYZ influence.
- Original, intermediate and progression previews; final or combined STL/OBJ/PLY output and optional unshifted
  stage files. Layout clears actual bounds; every mesh is signed for Atlas and can be sent to Hatch Maker.
- A two-million-face preflight budget preserves dense inputs, reports the supported step count and never silently
  simplifies. Whole-triangle preview sampling keeps fragments intact. Exports are prepared in temporary files
  before publication, and existing stage folders are preserved.
- Uses the existing discovery, worker, forms, presets, history and design system without shared contract changes.
- Long segmented-control labels now show an ellipsis instead of clipping their middle; full names, actions and
  tooltips are retained. Large mesh exports are batched so cancellation remains responsive.
- Builds resolve Windows system DLLs before unrelated Poppler/Conda DLLs on PATH, preventing an incompatible
  ICU library from breaking Qt startup. The one-file app is staged, self-tested and GUI-smoke-tested before
  atomically replacing the installed executable.

## 1.2.0 (2026-10-24)

**Photo Hatching 1.0** (new, from the Colab notebooks DPT_Transformer, DPT_Hatching_generator, hatching_DPT_Large_2
and _3)
- **Depth on the GPU:** MiDaS 3.1 BEiT-L-512 (default), DPT-Large or Depth Anything V2 Large, fp16, in a separate
  runtime (`scripts/setup_ml.py`, `.venv-ml`) kept warm by the tool; the exe stays small. The photo keeps its
  aspect ratio (the notebooks squashed it to 384 × 384; DPT-Large in transformers only accepted squares, now
  patched). Detail native, high or boost. Depth cached per photo; a depth-map file or a rough guess work without a
  GPU.
- **Flow hatching** (new default): evenly spaced strokes that follow the depth's isophotes (wrapping the forms),
  traced once each; ink density linear in tone; crossing layers only below a tone, at a lozenge angle; strokes stop
  at occlusion edges; tone smoothed at the stroke scale so textures give long strokes, not dashes; seeded hand
  jitter.
- **Patches** (notebook d) fixed: superpixels now follow the photo (scikit-image's feature rescaling had turned them
  into a square grid, in the notebook too), orientation averaged as doubled angles (opposite directions no longer
  cancel), continuous spacing, one global line phase, no seams.
- **Contours** (notebook c) fixed: equal-area or equal-depth levels, working bias, no lines along occlusions.
- **Outlines:** occlusion edges from depth and optional photo edges, each traced once (the notebooks drew them
  twice).
- **Output:** fitted to paper in mm, no background rectangle, one layer per pen (optionally one per direction),
  strokes joined and ordered. Previews: Depth, Tone, Drawing, Over photo.

**Framework:** an `image` input kind (photos) and raster previews on the paper.

## 1.1.0 (2026-10-24)

**Shape Outline 2.0** (new in the toolkit, from SVG_Shape_outline_v1)
- **Methods:** envelope (new, the default) follows the strokes, bridging gaps under a set width in mm and filling
  what they enclose; concave hull with a scale-free concavity (v1's alpha depended on the drawing's size and was
  labelled backwards); convex hull.
- **Reads every element** (curves, lines, polylines, rects, circles, ellipses) with transforms, in mm; v1 read only
  paths and polygons and ignored transforms. One layer can be outlined on its own.
- **Shape:** all parts or only the largest (v1 kept only the largest), optional holes, minimum area, a margin in mm,
  simplification.
- **Output** on the same sheet as the drawing (v1 wrote no viewBox, so mm drawings came out at the wrong size), as
  the outline alone or as a new layer; it lines up with the Shape Cutter's “Another SVG” shape.
- alphashape and svg.path are no longer needed.

**Framework:** a tool parameter may no longer use a key the command line already has (`output`, `out_dir`, …).

## 1.0.1 (2026-10-24)

- The inspector (right panel) can be resized by dragging its edge; the width is remembered. Fields shrink instead
  of being cut off, and fields with several boxes (copies, spacing, files) get their own line.

## 1.0.0 (2026-10-23)

First release: seven tools in one app, in the Atlas design system.

**App**
- **Pages and windows:**
  - Atlas layout: top bar with search and command palette, tool sidebar, Home, Activity;
  - tool pages with an input queue, a 2D or 3D preview, stat tiles, report and log;
  - a dark and a light theme, and paper or blueprint art.
- **Running tools:**
  - presets (built-in and your own), remembered settings, AUTO values;
  - a run history with re-run, "Send output to" to chain tools, and settings restored from an output's metadata.
- **Command line and testing:** the CLI is generated from the tool specs, and a self-test runs every tool.
- **Extending:** plug-in folders, and `scripts/new_tool.py` for new tools.
- **Shipping:** one-file exe with a splash screen, built and self-tested by `scripts/build.py`.

**Overlap Cleaner 1.2** (from SVG Overlap Cleaner v1)
- With its defaults the engine gives output byte-identical to v1, checked on 15 project drawings.
- **Optional stages:**
  - join stroke ends (replaces SVG Join Paths v1/v2, without their flattening and recolouring);
  - a whole-duplicates mode (replaces svg_dedup);
  - rect, circle and ellipse input;
  - stroke width as part of the pen.
- Progress, logging and cancelling; previews of the cut ink.

**Shape Cutter 2.0** (from svg_shape_cutter)
- Works in mm and follows transforms.
- The shape can be a named element or layer, a chosen layer, or another SVG.
- Every island and hole counts; keep inside or outside.
- Other content is kept, untouched elements stay exact, and clipped strokes are merged.

**Hatch Maker 6.0** (from STL 3D Hatch Maker v2.1, v3, C-v4, v5)
- **Styles:** all seven work: surface strokes, straight lines, depth contours, stipple, normal strokes, tone regions
  and isophotes.
- **Fixes to v5:**
  - real Poisson seeding;
  - the view now matches the 3D viewer;
  - output in mm on a chosen paper, the right way up;
  - joined polylines, ordered to cut pen travel.
- **Drawing:** one batch of rays removes hidden lines for every line type; true outlines or the grazing band;
  creases; one pen per layer; seeded randomness.

**Mesh Shatter 4.0** (from Mesh shatter v3)
- Works with trimesh 5.
- Mirrored shards are no longer turned inside out.
- Dijkstra now runs in scipy, and unreachable parts are kept.
- Same shards as v3 for the same seed.

**Grid Slicer 3.0** (from cube_grid_slicer-v2)
- Same blocks as v2.
- A plane only cuts the parts it crosses.
- The gap is a true %, and every block can be saved on its own.

**Cubic Replicator 3.0** (from STL Cubic Replicator v2)
- Same grid as v2.
- Seeded variation, spacing safe for turning, and a guard against huge outputs.

**Voxelizer 2.0** (from Voxelizer tool v1)
- Same voxels as v1.
- An option to fill the inside, and vectorised building (fast).
- Size by voxel count or edge length.
- Fixes v1's `_vox.stl.stl` name.
