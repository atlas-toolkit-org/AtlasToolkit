# Adding a tool

A tool is one folder. The app finds it by itself: nothing else is edited, and the menus, form, command line,
saved settings, history and tests all come from its spec. Presets are not part of it: they are data files
([Presets](PRESETS.md)), and `tests/test_contract.py` fails if a spec defines any. Tune the parameters' defaults
instead: they are what the tool starts from.

```bat
.venv\Scripts\python scripts\new_tool.py path_simplifier --kind svg --name "Path Simplifier"
```

This writes four files:

```
src/atlas_toolkit/tools/path_simplifier/
  __init__.py          the spec: TOOL = Tool(...)          (light: no numpy, trimesh or Qt imports)
  path_simplifier.py   the algorithm, no GUI               (the Atlas code unit's main file)
  engine.py            run(ctx, src, dst, p) -> Result     (the adapter the app calls)
tests/test_path_simplifier.py
```

`--kind mesh` (mesh → mesh) and `--kind mesh2svg` (mesh → plotter SVG) start from the matching templates.

## 1. The spec (`__init__.py`)

```python
TOOL = Tool(
    id="path-simplifier",                     # kebab-case; also the <desc> signature of SVG outputs
    name="Path Simplifier", version="0.1",
    category="svg",                           # svg | mesh2svg | mesh | image | image2mesh | other
    group="clean",                            # its subgroup in the tool lists: a key of core/tool.GROUPS[category]
    icon="vector",                            # a studio icon name (ui/theme/icons.json, EXTRA_ICONS)
    action="Simplify",                        # the primary button's verb
    summary="One sentence for the card and the page.",
    inputs=Inputs("svg"),                     # or Inputs("mesh"); exclude=(regex,) skips earlier outputs
    output=Output("{stem}_simple.svg", "svg"),   # template; may use parameter keys: "{stem}_grid{n}.stl"
    signature="<desc>path-simplifier</desc>", # meshes: "atlas-toolkit:<id>" (STL header / OBJ, PLY comment)
    engine=".engine:run",
    runs_in="thread",                         # "process" for heavy work: own worker, Cancel always works
    live=True,                                # SVG tools: analyse every file again on each settings change
    columns=("changed",),                     # Stat keys shown as queue columns
    params=[Section("Settings",
        Float("tol", "Tolerance", 0.05, unit="mm", min=0.001, max=1, step=0.01, decimals=3,
              help="Shown as the tooltip, in `describe` and in About › Tools › Settings."),
        Choice("mode", "Mode", "fast", [("fast", "Fast"), ("best", "Best")], segmented=True),
        Int("passes", "Passes", 2, min=1, max=10, visible_if={"mode": "best"}),
        Bool("keep", "Keep originals", True, advanced=True),
    )],
)
```

Optional notices: `slow="It often takes several minutes, longer on dense models."` when a run at the defaults takes a
minute or more on a typical model of 100-250k faces (`scripts/dev/tool_times.py` measures it); `draft_note="..."` when
Preview changes the design and not only its detail. Both are plain sentences; the app adds the icons and the rest of
the wording. A hosted viewer with a `stage_note() -> (a few words, tooltip) | None` gets a strip under the stage's tabs.

**Parameter types** (`core/params.py`):

| Type | Notes |
|---|---|
| `Float`, `Int` | `slider=True` adds a slider; `suggest=fn(info)` allows **auto**, a value computed per input file |
| `Seed` | adds a dice button |
| `Bool` | |
| `Choice` | `segmented=True` for a few short options; `None` between choices is a separator in the menu (groups of a long list); `options_from=fn(info)` builds them from the input, for example its layers |
| `Vec3` | x, y, z; `integer=True` for counts |
| `Text` | |
| `FileRef` | a second input file |
| `paper_params()` | size, orientation and margin |
| `camera_params()` | plotter.vision's orbit camera (θ, ψ, distance, look-at, field of view, projection, Roll); put it in `Section("Camera", ..., note=CAMERA_NOTE)` so the form says the Aim tab sets it |
| `frame_params()` | how a model stands (Up, Front, Extra turn) and, for drawings, which models share one frame |
| `Section(title, ..., note="…")` | a group of settings; `help` is its header's tooltip, `note` a short line shown at its top |
| `influence_params()` | where a mesh tool acts: whole model, a feathered height band or a sphere (`geom/influence.weights`) |

