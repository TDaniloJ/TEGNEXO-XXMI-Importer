"""Explicit recovery from user-supplied, compatible local assets."""
import bpy, uuid, re
from pathlib import Path
from . import outfits

ROLES=('Head','Face','Hair','Eyes','Other')
def role(name):
    s=name.lower()
    for r,pattern in [('Hair','hair'),('Eyes','eyes?|iris|pupil'),('Face','face'),('Head','head')]:
        if re.search(pattern,s): return r
    return 'Other'

def report(lines):
    t=bpy.data.texts.get('TEGNEXO Original Assets Report') or bpy.data.texts.new('TEGNEXO Original Assets Report')
    t.clear(); t.write('\n'.join(lines))

def attach(root,source,kind,context):
    if source.type!='MESH' or not source.data.vertices: raise ValueError('Select a nonempty mesh')
    if source.get('tx_owner')==root['tx_id']: raise ValueError('Mesh already belongs to this character')
    if source.mode!='OBJECT': raise ValueError('Source must be in Object Mode')
    if any(o.get('tx_original_source')==source.name and o.get('tx_original_role')==kind for o in outfits.objects(root)):
        raise ValueError('This source and role were already recovered')
    target=next((c for c in root.children if c.get('tx_category')=='Original Assets'),None)
    if target is None:
        target=bpy.data.collections.new('Original Assets'); target['tx_category']='Original Assets'; root.children.link(target)
    obj=source.copy(); obj.data=source.data.copy(); matrix=source.matrix_world.copy()
    obj.parent=None; obj.matrix_world=matrix; obj.name=kind+' - '+source.name
    for k in list(obj.keys()):
        if k.startswith('tx_'): del obj[k]
    obj['tx_owner']=root['tx_id']; obj['tx_label']=kind; obj['tx_category']='Original Assets'; obj['tx_rule']='null'; obj['tx_initial']=True
    obj['tx_piece']='original:'+uuid.uuid4().hex; obj['tx_original_source']=source.name; obj['tx_original_role']=kind
    target.objects.link(obj); obj.hide_viewport=False; context.view_layer.update(); outfits.set_visible(obj,True,context)
    return obj

class TEGNEXO_OT_original(bpy.types.Operator):
    bl_idname='tegnexo.original_action'; bl_label='Original Assets Action'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty()
    def execute(self,context):
        try:
            self.run(context)
        except Exception as e:
            self.report({'ERROR'},str(e)); return {'CANCELLED'}
        self.report({'INFO'},'See TEGNEXO Original Assets Report'); return {'FINISHED'}
    def run(self,context):
        from . import parse, fields, plan, resolve_path
        sc=context.scene; root=outfits.active(context)
        if self.action=='scan':
            lines=['Original Assets Recovery | heuristic inventory, not proof of absence']
            if root:
                obs=outfits.objects(root); lines.append('Character: '+root.name)
                for kind in ROLES[:-1]:
                    names=[o.name for o in obs if o.get('tx_original_role',role(o.get('tx_label',o.name)))==kind]
                    lines.append(kind+': '+(', '.join(names) if names else 'No named component found'))
            path=resolve_path(sc.tegnexo_source); jobs,warnings,_=plan(path)
            lines.append('INI: '+str(path)); lines.append('Supported index resources: '+', '.join(j[1] for j in jobs))
            for name,body in parse(path).items():
                f=fields(body)
                if 'hash' in f: lines.append(name+' | hash='+f['hash']+' | '+role(name))
            lines.extend(warnings); lines.append('Hashes identify overrides, not downloadable assets. Supply original geometry separately.'); report(lines); return
        if root is None: raise ValueError('Select target character in Outfit Manager')
        if self.action=='attach':
            source=sc.tegnexo_original_mesh
            if source is None: raise ValueError('Select an original mesh already imported into Blender')
            obj=attach(root,source,sc.tegnexo_original_role,context)
            report(['Recovered copy: '+obj.name,'Source: '+source.name,'Target: '+root.name,'World transform, UVs, groups and modifiers copied.','Verify alignment, materials and bone mapping manually.']); return
        raise ValueError('Unknown action')

class TEGNEXO_PT_original(bpy.types.Panel):
    bl_idname='TEGNEXO_PT_original'; bl_label='Original Assets Recovery'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; sc=context.scene
        l.prop(sc,'tegnexo_outfit_root'); l.operator('tegnexo.original_action',text='Analyze Missing Components').action='scan'
        l.label(text='Import original mesh separately first')
        l.prop(sc,'tegnexo_original_mesh'); l.prop(sc,'tegnexo_original_role')
        l.operator('tegnexo.original_action',text='Attach Original Mesh (Copy)').action='attach'
        l.label(text='Verify alignment and rig manually'); l.label(text='Report: Text Editor')

def register():
    bpy.utils.register_class(TEGNEXO_OT_original); bpy.utils.register_class(TEGNEXO_PT_original)
    bpy.types.Scene.tegnexo_original_mesh=bpy.props.PointerProperty(name='Original Mesh',type=bpy.types.Object,poll=lambda self,o:o.type=='MESH')
    bpy.types.Scene.tegnexo_original_role=bpy.props.EnumProperty(name='Component',items=[(r,r,'') for r in ROLES])
def unregister():
    del bpy.types.Scene.tegnexo_original_role; del bpy.types.Scene.tegnexo_original_mesh
    bpy.utils.unregister_class(TEGNEXO_PT_original); bpy.utils.unregister_class(TEGNEXO_OT_original)
