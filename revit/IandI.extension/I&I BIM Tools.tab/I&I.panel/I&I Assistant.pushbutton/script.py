# -*- coding: utf-8 -*-
"""Show or hide the I&I Assistant side window."""
# I&I BIM Tools licence check (added by the I&I build - do not remove)
from iilic_core import require as _iandi_require
_iandi_require('I&I Assistant', 'F', 'I&I Assistant')
from System import AppDomain, Guid
from Autodesk.Revit import UI
from Autodesk.Revit.UI import TaskDialog

TITLE = 'I&I Assistant'
PANE = UI.DockablePaneId(Guid('7c1f2a90-4b6d-4e8a-9a3f-2d5e8c71b4a6'))   # same as iia_panel.PANE_ID

if not UI.DockablePane.PaneIsRegistered(PANE):
    TaskDialog.Show(TITLE, 'Close Revit and open it again once. The side window is added while Revit starts.\n\n'
                           'If this still shows afterwards, see the file ii_assistant.log in your TEMP folder.')
else:
    try:
        pane = __revit__.GetDockablePane(PANE)
        if pane.IsShown():
            pane.Hide()
        else:
            pane.Show()
            try:                      # welcome inside the side window; the window works even if this fails
                welcome = AppDomain.CurrentDomain.GetData('IIA_WELCOME')
                if welcome is not None:
                    document = __revit__.ActiveUIDocument
                    welcome(document.Document.Title if document is not None else None)
            except Exception:
                pass
    except Exception as ex:
        TaskDialog.Show(TITLE, 'Open a project first, then press the button again.\n\n%s' % ex)
