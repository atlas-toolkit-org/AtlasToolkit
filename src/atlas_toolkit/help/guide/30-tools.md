---
key: tools
title: Tools
icon: process
summary: A tool's page: its files, a live preview, presets and settings, and where the outputs go.
keys: Ctrl+O · Ctrl+Enter · Esc
go: Open the last tool
---
## What it is for

Every tool works the same way, so learning one teaches them all. The **Tools** tab shows the last tool you used; the
tool list on the left, Home and the search box open any other. The [Tools](help:tools) tab of this window lists every
tool with its settings.

## Getting started

1. Add files: drop them on the page, press **Ctrl+O**, or click **Library…** to pick from your assets and the model catalogue.
2. Select a file to see it in the preview. SVG tools redraw as you change a setting; mesh tools have **Preview**, a trial run of the selected file.
3. Pick a preset or change the settings on the right. Hover over a setting's name for what it does.
4. Check **Output**: next to each file or in a folder of your choice, and the file name.
5. Press **Run** (**Ctrl+Enter**). Every ticked file is processed; **Esc** cancels.

## The page

- **Inputs**: the queue of files, each with its status and a few numbers. Untick a file to leave it out of the run; the chevron beside INPUTS folds the queue for a wider preview.
- **Preview**: Before and After for drawings, the model in 3D for meshes. Wheel zooms, drag pans or orbits, double-click (or **0**) fits.
- **Aim**, **Plane** or **Shape** tab (some tools): set a view, a cutting plane or a shape on the model itself. Each file keeps its own.
- **Inspector**: presets at the top, then the settings in sections, then Output. Settings are remembered between sessions.
- **Report** and **Log**: what the last run did, in numbers and words.

## Presets

- **Presets** lists your own presets, then each preset pack you have loaded. The buttons beside it save the current settings as a preset, load or save preset files, and reset to the defaults.
- The free Basic pack gives every tool a tuned starting point; **Setup › Presets** manages packs.

> **Tip.** Drop a drawing made by Atlas back on its tool: it offers to restore the settings it was made with. Every
> output records the tool that made it.

## Good to know

- Originals are never changed. An output that exists is overwritten, kept or saved beside it, as **Setup › Outputs** says.
- Randomness is always seeded: the same **Seed** gives the same result; the dice button draws a new one.
- Right-click a saved output › **Send output to** opens it in another tool. Right-click a file to add it to the [Library](guide:library).
- A tool that needs a closed solid says when a model is not one, and offers **Repair Mesh**.
- Number fields: the triangles step a value (Shift ten times as far, Ctrl a tenth), or type one; a comma or a point both work.
