import bpy, json, uuid
from . import outfit_rules as rules

def initialize(main,sections):
    defaults,choices,draws=rules.discover(sections)
    main['tx_id']=uuid.uuid4().hex
    main['tx_defaults']=json.dumps(defaults); main['tx_values']=json.dumps(defaults)
    main['tx_choices']=json.dumps(choices); main['tx_presets']='{}'
    return draws,defaults

def attach(main,obj,source,label,key,draws,defaults,context,apply_default):
    obj['tx_owner']=main['tx_id']; obj['tx_label']=label
    obj['tx_rule']=json.dumps(draws.get(key)); obj['tx_category']=rules.category(label)
    result=rules.visible(draws.get(key),defaults)
    context.view_layer.update()
    if apply_default and result is not None: set_visible(obj,result,context)
    obj['tx_initial']=not obj.hide_get(view_layer=context.view_layer)
    cat=obj['tx_category']; target=next((c for c in main.children if c.get('tx_category')==cat),None)
    if target is None:
        target=bpy.data.collections.new(cat); target['tx_category']=cat; main.children.link(target)
    target.objects.link(obj); source.objects.unlink(obj)

def set_visible(obj,value,context):
    if context.view_layer.objects.get(obj.name) is not None: obj.hide_set(not value,view_layer=context.view_layer)
    obj.hide_render=not value

def roots(context): return [c for c in context.scene.collection.children if c.get('tx_id')]
def active(context):
    r=context.scene.tegnexo_outfit_root
    return r if r in roots(context) else None

def objects(root): return sorted((o for o in root.all_objects if o.get('tx_owner')==root['tx_id']),key=lambda o:(o.get('tx_category',''),o.name))
def apply(root,context):
    values=json.loads(root['tx_values']); unknown=0
    for o in objects(root):
        v=rules.visible(json.loads(o['tx_rule']),values)
        if v is None: unknown+=1
        else: set_visible(o,v,context)
    return unknown

class TEGNEXO_OT_outfit(bpy.types.Operator):
    bl_idname='tegnexo.outfit_action'; bl_label='Outfit Action'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty(); target:bpy.props.StringProperty(); value:bpy.props.IntProperty()
    def execute(self,context):
        root=active(context)
        if root is None: return {'CANCELLED'}
        obs=objects(root); values=json.loads(root['tx_values']); presets=json.loads(root['tx_presets']); name=context.scene.tegnexo_outfit_preset.strip()
        if self.action=='variable':
            if self.value not in json.loads(root['tx_choices']).get(self.target,[]): return {'CANCELLED'}
            values[self.target]=self.value; root['tx_values']=json.dumps(values); n=apply(root,context)
            if n: self.report({'INFO'},f'{n} components have unknown rules; visibility retained')
        elif self.action=='toggle':
            for o in obs:
                if o.name==self.target: set_visible(o,o.hide_get(view_layer=context.view_layer),context)
        elif self.action=='isolate':
            if not any(o.name==self.target for o in obs): return {'CANCELLED'}
            for o in obs: set_visible(o,o.name==self.target,context)
        elif self.action=='restore':
            root['tx_values']=root['tx_defaults']
            for o in obs: set_visible(o,bool(o['tx_initial']),context)
        elif self.action=='show':
            for o in obs: set_visible(o,True,context)
        elif self.action=='save':
            if not name: self.report({'ERROR'},'Enter a preset name'); return {'CANCELLED'}
            presets[name]={'values':values,'visibility':{o['tx_piece']:not o.hide_get(view_layer=context.view_layer) for o in obs}}; root['tx_presets']=json.dumps(presets)
        elif self.action=='load':
            if self.target not in presets: return {'CANCELLED'}
            p=presets[self.target]; root['tx_values']=json.dumps(p['values'])
            for o in obs:
                if o['tx_piece'] in p['visibility']: set_visible(o,p['visibility'][o['tx_piece']],context)
        elif self.action=='delete':
            presets.pop(self.target,None); root['tx_presets']=json.dumps(presets)
        return {'FINISHED'}

class TEGNEXO_PT_outfits(bpy.types.Panel):
    bl_label='Outfit Manager'; bl_idname='TEGNEXO_PT_outfits'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; sc=context.scene; l.prop(sc,'tegnexo_outfit_root'); root=active(context)
        if root is None: l.label(text='Select a character imported in v0.4.0'); return
        def button(layout,action,text,target='',value=0,icon='NONE'):
            op=layout.operator('tegnexo.outfit_action',text=text,icon=icon); op.action=action; op.target=target; op.value=value
        values=json.loads(root['tx_values']); choices=json.loads(root['tx_choices'])
        for key,opts in choices.items():
            l.label(text=key); row=l.row(align=True)
            for v in opts:
                op=row.operator('tegnexo.outfit_action',text=str(v),depress=values.get(key)==v); op.action='variable'; op.target=key; op.value=v
        row=l.row(); button(row,'show','Show All'); button(row,'restore','Restore Default')
        last=None
        for o in objects(root):
            cat=o['tx_category']
            if cat!=last: l.label(text=cat); last=cat
            row=l.row(align=True); button(row,'toggle','',o.name,icon='HIDE_ON' if o.hide_get(view_layer=context.view_layer) else 'HIDE_OFF'); row.label(text=o.name); button(row,'isolate','',o.name,icon='ZOOM_SELECTED')
        l.prop(sc,'tegnexo_outfit_preset'); button(l,'save','Save / Replace Preset')
        for name in json.loads(root['tx_presets']):
            row=l.row(); button(row,'load',name,name); button(row,'delete','',name,icon='X')

def register():
    bpy.utils.register_class(TEGNEXO_OT_outfit); bpy.utils.register_class(TEGNEXO_PT_outfits)
    bpy.types.Scene.tegnexo_outfit_root=bpy.props.PointerProperty(name='Character',type=bpy.types.Collection,poll=lambda self,c:bool(c.get('tx_id')))
    bpy.types.Scene.tegnexo_outfit_preset=bpy.props.StringProperty(name='Preset Name')
def unregister():
    del bpy.types.Scene.tegnexo_outfit_preset; del bpy.types.Scene.tegnexo_outfit_root
    bpy.utils.unregister_class(TEGNEXO_PT_outfits); bpy.utils.unregister_class(TEGNEXO_OT_outfit)
