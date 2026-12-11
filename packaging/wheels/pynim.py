#!/usr/bin/env python3
"""
packaging/wheels/pynim.py - The Intel Mac wheel of pynanoinstantmeshes, which upstream does not publish: its wheel CI runs on
Apple Silicon runners only. .github/workflows/wheels.yml runs these steps on macos-15-intel; docs/BUILDING.md says how
the wheel is published (the pre-release wheels-N) and pinned (pyproject.toml's [tool.uv.sources]).

    python pynim.py fetch DIR            the sdist uv.lock pins, into DIR, its sha256 checked against uv.lock
    python pynim.py inspect WHEEL        one x86_64 slice, macOS 15 at most, only system libraries; prints the sha256
    python pynim.py smoke                imports it and runs Atlas's own three calls, twice each (needs numpy)

fetch and inspect use the standard library only (inspect needs lipo, vtool and otool, so macOS).
"""
from __future__ import annotations

import argparse
import hashlib
import platform
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "pynanoinstantmeshes"
MACOS_FLOOR = (15, 0)
SYSTEM_LIBRARIES = ("/usr/lib/", "/System/Library/")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(out: Path) -> int:
    import tomllib
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    sdists = [p["sdist"] for p in lock["package"] if p["name"] == NAME and "sdist" in p]
    if len(sdists) != 1:
        sys.exit(f"uv.lock should pin exactly one {NAME} sdist, found {len(sdists)}")
    url, want = sdists[0]["url"], sdists[0]["hash"].removeprefix("sha256:")
    out.mkdir(parents=True, exist_ok=True)
    target = out / url.rsplit("/", 1)[-1]
    print(f"{url}\n  -> {target}", flush=True)
    with urllib.request.urlopen(url, timeout=120) as r, target.open("wb") as f:
        f.write(r.read())
    got = sha256(target)
    if got != want:
        target.unlink()
        sys.exit(f"checksum mismatch for {target.name}: uv.lock has {want}, the download is {got}")
    print(f"sha256 {got} matches uv.lock")
    return 0


def run(*args: str) -> str:
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def inspect(wheel: Path, arch: str) -> int:
    problems = []
    if not re.fullmatch(rf"{NAME}-[^-]+-cp312-abi3-macosx_\d+_\d+_{arch}\.whl", wheel.name):
        problems.append(f"unexpected wheel name (want cp312-abi3, macosx, {arch}): {wheel.name}")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(wheel) as z:
            z.extractall(tmp)
        binaries = sorted(Path(tmp).rglob("*.so"))
        if not binaries:
            problems.append("no extension module in the wheel")
        for so in binaries:
            name = so.relative_to(tmp).as_posix()
            archs = run("lipo", "-archs", str(so)).split()
            print(f"{name}: {' '.join(archs)}")
            if archs != [arch]:
                problems.append(f"{name} has {archs}, not exactly [{arch}]")
            build = run("vtool", "-show-build", str(so))
            m = re.search(r"minos\s+([0-9]+)\.([0-9]+)", build)
            print(f"  minos {m.group(1)}.{m.group(2)}" if m else "  minos: not found")
            if not m or (int(m.group(1)), int(m.group(2))) > MACOS_FLOOR:
                problems.append(f"{name} needs a newer macOS than {MACOS_FLOOR[0]}.{MACOS_FLOOR[1]}")
            for line in run("otool", "-L", str(so)).splitlines()[1:]:
                lib = line.strip().split(" (")[0]
                print(f"  links {lib}")
                if not lib.startswith(SYSTEM_LIBRARIES):
                    problems.append(f"{name} links a library that is not the system's: {lib}")
    print(f"sha256 {sha256(wheel)}  {wheel.name}")
    for p in problems:
        print(f"PROBLEM {p}")
    return 1 if problems else 0


def icosphere(subdivisions: int):
    import numpy as np
    t = (1 + 5 ** 0.5) / 2
    v = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
         (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    verts = [np.array(p, float) / np.linalg.norm(p) for p in v]
    for _ in range(subdivisions):
        middle, faces = {}, []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in middle:
                p = verts[a] + verts[b]
                verts.append(p / np.linalg.norm(p))
                middle[key] = len(verts) - 1
            return middle[key]
        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            faces += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = faces
    return np.array(verts), np.array(f)


def smoke() -> int:
    import numpy as np
    import pynanoinstantmeshes as nim
    print(f"Python {platform.python_version()} on {platform.machine()}, numpy {np.__version__}, {nim.__file__}", flush=True)
    v, f = icosphere(4)
    v32, f32 = np.ascontiguousarray(v * 50, dtype=np.float32), np.ascontiguousarray(f, dtype=np.uint32)
    # The calls Atlas makes: flowrep3d/mesh.py, tools/mesh_developable/mesh_developable.py, tools/remesh_decimate
    calls = {
        "FlowRep Sketch": dict(vertex_count=300, rosy=4, posy=4, creaseAngle=30.0, align_to_boundaries=True,
                               extrinsic=True, smooth_iter=2, deterministic=True),
        "Developable Surfaces": dict(vertex_count=600, rosy=6, posy=3, creaseAngle=45.0, align_to_boundaries=True,
                                     extrinsic=True, deterministic=True),
        "Remesh & Decimate": dict(vertex_count=400, rosy=4, posy=4, creaseAngle=-1.0, align_to_boundaries=False,
                                  smooth_iter=2, deterministic=True),
    }
    problems = []
    for label, kw in calls.items():
        count = kw.pop("vertex_count")
        runs = [nim.remesh(v32, f32, count, **kw) for _ in range(2)]
        (a_v, a_f), (b_v, b_f) = [(np.asarray(x), np.asarray(y)) for x, y in runs]
        ok = (a_v.ndim == 2 and a_v.shape[1] == 3 and len(a_v) > count // 10 and np.isfinite(a_v).all()
              and a_f.ndim == 2 and a_f.shape[1] in (3, 4) and len(a_f) > 0 and a_f.min() >= 0 and a_f.max() < len(a_v))
        same = a_v.shape == b_v.shape and a_f.shape == b_f.shape and np.array_equal(a_v, b_v) and np.array_equal(a_f, b_f)
        print(f"{label}: {a_v.shape[0]} vertices, {a_f.shape[0]} faces of {a_f.shape[1]}, "
              f"{'valid' if ok else 'INVALID'}, {'deterministic' if same else 'NOT deterministic'}", flush=True)
        if not ok:
            problems.append(f"{label}: invalid output")
        if not same:
            problems.append(f"{label}: two runs with deterministic=True differ")
    for p in problems:
        print(f"PROBLEM {p}")
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("fetch").add_argument("dir", type=Path)
    p = sub.add_parser("inspect")
    p.add_argument("wheel", type=Path)
    p.add_argument("--arch", default="x86_64")
    sub.add_parser("smoke")
    a = ap.parse_args()
    if a.step == "fetch":
        return fetch(a.dir)
    if a.step == "inspect":
        return inspect(a.wheel, a.arch)
    return smoke()


if __name__ == "__main__":
    sys.exit(main())
