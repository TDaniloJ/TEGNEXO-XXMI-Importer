"""Non-destructive restoration tools. All geometry edits operate on copies."""
import bpy, bmesh, json, math
from mathutils.bvhtree import BVHTree
from .boundaries import copy_obj, remove
from .weights import normalized
MARK='tx_weld_seam'
REPORT='TEGNEXO Restoration Report'
def report(data):
    t=bpy.data.texts.get(REPORT) or bpy.data.texts.new(REPORT); t.clear(); t.write(json.dumps(data,indent=2))
def mesh(o):
    if not o or o.type!='MESH' or o.mode!='OBJECT': raise ValueError('Choose a mesh in Object Mode')
    return o
def seam(bm):
    layer=bm.verts.layers.int.get(MARK)
    return [v for v in bm.verts if v[layer]] if layer else [v for v in bm.verts if v.select]
def quality(f):
    lengths=sum(e.calc_length()**2 for e in f.edges)
    return 4*math.sqrt(3)*f.calc_area()/lengths if lengths and len(f.verts)==3 else None
def stats(bm,vs):
    fs=set(f for v in vs for f in v.link_faces); es=set(e for v in vs for e in v.link_edges)
    qs=[q for f in fs if (q:=quality(f)) is not None]
    return dict(vertices=len(vs),faces=len(fs),thin_triangles=sum(q<.15 for q in qs),minimum_triangle_quality=min(qs,default=None),open_edges=sum(e.is_boundary for e in es),nonmanifold_edges=sum(not e.is_manifold and not e.is_boundary for e in es),degenerate_faces=sum(f.calc_area()<=1e-15 for f in fs),isolated_vertices=sum(not v.link_edges for v in vs))
def reference_tree(o):
    o.data.calc_loop_triangles(); tris=list(o.data.loop_triangles)
    if not tris: raise ValueError('Reference has no triangles')
    pts=[o.matrix_world@v.co for v in o.data.vertices]
    return BVHTree.FromPolygons(pts,[tuple(t.vertices) for t in tris],all_triangles=True),pts,tris
def bary(p,a,b,c):
    u=b-a; v=c-a; w=p-a; d=u.dot(u)*v.dot(v)-u.dot(v)**2
    if abs(d)<1e-30: raise ValueError('Degenerate reference triangle')
    y=(v.dot(v)*w.dot(u)-u.dot(v)*w.dot(v))/d; z=(u.dot(u)*w.dot(v)-u.dot(v)*w.dot(u))/d
    vals=[max(0,1-y-z),max(0,y),max(0,z)]; return [x/sum(vals) for x in vals]
def nearest(tree,pts,tris,p,limit):
    loc,n,i,d=tree.find_nearest(p,limit)
    if i is None: return None
    tri=tris[i]; return tri,bary(loc,*[pts[j] for j in tri.vertices])
