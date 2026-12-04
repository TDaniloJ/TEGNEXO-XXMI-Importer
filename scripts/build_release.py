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
    z.write(root/"LICENSE",src.name+"/LICENSE")
with zipfile.ZipFile(dist/name) as z: assert z.testzip() is None
(dist/(name+'.sha256')).write_text(hashlib.sha256((dist/name).read_bytes()).hexdigest()+'  '+name+'\n',encoding='ascii')

# Extension package is separate from the legacy updater asset.
import tomllib, json
manifest_path=src/'blender_manifest.toml'
manifest=tomllib.loads(manifest_path.read_text(encoding='utf-8'))
assert manifest['version']==tag[1:] and manifest['id']=='tegnexo_xxmi'
ext_name='tegnexo_xxmi-'+tag[1:]+'-extension.zip'
ext=dist/ext_name
with zipfile.ZipFile(ext,'w',zipfile.ZIP_DEFLATED) as z:
    for p in files:
        if p.name=='__init__.py' and p.parent==src:
            z.writestr('__init__.py',p.read_text(encoding='utf-8').split('\n',1)[1])
        else: z.write(p,p.relative_to(src).as_posix())
    z.write(manifest_path,'blender_manifest.toml')
    z.write(root/'LICENSE','LICENSE')
with zipfile.ZipFile(ext) as z: assert z.testzip() is None
pages=root/'pages'; pages.mkdir(exist_ok=True)
entry={k:v for k,v in manifest.items() if k!='permissions'}
entry.update(archive_url='https://github.com/TDaniloJ/TEGNEXO-XXMI-Importer/releases/download/'+tag+'/'+ext_name,archive_size=ext.stat().st_size,archive_hash='sha256:'+hashlib.sha256(ext.read_bytes()).hexdigest())
(pages/'index.json').write_text(json.dumps({'version':'v1','blocklist':[],'data':[entry]},indent=2)+'\n',encoding='utf-8')
(pages/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>TEGNEXO Extensions</title><h1>TEGNEXO Extensions — Alpha</h1><p>Blender repository: <a href="index.json">index.json</a></p>',encoding='utf-8')
