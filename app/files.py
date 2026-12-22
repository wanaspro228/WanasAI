from pathlib import Path
from zipfile import ZipFile,BadZipFile
from pypdf import PdfReader
from docx import Document
ROOT=Path("data/uploads"); ROOT.mkdir(parents=True,exist_ok=True)
def extract_text(path):
    s=path.suffix.lower()
    if s==".pdf": return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)[:60000]
    if s==".docx": return "\n".join(p.text for p in Document(path).paragraphs)[:60000]
    if s in {".txt",".md",".csv",".json",".py",".js",".html",".css",".yaml",".yml"}: return path.read_text("utf-8",errors="replace")[:60000]
    if s==".zip":
        try:
            with ZipFile(path) as z:
                entries=[x for x in z.infolist() if not x.is_dir()]
                if len(entries)>100 or sum(x.file_size for x in entries)>50*1024*1024: raise ValueError("Archive extraction limit exceeded")
                parts=[]
                for x in entries:
                    p=Path(x.filename)
                    if p.is_absolute() or ".." in p.parts: continue
                    if p.suffix.lower() in {".py",".md",".txt",".json",".yaml",".yml"}: parts.append("\n--- "+x.filename+" ---\n"+z.read(x).decode("utf-8","replace")[:12000])
                return "\n".join(parts)[:60000]
        except BadZipFile: raise ValueError("Invalid ZIP archive")
    raise ValueError("Supported: PDF, DOCX, TXT, MD, CSV, JSON, source code, ZIP")
