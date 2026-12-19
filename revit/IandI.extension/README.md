# I&I BIM Tools – pyRevit extension (v2.0.0)

Adds an **I&I BIM Tools** tab to Revit with **7 groups and 167 tools**, plus a **Licence** button.

## Build the installer
- **GitHub:** push a change under `revit/` (or run *Actions → Build Revit installer → Run workflow*). The workflow `.github/workflows/build-installer.yml` compiles `setup.iss`, and the installer `.exe` appears under *Actions → the run → Artifacts*.
- **On your PC:** install Inno Setup 6, open `setup.iss`, then press **Compile**. The `.exe` is written to `Output\`.

The installer copies the tab, `lib` and `startup.py` to `%APPDATA%\pyRevit\Extensions\I_and_I_BIM_Tools.extension`. If pyRevit is missing, it warns before installing.

## Before you sell – fill in the public key
In `lib\iilic_core.py`, `SERVER` is already set to `https://store.i-and-i-bim.com` (the store app in `store/`). Set:
- `PUBLIC_KEY_XML = u'<RSAKeyValue>...</RSAKeyValue>'` (from `npm run make-keys` in `store/`)

It has been set since 18 December 2026 (the private half is the store's LICENCE_PRIVATE_KEY setting). Without it, no licence or trial file can be checked and every tool stays locked.

**Your own PCs:** each one gets an owner file, so every tool runs without a licence key. In Revit click *Licence → Licence status* and copy *This computer's ID*; in `store/` run `npm run make-owner-file -- <ID> "Office PC 1"`; copy the file it makes to that PC as `%APPDATA%\IandI\owner.json` and restart Revit. The file is signed with your private key and works only on that one computer, so never give it to customers.

## Test on one PC first (important)
These graphs were assembled from `ALL_SCRIPTS` and have **not been run in Revit yet**.

1. **Remove the old extension first.** Uninstall it, or remove `C:\pyRevitExt\IandI.extension` from pyRevit's custom extension folders. If you don't, two tabs will appear.
2. **Install, then check each panel.** Run one or two buttons from every panel.
3. **Check the tools that load helper files:** B27 Family Generator, B28, B29, B30, D18, Scripts List, Revit Version Converter, I&I Assistant and Tracker.

## Layout
**BIM Manager** (4): Folder Structure, Model Problems, Progress Report, Tracker

**BIM Standards/Discipline Templates** (8): Architecture, Electrical, Fire Protection, HVAC, Interior, MEP, Plumbing, Structure

**BIM Standards/Groups/Data and Help** (2): Explain Dynamo Workflow, Export Standards

**BIM Standards/Groups/Quality Control** (3): Check Model Errors, Update Existing Model, Validate Standards

**BIM Standards/Groups/Standards Setup** (5): Colors and Hatches, Filters, Import from Excel, Line Styles, View Templates

**Data** (1): Asset Reports

**Data/Check** (3): Asset Schedules, Codes, Data Check

**Data/Exchange** (3): Data from Excel, Data to Excel, Map Parameters

**Data/Fill** (3): Asset ID Numbers, Asset Information, Fill and Edit Data

**Drawings/Annotate** (7): D11a Room Tags, D11b Door Tags, D11c Window Tags, D11d Wall Tags, D11e Grid Dimensions, D11f Level Dimensions in Sections, D11g Door and Window Numbers

**Drawings/Dimension** (7): D16 Auto Dimension Plan, D16a Grid to Grid Dimensions, D16b Wall to Wall Dimensions, D16c Wall to Door Dimensions, D16d Wall to Window Dimensions, D16e Wall Thickness Dimensions, D16f Overall Dimensions

**Drawings/Drawings** (22): D01 Sheets from Excel List, D02 One View per Sheet, D03 Grid Dims and Tags, D03a Grid Dimensions on Sheet Views, D03b Level Dimensions in Sheet Sections, D03c Size Tags on Sheet Views, D04 RCP Ceiling Sheet, D05 Tile Layout Sheet, D06 Revisions from Excel, D07 Compound Wall Footing, D08 Match Sheet Views, D09 Sheets from View List, D10 Sheets to Excel and Back, D11 Auto Annotate, D12 Tiling Plan Sheet, D13 Area Statement FAR, D14 Typical Details, D15 Elevation Section Sheet, D17 Clean Lines, D18 Duplicate Views, D19 Sections Elevations, D20 Colour Pattern Manager

**I&I** (3): I&I Assistant, Licence, Scripts List

**Interior** (1): RCP Setup

**Interior/Interior Design** (4): Ceiling from Rooms, Floor from Rooms, Furniture from Excel, Partition Walls from Excel

**Interior/Interior** (6): C01 Room Names and Finishes, C02 False Ceilings, C03 Wall Skirting, C04 Door Window Marks, C05 Spot Lights, C10 Interior Elevations

**Issue** (1): Revit Version Converter

**Issue/Issue** (4): E01 Model QA Report, E02 Export PDF DWG ISO, E03 Export PDF DWG IFC NWC, E04 Export Settings in Script

**Model/Model** (26): B01 Grids from CAD, B02 Grids on Walls, B03 Walls from CAD, B04 Doors from CAD, B05 Resize Columns, B06 Footings and Beams, B07 Slabs on Columns, B08 Roof from Lines or CAD, B09 Stairs from CAD Layers, B10 Stairs in Stair Rooms, B11 Openings for Pipes and Ducts, B12 Line or CAD to Wall, B13 Wall Layers from Image, B14 3D Model from Plan Image, B15 Shaft Openings, B16 Slab on Outer Wall, B17 Floor Tile from Image, B18 Stairs from Lines, B19 Columns and Beams, B20 Doors Clear of Columns, B21 Lintels and Jambs, B22 Grids from Image or CAD, B23 Copy to Levels Above, B24 Automatic Stair Generator, B25 AI Structural Genius, B26 Floor Copy Up or Down

**Model/More Model** (4): B27 Family Generator, B28 Openings and Penetrations, B29 Connect Walls, B30 Change Wall Type

**Model/Site and Facade** (8): B31 Parapet, B32 Room Windows, B34 Glass Curtain Wall, B35 Steel Fence Planter, B37 CAD Contours to Toposolid, B38 Survey Points to Toposolid, B39 Site Edge Wall Roads Green, B40 Footings Below Columns

**Setup/Project Template** (18): A14 01 Apply All, A14 02 Materials and Hatches, A14 03 Line Patterns and Styles, A14 04 Object Styles, A14 05 Element Types, A14 06 MEP System Types, A14 07 View Filters, A14 08 View Templates, A14 09 Apply View Templates, A14 10 Annotation Styles, A14 11 Parameters, A14 12 Schedules, A14 13 Sheets, A14 14 Check Model, A14 15 Show Errors, A14 16 Import Standards, A14 17 Export Standards, A14 18 Reset

**Setup/Setup** (14): A00 New Project ISO19650, A01 Project Info and Parameters, A02 Levels from Excel, A03 Floor and Ceiling Area Plans, A04 Schedules from Excel, A05 ISO19650 Type Names, A06 BEP Data from Model, A07 Project Units, A08 Revit Colours, A09 Client BIM Requirements, A10 View Discipline Settings, A11 View Templates per Discipline, A12 Views Organise Create Rename, A13 BIM Standards

**Toolkit** (2): 3D and Elevations, B36 Pick Me

**Toolkit/CheckEdit** (3): Column Control, Door Swing, Sill Height Check

**Toolkit/Quantities** (3): Brickwork Quantity, Concrete Quantity, Material List

**Toolkit/Schedules** (3): Area Statement, Door Schedule, Window Schedule
