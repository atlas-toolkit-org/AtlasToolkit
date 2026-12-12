# Multi-OS port: what was proved, and how

Atlas was brought to Windows x64, Linux x86-64 (glibc 2.34 or later) and macOS 15 or later on Apple Silicon, in 2.0.0,
and to Intel Macs in 2.6.3. This is the working record of that port: the evidence behind its decisions, so nobody has to
rediscover them. The support matrix for users is in `docs/PLATFORMS.md`.

## Why these targets

The version floors come from the pinned wheels, not from a choice:

| Floor | Set by |
|---|---|
| macOS 15 | `rasterio` 1.5.2 ships `macosx_15_0` wheels only (1.5.1 still has `macosx_14_0`) |
| glibc 2.34 | `PySide6-Essentials` 6.12 on x86-64 (2.39 on arm64) |
| No Linux arm64 | `pynanoinstantmeshes` 0.0.3 and `embreex` have no wheel for it |

`[tool.uv] required-environments` in `pyproject.toml` makes a missing wheel on a supported target fail at lock time.

One oddity: PySide6 6.12's wheels are tagged macOS 14, but their binding libraries say `minos 26.0`. `dyld` does not enforce that field for libraries, and CI runs them on macOS 15 through the frozen self-test, so `audit_bundle.py` notes them and fails on anything else above the floor.

## What the spikes proved (November 2026)

Throwaway CI probes on the branch `spike/multi-os`, on `ubuntu-24.04`, `macos-15` and clean containers of seven
distributions (Alma 9, Rocky 9.3, Ubuntu 22.04, 24.04 and 26.04, Debian 12, Fedora 45).

- **Helpers:** all four compile unchanged on GCC 11, GCC 13 and AppleClang.
- **Freezing:** uv's standalone Python works with PyInstaller on Alma 9 and on macos-15. No hand-built CPython is needed.
- **`.app`:** the frozen bundle passes self-test (workers, helpers, PROJ data, 45 tools with only Melt skipped for lack of
  Blender), and its ad-hoc signature verifies.
- **Numbers:** no floating-point drift on arm64 across 922 tests. Most failures found were test bugs tied to Windows
  behaviour: the order NTFS lists files, the Windows profile layout, and one timing race. One was a real app bug on every
  OS: below about 382 px of canvas height, the plate's top square took clicks meant for the round rotate handle. The Mac
  runner's smaller window showed it.
- **OpenGL on macOS:** the default 2.1 context draws the mesh on Apple's software renderer, and the Atlas shader also
  compiles in 4.1 core. **A real Mac GPU is still unproven**: GitHub's runners have none.

## Linux helpers and the glibc floor

Helpers are built in `packaging/linux/Dockerfile` (Alma 9) and link `libstdc++` statically, so they need only `libc`,
`libm` and `libgcc_s`, with no `GLIBCXX` symbols at all. `libgcc` must stay dynamic: RHEL 9 back-ported
`_dl_find_object@GLIBC_2.35`, and static `libgcc` requires it, which stops a helper starting on Rocky 9.3. As built, the
highest symbol is `GLIBC_2.34`, and the same binaries run on bare Rocky 9.3, Debian 12 and Ubuntu 22.04 containers.

Dropping OpenMP from the remesh helper changed nothing else: on a 327,680-face mesh, decimation, uniform and adaptive
remeshing gave byte-identical output at the same speed. `vcomp140.dll` is gone.

## The trap in frozen Linux builds

PyInstaller bundles the build system's `libstdc++` and `libgcc_s`, and the bootloader's `LD_LIBRARY_PATH` puts them ahead
of the system's. Mesa and LLVM need newer ones (`GLIBCXX_3.4.30`, `3.4.32`), so OpenGL cannot load:

| System | Result with both bundled |
|---|---|
| Ubuntu 24.04 and 26.04, Fedora 45 | Abort on any 3D page under X11 (`Could not initialize GLX`), a blank pane under Wayland |
| Debian 12, Ubuntu 22.04 | A silently blank 3D pane |
| Rocky 9.3 | Will not start: Alma 9.8's `libgcc_s` wants a newer glibc symbol |

**Keep out of the bundle:** `libstdc++`, `libgcc_s`, `libz`, `libzstd`, `libexpat`, `liblzma`. Removing the first two
fixed rendering on all seven distributions.

