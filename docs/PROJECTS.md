# Atlas projects

An Atlas project (`.atlasproject`) keeps a whole working session in one file, to save, back up and open again: the
tools in use with their input files, their settings, each file's own view (Aim, plane, painted area…) and the output
settings, plus the open workflow with the files of its batch. Input files are **referenced, not copied**: the
project names where they are.

The code is `src/atlas_toolkit/core/project.py` (no Qt: the format, finding files again, back-ups, the autosave,
the recent list, `atlas-toolkit project check`) and `src/atlas_toolkit/ui/project.py` (the Project tab, the session
it captures from the pages, opening and saving). `ui/project_files.py` is the missing-files dialog.

## In the app

- The **Project** tab (left of Home) has New, Open…, Save, Save as…, Back-ups… and Show in folder; the recent
  projects (ten, plus the ones you pin; right-click to pin, show or remove); what the project holds; its files, each
  found or missing, with **Locate…** and **Find missing files…**; and the author and notes saved in the project.
- **Ctrl+S** saves the project, **Ctrl+Shift+S** saves it as, **Ctrl+Shift+O** opens one, from any page. (The
  Workflows page saves its workflow in the library with Ctrl+Alt+S.) The window's title shows the project's name and
  `*` while it has unsaved changes.
- **Opening a project replaces the session.** Tool pages the project does not name lose their files, the Workflows
  page shows the project's workflow, and the app goes to the page the project was saved on. A saved project with
  unsaved changes asks first.
- **A tool joins the project when you use it:** when you add files to it, or change one of its settings, its
  Output or its preset. Opening a tool, looking at it or its remembered settings never count. A tool whose list you
  empty and whose settings are back to how you found them leaves by itself; right-click › **Remove from project**
  in "In this project" takes one out by hand (its files leave its list, the files themselves stay, and it keeps its
  settings as the tool's last ones). Tools that came with an opened project stay until removed by hand.
- **New** empties the tools' lists and closes the workflow; the tools keep the settings they had, as when the app
  starts.
- **Back-ups:** each save keeps the version before it (the last ten), in the data folder's `projects/backups`.
  Back-ups… opens one as an untitled copy; the project file is not changed until you save.
- **Recovery:** while the session has unsaved changes, the app keeps a copy (`projects/autosave.atlasproject` in
  the data folder). It is removed when you save, start a new project, open another or quit normally. If the app did
  not close properly, the next start offers to recover it. An untitled session does not ask to be saved when you quit.
- Setup › General › Open at start can reopen **the last project**. Projects also open from the command line
  (`atlas-toolkit show.atlasproject` or `--project`), by dropping them on the window, and by double-clicking them
  where the installer registered the type.

## Missing files

Each path is kept absolute, and also relative to the project's folder with the file's size and modification time.
When a project opens:

1. If the project file is where it was saved, a file is looked for at its absolute path, then relative to the
   project. If the project has moved, the relative path comes first: the files probably travelled with it (a folder
   copied to another drive or computer). A path written on another system (a Windows path read on Linux) is only
   found through its relative path or a search.
2. Files found somewhere else are used from there; the project then has changes to save (the new paths).
3. If files are still missing, a dialog lists them, with the tools and workflow steps that use them.
   **Locate…** points to one file, and the others that moved the same way (the same folder shift, or beside it)
   are found too. **Search a folder…** looks for all of them by name in a folder and the folders inside it; a file
   of the same size wins. **Open without them** opens the project anyway; **Cancel** leaves the session as it was.
4. A file still missing stays in its list as **Missing** (in red). It is never read or run: Run and Preview leave it
   out and say so. A file setting (Shape Cutter's shape file, Photo Hatching's depth map…) that names a missing file
   keeps Run off until it is chosen again. A workflow whose fixed input is missing fails Check; batch files that are
   missing are skipped. Right-click › Locate… on a Missing row, or the Project page's file list, finds it later.

Output folders are listed apart, under **Output folders**, and only where they are used (a tool's Output set to
**In a folder**, a workflow Save that writes to a folder). One that does not exist is not a missing file: a run
makes it.

## The file

JSON, UTF-8, the family of `.atlasflow` and `.atlaspreset`. A project is small (paths and values), so a binary or
compressed form would gain nothing, while JSON can be read, compared and mended by hand, and parsing it runs no code.

```json
{
  "format": "atlas-toolkit.project",
  "format_version": 1,
  "readable_by": 1,
  "toolkit": "2.6.0",
  "name": "winter-show",
  "author": "Studio Plotter",
  "notes": "Plates for the winter show.",
  "created": "2026-11-26T10:12:03+0000",
  "saved": "2026-11-26T11:40:51+0000",
  "saved_as": "C:/Plots/winter-show/winter-show.atlasproject",
  "page": "tool:svg-shape-cutter",
  "files": {
    "C:/Plots/winter-show/in/plate-a.svg": {"rel": "in/plate-a.svg", "size": 48211, "mtime": 1795689102.5}
  },
  "tools": [
    {
      "tool": "svg-shape-cutter",
      "tool_version": "1.3.0",
      "values": {"shape_source": "file", "shape_file": "C:/Plots/winter-show/shapes/circle.svg"},
      "inputs": [{"path": "C:/Plots/winter-show/in/plate-a.svg"}],
      "selected": "C:/Plots/winter-show/in/plate-a.svg",
      "output": {"mode": "folder", "dir": "C:/Plots/winter-show/out", "name": "cut-{stem}", "format": ""}
    }
  ],
  "workflows": [
    {"workflow": {"format": "atlas-toolkit.workflow", "version": 1, "name": "Clean", "nodes": [], "edges": []},
     "source": "", "batch": ["C:/Plots/winter-show/in/plate-a.svg"]}
  ]
}
```

- `author` (from 2.6.0) and `notes` are free text from the Project page; either may be absent.
- `workflows` holds every workflow of the project in the order of the Workflows page's tabs, and `active_workflow`
  (from 2.6.0, default 0) is the one shown; an index out of range reads as the nearest one. A workflow belongs to a
  project once it has a step or a file: an empty tab is not saved. A workflow this version cannot read (a newer
  `.atlasflow` format) is kept as it was read, shown as a greyed tab that cannot be edited or run, and written back
  unchanged. Two workflows of the same name are told apart in the files list as "Clean (1)", "Clean (2)".
- `values` are the tool's settings in their saved form (`Param.to_json`, or `"auto"`); an input's own `values` hold
  only its per-file settings (`Param.per_input`), and only when that file was given its own.
- `output` is the page's Output: next to each file or in a folder, the File name template and the format.
- A workflow is its `.atlasflow` document unchanged, with `source` (the library file it was opened from, if any)
  and `batch` (the files to run on). Its `per_file` holds each batch file's own step settings
  (`{file: {step id: {key: value}}}`: its Aim, plane, or a setting made its own); a library `.atlasflow` never has
  it. Its keys are file paths, found and relinked like the others.
- `files` is written on every save from the paths above; readers use it to find files that moved.

## How the format grows

New tools, settings and workflows arrive in later versions; the format is made so that this never breaks a project.

- **Unknown keys are kept.** A reader ignores keys it does not know at every level (the project, a tool, an input, a
  workflow, a file entry) and writes them back unchanged, so a project saved by a newer version and re-saved by an
  older one keeps the newer parts.
- **Tools change, projects still open.** A tool's values load through `Tool.load_values`: its `migrate` hook (with
  the version that saved them), renamed settings (`former=`, `former_values=`), then each value checked. A value
  that no longer fits gets the default and is reported in the log; it never stops the project from opening. A tool
  renamed since (`Tool.aliases`) is found by its former id.
