#!/usr/bin/env python3
"""
desktop_probe.py - Is the Windows desktop slow right now? Times what a person feels, every few seconds, from outside
the app: no Qt, no Atlas, only the standard library. Made for the slowdown where the whole desktop drags after a long
Atlas session and only a graphics driver reset (Win+Ctrl+Shift+B) or a reboot brings it back (scripts/dev/gl_stress.py
drives the app meanwhile).

Each sample measures:
  flush_*   DwmFlush() intervals over 60 frames: the compositor's own frame time (8.3 ms at 120 Hz, 16.7 at 60 Hz)
  window_ms create a window, show it, wait for two composed frames, destroy it
  move_ms   move a window and wait for the frame that shows it, averaged over 10 moves
  shell_ms  a message round trip to the taskbar (explorer)
  blit_ms   copy 1000x700 pixels of the composed desktop
and the kernel memory pools, dwm.exe's memory and, with --gpu, the GPU memory per adapter of dwm.exe and of --pid.

    python scripts/dev/desktop_probe.py [--every 30] [--minutes 0 (until --stop-file appears)] [--out FILE.csv]
           [--gpu] [--pid PID] [--once]

Windows only. Prints one line per sample and appends it to the CSV.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import json
import os
import statistics
import subprocess
import sys
import time
from ctypes import wintypes as W
from pathlib import Path

if sys.platform != "win32":
    sys.exit("desktop_probe.py measures the Windows desktop; it does nothing elsewhere.")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
psapi = ctypes.WinDLL("psapi", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.CreateWindowExW.restype = W.HWND
user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
user32.SendMessageTimeoutW.restype = LRESULT
user32.SendMessageTimeoutW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT,
                                       ctypes.POINTER(ctypes.c_size_t)]
user32.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
user32.GetDC.restype = W.HDC
gdi32.CreateCompatibleDC.restype = W.HDC
gdi32.CreateCompatibleDC.argtypes = [W.HDC]
user32.GetDC.argtypes = [W.HWND]
user32.DestroyWindow.argtypes = [W.HWND]
user32.UpdateWindow.argtypes = [W.HWND]
gdi32.CreateCompatibleBitmap.restype = W.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.argtypes = [W.HDC, W.HGDIOBJ]
gdi32.SelectObject.restype = W.HGDIOBJ
gdi32.BitBlt.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.HDC, ctypes.c_int,
                         ctypes.c_int, W.DWORD]
gdi32.DeleteObject.argtypes = [W.HGDIOBJ]
gdi32.DeleteDC.argtypes = [W.HDC]
user32.ReleaseDC.argtypes = [W.HWND, W.HDC]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR)]


class PERFORMANCE_INFORMATION(ctypes.Structure):
    _fields_ = [("cb", W.DWORD)] + [(n, ctypes.c_size_t) for n in (
        "CommitTotal", "CommitLimit", "CommitPeak", "PhysicalTotal", "PhysicalAvailable", "SystemCache",
        "KernelTotal", "KernelPaged", "KernelNonpaged", "PageSize")] + [
        ("HandleCount", W.DWORD), ("ProcessCount", W.DWORD), ("ThreadCount", W.DWORD)]


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [("cb", W.DWORD), ("PageFaultCount", W.DWORD)] + [(n, ctypes.c_size_t) for n in (
        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
        "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
        "PrivateUsage")]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD), ("cntThreads", W.DWORD),
                ("th32ParentProcessID", W.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", W.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


_proc = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
_CLASS = "AtlasDesktopProbe"
_wc = WNDCLASSW(lpfnWndProc=_proc, hInstance=kernel32.GetModuleHandleW(None), lpszClassName=_CLASS,
                hbrBackground=gdi32.GetStockObject(0))
user32.RegisterClassW(ctypes.byref(_wc))
WS_POPUP, WS_VISIBLE, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000000, 0x10000000, 0x80, 0x08000000
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x4, 0x10


def ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


def pump() -> None:
    msg = W.MSG()
    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def flush_stats(frames: int = 60) -> dict:
    ts = []
    for _ in range(frames + 1):
        dwmapi.DwmFlush()
        ts.append(time.perf_counter())
    d = sorted((b - a) * 1000 for a, b in zip(ts, ts[1:]))
    return {"flush_mean": statistics.fmean(d), "flush_p95": d[int(len(d) * .95)], "flush_max": d[-1]}


def window_ms(x: int, y: int) -> float:
    t0 = time.perf_counter()
    h = user32.CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, _CLASS, "probe", WS_POPUP | WS_VISIBLE,
                               x, y, 600, 400, None, None, _wc.hInstance, None)
    user32.UpdateWindow(h)
    pump()
    dwmapi.DwmFlush()
    dwmapi.DwmFlush()
    took = ms(t0)
    user32.DestroyWindow(h)
    pump()
    return took


def move_ms(x: int, y: int, moves: int = 10) -> float:
    h = user32.CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, _CLASS, "probe", WS_POPUP | WS_VISIBLE,
                               x, y, 300, 200, None, None, _wc.hInstance, None)
    pump()
    dwmapi.DwmFlush()
    t0 = time.perf_counter()
    for i in range(moves):
        user32.SetWindowPos(h, None, x + 20 * (i % 2), y, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        pump()
        dwmapi.DwmFlush()
    took = ms(t0) / moves
    user32.DestroyWindow(h)
    pump()
    return took


def shell_ms() -> float:
    tray = user32.FindWindowW("Shell_TrayWnd", None)
    if not tray:
        return float("nan")
    out = ctypes.c_size_t()
    t0 = time.perf_counter()
    ok = user32.SendMessageTimeoutW(tray, 0, 0, 0, 0x2, 5000, ctypes.byref(out))      # WM_NULL, SMTO_ABORTIFHUNG
    return ms(t0) if ok else 5000.0


def blit_ms() -> float:
    screen = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, 1000, 700)
    old = gdi32.SelectObject(mem, bmp)
    t0 = time.perf_counter()
    gdi32.BitBlt(mem, 0, 0, 1000, 700, screen, 0, 0, 0x00CC0020)       # SRCCOPY
    took = ms(t0)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(None, screen)
    return took


def memory() -> dict:
    pi = PERFORMANCE_INFORMATION(cb=ctypes.sizeof(PERFORMANCE_INFORMATION))
    psapi.GetPerformanceInfo(ctypes.byref(pi), pi.cb)
    page = pi.PageSize / 2 ** 20
    return {"nonpaged_mb": pi.KernelNonpaged * page, "paged_mb": pi.KernelPaged * page,
            "commit_mb": pi.CommitTotal * page, "avail_mb": pi.PhysicalAvailable * page, "handles": pi.HandleCount}


def pids(name: str) -> list[int]:
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    entry = PROCESSENTRY32W(dwSize=ctypes.sizeof(PROCESSENTRY32W))
    found = []
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        if entry.szExeFile.lower() == name.lower():
            found.append(entry.th32ProcessID)
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return found


def process_memory(pid: int) -> tuple[float, float]:
    h = kernel32.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return float("nan"), float("nan")
    c = PROCESS_MEMORY_COUNTERS_EX(cb=ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX))
    ok = psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb)
    kernel32.CloseHandle(h)
    return (c.WorkingSetSize / 2 ** 20, c.PrivateUsage / 2 ** 20) if ok else (float("nan"), float("nan"))


GPU_QUERY = r"""
$n=@{}; Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\DirectX' -EA SilentlyContinue | % { $p=Get-ItemProperty $_.PSPath;
 if($p.Description -and $p.AdapterLuid){$l=[int64]$p.AdapterLuid; $n[('luid_0x{0:X8}_0x{1:X8}' -f ($l -shr 32),($l -band 0xFFFFFFFF))]=$(
 if($p.Description -match 'NVIDIA'){'nvidia'}elseif($p.Description -match 'Intel'){'intel'}else{'other'})}}