**Keep in the bundle:** `libxml2` and `libbz2`, whose sonames differ between distributions. Removing `libxml2.so.2` stops
the app starting on Ubuntu 26.04 and Fedora 45.

`packaging/atlas_toolkit.spec` applies this, and `scripts/audit_bundle.py` fails a build that breaks it.

A screenshot that exists proves nothing: every older check passed with a blank pane. `scripts/check_frozen_gui.py` counts
the colours in the 3D pane instead: over 200 on a real GPU, around 560 on llvmpipe, 940 on Apple's software renderer, and 1
when blank.

The Linux folder is about 550 MB (about 190 MB compressed). Nearly all of it is native libraries the tools need (rasterio,
scipy, numpy, embreex, ICU), so trimming Qt further would save little.

## Windows with no GPU

A Windows machine with no usable driver includes virtual machines, some Remote Desktop sessions and GitHub's runners. Qt falls back there to its bundled Mesa, `opengl32sw.dll`, but PyOpenGL always loads the system's `opengl32.dll`, where no context is ever current. So every call fails with `invalid operation`, starting with `glClearColor`.

The same happens on any Windows machine with `QT_OPENGL=software`, so this can be reproduced and tested without a GPU-less machine. `scripts/build.py` checks that case on every Windows build.

- **The fix:** `_follow_qts_software_renderer` in `ui/app.py` creates one context, which is what makes Qt choose, and if it chose Mesa, it points PyOpenGL at that library. It must run before anything imports `OpenGL.GL`. The first context costs about 240 ms at startup on a real GPU, a cost the first 3D page would otherwise pay. On Mesa the view draws at Mesa 11.2's OpenGL 3.0, and every shader compiles.
- **A paint failure used to be far worse than a blank pane:** Qt hands the exception to `sys.excepthook`, the crash dialog runs its own event loop, the next frame fails inside it, and the dialogs stack with no way out. Now `GuardedGL` stops a view at its first failure, and `test_gl_failure` checks that every canvas has the guard.

`check_frozen_gui.py` also had a gap. On that runner's 1024x768 screen, the page's antialiased text fell inside the box it measured, and a blank pane scored 547 colours. The box is now the middle of the pane.

## macOS and files on the command line

AppKit turns file names on the command line into "open file" events as well. Qt drops those only if they are in `qApp->arguments()`, and the app starts `QApplication` with just the program's name, so they arrive. Handling them meant opening a file twice, and worse, opening it inside AppKit's launch callback. For a model many tools take, that shows a menu, whose nested loop leaves `NSApp` with the wrong run count, and the app aborts on quitting: `NSApp with wrong _running count`. A double-click in Finder comes through the same callback.

`FileOpener` now skips each command-line file once, and always opens files on the next turn of the loop.

**The test suite cannot see this,** because it pumps events and never enters `[NSApplication run]`. Only a real `app.exec()` does, which is why `check_frozen_gui.py` found it. M4 passed that step because it had no file-open handling yet.

## Intel Macs (2.6.3)

**Every dependency but one already had Intel wheels.** At the pinned versions numpy, SciPy, Rasterio (`macosx_15_0_x86_64`,
the same floor), PySide6 (`universal2`), libigl, manifold3d, embreex and the rest all publish macOS x86_64 wheels.
`pynanoinstantmeshes` was the one gap, and not for a code reason: upstream's wheel CI ran cibuildwheel on
`macos-latest`, Apple Silicon, which builds only its own architecture.

**PyPI's 0.0.3 sdist can't be built anywhere.** Upstream's `.gitignore` has `build/`, and scikit-build-core leaves
ignored files out of the sdist, `native/ext/tbb/build/version_string.ver.in` among them, which the bundled TBB's CMake
reads. Upstream built its wheels from git. The PyPI files were uploaded at 09:05 UTC on 2025-01-03; the commit before
them, `9aaaf58` ("Update license classifier", 08:53), has every sdist file byte for byte. The `v0.0.3` tag is older,
September 2024, and does not match. `packaging/wheels/pynim.py source` checks this on every build.

**It builds on Python 3.12 only.** Its build requirements say `numpy<2.0`, which has no wheels past 3.12, though the
build does not use numpy. With `wheel.py-api = "cp312"` the result is a stable-ABI wheel, and it runs on 3.14 with numpy
2.5, as upstream's Windows wheel already does in the frozen app. Its scikit-build-core `minimum-version = "0.4"` refuses
`cmake.version`, so CMake 3.31 from the build constraints goes first on PATH instead; CMake 4 would reject the bundled
TBB's `cmake_minimum_required`.

