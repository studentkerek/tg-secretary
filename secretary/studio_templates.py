"""Owner-only, immutable, macro-free Office template storage and selection."""
import io, hashlib, os, re, time, uuid, zipfile
from pathlib import Path

MAX_BYTES=10*1024*1024
FORMATS={'docx':'word/document.xml','pptx':'ppt/presentation.xml','xlsx':'xl/workbook.xml'}

def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS studio_templates(id TEXT PRIMARY KEY,rate_code TEXT NOT NULL,format TEXT NOT NULL,name TEXT NOT NULL,filename TEXT NOT NULL,digest TEXT NOT NULL,notes TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,created INTEGER NOT NULL)''')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS studio_template_active ON studio_templates(rate_code,format) WHERE active=1')

def validate(data,fmt):
    if fmt not in FORMATS or not 0<len(data)<=MAX_BYTES: raise ValueError('DOCX, PPTX yoki XLSX, 10 MB gacha')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries=z.infolist(); names=set(z.namelist())
            if len(entries)>3000 or sum(i.file_size for i in entries)>80*1024*1024: raise ValueError('Shablon juda katta')
            if FORMATS[fmt] not in names or '[Content_Types].xml' not in names: raise ValueError('Fayl formati mos emas')
            for i in entries:
                name=i.filename.lower()
                if name.startswith('/') or '..' in Path(name).parts or i.flag_bits&1 or 'vbaproject' in name or '/embeddings/' in name or '/activex/' in name: raise ValueError('Makros, OLE yoki xavfli fayl tarkibi mavjud')
            if any(b'TargetMode="External"' in z.read(i) or b"TargetMode='External'" in z.read(i) for i in entries if i.filename.endswith('.rels')): raise ValueError('Tashqi havolalarsiz shablon yuklang')
            if any(b'<!DOCTYPE' in z.read(i).upper() or b'<!ENTITY' in z.read(i).upper() for i in entries if i.filename.endswith(('.xml','.rels'))): raise ValueError('Xavfli XML')
        # Verify actual parser before marking active.
        if fmt=='docx':
            from docx import Document
            Document(io.BytesIO(data))
        elif fmt=='pptx':
            from pptx import Presentation
            Presentation(io.BytesIO(data))
        else:
            from openpyxl import load_workbook
            w=load_workbook(io.BytesIO(data)); w.close()
    except ValueError: raise
    except Exception as e: raise ValueError('Shablonni ochib bo‘lmadi') from e

def save(c,root,data,fmt,rate_code,name,notes=''):
    validate(data,fmt)
    if rate_code!='*' and not c.execute('SELECT 1 FROM rates WHERE code=?',(rate_code,)).fetchone(): raise ValueError('Xizmat topilmadi')
    root.mkdir(parents=True,exist_ok=True); tid=uuid.uuid4().hex; filename=f'{tid}.{fmt}'; digest=hashlib.sha256(data).hexdigest()
    path=root/filename; path.write_bytes(data)
    try:
        c.execute('UPDATE studio_templates SET active=0 WHERE rate_code=? AND format=?',(rate_code,fmt))
        c.execute('INSERT INTO studio_templates VALUES(?,?,?,?,?,?,?,?,?)',(tid,rate_code,fmt,Path(name).name[:160],filename,digest,notes[:1500],1,int(time.time())))
    except Exception:
        path.unlink(missing_ok=True); raise
    return tid

def select(c,order,fmt):
    row=c.execute("SELECT * FROM studio_templates WHERE active=1 AND format=? AND rate_code IN (?, '*') ORDER BY CASE WHEN rate_code='*' THEN 1 ELSE 0 END LIMIT 1",(fmt,order.get('rate_code') or '')).fetchone()
    return dict(row) if row else None

def verified_path(root,template):
    if not template: return None
    filename=template.get('filename','')
    if not re.fullmatch(r'[a-f0-9]{32}\.(docx|pptx|xlsx)',filename): raise ValueError('Shablon nomi noto‘g‘ri')
    p=root/filename
    if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=template['digest']: raise ValueError('Saqlangan shablon topilmadi yoki o‘zgargan')
    return p
