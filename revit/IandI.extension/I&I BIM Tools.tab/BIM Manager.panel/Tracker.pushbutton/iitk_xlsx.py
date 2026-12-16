# -*- coding: utf-8 -*-
"""I&I BIM Tools - tiny .xlsx writer (taken from the A04 graph; no Excel needed)."""
import os
import re
import datetime
import zipfile
import xml.etree.ElementTree as ET
try:
    from StringIO import StringIO as _Buffer      # IronPython 2.7: its zipfile cannot read from io.BytesIO
except ImportError:
    from io import BytesIO as _Buffer

NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'


def _esc(s):
    s = re.sub(u'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', u'%s' % s)
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def _ref(ci, ri):
    s, ci = '', ci + 1
    while ci:
        ci, rem = divmod(ci - 1, 26)
        s = chr(65 + rem) + s
    return '%s%d' % (s, ri + 1)


def _colidx(ref):
    n = 0
    for ch in ''.join(c for c in ref if c.isalpha()):
        n = n * 26 + (ord(ch.upper()) - 64)
    return n - 1


_DATE_IDS = (14, 15, 16, 17, 22, 27, 28, 29, 30, 31, 34, 35, 36, 50, 51, 52, 53, 54, 57, 58)


def _is_date_format(code):
    s = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', '', code or '').lower()
    return s != 'general' and ('y' in s or 'd' in s)


def _date_styles(z):
    """the cell style numbers that show a date"""
    if 'xl/styles.xml' not in z.namelist():
        return set()
    root = ET.fromstring(z.read('xl/styles.xml'))
    custom = dict((int(f.get('numFmtId')), f.get('formatCode')) for f in root.iter(NS + 'numFmt'))
    out, xfs = set(), root.find(NS + 'cellXfs')
    for i, xf in enumerate(xfs.findall(NS + 'xf') if xfs is not None else []):
        n = int(xf.get('numFmtId') or 0)
        if (_is_date_format(custom[n]) if n in custom else n in _DATE_IDS):
            out.add(i)
    return out


def _iso(serial, base1904):
    """Excel day number -> '2026-12-03' (with ' HH:MM' if there is a time of day)"""
    base = datetime.datetime(1904, 1, 1) if base1904 else datetime.datetime(1899, 12, 30)
    minutes = int(round(serial * 1440))
    if not base1904 and serial < 61:          # Excel counts a 29 February 1900 that never was
        minutes += 1440
    d = base + datetime.timedelta(minutes=minutes)
    text = '%04d-%02d-%02d' % (d.year, d.month, d.day)
    if d.hour or d.minute:
        text += ' %02d:%02d' % (d.hour, d.minute)
    return text


def open_zip(path):
    """the workbook read into memory, so the file on disk is never left open (IronPython's zipfile
    keeps it locked until Python tidies up, and Excel then cannot save over it)"""
    with open(path, 'rb') as f:
        data = f.read()
    return zipfile.ZipFile(_Buffer(data))


