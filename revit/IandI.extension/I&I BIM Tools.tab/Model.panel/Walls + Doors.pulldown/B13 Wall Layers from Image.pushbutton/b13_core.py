# -*- coding: utf-8 -*-
# =====================================================================
#  DETAIL2BIM - B13 WALL TYPE + WALLS FROM A WALL SECTION DETAIL IMAGE (JPG / PNG)   (Revit 2026)   v1
#  Picture of a wall section (brick | insulation | air gap | block | plaster ...)  ->
#    1. finds the layer lines (long vertical lines through the wall) and each layer's share of the thickness
#    2. guesses each layer's material from its hatch: brick courses, block courses, cross-hatch insulation,
#       empty = air gap / plaster, solid or dotted = concrete
#    3. you set the TOTAL thickness (layers keep the picture's proportions) or type every layer in mm
#    4. makes a Revit wall type with those layers (materials with cut patterns), then draws walls with your height
#  The wall must stand upright in the picture (layers left -> right). Crop dimensions / notes away if they get in.
#  Runs in pyRevit (IronPython 2.7) and Dynamo CPython3.
# =====================================================================
import math, os, re

try:
    import clr
    clr.AddReference('RevitAPI')
    clr.AddReference('System.Drawing')
    from Autodesk.Revit.DB import *                       # noqa
    import System
    import System.Drawing as SD
    import System.Drawing.Imaging as SDI
    import System.Drawing.Drawing2D as SD2
    from System.Collections.Generic import List
    REVIT = True
except Exception:                                         # plain Python: unit tests of the detection
    REVIT = False

MMF = 1.0 / 304.8
LOG = os.path.join(os.environ.get('APPDATA', ''), 'pyRevit', 'DETAIL2BIM_log.txt')
INK_THR = 200                                             # lighter than this = paper (JPEG fuzz, line halos)

# material keyword -> (code, Revit layer function name, cut-pattern keywords, colour for the preview)
KINDS = [
    ('BRICK', 'BRK', 'Finish1', ['brick', 'masonry'], (200, 90, 60)),
    ('BLOCK', 'BLK', 'Structure', ['concrete block', 'block', 'cmu', 'masonry'], (150, 150, 160)),
    ('INSUL', 'INS', 'Insulation', ['insulation', 'diagonal crosshatch', 'crosshatch', 'cross hatch'], (240, 200, 40)),
    ('AIR', 'AIR', 'Insulation', [], (120, 190, 255)),
    ('CAVITY', 'AIR', 'Insulation', [], (120, 190, 255)),
    ('PLASTER', 'PLS', 'Finish2', ['plaster', 'sand', 'stipple'], (230, 230, 200)),
    ('RENDER', 'PLS', 'Finish1', ['plaster', 'sand', 'stipple'], (230, 230, 200)),
    ('GYPSUM', 'GYP', 'Finish2', ['gypsum', 'plaster'], (230, 230, 200)),
    ('BOARD', 'BRD', 'Substrate', ['wood', 'plywood', 'gypsum'], (210, 180, 120)),
    ('CONCRETE', 'RC', 'Structure', ['concrete'], (170, 170, 170)),
    ('RCC', 'RC', 'Structure', ['concrete'], (170, 170, 170)),
    ('STONE', 'STN', 'Finish1', ['stone', 'masonry'], (180, 160, 130)),
    ('CLADDING', 'CLD', 'Finish1', [], (180, 160, 130)),
    ('TILE', 'TIL', 'Finish1', ['tile'], (180, 220, 220)),
    ('MEMBRANE', 'MEM', 'Membrane', [], (60, 60, 60)),
    ('MORTAR', 'MOR', 'Finish1', ['sand', 'stipple', 'plaster'], (215, 205, 180)),
    ('SHEATHING', 'SHT', 'Substrate', ['wood', 'plywood'], (210, 180, 120)),
    ('TIMBER', 'TMB', 'Structure', ['wood', 'timber'], (200, 160, 100)),
    ('STUD', 'STD', 'Structure', [], (200, 160, 100)),
]


def kind_of(name):
    u = str(name).upper()
    for k in KINDS:
        if k[0] in u:
            return k
    return (u, re.sub(r'[^A-Z]', '', u)[:3] or 'GEN', 'Structure', [], (200, 120, 200))


def log(msg):
    try:
        with open(LOG, 'a') as f:
            f.write(str(msg) + '\n')
    except Exception:
        pass


