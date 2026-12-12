#!/usr/bin/env python3
"""
packaging/wheels/pynim.py - The Intel Mac wheel of pynanoinstantmeshes, which upstream does not publish: its wheel CI runs on
Apple Silicon runners only. .github/workflows/wheels.yml runs these steps on macos-15-intel; docs/BUILDING.md says how
the wheel is published (the pre-release wheels-N) and pinned (pyproject.toml's [tool.uv.sources]).

    python pynim.py source DIR           the source to build, in DIR/src: proven to be the 0.0.3 that uv.lock pins,
                                         then Atlas's patches (packaging/wheels/*.patch) and the version 0.0.3+atlas.N
    python pynim.py inspect WHEEL        one x86_64 slice, macOS 15 at most, only system libraries; prints the sha256
    python pynim.py smoke                imports it and runs Atlas's own three calls, twice each (needs numpy)
    python pynim.py stress               those calls thousands of times, several processes at once: no call may hang,
                                         and every process must end (--batches: many short processes)

Why not the sdist itself: PyPI's 0.0.3 sdist cannot be built anywhere. Upstream's .gitignore drops every build/ folder,
and with it native/ext/tbb/build/, which its bundled TBB's CMake reads; upstream built its wheels from git. So `source`
checks out the upstream commit those wheels came from (git checks every object's hash), and proves it is the published
0.0.3: every file of the sdist uv.lock pins (its sha256 checked against uv.lock) is byte for byte the same in the
checkout, and the only files the checkout adds are that TBB folder's.

Only then does it apply Atlas's patches, each a reviewed fix with its reason at its top (git apply refuses one that does
not fit exactly), and label the version 0.0.3+atlas.N, so the wheel never passes for upstream's own. A new patch bumps N
and is published as a new wheels-N. git applies them outside any repository: the checkout has no .git of its own, and
inside Atlas's checkout (CI builds in build/qa/) git would skip every file and still succeed, which shipped wheels-2,
labelled atlas.1, without its fix. So each patch must also be proven in afterwards: it no longer applies, and its reverse
does.

stress is the patches' proof: pynim-optimizer-wakeup.patch fixes a hang that stopped a test run on a busy Intel runner,
at random. A process that makes no progress, or does not end, is sampled (macOS's `sample`, or cdb or gdb where there
is one, so the report shows where each thread waits) and fails the run, which says whether a call or the process's
end hung.

source and inspect use the standard library and git (inspect also needs lipo, vtool and otool, so macOS).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "pynanoinstantmeshes"
MACOS_FLOOR = (15, 0)
SYSTEM_LIBRARIES = ("/usr/lib/", "/System/Library/")
UPSTREAM = "https://github.com/vork/PyNanoInstantMeshes.git"
# "Update license classifier", 2025-01-03 08:53 UTC: the last commit before the 0.0.3 files reached PyPI (09:05), and the
# one whose files match the sdist (the v0.0.3 tag is older, from September 2024)
COMMIT = "9aaaf584973e6d6d960b04d69cac9bae32f54538"
DROPPED_BY_THE_SDIST = "native/ext/tbb/build/"
PATCHES = sorted(Path(__file__).resolve().parent.glob("*.patch"))
LOCAL = "atlas.2"                       # 0.0.3+atlas.2: bump it with every change to PATCHES (atlas.1, wheels-2,
                                        # was built without its patch: see apply())


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(out: Path) -> Path:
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
    return target


def rmtree(path: Path) -> None:
    """Git's pack files are read-only, which Windows will not delete."""
    def writable(func, target, _exc):
        Path(target).chmod(0o700)
        func(target)
    shutil.rmtree(path, onexc=writable)


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", *args], cwd=cwd, check=True)


def source(out: Path) -> int:
    sdist = fetch(out / "sdist")
    src = out / "src"
    if src.exists():
        rmtree(src)
    src.mkdir(parents=True)
    git("init", "-q", cwd=src)
    git("fetch", "-q", "--depth", "1", UPSTREAM, COMMIT, cwd=src)
    git("checkout", "-q", "--detach", COMMIT, cwd=src)
    rmtree(src / ".git")                # what scikit-build-core sees is the files, nothing else
    published = {}
    with tarfile.open(sdist) as t:
        for m in t.getmembers():
            if m.isfile():
                published[m.name.split("/", 1)[1]] = t.extractfile(m).read()
    published.pop("PKG-INFO")           # written when the sdist is made: not a source file
    checkout = {p.relative_to(src).as_posix(): p for p in src.rglob("*") if p.is_file()}
    problems = [f"the commit lacks {n}" for n in published if n not in checkout]
    problems += [f"differs from the sdist: {n}" for n in published if n in checkout and checkout[n].read_bytes() != published[n]]
    extra = sorted(n for n in checkout if n not in published)
    problems += [f"not in the sdist: {n}" for n in extra if not n.startswith(DROPPED_BY_THE_SDIST)]
    print(f"{UPSTREAM} at {COMMIT}: {len(published)} files the same as the sdist's, {len(extra)} more, all in "
          f"{DROPPED_BY_THE_SDIST}" if not problems else "")
    for p in problems:
        print(f"PROBLEM {p}")
    return 1 if problems else patch(src)


