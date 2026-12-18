# -*- coding: utf-8 -*-
"""B30 Change Wall Type: reading and changing walls and wall types in Revit."""
from Autodesk.Revit import DB

import cwt_core as core

MM = 1.0 / 304.8                       # Revit works in feet


def number(element_id):
    return element_id.Value if hasattr(element_id, 'Value') else element_id.IntegerValue


def name_of(element):
    try:
        return DB.Element.Name.GetValue(element)       # the way that works for types in IronPython
    except Exception:
        return element.Name


def types(doc):
    """{number: {'name', 'mm', 'basic'}}, {number: WallType}"""
    info, found = {}, {}
    for kind in list(DB.FilteredElementCollector(doc).OfClass(DB.WallType).ToElements()):
        if kind.Kind == DB.WallKind.Curtain:
            continue
        key = number(kind.Id)
        basic = kind.Kind == DB.WallKind.Basic
        info[key] = {'name': name_of(kind), 'mm': kind.Width / MM if basic else 0.0, 'basic': basic}
        found[key] = kind
    return info, found


def walls(doc, wanted):
    """walls that may be changed, and how many are left alone and why"""
    out, elements = [], {}
    left = {'curtain': 0, 'in a group': 0, 'pinned': 0}
    for wall in list(DB.FilteredElementCollector(doc).OfClass(DB.Wall).WhereElementIsNotElementType().ToElements()):
        if wall.IsStackedWallMember or not wanted(wall):
            continue
        if wall.WallType.Kind == DB.WallKind.Curtain:
            left['curtain'] += 1
        elif number(wall.GroupId) > 0:
            left['in a group'] += 1
        elif wall.Pinned:
            left['pinned'] += 1
        else:
            key = number(wall.Id)
            out.append({'id': key, 'type': number(wall.WallType.Id)})
            elements[key] = wall
    return out, elements, left


def make_type(source, name, thickness_mm):
    """a copy of the source type with its core layer changed to give the wanted total thickness"""
    structure = source.GetCompoundStructure()
    if structure is None:
        raise ValueError(u'this type has no layers')
    widths = [layer.Width / MM for layer in structure.GetLayers()]
    choice = core.layer_to_change(widths, structure.GetFirstCoreLayerIndex(), structure.GetLastCoreLayerIndex(),
                                  thickness_mm)
    if choice is None:
        raise ValueError(u'its finish layers are already thicker than %d mm' % round(thickness_mm))
    new = source.Duplicate(name)
    copy = new.GetCompoundStructure()
    copy.SetLayerWidth(choice[0], choice[1] * MM)
    new.SetCompoundStructure(copy)
    return new


def apply(doc, rows, wall_elements, type_elements, thickness=None):
    """one transaction = one Undo -> (walls changed, names of new types, errors)"""
    done, made, errors = [], [], []
    transaction = DB.Transaction(doc, 'I&I: change wall type')
    transaction.Start()
    try:
        for row in rows:
            if row['why']:
                continue
            if row['new']:
                part = DB.SubTransaction(doc)
                part.Start()
                try:
                    target = make_type(type_elements[row['from']], row['new'], thickness)
                    part.Commit()
                    made.append(row['new'])
                except Exception as ex:
                    part.RollBack()
                    errors.append(u'type %s: %s' % (row['new'], ex))
                    continue
            else:
                target = type_elements[row['to']]
            for key in row['walls']:
                part = DB.SubTransaction(doc)
                part.Start()
                try:
                    wall_elements[key].ChangeTypeId(target.Id)
                    part.Commit()
                    done.append(key)
                except Exception as ex:
                    part.RollBack()
                    errors.append(u'wall %s: %s' % (key, ex))
        if done:
            transaction.Commit()
        else:
            transaction.RollBack()             # nothing changed: do not leave empty new types behind
            made = []
    except Exception:
        transaction.RollBack()
        raise
    return done, made, errors
