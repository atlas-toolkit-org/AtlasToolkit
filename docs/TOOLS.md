# Atlas Toolkit: tools and user guide

The studio's pen-plotter tools in one desktop app, in the Atlas look: clean SVGs for the plotter, prepare 3D models,
and turn models and photos into line drawings. Every tool works the same way: same queue of files, live preview, presets,
output rules and run history, and every output is signed so the Atlas gallery links it to the tool that made it.

It runs on Windows, Linux and macOS: see [Install](../README.md#install). Drop files on the window, or open them with the app.

The app ships with no presets: every tool starts from its own tuned defaults. The presets this guide names (counts
such as "fifteen presets", looks such as **Torsion sequence**, and the `--preset` examples) are those of the Atlas
preset packs, loaded separately from the app; see [Presets](PRESETS.md).

## Tools

**Shape Crop 0.2.0** keeps the part of a model inside a shape that you move, turn and size in its Shape tab: a box,
sphere, cylinder, a pyramid or prism of any number of sides, a Platonic solid, a faceted solid (from an even ball of
faces to a chipped stone) or any closed model from a file (handles, a rectangle drawn over the view, or numbers), with the crop shown live whatever the model's
size. **Cut away** removes the region instead; **Add the shape** unites model and shape (a plinth, a block) and **Both
remainders** keeps the model without the shape and the shape without the model, as one file or two. Closed models get
closed cuts (manifold3d booleans); open scans are clipped exactly along the shape and stay open. Sizes are % of the
model or model units, and each file keeps its own placement; no presets. Built for scans of millions of faces: a
1.3-million-face crop takes a few seconds, file reading included. Signed `<name>_crop.stl`. See [the guide](SHAPE_CROP.md)
and the [crop-and-draw workflow](workflows/crop_contours.atlasflow).

**Save pens as** (2.5.0): the six drawing tools that can draw with several pens (Hatch Maker, Plotter Vision, Sketch
Hatching, Stipple, FlowRep Sketch and Photo Hatching) save them the same way, as you choose: a layer, a group or a
file per pen, or all on one pen. Dashed pens are drawn as real dashes, so the plotter draws them dashed. See
[Pens](#pens-how-a-drawing-with-several-pens-is-saved).

**Motion Sculpture 0.6.3** turns a still model into swept laminae or splintered bars, inspired by layered glass
and wind-carved bronze sculptures. Stream, Pulse, Gust and Vortex fields stretch tapered wakes behind a retained
leading silhouette. Seven presets, seeded irregularity, layer tilt, base hold, feathered regions and bounded
conforming refinement. Final-geometry previews and signed STL/OBJ/PLY, original units, UI/CLI/Workflows;
no Blender or new dependencies. **Region** acts on the whole model, a height band or a sphere (Painted area was
removed in 0.5.0; older settings that used it act on the whole model).
See [controls and method](MOTION_SCULPTURE.md),
[motion contours](workflows/motion_contours.atlasflow) and
[motion sketch](workflows/motion_sketch.atlasflow).

**Line Smooth 0.1.0** removes sawtooth and jagged linework from SVG pen drawings with Whittaker curvature
smoothing or compensated Taubin filtering. Physical span, blend, displacement, persistent corners,
stroke length, loop area and all-pen topology checks control the result. Five presets include Surface stripes;
Before/After, UI/CLI/Workflows and signed dense-polyline SVG output. This tool moves geometry and performs
no simplification or vertex reduction. See [controls, method and research](LINE_SMOOTH.md) and
[SVG smoothing workflow](workflows/line_smooth.atlasflow).

**Line Simplify 0.1.0** in **SVG · post-process** reduces line-art vertices with native Douglas–Peucker or
heap-based Visvalingam–Whyatt. Control physical deviation, protected corners, backward motion, local length
loss and loop area. Conservative swept-region checks protect crossings, junctions and enclosed motifs across
pens. Keep curves original or optionally convert them with a shared approximation budget. Four presets,
Before/After previews and signed SVG, UI/CLI/Workflows, no new dependencies. See
[controls, limitations and research](LINE_SIMPLIFY.md) and
[SVG simplification workflow](workflows/line_simplify.atlasflow).

**Stair Sculpt 0.1.2** turns a model into a linear, turning or helical staircase. Carve a cavity on a chosen side or
where you paint, and build one staircase or an ensemble of flights, landings, piers and arches inside it. Or make the
whole model the stair: as treads whose ends keep its silhouette, or as a flight, groove or square ramp cut into the
body. Fifteen presets; one closed, signed solid in the model's units; closed inputs by default, with optional repair.
No Blender or new libraries. See [Stair Sculpt modes and drawing](STAIR_SCULPT.md).

**Skeleton Shell 0.1.0** empties a model and keeps only a structure on its skin, a wire or plate sculpture you can see
through: Wire Cells, Trimesh, Flow Strands, Ribs & Stringers or Cut Plate, in up to two layers, with part of the skin kept
as a thin shell that lets go cell by cell. It reads the model as a surface, so the input need not be closed. Optionally
fused into one printable solid. Eighteen presets; seeded; no Blender or new libraries. See
[Skeleton Shell](SKELETON_SHELL.md).

**Crumble 0.1.1** fractures part of a closed model into solid blocks of rock, shards, slabs or bricks, on a chosen side,
a round patch, a painted area or the whole model, and leaves a jagged crater with cracks around it. The blocks let go in
a staggered order and fall in a built-in rigid-body solver, colliding with each other, the body and the floor. Collapse
picks the moment shown, from just cracked to settled rubble. Output is loose closed solids or one fused solid. Ten
presets; seeded; no Blender or new libraries. See [Crumble](CRUMBLE.md).

**Surface Eject 0.5.0** extracts real pieces of the model surface with cube, box, sphere, ellipsoid or cylinder
samplers and floats them along the area-weighted outward normal, preserving orientation and leaving matching
cavities. Independent seeded size/depth/gap ranges, certified full detachment, whole surface / clipped height
band / visible-face painting in a modal selection editor (shared with Crumble and Stair Sculpt;
it picks what the screen shows, so it stays quick on meshes of millions of faces). Optional cylinders, square bars or organic stems
connect fragments back to their cavities, with bounded forks, curvature, taper, spread and thickness controls.
Choose 0–100% connected fragments: an exact seeded random subset, or largest/smallest first. Independent
connection seed, stable subsets and floating unselected pieces. Up to 100 extra branches, fixed or random
per-fragment min–max counts; beginning/middle/end/random/mixed origins, up to four generations and branch seed.
Nineteen pen-plotter presets; combined
assemblies with fused selected joints or separate body/fragments/connectors in signed
STL/OBJ/PLY, original units, final-geometry previews and UI/CLI/Workflows. Connectors are off by default.
Closed inputs by default; explicit optional repair. No Blender or new libraries. See
[Surface Eject controls and plotting](SURFACE_EJECT.md),
[contour workflow](workflows/surface_eject_contours.atlasflow) and
[sketch workflow](workflows/surface_eject_sketch.atlasflow),
[connected contours](workflows/surface_eject_connected_contours.atlasflow) and
[branching sketch](workflows/surface_eject_branches_sketch.atlasflow) and
[mixed floating/connected sketch](workflows/surface_eject_mixed_sketch.atlasflow) and
[organic tree sketch](workflows/surface_eject_trees_sketch.atlasflow).

**Bend 0.1.0** curves a model into circular or soft arcs, sculptural S-bends and spatial waves.
Angle, direction, bend range, anchors, neutral spine, plane sweep and section roll shape ten artistic presets.
Drag the gesture in the Spine editor; Preview uses the same refined geometry as Run. Local fold protection
reports the achieved angle. Signed STL/OBJ/PLY and shared-frame stage sets, original units, UI/CLI/Workflows;
no Blender. Draw with Contour Lines or Sketch Hatching. See [Bend controls and drawing recipes](BEND.md),
[Bend Contours](workflows/bend_contours.atlasflow) and [Bend Sketch](workflows/bend_sketch.atlasflow).

**Surface Texture 0.2.0** wraps a model in real raised, engraved or balanced relief. Twelve bundled CC0
heightmaps cover scales, rock, sand, soil, leaf veins, fallen leaves, bricks, bark, leather, cracked earth,
cobbles and wood grain; custom grayscale PNG/TIFF includes 16-bit heights. Automatic surface-following
charts (cross-faded seams), cylindrical wrapping with projected caps, or triplanar mapping; element size, relief,
grain suppression, crispness, whole model / feathered bands / spheres, border protection and local collision
limiting. Refinement spends a face budget worst-first and never fails for want of faces; large scans and cropped
busts work. Fourteen presets target A3 / 0.3 mm pen drawings. Signed STL/OBJ/PLY, final-geometry previews,
UI/CLI/Workflows, offline; no Blender.
See [controls and drawing recipes](SURFACE_TEXTURE.md), [method and research](SURFACE_TEXTURE_RESEARCH.md),
[texture contours](workflows/texture_contours.atlasflow),
[texture sketch](workflows/texture_sketch.atlasflow) and
[textured band features](workflows/texture_band.atlasflow).

**Pipe Fill 0.1.1** replaces a model with tubes throughout its interior: organic repulsive curves or
orthogonal pipes with rounded elbows, independent strands or closed loops, solid or hollow. Eight presets
include airy/dense plotter sculptures and architectural pipe mazes. Diameter, spacing, gaps, thickness
variation and seed control the result; the original body is omitted. Closed input by default, optional
explicit repair. Signed STL/OBJ/PLY, original units, final-geometry previews, UI/CLI/Workflows; no Blender.
See [controls, method and plotting](PIPE_FILL.md), [research](PIPE_FILL_RESEARCH.md),
[organic drawing](workflows/pipe_fill_organic.atlasflow) and
[architectural drawing](workflows/pipe_fill_architectural.atlasflow).

**Voxelize Fill 0.1.0** fills a model with volumetric cubes, adaptive blocks or directional bars.
Cut away a side, separate filled layers, expose nested depth bands or erode a seeded front. Separate blocks
retain the interior; Joined volume exports its exposed boundary. Nine presets, native quad OBJ/PLY and STL,
with the same controls in UI, CLI and Workflows. Draw with Plotter Vision or Contour Lines.
See [Voxelize Fill methods, controls and drawing recipes](VOXELIZE_FILL.md) and
[Cutaway blocks](workflows/voxel_fill_cutaway.atlasflow).

**Image to Mesh 0.1.3** turns non-geographic photos, illustrations and grayscale heightmaps into faithful,
smooth, faceted or terraced relief. Choose grayscale conversion or an RGB channel, adjust brightness, contrast,
gamma, levels and smoothing, and preserve transparent silhouettes. Black is zero height and white is the
requested relief; tonal changes are never stretched away. Neutral image rotation and the shared plate editor
control physical placement. Seven presets include three open A3 surfaces for pen drawings.
See [preparation, height mapping and examples](IMAGE_TO_MESH.md),
[Image Relief Contours](workflows/image_contours.atlasflow) and
[Image Faceted Network](workflows/image_facets.atlasflow).

**Raster DEM to Mesh 0.3.3** focuses on geographic numeric DEMs with a CRS in the source or override.
Metric terrain scaling, masks, adaptive TIN, plate fitting and validated STL/OBJ/PLY exports remain available.
Non-geographic heightmaps now use Image to Mesh; old heightmap workflow steps give a migration message.
Both tools share physical layout, sampling, solid construction and the same UI/CLI/Workflow contract.
Authoritative fitting keeps locked previews consistent with final output. Local precision repair preserves
surface topology, Automatic safe clearance handles diagonal mask contacts, and artistic presets preserve
input-specific preparation and mask settings. Budget checks use occupied geometry and complete-solid costs.
No Blender, QGIS or R is needed. See [DEM methods, scaling and examples](RASTER_DEM_TO_MESH.md).

**Remesh/Decimate 0.2.0** prepares large scans or rebuilds their topology for pen drawings: constrained quadric
decimation, uniform/adaptive triangles, flowing quads, elongated directional triangles, dual cells, planar
dissolve and voxel reconstruction. Ten presets cover faithful preparation through bold facets and organic
networks. Native OBJ/PLY polygons survive wireframe preview and drawing; STL explicitly triangulates them.
Regional bands/spheres preserve detail or increase triangle density. The PMP helper is bundled; only voxel,
planar dissolve and the alternative QuadriFlow algorithm require Blender. Works in UI, CLI and Workflows.
See [methods, controls and examples](REMESH_DECIMATE.md).

Plotter Vision's **Remeshed network** preset draws every native mesh edge, including coplanar cell boundaries,
without polygon triangulation diagonals. FlowRep accepts preserved polygons from OBJ and PLY.

**Repair Mesh 1.0.1** fixes the mesh errors that stop the sculpting tools: back-to-back faces and crumbs left by
decimation, holes, non-manifold edges and bow-tie vertices, wrongly wound or inside-out faces. It repairs in place
(no vertex moves), fills holes flat or smooth, and rebuilds by resampling only if the model is still not a solid.
The report gives a before/after table and the tools the result is **Ready for**; **Problems** marks the bad edges in
red. Tools that need a solid tidy small defects themselves (logged, the surface unchanged). They mark an input that
needs more as *Needs repair* as soon as it is added, and offer **Open in Repair Mesh**. See [what it fixes, and
when to use it](REPAIR_MESH.md).

**Mirror 0.1.0** reflects a whole model through a manually positioned plane. Its plane starts at the model's
side, making an adjacent copy. Keep the original or save only the reflection; export combined unjoined shells
or separate files. The live Plane tab shares Plane Cut's drawing, arrows, rings, numeric controls and maximizable
editor. See [Mirror controls and output behavior](MIRROR.md).

**Plane Cut 0.1.2** trims or splits a mesh with a manually placed plane. Draw a line in the **Plane** tab, then
refine it with XYZ arrows/rings or numeric controls; **Expand** opens a maximizable editor. Choose the kept side,
flip it, cap the cut or leave it open, and save both halves together or separately. UI, CLI and Workflows use the
same settings. See [Plane Cut controls and limitations](PLANE_CUT.md).

**Developable Surfaces 0.1.1** evolves triangle meshes into approximately developable pieces with flowing
seams and nearly straight rulings. Eight presets range from the model's own detail in fine folds to one smooth
block. Open boundaries stay fixed; STL/OBJ/PLY outputs keep source units. The separately licensed headless
C++ helper is bundled, with corresponding source; no Blender or MATLAB is required. Draw with Plotter Vision's
new **Developable rulings** / **Developable creases** presets or Contour Lines. Works in the UI, CLI and Workflows.
See [method, setup and examples](DEVELOPABLE_SURFACES.md).

**Dilate 0.2.1** inflates a mesh with pressure or swells a feathered region into a sculptural bulge. Softness,
roundness, retained relief, directional expansion, anchors and seeded broad lobes shape six presets for
Contour Lines and Plotter Vision. One final mesh per run, available in the UI, CLI and Workflows, without Blender.

**Surface Stripes 0.3.0** adds raised bands to a mesh or exports only closed ribbons, using Crane's stripe-pattern
method through Geometry Central. Plotter broad and Plotter dense presets cover the form with flowing bands or
finer stripes. Send its signed STL/OBJ/PLY to Plotter Vision (Features) or Hatch Maker for pen-plotter SVGs.
See [Surface Stripes](SURFACE_STRIPES.md) for controls, build instructions and limitations.

| Tool | In → out | Replaces | What it does |
|---|---|---|---|
| **Line Smooth** 0.1.0 | SVG → SVG | new | Arc-length curvature fairing and compensated Taubin filtering for jagged strokes. Physical span/blend/displacement, persistent corner protection and all-pen swept-region checks. No vertex reduction. `<name>_smoothed.svg` |
| **[Skeleton Shell](SKELETON_SHELL.md)** 0.1.0 | Mesh → mesh | new | A hollow wire or plate sculpture on the model's skin: wire cells, a triangle net, flowing strands, airframe ribs and stringers, or a cut plate, in up to two layers, with optional kept skin and a fused printable result. Eighteen presets. Signed `<name>_skeleton.stl`. |
| **[Crumble](CRUMBLE.md)** 0.1.1 | Mesh → mesh | new | Part of a model breaks into solid blocks that collapse under gravity with real rigid-body physics, on a side, a patch, a painted area or everywhere, frozen at any moment and leaving a hollow. Ten presets. Signed `<name>_crumble.stl`. |
| **[Stair Sculpt](STAIR_SCULPT.md)** 0.1.2 | Mesh → mesh | new | Linear, turning or helical stairs, built in a carved or painted cavity (one stair or an ensemble with landings and arches), made from the model's own material as treads, or cut into its body. Fifteen presets. Signed `<name>_stairs.stl`. |
| **Surface Eject** 0.5.0 | Mesh → mesh | new | Actual surface-volume extraction with five samplers and whole/band/painted regions. Connect 0–100% of fragments; cylinders, bars or organic trees with up to 100 fixed/random extra branches, origin zones, generations, thickness and extent controls. Nineteen presets; combined assemblies or separate body/fragments/connectors in signed STL/OBJ/PLY. |
| **Bend** 0.1.0 | Mesh → mesh | new | Arc-length spine bending with transported sections, arcs/S-bends/waves, active range and anchors, spatial sweep and roll, local fold protection, conforming refinement and stage sequences. Signed `<name>_bend.stl` / OBJ / PLY. |
| **Surface Texture** 0.2.0 | Mesh → mesh | new | Twelve offline CC0 heightmaps or custom PNG/TIFF to real surface relief; surface-following, cylindrical and triplanar mapping, feathered regions, a face budget spent worst-first, local collision protection and plotter presets. Signed `<name>_textured.stl` / OBJ / PLY. |
| **Voxelize Fill** 0.1.0 | Mesh → mesh | new | Full volumetric occupancy as cubes, adaptive blocks or directional bars; joined boundaries, cutaways, exploded strata, depth bands and seeded erosion. Nine presets. Signed `<name>_voxel-fill.obj` (also PLY or triangulated STL). |
| **Raster DEM to Mesh** 0.3.3 | Image → mesh | R 3d_DEM prototype | Geographic numeric DEM to faithful, smooth, faceted or terraced terrain. CRS, elevation units and masks; adaptive detail, plate sizing and validated printable solids or open drawing surfaces. `<name>_dem_solid.stl` / `<name>_dem_surface.stl` |
| **Image to Mesh** 0.1.3 | Image → mesh | DEM heightfield foundation | Non-geographic photos and grayscale images to calibrated relief. Grayscale/channel selection, tonal preparation, alpha masks, neutral placement and seven presets; printable solids or open surfaces for pen drawings. `<name>_image_solid.stl` / `<name>_image_surface.stl` |
| **Remesh/Decimate** 0.2.0 | Mesh → mesh | new | Constrained decimation, uniform/adaptive and directional triangles, aligned quads, native dual cells, planar dissolve and voxel rebuilding. Regional detail, source projection, measured surface error, ten presets. Signed `<name>_remesh.obj` (also PLY or triangulated STL). |
| **[Shape Crop](SHAPE_CROP.md)** 0.2.0 | Mesh → mesh | new | Keeps the part of a model inside a box, sphere, cylinder, pyramid, prism, Platonic or faceted solid, or a model from a file, placed live in the Shape tab, cuts it away, adds the shape or keeps both remainders. Closed models get closed cuts; open scans are clipped exactly and stay open. Quick on millions of faces; no presets (placements belong to each model). Signed `<name>_crop.stl` (also OBJ or PLY). |
| **[Plane Cut](PLANE_CUT.md)** 0.1.2 | Mesh → mesh | new | Trims or splits a model with a plane drawn and refined in the Plane tab: kept side, capped or open cut, both halves together or apart. Signed `<name>_plane-cut.stl` (also OBJ or PLY). |
| **[Mirror](MIRROR.md)** 0.1.0 | Mesh → mesh | new | Reflects a whole model through a plane placed in the Plane tab; keeps the original or saves only the reflection, as one file or two. Signed `<name>_mirror.stl` (also OBJ or PLY). |
| **[Repair Mesh](REPAIR_MESH.md)** 1.0.1 | Mesh → mesh | new | Fixes what stops the sculpting tools: back-to-back faces, crumbs, holes, non-manifold edges and bow-ties, wrongly wound or inside-out faces; rebuilds only if still not a solid. Before/after table and the tools it is ready for. Signed `<name>_repaired.ply` (also STL or OBJ). |
| **[Pipe Fill](PIPE_FILL.md)** 0.1.1 | Mesh → mesh | new | Replaces a model with tubes throughout its interior: organic repulsive curves or orthogonal pipes with rounded elbows, strands or closed loops, solid or hollow; eight presets. Signed `<name>_pipes.stl` (also OBJ or PLY). |
| **[Motion Sculpture](MOTION_SCULPTURE.md)** 0.6.3 | Mesh → mesh | new | A still model as swept laminae or splintered bars behind a kept leading silhouette: Stream, Pulse, Gust and Vortex fields, seven presets. Signed `<name>_motion.stl` (also OBJ or PLY). |
| **Line Simplify** 0.1.0 | SVG → SVG | new | Native distance-based or heap effective-area reduction, physical error cap, corner/reversal/length/area controls and conservative all-pen topology guards. `<name>_simplified.svg` |
| **Overlap Cleaner** 1.2.1 | SVG → SVG | SVG Overlap Cleaner v1, SVG Join Paths v1/v2, svg_dedup | Cuts ink drawn twice, so every line is plotted once. Optional: join stroke ends, whole-duplicates mode, rect/circle/ellipse, stroke width as part of the pen. `<name>--nooverlap.svg` |
| **Shape Cutter** 2.0 | SVG → SVG | svg_shape_cutter | Keeps the lines inside (or outside) a closed shape: the element or layer named “shape”, a chosen layer or another SVG. Every island and hole counts. `<name>_cutout.svg` |
| **Shape Outline** 2.0.1 | SVG → SVG | SVG_Shape_outline_v1 | One closed outline around a drawing: an envelope that hugs the strokes (bridging gaps under N mm), a concave or a convex hull. All parts or the largest, optional holes, a margin in mm. Written alone on the same sheet (ready as the Shape Cutter's “Another SVG”) or as a new layer. `<name>_outline.svg` |
| **Hatch Maker** 7.2.0 | Mesh → SVG | STL 3D Hatch Maker v2.1, v3, v5 | Draws a model through an orthographic camera aimed in the Aim tab: seven hatching styles, outlines and creases, hidden lines removed, cut at the paper's frame in mm, a pen each (saved as [Save pens as](#pens-how-a-drawing-with-several-pens-is-saved) asks), ordered to cut pen travel. `<name>_hatch.svg` |
| **Plotter Vision** 1.7.1 | Mesh → SVG | plotter.vision (web app, reimplemented) | A model as the edges you can see through a perspective camera, aimed live in the Aim tab: drag to orbit, wheel for distance, 1-5 views, F fit; a light trace while you aim, the exact drawing with E. Edges flatter than an angle left out (0.01° = plotter.vision, a few degrees = clean quads, 30°+ = features; the Sketch preset is the Aim tab's look), lines where parts cross, optional decimation, depth pens, outline and hidden-line pens, red/blue stereo. `<name>_vision.svg` |
| **Contour Lines** 1.2.1 | Mesh → SVG | new | A model as horizontal slices seen through a camera, hidden lines removed by ray casting: the melting and twisting heads' line language, for any model, without Blender. Spacing in mm on paper, converging lines tapered, strokes chained for few pen lifts. Draws a Twist or Melt stage set with one frame (same scale, position and slice heights on every plate). `<name>_contours.svg` |
| **Sketch Hatching** 1.3.0 | Mesh → SVG | new | A model as an illustrator's pen sketch: lost-and-found outline, suggestive contours, valleys, creases, and hatching that follows the form in tone bands, with cast shadows and ambient occlusion; a focus point and a portrait light for a face. Two pens. `<name>_sketch.svg` |
| **Stipple** 1.3 | Mesh → SVG | Digital divide's sphere (`projects/blender3d_project/digital_divide_1`) | A model in dots only: blue-noise stippling of its ray-cast light and shade, an empty highlight, edge darkening instead of an outline, a dot budget. `<name>_stipple.svg` |
| **FlowRep Sketch** 0.4.0 | Mesh → SVG | new (FlowRep, Gori et al. 2017) | A model as a sparse network of curvature-aligned curves that describe its form, seen through a camera with hidden lines removed, plus an optional silhouette. Triangle meshes are remeshed into quads (Instant Meshes); quad-dominant OBJ/PLY keeps its topology. Descriptiveness sets how many curves remain (presets Clean, Detailed, Sparse; 25-30° suits organic models). As in the paper: only real sharp features become feature curves, side-by-side flowlines are decluttered (*Declutter parallel curves*), and no flowline ends in mid-air. Curves are smoothed between junctions (*Curve smoothing*), the silhouette is a smooth contour, and continuing strokes are joined. The 3D network is cached, so aiming again only redraws. `<name>_flowrep.svg` |
| **Photo Hatching** 1.3.0 | Image → SVG | the DPT notebooks (a–d) in `google_colab` | Engraving-style hatching of a photo, guided by depth from a transformer (MiDaS 3.1 BEiT-L-512, DPT-Large or Depth Anything V2 Large on the GPU): strokes wrap the forms, ink density follows the tone, crossing layers only in the shadows, occlusion outlines. Also the notebooks' patches (mosaic) and depth contours, fixed. `<name>_photohatch.svg` |
| **Cubic Replicator** 3.1 | Mesh → mesh | STL Cubic Replicator v2 | Copies of a model on a 3D grid, mirrored and turned at random (seeded). `<name>_replicated_3x3x1.stl` |
| **Form Replicator** 1.0.3 | Mesh → mesh | new | Compose one model into planar/spatial crosses and stars, clock rings, rosettes, sea urchins, sunflower spirals, helices, toroidal wreaths, trefoil knots and Möbius bands. Aim, stretch, taper and roll copies with seeded variation; touching copies are always fused into solids. `<name>_forms_star2d.stl` |
| **Grid Slicer** 3.2.0 | Mesh → mesh | cube_grid_slicer-v2 | Cuts a model into n × n × n capped blocks and pushes them apart; optionally shuffles them (blocks trade places, anywhere, in their layer or column) and shifts them at random. `<name>_grid3.stl` |
| **[Strata Sculpt](STRATA_SCULPT.md)** 1.2.1 | Mesh → mesh | new | Cuts a model into a stack of capped slabs (horizontal, front to back or side to side, optionally tilted) and dislocates them: thinner wafers lifted apart, a sideways or orbiting wave, a spiral turn, seeded slips and tilts; whole model, a height band or a sphere; one stage or a sequence. Optional randomly spaced cylinders, square bars or organic branching supports fuse neighbouring slabs; independent seeds and three connected presets. Pair with Plotter Vision. `<name>_strata.stl` |
| **Porous Forms** 1.0 | Mesh → mesh | new | Turns a closed model into a continuous labyrinth inside its own silhouette: gyroid, diamond, Schwarz P or Neovius walls or struts, or seeded Voronoi cells (foam, trabecular bone), cut by the envelope from a signed-distance volume (libigl) and extracted closed (marching cubes). Cell and wall in % of the height, a solid core behind the openings, a protected band or sphere (an intact face), cell grading; one stage or a sequence from solid to porous. Pair with Sketch Hatching, or Plotter Vision's Features. `<name>_porous.stl` |
| **Holes** 1.0.2 | Mesh → mesh | new | Pierces a closed model with through tubes, blind bores (flat, round or pointed end), bubbles (closed voids, craters where they reach the skin) or wandering, swelling wormholes, on a lattice (one to three axes, square or hex, woven), radially (spokes around an axis or from a point; rings or shells of bubbles), at random or spread over the surface. Circle, polygon, pillow or seeded blob profiles; sizes fixed or drawn from a range (mostly small for cheese); one Irregularity slider from a regular perforation to chaos with the same seed; a minimum wall that shrinks or drops holes. Exact cut (manifold3d), crisp rims. Pair with Sketch Hatching or Contour Lines. `<name>_holes.stl` |
| **Rods** 1.0 | Mesh → mesh | new | The mirror of Holes: adds rods, hollow pipes, drooping cables or spikes to a closed model in one exact union, Through it (sticking out both ends) or Outward from it (rooted inside). Holes' layouts (lattice, radial, random, surface), profiles (circle, n-sided polygon, pillow, blob) and Irregularity; width and reach in % of the height, fixed or from a range; flat, round, pointed or flared ends; collars; pipe bores open through the model or plugged. Pair with Sketch Hatching or Contour Lines. `<name>_rods.stl` (and `<name>_rods_tubes.stl`, the rods alone) |
| **Surface Peel** 1.0.1 | Mesh → mesh | new | Cuts the skin into petals (sectors about a bloom axis, in staggered rows with scalloped tips) or scales (seeded geodesic patches) and peels each back about a fixed root: unroll, open at the hinge, curl tighter toward the tip. Panels become closed shells (built in, or Blender's Complex Solidify); nested layers that open less and an intact core make a rose of heads; whole model, a height band or a sphere; one stage or a sequence with panels opening in turn. Pair with Plotter Vision or Sketch Hatching. `<name>_peel.stl` |
| **Shape Fusion** 1.0 | Mesh → mesh | new | Transformations between different shapes, no matching vertices needed: Morph a model into another model, itself (turned, moved, repeated around its axis) or a built-in torus, sphere, block or column; Fuse them with a smooth fillet, Carve one out of the other or Intersect them. Both are signed-distance volumes on one grid (libigl), so holes open and pieces join; the change can sweep across the model as a soft front, or stay in a band or a sphere; one stage or a sequence whose ends are the two shapes themselves. Pair with Contour Lines. `<name>_fusion.stl` |
| **Dual Fusion** 1.1 | Mesh → mesh | new | Two models fused into one sculpture: the second normalised to the first's height with a Size ratio, then Convergence (they glide together, bridge and melt into one hybrid, face-to-face pairs turning to the viewer), Emergence (one pushes through the other, a wall or the floor under a stretched membrane that can tear), Split with seam (halves of each, a carved groove, a raised suture or pulled apart), Interleaved strata (slabs of each, graded), Liquid bridge (sagging filaments that reach out and join), Disintegration (a front crumbles the first into drifting cubes or shards, revealing the second), Motion echo (the passage from one to the other frozen in fused moments), Cellular patchwork (Voronoi cells of each, grouted, exploded) or Chrysalis shell (the second as a cocoon round the first that cracks into plates or opens into a lattice). Each model is a signed-distance field sampled once and moved by pose, so sequences keep their detail. Pair with Contour Lines, or Plotter Vision for strands, fragments and cells. `<name>_dual.stl` |
| **Ribbon Wrap** 1.0.1 | Mesh → mesh | new | Wraps a model in a ribbon of silk, satin, velvet, cotton or gauze: a spiral bandage about an axis (full cover to gaps between turns, passes crossing in X's), parcel bands (meridians, rings, seeded planes) or a loose drape walking round the form. The ribbon rides the outer skin, bridges hollows with Tension and stacks in layers where it crosses itself; its start and end tails fall outside the form (Lift, Gravity, Sway, Twist, a corkscrew Curl), rest on the floor and end cut, tapered or frayed. Threads, weave, ripples and pillowed edges are geometry; optional Blender cloth settle. Pair with Sketch Hatching. `<name>_ribbon.stl` |
| **Reaction-Diffusion Growth** 1.0 | Mesh → mesh | new | Grows a Gray-Scott reaction-diffusion pattern over the surface itself (coral ridges, fingerprint channels, a maze, dividing cells, a honeycomb of pits, pebbles, lichen) and raises or engraves it as relief along the rest normals. Wavelength in % of the height on a mesh fitted to it, so the scale holds across models and densities; channels can wrap around the model or run up it, a second pattern can take over up the height, and the pattern stops at a natural edge outside a band or sphere. One stage or a sequence of moments of one simulation, scattered or creeping from the crown, face or base. Pair with Sketch Hatching or Contour Lines. `<name>_growth.stl` |
| **Mesh Shatter** 4.1 | Mesh → mesh | Mesh shatter v3 | Breaks the surface into shards along its creases and blows them apart (seeded), optionally tied to a central hub by stems or a branching tree. `<name>_shattered_25pcs.obj` |
| **Disintegrate** 1.2.0 | Mesh → mesh | new | Progressively subdivides a model and pushes every triangle corner on its own until the surface comes apart into loose triangles (formerly Mesh Morph; `mesh-morph` still works). Seeded, directional controls, final or combined progression, optional stage files. `<name>_disintegrate_progression_2steps.stl` |
| **Twist** 1.1 | Mesh → mesh | new | Wrings a model: an undulating torsion about its up axis, an S-sway, a (spiral) ripple; one stage or a sequence from intact to full, each stage saved in place for Contour Lines. No Blender needed. `<name>_twist.stl` |
| **Surface Stripes** 0.3.0 | Mesh → mesh | new (Knöppel et al. 2015) | Flowing surface bands, fused to the body or exported as closed ribbons alone (off by default). Plotter broad and Plotter dense presets, measured skin coverage, spacing, width, thickness, rotation, crossing families and seed. Bundled Geometry Central/Eigen helper. Draw with Plotter Vision (Features) or Hatch Maker. `<name>_stripes.stl` |
| **Compress** 0.1.1 | Mesh → mesh | new | Compresses a model in one step. Free: two press plates (tilted for a shear press, or onto the floor), a tube tightening around an axis, or pressure from every side. Into a shape: a cube, sphere, cylinder, cone, pyramid, prism, octahedron, icosahedron or dodecahedron mould (any aspect ratio) closes on it, or the model morphs onto the shape with its features in relief. Physical modes are a quasi-static projective-dynamics solve on a near-uniform copy (elastic or plastic skin, bending stiffness, internal pressure that keeps or gives up the volume, friction, approximate self-collision, seeded imperfections) whose motion carries the full-detail model. Pair with Contour Lines or Plotter Vision. `<name>_compress.stl` |
| **Developable Surfaces** 0.1.1 | Mesh → mesh | Stein, Grinspun & Crane (2018) | Coarse-to-fine developability optimisation; field-aligned remeshing with checked coarsening fallback, fixed open boundaries and eight presets from faithful to abstract. `<name>_developable.stl` (also OBJ/PLY). |
| **Dilate** 0.2.1 | Mesh → mesh | new | Pressure-driven expansion with elastic stretching and bending resistance, per-part volume targets, adjustable softness, roundness and relief, seeded broad lobes, global or feathered local influence, and base/boundary anchors. Open meshes keep their openings and use outward surface swelling with a warning. Triangle contact checks and backtracking limit new crossings. One signed `<name>_dilate.stl` (also OBJ/PLY); pair with Contour Lines or Plotter Vision. |
| **Flow Warp** 1.0 | Mesh → mesh | new | Pulls a model through turbulent currents. Curl-noise eddies, a vortex and a streaming pull carry every vertex along one smooth field (Runge-Kutta), so the surface folds without tearing. Base anchor; whole model, a height band or a sphere; one stage or a sequence on the same trajectories. Pair with Contour Lines. `<name>_flow.stl` |
| **Melt** 1.1 | Mesh → mesh | new | Melts a model like ice cream or molten metal: softening, sag, a pool at its base, drips and rivulets, up to dissolving; generic or head-aware; one stage or a sequence whose drips grow in place. Runs in the installed Blender (4.2+), in the background. `<name>_melt.stl` |
| **Voxelizer** 2.0 | Mesh → mesh | Voxelizer tool v1 | Rebuilds a model from cubes, spheres or cylinders, as a shell or filled. `<name>_vox.stl` |

Mesh tools work in the model's own units and can save STL, OBJ or PLY. SVG tools work in millimetres whatever units
the file uses, and keep layers, ids, styles and transforms.

## Form Replicator

Choose a figurative model or an abstract shape, then a preset and **Preview**. The twelve layouts include 2D and
3D crosses and stars, a clock, petal rosettes, sea urchins, sunflower spirals, helices and three spatial wreaths:
toroidal, trefoil and Möbius. Copies can point outward, inward, along a curve or along a surface normal, or stay
upright. Aim their **Model up** or **Model front**, place their centre or base on the layout, and adjust size,
stretch, taper and progressive roll. Seeded irregularity and thinning add variation reproducibly.

Touching and overlapping copies are **always boolean-unioned**; gaps can remain as separate closed components.
The tool preserves source units and uses the shared source frame, mesh previews and signed STL / OBJ / PLY
exporters. Preview reduces source detail but keeps the full arrangement. Run uses **Source detail** (12,000 faces
by default; 0 keeps the original). Open-source repair, when needed, is reported because it can soften detail.

For the plotter, connect **Mesh input → Form Replicator → Plotter Vision / Contour Lines / Sketch Hatching →
Overlap Cleaner → Save** in Workflows. Front-plane layouts look especially clear in an orthographic front view;
an oblique view reveals the holes and crossings of spatial forms. Presets, parameters and mesh formats also work
through the generated CLI:

```powershell
atlas-toolkit run form-replicator model.stl --preset "Radiant Star" --out-dir output
atlas-toolkit run form-replicator model.stl --preset "Sea Urchin" --count 72 --seed 42 --out-dir output
atlas-toolkit run form-replicator model.obj --preset "Endless Knot" --format .ply --out-dir output
```

Distances are percentages of the source height **before** Copy size / Stretch. Lower **Arm step** to join copies
along rays; adjust **Radius**, **Copy size** and **Rows** to balance overlaps and negative space on curves.
The working face limit refuses oversized arrays before building them. See [the detailed guide](FORM_REPLICATOR.md).

## Disintegrate

Formerly **Mesh Morph** (renamed in 1.17.0; the old id `mesh-morph` still works on the command line).

Import a mesh, set **Subdivision steps** and **Strength**, then **Preview**. Stage 0 is the original; every step
splits each triangle into four and independently moves its corners. The result is open surface fragments.
The Input, Stage and Progression tabs let you inspect the transformation; Preview uses the same geometry as Run.
Large previews sample intact triangles (up to 80,000 faces per view); exported meshes retain every face.

**Strength in** chooses model units or a percentage of the original bounding-box diagonal. At stage i the maximum
displacement is strength × i^growth: growth 0 is constant, 1 is linear, 2 is quadratic.
**Direction** can be random, along each triangle's normal, or radial from the original bounding-box centre.
**XYZ influence** scales displacement per axis without renormalizing; zero locks an axis. **Seed** makes runs repeatable.

**Primary output** saves all stages arranged along X/Y/Z, or just the final stage in the original coordinate frame.
The **Gap** clears the actual bounds of neighbouring stages. **Also save every stage** adds signed files for stage 0
through the final stage, without layout offsets, in a sibling stages folder (numbered when one already exists).
STL, OBJ and PLY are available. Send any saved mesh to **Hatch Maker** to make plotter SVGs.

The **Gentle** preset uses two steps and 1% strength. **Long progression** uses five steps (six stages), 1.5 model
units and linear growth. **Strong** uses three steps and 3% strength with growth 1.5. All stages together must fit
**2,000,000 faces**: 100,000 input faces support one step (500,000 total), while two would need 2,100,000. With
**Simplify to fit** (on by default) a denser model is simplified just enough to fit, before subdivision: about 95,000
faces for two steps, 23,500 for three. Stage 0 is then that lighter copy, and the report says so. Off, the tool stops
before subdivision and reports the largest supported step count.

```bat
atlas-toolkit run mesh-disintegrate model.stl --steps 3 --strength 1 --units percent --seed 42
atlas-toolkit run mesh-disintegrate model.obj --layout final --direction normal --separate --format .ply
```

## Aim: where a drawing's view is set

Every Mesh → SVG tool (Plotter Vision, Hatch Maker, Contour Lines, Sketch Hatching, Stipple, FlowRep Sketch) opens
on its **Aim** tab, marked with a crosshair. Aim is the one place the drawing's view is set: the paper's drawing
area is framed, and what is in the frame is what Preview and Draw make. The model shows as a simplified view, as
the strip under the tabs says (a light trace of a copy of at most 20 000 faces, its outline and creases, hidden lines removed when you stop), so it turns smoothly whatever
its size, on any display scaling. The copy is made once per file: a new Up, Front or turn only places it again. The real drawing comes from **Preview** or **Draw**, in the Drawing tab.

The **Input** tab beside it is for looking the model over: it turns to the side you are aiming at when you open
it, and its toolbar says *Inspect only · view set in Aim*; orbiting it changes nothing (click the note to go
back to Aim). The Camera settings show Aim's numbers, to read or fine-tune. In Workflows, **Aim in tool…** opens
the same tab with the step's input and settings, and **Back to workflow** brings the view back.

**Each file has its own Aim.** With several files in the list, the Aim tab and the Camera settings show the selected
file's view, and aiming it moves no other file. **Draw** writes each file with its own view. A file you add starts
from the selected file's view (so the stages of a sequence start alike), or from the view it had when you last aimed
it in this tool. To share a view, right-click a file: **Use its Aim for every file** (or for the selected files).
The same holds for every per-file setting: a model's Up, Front and Extra turn, Plane Cut's and Mirror's plane, a
painted area. Their tooltips say *Each file in the list keeps its own value*.

Every Aim tab is driven the same way:

| Do | To |
|---|---|
| drag | orbit (Tilt θ, Turn ψ); hold Ctrl to snap both to 15° |
| Shift-drag or right-drag | move the look-at point |
| drag the **ring** round the frame | roll the model like a clock hand (Ctrl snaps to 15°) |
| `Q` / `E` | roll 5° anticlockwise / clockwise (with Shift: 1°) |
| `0` or click the **dial** (top right) | set the model upright again (Roll 0) |
| wheel / Ctrl+wheel | distance / field of view |
| `←` `→` / Shift+`↑` `↓` | turn / tilt by 5° (`↑` `↓` alone: distance) |
| `1` `2` `3` `4` `5` | front, side, back, other side, top |
| `F` or double-click | fit: the model's picture centred and as large as the frame allows (a stage set: its whole box) |
| `A` or **Always fit** | fit after every move, so the model stays framed while you orbit; `A` again, Shift-drag or the wheel goes back to framing by hand |
| `P` or **Pause lines** | stop drawing the black lines after each move: aim over the trace as long as you like, then `P` again (**Resume lines**) draws them once, for the view you landed on |
| `R` | the start view, upright |

**Roll** turns the model about the line of sight, through the look-at point, so it leans on the paper like a clock
hand; clockwise is positive. It turns the model, not the paper: what the tool keeps level stays level, so Contour
Lines' slices stay horizontal across a leaning head, and a light set on the model (Sketch Hatching, Stipple) turns
with it while a camera light stays put. The dial in the corner always shows where the model's top points. Roll is
a camera setting like the others (in the Camera section, kept per file, never in presets).

Always fit and Pause lines are ways of aiming, not settings: the camera they leave is what Draw uses (a paused view
still goes into the settings), and both are off whenever the tab opens. Pause lines helps most on heavy models,
where the black lines take a few seconds after every stop. The Hatch Maker's camera is the same one, always orthographic (the distance sets the size); its Roll
keeps the hatching level as the model turns.

## Pens: how a drawing with several pens is saved

Six drawing tools can draw with more than one pen: a wider pen for outlines, a dashed or grey one for hidden lines,
a pen per depth, per hatching direction or per stereo eye.

| Tool | Its pens |
|---|---|
| Hatch Maker | hatching, outlines, creases (each with its own width) |
| Plotter Vision | lines, outline, hidden (dashed), near / middle / far (far optionally dashed), red and blue for stereo |
| Sketch Hatching | fine (hatching, details) and bold (outline, contours) |
| Stipple | dots and, with an outline, the outline |
| FlowRep Sketch | features, flowlines, silhouette and hidden curves (dashed, grey) |
| Photo Hatching | hatching (or a pen per direction), depth contours, outlines |

Each of them has the same setting in its **Pens** section, **Save pens as**, shown once the settings give more than
one pen:

- **A layer per pen** (the default): one Inkscape layer per pen, numbered in plotting order (`1 hatching`,
  `2 silhouettes`, …), each with its own width and colour. Plotter software that works by layer (the AxiDraw
  extension's layer mode, vpype) can plot them one at a time, with a pen change between.
- **A group per pen, one layer**: a single layer (`1 drawing`) holding a group per pen, with the same widths and
  colours. The pens stay apart for selecting and editing, and plot in one pass with one pen.
- **A file per pen**: the whole drawing, as layers, under the usual name, and beside it each pen alone in a file of
  its own on the same sheet: `head_sketch-1-fine.svg`, `head_sketch-2-bold.svg`. Every file is signed and carries the
  settings, so they line up when plotted one after the other. With a single pen only the drawing is written. In a
  workflow the drawing goes on to the next step and the pen files are kept beside it.
- **All on one pen**: every stroke in one layer, at the first pen's width, ordered together when *Order strokes to
  cut travel* is on (so pen-up travel can drop further).

Dashes are drawn strokes, never an SVG dash style: plotters draw a dash style as a solid line, and a dashed pen keeps
its dashes when it shares one pen with the rest. The preview and the report show the pens as they are saved. Tools
with a single pen (Contour Lines) have no such setting, and the SVG post-processing tools keep the layers of the file
they are given. Hatch Maker's former *Everything on one pen* is now *All on one pen*; older settings, presets and
workflows carry over.

## Plotter Vision

The **Aim** tab is plotter.vision inside the toolkit. The paper's drawing area is framed: the camera looks
through it, so what is in the frame is what Draw writes, cut at the frame in mm.

| Do | To |
|---|---|
| drag | orbit (θ, ψ) |
| Shift-drag or right-drag | move the look-at point |
| the ring, `Q` / `E`, `0` | roll the model, set it upright (as in every Aim tab, above) |
| wheel / Ctrl+wheel | distance / field of view |
| `1` `2` `3` `4` `5` | front, side, back, other side, top |
| `F` or double-click | fit the model in the frame (`A`: after every move) |
| `P` or **Pause lines** | no hidden lines after a move until `P` again |
| `R` | plotter.vision's start view |
| `X` or **Exact lines** | the exact drawing instead of the simplified view (and back) |
| `T` | red-blue stereo (with Exact lines) |

Aim shows the simplified view by default (the Sketch preset's look), quick on any model. **Exact lines** draws what
Draw will write, live, as plotter.vision did, with your edge, decimation, depth and stereo settings: it can be slow
on big models, and it is never saved, so the page always opens on the trace. While you move, the candidate edges
show in the accent colour (when there are too many to keep up with your hand, the outline and an even share of the
rest, and the read-out says how many); when you stop, hidden lines are removed and the drawing fills in from the
middle, while the window keeps answering. Letting go writes the camera into the settings, so presets keep it and Draw uses
it. It draws the same lines as plotter.vision (checked against its own JavaScript on a reference scene), but hides
them exactly. Lines inside other solids, faces crossing the window edge or the near plane, and tiny faces no longer
leak hidden lines, and no edge is drawn twice.

## 3D drawings and distortions: Contour Lines, Sketch Hatching, Stipple, Twist, Melt

The tools of the Blender pieces in `projects/blender3d_project` (the melting and twisting heads, the Augustus sketch,
Digital divide's sphere), for any model. `docs/PARAMETERS_3D.md` ranks their settings by how much they change the
drawing and gives the recipes that reproduce the pieces.

- **Aim** (Contour Lines, Sketch Hatching, Stipple): the camera is Plotter Vision's, and so is its live view, the
  **Aim** tab (drag, wheel, `1`-`5`, `F`; see [Aim](#aim-where-a-drawings-view-is-set)). The model shows as its
  outline and creases; Preview draws the real thing.
- **Up and Front** say how a model stands (Auto: Z-up STL, Y-up OBJ, a statue stored lying down stands up, as in
  the Atlas gallery); **Extra turn** lays it down or tilts it. Lengths are % of the model's height and frequencies
  are waves over its height, so settings carry over between models.
- **Sequences:** Twist, Flow Warp, Porous Forms, Surface Peel, Shape Fusion, Reaction-Diffusion Growth and Melt make 1-8 stages from intact to the amount you set, saved in
  `<name>_twist_stages/` (or `_melt_stages/`) with a `stages.json`. Add the stage files to Contour Lines (or
  Sketch Hatching, Stipple): a stage set gets one frame, so the plates share scale, position and slice heights and
  read as one motion. Disintegrate's stage folders work too.
- **Compress** presets were tuned through Contour Lines and Plotter Vision on the v17 head and David:
  **Hydraulic Press** (default) barrels clay between plates, **Face on Glass** prints the face flat (best in Plotter
  Vision), **Crumpled Foil** crushes from every side into facets, **Cubed**, **Head Ball** and **Gem Cast** close a
  mould to 80-85% so the face survives, and the **Relief** presets morph onto a solid with the features raised.
  Flat horizontal faces of a mould leave a few slice islands in Contour Lines; turn the view or use Plotter Vision.
- **Dilate** makes one inflated model. Inflation is requested added volume (80% means 1.8×) for a whole closed
  part; local influence and anchors reduce participation. Around an axis leaves the axial coordinate fixed.
  Softness relaxes the elastic skin, Roundness broadens curves, Keep detail retains relief, and Broad lobes varies
  pressure smoothly at the seeded spatial scale. Keep base fixes the lowest 2% of the height and fades over the
  next 5%; Keep open boundary fixes openings. Quality sets simulation density; Output face limit is shared by
  all parts. Zero inflation leaves geometry unchanged. Preview and dry-run write no output.
  **Sculptural Swell** is the balanced default, **Rotund Bronze** widens upright figures with the base held
  ([Botero reference](https://www.nevadaart.org/art/exhibitions/the-baroque-world-of-fernando-botero/)),
  **Flowing Goddess** adds flowing localized volumes ([Miriam Lenk reference](https://miriamlenk.de/en/texte/)),
  **Balloon** gives taut fullness, **Inflated Clownfish** swells a central sphere (position it to spare fins and
  tail), and **Local Bulge** focuses the effect toward the front. Adjust the band or sphere to your model.
  Open or unreliable-volume parts keep their openings and swell along their oriented surface using an
  area-equivalent displacement; their enclosed volume is not reported. Contact checks are discrete safeguards,
  not continuous collision detection. Existing intersections are reported, not repaired. Anchors, contact or
  convergence can limit inflation; the report shows the achieved result. Workflows can connect Dilate directly
  to Contour Lines or Plotter Vision, then to SVG cleanup and Save.

  ```bat
  atlas-toolkit describe mesh-dilate
  atlas-toolkit run mesh-dilate model.stl --preset "Rotund Bronze" --out-dir output
  atlas-toolkit run mesh-dilate model.stl --inflation 120 --influence sphere --sphere-radius 25 --format obj
  ```

- **Flow Warp** carries the model through a turbulent current, a vortex or a streaming pull. Its presets were tuned
  through Contour Lines' default camera on the v17 head: **Vortex Portrait** puts a whirlpool on the face, **Breaking
  Wave** rolls the crown back, and **Current sequence** gives four plates along one flow.
- **Porous Forms** samples the model as a signed-distance volume (Resolution samples along its longest side; walls
  need three, so 256 resolves walls down to ~1.2% of the height) and fills it with a periodic pattern. Its presets
  were checked through Sketch Hatching's default camera on the v17 head: **Porous Marble** (a gyroid over a solid
  core), **Exposed Labyrinth**, **Open Skull** (the face kept solid), **Solid to Cellular** (four stages opening
  from the top down), **Trabecular Bone**, **Cellular Foam** and **Diamond Lattice**. Keep cells at 10-20% of the
  height: smaller ones turn a bust into texture on paper. The output is closed; thin parts the pattern cuts off stay
  as loose pieces unless Loose pieces says otherwise.
- **Surface Peel** cuts the surface into panels and bends each away from the body about its root. Draw it with
  Plotter Vision at a 20-30° flat angle (panel rims, curls and overlaps, no mesh noise) or Sketch Hatching. Its
  presets were checked through Plotter Vision on the v17 head: **Marble Blossom** (two rows of petals opening from
  the crown), **Opening Mask** (rings of petals peeling back from the nose, the face still legible; look from the
  front), **Rose of Heads** (three nested layers), **Armored Scales**, **Shedding Crown**, **Unfurling Shell**
  (strips wound into scrolls round an intact core) and **Blossom sequence**. Curled panels can pass through their
  neighbours: no collisions are solved. Shell → Solidify with Blender uses its Complex Solidify (Blender 4.2+).
- **Shape Fusion** puts a target in the model's frame (another model: same height on the same base, same size, or
  its own placement; the model itself; or a built-in shape as tall as the model), then Morphs, Fuses, Carves or
  Intersects. A second model can come from a workflow's side input. Its presets were checked through Contour Lines
  on the v17 head (David as the other model): **Halfway Hybrid**, **Directional Metamorphosis** (five plates turning
  into the other model from the top down) and **Organic Union** need a target model; **Ring Metamorphosis** (a ring
  opening through the face from the base), **Haloed Bust**, **Janus**, **Three Faces**, **The Kiss** (a copy facing
  the model, fused at the lips), **Bored Through** and **Hewn Crystal** work on any model. Shapes that overlap little
  thin out half way: the run warns, and Offset, Fit or Swell fix it. Air sealed between overlapping shapes is
  filled, so the result is one closed solid.
- **Dual Fusion** works on two models: the input and **Second model** (a file, or a workflow's side port; none
  uses the first one mirrored). Both stand on one base, the second **Size ratio** times as tall, arranged side by
  side, face to face, back to back, stacked or overlaid. Its presets were checked on the v17 head with David, Venus
  with the Discobolus and two kiss sculptures, through Contour Lines (front three-quarter) and Plotter Vision for
  the strands: **First Contact** (five plates: two profiles meet, bridge and turn to you as one head), **Merging
  Twins**, **Face in the Wall**, **Emerging Self**, **Two-Face**, **Split Open**, **Fault Line**, **Interleaved
  Strata** and **Dithered Metamorphosis** (upright slabs, which Contour Lines draws best), **Liquid Metal** and
  **Molten Strands** (four plates of tendrils reaching out and joining), **Dust to Form** and **Shattered
  Ascension** (fragments; draw them with Plotter Vision at a 25° flat angle), **Continuity in Space** and **Spiral
  Echo** (after Boccioni), **Mosaic Hybrid**, **Exploded Mosaic**, **Chrysalis** (a gyroid cocoon) and **Cracked
  Cocoon** (four plates of a shell cracking from the crown). The cocoon always clears the inner model (Clearance),
  whatever the second model's shape. Floor scenes are wide and flat: set Up to
  +Z in the drawing tool. About 15-40 s for two heads at Resolution 256; Preview 4-10 s.
- **Mesh Shatter's hub connectors** run after the explosion and never move a shard. **Connected shards** picks the
  share tied to the hub; the rest float free. **Shared tree** thins each limb by the number of shards it carries, so a
  few **Trunks** branch out across the burst, while **Radial stems** give one stem per shard. A low **Branch split**
  forks early into a wide crown. **Extra branches** spread over each shard like roots gripping a stone. **Deep inside**
  needs a closed model; an open one uses its surface centroid. **Shard thickness** at 0 keeps open shards, which draw
  as thin shells but cannot be printed; above 0 the connected shards and hub are one closed solid and free shards are
  closed pieces beside it. Connectors can pass through a shard that lies in their way: the tool does not steer around
  them, so change **Seed** or the **Hub position** if one lands badly. Review with Plotter Vision at a 25° flat angle.
- **Reaction-Diffusion Growth** simulates on a copy of the surface with about 7 vertices per wavelength (scans that
  are much denser are simplified for the simulation; the relief goes back onto the full model at 10 per wavelength).
  About 30-60 s for the v17 head at the default 5% wavelength; halving the wavelength costs four times as much, and
  Run refuses over 800 000 simulation vertices. Its presets were checked on the v17 head through Sketch Hatching
  (Classic) and Contour Lines: **Coral Ridges**, **Fingerprint Marble** (engraved channels wrapping around the head),
  **Cellular Skin**, **Brain Coral** (deep broad meanders for Contour Lines), **Pitted Mask** (cells cut into the face only),
  **Lichen Crown** (stops above the brow), **Coral to Cells** and **Creeping Coral sequence** (five plates, coral
  spreading from the crown). Keep the wavelength at 4% of the height or more for A3: finer patterns turn to texture.
- **Holes** places cutters as skeletons first (placement, spacing and Acts on need no geometry), then builds only the survivors and takes them all away in one manifold3d boolean: a second or two for a few hundred holes on the v17 head. Every cutter is nudged by 0.01% of the height so that nothing meets exactly (radial tubes through one point). Voids that stay inside the model are kept: they show in Contour Lines' slices, not in a view of the surface. Long holes in random directions nearly always pass near each other, so give them a Minimum wall of 0. An open model is closed first by resampling (Closing resolution). Presets checked through Sketch Hatching (Classic) on the v17 head: **Swiss Cheese**, **Cratered Rind**, **Perforated Mask**, **Woven Block**, **Lantern**, **Drilled Surface**, **Honeycomb Bores**, **Wormholes**, **Wavy Channels**, **Cloud Tunnels** and **Pierced Crown** (bubbles in the upper half only).
- **Ribbon Wrap** works in the distortion frame (height 2): the path comes from rays from outside (the outer skin), the strip is shrink-wrapped along its own normal and tensioned along it only (no sliding, no narrowing), layers are counted on a coarse strip (earlier ribbon points within a cell) and lifted with a ramp, and the fine strip with its threads, weave and ripples takes the coarse one's shape by interpolation. Spiral pitch is measured along the skin's profile, and the wrap stops where a turn would be narrower than the ribbon (no crumpled crown). Tails that touch the body lie flat on it; Curl coils round a spine kept a radius off the skin. **Settle in Blender** sends the coarse strips to the Blender worker's `cloth` operation (wrapped rows pinned by Hold, model and floor as colliders): ~6 s for 40 frames on the v17 head. Horizontal contours run parallel to a spiral's turns, so draw spirals with Sketch Hatching or Plotter Vision; Contour Lines suits bands and drapes. Presets: **Mummy bandage**, **Loose bandage**, **Silk scarf**, **Gift ribbon**, **Velvet straps**.
- **Rods** reuses Holes' placement, profiles, irregularity and spacing (from `tools/mesh_holes`); the spacing counts only the parts of rods outside the model, so through rods that cross inside it are kept. Long rods and cables enlarge the result's bounding box, so a drawing tool that frames the whole mesh shows the model smaller: lower Reach or set the camera by hand. Use the `_rods_tubes` file to draw the rods with another pen. Presets checked through Sketch Hatching (Classic) on the v17 head: **Pin Cushion**, **Skewered**, **Sea Urchin**, **Crown of Thorns**, **Scaffold**, **Organ Pipes**, **Exhausts**, **Hanging Cables**, **Tendrils**, **Hex Pencils** and **Starburst**.
- **Twist** runs in the toolkit. **Melt** runs its Geometry Nodes melt in the installed **Blender** (4.2 or newer;
  5.2 here), started once in the background and kept warm (`blender -b --factory-startup`, no window, no
  venv: Blender brings its own Python). It is found in `%ProgramFiles%\Blender*`, on PATH, from
  `ATLAS_TOOLKIT_BLENDER`, or where **Locate Blender…** on the Melt page points. Cancel stops Blender at once.

```bat
atlas-toolkit run mesh-twist head.stl --preset "Torsion sequence"
atlas-toolkit run mesh-melt head.stl --preset "Dissolution sequence"
atlas-toolkit run contour-lines head_melt_stages/*.stl --preset "Fine detail"
atlas-toolkit run sketch-hatching bust.stl --preset Engraving --rotate 0 90 0 --front=-y
```

(An axis value that starts with a minus needs `=`: `--front=-y`.)

## Photo Hatching and the GPU runtime

The depth models need PyTorch, which is far too large for the app itself (0.5 GB for the CPU build, about 3 GB with
CUDA). They run in a separate Python environment, the **depth environment**, that the tool starts in the background
and keeps warm.

**Installing it.** Open **Setup › Components** and press **Install…** on the Depth environment card. You need no
Python, terminal or source of your own. Before anything is downloaded the installer shows:

- **Graphics card:** what it found (the card, its memory, driver and compute capability).
- **Build:** the PyTorch build it chose, and why.
- **Download, disk space and time:** the download size, the disk space needed and kept, and an estimate of the time.
- **Folder:** where it will install.
- **Readiness:** whether this computer is ready (free space, a writable folder, the download sites reachable).

During the install it shows each stage, one progress bar with the speed and the time left, and the installer's own
output under Details. Cancel removes what was begun. At the end it says what it proved: the PyTorch version and the
device the models run on. **Check** proves it again later, and **Remove** deletes everything it installed.

| This computer has | Build installed |
|---|---|
| An NVIDIA card from the GTX 16 / RTX 20 series on (Turing and newer), driver 580 or newer | CUDA 13.0 |
| An older NVIDIA card (Maxwell, Pascal, Volta), or a newer one with driver 528 to 579 (RTX 50: 580 needed) | CUDA 12.6 |
| An NVIDIA card with no working driver | CPU, with a link to NVIDIA's drivers and **Detect again** |
| No NVIDIA card (AMD, Intel graphics) | CPU: works everywhere, 10 to 30 times slower per drawing |
| A Mac with Apple Silicon | PyTorch for macOS, on the CPU (`ATLAS_DEPTH_DEVICE=mps` tries Apple's GPU, untested) |
| An Intel Mac | None: PyTorch has not been made for Intel Macs since 2024, so **Setup › Components** says so instead of offering Install. Photo Hatching still draws from a depth-map file or a rough depth from the photo's tones |

The card is found with `nvidia-smi`. Without it, Windows' list of display adapters or Linux's PCI devices still tell a
card with a missing driver from no card at all. After installing, PyTorch itself must see the GPU, list its
architecture and compute correctly on it, or the environment is not put in place and the next build is offered.
Every version is pinned in `src/atlas_toolkit/geom/depth_runtime.json`: uv (checked by SHA-256), Python, PyTorch and
the model libraries.

The same from a terminal, a server or over SSH:

```bat
atlas-toolkit components                         :: what is found, the card, the build it would install
atlas-toolkit components install depth           :: shows the plan, asks, installs (--yes, --build cpu, --with-model)
atlas-toolkit components check depth --model dpt-beit-large-512   :: run a model once: device, time, memory
atlas-toolkit components remove depth            :: delete it (--models also deletes the downloaded models)
```

**Where it lives.** The environment is in `ml-runtime` in the per-user app-data folder
(`%LOCALAPPDATA%\AtlasToolkit\ml-runtime` on Windows, `~/Library/Application Support/AtlasToolkit/ml-runtime` on
macOS, `~/.local/share/atlas-toolkit/ml-runtime` on Linux). The installer's own tools, uv and its Python, are in
`ml-runtime-base` beside it. Uninstalling the app leaves both, like your settings: use **Remove** first, or delete the
two folders. The app looks for an environment, in order: the `ATLAS_TOOLKIT_ML_PYTHON` variable or a located one,
`.venv-ml` next to the exe, `.venv-ml` in the source checkout, then that folder. **Locate** points the app at an
environment you made yourself.

From a checkout, developers run the same installer with `scripts/setup_ml.py` (into `.venv-ml`, or `--user` for the
per-user folder):

```bat
.venv\Scripts\python scripts\setup_ml.py                      :: the build that suits this computer, in .venv-ml
.venv\Scripts\python scripts\setup_ml.py --check photo.jpg    :: every model at every detail level, timings and GPU memory
```

Each model's weights (about 1.3 GB) download once, into the Hugging Face cache (`~/.cache/huggingface`, or
`HF_HOME`; in a portable copy, `AtlasToolkit-data/models`), the first time a run uses that model. The installer can fetch the default model in advance. During the
download, the status bar shows how much has arrived, the speed and the time left. The log says where the model goes,
and when it is done that it will not download again. Cancel stops the download and deletes the partial file, so the
next run starts it again. If it fails, the message says how far it got and what to check (the connection, a proxy,
the disk).
Quick previews never start a download: until the model is there, they use the rough depth and say so. Depth is cached
per photo, model and detail in `depth/` in the cache folder, so changing the hatching never runs the model again.

| Model | Licence | On this RTX 5070 Laptop (8 GB), fp16 |
|---|---|---|
| MiDaS 3.1 BEiT-L-512 (default) | MIT | 0.3 s native, 1.5 s at 1024 px, 1.5 GB |
| DPT-Large (the notebooks' model) | Apache 2.0 | 0.2 s native, 0.35 s at 1024 px, 1.5 GB |
| Depth Anything V2 Large | **CC BY-NC 4.0** (non-commercial) | 0.25 s native, 0.4 s at 1024 px, 1.4 GB; by far the most detailed |

Depth detail: **native** (the model's own size), **high** (1024 px; can lose the overall layout), **boost** (layout
from native, fine detail from high; the default). Without the runtime, use a depth-map file (`<name>_depth.png` is
found automatically, 8 or 16 bit, white = near) or the rough depth guessed from tone.

The settings that matter most: **Direction** (around forms = engraving), **Cross-hatch below** and **Crossing
angle** (how soon and how the shadows get crossing layers), **Spacing dark / light** with the pen width (how black the
blacks get), **Paper white above**, **Local contrast**. Presets: Engraving, Pen & ink, Fine etching, Topographic,
Mosaic.

## Using it

The **Guide** in the About window (ⓘ) walks through each part of the app; this section has the details.

- **Project** saves the whole session in one file (see [Projects](#projects)).
- **Home** shows the tools. Drop files on it and it opens the tool that takes them (or asks which).
- **A tool page:**
  - The **input queue** lists the files, each with its status and key numbers. The chevron left of **INPUTS** folds
    it and Report / Log away for a wider preview; a compact picker then selects the file, with its status beside it.
    The choice holds for every tool.
  - **Tick the files to run.** Each file has a tick box, and only ticked files run: untick the ones that are
    already fine to run just the others. The box in the list's header ticks all or none; right-click offers **Tick
    only this file** (or the selected ones), Tick and Untick, and Space ticks or unticks the selected rows. With only
    some ticked, Run counts them out of the whole: **Run · 2 / 5 files**. Unticked files can still be selected and
    previewed. The ticks last for the session; a project does not keep them.
  - The **preview** shows the selected file: Before / After / Cut ink on paper for SVGs, the model in 3D for meshes.
    Wheel zooms, drag pans or orbits, double-click fits. The paper icon in the top bar switches paper and blueprint.
    A 3D view's **Display** menu (the sphere beside the face count) picks a style: Shaded, Shaded with edges, Hidden
    line (edges only where the surface is seen, close to a plotter drawing), Wireframe, See-through, X-ray or
    Points. It can also show smooth shading, back faces in orange (inside-out or open parts), open edges (holes and
    cuts, counted on the full mesh), the bounding box and the floor grid. The choice holds for every tool.
  - The **inspector** on the right has presets, settings (hover any of them for help) and where outputs go.
    Settings are remembered. Pick a preset from the **Presets** drop-down: your own under My presets, then each
    preset pack you have loaded. It opens on "Custom settings" every time. The icons beside it save the current
    settings as a preset of yours, open a menu (save presets to a file, load a preset file or pack, copy a pack
    preset to My presets, delete one of yours) and reset to the defaults. See [Presets](PRESETS.md).
  - **SVG tools** analyse every file again as you change a setting.
  - **Mesh tools** have **Preview**, a dry run of the selected file. **Run** (or Clean, Cut, Draw…) writes every
    file. An output that exists is overwritten, or kept, as Setup says (below); originals are never changed.
  - **Output** says where the files go (next to each input, or in a folder) and what they are called. **File name**
    is the tool's own name (`{name}`, such as *head*_contours) until you type one of yours: `plot`, `{stem}_A3`,
    `{name}_{date}`. Fields: `{name}` the tool's name for the file, `{stem}` the input's name, `{index}` its number in
    the list, `{date}` today (2026-11-26), or a setting's key (`{seed}`). The extension is always the tool's or the
    chosen format's, so `plot.svg` is `plot`. **Save as…** picks the folder and the name at once. One name for several
    files numbers them in the list's order: `plot-1.svg`, `plot-2.svg` (`plot-01` … `plot-12` from ten files on); a
    name with `{name}`, `{stem}` or `{index}` already differs per file. Two inputs that would still meet on one
    file (the same name from two folders into one folder) are numbered too, and an output never lands on an input.
    The line under the name shows what the selected file will be called, or what is wrong with the name (Run
    waits until it is fixed). Setup's rule for files that exist applies to these names as well.
  - **Each file keeps its preview.** Preview one file, then another: both stay, and a preview still running goes
    on while you select or aim another file. A preview shows while its file's settings are the ones it was made
    with; after a change the file says *Outdated*, and going back to those settings (a preset, the same
    value again) shows it again at once. The last four previews of each file are kept.
- **Mesh → SVG tools:** aim in the Aim tab (see [Aim](#aim-where-a-drawings-view-is-set)), then **Preview** or
  **Draw**; presets change the lines, never the view. The Input tab is for looking only.
- **Paper:** every tool that lays a drawing out on paper offers the same sheets: A5 to A1, 30 × 40 and 50 × 70 cm,
  Letter, Tabloid and the 9 × 12, 11 × 14 and 18 × 24 in art pads, and **Custom size**, which shows Width and Height
  with a unit menu (mm or cm; inches in imperial). Width and height are as the sheet stands in portrait: Landscape
  swaps them. **Setup › General › Units** chooses metric or imperial: the menu lists that system's sheets first, each
  with its size in its units, and margins follow. Pen widths and spacings stay in mm. Settings are kept in mm, so a
  preset or project reads the same whatever the units.
- **Home** shows the tools as cards or as a one-line **List**; each section (Workflows, each tool category and its
  subgroups) folds under its header, and **Fold all** folds them together. Saved workflows show by their names.
- **The tool list** groups the tools by category and subgroup, as the README does: click a header to fold or unfold it
  (Mesh → Mesh starts with its six subgroups folded). What you fold is remembered, and opening a tool from elsewhere
  unfolds its group. The list is a **side bar** (`]`: icons only) or a **top bar**, whose categories drop down as panels
  with every subgroup in view: point at another category to switch; the arrow keys, Enter and Esc work too. Switch in
  **Setup › General › Tool list**, with the button at the top of the side bar or the right end of the top bar, or from
  the search box. `[` shows or hides either. The list is on the tools' pages only: Project, Home, Library and
  Activity have the whole width, and on Workflows the step list takes its place.
- **The order of the groups** is yours: **Setup › General › Tool groups** has one order for the **Tools tab** (side
  bar, top bar, Home, the search, Alt+1…9, Send output to, Open with and the Library's Open in…) and one for the
  **Workflows tab** (its step list and Tab's quick add). Drag a group, or select it and use the arrows or Alt+Up /
  Alt+Down. Workflows follow the Tools order while **Same order as the Tools tab** is ticked; **Default order** puts
  the usual one back (Mesh → Mesh, Mesh → SVG, Image → SVG, Image → Mesh, SVG · post-process). It applies at once;
  Reset, export and import include it. `atlas-toolkit list` keeps the usual order, and the README its own, from model
  to plot.
- **Notices:** an amber ⚠ by a tool's name says it can be slow (a small clock in the lists). The ⓘ beside **Preview**
  says how a preview can differ from the final result.
- A tool whose required program (Blender for Melt, the stripes helper) is missing is **faded** in every list, with an amber ⚠ and the reason in its tooltip; its page shows a notice under its name (Locate, Get, Setup guide) and Run waits. In Workflows its step turns amber at once. An optional program only adds a quiet note on the tool's page. The app looks again whenever its window comes back into focus.
- **Activity** lists every run, from a tool, a workflow or the command line, with failed runs and their message.
  Select one: **Show output** opens its folder, **Open with these settings** opens the tool again with the same file
  and settings. **Clear history** empties the list; the files stay.
- **Send output to** (right-click a saved file) chains tools, for example Replicator → Grid Slicer.
- Dropping an SVG made by a tool back on that tool offers to restore the settings it was made with.

**Number fields:** the triangles at the right of a field step its value; hold to repeat, **Shift** for ten times
as far, **Ctrl** for a tenth. The step fits the setting: face counts move in round thousands, small sizes in small
steps. Or click and type: a comma or a point, any number of decimals; it is rounded and kept in range on Enter.

**Tool list:** click a group's header to fold it (a folded group holding the open tool turns cyan); the
buttons above the list fold every group and switch to **icons only**, a narrow rail with the groups split by
lines. The button at the top left of the window (or `[`) hides the list. The Workflows step list works the same
way. All of it is remembered.

**The welcome window** opens with the app: a notice that Atlas is still under development, with **Leave feedback on GitHub**
and **Support on Ko-fi**; the headlines of the latest versions; and tips, three at a time (each start shows the next
three). **Don't show this window at start** turns it off, and **Setup › General › Welcome window** turns it on or off
later. Search for *Welcome window* (or Help on macOS) to open it at any time. It stays away when the app is started to
open something: a file, a tool, a page or a workflow.

**Setup** (the gear, top right, or `Ctrl+,`): the app's own options, saved as they change.

- **General:** the theme and artwork the app opens in (the last one used, dark, light or the system's), the interface
  scale (next start), what opens at start (Home, or the tool or workflow it was closed on), the welcome window, asking before quitting
  during a run, the preview delay, and **New versions**: ask me, check once a day, or never check, with this
  version, when it last checked and **Check now** under it (see [Updates](#updates)).
- **Outputs:** when an output file exists, for tools and workflows alike: **overwrite** without asking (the default),
  **ask** first, or **keep both**: the new file gets the run's date and time, `head_contours_20261103-142530.svg`,
  for random variations and new seeds. Where a tool's outputs go until it has its own choice, how many heavy jobs
  run at once (each in its own worker process: faster batches, more memory; they share the processor's cores and run
  below the window, so the desktop stays responsive), and what happens when a run ends (show the output, flash the
  taskbar, a sound).
- **Components:** the optional components (Blender, the GPU depth runtime), one card each with whether it is found,
  its buttons and **Locate**. **Details** unfolds the tools that use it, why, and how to install it; the cards you
  leave open stay open.
- **Presets:** your presets and the preset packs you have loaded. Load an `.atlaspreset` file, an `.atlaspack`
  pack or a `.zip` holding them (you see what it holds and what it would change first), see whether a pack is
  **Official** (signed by its publisher, unchanged) and who signed it, trust another publisher's key, save your presets to a file, copy a
  pack's preset to yours, rename or delete yours, hide a pack's (Show hidden brings them back), remove a pack. Each
  tool's preset menu has **Manage presets and packs…**, which opens it on that tool. **Get preset packs** opens
  [atlas-toolkit.org/support/presets](https://atlas-toolkit.org/support/presets/), where the free Basic pack gives every
  tool a preset to start from. See [Presets](PRESETS.md).
- **Storage:** where the app keeps its files (Open buttons, the cache's size); clear the cache or the history,
  **export / import** the options, every tool's settings and your own presets as one file (preset packs are not
  included), reset the options.

**About** (ⓘ, top right, or **Guide** and **All tools** in the search box): the toolkit and its version; the
**Guide**, a page for each part of the app (Project, Home, Tools, Workflows, Library, Activity) with what it is for,
first steps, tips and its shortcuts, and a button that goes there; the **Tools**, every tool with its icon, version
and summary, where **Settings** unfolds what the tool takes and writes and a table of its own settings (what each
does, its values and its default; settings many tools share, such as Up, Front, Seed or Paper, are named under it);
the command line, the shortcuts, the changelog, credits, and **Copy diagnostics** for a bug report. **Check for
updates** there asks at any time. Each tab, guide page and settings table is made when it is first shown, so the
window opens at once.

### The Library

The **Library** tab (after Workflows, **Ctrl+4**) keeps the files you work from in one place, in two sections kept
apart: the **Atlas catalogue** of ready-made models (below), and **My assets**, your own 3D models, images, DEMs and
SVG drawings. Every place a file is chosen opens it too: **Library…** beside a tool's inputs (or the link in its empty
queue), the Library icon next to a file setting (Mesh Fusion's target, Dual's second mesh, a reference model),
**Library…** in a workflow's Inputs tab or on a fixed-input step. A picker shows only what its tool takes (a DEM tool
shows your DEMs; the catalogue appears for 3D tools).

- **Adding:** drop files or folders on the Library, or **Add files…** / **Add folder…** (folders are searched with
  their subfolders). Files stay where they are: the Library keeps a link to each, never a copy, and never changes or
  deletes them (the one file it writes is an upright copy you ask for, below). On a tool page, right-click a file › **Add input to Library** or **Add output to Library** (an output
  remembers the tool that made it).
- **Types:** STL, OBJ, PLY, glTF and OFF are 3D models; PNG, JPEG, TIFF, BMP and WebP are images; a TIFF with a
  coordinate reference system (a GeoTIFF) is a **DEM**; SVG files are drawings. The Type field in the details
  changes it when the guess is wrong.
- **Cards and details:** each asset gets a picture made once in the background (a clay render, the picture itself,
  a hillshade, the drawing's lines) and a few numbers: triangles and size, pixels and bit depth, CRS, pixel size and
  elevation range, sheet size and pens. The details give it a name of its own, **tags**, **notes** and a **star**.
  With several chosen, the tags field shows the tags they all have: add or delete one there and it changes for all of
  them; tags only some have are listed below it, **+ all** gives one to all, **× none** takes it from all. A line
  typed in the notes and **Add to their notes** goes after the notes each one has. Name, type and star stay one
  asset's own.
- **Library folders:** All assets holds a tree of folders of your own (the files on disk never move): **New
  folder…** in the rail, or right-click › New folder inside, Rename (F2), Move to, Remove folder from Library….
  Drag cards onto a folder (or right-click › **Move to**) to put them there, drag a folder onto another or onto All
  assets, drop files from disk onto a folder to add them there. Each asset sits in one folder or at the top. A folder
  shows what it and its subfolders hold, and the search finds folder names too. Files you add go into the folder you are viewing; a
  folder from disk asks whether its subfolders become Library folders or every file goes into that one. With a
  folder chosen in the rail and no card chosen, the details are the folder's (its name can be changed there).
- **Removing:** **Remove from Library** in the details (or Del) takes the chosen cards out of the Library. With no
  card chosen and a Library folder chosen in the rail, it becomes **Remove folder from Library…**: after asking (it
  says how many assets and subfolders go with it), the folder, its subfolders and their assets leave the Library,
  and the rail shows the folder that held it. All assets, Favourites, Recently used and Missing are views of the
  Library, never removed: with no card chosen the button is greyed. Picking a row in the rail never chooses a card
  by itself, and a click on the row shown lets the chosen cards go, so the button always means what you see. The
  files on disk never change.
- **The rail's two sections fold:** click **ATLAS CATALOGUE** or **MY ASSETS** to fold or unfold it; the Library
  remembers what was folded.
- **Finding:** the rail has All assets, Favourites, Recently used and Missing; the bar picks a type (All, 3D models,
  Images, DEMs, SVGs). **Search** looks through names, file names, folders, tags, notes and types; `type:dem`,
  `tag:alps` and `ext:stl` narrow it. When the other section has matches too, a link says so ("Also 3 in My assets").
- **Sorting:** the menu above the cards orders them, and the button beside it turns the direction (its words say
  which: Fewest first, Newest first…). The catalogue sorts by its own order, Name, Triangles, Download size, Category
  or Ready first; My assets by Name, Date added, Last used, File modified, File size, Triangles, Resolution (images
  and DEMs, in pixels), Type or Library folder. Names sort as people read them (head 2 before head 10). An asset
  without that number (another type, or not read yet) comes last in either direction and moves into place once it is
  read; equal values go by name. While sorting by a size, a date or resolution, the cards show it. Each section
  remembers its sort. **Recently used** keeps the order you used things in, newest first; a sort picked there is not
  remembered.
- **Search by numbers:** a word made of a field, an operator (`>` `>=` `<` `<=` `=` or `:`) and a value narrows the
  cards. Both sections: `tris` (triangles: `tris>100k`, `tris<1.5m`) and `size` (`size<20mb`; k, m, g, kb, mb, gb).
  My assets also: `px` (megapixels, `px>12`) and the dates `added`, `used` and `modified`: a year, month or day
  (`added>2026-11` is after November, `added:2026-11-28` that day, `used<2026` before 2026), `today`, `yesterday`,
  or a time back (`added>7d` within the last 7 days, `modified<30d` not changed for 30 days; d, w, y). `=` on a
  number means "rounds to" (`tris:2k` finds 1.5k to 2.5k). A word that does not read is searched as plain text.
  They mix with the other words: `bust tris<200k`, `type:mesh added>7d`.
- **View in 3D.** Double-click a 3D model (a catalogue card or one of My assets), press Space, right-click › **View in
  3D…** or use the **View in 3D…** button in its details to open the **Model viewer**, a window of its own beside the
  Library (one per file; several at once); Space again closes it. A catalogue model is fetched or unpacked first. In a file chooser,
  double-click still chooses the file, and Enter and the footer's button keep their action everywhere.
  - **Toolbar:** Front, Back, Left, Right, Top, Bottom and Iso; Fit; perspective or orthographic; the Display menu of
    the tool pages (styles and what is shown); **Quality**; Upright (as the tools see it) or As stored; **Save
    image…**; the keys; the side panel; full screen (F11). An axis gizmo in the corner looks along an axis when
    clicked, and the corner readout says how many triangles are shown, of how many.
  - **Moving around:** drag orbits, right- or middle-drag pans, the wheel zooms, double-click fits. Keys: arrows
    orbit, Shift+arrows pan, + and − zoom, 1 / 3 / 7 front, right and top (Ctrl: the other side), 5 orthographic,
    W the next display style, F fit, Home the default view, Esc leaves full screen.
  - **Quality:** **Draft** (150 000 triangles), **Balanced** (600 000) or **Full**, picked from the model's size so
    a big scan opens fast. Its numbers and a quick preview show first, then the finer level takes its place without
    moving the camera; a level once made comes back at once.
  - **Side panel:** the model (source, file, format, size), its geometry (triangles, vertices, dimensions, diagonal,
    centre, area, volume when closed) and its **health**, checked in the background (by itself up to 2 million
    triangles, with a button above that): open edges, pieces, non-manifold edges, degenerate and flipped faces, in
    words. **Show problems** marks them in the view; **Open in Repair Mesh** hands the file to that tool.
- **A 3D model that shows poorly:** a model's picture is a clay render from the front, a little to the side and above,
  turned upright as the tools' Auto turns it. When that reads badly, the details of one 3D model have two buttons
  (also in the card's right-click menu):
  - **Adjust preview…** opens the model to orbit (drag; the wheel zooms, double-click fits), with the card's picture
    beside it made from that view. **Frame the main piece** fits the picture to the model's real pieces, leaving out
    loose crumbs (pieces with under 5% of the largest one's faces), so a scan with stray specks is not drawn tiny.
    **Default view** goes back. **Use this view** keeps it for that asset and the picture is remade.
  - **Stand upright…** turns a model stored lying down, upside down or facing away into Atlas's frame, the one every
    catalogue model ships in and every 3D tool works in: **Z up, the front toward −Y**. It starts where the tools' Auto
    would (the file's own frame, else the guess from its format and shape). Pick which way is **up** in the file and
    which side is its **front**, turn it in steps about the canonical axes (**Spin** about up, **Tip** forward or back,
    **Roll** sideways; 90°, 15°, 5° or 1°), or **Stand on its base**, which finds the largest flat underside (a
    plinth, a neck cut) and makes it face straight down. **Look from** Front, Side, Top or ¾ checks it; the Front
    view shows the side that will face you. **Save upright copy** writes `<name>_upright` beside the original (STL,
    OBJ and PLY keep their format and polygons; glTF and OFF become PLY), turned, centred over the origin, its base
    on the floor at Z = 0, in the same units, and marked as already in Atlas's frame, so every tool's Auto takes it
    as it is. When the folder cannot be written, it asks for another. **The original is never changed**: it stays
    as the backup. The asset keeps its name and uses the copy from then on, and so do the open tools, the workflow
    and the project. **Use the original** (a link in the copy's details) goes back to it; the copy stays on disk.
- **Missing files:** a file that moved or was deleted is flagged with a warning badge and listed under **Missing**;
  one on a drive that is not connected is **Offline**. **Locate…** points to it, and the others that moved with it
  are found too; **Find missing…** searches a folder for all of them. Tools and the workflow that use those files
  follow the new place. A missing file is never used until it is found.
- **Open in…** hands the chosen files to a tool that takes them (those made for their type first) or adds them to the
  workflow's files. Setup › Storage › **Library** shows how many assets there are and clears their pictures.

### The model catalogue

No model at hand? The Library's **Atlas catalogue** has ready-made ones to try every 3D tool with: pick a category
under ATLAS CATALOGUE in the Library tab, or open the Library from a 3D tool's inputs, a mesh file setting or a 3D
workflow.

- **Categories** on the left: Light & quick, Natural heads, Busts & heads, Statues & figures, Animals, Hands,
  faces & masks, Natural history, Objects & test classics, Shapes & forms; also All models and Recently used. **Light & quick** has
  heads, busts and statues of 15,000 to 50,000 triangles, all in the app: the place to start, since every tool runs on
  them in seconds (the same works at full detail are in their own categories). **Natural heads** has realistic,
  modern-looking heads: a sculpted head, forensic facial reconstructions and portrait busts. **Search** finds names, artists and
  tags; **Show** picks **All**, **In the app** (ready at once), **To download** (fetched on first use) or **Local**
  (already in your catalogue folder). The slider sizes the cards.
- **The cards** say how many triangles a model has and what using it takes: *in the app* (ready at once), a download
  size, or *on this computer*.
- **The right side** shows the chosen model's picture, large, with who made it, when, who scanned it, its licence
  and a link to its source.
- **Use model** in a picker (or a double-click) gets it ready and adds it, like a file you dropped; on the Library
  tab, **Open in…** gets it ready and opens it in a tool. Ctrl or Shift picks several
  for a tool's queue or a workflow's run. Downloads show on their cards, can be stopped, and say plainly when there is
  no connection. **Download** fetches a model for later; **Remove from this computer** deletes a downloaded one.
- **Where they go:** `Documents/Atlas Toolkit/Catalogue/<category>/<name>.ply`, each with a `.txt` of its credits.
  Tools write their outputs beside them unless you chose an output folder. Setup › Storage › **Model catalogue**
  changes the folder, opens it, and removes the downloaded models (outputs stay). In portable mode the folder is
  `AtlasToolkit-data/catalogue`.
- **Licences:** every model is free to use, share and change: public domain (CC0) or Creative Commons Attribution
  (CC BY, CC BY-SA 4.0). Attribution licences ask you to credit the author when you publish what you make; the
  `.txt` beside each model says how. The full list is in `licenses/catalogue-models.txt`.
- About 130 models, chosen for drawing and sculpting: solid, readable forms, nothing mostly made of thin wires or
  bones. The simple shapes (sphere, cube, Platonic solids, cylinder, cone, torus…) and a few favourites (David's head,
  the Venus de Milo bust, Nefertiti, Spot, the Utah teapot…) and all of Light & quick come with the app; the rest
  (about 310 MB in all)
  download one at a time, only when you use them.

### Updates

On its first start the app asks, once, in a strip under the top bar: *Hear about new versions?*
- **Check once a day:** once a day it asks atlas-toolkit.org for the latest public version number (GitHub's latest
  release if the site does not answer). The request carries no identifier, no version and nothing about you or your
  files; the comparison happens on your computer.
- When a newer version is out, the strip says so: **Download** opens the download page, **What's new** the release
  notes, **Skip this version** stops offering that one (a later one is offered), and **×** hides it until the next start.
- **No thanks:** it never checks. Setup › General › New versions changes the answer at any time.
- **Check now** (Setup › General › Updates, or **Check for updates** in About) asks at once, whatever the schedule,
  and says what it found: the latest version, a newer one (offered even if you skipped it), or no connection.

The app never downloads or installs anything by itself. Packagers and managed computers can turn checking off for
everyone with the environment variable `ATLAS_TOOLKIT_NO_UPDATE_CHECK=1`.

**Keyboard:**

| Key | Action |
|---|---|
| `/` or `Ctrl+K` | Search tools and actions |
| `Ctrl+S` / `Ctrl+Shift+S` | Save the project / save it as |
| `Ctrl+Shift+O` | Open a project |
| `Ctrl+O` | Add files |
| `Ctrl+Enter` | Run |
| `Esc` | Cancel |
| `[` | Show or hide the tool list (on Workflows, the step list) |
| `]` | Tool list: icons only or names |
| `Ctrl+L` | Log |
| `Ctrl+,` | Setup |
| `Alt+1…9` | Tools |

## Projects

A **project** (`.atlasproject`) saves the whole session in one file: the tools you are using with their files, their
settings, each file's own view and the output settings, and its workflows with their files. The files themselves
are not copied: the project says where they are. The **Project** tab (left of Home) has New, Open…, Save, Save as…,
Back-ups…, the recent projects (pin the ones you keep coming back to), what the project holds, its files, its author and notes.

- **Ctrl+S** saves the project, **Ctrl+Shift+S** saves it as, **Ctrl+Shift+O** opens one. The title shows the
  project's name, with `*` while there are changes to save.
- Opening a project replaces the session: tools it does not use lose their files, and its workflows open, each in
  its own tab. A tool joins the project when you use it (files, or a changed setting or Output), never by being
  opened, and leaves when its list is empty and its settings are back. A workflow belongs to it once it has a step
  or a file. In **In this project**, double-click a tool or a workflow to open it; right-click › **Remove from
  project…**, the trash button or Del takes it out (a workflow always after asking).
- Each save keeps the version before it (the last ten): **Back-ups…** opens one as a copy. If the app does not close
  properly, the next start offers to recover the unsaved session.
- **Files that moved or are missing.** A project keeps each file's full path and its path from the project's folder,
  so a folder moved or copied with its project opens as it is. Files still not found are listed: **Locate…** one and
  the others that moved with it are found too, or **Search a folder…** for all of them. A file still missing stays in
  the list as **Missing** and is not run (Run says so), and a file setting that names a missing file keeps Run off
  until it is chosen again. Right-click › Locate… finds it later, as does the Project tab.

[Projects](PROJECTS.md) has the details and the file format.

## Workflows

The **Workflows** tab (Ctrl+3) chains tools into one pipeline, as in the QGIS model designer. For example:
Mesh input → Mesh Shatter → Hatch Maker (Contours) → Overlap Cleaner (Whole duplicates) → Save.

- **Several workflows.** The slim strip of tabs above the workflow's name holds every workflow of the project:
  click one to show it (Ctrl+PgUp / Ctrl+PgDn), **+** or **New** (Ctrl+N) adds an empty one, **Open…** adds a saved
  one (or shows it, when it is open already), drag a tab to reorder them. Right-click a tab to rename, duplicate,
  save it in the library or remove it from the project; **×** removes it too, asking first when it has steps or
  files (the files and its library file stay where they are). Each keeps its own steps, files, undo and results.
  One workflow runs at a time, but you can show and edit the others meanwhile: its tab shows a dot while it runs.
  With two or more, the arrows beside the strip step to the previous and next workflow, and the list button with
  their number (Ctrl+Shift+W) shows them all, the one shown ticked, with a filter above eight. Long names are
  shortened on their tabs (whole in the tip), and a crowded strip scrolls to the one shown.
- **Build.** Add steps from the list on the left: drag them, or double-click to add one next to the selected step,
  already connected. Drag from a step's output dot to another step's input to connect them. Tab adds a step at the
  cursor. One output can feed several steps. A tool's file settings (Shape Cutter's shape, Photo Hatching's depth)
  are extra input dots another step can feed.
- **Tick the files to run.** The Inputs list has a tick box for each file, as on a tool page: only ticked files run,
  and Run shows **2 / 5 files** when only some are. Each workflow keeps its own ticks while the app is open.
- **Turn steps off, or bypass them,** to run only part of a workflow. Each card has a tick box (or press **M**):
  a step that is off does not run, and neither does anything after it, through its main input or a side input
  (those cards fade and say *skipped*). Turn a Save off to leave one file out, or right-click a step › **Only the
  Saves after this step** to run one branch; **Turn everything on** brings them all back. **Bypass** (right-click
  or **B**, tool steps only) skips the step and hands its input to the steps after it: leave out a Remesh, a
  Repair or an Overlap Cleaner and run the rest. It works when what follows takes that file, so a mesh → mesh or
  SVG → SVG step can always be bypassed, and a drawing step (mesh → SVG) only straight into a Save (which then
  writes the mesh); otherwise Bypass is greyed out and says why. A bypassed step's side inputs are not used, and the
  file names leave its part out, so a run with a bypass never overwrites the full run's files. Preview and Aim in
  tool… still work on a step that is off or bypassed (it counts as on for them). Check and the run report say how
  many steps are off or bypassed. A workflow with a step off or bypassed is saved in a format older versions refuse,
  so they never run what you turned off.
- **Each file keeps its own settings.** A step that works on the files of a run shows them as the selected file
  (Inputs tab) has them. Its view settings (Aim, Up / Front, plane, painted area) are always that file's own, so
  every model gets its own framing; right-click any other setting's name › **This file only** to give that file its
  own value too. Its own settings are marked; **Back to the step's value** and **Use this value for every file**
  undo or share them. A new file starts from the step's settings. They are kept with the session (the draft and
  projects), not in the saved `.atlasflow`.
- **Set up each step** with the same presets and settings as on the tool's page. **Aim in tool…** opens the step's
  input in the tool's page (Hatch Maker's view, Plotter Vision's camera); **Back to workflow** brings the settings
  back. Right-click a setting's name to show it on the workflow's own panel, which appears when no step is selected.
- **Check, then Run.** The tinted **Workflow controls** panel under the step settings runs the whole workflow, and
  its bright button is always the next thing to do. Check lists anything that would stop the workflow, both on the
  canvas and in Problems. Run is enabled once Check passes, and runs once per file in Inputs. Any edit asks for a
  new Check. The arrow on the panel's title row folds it to one line that keeps the bright button; the other button
  (Ctrl+Shift+D) moves it to a small window of its own that stays above Atlas, so the step settings get the whole
  height. Close that window to put the controls back; both choices and the window's place are remembered.
- **Two layouts.** **Stacked** puts the pipeline across the top, left to right, with the tabs and the preview below.
  **Side by side** puts the pipeline on the left, drawn top to bottom, with the tabs under it, and the preview on the
  right at full height. Lay out (L) and Fit (F) follow the layout. Switching never changes the workflow itself.
- **Fold the tabs away** with the arrow beside Inputs, for a wider preview (Stacked) or a taller pipeline (Side by
  side). A slim strip keeps one button per tab. While they are folded, a picker beside the preview's title chooses
  the file to preview. A Check that finds errors brings the tabs back on Problems.
- **Canvas background.** Right-click empty canvas › **Canvas background** picks a tone (eight per theme, each keeping
  the cards, arrows and text readable), one of your recent colours, or **Custom colour…**: a colour picker that shows
  the colour on the canvas as you choose, and Cancel puts the old one back. The same menu sets the grid (**Dots**,
  **Lines** with every fifth stronger, or **No grid**) and **Reset to the theme's default**. The dark and light themes
  each keep their own choice. It is a view setting, kept with the app's settings, not in workflows or projects.
- **New variation** (under Run, for workflows with seeded steps) runs again with new random seeds and the same
  settings; its files get the date and time, so every variation is kept, and the log lists the seeds drawn.
- **Only Save writes files.** Intermediate results stay in a cache, so steps that did not change are not run again
  (the step shows `cached`). **Preview** (P or double-click) shows any step's result. A Save names its file after
  the chain (`head_shattered_25pcs_hatch--nooverlap.svg`), or by a template: `{name}`, `{stem}`, `{workflow}`,
  `{node}`.
- Workflows are `.atlasflow` files (JSON) in the settings folder's `workflows`. Open them from the list, Home or the
  command palette. Undo with Ctrl+Z, save in the library with Ctrl+Alt+S (Ctrl+S saves the project, workflow
  included). The workflows you are editing survive a restart.

## Command line

The same tools, generated from the same settings:

```bash
atlas-toolkit list
atlas-toolkit describe stl-hatch-maker
atlas-toolkit run svg-overlap-cleaner drawings/*.svg --preset-file clean.atlaspreset --join 0.1
atlas-toolkit presets list svg-overlap-cleaner
atlas-toolkit run voxelizer head.stl --across 80 --shape sphere --out-dir out
atlas-toolkit self-test
atlas-toolkit catalogue list shapes
atlas-toolkit run contour-lines "$(atlas-toolkit catalogue get venus-de-milo-bust)"
atlas-toolkit project check winter-show.atlasproject
```

The output streams as it comes, and the exit code comes back: 0 done, 1 a file failed, 2 a mistake in the command. An output that exists is skipped unless you add `--force` (overwrite it) or `--suffix` (keep it; the new one gets a date-time suffix). `--out-name` names the outputs as File name does in the app (`--out-dir plots --out-name "series"` writes series-1.svg, series-2.svg …). About › Command line lists the commands.

- **Windows:** `atlas-toolkit.exe` is the console companion next to `Atlas Toolkit.exe`. The installer can add it to PATH. Otherwise, in PowerShell, type `.\atlas-toolkit …` in its folder. `Atlas Toolkit.exe` takes the same commands, but the terminal does not wait for it.
- **Linux:** the deb and rpm put `atlas-toolkit` on PATH, and it needs no display, so it also works on a server. An AppImage file takes the same commands.
- **macOS:** the program inside the app takes these commands. [Install on macOS](install/macos.md) shows how to link it as `atlas-toolkit`.
- **From source:** `python -m atlas_toolkit …`

## Files it keeps

The app keeps these in its settings folder:
- settings (`app.json`, `tools/<id>.json`) and your presets (`presets/mine/<id>.atlaspreset`);
- installed preset packs (`packs/*.atlaspack`, in the data folder);
- plug-ins (`plugins/`);
- workflows (`workflows/*.atlasflow`);
- the projects' back-ups and the unsaved session's copy (`projects/`, in the data folder; your `.atlasproject` files
  stay where you save them);
- the run history (`history.jsonl`), which on Linux is in the data folder.

Models from the model catalogue go to `Documents/Atlas Toolkit/Catalogue` (Setup › Storage changes it).

Preview files, depth maps and workflow intermediates (`workflows/` in the cache folder, at most 5 GB) go in the cache folder.

| | Settings | Cache |
|---|---|---|
| Windows | `%APPDATA%\AtlasToolkit` | `%LOCALAPPDATA%\AtlasToolkit\cache` |
| Linux | `~/.config/atlas-toolkit`, data in `~/.local/share/atlas-toolkit` | `~/.cache/atlas-toolkit` |
| macOS | `~/Library/Application Support/AtlasToolkit` | `~/Library/Caches/AtlasToolkit` |

A folder named `AtlasToolkit-data` next to the program, the `.app` or the AppImage keeps everything there instead (portable mode).
In a portable copy:

- **Moving it:** close Atlas and move the whole folder. The depth environment, Blender, and folders or files on other
  drives may need setting up again. Atlas says so when it finds something missing, and on Windows it repairs the depth
  environment when it can.
- **Sharing it:** don't. `AtlasToolkit-data` holds your history, file paths, presets and preset packs.
- **Updating it:** delete everything except `AtlasToolkit-data`, then put the new version there. On Windows the portable
  ZIP has its own [guide](install/windows.md#portable-version).
- **Keep it out of folders that sync** (OneDrive, Dropbox), and don't unplug its drive while Atlas is open.

## Building from source

[BUILDING.md](BUILDING.md) goes from a clean machine to a tested build on each OS. In short, and on Windows use `.venv\Scripts\python`:

```bash
python scripts/doctor.py                # is this machine ready? It prints the command that closes each gap
python scripts/setup_env.py             # .venv with the pinned packages, editable install
.venv/bin/python native/build.py        # the four C++ helpers into src/atlas_toolkit/bin (see native/README.md)
.venv/bin/python -m atlas_toolkit       # the app from source
.venv/bin/python scripts/dev/run_tests.py
.venv/bin/python scripts/build.py       # helpers, tests, the app into dist/, every check, publish
.venv/bin/python scripts/package.py     # the installers into dist/installers (PACKAGING.md)
```

## Developing

```bat
.venv\Scripts\python scripts\new_tool.py my_tool --kind svg|mesh|mesh2svg
.venv\Scripts\python scripts\sync_design.py <design-folder>   :: after the studio design system changes
.venv\Scripts\python scripts\dev\validate_<tool>.py           :: QA sheets and benchmarks, written to build\qa
```

Some tests and dev scripts compare against material outside this repository: the original Blender pieces,
the legacy scripts and the reference models. Point at it in `dev.local.toml` (copy `dev.local.example.toml`).
Without it those tests skip, saying why.

- `docs/ADDING_A_TOOL.md` explains how a tool is made.
- `docs/ARCHITECTURE.md` explains how the app fits together.
- `CHANGELOG.md` lists what changed.

The build needs the packages in `pyproject.toml`; embreex (fast ray casting for the Hatch Maker) is optional.
A build is staged in `build/release`, checked with every tool's self-test, a frozen start and a bundle audit, and only then
replaces what is in `dist/`, next to the Developable Surfaces helper's GPL source archive. A failed check leaves the published
app in place.

Third-party licences and the licence audit: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

Fonts: Geist and Geist Mono (SIL OFL 1.1, `src/atlas_toolkit/ui/theme/fonts/OFL-LICENSE.txt`).
