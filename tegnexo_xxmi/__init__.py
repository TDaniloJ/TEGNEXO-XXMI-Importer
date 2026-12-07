bl_info={'name':'TEGNEXO XXMI Importer','author':'TEGNEXO','version':(0,8,1),'blender':(4,2,0),'location':'File > Import / View3D > Sidebar > TEGNEXO','category':'Import-Export'}
import bpy, re, struct, math
from pathlib import Path
from . import materials, outfits, rigging, recovery, original_assets, boundaries, restoration, game_ready
from bpy_extras.io_utils import ImportHelper
from . import game_profiles

def parse(path):
    sections={}; current=None
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        m=re.match(r'^\s*\[([^]]+)\]',line)
        if m: current=m[1].lower(); sections[current]=[]
        elif current is not None: sections[current].append(line.strip())
    return sections

def fields(lines):
    return dict((a.strip().lower(),b.split(';')[0].strip()) for a,b in (l.split('=',1) for l in lines if '=' in l and not l.startswith(';')))

def plan(path):
    sections=parse(path); resources={k:fields(v) for k,v in sections.items() if k.startswith('resource')}; result=[]; warnings=[]
    for key,r in resources.items():
        if not key.endswith(('position','positionbuffer')): continue
        compact=key.endswith('positionbuffer')
        suffix='buffer' if compact else ''
        prefix=key[:-len('position'+suffix)]; uv=resources.get(prefix+'texcoord'+suffix,{}); blend=resources.get(prefix+'blend'+suffix,{})
        if not game_profiles.detect_layout(r,uv,blend): warnings.append(prefix+': unsupported layout (position/texcoord/blend strides: '+ '/'.join(str(x.get('stride','missing')) for x in (r,uv,blend))+')'); continue
        for ik,ir in resources.items():
            if (compact and ik != prefix+'indexbuffer') or not ik.startswith(prefix) or not ir.get('format','').upper().endswith(('R32_UINT','R16_UINT')): continue
            draws=[]
            for sk,lines in sections.items():
                if compact:
                    if not sk.startswith('textureoverridecomponent'): continue
                    if not any('run = commandlistoverridesharedresources' in l.lower() for l in lines): continue
                elif not any(re.match(r'ib\s*=\s*'+re.escape(ik)+r'\s*$',l,re.I) for l in lines): continue
                label=sk if compact else ik; seen=set()
                for l in lines:
                    m=re.match(r';\s*(.*?)\s*\(\d+\)',l)
                    if m: label=m[1]
                    m=re.match(r'drawindexed\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(-?\d+)',l,re.I)
                    if m:
                        d=tuple(map(int,m.groups()))
                        if d[0] > 0 and d not in seen: draws.append((label,*d)); seen.add(d)
                if draws and not compact: break
            if compact and not draws:
                warnings.append(ik+": no supported component draw ranges"); continue
            result.append((prefix,ik,r,uv,blend,ir,draws))
    return result,warnings,resources

def resolve_path(value):
    path=Path(bpy.path.abspath(value))
    if path.is_dir():
        candidates=[p for p in sorted(path.glob('*.ini')) if plan(p)[0]]
        if len(candidates)!=1: raise ValueError(f'Folder has {len(candidates)} supported INIs; select one explicitly.')
        return candidates[0]
    if not path.is_file(): raise ValueError('Select an existing INI or mod folder.')
    return path

