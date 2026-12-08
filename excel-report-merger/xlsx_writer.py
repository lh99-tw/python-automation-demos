"""Minimal .xlsx writer using only the Python standard library.

Supports what a business report needs: several sheets, text / numbers /
dates / formulas (with cached values), a header style, number and date
formats, column widths, frozen header row and auto-filter.
"""
import datetime as dt
import zipfile
from xml.sax.saxutils import escape

# style ids (index into cellXfs below)
DEFAULT, HEADER, INT, MONEY, DATE, TITLE, PCT, TOTAL_LABEL, TOTAL_INT, NOTE = range(10)

STYLES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<numFmts count="2"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/><numFmt numFmtId="165" formatCode="&quot;$&quot;#,##0"/></numFmts>
<fonts count="5">
<font><sz val="11"/><name val="Microsoft JhengHei"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Microsoft JhengHei"/></font>
<font><b/><sz val="16"/><color rgb="FF0F172A"/><name val="Microsoft JhengHei"/></font>
<font><b/><sz val="11"/><name val="Microsoft JhengHei"/></font>
<font><i/><sz val="10"/><color rgb="FF64748B"/><name val="Microsoft JhengHei"/></font>
</fonts>
<fills count="4">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF0F172A"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFEDD5"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left/><right/><top style="thin"><color rgb="FFF97316"/></top><bottom style="thin"><color rgb="FFF97316"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="10">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>
<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="10" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="165" fontId="3" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"/>
<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""


def col_letter(n):  # 0 -> A
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


class Cell:
    """A value with an explicit style, or a formula with its cached value."""

    def __init__(self, value, style=DEFAULT, formula=None):
        self.value, self.style, self.formula = value, style, formula


class Sheet:
    def __init__(self, name, widths=None, freeze_header_row=None, autofilter=None):
        self.name = name
        self.rows = []
        self.widths = widths or []
        self.freeze_header_row = freeze_header_row  # 1-based row to freeze below
        self.autofilter = autofilter  # e.g. "A1:H500"

    def add(self, *values):
        self.rows.append(list(values))
        return len(self.rows)  # 1-based row number

    def _cell_xml(self, ref, v):
        style, formula = DEFAULT, None
        if isinstance(v, Cell):
            style, formula, v = v.style, v.formula, v.value
        if v is None and formula is None:
            return f'<c r="{ref}" s="{style}"/>' if style else ""
        f = f"<f>{escape(formula)}</f>" if formula else ""
        if isinstance(v, (dt.date, dt.datetime)):
            serial = (v - dt.date(1899, 12, 30)).days
            return f'<c r="{ref}" s="{style or DATE}">{f}<v>{serial}</v></c>'
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            text = escape("" if v is None else str(v))
            if formula:
                return f'<c r="{ref}" s="{style}" t="str">{f}<v>{text}</v></c>'
            return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'
        return f'<c r="{ref}" s="{style}">{f}<v>{v}</v></c>'

    def xml(self):
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
        if self.freeze_header_row:
            r = self.freeze_header_row
            out.append(f'<sheetViews><sheetView workbookViewId="0"><pane ySplit="{r}" topLeftCell="A{r + 1}" '
                       f'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
        if self.widths:
            out.append("<cols>" + "".join(
                f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(self.widths)
            ) + "</cols>")
        out.append("<sheetData>")
        for r, row in enumerate(self.rows, start=1):
            cells = "".join(self._cell_xml(f"{col_letter(c)}{r}", v) for c, v in enumerate(row))
            out.append(f'<row r="{r}">{cells}</row>')
        out.append("</sheetData>")
        if self.autofilter:
            out.append(f'<autoFilter ref="{self.autofilter}"/>')
        out.append("</worksheet>")
        return "".join(out)


def abs_ref(ref):  # "A1:H50" -> "$A$1:$H$50"
    out = []
    for part in ref.split(":"):
        letters = "".join(ch for ch in part if ch.isalpha())
        out.append(f"${letters}${part[len(letters):]}")
    return ":".join(out)


def save(path, sheets):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        defined = "".join(
            f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">'
            f"'{escape(s.name)}'!{abs_ref(s.autofilter)}</definedName>"
            for i, s in enumerate(sheets) if s.autofilter
        )
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(s.name)}" sheetId="{i}" r:id="rId{i}"/>'
                             for i, s in enumerate(sheets, start=1))
                   + "</sheets>"
                   + (f"<definedNames>{defined}</definedNames>" if defined else "")
                   + "</workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(sheets) + 1))
                   + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml", STYLES_XML)
        for i, s in enumerate(sheets, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", s.xml())
