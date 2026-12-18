# Ribbon Look Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the I&I BIM Tools tab in Revit look like the store's ribbon picture: its groups and big buttons, pastel two-tone icons with I&I badges on the "More" menus, and a faint I&I watermark.

**Architecture:** pyRevit builds the ribbon from the folder tree, so the layout is a one-off re-filing of the 168 button folders plus `layout:` lists and short titles in bundle.yaml. Icons come from the existing `revit/icon-maker` with a new style. The watermark is a transparent PNG set as the Annotate panel's AdWindows `CustomPanelBackground` by a small library module that `startup.py` runs on a WPF timer until the tab exists.

**Tech Stack:** pyRevit 7.1 bundles (YAML), IronPython 2.7 (startup and lib), Node 20+ with @resvg/resvg-js 2.6.2 and @tabler/icons 3.59.0, Inno Setup (GitHub Actions), CPython 3 for the module's offline test.

**Spec:** `docs/superpowers/specs/2026-12-18-ribbon-look-design.md`

## Global Constraints

- Every tool keeps its folder name, script, tooltip and licence check; tools only move. 168 pushbutton folders before and after.
- A `.stack` holds at most 3 items; `layout:` entries are child folder names without the extension; separators are the quoted string `"---"`.
- Every bundle.yaml must parse with the strict `yaml@2` package (the CI step "Check every bundle.yaml reads as pyRevit reads it").
- Icons are 96 × 96 PNG written by `revit/icon-maker`.
- Watermark: "I&I", brand gold #E8C877 at about 16 % opacity, transparent background, about 2 : 1, letters in the top three quarters.
- Nothing in startup.py or the watermark module may stop Revit or pyRevit loading: every failure is caught and ends the attempt.
- This checkout is shared with another session editing the website and store. Commit only the paths each task names (`git commit -- <paths>`), and `git pull --rebase` before every push to main.

## Review Focus

