bl_info={'name':'TEGNEXO XXMI Importer','author':'TEGNEXO','version':(0,1,0),'blender':(4,2,0),'location':'File > Import / View3D > Sidebar > TEGNEXO','category':'Import-Export'}
import bpy, re, struct, math
from pathlib import Path
from bpy_extras.io_utils import ImportHelper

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
        if not key.endswith('position') or r.get('stride')!='40': continue
        prefix=key[:-8]; uv=resources.get(prefix+'texcoord',{}); blend=resources.get(prefix+'blend',{})
        if uv.get('stride')!='20' or blend.get('stride')!='32': warnings.append(prefix+': unsupported layout'); continue
        for ik,ir in resources.items():
            if not ik.startswith(prefix) or not ir.get('format','').upper().endswith(('R32_UINT','R16_UINT')): continue
            draws=[]
            for sk,lines in sections.items():
                if not any(re.match(r'ib\s*=\s*'+re.escape(ik)+r'\s*$',l,re.I) for l in lines): continue
                label=ik; seen=set()
                for l in lines:
                    m=re.match(r';\s*(.*?)\s*\(\d+\)',l)
                    if m: label=m[1]
                    m=re.match(r'drawindexed\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(-?\d+)',l,re.I)
                    if m:
                        d=tuple(map(int,m.groups()))
                        if d not in seen: draws.append((label,*d)); seen.add(d)
                if draws: break
            result.append((prefix,ik,r,uv,blend,ir,draws))
    return result,warnings,resources

def load(path,context,options):
    jobs,warnings,res=plan(path)
    if not jobs: raise ValueError('No supported split-buffer resources found (40/20/32).')
    root=path.parent; prepared=[]
    def read(r,fmt): return list(struct.iter_unpack(fmt,(root/r['filename'].replace('\\','/')).read_bytes()))
    for prefix,ik,p,u,b,ir,draws in jobs:
        pos=read(p,'<10f'); uv=read(u,'<4B8e'); blend=read(b,'<4f4I')
        if not len(pos)==len(uv)==len(blend): raise ValueError('Buffer length mismatch: '+prefix)
        raw=[x[0] for x in read(ir,'<I' if ir['format'].upper().endswith('R32_UINT') else '<H')]
        for label,count,start,base in draws or [(ik,len(raw),0,0)]:
            ids=[v+base for v in raw[start:start+count]]
            if not ids or len(ids)!=count or count%3 or min(ids)<0 or max(ids)>=len(pos): raise ValueError('Invalid index range: '+label)
            used=sorted(set(ids))
            if any(not all(math.isfinite(x) for x in pos[v][:3]) for v in used): raise ValueError('Invalid position: '+label)
            prepared.append((prefix,ik,label,start,ids,used,pos,uv,blend))
    main=bpy.data.collections.new(path.stem+' - XXMI'); context.scene.collection.children.link(main)
    mat=bpy.data.materials.new(path.stem+' Diffuse'); mat.use_nodes=True
    if options.textures:
        candidates=[r['filename'] for k,r in res.items() if 'diffuse' in k and 'filename' in r and 'face' not in k]
        if not candidates and (root/'Diffuse.dds').exists(): candidates=['Diffuse.dds']
        if candidates:
            try:
                node=mat.node_tree.nodes.new('ShaderNodeTexImage'); node.image=bpy.data.images.load(str(root/candidates[0].replace('\\','/')),check_existing=True); mat.node_tree.links.new(node.outputs['Color'],mat.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
            except Exception as e: warnings.append('Texture: '+str(e))
    collections={}; labels=set()
    for prefix,ik,label,start,ids,used,pos,uv,blend in prepared:
        if ik not in collections:
            collections[ik]=bpy.data.collections.new(ik.removeprefix('resource')); main.children.link(collections[ik])
        name=label+'_'+str(start); remap={v:i for i,v in enumerate(used)}
        mesh=bpy.data.meshes.new(name); mesh.from_pydata([pos[v][:3] for v in used],[],[tuple(remap[v] for v in ids[i:i+3]) for i in range(0,len(ids),3)]); mesh.update()
        obj=bpy.data.objects.new(name,mesh); collections[ik].objects.link(obj); mesh.materials.append(mat)
        if options.uvs:
            layer=mesh.uv_layers.new(name='UVMap')
            for loop in mesh.loops:
                row=uv[used[loop.vertex_index]]; layer.data[loop.index].uv=(row[4],1-row[5])
        for poly in mesh.polygons: poly.use_smooth=True
        try: mesh.normals_split_custom_set_from_vertices([pos[v][3:6] for v in used])
        except (AttributeError,RuntimeError,ValueError): pass
        if options.weights:
            groups={}
            for i,v in enumerate(used):
                for w,bone in zip(blend[v][:4],blend[v][4:]):
                    if not math.isfinite(w) or w<=0: continue
                    if bone not in groups: groups[bone]=obj.vertex_groups.new(name=f'Bone_{prefix.removeprefix("resource")}_{bone:03d}')
                    groups[bone].add([i],min(1.,w),'REPLACE')
        obj['index_start']=start; obj['index_count']=len(ids)
        key=(ik,label)
        if options.hide_variants and key in labels: obj.hide_set(True); obj.hide_render=True
        labels.add(key)
    return len(prepared),warnings

class TEGNEXO_OT_import(bpy.types.Operator,ImportHelper):
    bl_idname='import_scene.tegnexo_xxmi'; bl_label='Import XXMI Mod'; bl_options={'REGISTER','UNDO'}
    filename_ext='.ini'
    filter_glob:bpy.props.StringProperty(default='*.ini',options={'HIDDEN'})
    textures:bpy.props.BoolProperty(name='Diffuse texture',default=True)
    uvs:bpy.props.BoolProperty(name='UV map',default=True)
    weights:bpy.props.BoolProperty(name='Vertex weights',default=True)
    hide_variants:bpy.props.BoolProperty(name='Hide repeated labels (heuristic)',default=True)
    def execute(self,context):
        try: n,w=load(Path(self.filepath),context,self)
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        for msg in w: print('TEGNEXO:',msg)
        self.report({'WARNING'} if w else {'INFO'},f'{n} meshes imported; {len(w)} warnings (see console)'); return {'FINISHED'}
class TEGNEXO_PT_panel(bpy.types.Panel):
    bl_label='XXMI Importer v0.1.0'; bl_idname='TEGNEXO_PT_xxmi'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        self.layout.label(text='ZZZ / split buffers 40-20-32'); self.layout.operator('import_scene.tegnexo_xxmi',icon='IMPORT'); self.layout.label(text='Experimental: no skeleton')
def menu(self,context): self.layout.operator('import_scene.tegnexo_xxmi',text='TEGNEXO XXMI Mod (.ini)')
classes=(TEGNEXO_OT_import,TEGNEXO_PT_panel)
def register():
    for c in classes: bpy.utils.register_class(c)
    bpy.types.TOPBAR_MT_file_import.append(menu)
def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    for c in reversed(classes): bpy.utils.unregister_class(c)
