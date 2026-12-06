"""Conservative local seam optimization on a disposable BMesh."""
import math
from mathutils.bvhtree import BVHTree

def score(points):
    a,b,c=points
    den=(a-b).length_squared+(b-c).length_squared+(c-a).length_squared
    return 2*math.sqrt(3)*(b-a).cross(c-a).length/den if den else 0

def optimize(bm,o,seed,s):
    bm.verts.index_update(); bm.normal_update()
    mat=o.matrix_world; inv=mat.inverted(); orig={v:mat@v.co for v in bm.verts}
    region=set(seed)
    for _ in range(s.tx_restore_rings): region |= {e.other_vert(v) for v in region for e in v.link_edges}
    faces={f for v in region for f in v.link_faces}; uv=list(bm.loops.layers.uv.values())
    def protected(e):
        if not e.is_manifold or e.seam or not e.smooth: return True
        f,g=e.link_faces
        if f.material_index!=g.material_index or f.normal.dot(g.normal)<.8660254: return True
        for layer in uv:
            for v in e.verts:
                a=next(l[layer].uv for l in f.loops if l.vert==v); b=next(l[layer].uv for l in g.loops if l.vert==v)
                if (a-b).length>1e-6: return True
        return False
    locked={v for v in region if not v.is_manifold or any(protected(e) for e in v.link_edges)}
    movable=region-locked
    tree=BVHTree.FromPolygons([orig[v] for v in bm.verts],[[v.index for v in f.verts] for f in faces],all_triangles=False)
    def q(f): return score([mat@v.co for v in f.verts]) if len(f.verts)==3 else None
    def metric():
        qs=[q(f) for f in faces if f.is_valid and len(f.verts)==3]; return {'triangles':len(qs),'thin':sum(x<.15 for x in qs),'minimum':min(qs,default=0),'mean':sum(qs)/max(1,len(qs))}
    before=metric(); moves=0; flips=0
    for _ in range(s.tx_restore_iterations):
        for v in sorted(movable,key=lambda v:v.index):
            fs=list(v.link_faces)
            if not fs or any(len(f.verts)!=3 for f in fs): continue
            old=v.co.copy(); oldq=[q(f) for f in fs]; normals=[f.normal.copy() for f in fs]
            ns=[e.other_vert(v) for e in v.link_edges]; p=mat@old; delta=sum((mat@n.co-p for n in ns),p*0)/len(ns)
            candidate=p+delta*s.tx_restore_strength
            loc,_,_,_=tree.find_nearest(candidate)
            if loc is None or (loc-orig[v]).length>s.tx_restore_limit: continue
            v.co=inv@loc
            for f in fs: f.normal_update()
            newq=[q(f) for f in fs]
            if min(newq)+1e-8<min(oldq) or sum(newq)<=sum(oldq)+1e-8 or any(f.normal.dot(n)<.8 for f,n in zip(fs,normals)):
                v.co=old
                for f in fs: f.normal_update()
            else: moves+=1
        bm.normal_update()
    # Rotate only continuous, coplanar-ish, untextured edges. UV-bearing meshes
    # retain their face-corner interpolation rather than risk changing textures.
    if s.tx_restore_flip and not uv:
        import bmesh
        for e in list(bm.edges):
            if not e.is_valid or protected(e) or not all(v in movable for v in e.verts) or all(v in seed for v in e.verts): continue
            f,g=e.link_faces
            if len(f.verts)!=3 or len(g.verts)!=3 or f.normal.dot(g.normal)<.9999: continue
            a,b=e.verts; c=next(v for v in f.verts if v not in e.verts); d=next(v for v in g.verts if v not in e.verts)
            if c==d or bm.edges.get((c,d)) or c not in region or d not in region: continue
            # Convex quadrilateral check in local plane.
            n=f.normal; ab=b.co-a.co; cd=d.co-c.co
            if ab.cross(c.co-a.co).dot(n)*ab.cross(d.co-a.co).dot(n)>=0 or cd.cross(a.co-c.co).dot(n)*cd.cross(b.co-c.co).dot(n)>=0: continue
            old=[q(f),q(g)]; new=[score([mat@c.co,mat@d.co,mat@v.co]) for v in (a,b)]
            if min(new)<=min(old)+1e-6 or sum(new)<sum(old): continue
            rotated=bmesh.utils.edge_rotate(e,False)
            if rotated: faces.update(rotated.link_faces); flips+=1
    bm.normal_update(); after=metric()
    if after['thin']>before['thin'] or after['minimum']+1e-7<before['minimum'] or after['mean']+1e-7<before['mean']: raise ValueError('Optimization rejected: quality decreased')
    return {'before_quality':before,'after_quality':after,'accepted_moves':moves,'rotated_edges':flips,'protected_vertices':len(locked),'region_vertices':len(region),'uv_rotation_blocked':bool(uv),'maximum_displacement_world':max(((mat@v.co-orig[v]).length for v in region),default=0)}
