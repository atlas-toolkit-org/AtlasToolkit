"""Shape Crop: keep the part of a model inside a shape you place on it (a box, sphere, cylinder, pyramid, prism,
Platonic solid, faceted solid or a model from a file); or cut that region away, add the shape (union), or keep both
remainders (symmetric difference). Signed meshes: atlas-toolkit:mesh-crop."""
from atlas_toolkit.core import Choice, FileRef, Float, Inputs, Int, Output, Section, Seed, Tool, Vec3

MESH_EXTS = (".stl", ".obj", ".ply", ".glb", ".gltf", ".off")
SHAPES = [("box", "Box"), ("sphere", "Sphere"), ("cylinder", "Cylinder"), ("pyramid", "Pyramid"), ("prism", "Prism"),
          None,
          ("tetrahedron", "Tetrahedron"), ("octahedron", "Octahedron"), ("dodecahedron", "Dodecahedron"),
          ("icosahedron", "Icosahedron"),
          None,
          ("faceted", "Faceted solid"),
          None,
          ("file", "From a file")]
OPERATIONS = [("intersect", "Keep inside · intersection"), ("subtract", "Cut away · difference"),
              ("union", "Add the shape · union"), ("xor", "Both remainders · symmetric difference")]

TOOL = Tool(
    id="mesh-crop", name="Shape Crop", version="0.2.0", category="mesh", group="prepare", icon="shape-crop", action="Crop",
    summary="Keep the part of a model inside a box, sphere, prism, Platonic or faceted solid, or any model; or cut it "
            "away.",
    tagline="Place a shape on the model; keep what is inside it.",
    description=("In the Shape tab, move, rotate and scale the shape with its handles, or draw a box over the view; "
                 "the model is cropped live as you go. Keep inside keeps the region; Cut away removes it. Add the "
                 "shape joins the two (a plinth, a block), and Both remainders keeps the model without the region "
                 "and the shape without the model. The shape can be a box, sphere, cylinder, a pyramid or prism of "
                 "any number of sides, a Platonic solid, a faceted solid (regular, or chipped like a stone), or any "
                 "closed model from a file (shown over the model; Preview computes its cut). Closed models get "
                 "closed cuts; open scans are clipped along the shape and stay open. Sizes are a share of the "
                 "model's largest dimension or model units; each file keeps its own placement. Model units are "
                 "preserved."),
    inputs=Inputs("mesh", exclude=(r"_crop\.\w+$", r"_crop_shape(-\d+)?\.\w+$")),
    output=Output("{stem}_crop.stl", "mesh", formats=(".stl", ".obj", ".ply")),
    signature="atlas-toolkit:mesh-crop", engine=".engine:run", viewer=".viewer:CropView",
    runs_in="process", preview="mesh", columns=("faces", "kept"),
    params=[
        Section("Crop",
            Choice("operation", "Operation", "intersect", OPERATIONS,
                   help="Keep inside: the part of the model within the shape (the crop). Cut away: the model "
                        "without it. Add the shape: model and shape as one solid. Both remainders: the model "
                        "without the shape plus the shape without the model."),
            Choice("cut", "Cut faces", "closed", [("closed", "Close the cut"), ("open", "Leave open")],
                   visible_if={"operation": ("intersect", "subtract")},
                   help="Close the cut: a closed model stays closed, the shape's surface filling the cut. Leave "
                        "open: only the model's own surface is kept, clipped exactly along the shape (quicker, "
                        "and what an open scan gets either way)."),
            Choice("export_mode", "Remainders", "combined", [("combined", "One combined mesh"),
                                                              ("separate", "Two separate files")],
                   visible_if={"operation": "xor"},
                   help="Separate: the main file holds the model's remainder and a _shape sibling the shape's. "
                        "Combined: both in one file; they touch where the model met the shape."),
            Int("segments", "Curve segments", 0, min=0, max=1440, step=16, advanced=True,
                visible_if={"shape": ("sphere", "cylinder")},
                help="How finely a closed cut follows a sphere or cylinder. 0 = automatic, from the model's own "
                     "edge length (48 to 720 around)."),
        ),
        Section("Shape",
            Choice("shape", "Shape", "box", SHAPES,
                   help="Each size is set on its own, so a box can be any block, a sphere an ellipsoid and a "
                        "pyramid or prism any proportion (a pyramid's apex points along the shape's own +Z). Equal "
                        "sizes give a regular prism or Platonic solid."),
            Int("pyramid_sides", "Sides", 4, min=3, max=64, visible_if={"shape": "pyramid"},
                help="The base's sides: 3 a triangular pyramid, 4 a square one, many a near cone."),
            Int("prism_sides", "Sides", 6, min=3, max=64, visible_if={"shape": "prism"},
                help="The prism's sides: 3 a wedge-like triangular prism, 6 a hexagonal column, many a near "
                     "cylinder."),
            Int("facets", "Faces", 20, min=4, max=64, visible_if={"shape": "faceted"},
                help="How many flat faces cut the solid. With no irregularity, 4, 6, 8, 12 and 20 give the "
                     "Platonic solids; other numbers an even ball of faces."),
            Float("irregularity", "Irregularity", 50.0, unit="%", min=0.0, max=100.0, step=5.0, decimals=0,
                  visible_if={"shape": "faceted"},
                  help="0: even faces. More: the faces tilt and sink by different amounts, like a chipped or "
                       "weathered stone. The solid always fills the shape's size."),
            Seed("seed", "Seed", 0, visible_if={"shape": "faceted"},
                 help="Another number gives another solid with the same faces and irregularity."),
            FileRef("shape_file", "Shape file", "", exts=MESH_EXTS, visible_if={"shape": "file"},
                    help="Any closed model (a Library or catalogue model, or one of your own). In a workflow it "
                         "can come from another step. The Shape tab shows it over the model; Preview computes the "
                         "cut."),
            Choice("file_fit", "Fit", "contain", [("contain", "Keep its proportions"), ("stretch", "Stretch to size")],
                   segmented=True, visible_if={"shape": "file"},
                   help="Keep its proportions: the model is scaled evenly to fit within the shape's size. Stretch: "
                        "its bounds fill the size along each axis. Place as in file (Shape tab) puts it where it "
                        "was modelled."),
        ),
        Section("Placement",
            Choice("reference", "Position relative to", "center", [("center", "Model bounds centre"),
                                                                   ("world", "World origin")], per_input=True,
                   help="Centre-relative positions repeat the same placement across a batch of models."),
            Vec3("position", "Shape centre", (0.0, 0.0, 0.0), min=-1e12, max=1e12, decimals=4, unit="units",
                 per_input=True, help="Where the shape's centre sits, in model units, from the chosen reference."),
            Vec3("rotation", "Shape rotation", (0.0, 0.0, 0.0), min=-360.0, max=360.0, decimals=4, step=1.0,
                 unit="°", per_input=True, help="XYZ Euler angles in degrees: about X, then Y, then Z."),
            Choice("size_unit", "Size in", "percent", [("percent", "% of model size"), ("units", "Model units")],
                   per_input=True, help="% of model size: a share of the model's largest dimension, so the same "
                                        "setting suits models of any scale."),
            Vec3("size", "Shape size", (60.0, 60.0, 60.0), min=1e-9, max=1e12, decimals=4, step=5.0,
                 per_input=True, help="The shape's width, depth and height along its own axes (a sphere's "
                                      "diameters, a cylinder's two diameters and height); a shape with its own "
                                      "proportions fits within them."),
        ),
    ],
    preset_skip=("reference", "position", "rotation", "size_unit", "size"),
    needs_if=(("solid", {"operation": ("union", "xor")}),),
    official_presets=False, per_input_label="shape",
    sample=".engine:make_sample",
    test_variants=({"operation": "subtract", "shape": "sphere"}, {"operation": "union", "shape": "cylinder"},
                   {"operation": "xor", "shape": "pyramid", "export_mode": "separate"},
                   {"cut": "open", "shape": "sphere", "rotation": (20.0, 30.0, 0.0), "size": (110.0, 90.0, 100.0)},
                   {"shape": "prism", "prism_sides": 5, "rotation": (0.0, 15.0, 0.0)},
                   {"operation": "subtract", "shape": "icosahedron", "size": (80.0, 80.0, 80.0)},
                   {"cut": "open", "shape": "faceted", "facets": 14, "irregularity": 80.0, "seed": 3,
                    "size": (90.0, 70.0, 80.0)}),
)
