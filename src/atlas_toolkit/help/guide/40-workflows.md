---
key: workflows
title: Workflows
icon: pipeline
summary: Chain tools into one visual pipeline and run it over many files at once.
keys: Ctrl+3 · Tab · P · L · F · M · B · Ctrl+Shift+W · Ctrl+Shift+D
go: Open Workflows
---
## What it is for

A workflow runs several tools one after the other, for example: a model → Mesh Shatter → Hatch Maker → Overlap Cleaner
→ Save. Build it once, then run it on any number of files. Only **Save** steps write files; everything in between
stays in a cache, so steps that did not change are not run again.

## Getting started

1. Add steps from the list on the left: drag them onto the canvas, or double-click to add one already connected to the selected step. **Tab** adds a step at the cursor.
2. Connect steps by dragging from a step's output dot to another step's input.
3. Select a step to set it up, with the same presets and settings as on its tool's page. **Aim in tool…** opens its file in the tool to frame the view.
4. Add files in the **Inputs** tab, then press **Check**. It lists anything that would stop the run.
5. Press **Run**. Each ticked file goes through the whole chain.

## Shaping a run

- **Turn a step off** with its tick box (or **M**): it and everything after it do not run. Right-click › **Only the Saves after this step** runs one branch.
- **Bypass** a step (**B**): it is skipped and its input goes straight on, to leave out a Remesh or a cleaning step.
- **This file only** (right-click a setting's name) gives one file its own value; a view (Aim, plane, painted area) is always each file's own.
- **New variation** runs again with new random seeds and keeps every result.

## Several workflows

The strip of tabs above the workflow's name holds every workflow of the project: **+** or **Ctrl+N** adds one,
**Ctrl+PgUp** and **Ctrl+PgDn** switch. With two or more, the arrows beside the strip step through them and the list
button with their number (**Ctrl+Shift+W**) shows them all. One runs at a time, while the others can be shown and
edited.

The step list can have its own order of tool groups (**Setup › General › Tool groups › Workflows tab**); while
**Same order as the Tools tab** is ticked, it follows the Tools tab.

## More room for the settings

The **workflow controls** under a step's settings fold to one line with the arrow on their title row (the next thing
to do stays on it), or move to a small window of their own with the button beside it (**Ctrl+Shift+D**), so the
settings get the whole height. Close that window to put them back.

> **Tip.** **Preview** (**P**, or double-click a step) shows that step's result without running the rest, so you can
> tune a chain step by step before running it on every file.

## Good to know

- **Ctrl+Alt+S** saves the workflow in the library as an `.atlasflow` file, to reuse in other projects; **Ctrl+S** saves the whole [project](guide:project).
- **L** lays the steps out, **F** fits them in view. **Stacked** and **Side by side** arrange the canvas and the preview.
- Right-click empty canvas › **Canvas background** picks its colour and grid.
- **Ctrl+Z** and **Ctrl+Y** undo and redo.
