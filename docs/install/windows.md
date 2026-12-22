# Installing Atlas Toolkit on Windows

Needs Windows 10 or 11, 64-bit. No administrator rights unless you install for all users.

Download the installer from [atlas-toolkit.org/download](https://atlas-toolkit.org/download/) or from the
[latest release](https://github.com/atlas-toolkit-org/AtlasToolkit/releases/latest) on GitHub. The current version is
**2.6.4**:

| File |
|---|
| [`AtlasToolkit-2.6.4-windows-x64-setup.exe`](https://github.com/atlas-toolkit-org/AtlasToolkit/releases/download/v2.6.4/AtlasToolkit-2.6.4-windows-x64-setup.exe) |

Later versions keep these names with a new number. Each release also lists `SHA256SUMS.txt`, the checksum of
every file.

## Check the download

Optional, but it proves the file arrived whole and unchanged. In PowerShell, in the folder of the download:

```powershell
(Get-FileHash .\AtlasToolkit-2.6.4-windows-x64-setup.exe -Algorithm SHA256).Hash
```

The result must match the line for that file in `SHA256SUMS.txt` (PowerShell prints it in capitals; the letters are the same).

## Install

1. Run `AtlasToolkit-2.6.4-windows-x64-setup.exe`.

   The installer is not signed yet, so Windows may say "Windows protected your PC". Choose **More info**, then **Run anyway**.
2. Choose who it is for:

   | Choice | Folder | Needs an administrator |
   |---|---|---|
   | Just you (the default) | `%LOCALAPPDATA%\Programs\Atlas Toolkit` | No |
   | All users | `C:\Program Files\Atlas Toolkit` | Yes |
3. Choose the options you want:
   - **Desktop shortcut:** off by default.
   - **Open `.atlasproject` projects and `.atlasflow` workflows with Atlas Toolkit:** on by default.
   - **Add `atlas-toolkit` to PATH,** for the command line: off by default.

Atlas Toolkit then appears in the Start Menu.

## The command line

`atlas-toolkit.exe`, in the install folder, is the console version: it waits for the job, prints as it goes and returns an exit code.

```bat
atlas-toolkit list
atlas-toolkit describe svg-overlap-cleaner
```

If you did not add it to PATH, use the full path: `"%LOCALAPPDATA%\Programs\Atlas Toolkit\atlas-toolkit.exe" list`. A terminal that was already open needs restarting to see a new PATH.

## Upgrade

Run the newer installer. It replaces the old version in place, in the same folder, and keeps your settings. Close the app first, or the installer offers to close it.

## Uninstall

Go to **Settings > Apps > Installed apps > Atlas Toolkit > Uninstall**. This removes the program, its Start Menu entry, the file association and the PATH entry.

Your own files stay, so a later install finds them again. To remove those too, delete:

| Folder | What it holds |
|---|---|
| `%APPDATA%\AtlasToolkit` | Settings, presets, history, plug-ins and workflows |
| `%LOCALAPPDATA%\AtlasToolkit` | Caches and previews (`cache`), and the depth environment (`ml-runtime`, with its installer's tools in `ml-runtime-base`) |
| `%USERPROFILE%\.cache\huggingface\hub` | Photo Hatching's depth models, downloaded at their first use. Other apps that use Hugging Face may share this folder: delete only the `models--` folders of the depth models |

The app's **Setup › Components** page can remove the depth environment for you, and with it the downloaded models if you tick **Also delete the downloaded models**.

## Unattended install

```bat
AtlasToolkit-2.6.4-windows-x64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /TASKS=association,path
```

Use `/ALLUSERS` instead of `/CURRENTUSER` from an elevated prompt. To remove it, run `unins000.exe /VERYSILENT` in the install folder.

## Portable use

If a folder named `AtlasToolkit-data` sits next to the program, the app keeps everything there and leaves the profile folders alone. This suits the single `Atlas Toolkit.exe` from `scripts/build.py` on a USB drive. Don't use it inside `C:\Program Files`, which ordinary users can't write to.

- **Moving the folder can stop the depth environment,** and so can another drive letter. If it does not start, install it again from **Setup › Components**. Blender, and folders on other drives, may need locating again.
- **Don't share `AtlasToolkit-data`:** it holds your history, file paths, presets and preset packs.
- **Close Atlas before you move the folder or unplug the drive,** and keep it out of folders that sync, such as OneDrive.

## Other programs

Most tools need nothing else. A few use programs Atlas Toolkit doesn't include: Melt needs Blender, and Photo Hatching's depth models need the depth environment. The app's **Setup › Components** page shows what it found and how to add the rest; the depth environment installs from there with one button (**Install…**), with no Python of your own, and shows the download size, disk space and time before it starts.

## Troubleshooting

**The 3D views are blank.** Update your graphics driver. Over Remote Desktop or in a virtual machine there may be no OpenGL at all, and the 3D previews need it.

**The whole desktop drags after a long session, even with Atlas closed.** Press **Win+Ctrl+Shift+B**: Windows restarts the graphics driver (the screen flickers once) and the desktop is quick again, with no need to restart the computer. Update the graphics driver (on a laptop with two graphics cards, both of them). Since 2.6.2 Atlas asks much less of the driver, and quitting with a Model viewer open no longer leaves Atlas running out of sight. If it comes back, please [open an issue](https://github.com/atlas-toolkit-org/AtlasToolkit/issues) saying how long the session was and what you were doing.

**`atlas-toolkit` is not recognized.** Restart the terminal, or reinstall with the PATH option on.

**The installer says the app is running.** Close Atlas Toolkit, including any job still running, and try again.