def apply(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    """git apply as a plain patch tool: git looks for no repository above cwd. Inside one (Atlas's own checkout, when CI
    builds in build/qa/) it would take the patch's paths as that repository's, skip them all and still exit 0."""
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(cwd.resolve().parent))
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "apply", *args], cwd=cwd, env=env,
                          capture_output=True, text=True)


def patch(src: Path) -> int:
    # each step and whether it must succeed: it fits, it goes in, then it is in (no longer fits, its reverse does)
    steps = ((("--check", "--verbose"), True), ((), True), (("--check",), False), (("--reverse", "--check"), True))
    for p in PATCHES:
        for args, must in steps:
            done = apply(*args, str(p), cwd=src)
            said = done.stdout + done.stderr
            if "Skipped patch" in said or (done.returncode == 0) != must:
                print(said.rstrip())
                print(f"PROBLEM {p.name}: git apply {' '.join(args)} {'failed' if must else 'still fits'}: the patch "
                      f"is not in")
                return 1
        print(f"applied {p.name}, and proven in")
    meta = src / "pyproject.toml"
    text = meta.read_text(encoding="utf-8")
    version = re.search(r'^version = "([^"+]+)"$', text, re.M)
    if not version:
        print("PROBLEM no plain version line in pyproject.toml")
        return 1
    meta.write_text(text.replace(version.group(0), f'version = "{version.group(1)}+{LOCAL}"'), encoding="utf-8",
                    newline="\n")
    print(f"version {version.group(1)}+{LOCAL}")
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


def atlas_calls(counts=(300, 600, 400)) -> dict:
    """The calls Atlas makes: flowrep3d/mesh.py, tools/mesh_developable/mesh_developable.py, tools/remesh_decimate."""
    flowrep, developable, remesh = counts
    return {
        "FlowRep Sketch": dict(vertex_count=flowrep, rosy=4, posy=4, creaseAngle=30.0, align_to_boundaries=True,
                               extrinsic=True, smooth_iter=2, deterministic=True),
        "Developable Surfaces": dict(vertex_count=developable, rosy=6, posy=3, creaseAngle=45.0,
                                     align_to_boundaries=True, extrinsic=True, deterministic=True),
        "Remesh & Decimate": dict(vertex_count=remesh, rosy=4, posy=4, creaseAngle=-1.0, align_to_boundaries=False,
                                  smooth_iter=2, deterministic=True),
    }


def sphere(subdivisions: int):
    import numpy as np
    v, f = icosphere(subdivisions)
    return np.ascontiguousarray(v * 50, dtype=np.float32), np.ascontiguousarray(f, dtype=np.uint32)


def smoke() -> int:
    import numpy as np
    import pynanoinstantmeshes as nim
    print(f"Python {platform.python_version()} on {platform.machine()}, numpy {np.__version__}, {nim.__file__}", flush=True)
    v32, f32 = sphere(4)
    problems = []
    for label, kw in atlas_calls().items():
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


def loop(rounds: int) -> int:
    """One stress process: Atlas's three calls on a small sphere, `rounds` times, a line on stderr after each round."""
    import pynanoinstantmeshes as nim
    v32, f32 = sphere(2)
    calls = list(atlas_calls((60, 120, 80)).values())
    for i in range(rounds):
        for kw in calls:
            kw = dict(kw)
            nim.remesh(v32, f32, kw.pop("vertex_count"), **kw)
        print(i + 1, file=sys.stderr, flush=True)
    return 0


WINDOWS_DEBUGGERS = [Path(os.environ.get(v, "")) / "Windows Kits/10/Debuggers/x64/cdb.exe"
                     for v in ("ProgramFiles(x86)", "ProgramFiles")]


