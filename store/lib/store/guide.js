// The facts in the user guide (app/guide/page.jsx). npm test compares them with the Revit extension and the
// licence server: the ten trial tools, where their buttons are, the messages quoted, and the offline days.

// Days without internet before a licence stops: the 7-day check, then GRACE_DAYS in iilic_core.py.
export const OFFLINE_DAYS = 30;

// The sizes below are the ones saved in each tool's Dynamo graph, which the ribbon button uses.
export const FREE_TOOLS = [
  {
    code: 'A02',
    title: 'Levels from Excel',
    where: ['Setup', 'Levels'],
    use: 'Change all your levels in one Excel list. Revit then follows the list.',
    before: 'Save your Revit project first. The Excel file goes in the same folder.',
    steps: [
      'Click the button. The first time, the tool makes an Excel file with your levels and opens it.',
      'In Excel, change the level names or heights. To add a level, add a row.',
      'Save the Excel file and close it.',
      'Click the button again. Revit now matches the Excel file.',
    ],
    good: 'New levels also get a floor plan and a ceiling plan.',
    careful:
      'If you delete a row in Excel, the tool deletes that level in Revit. A level that has walls, floors or rooms on it is kept.',
  },
  {
    code: 'A07',
    title: 'Project units',
    where: ['Setup', 'Project Units'],
    use: 'Change the project and all dimensions to millimetres in one click.',
    steps: [
      'Click the button. A box asks: “Change the project units now?”',
      'Click “Preview only - change nothing” to see what will change.',
      'Click the button again and choose “Yes - make the changes”.',
    ],
    good: 'Lengths show in mm, areas in m² and volumes in m³. Your model does not change size.',
  },
  {
    code: 'B01',
    title: 'Grids from CAD',
    where: ['Model', 'More Model', 'B01 Grids from CAD'],
    use: 'Make Revit grids from the grid lines in a CAD drawing.',
    before:
      'Link the CAD drawing in Revit. Its grid lines should be on a layer with GRID or AXIS in the name, or end in a circle.',
    steps: [
      'Click the CAD drawing to select it.',
      'Click the button.',
      'Read the report. It lists the grids that were made.',
    ],
    good: 'The tool also adds grid dimensions to your plans. If you run it again, it updates the grids. It does not make them twice.',
    careful: 'This tool starts at once. It does not show a preview.',
  },
  {
    code: 'B12',
    title: 'Walls from lines or CAD',
    where: ['Model', 'Walls + Doors', 'B12 Line or CAD to Wall'],
    use: 'Turn lines, or a CAD plan, into walls with doors.',
    before: 'Open a floor plan. Load a door family if your project has none.',
    steps: [
      'Draw one line for each wall. Leave a gap where you want a door. Or link a CAD plan.',
      'Click the button.',
      'Read the report. It shows how many walls and doors were made.',
    ],
    good: 'Walls are 230 mm thick and 3000 mm high. Gaps from 600 to 4000 mm become doors, 2100 mm high. A room with no door gets one.',
    careful: 'This tool starts at once. It does not show a preview.',
  },
  {
    code: 'B15',
    title: 'Shaft openings',
    where: ['Model', 'Openings', 'B15 Shaft Openings'],
    use: 'Make shaft openings from boxes with an X.',
    before: 'Open a floor plan.',
    steps: [
      'Draw a box where you want the shaft. Draw an X in it, from corner to corner. An X in a linked CAD plan works too.',
      'Click the button.',
      'Read the report. It shows how many shafts were made.',
    ],
    good: 'Each shaft starts 300 mm below the level and is 3000 mm high. The X is drawn in every plan the shaft goes through.',
    careful: 'This tool starts at once. It does not show a preview.',
  },
  {
    code: 'B16',
    title: 'Slab on outer walls',
    where: ['Model', 'Structure', 'B16 Slab on Outer Wall'],
    use: 'Make a floor slab that follows the outside of your walls.',
    before: 'Open the floor plan. The outer walls must be closed all the way round.',
    steps: ['Click the button.', 'Read the report, then check the slab in 3D.'],
    good: 'The slab is concrete, 150 mm thick. If you run it again, the old slab is replaced.',
    careful: 'This tool starts at once. It does not show a preview.',
  },
  {
    code: 'B22',
    title: 'Grids with names from CAD',
    where: ['Model', 'More Model', 'B22 Grids from Image or CAD'],
    use: 'Make grids from CAD and keep the names from the drawing. It asks you first.',
    before: 'Open the floor plan that has the CAD drawing in it.',
    steps: [
      'Click the button. A box asks: “Make the grids now?”',
      'Click “Preview only - change nothing” to check the names.',
      'Click the button again and choose “Yes - make the changes”.',
    ],
    good: 'If AutoCAD is on your computer, the grid names are read from the drawing. Names that could not be read are listed as guessed.',
  },
  {
    code: 'C03',
    title: 'Wall skirting',
    where: ['Interior', 'More Interior', 'C03 Wall Skirting'],
    use: 'Add skirting to the walls of your rooms.',
    before: 'Place rooms in your plan first.',
    steps: [
      'Click the button. Choose the building, phase and level. Click Continue.',
      'Set the side, height and thickness. They start at 100 mm high and 15 mm thick.',
      'Click Preview to check.',
      'Click Apply, then Yes.',
    ],
    good: 'Skirting stops at doors and openings. Use the same window later to update it, check it, export a report or remove it.',
  },
  {
    code: 'D09',
    title: 'Sheets from views',
    where: ['Sheets', 'More Drawings', 'D09 Sheets from View List'],
    use: 'Find the views that are not on a sheet, and make a sheet for each one.',
    before: 'Load your title block.',
    steps: [
      'Click the button. A box asks: “Create the sheets now?”',
      'Click “Preview only - change nothing”. You see the list of new sheets.',
      'Click the button again and choose “Yes - make the changes”.',
    ],
    good: 'Sheet numbers start at A-101. Views that are already on a sheet stay there.',
  },
  {
    code: 'D13',
    title: 'Area statement and FAR',
    where: ['Sheets', 'More Drawings', 'D13 Area Statement FAR'],
    use: 'Get the built-up area of every floor, as area plans, a sheet and an Excel file.',
    before: 'Model your floor slabs and name your rooms. Save the project.',
    steps: [
      'Click the button. A box asks: “Make the area statement now?”',
      'Click “Preview only - change nothing” to see the numbers.',
      'Click the button again and choose “Yes - make the changes”.',
    ],
    good: 'You get a sheet with number FAR-01, and an Excel file next to your project.',
    careful: 'The FAR rules come from the BDA 2019 list. Check the numbers with the rules in your city.',
  },
];