**Shared options:**
- `visible_if` is a dict, or a function of the current values.
- `advanced=True` hides a parameter behind “Show advanced settings”.

**Optional extras:**
- `inspect=".module:fn"` reads an input and returns an `InputInfo` (summary line, values for `suggest`, first
  preview). SVG and mesh inputs have defaults (`geom/svg.py:inspect`, `geom/mesh.py:inspect`).
- `panel=".panel:MyPanel"` with `panel_after="Section title"` adds your own Qt widget to the inspector. It receives
  the page. See `mesh_texture/panel.py`.
- `viewer=".viewer:MyView"` adds an interactive preview tab (a QWidget built with the page, after the inspector).
  The page calls `set_input(path, info)` for the selected file and `values_changed(values)` after settings change;
  the stage calls `set_theme`, `set_art`, `fit` and shows `info_text()` (emit `info_changed` to update it). Write
  settings back with `page.form.set_values(...)` then `page._settings_changed()`. See `plotter_vision/viewer.py`.
  A debounced automatic mesh update can call `page.preview_selected(keep_view=True)` to leave the editor tab
  active; an explicit Preview opens the result tab. Settings changes cancel pending drafts immediately, and
  only the current draft job/generation may update the result. Keep exported placement in schema parameters,
  separate from the orbit camera; `ui/widgets/heightfield_placement.py` provides the shared heightfield editor; the DEM and image tools
  supply readers, preparation keys, labels and orientation cues without generic UI special cases.
  A viewer may implement `validation_error(path, mode='run') -> str`: a non-empty message blocks known
  invalid selected-input Preview/Build requests before worker submission. It must not replace engine-side
  validation, which also protects CLI, Workflows and unselected batch inputs. Refresh page controls when
  asynchronous preparation changes readiness. Heightfield editors use canonical source outlines for this gate.
- `preset_skip=("theta", ...)` lists view-state keys that presets neither set nor compare.
- `per_input=True` on a parameter makes its value each input file's own on the tool page: a camera, a model's frame,
  a plane, a painted area. `camera_params()` and `frame_params()` (Up, Front, Extra turn) set it. The form shows the
  selected file's value, Run gives each file its own, and the file list offers to copy one file's values to the
  others. Presets, workflows and the command line still see one value. Usually such a key is in `preset_skip` too.
  A viewer with a delayed commit (the Aim tab) implements `flush()`, so a change still settling lands on its file.
- `preset_inputs=("band", ...)` lists input settings a preset keeps as they are unless it sets them itself.
  Matching ignores those kept values. On the command line a preset starts from the defaults.
- When you rename a parameter, keep saved presets, settings and workflows working with `former=("old_key",)`;
  for a renamed choice value, `former_values={"old": "new"}`. A change that needs logic goes in
  `migrate=".module:fn"`, fn(values, from_version). See [Presets](PRESETS.md#when-tools-change).
- `requires=("blender",)` names external programs the tool needs (`core/runtimes.py`): the page shows a notice
  with "Locate …" until it is found, and tests and the self-test skip the tool where it is missing.
- `optional=(("blender", "Settle in Blender: a cloth simulation"),)` names programs the tool can use but runs
  without, with what each adds. The About window's Tools and Setup tabs list them; nothing blocks the tool.
  The UI asks `AppContext.lacking(tool)` / `needs_text(tool)`: a tool with a missing required runtime is faded in every list and flagged on its page and as a workflow step; never special-case one.
- `requires_if=(("blender", {"method": ("voxel", "planar")}),)` requires a runtime only for matching validated
  settings. Conditions within one rule are AND; multiple rules are OR. UI, CLI, Workflows and self-tests evaluate
  the selected values. Declare the optional capability as well so Setup explains it before it is selected.
- `Output(..., format_notes={".stl": "This format triangulates native polygons."})` shows format-specific guidance
  on the tool page and workflow inspector. Native polygon consumers can use `geom.surface.Surface`; legacy triangle
  consumers keep using `geom.mesh.load_mesh`. Native face loops, derived triangles and ownership travel together.
- **3D drawing tools** reuse the shared pieces rather than their own: `camera_params()` + `frame_params()` and
  `viewer="atlas_toolkit.tools.plotter_vision.aim:AimView"` give the Aim tab (a light trace; `sets_view = True` makes
  it the one tab that sets the drawing's view: the stage marks it, and the Input tab says "Inspect only" and turns
  to `input_view()`; an orthographic-only tool uses `camera_params(ortho_only=True)` and a LightAim with a fixed
  field of view, as `stl_hatch_maker/aim.py` does); `geom/frame3d.frame_for` the model's
  frame (a stage set shares one); `geom/raycast` embree visibility; `geom/shading.View3D` + `trace` a G-buffer with
  light, shadows and feature lines (it applies Roll itself). The engine honours `roll`, the model turned about the
  line of sight: `geom/camera.turn_in_view` on the model's vertices when the tool keeps something level in the world
  (slices, a model light), or `Camera.roll` when it draws only the model's own lines. Mesh tools that make sequences publish with `geom/stages.StageOutput` (stage
  files plus `stages.json`, all or nothing).
