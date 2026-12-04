import ast, hashlib, sys, zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=root/'tegnexo_xxmi'
meta=next(ast.literal_eval(n.value) for n in ast.parse((src/'__init__.py').read_text(encoding='utf-8')).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bl_info' for t in n.targets))
tag='v'+'.'.join(map(str,meta['version']))
if len(sys.argv)!=2 or sys.argv[1]!=tag: raise SystemExit('Tag/version mismatch: '+tag)
files=sorted(src.rglob('*.py'))
for p in files: compile(p.read_bytes(),str(p),'exec')
assert (src/'updater.py').exists()
dist=root/'dist'; dist.mkdir(exist_ok=True)
name='TEGNEXO_XXMI_Importer_'+tag+'.zip'
with zipfile.ZipFile(dist/name,'w',zipfile.ZIP_DEFLATED) as z:
    for p in files: z.write(p,p.relative_to(root).as_posix())
with zipfile.ZipFile(dist/name) as z: assert z.testzip() is None
(dist/(name+'.sha256')).write_text(hashlib.sha256((dist/name).read_bytes()).hexdigest()+'  '+name+'\n',encoding='ascii')