// What people see when something is wrong. message = the exact words in Revit ('…' = more words before or after).
export const PROBLEMS = [
  {
    title: 'I do not see the I&I BIM Tools tab',
    fix: 'Check that you see the pyRevit tab. If not, install pyRevit first, then run our installer again. If you do see it, click pyRevit, then Reload. Or close Revit and open it again.',
  },
  {
    message: '…connect this computer to the internet once to start your free 30-day trial.',
    fix: 'Connect to the internet, then click the tool again.',
  },
  {
    message: '…the 30-day trial has ended.',
    fix: 'The free trial is over on this computer. Buy a licence to go on.',
  },
  {
    message: '…is part of I&I BIM Tools…',
    fix: 'This tool needs a licence. Buy All Access, or the pack for its group. If you have a key, activate it.',
  },
  {
    message: 'That does not look like an I&I licence key.',
    fix: 'Copy the full key from the email. It starts with IIBT.',
  },
  {
    message: 'Licence key not found. Check it was copied completely.',
    fix: 'Part of the key is missing or wrong. Copy it from the email again. Do not type it by hand.',
  },
  {
    message: 'This key is for Revit…',
    fix: 'Your key is for another Revit version. Open that version. Did you buy the wrong one? Write to us within 7 days and we change it.',
  },
  {
    message: 'This key is already active on another computer…',
    fix: 'On the other computer, click Licence, then “Deactivate this computer”. Then try again here. If you do not have that computer any more, write to us.',
  },
  {
    message: 'This yearly licence ended on…',
    fix: 'Your year is over. It does not renew by itself. Buy it again to go on.',
  },
  {
    message: 'No connection to the licence server. Check the internet connection.',
    fix: 'Check your internet. In an office, ask your IT team to allow store.i-and-i-bim.com.',
  },
  {
    title: 'I paid but I have no key',
    fix: 'Wait 5 minutes. Look in your spam folder. Check the inbox of the Google account you used to buy. Still nothing? Send us your payment ID.',
  },
  {
    title: 'A tool shows an error or does nothing',
    fix: 'Press Ctrl + Z to undo. Check that you opened the right view, and that your model has what the tool needs. Then try again. If it still fails, write to us.',
  },
];