- `needs="solid"` (or `"manifold"`: clean, openings allowed) says what a mesh input must be. As soon as a file is
  added, the page checks it and marks one that will not do *Needs repair*, with **Open in Repair Mesh**. In the
  engine, `geom.repair.tidy_input(ctx, mesh)` first fixes what can be fixed without moving the surface (decimation
  debris, non-manifold edges, flipped faces, pin-holes) and says so in the log and report (`ctx.note`). If the input
  still fails, raise `geom.repair.needs_repair(mesh, TOOL, "<your own repair option>")`: a `ToolError` that says what
  is wrong and what to do, shown without a traceback and with a button to the Repair Mesh tool. Any expected
  problem the user can fix can raise a `core.errors.ToolError(message, hint=, suggest_tool=)`.
- `needs_if=(("solid", {"operation": ("union", "xor")}),)` declares a need that holds only for some settings (the
  `requires_if` pattern). The input check runs for the strongest need and words it as conditional; the page marks
  *Needs repair* and offers Repair Mesh only while a matching setting is chosen, and Repair Mesh's *Ready for* list
  names the settings. `Tool.needs_for(values)` gives the need for given values; the engine decides what to do
  otherwise (Shape Crop clips open models when no solid is needed).
- `official_presets=False` says the official packs carry no presets for the tool, because its settings belong to
  each model (Shape Crop's placements). Users can still save their own; `tests/test_private_presets.py` checks the
  packs hold none for it.
- `per_input_label="shape"` names the per-file values in the file list's menu ("use the shape of …"); without it the
  page words them from the keys (Aim, plane, painted area, Up and Front).
- **Placement viewers** subclass the shared editors rather than writing their own canvas: `ui/widgets/gizmo.py`
  (`GizmoEditor`: modes, handles, strokes, camera, undo, Expand) under `plane_editor.PlaneEditor` (a plane: Plane Cut,
  Mirror) and `shape_editor.ShapeEditor` (a box, sphere, cylinder or pyramid, clipped live on the GPU: Shape Crop).
  A subclass returns its handles from `gizmo_handles` and applies drags in `drag_to` and strokes in `finish_stroke`.
- `sample=".engine:make_sample"` writes a typical input for the tests and self-test.
- `input_dependencies=".engine:input_dependencies"` optionally returns additional input paths from `(src, values)`.
  Workflow cache keys include these files; use this for masks or metadata sidecars read implicitly by a library.
- `paper_params(default, orientation, margin)` gives Paper (every sheet of `geom/paper.py` and Custom size), its
  custom Width and Height, Orientation and Margin. The lengths are `Length` parameters: always mm in the values, shown
  in the user's units (Setup › General › Units). Read the sheet with `geom.paper.sheet_of(p)` or
  `geom.camera.frame_of(p)` (or pass `geom.paper.custom_of(p)` as `custom`), never from `p.paper` alone, and name it in
  logs with `geom.paper.describe(p)`.
- The `image2mesh` category is **Image → Mesh**. Numeric raster tools can use restricted `Inputs("image", exts=...)`
  with a tool-owned inspector, preserving ordinary photo inspection elsewhere. `assets=("dem",)` tells the Library's
  picker which of My assets' types to show first (default from the kind: mesh, image + dem, svg).
- `geom.mesh_export.publish_meshes(..., validator=fn)` optionally checks each staged output path before publication.
  Mesh surfaces with a zero-rotation frame embed compact up/front axes in STL as well as OBJ/PLY frame metadata.
- `test_values={...}` keeps that run quick.

## 2. The algorithm (`<folder>.py`)

Plain functions, no GUI.

- **SVG tools:** `geom/svg.py` gives the shared reader from the Overlap Cleaner: `load`, `collect` (elements in
  plotting order with transform and pen), `shape_subpaths` (any element as polylines, curves flattened),
  `mm_per_unit`, `path_data`.
  `read_drawing(..., shapes=SHAPES | BASIC_SHAPES)` optionally includes retained basic shapes in previews;
  the default keeps the established path/line/polyline/polygon preview policy.
- **Tools that draw from scratch:** `geom/svgout.py` writes mm SVGs with one layer per pen, joins segments,
  orders strokes and cuts dashes as geometry (`dashed`; never a `stroke-dasharray`, which plotters draw solid). A
  tool that can draw with more than one pen adds `pen_output_param()` (**Save pens as**, from `atlas_toolkit.core`)
  to its Pens section and saves through `svgout.write_pens(dst, W, H, layers, pen_mode(p), TOOL, dict(p))`: a layer,
  a group or a file per pen, or all on one pen, the same in every tool. Build the preview and report from
  `svgout.arrange(layers, mode)`, so they show what the file holds, and return every file `write_pens` wrote
  (`drawing.saved_lines` words them for the report).
- **Meshes:** `geom/mesh.py` loads, cleans, decimates, saves signed, and has `result()` for the usual mesh Result.
- **Paper sizes:** `geom/paper.py`.

## 3. The engine (`engine.py`)

```python
def run(ctx, src: Path, dst: Path | None, p) -> Result:
```

- **`dst`** is the output file, or None for a dry run (live analysis or Preview: compute and preview, write
  nothing).
- **`p`** holds the validated parameters, `p.tol` or `p["tol"]`. AUTO values are already resolved.
- **`ctx.progress(fraction, message)`** often, inside long loops. It also raises when the user cancels.
- **`ctx.log(msg)` / `ctx.warn(msg)`** write to the Log tab.
- **`ctx.draft`** is True for Preview: decimate or skip slow refinements.
- **The return value** is a `Result`:
  - `outputs`: the files written;
  - `stats`: `Stat` tiles and columns, with an optional `before` value;
  - `report`: plain text;
    - `preview`: `{"views": [{"title", "kind": "svg"|"mesh", "drawing"|"mesh", "overlays"}], "prefer": title}`;
      mesh views may add a `status` string (for example `Draft · balanced` or `Final · proxy 80,000`),
      displayed beside mesh statistics. A display proxy never replaces saved final geometry.
  - `changed`: False means nothing to do for this file.

Sign every output. For SVGs, use `sign_desc` and `write_run_metadata`, or `svgout.write_svg(tool=TOOL)`. For
meshes, `geom.mesh.save_mesh` signs them. The contract test checks that the signature literal is in the tool's
folder, because that is where Atlas looks for it.

## 4. Check it

```bat
.venv\Scripts\python -m unittest discover -s tests          :: test_contract covers every tool
.venv\Scripts\python -m atlas_toolkit --tool path-simplifier some.svg
.venv\Scripts\python -m atlas_toolkit --tool path-simplifier some.svg --snapshot shot.png   :: screenshot
```

**test_contract checks:**
- the spec is valid;
- defaults are in range;
- settings round-trip through JSON and the CLI;
- the engine runs on a sample and writes the templated, signed output;
- the signature is in the tool's source.

Then bump the tool's `version`, add a line to `CHANGELOG.md` and rebuild (`scripts\build.py`).

Add the tool to the README: a card in its group in `README.md`, with 2-3 lines on what it does and what its settings
allow, and, unless it is an SVG tool, a recipe in `scripts/dev/readme_gallery.py` to make its image (`--only <id>`,
then `--publish`). `tests/test_readme.py` checks both.

## Plug-ins (no rebuild)

A tool folder placed in `%APPDATA%\AtlasToolkit\plugins\` loads at start-up, in the built exe too, as long as it only
imports what the app bundles:
- numpy, scipy, trimesh, shapely, networkx, pyqtgraph, PySide6;
- the toolkit itself.

Other plug-in folders can be listed in the `ATLAS_TOOLKIT_PLUGINS` environment variable (separated by `;`).
`new_tool.py --plugin <folder>` writes one there. A plug-in that fails to load is listed in red with its error;
the app keeps working.