def sample(pid: int) -> None:
    """Where each thread of a stuck process waits: macOS's `sample`, else a Windows debugger (cdb) or gdb, whichever this
    machine has. A best effort, never the reason a run fails."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "sample.txt"
        if sys.platform == "darwin":
            command = ["sample", str(pid), "2", "-mayDie", "-file", str(report)]
        elif sys.platform == "win32":
            cdb = next((str(d) for d in WINDOWS_DEBUGGERS if d.is_file()), None) or shutil.which("cdb")
            command = cdb and [cdb, "-pv", "-p", str(pid), "-c", ".symfix; .reload; ~*k 40; q"]
        else:
            gdb = shutil.which("gdb")
            sudo = ["sudo", "-n"] if shutil.which("sudo") and os.geteuid() != 0 else []
            command = gdb and [*sudo, gdb, "-p", str(pid), "-batch", "-ex", "thread apply all bt 40"]
        if not command:
            print("(no debugger here to show where its threads wait)", flush=True)
            return
        try:
            done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=180)
            said = report.read_text(encoding="utf-8", errors="replace") if report.exists() else done.stdout
            print(said[-40000:], done.stderr[-2000:], sep="\n", flush=True)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"(could not sample {pid}: {e})", flush=True)


def batch(rounds: int, loops: int, stall: float) -> tuple[int, str]:
    """`loops` processes at once, each `rounds` rounds: the calls they made, and what went wrong ("" when nothing)."""
    started = time.monotonic()
    procs = [subprocess.Popen([sys.executable, __file__, "loop", str(rounds)], stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, text=True) for _ in range(loops)]
    done = [[started, 0, []] for _ in procs]        # last progress, rounds done, other lines

    def read(k):
        for line in procs[k].stderr:
            if line.strip().isdigit():
                done[k][:2] = [time.monotonic(), int(line)]
            else:
                done[k][2].append(line)
    for k in range(loops):
        threading.Thread(target=read, args=(k,), daemon=True).start()
    hung = None
    while hung is None and any(p.poll() is None for p in procs):
        time.sleep(1)
        hung = next((k for k, p in enumerate(procs) if p.poll() is None and time.monotonic() - done[k][0] > stall), None)
    problem = ""
    if hung is not None:
        # every round reported means every call returned: it is the process's end that hangs, not a call
        where = "on exit, after its last call" if done[hung][1] >= rounds else "in a call"
        problem = f"a process hung {where}"
        print(f"HUNG {where}: process {hung + 1} after {done[hung][1]} of {rounds} rounds; where its threads wait:",
              flush=True)
        sample(procs[hung].pid)
    for p in procs:
        if p.poll() is None:
            p.kill()
        p.wait()
    time.sleep(0.5)                                 # the readers' last lines
    for k, p in enumerate(procs):
        if not problem and p.returncode != 0:
            print(f"PROBLEM process {k + 1} exited {p.returncode}:\n{''.join(done[k][2][-30:])}")
            problem = "a process failed"
    return sum(d[1] for d in done) * 3, problem


def stress(rounds: int, loops: int, stall: float, batches: int = 1) -> int:
    import pynanoinstantmeshes as nim
    print(f"{nim.__file__}: {batches} x {loops} processes at once, {rounds} rounds of Atlas's three calls each "
          f"({batches * loops * rounds * 3} calls, {batches * loops} processes that must end); a process that does no "
          f"round, or does not end, for {stall:.0f} s has hung", flush=True)
    started, calls = time.monotonic(), 0
    for n in range(batches):
        made, problem = batch(rounds, loops, stall)
        calls += made
        if problem:
            print(f"PROBLEM {problem} ({calls} calls done, in batch {n + 1} of {batches})")
            return 1
    print(f"{calls} calls in {time.monotonic() - started:.0f} s, {batches * loops} processes ended, none hung")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    sub.add_parser("source").add_argument("dir", type=Path)
    p = sub.add_parser("inspect")
    p.add_argument("wheel", type=Path)
    p.add_argument("--arch", default="x86_64")
    sub.add_parser("smoke")
    p = sub.add_parser("stress")
    p.add_argument("--rounds", type=int, default=500)
    p.add_argument("--processes", type=int, default=4)
    p.add_argument("--stall", type=float, default=60.0, help="seconds without a round done that count as a hang")
    p.add_argument("--batches", type=int, default=1, help="run the processes this many times over (each must end)")
    sub.add_parser("loop").add_argument("rounds", type=int)
    a = ap.parse_args()
    if a.step == "source":
        return source(a.dir)
    if a.step == "inspect":
        return inspect(a.wheel, a.arch)
    if a.step == "stress":
        return stress(a.rounds, a.processes, a.stall, a.batches)
    if a.step == "loop":
        return loop(a.rounds)
    return smoke()


if __name__ == "__main__":
    sys.exit(main())
