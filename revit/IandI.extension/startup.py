# -*- coding: utf-8 -*-
"""pyRevit runs this at Revit start and on every Reload, before it builds the ribbon: paint the I&I watermark."""
try:
    import iilic_ribbon
    iilic_ribbon.start()
except Exception:
    pass
