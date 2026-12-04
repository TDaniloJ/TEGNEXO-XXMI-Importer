"""GitHub updater; network operations never access Blender from worker threads."""
import bpy
import json, urllib.request, re, threading, queue, time, hashlib, zipfile, io, tempfile, os, shutil, ast
from pathlib import Path
API='https://api.github.com/repos/TDaniloJ/TEGNEXO-XXMI-Importer/releases'
VERSION=(0,3,0)
MANAGED=__package__.startswith("bl_ext.")
ROOT=Path(__file__).resolve().parent
BACKUP=ROOT.parent / ('.'+ROOT.name+'-backup')
Q=queue.Queue(); busy=False; latest=None; status='Not checked'; last=0; restart=False; generation=0

def version(tag):
    m=re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta)(?:[.-]?(\d+))?)?',tag,re.I)
    if not m: return None
    a,b,c,k,n=m.groups(); return (int(a),int(b),int(c),{'alpha':0,'beta':1,None:2}[k.lower() if k else None],int(n or 0))

def fetch(url,limit):
    if not url.startswith(('https://api.github.com/','https://github.com/TDaniloJ/TEGNEXO-XXMI-Importer/releases/download/')): raise ValueError('Unexpected URL')
    req=urllib.request.Request(url,headers={'User-Agent':'TEGNEXO-XXMI-Updater','Accept':'application/vnd.github+json' if 'api.github.com' in url else '*/*'})
    with urllib.request.urlopen(req,timeout=20) as r:
        data=r.read(limit+1)
    if len(data)>limit: raise ValueError('Download exceeds limit')
    return data

def check(channel):
    releases=json.loads(fetch(API+'?per_page=100',4_000_000)); choices=[]
    for r in releases:
        v=version(r['tag_name'])
        if not v or r['draft'] or v<=(*VERSION,0,0): continue
        if channel=='STABLE' and (r['prerelease'] or v[3]!=2): continue
        if channel=='BETA' and (v[3]==0 or (r['prerelease'] and v[3]==2 and 'beta' not in r.get('name','').lower())): continue
        if v[:3]<=VERSION: continue
        assets={a['name']:a['browser_download_url'] for a in r['assets']}
        name='TEGNEXO_XXMI_Importer_v'+'.'.join(map(str,v[:3]))+'.zip'
        if name in assets and name+'.sha256' in assets: choices.append((v,r['tag_name'],assets[name],assets[name+'.sha256']))
    return max(choices,default=None)

