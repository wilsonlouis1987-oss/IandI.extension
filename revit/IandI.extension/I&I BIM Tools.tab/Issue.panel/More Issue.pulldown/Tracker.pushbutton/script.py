# -*- coding: utf-8 -*-
# I&I BIM Tools licence check (added by the I&I build - do not remove)
from iilic_core import require as _iandi_require
_iandi_require('Tracker', 'F', 'Tracker')
"""Tracker - I&I Revit Working-Time Monitor: opens the Revit Working Time report after the BIM Manager password.
The time itself is recorded by itself in the background (lib\\iitr_core.py, started from startup.py)."""
import iitr_ui

iitr_ui.run()