# ------------------------------------------------------------------ image -> grey strings (.NET)
def _gray_bitmap(path, max_px):
    src = SD.Bitmap(path)
    try:
        W0, H0 = src.Width, src.Height
        f = min(1.0, float(max_px) / max(W0, H0))
        W, H = max(1, int(round(W0 * f))), max(1, int(round(H0 * f)))
        bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
        g = SD.Graphics.FromImage(bmp)
        try:
            g.Clear(SD.Color.White)                       # transparent PNG -> white paper
            g.InterpolationMode = SD2.InterpolationMode.HighQualityBicubic
            g.PixelOffsetMode = SD2.PixelOffsetMode.HighQuality
            cm = SDI.ColorMatrix()                        # colour -> grey (luminance)
            cm.Matrix00 = cm.Matrix01 = cm.Matrix02 = 0.299
            cm.Matrix10 = cm.Matrix11 = cm.Matrix12 = 0.587
            cm.Matrix20 = cm.Matrix21 = cm.Matrix22 = 0.114
            ia = SDI.ImageAttributes()
            ia.SetColorMatrix(cm)
            g.DrawImage(src, SD.Rectangle(0, 0, W, H), 0, 0, W0, H0, SD.GraphicsUnit.Pixel, ia)
        finally:
            g.Dispose()
        return bmp, W0, H0, f
    finally:
        src.Dispose()


def _rows_of(bmp):
    from System.Runtime.InteropServices import Marshal
    W, H = bmp.Width, bmp.Height
    data = bmp.LockBits(SD.Rectangle(0, 0, W, H), SDI.ImageLockMode.ReadOnly, SDI.PixelFormat.Format24bppRgb)
    try:
        stride = abs(data.Stride)
        n = stride * H
        arr = System.Array.CreateInstance(System.Byte, n)
        Marshal.Copy(data.Scan0, arr, 0, n)
    finally:
        bmp.UnlockBits(data)
    s = System.Text.Encoding.GetEncoding(28591).GetString(arr)   # 1 char per byte, native speed
    return [s[y * stride: y * stride + 3 * W: 3] for y in range(H)]


def load_gray(path, max_px=1600):
    """-> grey rows, grey columns (strings, one char per pixel, chr(0)=black .. chr(255)=white), original size, factor"""
    bmp, W0, H0, f = _gray_bitmap(path, max_px)
    try:
        rows = _rows_of(bmp)
        bmp.RotateFlip(SD.RotateFlipType.Rotate90FlipX)   # = transpose: row x of this = column x of the picture
        cols = _rows_of(bmp)
    finally:
        bmp.Dispose()
    return rows, cols, (W0, H0), f