def download(item):
    v,tag,url,sha=item; data=fetch(url,32_000_000); digest=fetch(sha,4096).decode().split()[0].lower()
    if not re.fullmatch('[0-9a-f]{64}',digest) or hashlib.sha256(data).hexdigest()!=digest: raise ValueError('SHA-256 mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files={}; total=0
        for info in z.infolist():
            p=Path(info.filename)
            if info.is_dir(): continue
            if '\\' in info.filename or p.is_absolute() or '..' in p.parts or len(p.parts)<2 or p.parts[0]!=ROOT.name or ':' in info.filename or (info.external_attr>>16)&0o170000==0o120000: raise ValueError('Unsafe ZIP path')
            total+=info.file_size
            if total>64_000_000 or p in files: raise ValueError('Invalid ZIP size or duplicate')
            files[p]=z.read(info)
        init=files[Path(ROOT.name)/'__init__.py']; tree=ast.parse(init)
        meta=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bl_info' for t in n.targets))
        if tuple(meta['version'])!=v[:3]: raise ValueError('Package version mismatch')
        for p,b in files.items():
            if p.suffix=='.py': compile(b,str(p),'exec')
    return files

def install(files):
    if MANAGED: raise RuntimeError("Managed by Blender Extensions")
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        stage=Path(tmp)/ROOT.name; stage.mkdir()
        for p,b in files.items():
            dest=stage.joinpath(*p.parts[1:]); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(b)
        old=Path(tmp)/'old'; os.replace(ROOT,old)
        try: os.replace(stage,ROOT)
        except Exception: os.replace(old,ROOT); raise
        try:
            if BACKUP.exists(): shutil.rmtree(BACKUP)
            os.replace(old,BACKUP)
        except Exception:
            shutil.rmtree(ROOT); os.replace(old,ROOT); raise

def rollback():
    if MANAGED: raise RuntimeError("Managed by Blender Extensions")
    if not BACKUP.is_dir(): raise ValueError('No backup')
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        old=Path(tmp)/'old'; os.replace(ROOT,old)
        try: os.replace(BACKUP,ROOT)
        except Exception: os.replace(old,ROOT); raise
        try: os.replace(old,BACKUP)
        except Exception: os.replace(ROOT,BACKUP); os.replace(old,ROOT); raise

def history_path():
    return Path(bpy.utils.user_resource('CONFIG')) / 'tegnexo_xxmi_history.json'

def record_history():
    try:
        path=history_path()
        rows=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
        current='.'.join(map(str,VERSION))
        if not rows or rows[-1]['version']!=current:
            previous=None
            if BACKUP.is_dir():
                tree=ast.parse((BACKUP/'__init__.py').read_text(encoding='utf-8'))
                meta=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='bl_info' for t in n.targets))
                previous='.'.join(map(str,meta['version']))
            rows.append({'version':current,'previous_backup':previous,'observed_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())})
            path.parent.mkdir(parents=True,exist_ok=True)
            tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(rows[-100:],indent=2),encoding='utf-8'); os.replace(tmp,path)
    except Exception as e: print('TEGNEXO history:',e)

def prefs(): return bpy.context.preferences.addons[__package__].preferences

def online(): return getattr(bpy.app,'online_access',True)

def start(kind,arg):
    global busy,status,last,latest
    if MANAGED or busy or restart: return
    if not online(): status='Online access disabled in Blender'; return
    busy=True; status='Checking...' if kind=='check' else 'Downloading...'; token=generation
    if kind=='check': last=time.time(); latest=None
    def worker():
        try: Q.put((token,kind,True,check(arg) if kind=='check' else download(arg)))
        except Exception as e: Q.put((token,kind,False,str(e)))
    threading.Thread(target=worker,daemon=True).start()

def tick():
    global busy,status,latest,restart
    while True:
        try: token,kind,ok,value=Q.get_nowait()
        except queue.Empty: break
        if token!=generation: continue
        busy=False
        if not ok: status='Error: '+str(value); continue
        if kind=='check': latest=value; status='Update available: '+value[1] if value else 'No compatible update found'
        else:
            try: install(value); restart=True; status='Installed. Restart Blender now.'
            except Exception as e: status='Install failed: '+str(e)
    if not busy and not restart and online():
        try:
            p=prefs()
            if p.auto and time.time()-last>=86400: start('check',p.channel)
        except KeyError: pass
    for wm in bpy.data.window_managers:
        for w in wm.windows:
            for a in w.screen.areas:
                if a.type=='VIEW_3D': a.tag_redraw()
    return 2.0

class TX_Prefs(bpy.types.AddonPreferences):
    bl_idname=__package__
    auto:bpy.props.BoolProperty(name='Check automatically (while Blender runs)',default=True)
    channel:bpy.props.EnumProperty(name='Channel',items=[('ALPHA','Alpha','All releases'),('BETA','Beta','Beta and stable'),('STABLE','Stable','Stable only')],default='ALPHA')
    def draw(self,context):
        if MANAGED: self.layout.label(text='Updates managed by Blender Extensions'); return
        self.layout.prop(self,'auto'); self.layout.prop(self,'channel')
class TX_Check(bpy.types.Operator):
    bl_idname='tegnexo.update_check'; bl_label='Check for Updates'
    def execute(self,context): start('check',prefs().channel); return {'FINISHED'}
class TX_Install(bpy.types.Operator):
    bl_idname='tegnexo.update_install'; bl_label='Download and Install Update'
    @classmethod
    def poll(cls,context): return bool(latest and not busy and not restart and online())
    def invoke(self,context,event): return context.window_manager.invoke_confirm(self,event)
    def execute(self,context):
        v=latest[0]; channel=prefs().channel
        if (channel=='STABLE' and v[3]!=2) or (channel=='BETA' and v[3]==0): self.report({'ERROR'},'Check again for selected channel'); return {'CANCELLED'}
        start('download',latest); return {'FINISHED'}
class TX_Restore(bpy.types.Operator):
    bl_idname='tegnexo.update_restore'; bl_label='Restore Previous Version'
    @classmethod
    def poll(cls,context): return BACKUP.is_dir() and not busy and not restart
    def invoke(self,context,event): return context.window_manager.invoke_confirm(self,event)
    def execute(self,context):
        global restart,status
        try: rollback(); restart=True; status='Restored. Restart Blender now.'
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        return {'FINISHED'}
class TX_Panel(bpy.types.Panel):
    bl_label='Update Manager'; bl_idname='TEGNEXO_PT_update'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'; bl_parent_id='TEGNEXO_PT_xxmi'
    def draw(self,context):
        if MANAGED:
            self.layout.label(text='Installed: '+'.'.join(map(str,VERSION)))
            self.layout.label(text='Updates managed by Blender Extensions')
            self.layout.label(text='Preferences > Get Extensions')
            return
        l=self.layout; l.label(text='Installed: '+'.'.join(map(str,VERSION))); l.label(text=status[:110]); p=prefs(); l.prop(p,'auto'); l.prop(p,'channel'); row=l.row(); row.enabled=not busy and not restart; row.operator('tegnexo.update_check'); l.operator('tegnexo.update_install'); l.operator('tegnexo.update_restore'); l.operator('tegnexo.update_history')
class TX_History(bpy.types.Operator):
    bl_idname='tegnexo.update_history'; bl_label='Update History'
    def invoke(self,context,event): return context.window_manager.invoke_props_dialog(self,width=460)
    def draw(self,context):
        try:
            rows=json.loads(history_path().read_text(encoding='utf-8'))
            for item in reversed(rows[-10:]):
                self.layout.label(text=item['version']+' | '+item['observed_at'])
                if item.get('previous_backup'): self.layout.label(text='Backup: '+item['previous_backup'])
        except Exception: self.layout.label(text='No history available')
    def execute(self,context): return {'FINISHED'}
classes=(TX_History,TX_Prefs,TX_Check,TX_Install,TX_Restore,TX_Panel)
if MANAGED: classes=(TX_Prefs,TX_Panel)
def register():
    global generation,busy
    generation+=1; busy=False
    if not MANAGED: record_history()
    for c in classes: bpy.utils.register_class(c)
    if not MANAGED: bpy.app.timers.register(tick,first_interval=3,persistent=True)
def unregister():
    global generation
    generation+=1
    if bpy.app.timers.is_registered(tick): bpy.app.timers.unregister(tick)
    for c in reversed(classes): bpy.utils.unregister_class(c)