$rows = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory | % {
 $g='?'; foreach($k in $n.Keys){ if($_.Name -match $k){$g=$n[$k]} }
 if($_.Name -match 'pid_(\d+)_'){ [pscustomobject]@{pid=[int]$Matches[1]; gpu=$g; ded=[math]::Round($_.DedicatedUsage/1MB);
 shr=[math]::Round($_.SharedUsage/1MB)} } })
$d = Get-Process dwm -EA SilentlyContinue | Select-Object -First 1
@{rows=$rows; dwm_private=[math]::Round($d.PrivateMemorySize64/1MB); dwm_ws=[math]::Round($d.WorkingSet64/1MB)} |
 ConvertTo-Json -Compress -Depth 4
"""


def gpu_memory(watch: dict) -> dict:
    """GPU memory (dedicated + shared, MB) on each adapter for the named processes {label: pid}."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", GPU_QUERY], capture_output=True, text=True,
                             timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        data = json.loads(out or "{}")
    except Exception:
        return {}
    rows = data.get("rows") or []
    rows = rows if isinstance(rows, list) else [rows]
    found = {"dwm_private_mb": data.get("dwm_private", float("nan")), "dwm_ws_mb": data.get("dwm_ws", float("nan"))}
    for label, pid in watch.items():
        for gpu in ("nvidia", "intel"):
            found[f"{label}_{gpu}_mb"] = sum(r["ded"] + r["shr"] for r in rows if r["pid"] == pid and r["gpu"] == gpu)
    return found


