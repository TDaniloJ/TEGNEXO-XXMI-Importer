import bpy, json
from . import outfits, weights
from mathutils import Vector

BACKUP='tx_weight_backup_v1'
MOD='TEGNEXO Shared Rig'

def meshes(context):
    root=outfits.active(context)
    if root is None: raise ValueError('Select an imported character')
    obs=[o for o in outfits.objects(root) if o.type=='MESH']
    if not obs: raise ValueError('No meshes found')
    return root,obs

def rows(o):
    names={g.index:g.name for g in o.vertex_groups}
    return [[(names[g.group],g.weight) for g in v.groups if g.group in names] for v in o.data.vertices]

def snapshot(o):
    return dict(names=[g.name for g in o.vertex_groups],rows=rows(o),vertices=len(o.data.vertices),locks=[g.lock_weight for g in o.vertex_groups])

def preflight(obs):
    for o in obs:
        if o.mode!='OBJECT' or o.data.users!=1 or o.library or o.data.library: raise ValueError('Object mode and local single-user meshes required: '+o.name)
        if any(g.lock_weight for g in o.vertex_groups): raise ValueError('Unlock vertex groups first: '+o.name)

def backup(obs):
    for o in obs:
        if BACKUP not in o: o[BACKUP]=json.dumps(snapshot(o),allow_nan=False)

def replace(o,names,data,locks=None):
    o.vertex_groups.clear()
    groups={n:o.vertex_groups.new(name=n) for n in names}
    for i,row in enumerate(data):
        for n,w in row: groups[n].add([i],w,'REPLACE')
    if locks:
        for n,lock in zip(names,locks): groups[n].lock_weight=lock

def report(lines):
    t=bpy.data.texts.get('TEGNEXO Rig Report') or bpy.data.texts.new('TEGNEXO Rig Report'); t.clear(); t.write('\n'.join(lines))

def mapping(sc):
    t=sc.tegnexo_rig_mapping
    value=json.loads(t.as_string()) if t else {}
    if not isinstance(value,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in value.items()): raise ValueError('Mapping must be a JSON object of source group: target bone strings')
    return value

class TEGNEXO_OT_rig(bpy.types.Operator):
    bl_idname='tegnexo.rig_action'; bl_label='Rig Action'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty()
    def execute(self,context):
        try: self.run(context)
        except Exception as e: self.report({'ERROR'},str(e)); return {'CANCELLED'}
        self.report({'INFO'},'Rig operation complete; see TEGNEXO Rig Report'); return {'FINISHED'}
    def run(self,context):
        root,obs=meshes(context); sc=context.scene; action=self.action
        names=sorted({g.name for o in obs for g in o.vertex_groups}); arm=sc.tegnexo_rig_armature
        if action=='template':
            t=bpy.data.texts.new('TEGNEXO Bone Mapping'); t.write(json.dumps({n:n for n in names},indent=2)); sc.tegnexo_rig_mapping=t; return
        if action=='analyze' or action=='validate':
            lines=['Character: '+root.name, 'Groups: '+str(len(names))]
            for o in obs:
                s=weights.summarize(rows(o),[g.name for g in o.vertex_groups]); lines.append(f'{o.name}: vertices={len(o.data.vertices)} unweighted={s["unweighted"]} non-unit={s["nonunit"]} invalid={s["invalid"]}')
                if action=='validate':
                    mods=[m for m in o.modifiers if m.type=='ARMATURE']; lines.append('  Armatures: '+', '.join(m.object.name if m.object else '(missing)' for m in mods))
                    for m in mods:
                        if m.object: lines.append('  Unmatched groups: '+', '.join(g.name for g in o.vertex_groups if g.name not in m.object.data.bones))
            lines+=['','Source groups:']+names; report(lines); return
        if action=='normalize':
            preflight(obs); backup(obs)
            for o in obs: replace(o,[g.name for g in o.vertex_groups],[weights.normalized(r) for r in rows(o)])
            report(['Weights normalized; original backup retained']); return
        if action=='restore':
            preflight(obs); plans=[]
            for o in obs:
                if BACKUP not in o: continue
                s=json.loads(o[BACKUP]);
                if s['vertices']!=len(o.data.vertices): raise ValueError('Vertex count changed: '+o.name)
                plans.append((o,s))
            for o,s in plans:
                replace(o,s['names'],s['rows'],s['locks']); m=o.modifiers.get(MOD)
                if m and m.type=='ARMATURE': o.modifiers.remove(m)
                del o[BACKUP]
            report(['Restored '+str(len(plans))+' meshes; TEGNEXO modifiers removed']); return
        if action=='bind':
            if not arm or arm.type!='ARMATURE' or arm.mode!='OBJECT': raise ValueError('Select a compatible armature in Object Mode')
            preflight(obs)
            if not names: raise ValueError('No vertex groups available')
            mp,missing=weights.resolve_mapping(names,{b.name for b in arm.data.bones if b.use_deform},mapping(sc))
            if missing: raise ValueError('Unmapped groups: '+', '.join(missing)[:500])
            plans=[]
            for o in obs:
                if any(m.type=='ARMATURE' for m in o.modifiers): raise ValueError('Existing armature modifier: '+o.name)
                if o.modifiers.get(MOD): raise ValueError('Modifier name conflict: '+o.name)
                src=[g.name for g in o.vertex_groups]; dst=[mp[n] for n in src]
                if len(set(dst))!=len(dst): raise ValueError('Mapping collision on '+o.name)
                plans.append((o,dst,[[(mp[n],w) for n,w in r] for r in rows(o)]))
            backup(obs)
            for o,dst,data in plans:
                replace(o,dst,data); m=o.modifiers.new(MOD,'ARMATURE'); m.object=arm; m.use_vertex_groups=True; m.use_bone_envelopes=False
            report(['Bound '+str(len(plans))+' meshes to '+arm.name,'Original weights backed up. Check rest pose alignment manually.']); return
        raise ValueError('Unknown operation')

class TEGNEXO_PT_rig(bpy.types.Panel):
    bl_label='Armature & Rigging'; bl_idname='TEGNEXO_PT_rig'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; sc=context.scene; l.prop(sc,'tegnexo_outfit_root'); l.prop(sc,'tegnexo_rig_armature'); l.prop(sc,'tegnexo_rig_mapping')
        l.label(text='JSON mapping: source group -> bone')
        for action,label in [('analyze','Analyze Vertex Groups'),('template','Create Mapping Template'),('bind','Bind Compatible Armature'),('validate','Validate Rig'),('normalize','Normalize Weights'),('restore','Restore Original Weights / Unbind')]:
            l.operator('tegnexo.rig_action',text=label).action=action
        l.label(text='Report: Text Editor / TEGNEXO Rig Report')
        l.label(text='Align skeleton manually before binding')

classes=(TEGNEXO_OT_rig,TEGNEXO_PT_rig)
def register():
    for c in classes: bpy.utils.register_class(c)
    bpy.types.Scene.tegnexo_rig_armature=bpy.props.PointerProperty(name='Armature',type=bpy.types.Object,poll=lambda self,o:o.type=='ARMATURE')
    bpy.types.Scene.tegnexo_rig_mapping=bpy.props.PointerProperty(name='Bone Mapping',type=bpy.types.Text)
def unregister():
    del bpy.types.Scene.tegnexo_rig_mapping; del bpy.types.Scene.tegnexo_rig_armature
    for c in reversed(classes): bpy.utils.unregister_class(c)
