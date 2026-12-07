"""Non-destructive selected-character diagnostics and native export."""
import bpy
import json
from pathlib import Path
from bpy_extras.io_utils import ExportHelper

ROLES=('BODY','FACE','HAIR','EYES','OUTFIT','ACCESSORY','OTHER')

def scope(context):
    meshes=[o for o in context.selected_objects if o.type=='MESH']
    rigs={o for o in context.selected_objects if o.type=='ARMATURE'}
    for o in meshes:
        rigs.update(m.object for m in o.modifiers if m.type=='ARMATURE' and m.object)
        if o.parent and o.parent.type=='ARMATURE': rigs.add(o.parent)
    if not meshes: raise ValueError('Select character meshes in Object Mode')
    if any(o.mode!='OBJECT' for o in meshes): raise ValueError('Use Object Mode')
    if any(o.name not in context.view_layer.objects for o in rigs): raise ValueError('Armature is outside active view layer')
    return meshes, sorted(rigs,key=lambda o:o.name)

def inspect(meshes,rigs):
    rows=[]; warnings=[]
    for o in meshes:
        d=o.data; d.calc_loop_triangles()
        mods=[m for m in o.modifiers if m.type=='ARMATURE']
        if any(not m.object for m in mods): warnings.append(o.name+': missing armature target')
        if not d.uv_layers: warnings.append(o.name+': no UV map')
        if not d.materials or any(m is None for m in d.materials): warnings.append(o.name+': missing material')
        if any(abs(x-1)>1e-4 for x in o.scale): warnings.append(o.name+': non-unit local scale')
        if mods and any(not any(g.weight>0 for g in v.groups) for v in d.vertices): warnings.append(o.name+': unweighted vertices')
        rows.append(dict(name=o.name,role=o.get('tegnexo_game_role','OTHER'),vertices=len(d.vertices),triangles=len(d.loop_triangles),materials=len(d.materials),shape_keys=[k.name for k in d.shape_keys.key_blocks][1:] if d.shape_keys else [],armatures=[m.object.name for m in mods if m.object],max_influences=max((sum(g.weight>0 for g in v.groups) for v in d.vertices),default=0)))
    if not rigs: warnings.append('No armature: static export only')
    if len(rigs)>1: warnings.append('Multiple armatures: check modular rig compatibility')
    images={n.image for o in meshes for m in o.data.materials if m and m.use_nodes and m.node_tree for n in m.node_tree.nodes if n.type=='TEX_IMAGE' and n.image}
    textures=[]
    for im in sorted(images,key=lambda i:i.name):
        missing=im.source=='FILE' and not im.packed_file and not Path(bpy.path.abspath(im.filepath,library=im.library)).is_file()
        textures.append(dict(name=im.name,path=im.filepath,packed=bool(im.packed_file),missing=missing))
        if missing: warnings.append('Missing texture: '+im.name)
    return dict(meshes=rows,totals=dict(vertices=sum(r['vertices'] for r in rows),triangles=sum(r['triangles'] for r in rows)),rigs=[dict(name=o.name,bones=[b.name for b in o.data.bones]) for o in rigs],textures=textures,warnings=warnings,note='Base mesh counts; Unity Humanoid mapping and evaluated geometry require engine validation.')

def report(data):
    t=bpy.data.texts.get('TEGNEXO Game Ready Report') or bpy.data.texts.new('TEGNEXO Game Ready Report'); t.clear(); t.write(json.dumps(data,indent=2,ensure_ascii=False))

class TX_OT_game_analyze(bpy.types.Operator):
    bl_idname='tegnexo.game_analyze'; bl_label='Analyze Selected Character'
    def execute(self,context):
        try: data=inspect(*scope(context)); report(data); self.report({'INFO'},f"{len(data['warnings'])} warnings; see Game Ready Report"); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}

class TX_OT_game_role(bpy.types.Operator):
    bl_idname='tegnexo.game_role'; bl_label='Assign Component Role'; bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        try:
            meshes,_=scope(context)
            for o in meshes: o['tegnexo_game_role']=context.scene.tx_game_role
            return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}

class TX_OT_game_export(bpy.types.Operator,ExportHelper):
    bl_idname='tegnexo.game_export'; bl_label='Export Selected Character'
    filename_ext=''
    def execute(self,context):
        old=list(context.selected_objects); active=context.view_layer.objects.active
        try:
            meshes,rigs=scope(context); data=inspect(meshes,rigs); report(data)
            if any(m.type=='ARMATURE' and not m.object for o in meshes for m in o.modifiers): raise ValueError('Missing armature target; repair before export')
            sc=context.scene; ext='.fbx' if sc.tx_game_format=='FBX' else '.glb'; path=Path(bpy.path.ensure_ext(self.filepath,ext))
            if path.exists(): raise ValueError('Choose a new filename; existing files are not overwritten')
            for o in old: o.select_set(False)
            for o in meshes+rigs: o.select_set(True)
            if any(not o.select_get() for o in meshes+rigs): raise ValueError('Cannot select all export objects; check visibility')
            context.view_layer.objects.active=meshes[0]
            if sc.tx_game_format=='FBX':
                result=bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,object_types={'MESH','ARMATURE'},axis_forward='-Z',axis_up='Y',apply_unit_scale=True,add_leaf_bones=False,bake_anim=False,use_mesh_modifiers=False,path_mode='COPY',embed_textures=sc.tx_game_embed)
            else:
                result=bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_animations=False,export_morph=True,export_skins=True,export_apply=False)
            if 'FINISHED' not in result: raise ValueError('Native exporter did not finish')
            self.report({'INFO'},'Exported '+str(path)); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        finally:
            for o in list(context.selected_objects): o.select_set(False)
            for o in old: o.select_set(True)
            context.view_layer.objects.active=active

class TX_PT_game_ready(bpy.types.Panel):
    bl_idname='TX_PT_game_ready'; bl_label='Game Ready & Unity Export'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'; bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        l=self.layout; s=context.scene
        l.label(text='Select character meshes in Object Mode')
        l.operator('tegnexo.smart_prepare'); l.operator('tegnexo.detect_roles'); l.operator('tegnexo.organize_character')
        l.prop(s,'tx_game_role'); l.operator('tegnexo.game_role'); l.operator('tegnexo.game_analyze')
        l.prop(s,'tx_game_format')
        if s.tx_game_format=='FBX': l.prop(s,'tx_game_embed')
        l.operator('tegnexo.game_export',icon='EXPORT'); l.label(text='Report: TEGNEXO Game Ready Report')

classes=(TX_OT_game_analyze,TX_OT_game_role,TX_OT_game_export,TX_PT_game_ready)
def register():
    for c in classes: bpy.utils.register_class(c)
    bpy.types.Scene.tx_game_role=bpy.props.EnumProperty(name='Component Role',items=[(r,r.title(),'') for r in ROLES],default='OTHER')
    bpy.types.Scene.tx_game_format=bpy.props.EnumProperty(name='Format',items=[('FBX','Unity FBX',''),('GLB','glTF Binary','')],default='FBX')
    bpy.types.Scene.tx_game_embed=bpy.props.BoolProperty(name='Embed FBX Textures',default=False)
def unregister():
    for p in ('tx_game_role','tx_game_format','tx_game_embed'): delattr(bpy.types.Scene,p)
    for c in reversed(classes): bpy.utils.unregister_class(c)