def safely(fn, *args, default=float("nan")):
    """One measurement that fails must not end the watch: it reads as nan, and the error goes to stderr."""
    try:
        return fn(*args)
    except Exception as e:                                   # noqa: BLE001
        print(f"{fn.__name__}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return default


def sample(x: int, y: int, gpu: bool, watch_pid: int | None) -> dict:
    nan = float("nan")
    row = {"time": time.strftime("%Y-%m-%d %H:%M:%S")}
    row.update(safely(flush_stats, default={"flush_mean": nan, "flush_p95": nan, "flush_max": nan}))
    row["window_ms"] = statistics.median(safely(window_ms, x, y) for _ in range(3))
    row["move_ms"] = safely(move_ms, x, y)
    row["shell_ms"] = safely(shell_ms)
    row["blit_ms"] = statistics.median(safely(blit_ms) for _ in range(3))
    row.update(safely(memory, default={}))
    dwm = pids("dwm.exe")
    row["dwm_ws_mb"], row["dwm_private_mb"] = process_memory(dwm[0]) if dwm else (float("nan"),) * 2
    if watch_pid:
        row["app_ws_mb"], row["app_private_mb"] = process_memory(watch_pid)
    if gpu:
        watch = {"dwm": dwm[0]} if dwm else {}
        if watch_pid:
            watch["app"] = watch_pid
        row.update(gpu_memory(watch))
    return row


def line(r: dict) -> str:
    parts = [r["time"][11:], f"flush {r['flush_mean']:.1f}/{r['flush_p95']:.1f}/{r['flush_max']:.0f} ms",
             f"window {r['window_ms']:.0f}", f"move {r['move_ms']:.1f}", f"shell {r['shell_ms']:.1f}",
             f"blit {r['blit_ms']:.1f}", f"pools {r.get('nonpaged_mb', 0):.0f}/{r.get('paged_mb', 0):.0f}",
             f"dwm {r.get('dwm_private_mb', float('nan')):.0f}"]
    if "app_private_mb" in r:
        parts.append(f"app {r['app_private_mb']:.0f}")
    gpu = [f"{k[:-3]} {v}" for k, v in r.items() if k.endswith(("_nvidia_mb", "_intel_mb"))]
    if gpu:
        parts.append("gpu " + ", ".join(gpu))
    return " | ".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--every", type=float, default=30.0, help="seconds between samples")
    ap.add_argument("--minutes", type=float, default=0.0, help="stop after this long (0: until --stop-file)")
    ap.add_argument("--stop-file", help="stop when this file appears")
    ap.add_argument("--out", help="append samples to this CSV")
    ap.add_argument("--gpu", action="store_true", help="also GPU memory per adapter (a PowerShell call per sample)")
    ap.add_argument("--pid", type=int, help="also this process's memory (the app under test)")
    ap.add_argument("--at", default="100,100", help="screen position x,y for the test windows (default primary)")
    ap.add_argument("--once", action="store_true", help="one sample, then exit")
    a = ap.parse_args()
    x, y = (int(v) for v in a.at.split(","))
    end = time.monotonic() + a.minutes * 60 if a.minutes else None
    writer = None
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    while True:
        r = sample(x, y, a.gpu, a.pid)
        print(line(r), flush=True)
        if a.out:
            new = not Path(a.out).exists()
            with open(a.out, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(r), extrasaction="ignore")
                if new:
                    writer.writeheader()
                writer.writerow(r)
        if a.once or (end and time.monotonic() >= end) or (a.stop_file and os.path.exists(a.stop_file)):
            return 0
        if a.pid and not process_memory(a.pid)[0] == process_memory(a.pid)[0]:     # nan: the app has gone
            print("the watched process has exited", flush=True)
            return 0
        time.sleep(a.every)


if __name__ == "__main__":
    sys.exit(main())