**The Intel wheel gives the same meshes.** Atlas's three calls (FlowRep Sketch 4/4, Developable Surfaces 6/3, Remesh &
Decimate 4/4) on a subdivided icosahedron come out with exactly the vertex and face counts of the Windows wheel, and the
same both times with `deterministic=True`, on 3.12 and 3.14.

**A call could wait for ever, so the wheel carries a fix (`wheels-3`, `0.0.3+atlas.2`).** Once, on a busy Intel
runner, `test_mesh_developable` sat for its whole 900 s at "Optimizing orientation field" (the run before took 5 s).
Instant Meshes' optimizer works in its own thread, which waits on a condition variable for a flag. The calling thread
set that flag (and `mRunning` in `shutdown`) without the lock the waiting thread checks it under, then notified: if
the worker had just found the flag clear and was about to wait, the notice was lost and both threads waited for each
other. `packaging/wheels/pynim-optimizer-wakeup.patch` sets the flags under the lock. Every build now runs
`pynim.py stress`, 6000 calls in four processes at once, which samples a hung process's threads before killing it.
27,000 calls on Windows never hung, but the stress did hang an Intel build without the patch, after 5493 calls: its
main thread waited in `Optimizer::wait()` and the optimizer's in `Optimizer::run()`, both on the condition variable,
just as the reading says. The PyPI wheels for the other platforms have the same code, unpatched; none has hung yet.

**The first patched wheel was not patched.** `pynim.py source` removes the checkout's `.git`, and in CI the source
sits in `build/qa/`, inside Atlas's checkout. There `git apply` took the patch's paths as Atlas's, printed "Skipped
patch" for both files and exited 0, so `wheels-2` (`0.0.3+atlas.1`) is upstream's code unchanged; its release notes say
so. `pynim.py` now runs git with `GIT_CEILING_DIRECTORIES` at the source's parent, so it is a plain patch tool there,
and proves each patch in (afterwards it no longer applies, and its reverse does). `test_packaging` rebuilds that layout
from the patch's own before-images. The patched build, a few bytes larger, is `wheels-3`.

**The CI traps it would have hit.** The native cache key named only the OS, so an Apple Silicon tree restored on an Intel
runner would have left arm64 objects that Ninja saw as up to date: arm64 helpers in an Intel app ("Bad CPU type"). Keys
name the processor now, and the macOS presets name the architecture (`macos-arm64`, `macos-x86_64`), each with its own
tree, which also keeps a Rosetta shell from mixing them. `audit_bundle.py` checked for arm64 in every file; it checks
the build's architecture now (`--arch`).

**No depth environment.** PyTorch's last Intel Mac wheels are 2.2.2 (2024); the environment pins 2.14. A second set of
pins for Intel Macs (Python 3.12, numpy below 2, an older Transformers, a torch with known `torch.load` advisories) would
cost more than it gives, so the installer reports `unavailable()`, which Setup, the command line, the tools' notices
and Photo Hatching all show before anything starts.

**When the Intel runner goes (fall 2027).** Apple Silicon runners have Rosetta. An x86_64 uv Python
(`uv python install cpython-3.14-macos-x86_64`) can freeze the app there, `native/build.py --arch x86_64` builds the
helpers, and the suite and self-test run translated. That proves less than a real Intel CPU (no AVX quirks, Rosetta's
own floating point), so `docs/PLATFORMS.md` would have to say so. Or Intel support ends, which `required-environments`
may force sooner: the lock fails the day a dependency drops Intel Macs.

## Running the tests

- With Linux's `offscreen` Qt plugin the 3D views do not draw, so CI uses `xcb` under Xvfb with
  `LIBGL_ALWAYS_SOFTWARE=1`, and `cocoa` on macOS. `offscreen` next to a display gets an OpenGL that fails or crashes, so
  `_isolate` hides the display from Qt whenever it runs offscreen.
- Every test module starts with `import _isolate`, which keeps settings and caches out of real profiles on every OS
  (`ATLAS_TOOLKIT_HOME`). `tests/test_portability.py` checks this.
- CI runs every OS and the oldest Python on every pull request (public runners are free); testing locally first
  still saves waiting.
