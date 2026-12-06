import bpy, bmesh, json
from .boundary_math import chain, match, strip, weld_plan
from bisect import bisect_right
from mathutils import Vector
REPORT='TEGNEXO Boundary Report'

def report(data):
    t=bpy.data.texts.get(REPORT) or bpy.data.texts.new(REPORT); t.clear(); t.write(json.dumps(data,indent=2,ensure_ascii=False))

def selected(o):
    bm=bmesh.new()
    try:
        bm.from_mesh(o.data); bm.verts.index_update()
        es=[e for e in bm.edges if e.select]
        if any(not e.is_boundary for e in es): raise ValueError('Selection contains non-boundary edges')
        return chain([(e.verts[0].index,e.verts[1].index) for e in es])
    finally: bm.free()

def check(o):
    if not o or o.type!='MESH' or o.mode!='OBJECT': raise ValueError('Choose meshes in Object Mode')
    if o.data.shape_keys or o.modifiers: raise ValueError('Working meshes must have no shape keys or modifiers; prepare copies first')

def copy_obj(context,o):
    c=o.copy(); c.data=o.data.copy(); c.name=o.name+' Boundary Copy'; context.collection.objects.link(c); c.matrix_world=o.matrix_world.copy(); return c

def remove(o):
    m=o.data; bpy.data.objects.remove(o,do_unlink=True)
    if not m.users: bpy.data.meshes.remove(m)