class TEGNEXO_OT_restore(bpy.types.Operator):
    bl_idname='tegnexo.restore_mesh'; bl_label='Restore Mesh'; bl_options={'REGISTER','UNDO'}
    action:bpy.props.StringProperty()
    def execute(self,context):
        s=context.scene; c=None; bm=None
        try:
            o=mesh(context.active_object); a=self.action
            if a in {'analyze','validate','select','relax','normals','repair','optimize'}:
                bm=bmesh.new(); bm.from_mesh(o.data); vs=seam(bm) if a not in {'validate','repair'} else list(bm.verts)
                if not vs: raise ValueError('No marked seam; select seam vertices manually in Edit Mode first')
                data=stats(bm,vs)
                if a=='validate':
                    sums=[sum(g.weight for g in v.groups) for v in o.data.vertices]; data.update(uv_layers=len(o.data.uv_layers),empty_material_slots=sum(m is None for m in o.data.materials),material_slots=len(o.data.materials),unweighted=sum(x<=1e-6 for x in sums),nonunit_weights=sum(x>1e-6 and abs(x-1)>1e-4 for x in sums),armature_modifiers=[m.object.name if m.object else None for m in o.modifiers if m.type=='ARMATURE'])
                elif a=='select':
                    for f in bm.faces: f.select_set(False)
                    for e in bm.edges: e.select_set(False)
                    for v in bm.verts: v.select_set(v in vs)
                    bm.to_mesh(o.data); o.data.update()
                elif a in {'relax','normals','repair','optimize'}:
                    if o.data.shape_keys or o.modifiers: raise ValueError('Use unrigged working mesh without shape keys or modifiers')
                    c=copy_obj(context,o)
                    if a=='optimize':
                        from .seam_opt import optimize
                        result=optimize(bm,o,vs,s)
                    elif a=='relax':
                        movable=[v for v in vs if v.is_manifold and not v.is_boundary]; bm.normal_update(); original={v:v.co.copy() for v in movable}; mat=o.matrix_world; inv=mat.inverted()
                        for _ in range(s.tx_restore_iterations):
                            bm.normal_update(); updates={}
                            for v in movable:
                                ns=[e.other_vert(v) for e in v.link_edges]; delta=sum((n.co-v.co for n in ns),v.co*0)/len(ns); delta-=v.normal*delta.dot(v.normal); p=v.co+delta*s.tx_restore_strength; shift=mat@p-mat@original[v]
                                if shift.length>s.tx_restore_limit: p=inv@(mat@original[v]+shift.normalized()*s.tx_restore_limit)
                                updates[v]=p
                            for v,p in updates.items(): v.co=p
                        if stats(bm,vs)['degenerate_faces']>data['degenerate_faces']: raise ValueError('Relax introduced degenerate faces')
                    elif a=='normals':
                        for f in {f for v in vs for f in v.link_faces}: f.smooth=True
                    else: bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
                    data={'before':data,'after':stats(bm,vs),'copy':c.name};
                    if a=='optimize': data.update(result)
                    bm.to_mesh(c.data); c.data.update()
                report(data)
            elif a=='materials':
                c=copy_obj(context,o); slots=list(c.data.materials); unique=[]; mapping={}
                if any(m is None for m in slots): raise ValueError("Fill empty material slots before cleanup")
                for i,m in enumerate(slots):
                    if m not in unique: unique.append(m)
                    mapping[i]=unique.index(m)
                indices=[mapping.get(p.material_index,0) for p in c.data.polygons]; c.data.materials.clear()
                for m in unique: c.data.materials.append(m)
                for p,i in zip(c.data.polygons,indices): p.material_index=i
                report({'copy':c.name,'removed_duplicate_slots':len(slots)-len(unique)})
            elif a=='textures':
                images=set(); missing=[]
                for m in o.data.materials:
                    if m and m.use_nodes:
                        for n in m.node_tree.nodes:
                            if n.type=='TEX_IMAGE':
                                if n.image: images.add(n.image)
                                else: missing.append(m.name+': empty image node')
                import os
                for im in images:
                    if im.source=='FILE' and not im.packed_file and not os.path.isfile(bpy.path.abspath(im.filepath,library=im.library)): missing.append(im.name)
                report({'images':sorted(i.name for i in images),'missing':missing,'uv_layers':[u.name for u in o.data.uv_layers]})
            elif a in {'uv','weights'}:
                ref=mesh(s.tx_restore_reference)
                if ref==o: raise ValueError('Choose a distinct reference mesh')
                if a=='uv' and not ref.data.uv_layers.active: raise ValueError('Reference has no active UV map')
                if a=='weights' and not ref.vertex_groups: raise ValueError('Reference has no vertex groups')
                tree,pts,tris=reference_tree(ref); c=copy_obj(context,o); hits=0; misses=0
                if a=='uv':
                    src=ref.data.uv_layers.active; dst=c.data.uv_layers.new(name='TEGNEXO Recovered UV',do_init=True)
                    for loop in c.data.loops:
                        hit=nearest(tree,pts,tris,c.matrix_world@c.data.vertices[loop.vertex_index].co,s.tx_restore_limit)
                        if not hit: misses+=1; continue
                        tri,w=hit; dst.data[loop.index].uv=sum((src.data[j].uv*w[k] for k,j in enumerate(tri.loops)),src.data[tri.loops[0]].uv*0); hits+=1
                else:
                    for v in c.data.vertices:
                        hit=nearest(tree,pts,tris,c.matrix_world@v.co,s.tx_restore_limit)
                        if not hit: misses+=1; continue
                        tri,w=hit; row={}
                        for k,j in enumerate(tri.vertices):
                            for g in ref.data.vertices[j].groups:
                                name=ref.vertex_groups[g.group].name; row[name]=row.get(name,0)+g.weight*w[k]
                        vals=normalized(row.items())
                        if not vals: misses+=1; continue
                        for g in list(v.groups): c.vertex_groups[g.group].remove([v.index])
                        for name,weight in vals: (c.vertex_groups.get(name) or c.vertex_groups.new(name=name)).add([v.index],weight,'REPLACE')
                        hits+=1
                report({'copy':c.name,'transferred':hits,'unmatched':misses,'note':'Nearest surface transfer; inspect UV islands or bone mapping manually'})
            elif a=='normalize':
                c=copy_obj(context,o)
                for v in c.data.vertices:
                    for name,w in normalized([(c.vertex_groups[g.group].name,g.weight) for g in v.groups]): c.vertex_groups[name].add([v.index],w,'REPLACE')
                report({'copy':c.name})
            elif a=='armature':
                rig=s.tx_restore_armature
                if not rig or rig.type!='ARMATURE': raise ValueError('Choose an armature')
                if not any(g.name in rig.data.bones for g in o.vertex_groups): raise ValueError('No matching bone groups')
                c=copy_obj(context,o); m=next((m for m in c.modifiers if m.type=='ARMATURE'),None) or c.modifiers.new('TEGNEXO Armature','ARMATURE'); m.object=rig
                report({'copy':c.name,'armature':rig.name,'unmatched_groups':[g.name for g in c.vertex_groups if g.name not in rig.data.bones]})
            else: raise ValueError('Unknown action')
            if c:
                bpy.ops.object.select_all(action='DESELECT'); c.hide_set(False); c.select_set(True); context.view_layer.objects.active=c
            self.report({'INFO'},'See '+REPORT+' in Text Editor'); return {'FINISHED'}
        except Exception as e:
            if c: remove(c)
            self.report({'ERROR'},str(e)); return {'CANCELLED'}
        finally:
            if bm: bm.free()
