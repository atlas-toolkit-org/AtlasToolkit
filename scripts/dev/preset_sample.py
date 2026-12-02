"""A stratified sample of the official presets, run for real: a release check that every tool's presets still work.

    python scripts/dev/preset_sample.py [--per 2] [--seed 2026] [--tools stipple,mesh-twist] [--jobs 3] [--model ID]
                                       [--presets "Name,Other"]   (exactly these, with --tools)

For each tool with pack presets it picks, with a fixed seed, one preset tagged `essentials` and one other (`--per 3`
adds another of either), and runs each through a worker process as the app does: 3D tools on a light catalogue head
(the bundled `david-head-light` by default, so the run sees a real scan), every other tool on its self-test sample.
A run fails when it raises, writes nothing, writes an unsigned output or takes longer than --timeout. Tools whose
external program is missing here (Blender for Melt) are skipped, as the self-test does.

Needs the private packs (`[paths] presets` in dev.local.toml). Writes build/qa/preset_sample/report.md and keeps the
outputs beside it; it prints preset names only, never their values.
"""
from __future__ import annotations

import argparse
import gzip
import os
import random
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from atlas_toolkit import devpaths  # noqa: E402
from atlas_toolkit.core import catalogue  # noqa: E402
from atlas_toolkit.core import presets as P  # noqa: E402
from atlas_toolkit.core.io import output_path  # noqa: E402
from atlas_toolkit.core.job import Job  # noqa: E402
from atlas_toolkit.core.registry import registry  # noqa: E402
from atlas_toolkit.core.runtimes import missing  # noqa: E402
from atlas_toolkit.core.selftest import make_sample, signed  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "qa" / "preset_sample"


def packs() -> dict:
    by_tool: dict = {}
    for folder in devpaths.preset_packs():
        for p in P.read_pack(folder).presets:
            by_tool.setdefault(p.tool, {}).setdefault(p.uid, p)
    return {k: list(v.values()) for k, v in by_tool.items()}


def choose(presets: list, per: int, rng: random.Random) -> list:
    essentials = [p for p in presets if "essentials" in p.tags]
    others = [p for p in presets if "essentials" not in p.tags]
    out = []
    if essentials:
        out.append(rng.choice(essentials))
    if others:
        out.append(rng.choice(others))
    rest = [p for p in presets if p not in out]
    while len(out) < per and rest:
        out.append(rest.pop(rng.randrange(len(rest))))
    return out[:max(per, 1)] if len(presets) > 1 else presets[:1]


def head(folder: Path, model_id: str) -> Path:
    src = catalogue.root() / "models" / f"{model_id}.ply.gz"
    dst = folder / f"{model_id}.ply"
    if not dst.exists():
        dst.write_bytes(gzip.decompress(src.read_bytes()))
    return dst


def run_one(tool, preset, src: Path, folder: Path, timeout: float) -> tuple[str, float, str]:
    from atlas_toolkit.core.runner import Runner
    values, problems = P.apply(tool, preset)
    if problems:
        return "FAIL", 0.0, "does not fit its tool: " + "; ".join(problems)
    lacking = missing(tool, values)
    if lacking:
        return "skip", 0.0, "needs " + ", ".join(r.label for r in lacking)
    dst = output_path(tool, src, values)
    dst = folder / dst.name
    job = Job(tool.id, "run", str(src), str(dst), dict(values), cache_dir=str(folder / "cache"))
    box: dict = {}
    ev = threading.Event()

    def on_event(_jid, kind, payload):
        if kind in ("done", "error", "cancelled"):
            box[kind] = payload
            ev.set()

    r = Runner(on_event)
    t0 = time.perf_counter()
    try:
        r.submit(job, "process")
        finished = ev.wait(timeout)
    finally:
        r.shutdown()
    took = time.perf_counter() - t0
    if not finished:
        return "FAIL", took, f"took longer than {timeout:.0f} s"
    if "done" not in box:
        err = box.get("error", ("cancelled", ""))
        return "FAIL", took, str(err[0]).splitlines()[0][:300]
    res = box["done"][0]
    if not res.outputs:
        return "FAIL", took, "no output written"
    if not all(Path(o).exists() for o in res.outputs):
        return "FAIL", took, "an output is missing"
    if not signed(tool, Path(res.outputs[0])):
        return "FAIL", took, f"output not signed with {tool.signature}"
    return "ok", took, f"{len(res.outputs)} output(s)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--per", type=int, default=2)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--tools", default="")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=900.0)
    ap.add_argument("--model", default="david-head-light")
    ap.add_argument("--presets", default="", help="run exactly these presets (names) instead of a sample")
    a = ap.parse_args()
    by_tool = packs()
    if not by_tool:
        print("No preset packs found: set [paths] presets in dev.local.toml.")
        return 2
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    rng = random.Random(a.seed)
    reg = registry()
    wanted = {t.strip() for t in a.tools.split(",") if t.strip()}
    plan = []
    for tool in reg.ordered():
        if wanted and tool.id not in wanted:
            continue
        presets = by_tool.get(tool.id, [])
        named = {n.strip() for n in a.presets.split(",") if n.strip()}
        picked = [p for p in presets if p.name in named] if named else choose(presets, a.per, rng) if presets else []
        for preset in picked:
            plan.append((tool, preset))
    print(f"{len(plan)} runs over {len({t.id for t, _ in plan})} tools")
    shared = OUT / "_inputs"
    shared.mkdir()
    model = head(shared, a.model)
    lock = threading.Lock()
    rows = []

    def work(item):
        n, (tool, preset) = item
        folder = OUT / f"{n:03d}-{tool.id}"
        folder.mkdir()
        src = model if tool.inputs.kind == "mesh" else make_sample(tool, folder)
        try:
            status, took, msg = run_one(tool, preset, src, folder, a.timeout)
        except Exception as e:      # the harness itself: still a row, never an abort
            status, took, msg = "FAIL", 0.0, f"{type(e).__name__}: {e}"
        with lock:
            rows.append((tool.id, preset.name, "essentials" in preset.tags, status, took, msg))
            print(f"{status:<5} {tool.id:<26} {preset.name[:30]:<30} {took:7.1f} s  {msg}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        list(pool.map(work, enumerate(plan)))
    rows.sort()
    fails = [r for r in rows if r[3] == "FAIL"]
    lines = [f"# Preset sample (seed {a.seed}, {a.per} per tool, model {a.model})", "",
             f"{len(rows)} runs, {len(fails)} failed, {sum(r[3] == 'skip' for r in rows)} skipped.", "",
             "| Tool | Preset | Essentials | Result | Time (s) | Note |", "|---|---|---|---|---|---|"]
    lines += [f"| {t} | {n} | {'yes' if e else ''} | {s} | {took:.1f} | {m.replace('|', '/')} |"
              for t, n, e, s, took, m in rows]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{len(rows)} runs, {len(fails)} failed. Report: {OUT / 'report.md'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