class TEGNEXO_OT_boundary(bpy.types.Operator):
    bl_idname='tegnexo.boundary_action'; bl_label='Boundary action'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty()
    def execute(self,context):
        sc=context.scene; a=sc.tx_boundary_a; b=sc.tx_boundary_b; copies=[]
        try:
            if self.action=='prepare':
                for o in (a,b):
                    if not o or o.type!='MESH' or o.mode!='OBJECT': raise ValueError('Choose two meshes in Object Mode')
                if a==b: raise ValueError('Choose distinct meshes')
                for o in (a,b):
                    c=copy_obj(context,o); copies.append(c); world=c.matrix_world.copy()
                    c.parent=None; c.matrix_world=world
                    c.modifiers.clear()
                    if c.data.shape_keys: c.shape_key_clear()
                    c.vertex_groups.clear()
                sc.tx_boundary_a,sc.tx_boundary_b=copies
                report({'prepared':[c.name for c in copies],'note':'Base geometry only; modifiers, shape keys and weights removed from copies, originals unchanged'})
                return {'FINISHED'}
            check(a)
            if self.action=='clean':
                c=copy_obj(context,a); copies.append(c); bm=bmesh.new()
                try:
                    bm.from_mesh(c.data); before=len(bm.verts)
                    # Measure tolerance in world units, including nonuniform scale.
                    mat=c.matrix_world.copy(); inv=mat.inverted()
                    for v in bm.verts: v.co=mat@v.co
                    vs=[v for v in bm.verts if v.select] if sc.tx_boundary_selected else list(bm.verts)
                    bmesh.ops.remove_doubles(bm,verts=vs,dist=sc.tx_boundary_tol)
                    for v in bm.verts: v.co=inv@v.co
                    after=len(bm.verts); bm.to_mesh(c.data); c.data.update()
                finally: bm.free()
                report({'copy':c.name,'removed':before-after}); return {'FINISHED'}
            check(b)
            if a==b: raise ValueError('Choose two distinct objects')
            ia=selected(a); ib=selected(b)
            pa=[tuple(a.matrix_world@a.data.vertices[i].co) for i in ia]; pb=[tuple(b.matrix_world@b.data.vertices[i].co) for i in ib]
            rev,ta,tb,gap=match(pa,pb)
            if rev: ib.reverse(); pb.reverse()
            info={'source':a.name,'target':b.name,'vertices':[len(ia),len(ib)],'max_sample_gap_world':gap,'reversed_target':rev,'method':'arc-length monotone triangle strip','note':'Preview is numeric; new UVs and weights require review'}
            if self.action=='analyze': report(info); self.report({'INFO'},f'{len(ia)} / {len(ib)} vertices; gap {gap:.6g}'); return {'FINISHED'}
            if self.action not in {'bridge','weld'}: raise ValueError('Unknown action')
            if gap>sc.tx_boundary_gap: raise ValueError('Gap exceeds maximum; align meshes or adjust limit')
            if a.parent or b.parent or a.vertex_groups or b.vertex_groups: raise ValueError('Bridge currently requires unparented meshes without vertex groups; use unrigged copies')
            if any(o.data.attributes.get('position') is None for o in (a,b)): raise ValueError('Invalid mesh')
            c=copy_obj(context,a); copies.append(c); d=copy_obj(context,b); copies.append(d)
            # Temporary unique point IDs survive Blender join; no index-order assumption.
            key='tx_boundary_temp_id'
            for o,offset in ((c,1),(d,len(a.data.vertices)+1)):
                if o.data.attributes.get(key): raise ValueError('Temporary attribute name conflict')
                attr=o.data.attributes.new(key,'INT','POINT')
                for i,x in enumerate(attr.data): x.value=offset+i
            bpy.ops.object.select_all(action='DESELECT'); c.hide_set(False); d.hide_set(False); c.select_set(True); d.select_set(True); context.view_layer.objects.active=c
            bpy.ops.object.join(); copies=[c]
            attr=c.data.attributes.get(key)
            if not attr: raise ValueError('Join did not preserve point IDs')
            ids={x.value:i for i,x in enumerate(attr.data)}; c.data.attributes.remove(attr)
            bm=bmesh.new()
            try:
                bm.from_mesh(c.data); bm.verts.ensure_lookup_table()
                sides=[[bm.verts[ids[i+1]] for i in ia],[bm.verts[ids[len(a.data.vertices)+1+i]] for i in ib]]
                faces=[]
                uv=bm.loops.layers.uv.active
                def boundary_uv(v):
                    return next((l[uv].uv.copy() for l in v.link_loops),None) if uv else None
                if self.action=='weld':
                    # Split both chains at the union of normalized arc-length knots.
                    plan=weld_plan(ta,tb)
                    if len(plan)>10000: raise ValueError('Too many subdivision knots')
                    from .boundary_math import sample
                    from math import dist
                    paired_gap=max(dist(sample(pa,ta,row[0]),sample(pb,tb,row[1])) for row in plan)
                    if paired_gap>sc.tx_boundary_gap: raise ValueError('Paired gap exceeds maximum')
                    def refine(vs,ts,side):
                        out=[vs[0]]; j=0; prev=ts[0]; cur=vs[0]
                        for row in plan[1:]:
                            t=row[side]; existing=row[side+2]
                            if existing is not None:
                                if existing!=j+1: raise ValueError('Invalid knot order')
                                cur=vs[existing]; j=existing
                            else:
                                edge=bm.edges.get((cur,vs[j+1]))
                                if not edge or not edge.is_boundary: raise ValueError('Boundary split failed')
                                factor=(t-prev)/(ts[j+1]-prev)
                                if not 0<factor<1: raise ValueError('Invalid subdivision factor')
                                _,cur=bmesh.utils.edge_split(edge,cur,factor)
                            out.append(cur); prev=t
                        return out
                    left=refine(sides[0],ta,0); right=refine(sides[1],tb,1)
                    info.update(paired_gap_world=paired_gap, shared_existing_knots=sum(r[2] is not None and r[3] is not None for r in plan), near_coincident_knots=sum(r[0]!=r[1] for r in plan), inserted_source=len(plan)-len(ta), inserted_target=len(plan)-len(tb))
                    for x,y in zip(left,right): x.co=(x.co+y.co)*0.5
                    bmesh.ops.weld_verts(bm,targetmap=dict(zip(right,left)))
                    seam=left
                    if any(not bm.edges.get((x,y)) or not bm.edges.get((x,y)).is_manifold for x,y in zip(seam,seam[1:])): raise ValueError('Weld did not produce manifold seam')
                else:
                    seam=sides[0]+sides[1]
                for tri in (strip(ta,tb) if self.action=='bridge' else []):
                    vs=[sides[s][i] for s,i in tri]; p,q,r=[c.matrix_world@v.co for v in vs]
                    if (q-p).cross(r-p).length<=1e-12: raise ValueError('Degenerate transition; separate overlapping boundaries slightly')
                    coords={v:boundary_uv(v) for v in vs}
                    f=bm.faces.new(vs); faces.append(f)
                    f.smooth=True
                    if sc.tx_boundary_uv and uv:
                        for l in f.loops:
                            co=coords[l.vert]
                            if co is not None: l[uv].uv=co
                if sc.tx_boundary_smooth:
                    # Only move seam vertices; endpoints stay fixed.
                    inner=seam[1:-1] if self.action=='weld' else sides[0][1:-1]+sides[1][1:-1]
                    bmesh.ops.smooth_vert(bm,verts=inner,factor=0.15,use_axis_x=True,use_axis_y=True,use_axis_z=True)
                for v in seam:
                    for f in v.link_faces: f.smooth=True
                if any(f.calc_area()<=1e-15 for v in seam for f in v.link_faces): raise ValueError('Degenerate face near seam')
                info.update(method=self.action, seam_vertices=len(seam), source_materials=[m.name if m else None for m in a.data.materials],target_materials=[m.name if m else None for m in b.data.materials],uv_note='Bridge UVs approximate; weld retains face-corner UVs; inspect texture seams')
                marker=bm.verts.layers.int.get("tx_weld_seam") or bm.verts.layers.int.new("tx_weld_seam")
                for v in bm.verts: v[marker]=0
                for v in seam: v[marker]=1
                bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(c.data); c.data.update()
            finally: bm.free()
            info.update(copy=c.name,new_faces=len(faces)); report(info); self.report({'INFO'},'Transition copy created; review UVs and normals'); return {'FINISHED'}
        except Exception as e:
            for o in copies:
                try: remove(o)
                except ReferenceError: pass
            self.report({'ERROR'},str(e)); return {'CANCELLED'}

