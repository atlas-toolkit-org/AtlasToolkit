# Installing Atlas Toolkit on Windows

Needs Windows 10 or 11, 64-bit. No administrator rights unless you install for all users.

Download the installer from [atlas-toolkit.org/download](https://atlas-toolkit.org/download/) or from the
[latest release](https://github.com/atlas-toolkit-org/AtlasToolkit/releases/latest) on GitHub. The current version is
**2.6.5**:

| File |
|---|
| [`AtlasToolkit-2.6.5-windows-x64-setup.exe`](https://github.com/atlas-toolkit-org/AtlasToolkit/releases/download/v2.6.5/AtlasToolkit-2.6.5-windows-x64-setup.exe) |
| [`AtlasToolkit-2.6.5-windows-x64-portable.zip`](https://github.com/atlas-toolkit-org/AtlasToolkit/releases/download/v2.6.5/AtlasToolkit-2.6.5-windows-x64-portable.zip): no installer, see [Portable version](#portable-version) |

Later versions keep these names with a new number. Each release also lists `SHA256SUMS.txt`, the checksum of
every file.

## Check the download

Optional, but it proves the file arrived whole and unchanged. In PowerShell, in the folder of the download:

```powershell
(Get-FileHash .\AtlasToolkit-2.6.5-windows-x64-setup.exe -Algorithm SHA256).Hash
```

The result must match the line for that file in `SHA256SUMS.txt` (PowerShell prints it in capitals; the letters are the same).

## Install

1. Run `AtlasToolkit-2.6.5-windows-x64-setup.exe`.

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
AtlasToolkit-2.6.5-windows-x64-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /TASKS=association,path
```

Use `/ALLUSERS` instead of `/CURRENTUSER` from an elevated prompt. To remove it, run `unins000.exe /VERYSILENT` in the install folder.

## Portable version

The portable ZIP is the same app without an installer. It keeps its settings beside the program, so it can live on a USB drive or on a computer where you can't install anything.

| | Installer | Portable ZIP |
|---|---|---|
| Start Menu entry, opening projects by double-click, PATH | Yes | No |
| Settings, presets, history | In your Windows profile | In `AtlasToolkit-data`, beside the program |
| Updating | Run the new installer | Replace the program files yourself |
| Moving to another folder or drive | No need | Works, but see the depth environment below |

Choose the installer unless you have a reason not to. An installed Atlas and a portable one keep separate settings; **Setup › Storage › Export…** takes them from one to the other.

### Start it

1. Right-click the ZIP, choose **Extract All** and change the suggested folder to a short one that you can write to, such as `C:\Apps`: the folder Windows suggests inside Downloads is too long for the depth environment. Not `C:\Program Files`, and not a folder that syncs, such as OneDrive (on many computers the Desktop and Documents are in it).
2. Run `Atlas Toolkit.exe` in the extracted folder, with every other file left beside it. Don't start it from inside the ZIP, WinRAR or 7-Zip: they use a temporary folder, and your settings go with it.

It is not signed yet either, so Windows may say "Windows protected your PC": choose **More info**, then **Run anyway**.

### Take care of these

- **Moving the folder can stop the depth environment** (Photo Hatching), and so can another drive letter. Atlas repairs it when it can. If it does not start, install it again from **Setup › Components**. It adds 1 to 4 GB to the folder, and each depth model about 1.4 GB more.
- **Blender, and folders or Library files on other drives,** may need locating again after a move or on another computer.
- **Don't share your copy.** `AtlasToolkit-data` holds your history, file paths, presets and preset packs. Give people the original ZIP.
- **Close Atlas before you move the folder or unplug the drive.**

Atlas says so at the start when it can't save, when files of two versions are mixed, when `AtlasToolkit-data` is missing and when a move broke something.

### Update or remove it

To update, close Atlas, delete everything in its folder except `AtlasToolkit-data`, then extract the new version into the same place. Extracting over the old files mixes two versions.

To remove it, delete the folder. Windows and the graphics driver keep records of their own about programs that ran, so portable does not mean traceless.

Any other copy turns portable the same way: put a folder named `AtlasToolkit-data` next to the program.

## Other programs

Most tools need nothing else. A few use programs Atlas Toolkit doesn't include: Melt needs Blender, and Photo Hatching's depth models need the depth environment. The app's **Setup › Components** page shows what it found and how to add the rest; the depth environment installs from there with one button (**Install…**), with no Python of your own, and shows the download size, disk space and time before it starts.

## Troubleshooting

**The 3D views are blank.** Update your graphics driver. Over Remote Desktop or in a virtual machine there may be no OpenGL at all, and the 3D previews need it.

**The whole desktop drags after a long session, even with Atlas closed.** Press **Win+Ctrl+Shift+B**: Windows restarts the graphics driver (the screen flickers once) and the desktop is quick again, with no need to restart the computer. Update the graphics driver (on a laptop with two graphics cards, both of them). Since 2.6.2 Atlas asks much less of the driver, and quitting with a Model viewer open no longer leaves Atlas running out of sight. If it comes back, please [open an issue](https://github.com/atlas-toolkit-org/AtlasToolkit/issues) saying how long the session was and what you were doing.

**`atlas-toolkit` is not recognized.** Restart the terminal, or reinstall with the PATH option on.

**The installer says the app is running.** Close Atlas Toolkit, including any job still running, and try again.