# ------------------------------------------------------------------ detection (pure Python on strings)
def otsu(gray_rows):
    big = ''.join(gray_rows)
    step = max(1, len(big) // 300000)
    smp = big[::step]
    hist = [smp.count(chr(i)) for i in range(256)]
    total = float(sum(hist)) or 1.0
    sum_all = sum(i * h for i, h in enumerate(hist))
    wb, sb, best, thr = 0.0, 0.0, -1.0, 128
    for i in range(256):
        wb += hist[i]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += i * hist[i]
        mb, mf = sb / wb, (sum_all - sb) / wf
        between = wb * wf * (mb - mf) ** 2
        if between > best:
            best, thr = between, i + 1
    return thr


def to_mask(gray, thr):
    """grey strings -> '1' = ink (darker than thr), '0' = paper."""
    if not gray:
        return []
    W = len(gray[0])
    big = ''.join(gray)
    big = re.sub(u'[\\x00-\\x%02x]+' % (max(1, min(255, int(thr))) - 1), lambda m: '\x01' * len(m.group(0)), big)
    big = re.sub(u'[^\\x01]+', lambda m: '0' * len(m.group(0)), big)
    big = big.replace('\x01', '1')
    return [big[i:i + W] for i in range(0, len(big), W)]


def _groups(xs, gap=1):
    out = []
    for x in sorted(xs):
        if out and x - out[-1][1] <= gap:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def _longest(s):
    best = (0, 0, 0)
    for m in re.finditer('1+', s):
        if m.end() - m.start() > best[0]:
            best = (m.end() - m.start(), m.start(), m.end())
    return best


def _hlines(lrows, x0, x1, y0, y1):
    """horizontal lines across the layer interior x0..x1 (rows inked >= 70 %)."""
    w = x1 - x0
    if w < 2:
        return []
    ys = [y for y in range(y0, y1) if lrows[y][x0:x1].count('1') >= 0.7 * w]
    return _groups(ys, 1)


def _diag(irows, x0, x1, y0, y1):
    """-> (share of inked pixels that continue diagonally on the next row, share of those going one way).
       cross-hatch / zigzag insulation: diagonal, both ways.  45 deg brick hatch: diagonal, one way."""
    step = max(1, (y1 - y0) // 150)
    st = dl = dr = 0
    for y in range(y0, y1 - 1, step):
        a, b = irows[y], irows[y + 1]
        for x in range(max(x0, 1), min(x1, len(a) - 1)):
            if a[x] == '1':
                if b[x] == '1':
                    st += 1
                else:
                    l, r = b[x - 1] == '1', b[x + 1] == '1'
                    if l and not r:
                        dl += 1
                    elif r and not l:
                        dr += 1
    dg = dl + dr
    return (dg / float(dg + st) if dg + st else 0.0), (max(dl, dr) / float(dg) if dg else 0.0)


def _blobs(irows, x0, x1, y0, y1):
    """size of the hatch marks, as a share of the layer width: dots / triangles (concrete) ~0.05,
       long hatch strokes (brick, insulation) ~0.5 - 1."""
    if x1 - x0 < 3:
        return 1.0, 0.0
    h = min(y1 - y0, max(60, 2 * (x1 - x0)))
    ys = (y0 + y1 - h) // 2
    win = [irows[y][x0:x1] for y in range(ys, ys + h)]
    w = x1 - x0
    seen = set()
    tot = acc = dots = 0
    small = max(3, int(0.2 * (x1 - x0)))
    for yy in range(h):
        row = win[yy]
        for xx in range(w):
            if row[xx] != '1' or (yy, xx) in seen:
                continue
            seen.add((yy, xx))
            stack = [(yy, xx)]
            n, ax, bx, ay, by = 0, xx, xx, yy, yy
            while stack:
                cy, cx = stack.pop()
                n += 1
                ax, bx, ay, by = min(ax, cx), max(bx, cx), min(ay, cy), max(by, cy)
                for ny in (cy - 1, cy, cy + 1):
                    if 0 <= ny < h:
                        r = win[ny]
                        for nx in (cx - 1, cx, cx + 1):
                            if 0 <= nx < w and r[nx] == '1' and (ny, nx) not in seen:
                                seen.add((ny, nx))
                                stack.append((ny, nx))
            ext = max(bx - ax + 1, by - ay + 1)
            tot += n
            acc += n * ext
            if ext <= small:
                dots += 1
    return ((acc / float(tot)) / w if tot else 1.0), dots * 1000.0 / (w * h)


def detect_layers(grows, gcols, thr_line=0):
    """grey rows + grey columns of the picture -> dict with 'layers' left -> right."""
    H, W = len(grows), len(gcols)
    if not thr_line:
        thr_line = max(110, min(200, otsu(grows)))
    lcols = to_mask(gcols, thr_line)
    lrows = to_mask(grows, thr_line)
    irows = to_mask(grows, INK_THR)
    longest = [_longest(c) for c in lcols]
    # 1. the wall body = where the long vertical lines are
    groups = []
    for frac in (0.35, 0.25, 0.15, 0.08):
        cand = [x for x in range(W) if longest[x][0] >= frac * H]
        groups = _groups(cand, 1)
        if len(groups) >= 2:
            break
    if len(groups) < 2:
        raise Exception('No layer lines found: the picture needs at least 2 long vertical lines (the wall faces). '
                        'Stand the wall upright and crop the picture to the wall.')
    cand = [x for g in groups for x in range(g[0], g[1] + 1)]
    ys0 = sorted(longest[x][1] for x in cand)
    ys1 = sorted(longest[x][2] for x in cand)
    y_top, y_bot = ys0[len(ys0) // 2], ys1[len(ys1) // 2]
    if y_bot - y_top < 8:
        raise Exception('The wall in the picture is too short to read.')
    # 2. layer lines = columns inked over >= 70 % of the body
    bh = y_bot - y_top
    lines = [x for x in range(W) if lcols[x][y_top:y_bot].count('1') >= 0.7 * bh]
    groups = _groups(lines, 1)
    widths = sorted(g[1] - g[0] + 1 for g in groups)
    line_w = widths[len(widths) // 2]
    bounds = []                                           # (x_left_edge_of_interior, x_right_edge, centre) per line
    solid = []
    for g in groups:
        w = g[1] - g[0] + 1
        if w > max(4, 2 * line_w):                        # a wide inked band = a solid-filled layer
            bounds.append((g[0], g[0], g[0] - 0.5))
            bounds.append((g[1], g[1], g[1] + 0.5))
            solid.append((g[0], g[1]))
        else:
            bounds.append((g[0], g[1], (g[0] + g[1]) / 2.0))
    m = max(1, int(0.04 * bh))
    ya, yb = y_top + m, y_bot - m
    layers = []
    for (l0, l1, lc), (r0, r1, rc) in zip(bounds[:-1], bounds[1:]):
        x0, x1 = l1 + 1, r0                               # interior, without the lines
        if x1 - x0 >= 3:                                  # and without the grey halo next to them
            x0, x1 = x0 + 1, x1 - 1
        is_solid = any(s[0] <= x0 and x1 - 1 <= s[1] for s in solid) and x1 > x0
        area = max(1, (x1 - x0) * (yb - ya))
        ink = sum(irows[y][x0:x1].count('1') for y in range(ya, yb)) if x1 > x0 else 0
        hl = _hlines(lrows, x0, x1, ya, yb)
        layers.append({'px': rc - lc, 'x0': lc, 'x1': rc, 'ix0': x0, 'ix1': x1, 'dens': ink / float(area),
                       'nh': len(hl), 'solid': is_solid, 'diag': 0.0, 'oneway': 0.0, 'name': ''})
    # 3. drop empty strips outside the wall (gap to a far line, e.g. a dimension line)
    def empty(L):
        return not L['solid'] and L['dens'] < 0.02 and L['nh'] < 2
    while len(layers) > 1:
        rest = sum(L['px'] for L in layers)
        if empty(layers[0]) and layers[0]['px'] > 0.2 * rest:
            layers.pop(0)
        elif empty(layers[-1]) and layers[-1]['px'] > 0.2 * rest:
            layers.pop()
        else:
            break
    total = sum(L['px'] for L in layers) or 1.0
    # 4. materials from the hatch
    for L in layers:
        rel = L['px'] / total
        iw = L['ix1'] - L['ix0']
        L['blob'], L['dots'] = (_blobs(irows, L['ix0'], L['ix1'], ya, yb) if L['dens'] >= 0.025 and iw >= 3 else (1.0, 0.0))
        if (L['solid'] or L['dens'] >= 0.6) and rel < 0.04:
            L['name'] = 'Membrane'                        # thin black band (DPC, waterproofing)
        elif L['solid'] or L['dens'] >= 0.6:
            L['name'] = 'Concrete'
        elif L['nh'] >= 2 and rel >= 0.12:                # courses / joints across the layer = masonry
            spacing = bh / float(L['nh'])
            if spacing < 1.0 * L['px']:
                L['name'] = 'Brick'
            elif L['dots'] >= 5:
                L['name'] = 'Stone'                       # joints + mortar dots = stone veneer / cladding
            else:
                L['name'] = 'Block'
        elif rel < 0.12:                                  # thin layers
            if L['dots'] >= 5:
                L['name'] = 'Board'                       # dotted: sheathing / board
            elif L['dens'] < 0.3 or iw < 3:
                L['name'] = 'Air'                         # empty strip = cavity / WRB
            else:
                L['name'] = 'Mortar'                      # lines inside: lath + scratch coat, render
        elif L['dens'] >= 0.025:
            L['diag'], L['oneway'] = _diag(irows, L['ix0'], L['ix1'], ya, yb)
            if L['blob'] < 0.2:
                L['name'] = 'Concrete'                    # dots / triangles / stipple
            elif L['oneway'] >= 0.8:
                L['name'] = 'Brick'                       # single 45 deg hatch (CAD / Revit brick)
            else:
                L['name'] = 'Insulation'                  # cross-hatch, zigzag, batt
        else:
            L['name'] = 'Air'
    # empty / thin layers on a face (nothing structural between them and the face) = plaster
    for seq in (layers, layers[::-1]):
        for L in seq:
            if L['px'] / total < 0.10 and not L['solid'] and L['name'] in ('Air', 'Concrete', 'Insulation', 'Mortar'):
                L['name'] = 'Plaster'
            else:
                break
    # exterior side: the side without plaster
    left_pl = layers[0]['name'] == 'Plaster'
    right_pl = layers[-1]['name'] == 'Plaster'
    ext = 'RIGHT' if (left_pl and not right_pl) else 'LEFT'
    return {'layers': layers, 'body': (y_top, y_bot), 'size': (W, H), 'thr': thr_line, 'exterior': ext, 'total_px': total}


# ------------------------------------------------------------------ thickness + the editable layer list
def scale_layers(layers, total_mm, step=5.0):
    """picture proportions -> mm (multiples of step, >= step) adding up exactly to total_mm."""
    mem = [kind_of(L['name'])[2] == 'Membrane' for L in layers]   # membranes have no thickness in Revit
    tot = sum(L['px'] for L, m in zip(layers, mem) if not m) or 1.0
    raw = [0.0 if m else L['px'] / tot * total_mm for L, m in zip(layers, mem)]
    mm = [0.0 if m else max(step, round(r / step) * step) for r, m in zip(raw, mem)]
    diff = total_mm - sum(mm)
    order = sorted([i for i in range(len(mm)) if not mem[i]], key=lambda i: -raw[i]) or [0]
    i = 0
    while abs(diff) >= step / 2.0 and i < 1000:
        j = order[i % len(order)]
        d = step if diff > 0 else -step
        if not mem[j] and mm[j] + d >= step:
            mm[j] += d
            diff -= d
        i += 1
    return mm


def layers_text(names, mms):
    return ' | '.join('{0} {1:g}'.format(n, float(t)) for n, t in zip(names, mms))


def parse_layers(text):
    """'Brick 110 | Insulation 50 | Air 25 | Block 100 | Plaster 15'  ->  [(name, mm), ...]  (exterior first)"""
    out = []
    for part in re.split(r'[|;\n]+', str(text)):
        part = part.strip()
        if not part:
            continue
        m = re.match(r'^(.*?)[\s=:]*(\d+(?:[.,]\d+)?)\s*(?:mm)?$', part)
        if not m or not m.group(1).strip():
            raise Exception('Layer "{0}" needs a name and a thickness in mm, e.g. "Brick 110"'.format(part))
        t = float(m.group(2).replace(',', '.'))
        if t <= 0 and 'MEMBRANE' not in m.group(1).upper():
            raise Exception('Layer "{0}" has no thickness'.format(part))
        out.append((m.group(1).strip(), t))
    if not out:
        raise Exception('No layers given')
    return out


def type_name(layers, prefix='A_WAL_'):
    tot = sum(t for n, t in layers)
    return '{0}{1:g}_{2}'.format(prefix, tot, '-'.join('{0}{1:g}'.format(kind_of(n)[1], t) for n, t in layers))


# ------------------------------------------------------------------ step 1: read the picture (+ preview)
def detect(path, max_px=1600):
    path = str(path).strip().strip('"')
    if not os.path.isfile(path):
        raise Exception('Image not found: ' + path)
    grows, gcols, size0, f = load_gray(path, max_px)
    res = detect_layers(grows, gcols)
    res['path'], res['size0'], res['factor'] = path, size0, f
    try:
        res['preview'] = preview(path, res)
    except Exception as ex:
        res['preview'] = ''
        log('preview failed: {0}'.format(ex))
    return res


def preview(path, res):
    """the picture, bigger, with each layer tinted and numbered."""
    src = SD.Bitmap(path)
    try:
        W0, H0 = src.Width, src.Height
        z = max(1.0, min(4.0, 600.0 / max(W0, H0)))
        f = res['factor']
        W, H = int(W0 * z), int(H0 * z)
        bmp = SD.Bitmap(W, H, SDI.PixelFormat.Format24bppRgb)
        g = SD.Graphics.FromImage(bmp)
        try:
            g.Clear(SD.Color.White)
            g.InterpolationMode = SD2.InterpolationMode.NearestNeighbor
            g.DrawImage(src, 0, 0, W, H)
            y0, y1 = res['body'][0] / f * z, res['body'][1] / f * z
            font = SD.Font('Arial', float(max(9, min(16, int(H / 40.0)))), SD.FontStyle.Bold)
            for i, L in enumerate(res['layers']):
                c = kind_of(L['name'])[4]
                br = SD.SolidBrush(SD.Color.FromArgb(90, c[0], c[1], c[2]))
                x0, x1 = (L['x0'] + 0.5) / f * z, (L['x1'] + 0.5) / f * z
                g.FillRectangle(br, float(x0), float(y0), float(max(1.0, x1 - x0)), float(y1 - y0))
                br.Dispose()
                g.DrawString(str(i + 1), font, SD.Brushes.Red, float(x0 + 1), float(y0 + 2 + (i % 2) * font.Height))
            pen = SD.Pen(SD.Color.Red, 1.0)
            for L in res['layers']:
                for x in (L['x0'], L['x1']):
                    xx = (x + 0.5) / f * z
                    g.DrawLine(pen, float(xx), float(y0), float(xx), float(y1))
            pen.Dispose()
            font.Dispose()
        finally:
            g.Dispose()
    finally:
        src.Dispose()
    tmp = os.environ.get('TEMP') or os.environ.get('TMP') or os.path.dirname(path)
    out = os.path.join(tmp, 'DETAIL2BIM_preview_{0}.png'.format(
        re.sub(r'[^\w\-]+', '_', os.path.splitext(os.path.basename(path))[0])[:40]))
    bmp.Save(out, SDI.ImageFormat.Png)
    bmp.Dispose()
    return out


# ------------------------------------------------------------------ Revit helpers
def ename(e):
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p is not None and p.AsString():
                return p.AsString()
        except Exception:
            pass
    try:
        return Element.Name.GetValue(e)
    except Exception:
        return ''


def tname_of(o):
    try:
        return o.GetType().Name
    except Exception:
        return type(o).__name__


def pick_level(doc, view, name=''):
    levels = sorted(FilteredElementCollector(doc).OfClass(Level), key=lambda l: l.Elevation)
    if not levels:
        raise Exception('No levels in this project.')
    if name:
        for l in levels:
            if l.Name.strip().upper() == str(name).strip().upper():
                return l
    try:
        if view is not None and tname_of(view) == 'ViewPlan' and view.GenLevel is not None:
            return view.GenLevel
    except Exception:
        pass
    return levels[0]


def _pattern(doc, words):
    pats = [p for p in FilteredElementCollector(doc).OfClass(FillPatternElement)
            if p.GetFillPattern().Target == FillPatternTarget.Drafting]
    for w in words:
        for p in pats:
            if p.Name.lower() == w:
                return p.Id
        for p in pats:
            if w in p.Name.lower():
                return p.Id
    return None


def material(doc, name, made):
    """existing material with this name (left as it is) or a new one with a matching cut pattern + colour."""
    mats = list(FilteredElementCollector(doc).OfClass(Material))
    for m in mats:
        if m.Name.strip().upper() == name.strip().upper():
            return m.Id
    mid = Material.Create(doc, name)
    m = doc.GetElement(mid)
    k = kind_of(name)
    try:
        m.Color = Color(k[4][0], k[4][1], k[4][2])
    except Exception:
        pass
    pid = _pattern(doc, k[3]) if k[3] else None
    if pid is not None:
        for prop in ('CutForegroundPatternId', 'CutPatternId'):
            try:
                setattr(m, prop, pid)
                break
            except Exception:
                pass
        try:
            m.CutForegroundPatternColor = Color(0, 0, 0)
        except Exception:
            pass
    made.append(name)
    return mid


def make_wall_type(doc, name, layers, made_mats):
    """layers = [(material name, mm)] exterior -> interior.
       Core = first .. last structural layer (concrete, block ...; brick when there is none).
       Revit rule: going out from the core, functions only get weaker (Structure > Substrate > Thermal/Air >
       Finish 1 > Finish 2), so a shell layer that would break it takes its inner neighbour's function."""
    funcs = [kind_of(n)[2] for n, t in layers]
    struct = [i for i, f in enumerate(funcs) if f == 'Structure']
    if not struct:                                         # no concrete / block: the thickest real layer is the core
        pool = [i for i, (n, t) in enumerate(layers) if funcs[i] != 'Membrane' and 'PLASTER' not in n.upper()] \
            or [i for i in range(len(layers)) if funcs[i] != 'Membrane'] or [0]
        struct = [max(pool, key=lambda i: layers[i][1])]   # brick-only wall: brick; stud wall: the insulated stud zone
        if funcs[struct[0]] in ('Finish1', 'Finish2', 'Substrate'):
            funcs[struct[0]] = 'Structure'
    c0, c1 = min(struct), max(struct)
    core = max(struct, key=lambda i: layers[i][1])         # structural material of the type
    rank = {'Structure': 1, 'Substrate': 2, 'Insulation': 3, 'Finish1': 4, 'Finish2': 5}
    for side in (range(c0 - 1, -1, -1), range(c1 + 1, len(layers))):
        lo = 1
        for i in side:
            if funcs[i] == 'Membrane':
                continue
            r = max(rank.get(funcs[i], 2), lo, 2)          # nothing outside the core is 'Structure'
            funcs[i] = [k for k, v in rank.items() if v == r][0]
            lo = r
    lay = List[CompoundStructureLayer]()
    for i, (n, t) in enumerate(layers):
        f = funcs[i]
        fn = getattr(MaterialFunctionAssignment, f)
        lay.Add(CompoundStructureLayer(0.0 if f == 'Membrane' else t * MMF, fn, material(doc, n, made_mats)))
    wt = next((t for t in FilteredElementCollector(doc).OfClass(WallType) if ename(t) == name), None)
    existed = wt is not None
    if wt is None:
        base = [t for t in FilteredElementCollector(doc).OfClass(WallType)
                if t.Kind == WallKind.Basic and t.GetCompoundStructure() is not None]
        if not base:
            raise Exception('no basic wall type in this project to copy')
        wt = base[0].Duplicate(name)
    cs = wt.GetCompoundStructure()
    cs.SetLayers(lay)
    try:
        cs.SetNumberOfShellLayers(ShellLayerType.Exterior, c0)
        cs.SetNumberOfShellLayers(ShellLayerType.Interior, len(layers) - c1 - 1)
    except Exception:
        pass
    try:
        cs.StructuralMaterialIndex = core
    except Exception:
        pass
    wt.SetCompoundStructure(cs)
    try:
        wt.get_Parameter(BuiltInParameter.ALL_MODEL_DESCRIPTION).Set('From detail image: ' + layers_text(*zip(*layers)))
    except Exception:
        pass
    return wt, existed


def place_image_drafting(doc, path, title, width_mm=None):
    """the detail picture in its own drafting view (replaced on a re-run)."""
    vname = ('B13 ' + title)[:120]
    for v in FilteredElementCollector(doc).OfClass(ViewDrafting):
        if not v.IsTemplate and v.Name == vname:
            doc.Delete(v.Id)
            break
    vft = next(t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType) if t.ViewFamily == ViewFamily.Drafting)
    v = ViewDrafting.Create(doc, vft.Id)
    v.Name = vname
    try:
        v.Scale = 10
    except Exception:
        pass
    it = None
    for t in FilteredElementCollector(doc).OfClass(ImageType):
        try:
            if os.path.normcase(os.path.abspath(t.Path)) == os.path.normcase(os.path.abspath(path)):
                it = t
                break
        except Exception:
            pass
    if it is None:
        it = ImageType.Create(doc, ImageTypeOptions(path, False, ImageTypeSource.Import))
    inst = ImageInstance.Create(doc, v, it.Id, ImagePlacementOptions(XYZ(0, 0, 0), BoxPlacement.Center))
    if width_mm:
        try:
            inst.LockProportions = True
            inst.Width = width_mm * MMF
        except Exception:
            pass
    return v


try:
    class _Cap(IFailuresPreprocessor):
        __namespace__ = 'DETAIL2BIM_B13'

        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    if f.GetSeverity() == FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                except Exception:
                    pass
            return FailureProcessingResult.Continue
except Exception:
    _Cap = None


def in_tx(doc, name, fn):
    t = Transaction(doc, name)
    if _Cap is not None:
        try:
            o = t.GetFailureHandlingOptions()
            o.SetFailuresPreprocessor(_Cap())
            t.SetFailureHandlingOptions(o)
        except Exception:
            pass
    t.Start()
    try:
        r = fn()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    t.Commit()
    return r


# ------------------------------------------------------------------ step 2: wall type (+ picture), step 3: walls
def build_type(doc, layers, name='', image_path='', image_width_mm=None):
    """-> (wall type, report lines)"""
    name = name or type_name(layers)
    state = {}
    made = []

    def work():
        wt, existed = make_wall_type(doc, name, layers, made)
        state['wt'], state['existed'] = wt, existed
        if image_path:
            try:
                state['view'] = place_image_drafting(doc, image_path, name, image_width_mm).Name
            except Exception as ex:
                state['view_err'] = str(ex).splitlines()[0] if str(ex) else repr(ex)

    in_tx(doc, 'B13 Wall type from detail', work)
    wt = state['wt']
    width = wt.GetCompoundStructure().GetWidth() / MMF
    out = ['{0} wall type "{1}" - {2:.0f} mm: {3} (exterior first)'.format(
        'Updated' if state['existed'] else 'New', name, width, layers_text(*zip(*layers)))]
    if made:
        out.append('New materials (cut pattern set): ' + ', '.join(made))
    if state.get('view'):
        out.append('Detail picture placed in drafting view "{0}"'.format(state['view']))
    if state.get('view_err'):
        out.append('CHECK picture not imported: ' + state['view_err'])
    log('\n'.join(out))
    return wt, out


def build_walls(doc, wt, polylines, level, height_mm, flip=False):
    """polylines = chains of picked points [[XYZ, ...], ...] or Revit curves.  Walls sit on their centre line;
       Revit puts the exterior on the left of the drawing direction (draw clockwise = exterior outside)."""
    made, skip = [], []

    def work():
        z = level.Elevation
        for item in polylines:
            curves = []
            if hasattr(item, 'GetEndPoint'):
                curves = [item]
            else:
                pts = [XYZ(p.X, p.Y, z) for p in item]
                for a, b in zip(pts[:-1], pts[1:]):
                    if a.DistanceTo(b) > 50 * MMF:
                        curves.append(Line.CreateBound(a, b))
            for c in curves:
                try:
                    p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
                    if abs(p0.Z - z) > 1e-6 or abs(p1.Z - z) > 1e-6:
                        c = Line.CreateBound(XYZ(p0.X, p0.Y, z), XYZ(p1.X, p1.Y, z)) if tname_of(c) == 'Line' else c
                    w = Wall.Create(doc, c, wt.Id, level.Id, height_mm * MMF, 0.0, flip, False)
                    made.append(w.Id)
                except Exception as ex:
                    skip.append(str(ex).splitlines()[0][:80] if str(ex) else repr(ex))

    in_tx(doc, 'B13 Walls from detail', work)
    out = ['{0} wall(s) drawn with "{1}" on level "{2}", height {3:.0f} mm.'.format(len(made), ename(wt), level.Name, float(height_mm))]
    if skip:
        out.append('CHECK {0} wall(s) Revit refused: {1}'.format(len(skip), '; '.join(skip[:4])))
    log('\n'.join(out))
    return made, out


# ------------------------------------------------------------------ always a result
SAMPLE_TAG = 'B13 sample wall'


def idv(eid):
    try:
        return eid.Value
    except Exception:
        return eid.IntegerValue


def safe_layers(path, total_mm, exterior='AUTO'):
    """picture -> (layers [(name, mm)], report lines).  Never fails: a picture it cannot read
       gives one layer of the full thickness, so a wall is still made."""
    msgs = []
    try:
        res = detect(path)
        L = list(res['layers'])
        side = res['exterior'] if exterior[:1].upper() not in ('L', 'R') else ('RIGHT' if exterior[:1].upper() == 'R' else 'LEFT')
        if side == 'RIGHT':
            L.reverse()
        mm = scale_layers(L, total_mm)
        tot = sum(x['px'] for x in L) or 1.0
        msgs.append('Picture: {0} layer(s) found, {1} side = exterior: {2}'.format(
            len(L), side.lower(), ' | '.join('{0} {1:.0f}%'.format(x['name'], 100.0 * x['px'] / tot) for x in L)))
        if res.get('preview'):
            msgs.append('Layers marked on the picture: ' + res['preview'])
        return [(x['name'], t) for x, t in zip(L, mm)], msgs, res
    except Exception as ex:
        msgs.append('CHECK picture not read ({0}) - made a one-layer wall of {1:.0f} mm instead. '
                    'Type the layers to get them all.'.format(str(ex).splitlines()[0][:120] if str(ex) else repr(ex), float(total_mm)))
        log(msgs[-1])
        return [('Wall', float(total_mm))], msgs, None


def _centre(view):
    try:
        if view is not None and view.CropBoxActive:
            bb = view.CropBox
            return bb.Transform.OfPoint(bb.Min.Add(bb.Max).Multiply(0.5))
    except Exception:
        pass
    return XYZ(0, 0, 0)


def sample_wall(doc, wt, level, height_mm, view=None, length_mm=4000.0):
    """one wall in the middle of the plan so the result is always in the model.
       Run again = the same wall gets the new type + height (no pile of walls)."""
    old = []
    for w in FilteredElementCollector(doc).OfClass(Wall):
        try:
            c = w.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if c is not None and (c.AsString() or '') == SAMPLE_TAG and idv(w.LevelId) == idv(level.Id):
                old.append(w)
        except Exception:
            pass
    state = {}

    def work():
        if old:
            w = old[0]
            w.get_Parameter(BuiltInParameter.ELEM_TYPE_PARAM).Set(wt.Id)     # ChangeTypeId fails in Dynamo CPython3
            w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(height_mm * MMF)
            state['how'] = 'updated'
        else:
            c = _centre(view)
            z = level.Elevation
            half = length_mm * MMF / 2.0
            ln = Line.CreateBound(XYZ(c.X - half, c.Y, z), XYZ(c.X + half, c.Y, z))
            w = Wall.Create(doc, ln, wt.Id, level.Id, height_mm * MMF, 0.0, False, False)
            w.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(SAMPLE_TAG)
            state['how'] = 'placed'
        state['id'] = w.Id

    in_tx(doc, 'B13 Sample wall', work)
    out = ['One wall {0} with "{1}" on level "{2}", height {3:.0f} mm{4} (Comments = "{5}").'.format(
        state['how'], ename(wt), level.Name, float(height_mm),
        ', {0:.0f} mm long in the middle of the plan'.format(float(length_mm)) if state['how'] == 'placed' else '', SAMPLE_TAG)]
    log('\n'.join(out))
    return state['id'], out
