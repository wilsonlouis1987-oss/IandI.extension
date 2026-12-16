# -*- coding: utf-8 -*-
"""Licence - activate, check or move your I&I BIM Tools licence."""
__title__ = 'Licence'
__doc__ = 'Activate your I&I BIM Tools licence key, see its status, or move it to another computer.'

import os
import sys

from pyrevit import forms

LIB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), 'lib')
if LIB not in sys.path:
    sys.path.append(LIB)
import iilic_core as lic  # noqa: E402

ACT, STATUS, DEACT, BUY = 'Activate a licence key', 'Licence status', 'Deactivate this computer', 'Buy a licence'

choice = forms.CommandSwitchWindow.show([ACT, STATUS, DEACT, BUY], message='I&I BIM Tools licence')

if choice == ACT:
    key = forms.ask_for_string(prompt='Paste your licence key (IIBT-XXXXX-...):', title='Activate I&I BIM Tools')
    if key:
        ok, msg = lic.activate(key, __revit__)  # noqa: F821
        forms.alert(msg, title='Licence activated' if ok else 'Activation failed')
elif choice == STATUS:
    forms.alert(lic.status_text(__revit__), title='I&I BIM Tools licence')  # noqa: F821
elif choice == DEACT:
    if forms.alert('Remove this computer from your licence?\nThe tools here go back to trial / preview.',
                   title='Deactivate', yes=True, no=True):
        ok, msg = lic.deactivate()
        forms.alert(msg, title='Deactivated' if ok else 'Could not deactivate')
elif choice == BUY:
    import webbrowser
    webbrowser.open(lic.SHOP)
