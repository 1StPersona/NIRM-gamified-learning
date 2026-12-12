import copy, re, sys, zipfile, shutil
from docx import Document
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
sys.path.insert(0, '/home/claude/build')
from content import *

AUTHORS = [  # (first, last, affil_no, email, orcid, corresponding)
    ('Danila', 'Zakharov', 1, 'zdanila027@gmail.com', '0009-0002-4218-8403', True),
]
AFFILS = ['Satbayev University, 22 Satbayev str., 050013 Almaty, Kazakhstan']
import json, os
if os.path.exists('/home/claude/build/authors.json'):
    j = json.load(open('/home/claude/build/authors.json'))
    AUTHORS = [tuple(a) for a in j['authors']]; AFFILS = j['affils']

SRC = '/home/claude/tpl/full.docx'
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/build/paper.docx'
doc = Document(SRC)
P = doc.paragraphs

def set_runs(p, texts):
    """texts: list of (text, superscript)"""
    runs = p.runs
    proto = copy.deepcopy(runs[0]._r)
    for r in runs:
        if 'footnoteReference' in r._r.xml:
            continue
        r._r.getparent().remove(r._r)
    first_fn = None
    for r in p.runs:
        if 'footnoteReference' in r._r.xml: first_fn = r._r
    for t, sup in texts:
        nr = copy.deepcopy(proto)
        for c in list(nr):
            if c.tag != qn('w:rPr'): nr.remove(c)
        rpr = nr.find(qn('w:rPr'))
        if rpr is not None:
            for va in rpr.findall(qn('w:vertAlign')): rpr.remove(va)
        if sup:
            if rpr is None:
                rpr = OxmlElement('w:rPr'); nr.insert(0, rpr)
            va = OxmlElement('w:vertAlign'); va.set(qn('w:val'), 'superscript'); rpr.append(va)
        te = OxmlElement('w:t'); te.text = t; te.set(qn('xml:space'), 'preserve'); nr.append(te)
        if first_fn is not None: first_fn.addprevious(nr)
        else: p._p.append(nr)

# --- front matter
set_runs(P[0], [(TITLE, False)])
names = []
for i, (f, l, a, e, o, c) in enumerate(AUTHORS):
    sep = '' if i == 0 else (' and ' if i == len(AUTHORS) - 1 else ', ')
    if sep: names.append((sep, False))
    names.append((f + ' ' + l, False))
    names.append((str(a) + (',∗' if c else ''), True))
set_runs(P[1], names)
univ = [p for p in P[2:6]]
for i, p in enumerate(univ):
    if i < len(AFFILS): set_runs(p, [(str(i + 1), True), (' ' + AFFILS[i], False)])
    else: p._p.getparent().remove(p._p)
set_runs(P[7], [(ABSTRACT, False)])
set_runs(P[9], [(KEYWORDS, False)])

# --- remove body after keywords up to sectPr
body = doc.element.body
kw = P[9]._p
el = kw.getnext()
while el is not None and el.tag != qn('w:sectPr'):
    nxt = el.getnext(); body.remove(el); el = nxt
sect = body.find(qn('w:sectPr'))

def add_par(style, text='', first=False):
    p = doc.add_paragraph(style=style)
    if text: add_text_with_italic(p, text)
    if first: p.paragraph_format.first_line_indent = Cm(0)
    body.remove(p._p); sect.addprevious(p._p)
    return p

def add_text_with_italic(p, text):
    p.add_run(text)

