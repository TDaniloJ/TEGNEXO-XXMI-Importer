"""Non-destructive mesh diagnostics and explicitly selected repair operations."""
import bpy, bmesh, json
from mathutils.kdtree import KDTree
from . import outfits

REPORT='TEGNEXO Mesh Recovery Report'

def stats(mesh, tolerance):
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        tree=KDTree(len(bm.verts)); bm.verts.ensure_lookup_table()
        for i,v in enumerate(bm.verts): tree.insert(v.co,i)
        tree.balance()
        duplicates=sum(1 for i,v in enumerate(bm.verts) if any(j<i for _,j,_ in tree.find_range(v.co,tolerance)))
        unseen=set(bm.verts); islands=0
        while unseen:
            islands+=1; stack=[unseen.pop()]
            while stack:
                for e in stack.pop().link_edges:
                    for v in e.verts:
                        if v in unseen: unseen.remove(v); stack.append(v)
        return dict(vertices=len(bm.verts),faces=len(bm.faces),boundary_edges=sum(e.is_boundary for e in bm.edges),nonmanifold_edges=sum(not e.is_manifold and not e.is_boundary for e in bm.edges),near_duplicate_vertices=duplicates,degenerate_faces=sum(f.calc_area()<=tolerance*tolerance for f in bm.faces),islands=islands,material_boundary_edges=sum(len(e.link_faces)==2 and e.link_faces[0].material_index!=e.link_faces[1].material_index for e in bm.edges))
    finally: bm.free()

def report(data):
    t=bpy.data.texts.get(REPORT) or bpy.data.texts.new(REPORT); t.clear(); t.write(json.dumps(data,indent=2,ensure_ascii=False))

def working_copy(context, source):
    if source.mode!='OBJECT': raise ValueError('Switch to Object Mode first')
    if source.data.shape_keys: raise ValueError('Shape keys require manual recovery')
    c=bpy.data.collections.get('TEGNEXO Recovery Copies')
    if c is None: c=bpy.data.collections.new('TEGNEXO Recovery Copies')
    if c.name not in context.scene.collection.children: context.scene.collection.children.link(c)
    o=source.copy(); o.data=source.data.copy(); o.name=source.name+' - Recovery'; c.objects.link(o)
    for k in list(o.keys()):
        if k.startswith('tx_'): del o[k]
    o['recovery_source']=source.name; o.hide_viewport=False; o.hide_render=False
    context.view_layer.update(); o.hide_set(False); return o