def xlsx_read(path, sheet_name, dates=False):
    """rows of text. dates: date-formatted cells come back as ISO dates, not day numbers."""
    z = open_zip(path)
    try:
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            for si in ET.fromstring(z.read('xl/sharedStrings.xml')).iter(NS + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(NS + 't')))
        wb = ET.fromstring(z.read('xl/workbook.xml'))
        rmap = dict((r.get('Id'), r.get('Target')) for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')))
        target = None
        for sh in wb.iter(NS + 'sheet'):
            if sh.get('name', '').strip().upper() == sheet_name.upper():
                target = rmap.get(sh.get(RNS + 'id'))
        if target is None:
            return None
        target = target.lstrip('/')
        if not target.startswith('xl/'):
            target = 'xl/' + target
        root = ET.fromstring(z.read(target))
        date_styles, base1904 = set(), False
        if dates:
            date_styles = _date_styles(z)
            for pr in wb.iter(NS + 'workbookPr'):
                base1904 = (pr.get('date1904') or '').lower() in ('1', 'true')
    finally:
        z.close()
    rows = []
    for r in root.iter(NS + 'row'):
        vals = {}
        for c in r.iter(NS + 'c'):
            t, v = c.get('t'), c.find(NS + 'v')
            if t == 's' and v is not None:
                val = shared[int(v.text)]
            elif t == 'inlineStr':
                val = ''.join(x.text or '' for x in c.iter(NS + 't'))
            elif v is not None and v.text not in (None, ''):
                val = v.text
                if dates and t == 'd':
                    val = val.replace('T00:00:00', '').replace('T', ' ')
                elif t not in ('str', 'e', 'b', 'd'):
                    try:
                        fl = float(val)
                        if fl >= 1 and int(c.get('s') or 0) in date_styles:
                            val = _iso(fl, base1904)
                        else:
                            val = str(int(fl)) if fl == int(fl) else str(fl)
                    except (ValueError, OverflowError):
                        pass
            else:
                val = ''
            vals[_colidx(c.get('r'))] = (val or '').strip()
        rno = int(r.get('r')) if r.get('r') else len(rows) + 1
        while len(rows) < rno - 1:
            rows.append([])
        rows.append([vals.get(i, '') for i in range(max(vals) + 1)] if vals else [])
    return rows


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="5"><font><sz val="11"/><name val="Arial"/></font>'
          '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Arial"/></font>'
          '<font><sz val="11"/><color rgb="FF0000FF"/><name val="Arial"/></font>'
          '<font><b/><sz val="14"/><name val="Arial"/></font>'
          '<font><i/><sz val="10"/><color rgb="FF595959"/><name val="Arial"/></font></fonts>'
          '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FF1F3864"/><bgColor indexed="64"/></patternFill></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFF2F2F2"/><bgColor indexed="64"/></patternFill></fill></fills>'
          '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
          '<border><left style="thin"><color rgb="FFBFBFBF"/></left><right style="thin"><color rgb="FFBFBFBF"/></right>'
          '<top style="thin"><color rgb="FFBFBFBF"/></top><bottom style="thin"><color rgb="FFBFBFBF"/></bottom><diagonal/></border></borders>'
          '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
          '<cellXfs count="7">'
          '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'                                         # 0 normal
          '<xf numFmtId="49" fontId="1" fillId="2" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
          '<alignment wrapText="1" vertical="center" horizontal="center"/></xf>'                                  # 1 header
          '<xf numFmtId="49" fontId="2" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1"/>'  # 2 blue input (text)
          '<xf numFmtId="49" fontId="0" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFill="1" applyBorder="1"/>'  # 3 grey calculated
          '<xf numFmtId="0" fontId="3" fillId="0" borderId="0" xfId="0" applyFont="1"/>'                           # 4 title
          '<xf numFmtId="49" fontId="4" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>'     # 5 note
          '<xf numFmtId="49" fontId="0" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>'  # 6 grey key
          '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def _sheet_xml(rows, widths, freeze=None, validations=None, col_styles=None, heights=None):
    """rows: list of lists; a cell = value, or (value, style), or ('=formula', cached, style)"""
    cs = col_styles or {}
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if freeze:
        out.append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="%d" topLeftCell="A%d" activePane="bottomLeft" '
                   'state="frozen"/></sheetView></sheetViews>' % (freeze, freeze + 1))
    out.append('<cols>' + ''.join('<col min="%d" max="%d" width="%s" customWidth="1"%s/>'
                                  % (i + 1, i + 1, w, (' style="%d"' % cs[i]) if i in cs else '')
                                  for i, w in enumerate(widths)) + '</cols><sheetData>')
    for ri, row in enumerate(rows):
        cells = []
        for ci, cell in enumerate(row):
            ref, style, f = _ref(ci, ri), cs.get(ci, 0), None
            if isinstance(cell, tuple):
                if len(cell) == 3:
                    f, val, style = cell
                else:
                    val, style = cell
            else:
                val = cell
            sa = ' s="%d"' % style if style else ''
            if f:
                cells.append('<c r="%s"%s t="str"><f>%s</f><v>%s</v></c>' % (ref, sa, _esc(f.lstrip('=')), _esc(val)))
            elif val is None or val == '':
                if style:
                    cells.append('<c r="%s"%s/>' % (ref, sa))
            else:
                cells.append('<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, sa, _esc(val)))
        ht = (' ht="%s" customHeight="1"' % heights[ri]) if heights and ri in heights else ''
        out.append('<row r="%d"%s>%s</row>' % (ri + 1, ht, ''.join(cells)))
    out.append('</sheetData>')
    if validations:
        out.append('<dataValidations count="%d">' % len(validations))
        for sqref, formula in validations:
            out.append('<dataValidation type="list" allowBlank="1" showErrorMessage="0" sqref="%s"><formula1>%s</formula1>'
                       '</dataValidation>' % (sqref, _esc(formula)))
        out.append('</dataValidations>')
    out.append('</worksheet>')
    return ''.join(out)


def xlsx_write(path, sheets):
    """sheets: list of (name, sheet_xml)"""
    n = len(sheets)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          + ''.join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1)
                    for i in range(n)) + '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
          '<bookViews><workbookView activeTab="0"/></bookViews><sheets>'
          + ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_esc(s[0]), i + 1, i + 1) for i, s in enumerate(sheets))
          + '</sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
    wrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             + ''.join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                       'Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1) for i in range(n))
             + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
               'Target="styles.xml"/></Relationships>' % (n + 1))
    tmp = path + '.tmp'
    z = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('[Content_Types].xml', ct)
        z.writestr('_rels/.rels', rels)
        z.writestr('xl/workbook.xml', wb)
        z.writestr('xl/_rels/workbook.xml.rels', wrels)
        z.writestr('xl/styles.xml', STYLES)
        for i, (name, xml) in enumerate(sheets):
            z.writestr('xl/worksheets/sheet%d.xml' % (i + 1), xml.encode('utf-8'))
    finally:
        z.close()
    try:
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)
    except Exception:
        os.remove(tmp)
        raise


def write_tables(path, tables):
    """tables: [(tab name, title, header list, rows)] -> one workbook; numbers are written as text-safe cells"""
    sheets = []
    used = []
    for name, title, header, rows in tables:
        name = ''.join(' ' if ch in '[]:*?/\\' else ch for ch in name)[:31]
        while name in used:
            name = name[:28] + ' %d' % len(used)
        used.append(name)
        data = [[(title, 4)], [(h, 1) for h in header]]
        for r in rows:
            data.append([u'' if c is None else u'%s' % c for c in r])
        widths = []
        for i, h in enumerate(header):
            longest = max([len(u'%s' % h)] + [len(u'%s' % r[i]) for r in rows if i < len(r)])
            widths.append(max(10, min(48, longest + 3)))
        sheets.append((name, _sheet_xml(data, widths, freeze=2)))
    xlsx_write(path, sheets)