prev = None
for kind, val in BODY:
    if kind == 'h1':
        add_par('Heading 1', val); prev = 'h'
    elif kind == 'h2':
        add_par('Heading 2', val); prev = 'h'
    elif kind == 'p':
        if val.startswith('Regularity '):
            k = val.index('. ', 0) + 1
            p = add_par('Normal', first=(prev == 'h'))
            r = p.add_run(val[:k]); r.italic = True
            p.add_run(val[k:])
        elif re.match(r'^Steps? \d', val):
            k = val.index('. ') + 1
            p = add_par('Normal', first=(prev == 'h'))
            r = p.add_run(val[:k]); r.italic = True
            p.add_run(val[k:])
        else:
            add_par('Normal', val, first=(prev == 'h'))
        prev = 'p'
    elif kind == 'bullets':
        for b in val:
            p = add_par('Bulleted List')
            k = b.index('. ') + 1
            r = p.add_run(b[:k]); r.italic = True
            p.add_run(b[k:])
        prev = 'l'
    elif kind == 'figure':
        F = FIGURES[val]
        p = add_par('Figure'); p.paragraph_format.keep_with_next = True; p.add_run().add_picture('/home/claude/build/' + F['file'], width=Cm(F['width_cm']))
        add_par('Figure caption', F['caption'])
        prev = 'f'
    elif kind == 'table':
        T = TABLES[val]
        a1 = add_par('Table number', T['num']); a1.paragraph_format.keep_with_next = True
        a2 = add_par('Table caption', T['caption']); a2.paragraph_format.keep_with_next = True
        rows = T['rows']
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = doc.styles['Table Grid']
        t.alignment = 1
        t.autofit = False
        tot = sum(T['widths']); W = [w * 14.9 / tot for w in T['widths']]
        grid = t._tbl.tblGrid
        for gc, w in zip(grid.findall(qn('w:gridCol')), W): gc.set(qn('w:w'), str(int(w * 567)))
        tblPr = t._tbl.tblPr
        lay = OxmlElement('w:tblLayout'); lay.set(qn('w:type'), 'fixed'); tblPr.append(lay)
        for i, row in enumerate(rows):
            for jx, txt in enumerate(row):
                cell = t.cell(i, jx)
                cell.width = Cm(W[jx])
                cp = cell.paragraphs[0]
                cp.style = doc.styles['Normal']
                cp.paragraph_format.first_line_indent = Cm(0)
                cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                cp.paragraph_format.space_before = Pt(1); cp.paragraph_format.space_after = Pt(1)
                r = cp.add_run(txt); r.font.size = Pt(9)
                if i == 0: r.bold = True
                if T.get('center_from') is not None and jx >= T['center_from']:
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if i == 0: cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for row in t.rows:
            tp = row._tr.get_or_add_trPr(); cs = OxmlElement('w:cantSplit'); tp.append(cs)
        # repeat header row
        trPr = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement('w:tblHeader'); h.set(qn('w:val'), 'true'); trPr.append(h)
        body.remove(t._tbl); sect.addprevious(t._tbl)
        if T.get('note'):
            p = add_par('Normal', first=True); r = p.add_run(T['note']); r.font.size = Pt(9)
        else:
            sp = add_par('Normal', first=True); sp.paragraph_format.space_after = Pt(2)
        prev = 'h'

add_par('Acknowledgements (Heading)', 'Data availability')
add_par('Normal', DATA.replace('{COMMIT}', os.environ.get('COMMIT', 'XXXXXXX')), first=True)
add_par('Acknowledgements (Heading)', 'Declaration on Generative AI')
add_par('Normal', GENAI, first=True)
add_par('Acknowledgements (Heading)', 'References')
for ref in REFERENCES:
    rp = add_par('reference', ref)
    if 'URL:' in ref: rp.alignment = WD_ALIGN_PARAGRAPH.LEFT

doc.save(OUT)

# --- footnotes: proceedings title + emails/orcid + copyright year
tmp = OUT + '.tmp'
zin = zipfile.ZipFile(OUT); zout = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == 'word/footnotes.xml':
        x = data.decode('utf8')
        i2 = x.find('<w:footnote w:id="2">'); e2 = x.find('</w:footnote>', i2)
        fn2 = x[i2:e2]
        pstart = fn2.find('<w:pPr>'); pend = fn2.find('</w:pPr>') + len('</w:pPr>')
        newfn2 = fn2[:pend] + ('<w:r><w:t xml:space="preserve">IHCAIS 2026: International Workshop on Intelligent '
                               'Human-Centered AI Systems, December 24–25, 2026, Almaty, Kazakhstan</w:t></w:r></w:p>')
        x = x[:i2] + newfn2 + x[e2:]
        # footnote 3 paragraphs
        i3 = x.find('<w:footnote w:id="3">'); e3 = x.find('</w:footnote>', i3)
        fn3 = x[i3:e3]
        paras = re.findall(r'<w:p [^>]*>.*?</w:p>', fn3, flags=re.S)
        tbl = re.search(r'<w:tbl>.*</w:tbl>', fn3, flags=re.S).group()
        tail = fn3[fn3.rfind('</w:tbl>') + len('</w:tbl>'):]
        corr = paras[0]
        def keep_icon(p, start_marker):
            k = p.find(start_marker)
            return p[:k]
        email_p = paras[2]; orcid_p = paras[3]
        ek = email_p.find('</w:pict></w:r>') + len('</w:pict></w:r>')
        ok = orcid_p.find('<w:fldChar w:fldCharType="end"/></w:r>') + len('<w:fldChar w:fldCharType="end"/></w:r>')
        def initials(f, l): return ' '.join(n[0] + '.' for n in f.split()) + ' ' + l
        etxt = '; '.join(f'{a[3]} ({initials(a[0], a[1])})' for a in AUTHORS if a[3])
        otxt = '; '.join(f'{a[4]} ({initials(a[0], a[1])})' for a in AUTHORS if a[4])
        run = lambda s: f'<w:r><w:t xml:space="preserve"> {s}</w:t></w:r>'
        new_email = email_p[:ek] + run(etxt) + '</w:p>'
        new_orcid = orcid_p[:ok] + run(otxt) + '</w:p>'
        tbl = tbl.replace('© 2023 Copyright', '© 2026 Copyright')
        newfn3 = fn3[:fn3.find(paras[0])] + corr + new_email + new_orcid + tbl + tail
        x = x[:i3] + newfn3 + x[e3:]
        data = x.encode('utf8')
    zout.writestr(item, data)
zout.close(); zin.close(); shutil.move(tmp, OUT)
print('saved', OUT)
