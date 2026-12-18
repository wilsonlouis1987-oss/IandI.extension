# Ribbon look: make the Revit tab match the store picture

Date: 2026-12-18. Approved by the owner in chat ("Layout and look").

## Intent

The store shows a picture of the I&I BIM Tools tab in Revit (`store/public/img/ribbon.png`). The real tab looks
different: 10 groups, most tools hidden in menus, and since today gold-on-dark icons. The owner wants the real tab to
look like the picture, "with watermark and attractive icons and all", so the product in Revit matches what customers
see before they buy.

## Goals

- The picture's layout: 6 groups (Setup, Model, Annotate, Sheets, Interior, Issue), the main tools as big buttons with
  short names, small stacked menus, and a "More …" menu per group.
- The picture's icons: a pastel circle with a coloured symbol, one colour family per group; every "More" menu a dark
  I&I badge with its group's colour bar.
- The picture's watermark: a large faint I&I behind the right side of the Annotate group.

## Non-goals

- No tool changes: every tool keeps its folder name, script, tooltip and licence check. Tools only move.
- The tab header colour, panel title bars and Revit's own tabs stay as Revit draws them.
- No change to the store picture or store pages.

## Anti-goals (a failure even if it works)

- A tool that disappears, or no longer finds its licence.
- A "More" menu so long it runs off a laptop screen.
- A watermark that makes buttons harder to read, in the dark or the light theme.
- Anything that can stop Revit or pyRevit from loading when the watermark code fails.

## Constraints

- pyRevit 7.1 (latest release) builds the ribbon from the folder tree: `.panel`, `.stack` (at most 3 items),
  `.pulldown`, `.pushbutton`; `layout:` lists in bundle.yaml order the children and accept `"---"` separators.
- Startup scripts run before the ribbon is built (pyRevit SessionManagerService: startup scripts in pass 2, BuildUI
  after), so the watermark code must wait until the tab exists.
- Panel backgrounds: AdWindows `RibbonPanel.CustomPanelBackground` takes any WPF brush (pyRevit itself sets solid
  colours there). The picture shows the ribbon is flat: panel body and empty ribbon are both #3B4453 in dark theme.
- The installer wipes `I&I BIM Tools.tab` and `lib` before copying ([InstallDelete] in setup.iss), so moved
  folders leave nothing behind; `startup.py` at the extension root must be added to [Files].
- CI refuses any bundle.yaml that pyRevit's strict YAML reader would refuse.
- Revit is not on the build PC: the owner checks each build in Revit.

## Approaches

1. **Layout and look (chosen by the owner).** Re-file the 168 buttons into the picture's groups, new icons,
   watermark. Matches the picture; moves tools, so the owner's muscle memory and any Quick Access Toolbar entries
   change once.
2. Look only: keep today's 10 groups, change icons and add the watermark. Smaller, but the tab still would not look
   like the picture.

Watermark technique (builder's call, recorded here):
- **Chosen:** an ImageBrush (transparent PNG, gold at about 16 % opacity) set as the Annotate panel's
  CustomPanelBackground, right-aligned, uniform-scaled, applied by `startup.py` with a short timer once the tab exists.
  Uses the same property pyRevit uses for panel colours.
- Rejected: an overlay drawn over the ribbon's WPF visual tree (fragile across Revit versions, draws over the buttons
  rather than behind them); splitting the mark across Annotate and Sheets (two brushes that must line up across the
  panel gap; not worth the risk for a few pixels).

Icon technique (builder's call): Tabler icons (already used, MIT) in two tones: the filled shape in the group's
accent colour under the outline in the group's deep colour, on a pastel circle with a thin ring. Rejected: a
third-party multicolour icon set (no BIM symbols such as walls, stairs, roofs; licences vary).

## The design

### Groups, in order

| Group | Big buttons (short name ← tool) | Small stacked menus | More menu |
|---|---|---|---|
| Setup | New Project ← A00, Levels ← A02, Project Units ← A07, BIM Standards ← A13 | Template (A14 01–18), Disciplines (8 discipline templates), Standards (Standards Setup, Quality Control, Data and Help tools, 10) | More Setup: A01, A03–A06, A08–A12 |
| Model | Walls + Doors (menu: B03, B04, B12, B13, B20, B29, B30), Plan to 3D ← B14, Slab ← B07, Roof ← B08 | Structure (B05, B06, B16, B19, B21, B40), Openings (B11, B15, B28), Stairs (B09, B10, B18, B24) | More Model: other B tools, Site and Facade tools, 3D and Elevations, Pick Me, Column Control, Door Swing, Sill Height Check |
| Annotate | Auto Annotate ← D11, Auto Dimension ← D16 | Tags (D11a–g), Dimensions (D16a–f) | none, as in the picture |
| Sheets | Sheets ← D01, Sheets to Excel ← D10, Elevation Sheet ← D15, Typical Details ← D14 | none | More Drawings: other D tools, the 3 schedules and 3 quantity tools |
| Interior | Rooms ← C01, Ceiling Setup ← RCP Setup | none | More Interior: C02–C05, C10 and the 4 Interior Design tools |
| Issue | Export ← E02, QA Report ← E01 | none | More Issue: E03, E04, Revit Version Converter, the 10 Data tools, the 4 BIM Manager tools |
| I&I | Licence, I&I Assistant, Scripts List | none | none |

Long menus get `"---"` separators between their sub-groups (for example More Issue: Issue, Data, BIM Manager).

### Icons

- Pastel circle with a 1.5 px ring, the symbol in two tones. Colour families: Setup amber, Model blue, Annotate and
  Sheets purple (as in the picture), Interior green, Issue red, I&I gold.
- Menus (pulldowns) inside a group use the group's circle style; every "More …" menu uses the dark I&I badge with a
  bar in the group's colour.
- Generated by `revit/icon-maker` (map.json gains the new menu names; the colour comes from the group the button sits
  in), 96 × 96 PNG as today.

### Watermark

- `lib/ribbon/watermark.png`: "I&I" in a heavy sans, brand gold #E8C877 at about 16 % opacity, transparent
  background, about 2 : 1, letters in the top three quarters so they stay clear of the group title.
- `lib/iilic_ribbon.py`: finds the "I&I BIM Tools" tab and its "Annotate" panel and sets the brush. Every failure
  is caught and ends the attempt; nothing is retried after an error.
- `startup.py` (extension root): starts a WPF DispatcherTimer (every 0.5 s, for at most 60 s) that calls it until the
  panel exists. pyRevit runs startup.py again on every reload, so reloads repaint.

### Also changes

- Big buttons get short `title:` values in their bundle.yaml; tools in menus keep their full titles.
- setup.iss installs `startup.py`; README says 7 groups instead of 10.

## Calls made while writing this up (check these)

- Setup's extra tools are in three small stacked menus instead of one More Setup menu: a single menu would have held
  46 tools and run off a laptop screen.
- "Walls + Doors" is a menu (walls and doors are two separate tools), so it shows a small arrow the picture lacks.
- The watermark sits wholly inside the Annotate group instead of overlapping Sheets slightly.
- The I&I group stays at the end, so customers find Licence.

## Left to the builder

- Exact Tabler icon per new menu, exact colours, the sub-group order inside each More menu.
- Store side: `store/lib/server/tool-ids.js` is generated from the extension; regenerate and run the store tests after
  the move (they should not change, since tool names do not change).