1. Revit's light theme: the pastel icons and the gold watermark must stay visible but quiet on a light ribbon. Pinned in Task 2 (review sheet on #EEEEEE and #3B4453) and Task 3 (watermark preview on both).
2. A Revit or pyRevit where AdWindows refuses the brush (older versions, a renamed property): nothing may break, the attempt just ends. Pinned in Task 3 (`step` returns "failed" when setting the brush raises).
3. pyRevit Reload: startup.py runs again before the new tab is built, so the watermark must be painted again on the new panel. Pinned in Task 3 (`step` waits while the tab is missing, then paints).
4. Customers updating from the old layout: the installer must not leave the old 10 groups behind. Pinned in Task 4 (setup.iss keeps its [InstallDelete] of the tab folder; the owner's Revit check confirms 7 groups after updating over the old install).
5. A future button added to a folder but not to its `layout:` list: pyRevit appends it at the end, so it still appears. Accepted; the Task 1 check catches it for this change.

---

### Task 1: Re-file the buttons into the picture's layout

**Files:**
- Modify: everything under `revit/IandI.extension/I&I BIM Tools.tab/` (folder moves, new and removed containers, bundle.yaml layouts and titles)
- Modify: `revit/IandI.extension/README.md` (line 3: "10 panels" becomes "7 groups")
- Scratch, not committed: `<scratchpad>/ribbon/refile.mjs` (does the move), `<scratchpad>/ribbon/check.mjs` (the test), `<scratchpad>/ribbon/before.txt`

**Interfaces:**
- Produces: the tree below. Task 2 relies on the pulldown names (map.json keys `menu:<name>`) and on each button's top-level panel (its colour family).

**Target tree** (big buttons are pushbuttons placed directly in the panel; `→` gives the new `title:`; menus list their items in order):

```
Tab layout: Setup, Model, Annotate, Sheets, Interior, Issue, I&I

Setup.panel: A00 New Project ISO19650 → "New Project", A02 Levels from Excel → "Levels",
             A07 Project Units → "Project Units", A13 BIM Standards → "BIM Standards", Setup Menus, More Setup
  Setup Menus.stack: Template, Disciplines, Standards
    Template.pulldown: A14 01 Apply All … A14 18 Reset (all 18, numeric order)
    Disciplines.pulldown: Architecture, Structure, MEP, HVAC, Plumbing, Electrical, Fire Protection, Interior
    Standards.pulldown: Colors and Hatches, Filters, Import from Excel, Line Styles, View Templates, ---,
                        Check Model Errors, Update Existing Model, Validate Standards, ---,
                        Explain Dynamo Workflow, Export Standards
  More Setup.pulldown: A01, A03, A04, A05, A06, A08, A09, A10, A11, A12 (full folder names, numeric order)

Model.panel: Walls + Doors, B14 3D Model from Plan Image → "Plan to 3D", B07 Slabs on Columns → "Slab",
             B08 Roof from Lines or CAD → "Roof", Model Menus, More Model
  Walls + Doors.pulldown: B03, B04, B12, B13, B29, B30, B20
  Model Menus.stack: Structure, Openings, Stairs
    Structure.pulldown: B05, B19, B06, B40, B21, B16
    Openings.pulldown: B11, B15, B28
    Stairs.pulldown: B09, B10, B18, B24
  More Model.pulldown: B01, B02, B22, B23, B26, B17, B25, B27, ---, B31, B32, B34, B35, B37, B38, B39, ---,
                       3D and Elevations, B36 Pick Me, Column Control, Door Swing, Sill Height Check

Annotate.panel: D11 Auto Annotate → "Auto Annotate", D16 Auto Dimension Plan → "Auto Dimension", Annotate Menus
  Annotate Menus.stack: Tags, Dimensions
    Tags.pulldown: D11a … D11g
    Dimensions.pulldown: D16a … D16f

Sheets.panel: D01 Sheets from Excel List → "Sheets", D10 Sheets to Excel and Back → "Sheets to Excel",
              D15 Elevation Section Sheet → "Elevation Sheet", D14 Typical Details → "Typical Details", More Drawings
  More Drawings.pulldown: D02, D09, D08, D18, D19, D06, ---, D03, D03a, D03b, D03c, D17, D20, ---,
                          D04, D05, D12, D07, D13, ---,
                          Area Statement, Door Schedule, Window Schedule, Brickwork Quantity, Concrete Quantity, Material List

Interior.panel: C01 Room Names and Finishes → "Rooms", RCP Setup → "Ceiling Setup", More Interior
  More Interior.pulldown: C02, C03, C04, C05, C10, ---, Ceiling from Rooms, Floor from Rooms,
                          Partition Walls from Excel, Furniture from Excel

Issue.panel: E02 Export PDF DWG ISO → "Export", E01 Model QA Report → "QA Report", More Issue
  More Issue.pulldown: E03, E04, Revit Version Converter, ---, Asset Reports, Asset Schedules, Codes, Data Check,
                       Data from Excel, Data to Excel, Map Parameters, Asset ID Numbers, Asset Information,
                       Fill and Edit Data, ---, Folder Structure, Model Problems, Progress Report, Tracker

I&I.panel: Licence, I&I Assistant, Scripts List
```

Codes stand for the full folder name that starts with them (each code is unique). New containers get bundle.yaml with `title`, `tooltip: "I&I BIM Tools - <title>"`, `author: "I&I BIM Engineering Consultant"` and `layout:` (all values double-quoted). Removed: the BIM Standards, Toolkit, Drawings, Data and BIM Manager panels and every old pulldown and stack not named above.

- [ ] **Step 1: Save the button list and write the check**

`before.txt`: the sorted basenames of all `*.pushbutton` folders (168 lines). `check.mjs` exits 1 and prints each failure unless all of these hold:
`after == before` (same 168 names); the tab layout equals the 7 groups above; each container's layout, without `"---"`, has exactly its child folder names; every stack has at most 3 children, all pulldowns; the 17 big buttons sit directly in their panel with the titles above; every bundle.yaml parses with `yaml@2` with no errors.

- [ ] **Step 2: Run the check on today's tree**

Run: `node <scratchpad>/ribbon/check.mjs`
Expected: FAIL, listing the tab layout and the missing Annotate and Sheets panels.

- [ ] **Step 3: Write and run `refile.mjs`**

The target tree as a JS object. For each button, `git mv` its folder (found by name anywhere in the tab) into its target; write every panel, stack and pulldown bundle.yaml and the tab bundle.yaml; replace the `title:` line of the 17 big buttons; `git rm -r` the old containers once they hold no pushbutton. Use `execFileSync('git', [...])` so `&` and `+` in names need no quoting. Edit README line 3 to say "7 groups and 167 tools".

- [ ] **Step 4: Run the check again**

Run: `node <scratchpad>/ribbon/check.mjs`
Expected: `ribbon layout OK: 168 buttons, 7 groups`

- [ ] **Step 5: Confirm the store still finds every tool**

Run: `node store/scripts/tool-ids.mjs && git diff --stat -- store/lib/server/tool-ids.js` then `cd store && npm test`
Expected: no diff, and `tool IDs match the extension: 167 tools` and `ALL SERVER TESTS PASSED`.

- [ ] **Step 6: Commit**

```bash
git add -A -- "revit/IandI.extension/I&I BIM Tools.tab" revit/IandI.extension/README.md
git commit -m "Revit ribbon: the store picture's groups, big buttons and More menus" -- "revit/IandI.extension/I&I BIM Tools.tab" revit/IandI.extension/README.md
```

### Task 2: Icons in the picture's style

**Files:**
- Modify: `revit/icon-maker/make-icons.js`, `revit/icon-maker/map.json`
- Output: every `icon.png` under the tab (182: 168 buttons, 14 menus)

**Interfaces:**
- Consumes: Task 1's tree (pulldown names, top-level panel per button).
- Produces: `make-icons.js` keeps its CLI (`npm run icons`, `--sheet <png>`).

Colours by top-level panel (circle fill / ring / deep outline / accent fill):

| Group | circle | ring | deep | accent |
|---|---|---|---|---|
| Setup | #FDEFD3 | #E7B25A | #A85A0A | #F6B73C |
| Model | #DCE8FB | #7FA6E6 | #1E4FB8 | #6EA8FE |
| Annotate, Sheets | #ECE4FB | #A88BE0 | #5B2BB5 | #B99AF5 |
| Interior | #DDF3E4 | #7CC596 | #17703A | #6DD493 |
| Issue | #FCE1E4 | #E68A97 | #B4233A | #FF8FA0 |
| I&I | #F5EBCF | #D4B26A | #7A5A14 | #E8C877 |

- Circle: centre 48,48, radius 44, ring 3 (1.5 px at 32 px). Glyph: Tabler's filled variant (`icons/filled/<name>.svg`, when it exists) in the accent at 0.55 opacity, under the outline variant stroked in the deep colour, stroke 2.1, both at `translate(18 18) scale(2.5)`.
- Badge for keys starting `menu:More `: rounded square inset 3, rx 18, fill #1F2737, 3 px border #C9A45C; "I&I" centred at y 52 in bold sans (Segoe UI, Arial), size 30, fill #E8C877; a bar 34 × 6 at y 66, centred, in the group's accent.
- map.json: drop the 15 old `menu:` keys; add `menu:More Setup` `settings`, `menu:Template` `template`, `menu:Disciplines` `building`, `menu:Standards` `adjustments`, `menu:Walls + Doors` `wall`, `menu:Structure` `building-bridge-2`, `menu:Openings` `window`, `menu:Stairs` `stairs`, `menu:More Model` `box`, `menu:Tags` `tag`, `menu:Dimensions` `ruler-measure`, `menu:More Drawings` `files`, `menu:More Interior` `armchair`, `menu:More Issue` `send`. (More menus ignore their glyph; the key must still exist.)
- The review sheet shows each icon at 32 and 16 px on #EEEEEE and on #3B4453.

- [ ] **Step 1: Run the maker on the new tree before changing it**

Run: `cd revit/icon-maker && npm run icons`
Expected: lines `menu:More Setup: not in map.json` and the other new menus under "kept the old icon".

- [ ] **Step 2: Change map.json and make-icons.js as above, run again with the sheet**

Run: `npm run icons -- --sheet <scratchpad>/ribbon/icons.png`
Expected: `182 of 182 icons made` and no "kept the old icon".

- [ ] **Step 3: Check sizes and look at the sheet**

Run: a one-line Node check that every icon.png under the tab has width 96 and height 96 (PNG IHDR bytes 16–23).
Expected: `182 icons, all 96 x 96`. Then read the sheet: circles in six colour families, More menus as dark I&I badges with coloured bars, every glyph readable at 16 px on both backgrounds.

- [ ] **Step 4: Commit**

```bash
git add -A -- revit/icon-maker "revit/IandI.extension/I&I BIM Tools.tab"
git commit -m "Revit icons: pastel circles per group, I&I badges on the More menus" -- revit/icon-maker "revit/IandI.extension/I&I BIM Tools.tab"
```

### Task 3: The watermark

**Files:**
- Create: `revit/IandI.extension/lib/iilic_ribbon.py`, `revit/IandI.extension/lib/iilic_watermark.png`, `revit/IandI.extension/startup.py`, `revit/tests/test_iilic_ribbon.py`
- Modify: `revit/icon-maker/make-icons.js` (also writes the watermark PNG), `revit/IandI.extension/setup.iss` ([Files] gains startup.py), `.github/workflows/build-installer.yml` (runs the test)

**Interfaces (all in `lib/iilic_ribbon.py`; WPF and AdWindows imported inside the functions that need them, so the module imports under CPython):**
- `TAB_TITLE = u'I&I BIM Tools'`, `PANEL_TITLE = u'Annotate'`, `WATERMARK` = `iilic_watermark.png` beside the module.
- `find_panel(ribbon, tab_title=TAB_TITLE, panel_title=PANEL_TITLE)`: the AdWindows panel whose `Source.Title` is `panel_title` in the tab whose `Title` is `tab_title`, else `None` (also `None` for `ribbon is None`).
- `step(ribbon, make_brush)` returns `'painted'` after setting `panel.CustomPanelBackground = make_brush()`, `'waiting'` while the panel is missing, `'failed'` if anything raises.
- `watermark_brush(path=WATERMARK)`: frozen WPF ImageBrush, `Stretch.Uniform`, `AlignmentX.Right`, `AlignmentY.Center`, bitmap loaded with `BitmapCacheOption.OnLoad`.
- `start(interval_ms=500, max_ticks=120)`: a DispatcherTimer whose tick calls `step(ComponentManager.Ribbon, watermark_brush)` and stops on anything but `'waiting'`, or after `max_ticks`.
- `startup.py`: `import iilic_ribbon; iilic_ribbon.start()` inside `try/except Exception: pass`. pyRevit puts the extension's lib first on the search path for startup scripts.

- [ ] **Step 1: Write the failing test**

`revit/tests/test_iilic_ribbon.py`, plain asserts, run as a script; it puts `revit/IandI.extension/lib` on `sys.path` and uses fake objects (`Tab(Title, Panels)`, `Panel(Source=Src(Title))`):
- `find_panel` finds Annotate in "I&I BIM Tools" and ignores an "Annotate" panel on another tab;
- `find_panel(None)` is `None`; no tab gives `None`; no Annotate gives `None`;
- `step` paints and returns `'painted'`, the panel's `CustomPanelBackground` being the factory's object;
- `step` returns `'waiting'` with no tab, and paints on the next call once the tab appears (pyRevit Reload);
- `step` returns `'failed'` when the factory raises, and when setting `CustomPanelBackground` raises (a property-less fake);
- `lib/iilic_watermark.png` exists, is a PNG with an alpha channel (IHDR colour type 6), and width / height is between 1.6 and 2.4.

- [ ] **Step 2: Run it to see it fail**

Run: `python -I revit/tests/test_iilic_ribbon.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'iilic_ribbon'`

- [ ] **Step 3: Write the module, startup.py and the watermark**

The module and startup.py as specified above. make-icons.js writes `lib/iilic_watermark.png`: 360 × 180, "I&I" in Arial Black (fallback Segoe UI Black, then sans-serif) 132 px, fill #E8C877 at opacity 0.16, baseline so the letters sit in the top three quarters; its review sheet also shows the watermark over #EEEEEE and #3B4453.

- [ ] **Step 4: Run the test**

Run: `cd revit/icon-maker && npm run icons && cd ../.. && python -I revit/tests/test_iilic_ribbon.py`
Expected: `iilic_ribbon: all checks passed`

- [ ] **Step 5: Install startup.py and run the test in CI**

setup.iss [Files]: `Source: "startup.py"; DestDir: "{app}"; Flags: ignoreversion`. Workflow: a step after the bundle.yaml check, `working-directory: .`, `run: python revit/tests/test_iilic_ribbon.py`.

- [ ] **Step 6: Commit**

```bash
git add -- revit/IandI.extension/lib/iilic_ribbon.py revit/IandI.extension/lib/iilic_watermark.png revit/IandI.extension/startup.py revit/tests/test_iilic_ribbon.py revit/icon-maker/make-icons.js revit/IandI.extension/setup.iss .github/workflows/build-installer.yml
git commit -m "Revit ribbon: faint I&I watermark behind the Annotate group" -- <the same paths>
```

### Task 4: Installer, store and the owner's check in Revit

**Files:**
- Modify: `store/public/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe`

- [ ] **Step 1: Push and wait for the build**

Run: `git pull --rebase origin main`, then the usual push (gh credential helper), then watch "Build Revit installer" for the pushed commit.
Expected: the run succeeds; its log has `N bundle.yaml files checked, 0 refused` and `iilic_ribbon: all checks passed`.

- [ ] **Step 2: Download and check the installer**

Run: `gh run download <run id> --repo wilsonlouis1987-oss/IandI.extension --dir <scratchpad>/inst-ribbon`
Expected: one .exe starting with `MZ`, containing "Inno Setup".

- [ ] **Step 3: Put it on the store**

Copy it over `store/public/downloads/I_and_I_BIM_Tools_Installer_2.0.0.exe`, commit only that path, pull --rebase, push, deploy the store with the usual Vercel command (ask the owner if it is blocked).
Expected: the live download's SHA-256 equals the built file's.

- [ ] **Step 4: The owner checks in Revit**

Send the installer and this checklist: close Revit, install over the old version, open Revit; the tab shows Setup, Model, Annotate, Sheets, Interior, Issue, I&I and nothing else; big buttons and small menus as in the store picture; pastel icons and dark I&I badges; a faint I&I behind Tags and Dimensions in both dark and light theme; Licence opens; one tool from each More menu runs.
