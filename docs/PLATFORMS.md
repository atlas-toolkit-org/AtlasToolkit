# Supported platforms

Where Atlas Toolkit runs, what sets each limit, and how much of it has really been proven.

| Platform | Needs | Installer | Status |
|---|---|---|---|
| Windows | Windows 10 or 11, x64 | Setup `.exe`, portable `.zip` | **Full support.** Automated, and used by hand with a real GPU |
| Linux | x86-64, glibc 2.34 or later, X11 or Wayland | `.deb`, `.rpm`, `.AppImage` | **Full support.** Automated on clean systems with software OpenGL; not yet tried on a real Linux desktop |
| macOS | macOS 15 or later, Apple Silicon | `.dmg` | **Automated, and used by hand on a remote Mac.** A local GPU not yet proven; see below |
| macOS | macOS 15 or later, Intel (x86-64) | `.dmg` | **Automated only** (from 2.6.3), never run on a real Intel Mac. No depth environment; see below |

That covers Ubuntu 22.04 and later, Debian 12 and later, Fedora, and RHEL, Rocky and AlmaLinux 9 and later. On Intel,
macOS 15 runs on Macs from 2018 to 2020 (MacBook Air 2020, MacBook Pro 2018 and later, iMac 2019 and later, Mac mini
2018, iMac Pro, Mac Pro 2019).

**Not supported:** Linux on arm64 and Windows on arm64.

## Where the limits come from

They are set by the libraries the app is built on, not chosen. `[tool.uv] required-environments` in `pyproject.toml` makes a library that drops a supported platform fail when the lock is refreshed.

| Limit | Set by |
|---|---|
| macOS 15 | `rasterio` 1.5.2 ships `macosx_15_0` wheels only |
| glibc 2.34 | `PySide6-Essentials` 6.12 on x86-64 |
| No Linux arm64 | `pynanoinstantmeshes` 0.0.3 and `embreex` have no wheel for it |
| No depth environment on Intel Macs | PyTorch has made nothing for Intel Macs since 2.2 (the environment pins 2.14). The app says so in Setup, on the command line and in Photo Hatching, and the photo tools use a depth-map file or a rough depth instead |
| Intel Macs need Atlas's own `pynanoinstantmeshes` wheel | Upstream publishes none for them, and PyPI's 0.0.3 source can't be built (it lacks files its bundled TBB needs). `wheels.yml` builds it from upstream's matching commit, proves the source equal to the sdist file for file, applies one fix (a lost wake-up that could leave a call waiting for ever) and attests it. It lives on the pre-release `wheels-3`, pinned by hash in `uv.lock` |
| Python 3.12 to 3.14, from source | `requires-python` in `pyproject.toml`. Builds are frozen on 3.14 |

## What has been proven

**Every platform, on every pull request (CI):** the whole test suite, a frozen build that passes `self-test --strict` with every helper started, a bundle audit, and `scripts/install_test.py` on the real installer.

The install test checks the following:

- The 3D view really draws, counted in colours in the pane.
- Nothing keeps running after the window is killed.
- Uninstalling leaves nothing behind and keeps the user's settings.

| | Automated | By hand | Still unproven |
|---|---|---|---|
| **Windows** | `windows-2025`, with no GPU, so through Qt's software renderer | Windows 11 on an NVIDIA GPU: the app, its tools and the 3D views. The installer has been compiled but not run by hand. The portable ZIP (2.6.5): run by hand from a folder that moved and from a USB drive whose letter changed, with the CUDA 13.0 depth environment in it | Other GPU makers |
| **Linux** | Clean Ubuntu 22.04, 24.04, 26.04, Debian 12, Fedora 45, Rocky 9. X11 under Xvfb everywhere, Wayland under headless Weston where the distribution has it. Mesa's software OpenGL | Not yet | A real desktop session, its menus and file associations, real GPU drivers (NVIDIA's proprietary one especially) |
| **macOS** | `macos-15` (Apple Silicon) and `macos-15-intel`: the whole suite, Cocoa start, workers, helpers, minimum-version and architecture audit, signature, disk image cycle, command-line link. On Intel, the depth step proves the app's refusal. The Intel `.dmg` is also installed and tested on `macos-15` through Rosetta: `self-test --strict`, the 3D view, the install cycle, and a depth refusal that points to the Apple Silicon disk image | 2.3.1 on a remote Mac mini M4 (Scaleway, macOS 15, 16 GB), with the GPU not fully available: the `.dmg` installs, the app runs, the drawing tools render and the 3D preview draws. The depth environment installs from the app, and Photo Hatching runs on the CPU with all three models, whose weights downloaded completely at the first render | A local GPU drawing (Metal), Retina scaling, trackpad gestures, Gatekeeper on a downloaded file, Finder and Dock behaviour, GPU depth estimation (MPS). **Intel:** anything on a real Intel Mac, its Intel or AMD graphics and its speed |

