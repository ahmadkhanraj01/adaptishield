import re, sys, os
from docx import Document
from docx.shared import Pt, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
src, out = sys.argv[1], sys.argv[2]
base = os.path.dirname(src)
doc = Document()
sec = doc.sections[0]; sec.page_width, sec.page_height = Cm(21), Cm(29.7)
for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"): setattr(sec, m, Cm(2.2))
st = doc.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(11)
for h in ("Heading 1", "Heading 2", "Heading 3", "Title"):
    doc.styles[h].font.name = "Times New Roman"
def runs(p, text):
    for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", text):
        if not part: continue
        if part.startswith("**"): p.add_run(part[2:-2]).bold = True
        elif part.startswith("*"): p.add_run(part[1:-1]).italic = True
        elif part.startswith("`"): r = p.add_run(part[1:-1]); r.font.name = "Courier New"; r.font.size = Pt(9.5)
        else: p.add_run(part)
lines = open(src).read().split("\n"); i = 0
while i < len(lines):
    l = lines[i]
    if l.startswith("# "): doc.add_heading(l[2:], 0)
    elif l.startswith("## "): doc.add_heading(l[3:], 1)
    elif l.startswith("### "): doc.add_heading(l[4:], 2)
    elif l.strip() == "---": pass
    elif l.startswith("!["):
        path = re.search(r"\((.*?)\)", l).group(1)
        doc.add_picture(os.path.join(base, path), width=Inches(3.6 if "fig6" in path else 6.0))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif l.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            cells = [c.strip() for c in lines[i].strip("|").split("|")]
            if not all(re.fullmatch(r"-+", c) for c in cells): rows.append(cells)
            i += 1
        t = doc.add_table(rows=len(rows), cols=len(rows[0])); t.style = "Table Grid"
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                p = t.cell(r, c).paragraphs[0]; runs(p, cell)
                for rn in p.runs: rn.font.size = Pt(9); rn.bold = rn.bold or r == 0
        continue
    elif l.startswith(">"):
        text = []
        while i < len(lines) and lines[i].startswith(">"):
            text.append(lines[i].lstrip("> ").rstrip()); i += 1
        p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(0.8); runs(p, " ".join(text))
        for rn in p.runs: rn.font.size = Pt(9.5)
        continue
    elif re.match(r"^(\d+\.|-) ", l):
        num = re.match(r"^(\d+\.|-) ", l).group(1)
        text = re.sub(r"^(\d+\.|-) ", "", l); i += 1
        while i < len(lines) and lines[i].startswith("  ") and lines[i].strip():
            text += " " + lines[i].strip(); i += 1
        p = doc.add_paragraph(); p.paragraph_format.left_indent = Cm(0.9)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.add_run(("\u2022" if num == "-" else num) + "  "); runs(p, text); continue
    elif l.strip():
        text = l.strip(); i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#|\||!\[|>|- |\d+\. |---)", lines[i]):
            text += " " + lines[i].strip(); i += 1
        p = doc.add_paragraph(); runs(p, text)
        if text.startswith("*Fig."): p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        continue
    i += 1
doc.save(out); print("wrote", out)