- **A tool this app does not have** (a plug-in not installed here, a tool from a newer version) is kept in the
  project as it was saved and written back on the next save; the Project page lists it as not available.
- **`format_version` changes only for a change older readers would get wrong.** Adding keys is not one. A breaking
  change bumps `format_version` and adds a step to `MIGRATIONS` in `core/project.py` (`n → n + 1`), so older files are
  brought up to date as they are read.
- **`readable_by`** is the oldest format version that can still use the file. A project with a newer
  `format_version` opens if `readable_by` is not above the app's own (with a note that some parts are not used);
  otherwise it is refused with a message to update the app.
- Reserved: a *packed* project (a zip holding `project.json` and the input files, to archive a project with its
  files) under the same extension. Today's reader recognises a zip and says it needs a newer version.

## Command line

```bash
atlas-toolkit project check winter-show.atlasproject
```

lists the project's tools, its workflow and every file with where it was found. The exit code is 0 when every file is
found, 1 when one is missing and 2 when the project cannot be read.

## For developers

- A tool needs nothing extra to be saved in a project: `ToolPage.session_state` / `restore_session` work from the
  contract alone. A setting that holds a path must be a `FileRef`, so projects can find and relink it.
- New fields go in as optional keys with a default when absent. Never reuse a key with a new meaning.
- Tests: `tests/test_project.py` (the format, values, paths, back-ups, the CLI) and `tests/test_project_gui.py`
  (the app: save and open, missing files, Locate, shortcuts, recovery).