def analyze(path,profile="AUTO"):
    jobs,warnings,res=plan(path)
    lines=[f'TEGNEXO XXMI Importer 0.8.1 | {path.name}',f'Supported index resources: {len(jobs)}',f'Game profile (user label): {game_profiles.profile_label(profile)}', 'Layouts: classic variable UV and compact experimental; game identity is not inferred.', 'Matching strides do not establish semantic compatibility.']
    for key,r in res.items():
        if 'filename' in r:
            p=path.parent/r['filename'].replace(chr(92),'/')
            if not p.is_file(): warnings.append('Missing: '+r['filename'])
    for prefix,ik,p,u,b,ir,draws in jobs:
        counts=[]
        for r,stride in ((p,int(p['stride'])),(u,int(u['stride'])),(b,int(b['stride'])),(ir,4 if ir['format'].upper().endswith('R32_UINT') else 2)):
            f=path.parent/r['filename'].replace(chr(92),'/')
            if not f.is_file(): counts.append(-1); continue
            n=f.stat().st_size
            if n%stride: warnings.append('Misaligned buffer: '+f.name)
            counts.append(n//stride)
        if len(set(counts[:3]))!=1: warnings.append('Vertex count mismatch: '+prefix)
        lines.append(f'{ik}: {counts[0]} vertices, {counts[3]} indices, {len(draws)} draw ranges')
        for label,count,start,base in draws:
            if start+count>counts[3] or count%3: warnings.append('Invalid draw range: '+label)
    for ik in dict.fromkeys(j[1] for j in jobs):
        maps,notes=materials.discover(parse(path),res,ik); warnings.extend(notes); lines.append(f'Materials {ik}: {maps}')
    if not jobs: warnings.append('No supported layout found.')
    lines.extend(['','Warnings:']+warnings+['','Skeleton and original meshes are not recovered.'])
    return '\n'.join(lines),len(warnings)

def report_text(message):
    t=bpy.data.texts.get('TEGNEXO Import Report') or bpy.data.texts.new('TEGNEXO Import Report')
    t.clear(); t.write(message)

def load(path,context,options):
    jobs,warnings,res=plan(path)
    if not jobs: raise ValueError('No supported split-buffer resources found.')
    root=path.parent; prepared=[]
    def read(r,fmt):
        file=(root/r['filename'].replace('\\','/')).resolve()
        if not file.is_relative_to(root.resolve()): raise ValueError('Buffer outside mod directory')
        return list(struct.iter_unpack(fmt,file.read_bytes()))
    for prefix,ik,p,u,b,ir,draws in jobs:
        if options.component_filter and options.component_filter.lower() not in ik.lower(): continue
        layout=game_profiles.LAYOUTS[game_profiles.detect_layout(p,u,b)]
        pos=read(p,layout['position_fmt']); uv=read(u,layout['texcoord_fmt']); blend=read(b,layout['blend_fmt'])
        if layout['position']==12:
            uv=[(0,0,0,0,*row[:2]) for row in uv]
            blend=[tuple(w/255 for w in row[4:])+row[:4] for row in blend]
            warnings.append('Compact layout: generated normals; UV0 and packed weights experimental; texture roles unresolved.')
        if not len(pos)==len(uv)==len(blend): raise ValueError('Buffer length mismatch: '+prefix)
        raw=[x[0] for x in read(ir,'<I' if ir['format'].upper().endswith('R32_UINT') else '<H')]
        if not raw:
            warnings.append('Empty index resource skipped: '+ik); continue
        for label,count,start,base in draws or [(ik,len(raw),0,0)]:
            ids=[v+base for v in raw[start:start+count]]
            if start<0 or not ids or len(ids)!=count or count%3 or min(ids)<0 or max(ids)>=len(pos): raise ValueError('Invalid index range: '+label)
            used=sorted(set(ids))
            if any(not all(math.isfinite(x) for x in pos[v][:3]) for v in used): raise ValueError('Invalid position: '+label)
            prepared.append((prefix,ik,label,start,base,ids,used,pos,uv,blend))
    if not prepared: raise ValueError('No matching components.')
    main=bpy.data.collections.new(path.stem+' - XXMI'); context.scene.collection.children.link(main)
    main['tx_game_profile']=options.game_profile; main['tx_buffer_layout']=','.join(sorted({game_profiles.detect_layout(j[2],j[3],j[4]) for j in jobs}))
    sections=parse(path); draw_rules,defaults=outfits.initialize(main,sections); material_cache={}; material_by_index={}
    for ik in dict.fromkeys(item[1] for item in prepared):
        maps,notes=materials.discover(sections,res,ik); warnings.extend(notes)
        material_by_index[ik]=materials.build(root,maps,options,material_cache,warnings)
        print('TEGNEXO materials:',ik,maps)
    collections={}; labels=set()
    for prefix,ik,label,start,base,ids,used,pos,uv,blend in prepared:
        if ik not in collections:
            collections[ik]=bpy.data.collections.new(ik.removeprefix('resource')); main.children.link(collections[ik])
        name=label+'_'+str(start); remap={v:i for i,v in enumerate(used)}
        mesh=bpy.data.meshes.new(name); mesh.from_pydata([pos[v][:3] for v in used],[],[tuple(remap[v] for v in ids[i:i+3]) for i in range(0,len(ids),3)]); mesh.update()
        obj=bpy.data.objects.new(name,mesh); collections[ik].objects.link(obj); mesh.materials.append(material_by_index[ik])
        if options.uvs:
            layer=mesh.uv_layers.new(name='UVMap')
            for loop in mesh.loops:
                row=uv[used[loop.vertex_index]]; layer.data[loop.index].uv=(row[4],1-row[5])
        for poly in mesh.polygons: poly.use_smooth=True
        try:
            if len(pos[0])>=6: mesh.normals_split_custom_set_from_vertices([pos[v][3:6] for v in used])
        except (AttributeError,RuntimeError,ValueError): pass
        if options.weights:
            groups={}
            for i,v in enumerate(used):
                for w,bone in zip(blend[v][:4],blend[v][4:]):
                    if not math.isfinite(w) or w<=0: continue
                    if bone not in groups: groups[bone]=obj.vertex_groups.new(name=f'Bone_{prefix.removeprefix("resource")}_{bone:03d}')
                    groups[bone].add([i],min(1.,w),'REPLACE')
        obj['tx_game_profile']=options.game_profile; obj['tx_buffer_layout']=main['tx_buffer_layout']
        obj['index_start']=start; obj['index_count']=len(ids)
        key=(ik,label)
        if options.hide_variants and key in labels: obj.hide_set(True); obj.hide_render=True
        labels.add(key)
        obj["tx_piece"]=f"{ik}:{len(ids)}:{start}:{base}"
        outfits.attach(main,obj,collections[ik],label,(ik,len(ids),start,base),draw_rules,defaults,context,options.hide_variants)
    for c in collections.values():
        if not c.objects and not c.children: bpy.data.collections.remove(c)
    context.scene.tegnexo_outfit_root=main
    return len(prepared),warnings

class TEGNEXO_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname='import_scene.tegnexo_xxmi'; bl_label='Import XXMI Mod'; bl_options={'REGISTER','UNDO'}
    filename_ext='.ini'
    game_profile:bpy.props.EnumProperty(name='Game profile',items=game_profiles.PROFILES,default='AUTO')
    filter_glob:bpy.props.StringProperty(default='*.ini',options={'HIDDEN'})
    textures:bpy.props.BoolProperty(name='Generate textures',default=True)
    uvs:bpy.props.BoolProperty(name='UV map',default=True)
    weights:bpy.props.BoolProperty(name='Vertex weights',default=True)
    hide_variants:bpy.props.BoolProperty(name='Hide repeated labels (heuristic)',default=True)
    component_filter:bpy.props.StringProperty(name='Component filter',description='Substring of index resource name; empty imports all',default='')
    pack_textures:bpy.props.BoolProperty(name='Pack textures',default=False)
    normal_maps:bpy.props.BoolProperty(name='Normal Maps',default=True)
    light_maps:bpy.props.BoolProperty(name='Light Maps',default=True)
    transparency:bpy.props.BoolProperty(name='Transparency',default=False)
    emission_maps:bpy.props.BoolProperty(name='Emission Maps',default=False)
    reuse_materials:bpy.props.BoolProperty(name='Reuse Materials',default=True)
    def execute(self,context):
        try:
            path=resolve_path(self.filepath); diagnostic,_=analyze(path,self.game_profile); report_text(diagnostic)
            n,w=load(path,context,self); report_text(diagnostic+'\nImported meshes: '+str(n)+'\n'+'\n'.join(w))
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        for msg in w: print('TEGNEXO:',msg)
        self.report({'WARNING'} if w else {'INFO'},f'{n} meshes imported; {len(w)} warnings (see console)'); return {'FINISHED'}
class TEGNEXO_OT_scan(bpy.types.Operator):
    bl_idname='tegnexo.scan'; bl_label='Analyze Mod'
    def execute(self,context):
        try: message,n=analyze(resolve_path(context.scene.tegnexo_source),context.scene.tegnexo_game_profile); report_text(message)
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        self.report({'WARNING'} if n else {'INFO'},f'Analysis complete: {n} warnings. See TEGNEXO Import Report in Text Editor.'); return {'FINISHED'}
class TEGNEXO_OT_panel_import(bpy.types.Operator):
    bl_idname='tegnexo.panel_import'; bl_label='Import Character'
    def execute(self,context):
        sc=context.scene
        try: path=resolve_path(sc.tegnexo_source)
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        return bpy.ops.import_scene.tegnexo_xxmi('EXEC_DEFAULT',filepath=str(path),game_profile=sc.tegnexo_game_profile,component_filter=sc.tegnexo_filter,pack_textures=sc.tegnexo_pack,textures=sc.tegnexo_textures,uvs=sc.tegnexo_uvs,weights=sc.tegnexo_weights,hide_variants=sc.tegnexo_hide,normal_maps=sc.tegnexo_normal_maps,light_maps=sc.tegnexo_light_maps,transparency=sc.tegnexo_transparency,emission_maps=sc.tegnexo_emission_maps,reuse_materials=sc.tegnexo_reuse_materials)
class TEGNEXO_PT_panel(bpy.types.Panel):
    bl_label='XXMI Importer v0.8.1'; bl_idname='TEGNEXO_PT_xxmi'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; sc=context.scene
        l.prop(sc,'tegnexo_game_profile')
        l.label(text='Classic + compact layouts (experimental)')
        if sc.tegnexo_game_profile not in {'AUTO','ZZZ'}: l.label(text='Experimental profile / not validated',icon='ERROR')
        l.prop(sc,'tegnexo_source'); l.operator('tegnexo.scan',icon='VIEWZOOM')
        for name in ('filter','textures','uvs','weights','hide','pack'): l.prop(sc,'tegnexo_'+name)
        box=l.box(); box.label(text='Material Settings')
        for name in ('normal_maps', 'light_maps', 'transparency', 'emission_maps', 'reuse_materials'): box.prop(sc,'tegnexo_'+name)
        l.operator('tegnexo.panel_import',icon='IMPORT'); l.operator('import_scene.tegnexo_xxmi',text='Browse INI',icon='FILE_FOLDER')
        l.label(text='Report: Text Editor'); l.label(text='No skeleton / original assets')
def menu(self,context): self.layout.operator('import_scene.tegnexo_xxmi',text='TEGNEXO XXMI Mod (.ini)')
classes=(TEGNEXO_OT_import,TEGNEXO_OT_scan,TEGNEXO_OT_panel_import,TEGNEXO_PT_panel)
props={"source":lambda:bpy.props.StringProperty(name="INI or folder",subtype="FILE_PATH"),"filter":lambda:bpy.props.StringProperty(name="Component filter"),**{k:(lambda k=k:bpy.props.BoolProperty(name={"textures":"Diffuse texture","uvs":"UV map","weights":"Vertex weights","hide":"Hide repeated labels","pack":"Pack texture"}[k],default=k!="pack")) for k in ("textures","uvs","weights","hide","pack")}}
props.update({k:(lambda k=k,v=v:bpy.props.BoolProperty(name=k.replace("_"," ").title(),default=v)) for k,v in {'normal_maps': True, 'light_maps': True, 'transparency': False, 'emission_maps': False, 'reuse_materials': True}.items()})
props["game_profile"]=lambda:bpy.props.EnumProperty(name="Game profile",items=game_profiles.PROFILES,default="AUTO")
from . import updater

def register():
    for c in classes: bpy.utils.register_class(c)
    for k,f in props.items(): setattr(bpy.types.Scene,"tegnexo_"+k,f())
    bpy.types.TOPBAR_MT_file_import.append(menu)
    updater.register()
    outfits.register()
    rigging.register()
    recovery.register()
    original_assets.register()
    boundaries.register()
    restoration.register()
    game_ready.register()
    from . import preparation
    preparation.register()
def unregister():
    from . import preparation
    preparation.unregister()
    game_ready.unregister()
    restoration.unregister()
    boundaries.unregister()
    original_assets.unregister()
    recovery.unregister()
    rigging.unregister()
    outfits.unregister()
    updater.unregister()
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    for k in props: delattr(bpy.types.Scene,"tegnexo_"+k)
    for c in reversed(classes): bpy.utils.unregister_class(c)