class TEGNEXO_PT_boundary(bpy.types.Panel):
    bl_label='Smart Boundary Matching & Welding'; bl_idname='TEGNEXO_PT_boundary'; bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'
    def draw(self,context):
        l=self.layout; s=context.scene
        for p in ('a','b','tol','selected','gap','smooth','uv'): l.prop(s,'tx_boundary_'+p)
        for a,n in [('prepare','Prepare Unrigged Copies'),('clean','Clean Duplicates (Copy)'),('analyze','Analyze Selected Boundaries'),('bridge','Bridge Transition (Copy)'),('weld','Adaptive Weld (Copy)')]: l.operator('tegnexo.boundary_action',text=n).action=a
        l.label(text='Select edges in Edit Mode, then Object Mode'); l.label(text='Open chains only; review UVs manually'); l.label(text='Report: Text Editor / '+REPORT)
classes=(TEGNEXO_OT_boundary,TEGNEXO_PT_boundary)
def register():
    for c in classes: bpy.utils.register_class(c)
    s=bpy.types.Scene
    for p,n in [('a','Source'),('b','Target')]: setattr(s,'tx_boundary_'+p,bpy.props.PointerProperty(name=n,type=bpy.types.Object,poll=lambda self,o:o.type=='MESH'))
    s.tx_boundary_smooth=bpy.props.BoolProperty(name='Local Smoothing',default=False)
    s.tx_boundary_uv=bpy.props.BoolProperty(name='Approximate Bridge UVs',default=True)
    s.tx_boundary_tol=bpy.props.FloatProperty(name='Merge Distance (world)',default=0.00001,min=0.000000001,precision=6)
    s.tx_boundary_selected=bpy.props.BoolProperty(name='Selected Vertices Only',default=True)
    s.tx_boundary_gap=bpy.props.FloatProperty(name='Maximum Gap (world)',default=0.01,min=0.000000001,precision=6)
def unregister():
    for p in ('a','b','tol','selected','gap','smooth','uv'): delattr(bpy.types.Scene,'tx_boundary_'+p)
    for c in reversed(classes): bpy.utils.unregister_class(c)