class TEGNEXO_OT_recovery(bpy.types.Operator):
    bl_idname='tegnexo.recovery_action'; bl_label='Mesh Recovery'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty()
    def execute(self,context):
        try:
            self.run(context)
        except Exception as e:
            self.report({'ERROR'},str(e)); return {'CANCELLED'}
        self.report({'INFO'},'Completed; see '+REPORT); return {'FINISHED'}
    def run(self,context):
        sc=context.scene; src=sc.tegnexo_recovery_source; ref=sc.tegnexo_recovery_reference; tol=sc.tegnexo_recovery_tolerance
        if self.action=='analyze':
            root=outfits.active(context); obs=[o for o in outfits.objects(root) if o.type=='MESH'] if root else ([src] if src else [])
            if not obs: raise ValueError('Select a character or source mesh')
            if any(o.mode!='OBJECT' for o in obs): raise ValueError('Switch to Object Mode')
            report({o.name:stats(o.data,tol) for o in obs}); return
        if not src or src.type!='MESH' or src.mode!='OBJECT': raise ValueError('Select source mesh in Object Mode')
        if self.action=='compare':
            if not ref or ref==src or ref.mode!='OBJECT': raise ValueError('Select a different reference mesh in Object Mode')
            tree=KDTree(len(ref.data.vertices))
            for v in ref.data.vertices: tree.insert(ref.matrix_world@v.co,v.index)
            tree.balance()
            matched=sum(bool(tree.find_range(src.matrix_world@v.co,tol)) for v in src.data.vertices)
            report({'source':src.name,'reference':ref.name,'source_vertices_near_reference':matched,'source_vertices':len(src.data.vertices),'reference_vertices':len(ref.data.vertices),'note':'Proximity only; not proof of matching topology or missing anatomy'}); return
        if self.action=='copy':
            o=working_copy(context,src); report({'copy':o.name,'source':src.name}); return
        if self.action=='reference':
            if not ref or ref==src or ref.mode!='OBJECT': raise ValueError('Select a different reference mesh')
            o=working_copy(context,ref); report({'copy':o.name,'source':ref.name,'note':'Reference copied intact; manual alignment and region selection required'}); return
        if self.action not in {'repair','seams'}: raise ValueError('Unknown action')
        o=working_copy(context,src); bm=bmesh.new()
        try:
            bm.from_mesh(o.data)
            if self.action=='repair':
                edges=[e for e in bm.edges if e.select and e.is_boundary]
                if not edges: raise ValueError('Select boundary edges in Edit Mode, then return to Object Mode')
                result=bmesh.ops.holes_fill(bm,edges=edges,sides=sc.tegnexo_recovery_max_sides)
                if not result.get('faces'): raise ValueError('No eligible closed boundary filled')
                bmesh.ops.recalc_face_normals(bm,faces=result['faces'])
                note='New faces need manual UV and material review'
            else:
                for f in bm.faces: f.select_set(False)
                for e in bm.edges: e.select_set(False)
                for v in bm.verts: v.select_set(False)
                for e in bm.edges:
                    if len(e.link_faces)==2 and e.link_faces[0].material_index!=e.link_faces[1].material_index: e.select_set(True)
                note='Material boundaries selected; not necessarily clothing seams'
            bm.to_mesh(o.data); o.data.update(); report({'copy':o.name,'note':note,'stats':stats(o.data,tol)})
        except Exception:
            data=o.data; bpy.data.objects.remove(o,do_unlink=True)
            if not data.users: bpy.data.meshes.remove(data)
            raise
        finally: bm.free()

class TEGNEXO_PT_recovery(bpy.types.Panel):
    bl_label='Mesh Recovery'; bl_idname='TEGNEXO_PT_recovery'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; sc=context.scene
        for p in ('tegnexo_outfit_root','tegnexo_recovery_source','tegnexo_recovery_reference','tegnexo_recovery_tolerance','tegnexo_recovery_max_sides'): l.prop(sc,p)
        for a,n in [('analyze','Analyze Meshes'),('compare','Compare Source / Reference'),('copy','Create Working Copy'),('reference','Copy Reference Variant'),('seams','Highlight Material Boundaries'),('repair','Fill Selected Boundary (Copy)')]: l.operator('tegnexo.recovery_action',text=n).action=a
        l.label(text='Original meshes preserved'); l.label(text='Report: Text Editor / '+REPORT)

classes=(TEGNEXO_OT_recovery,TEGNEXO_PT_recovery)
def register():
    for c in classes: bpy.utils.register_class(c)
    for p,n in [('source','Source Mesh'),('reference','Reference Mesh')]: setattr(bpy.types.Scene,'tegnexo_recovery_'+p,bpy.props.PointerProperty(name=n,type=bpy.types.Object,poll=lambda self,o:o.type=='MESH'))
    bpy.types.Scene.tegnexo_recovery_tolerance=bpy.props.FloatProperty(name='Tolerance',default=0.00001,min=0.0000001)
    bpy.types.Scene.tegnexo_recovery_max_sides=bpy.props.IntProperty(name='Maximum Hole Sides',default=8,min=3,max=64)
def unregister():
    for p in ('source','reference','tolerance','max_sides'): delattr(bpy.types.Scene,'tegnexo_recovery_'+p)
    for c in reversed(classes): bpy.utils.unregister_class(c)