GitHub's Mac runners have no GPU. They draw with Apple's software renderer, and the 3D check there is soft: it reports a blank pane without failing. The remote Mac above showed the app working, but through a remote session without the full GPU, so a local GPU has still not been seen drawing. `docs/dev/macos-verification.md` is the checklist that closes this gap in a few hours on any Apple Silicon Mac used locally. Until someone runs it, the items in the last column stay unproven.

GPU depth estimation on macOS stays opt-in for the same reason (`ATLAS_DEPTH_DEVICE=mps`), and it runs on the CPU by default.

## How long Intel Macs can last

Intel Mac support has an end the project does not choose:

- **CI:** `macos-15-intel` is the last Intel image GitHub offers, supported until fall 2027 (August 2027 at the earliest).
  After that, Intel builds could still be made and tested on Apple Silicon runners under Rosetta (an x86_64 Python, and
  `native/build.py --arch x86_64`), which is not the same as a real Intel Mac.
- **Apple:** macOS 26 is the last macOS for Intel Macs, and Rosetta is being wound down after macOS 27.
- **Libraries:** NumPy's platform policy expects to drop Intel Macs around 2027 or 2028, Python has moved them to its
  second tier, and PyTorch and Anaconda have already left. Blender 4.5 LTS is the last Blender for them (Melt needs
  4.2 or later), maintained until July 2027.
- **What warns first:** `required-environments` in `pyproject.toml` makes the lock fail the day a dependency drops Intel
  Macs. Then there are three choices: hold that dependency back for every platform, pin an older one for Intel Macs only,
  or end Intel support.

**The depth environment's installer** (Setup › Components › Install…) is proven as follows:

- **CI, every release, all three OSes, on the frozen app:** the real CPU install, a model run, Photo Hatching with model depth, a reinstall and Remove (`scripts/dev/depth_install_test.py`). On Windows also in a portable copy whose folder then moves. The runners have no GPU, so this also proves the "no NVIDIA card" path.
- **By hand:** the CUDA 13.0 build on Windows 11 with an RTX 5070 Laptop GPU (driver 595), detected, installed and proven on the GPU.
- **By hand on a Mac:** the CPU install on a remote Mac mini M4 (macOS 15), with Photo Hatching run on all three models; their weights downloaded completely at the first render.
- **Not yet proven:** the CUDA 12.6 build on a real older card, a Linux desktop with NVIDIA's driver, and GPU depth on a Mac (MPS).

## Graphics

The 3D views need OpenGL 2.0 or later from the system or from Qt.

- **Windows with no usable driver** (a virtual machine, some Remote Desktop sessions): Qt's bundled software renderer draws them. It is slower, and enough for previews.
- **Linux:** Mesa's software renderer works if the driver cannot start.
- **If OpenGL really can't work,** a 3D view shows a message in its place. The numeric settings and every tool's output still work, because tools compute without OpenGL.

## Unsigned installers

Nothing is signed by a trusted certificate yet, since that depends on the distribution model. Windows may show a SmartScreen warning, and macOS requires **Open Anyway** on the first start. `docs/install/` explains both, and `docs/PACKAGING.md` has the recipe for signing later.