class PanelBase:
    bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='TEGNEXO'; bl_options={'DEFAULT_CLOSED'}
    def buttons(self,l,items):
        for a,n in items: l.operator('tegnexo.restore_mesh',text=n).action=a
class TEGNEXO_PT_seam(PanelBase,bpy.types.Panel):
    bl_label='Seam Optimization'; bl_idname='TEGNEXO_PT_seam'
    def draw(self,context):
        l=self.layout; s=context.scene; l.label(text='Active mesh / marked seam or selection')
        for p in ('strength','iterations','limit','rings','flip'): l.prop(s,'tx_restore_'+p)
        self.buttons(l,[('select','Select Welded Seam'),('analyze','Analyze Seam'),('relax','Adaptive Relax (Copy)'),('normals','Smooth Seam Shading (Copy)'),('optimize','Smart Optimize Seam (Copy)')])
class TEGNEXO_PT_uvrestore(PanelBase,bpy.types.Panel):
    bl_label='UV & Material Recovery'; bl_idname='TEGNEXO_PT_uvrestore'
    def draw(self,context):
        l=self.layout; s=context.scene; l.prop(s,'tx_restore_reference'); l.prop(s,'tx_restore_limit'); self.buttons(l,[('textures','Texture & UV Diagnostics'),('uv','Transfer UV (Copy)'),('materials','Clean Material Slots (Copy)')])
class TEGNEXO_PT_weightrestore(PanelBase,bpy.types.Panel):
    bl_label='Weight Recovery'; bl_idname='TEGNEXO_PT_weightrestore'
    def draw(self,context):
        l=self.layout; s=context.scene; l.prop(s,'tx_restore_reference'); l.prop(s,'tx_restore_limit'); l.prop(s,'tx_restore_armature'); self.buttons(l,[('weights','Transfer Weights (Copy)'),('normalize','Normalize Weights (Copy)'),('armature','Restore Armature (Copy)')])
class TEGNEXO_PT_validation(PanelBase,bpy.types.Panel):
    bl_label='Character Validation'; bl_idname='TEGNEXO_PT_validation'
    def draw(self,context):
        self.buttons(self.layout,[('validate','Analyze Active Mesh'),('repair','Recalculate Normals (Copy)')]); self.layout.label(text='Text Editor / '+REPORT)
classes=(TEGNEXO_OT_restore,TEGNEXO_PT_seam,TEGNEXO_PT_uvrestore,TEGNEXO_PT_weightrestore,TEGNEXO_PT_validation)
def register():
    for c in classes: bpy.utils.register_class(c)
    s=bpy.types.Scene; s.tx_restore_reference=bpy.props.PointerProperty(name='Reference Mesh',type=bpy.types.Object,poll=lambda self,o:o.type=='MESH'); s.tx_restore_armature=bpy.props.PointerProperty(name='Armature',type=bpy.types.Object,poll=lambda self,o:o.type=='ARMATURE'); s.tx_restore_strength=bpy.props.FloatProperty(name='Relax Strength',default=.2,min=0,max=1); s.tx_restore_iterations=bpy.props.IntProperty(name='Iterations',default=3,min=1,max=20); s.tx_restore_limit=bpy.props.FloatProperty(name='Maximum Distance (world)',default=.005,min=1e-8,precision=6)
    s.tx_restore_rings=bpy.props.IntProperty(name='Neighborhood Rings',default=2,min=0,max=5)
    s.tx_restore_flip=bpy.props.BoolProperty(name='Optimize Triangles (no UVs)',default=True)
def unregister():
    for p in ('reference','armature','strength','iterations','limit','rings','flip'): delattr(bpy.types.Scene,'tx_restore_'+p)
    for c in reversed(classes): bpy.utils.unregister_class(c)
