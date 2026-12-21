// The 167 tools shown in "Every tool, explained", in page order.
// Also read by the website build (components/home/ToolsPage.jsx): keep it free of imports.
// free: true = fully working during the 30-day trial (the server list is TRIAL_TOOLS in lib/server/catalog.js).
export const TOOL_GROUPS = [
  { id: 'A', name: 'Setup, BEP & Views' },
  { id: 'B', name: 'Model Creation' },
  { id: 'C', name: 'Interiors & Finishes' },
  { id: 'D', name: 'Documentation & Sheets' },
  { id: 'E', name: 'Export & QA' },
  { id: 'F', name: 'BIM Data & Manager' },
];

export const TOOLS = [
  {
    code: 'A00',
    group: 'A',
    free: false,
    name: 'New Project ISO19650 Setup',
    description:
      'New blank project start: ISO 19650 worksets for all disciplines, view templates, plans per level, sections, elevations, 3D, site plan, ISO 19650 sheets with views…',
  },
  {
    code: 'A01',
    group: 'A',
    free: false,
    name: 'Project Info and Shared Parameters From Excel',
    description:
      'Project set-up from an Excel: Project Information, ISO 19650 codes, shared parameters (Status, Revision ...), units, starting view',
  },
  {
    code: 'A02',
    group: 'A',
    free: true,
    name: 'Levels From Excel',
    description:
      'Levels from an Excel list: names, elevations, floor-to-floor heights - edit the Excel, Revit follows',
  },
  {
    code: 'A03',
    group: 'A',
    free: false,
    name: 'Floor Ceiling Area Plans Per Level From Excel',
    description:
      'Plan views for every level from an Excel list: floor / ceiling / structural / area plans with names, view templates and scales',
  },
  {
    code: 'A05',
    group: 'A',
    free: false,
    name: 'ISO19650 Type Names Worksets View Templates',
    description:
      'ISO 19650 type names, worksets, discipline view templates with colours and hatches, applied to sheet views',
  },
  {
    code: 'A06',
    group: 'A',
    free: false,
    name: 'BEP Data From Model',
    description:
      'ISO 19650 BEP from the model. Reads the open model (read only) - project information, site, base / survey point, true north, levels, rooms, links, worksets, element…',
  },
  {
    code: 'A07',
    group: 'A',
    free: true,
    name: 'Project and Dimension Units',
    description:
      'UNITS: one click mm / cm / m / feet-inches / decimal feet for the project units and every dimension type (display only, sizes unchanged)',
  },
  {
    code: 'A08',
    group: 'A',
    free: false,
    name: 'Revit Screen Colours',
    description:
      'COLOURS: ribbon, Properties, Project Browser and drawing background in any colour (names, R,G,B, #hex)',
  },
  {
    code: 'A09',
    group: 'A',
    free: false,
    name: 'Client BIM Requirements Import and Check',
    description:
      'CLIENT BIM REQUIREMENTS: import BEP, execution schedule, AIR, COBie, FM, ISO 19650 checklist, workflow, material register -> Revit setup + checks + manual input list',
  },
  {
    code: 'A10',
    group: 'A',
    free: false,
    name: 'View Discipline and Sub-Discipline',
    description:
      'DISCIPLINES: put views under Discipline > Sub-Discipline (Lighting, Power, HVAC, Plumbing, Fire ...) - assign, copy per discipline, clear, list; per-project…',
  },
  {
    code: 'A11',
    group: 'A',
    free: false,
    name: 'View Templates Per Discipline',
    description:
      'One view template per Discipline > Sub-Discipline and view kind (plan, RCP, section, elevation, 3D). Controls only Discipline, Sub-Discipline, Detail Level and model…',
  },
  {
    code: 'A12',
    group: 'A',
    free: false,
    name: 'Views Organise Create Rename Check',
    description:
      'VIEWS: organise the Project Browser into groups, create views by type and quantity with names, rename views, check views - preview first, nothing deleted',
  },
  {
    code: 'A13',
    group: 'A',
    free: false,
    name: 'BIM Standards From PPT And BEP',
    description:
      'BIM STANDARDS FROM PPT + BEP: reads the project presentation and the BIM Execution Plan, builds the project standards (project information, naming rules, levels, materials, templates, parameters), applies them, checks compliance and writes a report and change log',
  },
  {
    code: 'B01',
    group: 'B',
    free: true,
    name: 'Grids From CAD',
    description: 'Revit grids from the CAD grid lines and bubbles, named 1,2,3 / A,B,C like the drawing',
  },
  {
    code: 'B02',
    group: 'B',
    free: false,
    name: 'Grids On Wall Centrelines',
    description: 'Grids on the centre of selected walls: vertical walls 1,2,3 - horizontal walls A,B,C',
  },
  {
    code: 'B03',
    group: 'B',
    free: false,
    name: 'Walls From CAD Double Lines',
    description:
      'Walls from CAD wall lines: centre line + CAD thickness, material control, corners joined, openings bridged',
  },
  {
    code: 'B04',
    group: 'B',
    free: false,
    name: 'Doors From CAD Swing Arcs',
    description:
      'Doors from CAD / Revit swing lines: same place, CAD width, 2100 high, single / double, hinge + swing',
  },
  {
    code: 'B05',
    group: 'B',
    free: false,
    name: 'Columns Resize Rotate Height',
    description: 'Sliders for selected columns',
  },
  {
    code: 'B06',
    group: 'B',
    free: false,
    name: 'Footings Plinth Beams Top Beams From Columns',
    description:
      'Footings under columns + plinth / top beams column to column, sizes / angle control, marks, concrete report',
  },
  {
    code: 'B07',
    group: 'B',
    free: false,
    name: 'Slabs On Columns Walls Between Columns Copy To Levels',
    description:
      'RCC slab on the column grid outline, walls between selected columns, copy selected elements to levels',
  },
  {
    code: 'B08',
    group: 'B',
    free: false,
    name: 'Roof From Lines Or CAD',
    description:
      'Roof from lines drawn in Revit or from a CAD roof plan (links the CAD for you): hips, valleys, ridge height or slope, RCC roof slab type, any level',
  },
  {
    code: 'B09',
    group: 'B',
    free: false,
    name: 'Stairs From CAD Stair Layers',
    description:
      'Concrete stairs with landings and handrails from the CAD stair layers, repeated floor to floor',
  },
  {
    code: 'B10',
    group: 'B',
    free: false,
    name: 'Stairs Inside Stair Rooms',
    description:
      'Concrete dog-leg / straight stair inside every STAIR room or area, floor to floor, follows the room',
  },
  {
    code: 'B11',
    group: 'B',
    free: false,
    name: 'Wall Slab Openings For Pipes Ducts Trays',
    description:
      'Wall and slab openings wherever pipes / ducts pass through, sized MEP + clearance, kept in sync',
  },
  {
    code: 'B12',
    group: 'B',
    free: true,
    name: 'Walls With Doors From Lines Or CAD',
    description:
      'LINE TO WALL / CAD TO WALL: walls from lines drawn in Revit or from a CAD plan; gaps become doors; closed rooms get a door',
  },
  {
    code: 'B13',
    group: 'B',
    free: false,
    name: 'Wall Type From Section Detail Image',
    description:
      'DETAIL TO WALL: wall type with layers (brick, insulation, air, block, plaster ...) read from a JPG/PNG of a wall section detail; your total thickness / layer mm;…',
  },
  {
    code: 'B14',
    group: 'B',
    free: false,
    name: 'Plan Image Or PDF To 3D Walls Doors Windows',
    description:
      'PLAN TO 3D: JPG / PNG / PDF floor plan -> dimensions written on the plan are read for the scale -> plan picture at true scale (else: a dimension line, PDF 1:100,…',
  },
  {
    code: 'B15',
    group: 'B',
    free: true,
    name: 'Shaft Openings From X Lines',
    description:
      'SHAFT OPENINGS: every X box drawn with Revit lines or in a CAD in the open plan -> Revit shaft opening with your base / top level, offsets or height, X symbol lines…',
  },
  {
    code: 'B16',
    group: 'B',
    free: true,
    name: 'Slab On Wall Perimeter Or CAD',
    description:
      'SLAB: floor on the outer face perimeter of the walls of the open plan (or a closed CAD outline), your thickness, copied to the levels above',
  },
  {
    code: 'B18',
    group: 'B',
    free: false,
    name: 'Stairs From Tread Lines',
    description:
      'STAIRS: the stair drawn with Revit lines or CAD lines in the open plan -> real Revit stairs (straight runs, landings, railings) floor to floor, FIT riser ~150 / tread…',
  },
  {
    code: 'B19',
    group: 'B',
    free: false,
    name: 'Columns and Beams From Grids Or Walls',
    description:
      'COLUMNS + BEAMS: studies the open plan (grids or walls) -> structural columns at crossings / wall junctions / spans and beams connecting them, sizes + spacing +…',
  },
  {
    code: 'B20',
    group: 'B',
    free: false,
    name: 'Doors Windows Clear Of Columns',
    description:
      'OPENINGS CLEAR: doors / windows clashing with columns slide along their wall to the nearest free place',
  },
  {
    code: 'B21',
    group: 'B',
    free: false,
    name: 'Lintels and Jamb Posts',
    description:
      'LINTELS + JAMBS: concrete header over every door / window and jamb posts beside them, sizes controlled',
  },
  {
    code: 'B22',
    group: 'B',
    free: true,
    name: 'Grids From Image Or CAD',
    description:
      'GRIDS FROM A PLAN PICTURE / PDF OR A CAD: grid lines + bubbles are found, the bubble text is read as the grid name, Revit grids are made at true scale with the bubble…',
  },
  {
    code: 'B23',
    group: 'B',
    free: false,
    name: 'Copy Elements To Levels Above',
    description:
      'COPY TO LEVELS ABOVE: walls, columns, beams, floors, stairs, doors, windows, facade ... of the open plan copied to the levels above at the same position; you switch…',
  },
  {
    code: 'B24',
    group: 'B',
    free: false,
    name: 'Automatic Stair Generator',
    description:
      'AUTOMATIC STAIR GENERATOR: guide line / shaft boundary / Room / Area / CAD -> native Revit stairs (straight, L, U, dog-leg, multi-flight) with automatic landings and…',
  },
  {
    code: 'B25',
    group: 'B',
    free: false,
    name: 'Structural Genius Columns Beams Footings',
    description:
      'AI STRUCTURAL GENIUS: architectural model -> proposed columns / beams / footings with a load take-down, checks and a report; native structural elements after engineer…',
  },
  {
    code: 'B26',
    group: 'B',
    free: false,
    name: 'Floor Copy To Levels Above Or Below',
    description: 'Floor Copy To Levels Above Or Below',
  },
  {
    code: 'B27',
    group: 'B',
    free: false,
    name: 'Family Generator',
    description: 'Makes parametric window / panel families (.rfa) from typed sizes or a CAD elevation.',
  },
  {
    code: 'C01',
    group: 'C',
    free: false,
    name: 'Room Names Finishes Target Area From Excel',
    description:
      'Room data sheet in Excel: numbers, names, departments, finishes, target area - Revit rooms follow; actual area and OK / OVER / UNDER written back',
  },
  {
    code: 'C02',
    group: 'C',
    free: false,
    name: 'False Ceilings and Bulkheads Per Room',
    description: 'False ceilings per room with bulkheads from Revit lines or CAD layers, cove option',
  },
  {
    code: 'C03',
    group: 'C',
    free: true,
    name: 'Wall Skirting',
    description:
      'Wall skirting on room faces: side, alignment, offset, size and profile; preview, apply, update, check, report or remove',
  },
  {
    code: 'C05',
    group: 'C',
    free: false,
    name: 'Spot Lights On Ceiling Grid',
    description: 'Lighting ceiling plan + spot lights midway between the two centre rows of a grid ceiling',
  },
  {
    code: 'B17',
    group: 'C',
    free: false,
    name: 'Floor Tile Pattern From Image',
    description:
      'FLOOR TILE PATTERN: picture of a tile layout -> grid / brick / herringbone (straight or 45 deg), your tile size -> Revit model fill pattern + material painted on the…',
  },
  {
    code: 'RCP',
    group: 'C',
    free: false,
    name: 'RCP Ceiling Plan RCP Setup',
    description:
      'Ceiling plan setup: applies your RCP view template, grey floor underlay, grid + overall dimensions, ceiling height (CH)…',
  },
  {
    code: 'D01',
    group: 'D',
    free: false,
    name: 'ISO19650 Sheets and Views From Excel',
    description:
      'Sheets + views from an Excel drawing list (ISO 19650 numbers) - edit the Excel, Revit follows',
  },
  {
    code: 'D02',
    group: 'D',
    free: false,
    name: 'Each View On Own Sheet',
    description:
      'One view per sheet: filter views, number sheets, centre on the title block, auto scale. Shows a result message box.',
  },
  {
    code: 'D03',
    group: 'D',
    free: false,
    name: 'Grid Dimensions and Size Tags On Sheet Views',
    description:
      'Grid-to-grid + overall dimensions, level dimensions and size tags on every sheet view, scaled per view',
  },
  {
    code: 'D03a',
    group: 'D',
    free: false,
    name: 'Grid Dimensions sheet views',
    description:
      'Grid-to-grid + overall dimensions in every plan that sits on a sheet (all sheets, or the sheet numbers given).',
  },
  {
    code: 'D03b',
    group: 'D',
    free: false,
    name: 'Level Dimensions sheet sections',
    description: 'Level dimensions in every section / elevation that sits on a sheet.',
  },
  {
    code: 'D03c',
    group: 'D',
    free: false,
    name: 'Size Tags sheet views',
    description:
      'Size tags for columns, footings, beams, walls and slabs in the views on sheets; writes the size code into Type Mark. Old tags in those views are replaced.',
  },
  {
    code: 'C04',
    group: 'D',
    free: false,
    name: 'Door Window Marks By Room From Excel',
    description:
      'Numbers every door and window (BY ROOM D-101A, BY LEVEL D-L1-001 or SEQUENTIAL D-001) and tags untagged ones in the floor plans; register of old -> new marks in Excel',
  },
  {
    code: 'D04',
    group: 'D',
    free: false,
    name: 'RCP Sheet Ceiling Colour Legend Schedule',
    description:
      'RCP setup (template, grey floor, dims, CH labels, legend + notes, ISO sheet) + ceiling colour plan sheet + CEILING LEGEND + CEILING SCHEDULE - one ceiling list: C01…',
  },
  {
    code: 'A04',
    group: 'D',
    free: false,
    name: 'Door Window Room Finish Schedules From Excel',
    description:
      'Standard schedules from an office Excel list: doors, windows, rooms, finishes, walls, floors, ceilings, sheet list - missing ones created, missing fields added',
  },
  {
    code: 'D05',
    group: 'D',
    free: false,
    name: 'Tile Layout Plan Sheet',
    description: 'Tile layout annotation to ISO 19650 naming',
  },
  {
    code: 'D06',
    group: 'D',
    free: false,
    name: 'Revisions On Sheets From Excel',
    description:
      "Revisions from an Excel (P01, P02 / C01 ...): created, dated, put on the sheets with X marks; each sheet's Revision text = latest revision",
  },
  {
    code: 'D07',
    group: 'D',
    free: false,
    name: 'Compound Wall Detail Dims Labels',
    description:
      'Compound wall details for any project: stepped stone footing + P.C.C. in sections, random rubble stone cladding in sections/elevations, plan wall hatch, dimensions…',
  },
  {
    code: 'D08',
    group: 'D',
    free: false,
    name: 'Match Sheet View To Reference Sheet',
    description:
      'Place views on sheets with the same crop, scale, viewport type and sheet position as the plan on a reference sheet. Shows a result message box.',
  },
  {
    code: 'D09',
    group: 'D',
    free: true,
    name: 'Sheets From View List',
    description:
      'Sheets from a view list: finds views not on sheets, makes sheets with your names, numbers and scales, several views per sheet, legends and schedules beside them;…',
  },
  {
    code: 'D10',
    group: 'D',
    free: false,
    name: 'Sheets To Excel and Back',
    description:
      'Sheets <-> Excel. 1 Export: every sheet (number, name, title block, all editable sheet parameters, views on sheet) to <project>_SHEETS.xlsx and opens it. 2 Import:…',
  },
  {
    code: 'D11',
    group: 'D',
    free: false,
    name: 'Auto Annotate Tags Numbers Grid Dimensions',
    description:
      'ANNOTATE the open plan: room tags with area, door tags D1 D2.., window tags W1 W2.., wall tags, grid-to-grid chain + overall dimensions; sections / elevations: level…',
  },
  {
    code: 'D11a',
    group: 'D',
    free: false,
    name: 'Room Tags',
    description:
      'Room tags with name, number and area in the open plan (or the views named in VIEWS). Closed areas without a room get a room first.',
  },
  {
    code: 'D11b',
    group: 'D',
    free: false,
    name: 'Door Tags',
    description:
      'Door tags on every door in the open plan (or the views named in VIEWS). Doors keep the numbers they have; run D11g first to number them.',
  },
  {
    code: 'D11c',
    group: 'D',
    free: false,
    name: 'Window Tags',
    description:
      'Window tags on every window in the open plan (or the views named in VIEWS). Windows keep the numbers they have; run D11g first to number them.',
  },
  {
    code: 'D11d',
    group: 'D',
    free: false,
    name: 'Wall Tags',
    description:
      'Wall tags (Type Mark) on the walls of the open plan; walls shorter than the given length are skipped.',
  },
  {
    code: 'D11e',
    group: 'D',
    free: false,
    name: 'Grid Dimensions',
    description:
      'Grid-to-grid dimension chain and overall dimension in the open plan (top + left, or all 4 sides).',
  },
  {
    code: 'D11f',
    group: 'D',
    free: false,
    name: 'Level Dimensions sections',
    description: 'Level heads and level-to-level dimensions in the open section / elevation.',
  },
  {
    code: 'D11g',
    group: 'D',
    free: false,
    name: 'Door and Window Numbers',
    description:
      'Numbers doors D1, D2 .. and windows W1, W2 .. (Mark) and places their tags. Existing numbers are kept unless RENUMBER is on.',
  },
  {
    code: 'D12',
    group: 'D',
    free: false,
    name: 'Tiling Plan Annotation',
    description:
      'TILING PLAN: open the sheet with the tiling plan (or the plan) - every room / tile area gets a room tag, START + one TILE dimension in X and Y, overall size, FFL spot…',
  },
  {
    code: 'D13',
    group: 'D',
    free: true,
    name: 'Area Statement FAR',
    description:
      'AREA STATEMENT + FAR: built-up per floor from the slabs (covered area only), FAR deductions from room names (BDA 2019 list), coverage at ground level; area schemes SD…',
  },
  {
    code: 'D14',
    group: 'D',
    free: false,
    name: 'Typical Details Sheets',
    description:
      'TYPICAL DETAILS cut from the model: wall section (through a window, footing to parapet), window head + sill, floor build-up, roof + parapet, staircase section, toilet…',
  },
  {
    code: 'D15',
    group: 'D',
    free: false,
    name: 'Elevation Section Sheet',
    description:
      'ELEVATION / SECTION SHEET: open the sheet with the elevations or sections (or one elevation) - view template (material colour + hatch, grey poche, elements behind…',
  },
  {
    code: 'D16',
    group: 'D',
    free: false,
    name: 'Auto Dimension Plan Strings',
    description:
      'AUTO DIMENSION in the open plan: Grid-to-Grid (chain + overall), Wall-to-Wall (outside spans, room widths / lengths, overall building), Wall-to-Door, Wall-to-Window,…',
  },
  {
    code: 'D16a',
    group: 'D',
    free: false,
    name: 'Grid To Grid',
    description: 'Grid-to-grid dimension strings (chain + overall) in the open plan.',
  },
  {
    code: 'D16b',
    group: 'D',
    free: false,
    name: 'Wall To Wall',
    description: 'Wall-to-wall dimension strings: outside spans and the room widths / lengths inside.',
  },
  {
    code: 'D16c',
    group: 'D',
    free: false,
    name: 'Wall To Door',
    description: 'Dimension strings from the walls to every door opening in the open plan.',
  },
  {
    code: 'D16d',
    group: 'D',
    free: false,
    name: 'Wall To Window',
    description: 'Dimension strings from the walls to every window opening in the open plan.',
  },
  {
    code: 'D16e',
    group: 'D',
    free: false,
    name: 'Wall Thickness',
    description: 'One small dimension across every wall showing its thickness.',
  },
  {
    code: 'D16f',
    group: 'D',
    free: false,
    name: 'Overall Size',
    description: 'The outermost overall dimension strings of the building in the open plan.',
  },
  {
    code: 'D17',
    group: 'D',
    free: false,
    name: 'Clean Lines Preview Delete',
    description:
      'CLEAN LINES: remove Detail Lines of the current view, of the open (visible) views, of all views, or Model Lines of the project. PREVIEW counts, DELETE asks for…',
  },
  {
    code: 'E01',
    group: 'E',
    free: false,
    name: 'Model QA Report To Excel',
    description:
      'Model health check before every issue: warnings, rooms, views not on sheets, sheet numbers, CAD imports, links, in-place families, groups, purgeable, levels - QA…',
  },
  {
    code: 'E02',
    group: 'E',
    free: false,
    name: 'Export PDF DWG With Transmittal From Excel',
    description:
      'Issue sheets: PDF + DWG per sheet with ISO 19650 file names, a transmittal per issue and an issue register in Excel',
  },
  {
    code: 'E03',
    group: 'E',
    free: false,
    name: 'Export PDF DWG IFC NWC',
    description:
      'EXPORT: PDF (full fit paper, separate or combined) + DWG of the current page or a batch of sheets, IFC + NWC of a 3D view, to the folder you choose with file names…',
  },
  {
    code: 'E04',
    group: 'E',
    free: false,
    name: 'Export PDF DWG IFC NWC Settings In Script',
    description:
      "The same PDF, DWG, IFC and NWC export as E03, with every setting typed into the graph's inputs instead of a window - handy for repeat runs",
  },
  {
    code: 'A14.01',
    group: 'A',
    free: false,
    name: 'Project Template Apply All',
    description:
      'PROJECT TEMPLATE: creates every part of the template in one run - patterns, materials, styles, types, systems, parameters, filters, view templates, annotation styles, schedules and sheets',
  },
  {
    code: 'A14.02',
    group: 'A',
    free: false,
    name: 'Project Template Materials and Hatches',
    description:
      'PROJECT TEMPLATE: creates the hatch (fill) patterns and the materials from the standards file',
  },
  {
    code: 'A14.03',
    group: 'A',
    free: false,
    name: 'Project Template Line Patterns and Styles',
    description: 'PROJECT TEMPLATE: creates the line patterns and the line styles',
  },
  {
    code: 'A14.04',
    group: 'A',
    free: false,
    name: 'Project Template Object Styles',
    description: 'PROJECT TEMPLATE: sets object style weights, colours, patterns and materials by category',
  },
  {
    code: 'A14.05',
    group: 'A',
    free: false,
    name: 'Project Template Element Types',
    description:
      'PROJECT TEMPLATE: creates wall, floor, ceiling, roof and family types (run 02 first so the layer materials exist)',
  },
  {
    code: 'A14.06',
    group: 'A',
    free: false,
    name: 'Project Template MEP System Types',
    description: 'PROJECT TEMPLATE: creates duct, pipe and cable tray types and system types',
  },
  {
    code: 'A14.07',
    group: 'A',
    free: false,
    name: 'Project Template View Filters',
    description: 'PROJECT TEMPLATE: creates the view filters',
  },
  {
    code: 'A14.08',
    group: 'A',
    free: false,
    name: 'Project Template View Templates',
    description: 'PROJECT TEMPLATE: creates the view templates (run 07 first so the filters exist)',
  },
  {
    code: 'A14.09',
    group: 'A',
    free: false,
    name: 'Project Template Apply View Templates',
    description: 'PROJECT TEMPLATE: puts the templates on the views whose names contain the text you give',
  },
  {
    code: 'A14.10',
    group: 'A',
    free: false,
    name: 'Project Template Annotation Styles',
    description: 'PROJECT TEMPLATE: creates text, dimension, grid and level types',
  },
  {
    code: 'A14.11',
    group: 'A',
    free: false,
    name: 'Project Template Parameters',
    description:
      'PROJECT TEMPLATE: creates and binds the shared parameters, including sheet status and revision',
  },
  {
    code: 'A14.12',
    group: 'A',
    free: false,
    name: 'Project Template Schedules',
    description: 'PROJECT TEMPLATE: creates the schedules',
  },
  {
    code: 'A14.13',
    group: 'A',
    free: false,
    name: 'Project Template Sheets',
    description: 'PROJECT TEMPLATE: creates sheets with ISO 19650 identifiers, status WIP and revision R00',
  },
  {
    code: 'A14.14',
    group: 'A',
    free: false,
    name: 'Project Template Check Model',
    description:
      'PROJECT TEMPLATE: changes nothing - compares the model with the standards file and runs the naming and quality checks',
  },
  {
    code: 'A14.15',
    group: 'A',
    free: false,
    name: 'Project Template Show Errors',
    description: 'PROJECT TEMPLATE: lists the problems found by the last run, with how to fix each one',
  },
  {
    code: 'A14.16',
    group: 'A',
    free: false,
    name: 'Project Template Import Standards',
    description:
      'PROJECT TEMPLATE: choose the standards file (Excel or CSV); it is checked and remembered for all the other buttons',
  },
  {
    code: 'A14.17',
    group: 'A',
    free: false,
    name: 'Project Template Export Standards',
    description: 'PROJECT TEMPLATE: writes a starter standards file and the settings of the open model',
  },
  {
    code: 'A14.18',
    group: 'A',
    free: false,
    name: 'Project Template Reset',
    description: 'PROJECT TEMPLATE: undoes the last template run that changed this project',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Architecture Standards',
    description:
      'DISCIPLINE STANDARDS: architecture materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Interior Standards',
    description:
      'DISCIPLINE STANDARDS: interior materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Structure Standards',
    description:
      'DISCIPLINE STANDARDS: structure materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'MEP Standards',
    description:
      'DISCIPLINE STANDARDS: mechanical, electrical, plumbing, HVAC and fire materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'HVAC Standards',
    description:
      'DISCIPLINE STANDARDS: HVAC materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Electrical Standards',
    description:
      'DISCIPLINE STANDARDS: electrical materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Plumbing Standards',
    description:
      'DISCIPLINE STANDARDS: plumbing materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Fire Protection Standards',
    description:
      'DISCIPLINE STANDARDS: fire protection materials, hatches, line styles, object styles, filters and view templates - preview first, then apply; one Undo reverses it',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Colors and Hatches',
    description: 'Materials, hatches, line styles, object styles and filter colours of a discipline',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Line Styles',
    description: 'Creates the line patterns and line styles of the standards, without duplicates',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Filters',
    description: 'Creates view filters and puts them on the view templates, without duplicates',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'View Templates',
    description: 'Creates or updates view templates and puts their filters on them',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Import Standards From Excel',
    description: 'Checks the standards Excel, lists every fault, then applies the good rows',
  },
  {
    code: 'QC',
    group: 'A',
    free: false,
    name: 'Check Model Errors',
    description: 'Missing parameters, duplicate marks, materials, templates, filters and names - read only',
  },
  {
    code: 'QC',
    group: 'A',
    free: false,
    name: 'Validate Standards',
    description: 'Compares the model with the standards Excel - read only',
  },
  {
    code: 'QC',
    group: 'A',
    free: false,
    name: 'Update Existing Model',
    description: 'Brings an existing model up to the standards - preview and confirm first',
  },
  {
    code: 'STD',
    group: 'A',
    free: false,
    name: 'Export Standards To Excel',
    description: 'Writes the standards of the open model into a new Excel',
  },
  {
    code: 'HELP',
    group: 'A',
    free: false,
    name: 'Explain Dynamo Workflow',
    description: 'The Dynamo workflow behind each tool, explained in simple words',
  },
  {
    code: 'B28',
    group: 'B',
    free: false,
    name: 'Openings and Penetrations',
    description:
      'Finds pipes / ducts through walls and floors, places parametric opening boxes, keeps their sizes right, numbers them, shows what is missing and exports the schedule; checking changes nothing, every change asks first',
  },
  {
    code: 'B29',
    group: 'B',
    free: false,
    name: 'Connect Walls',
    description:
      'Finds walls that do not meet (open corners, gaps, overshoots, joins switched off) and connects them - selected walls, one floor or all floors; one Undo',
  },
  {
    code: 'B30',
    group: 'B',
    free: false,
    name: 'Change Wall Type',
    description:
      'Changes the type or thickness of selected walls, one floor or all walls; shows what will change first; curtain, grouped and pinned walls left alone',
  },
  {
    code: 'B31',
    group: 'B',
    free: false,
    name: 'Parapet',
    description:
      'Parapet walls along the outer edge of selected floors, with preview, replace on re-run and a CSV report',
  },
  {
    code: 'B32',
    group: 'B',
    free: false,
    name: 'Room Windows',
    description:
      'Each room gets windows on its external walls, sized from its floor area; toilets get a high ventilator',
  },
  {
    code: 'B34',
    group: 'B',
    free: false,
    name: 'Glass Curtain Wall',
    description:
      'Glass curtain walls with posts and curtain-wall doors from Revit lines (circles = doors) or the glass in the linked CAD; preview, confirm, one Undo, CSV report',
  },
  {
    code: 'B35',
    group: 'B',
    free: false,
    name: 'Steel Fence Planter',
    description:
      'Steel lattice fence with posts at equal bays, top / bottom rail, 45 deg lattice and a concrete planter box, following the lines you draw; preview, one Undo',
  },
  {
    code: 'B36',
    group: 'B',
    free: false,
    name: 'Pick Me',
    description:
      'Pick ONE element (or a type by name) and select every element that matches it - same type, family or category, in the view or the whole model; changes nothing',
  },
  {
    code: 'B37',
    group: 'B',
    free: false,
    name: 'CAD Contours to Toposolid',
    description:
      'Terrain (Toposolid, Revit 2024+) from 3D CAD contours: layer choice, units, coordinates; bad points removed and reported; preview, one Undo, Excel report',
  },
  {
    code: 'B38',
    group: 'B',
    free: false,
    name: 'Survey Points to Toposolid',
    description:
      'Terrain (Toposolid, Revit 2024+) from survey points in CSV / TXT / Excel: column mapping, units, datum, coordinates; bad points skipped and reported; preview, one Undo',
  },
  {
    code: 'B39',
    group: 'B',
    free: false,
    name: 'Site Edge Wall Roads Green',
    description:
      'Site edge from lines or CAD: stepped compound wall with piers, inside road + curbs, service road / highway with divider and lane marks, green verge and slope; preview, one Undo, Excel report',
  },
  {
    code: 'B40',
    group: 'B',
    free: false,
    name: 'Footings Below Columns',
    description:
      'Footings below columns: isolated, combined, strip, stepped, pile cap, PCC bed - by building, level or zone; validation, preview table, one Undo, Excel report',
  },
  {
    code: 'KIT',
    group: 'B',
    free: false,
    name: 'Column Control',
    description: 'Checks columns and changes the size / rotation of the ticked ones, keeping them in place',
  },
  {
    code: 'KIT',
    group: 'B',
    free: false,
    name: 'Door Swing',
    description: 'Checks and corrects which way doors open; only the ticked doors are flipped',
  },
  {
    code: 'KIT',
    group: 'B',
    free: false,
    name: 'Sill Height Check',
    description: 'Lists window sill heights, flags missing / wrong ones and corrects the ticked windows',
  },
  {
    code: 'C10',
    group: 'C',
    free: false,
    name: 'Interior Elevations',
    description:
      'Interior elevations for rooms: one marker per room, views A-D, crop to room + offset, view template, scale, names, optional sheets; editable preview, one Undo, Excel report',
  },
  {
    code: 'INT',
    group: 'C',
    free: false,
    name: 'Ceiling From Rooms',
    description: 'Ceilings inside room boundaries with your own ceiling type; preview first, one Undo',
  },
  {
    code: 'INT',
    group: 'C',
    free: false,
    name: 'Floor From Rooms',
    description: 'Floor finishes inside room boundaries with your own floor type; preview first, one Undo',
  },
  {
    code: 'INT',
    group: 'C',
    free: false,
    name: 'Furniture From Excel',
    description: 'Places and numbers furniture from an Excel list; preview first, one Undo',
  },
  {
    code: 'INT',
    group: 'C',
    free: false,
    name: 'Partition Walls From Excel',
    description: 'Straight partition walls from an Excel list; preview first, one Undo',
  },
  {
    code: 'D18',
    group: 'D',
    free: false,
    name: 'Duplicate Views and Place on Sheets',
    description:
      'Copies chosen views (duplicate / with detailing / dependent), names them prefix + number + suffix, sets template, scale and phase, and places them on sheets; editable preview, nothing overwritten',
  },
  {
    code: 'D19',
    group: 'D',
    free: false,
    name: 'Sections and Elevations On Sheet',
    description:
      'From the plan on the current sheet: horizontal + vertical sections and N / S / E / W elevations at one scale that fits, all placed on the same sheet; preview, one Undo',
  },
  {
    code: 'D20',
    group: 'D',
    free: false,
    name: 'Colour Pattern Manager',
    description:
      'Surface / cut pattern and colour, line colour / weight / pattern, transparency and halftone for selected elements - as view overrides, material update or view filters; preview, reset, Excel report',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: '3D Views and Elevations',
    description:
      'New named 3D views and elevations for the whole project, per level or for chosen elements; saves them as PNG / PDF / DWG; only adds views',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Area Statement',
    description:
      'Floor-wise and overall areas, a room area schedule, and the FAR statement sheet and area plans (D13 engine)',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Brickwork Quantity',
    description: 'Length, height, thickness, net area and volume of brick / block walls - read only',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Concrete Quantity',
    description:
      'Element-wise and overall concrete volume; changes the model only if you ask for Revit schedules',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Door Schedule',
    description: 'Creates or updates the door schedule for all or chosen doors',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Window Schedule',
    description: 'Creates or updates the window schedule for all or chosen windows',
  },
  {
    code: 'KIT',
    group: 'D',
    free: false,
    name: 'Material List',
    description:
      'Materials with types, counts, areas, volumes and sizes; changes the model only if you ask for takeoff schedules',
  },
  {
    code: 'E05',
    group: 'E',
    free: false,
    name: 'Revit Version Converter',
    description:
      'Moves levels, grids and basic walls from a newer Revit to an older one; batch upgrade copies, IFC export / open, CAD saved in another AutoCAD version; nothing changes before you confirm',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Asset ID Numbers',
    description: 'Gives every asset a unique identification number and finds duplicates',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Asset Information',
    description: 'Assigns status, system, serial number, warranty, supplier and location to assets',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Asset Schedules',
    description: 'Room-wise asset schedules and equipment schedules, in Revit and Excel',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Asset Reports',
    description: 'Asset information report and BIM data compliance report in one Excel file - read only',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Codes',
    description: 'Assigns material and equipment codes from an Excel table and checks classification codes',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Data Check',
    description: 'Missing, empty, incorrect and duplicate values, family information and COBie - read only',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Fill and Edit Data',
    description: 'Automatic parameter filling and bulk editing, with a preview first',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Data From Excel',
    description: 'Writes values from an Excel file into element parameters, after a preview',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Data To Excel',
    description: 'Exports chosen parameters of chosen elements to Excel; edit the file and import it back',
  },
  {
    code: 'DATA',
    group: 'F',
    free: false,
    name: 'Map Parameters',
    description: 'Copies values between differently named parameters of different families',
  },
  {
    code: 'MGR',
    group: 'F',
    free: false,
    name: 'Model Problems',
    description:
      'One list of what is wrong in the model, with one-click fixes, links to the other I&I tools and a history',
  },
  {
    code: 'MGR',
    group: 'F',
    free: false,
    name: 'Progress Report',
    description: 'Completed and still-open problems from the Model Problems history - read only',
  },
  {
    code: 'MGR',
    group: 'F',
    free: false,
    name: 'Folder Structure',
    description: 'Makes the project folders on this computer; nothing is deleted, moved or renamed',
  },
  {
    code: 'MGR',
    group: 'F',
    free: false,
    name: 'Working Time Tracker',
    description:
      'Records Revit working time in the background; the report opens with the BIM Manager password',
  },
  {
    code: 'AI',
    group: 'F',
    free: false,
    name: 'I&I Assistant',
    description: 'Side window that helps you find and run the right I&I tool for the job',
  },
  {
    code: 'LIST',
    group: 'F',
    free: false,
    name: 'Scripts List',
    description:
      'Every button of the I&I tab in one searchable list; run any of them from here; new scripts appear by themselves',
  },
];
