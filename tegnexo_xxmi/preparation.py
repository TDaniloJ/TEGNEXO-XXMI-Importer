"""Selected-character preparation, preserving existing collections and rig data."""
import bpy
from .game_ready import scope, inspect, report
from .preparation_rules import suggest_role, bone_suggestions

class TX_OT_smart_prepare(bpy.types.Operator):
    bl_idname='tegnexo.smart_prepare'; bl_label='Analyze Smart Preparation'
    def execute(self,context):
        try:
            meshes,rigs=scope(context); data=inspect(meshes,rigs)
            data['component_suggestions']={o.name:suggest_role(o.name,[m.name for m in o.data.materials if m]) for o in meshes}
            data['skeleton_diagnostics']=[]
            for rig in rigs:
                mapping=bone_suggestions([b.name for b in rig.data.bones if b.use_deform]); required=['Hips','Spine','Head']+[s+r for s in ('Left','Right') for r in ('UpperArm','LowerArm','Hand','UpperLeg','LowerLeg','Foot')]
                data['skeleton_diagnostics'].append(dict(name=rig.name,suggestions=mapping,missing_required=[r for r in required if not mapping[r]],ambiguous=[r for r,v in mapping.items() if len(v)>1],zero_length=[b.name for b in rig.data.bones if b.length<1e-7]))
            data['outfit_checks']=[]
            for o in meshes:
                role=o.get('tegnexo_game_role','OTHER'); role=data['component_suggestions'][o.name] if role=='OTHER' else role
                if role!='OUTFIT': continue
                targets={m.object for m in o.modifiers if m.type=='ARMATURE' and m.object}
                bones={b.name for rig in targets for b in rig.data.bones if b.use_deform}
                body_targets={m.object for body in meshes if body.get('tegnexo_game_role','OTHER')=='BODY' or data['component_suggestions'][body.name]=='BODY' for m in body.modifiers if m.type=='ARMATURE' and m.object}
                data['outfit_checks'].append(dict(name=o.name,shared_body_rig=bool(targets & body_targets),armatures=sorted(r.name for r in targets),groups_without_deform_bone=[g.name for g in o.vertex_groups if g.name not in bones],note='Rig compatibility only; clipping and deformation need pose tests.'))
            report(data); self.report({'INFO'},'See TEGNEXO Game Ready Report'); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}

class TX_OT_detect_roles(bpy.types.Operator):
    bl_idname='tegnexo.detect_roles'; bl_label='Detect Unassigned Components'; bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        try:
            meshes,_=scope(context); count=0
            for o in meshes:
                if o.get('tegnexo_game_role','OTHER')!='OTHER': continue
                role=suggest_role(o.name,[m.name for m in o.data.materials if m])
                if role!='OTHER': o['tegnexo_game_role']=role; count+=1
            self.report({'INFO'},f'{count} components classified; review manually'); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}

class TX_OT_organize_character(bpy.types.Operator):
    bl_idname='tegnexo.organize_character'; bl_label='Create Character Collections'; bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        try:
            meshes,rigs=scope(context)
            root=bpy.data.collections.new('TEGNEXO Character'); context.scene.collection.children.link(root)
            groups={}
            for o in meshes+rigs:
                role='ARMATURE' if o.type=='ARMATURE' else o.get('tegnexo_game_role','OTHER')
                if role not in groups:
                    groups[role]=bpy.data.collections.new(role.title()); root.children.link(groups[role])
                groups[role].objects.link(o)
            self.report({'INFO'},'Collections linked; original outfit collections retained'); return {'FINISHED'}
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}

classes=(TX_OT_smart_prepare,TX_OT_detect_roles,TX_OT_organize_character)
def register():
    for c in classes: bpy.utils.register_class(c)
def unregister():
    for c in reversed(classes): bpy.utils.unregister_class(c)
