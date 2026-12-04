"""Conservative XXMI material discovery; unknown packed maps remain unconnected."""
import re
from pathlib import Path
ROLES={'diffuse':'base','basecolor':'base','albedo':'base','normalmap':'normal','normal':'normal','lightmap':'light','light':'light','materialmap':'packed','material':'packed','glow':'emission','emission':'emission','emissive':'emission','alpha':'alpha','opacity':'alpha'}
def role(name):
    return next((ROLES[k] for k in sorted(ROLES,key=len,reverse=True) if name.lower().endswith(k)),None)
def discover(sections,resources,index):
    found={}; warnings=[]; ambiguous=set()
    for lines in sections.values():
        if not any(re.fullmatch(r'ib\s*=\s*'+re.escape(index),l.split(';')[0].strip(),re.I) for l in lines): continue
        for line in lines:
            m=re.match(r'^([^=]+)=\s*(?:ref\s+)?(resource\w+)\s*$',line.split(';')[0].strip(),re.I)
            if not m: continue
            lhs,ref=m.groups(); ref=ref.lower(); r=role(lhs.strip().split('\\')[-1])
            if not r and lhs.strip().lower().startswith('ps-t'): r=role(ref)
            if not r: continue
            filename=resources.get(ref,{}).get('filename')
            if not filename: warnings.append('Unresolved texture: '+ref); continue
            if r in found and found[r]!=filename: ambiguous.add(r)
            found[r]=filename
    for r in ambiguous: found.pop(r,None); warnings.append('Ambiguous '+r+' references: '+index)
    if 'base' not in found and 'base' not in ambiguous:
        candidates={v['filename'] for k,v in resources.items() if role(k)=='base' and 'filename' in v}
        if len(candidates)==1: found['base']=candidates.pop(); warnings.append('Global diffuse fallback: '+index)
        else: warnings.append('No unique diffuse: '+index)
    return found,warnings

def build(root,maps,options,cache,warnings):
    import bpy
    key=(str(root.resolve()),tuple(sorted(maps.items())),options.textures,options.normal_maps,options.light_maps,options.transparency,options.emission_maps,options.pack_textures)
    if options.reuse_materials and key in cache: return cache[key]
    mat=bpy.data.materials.new(root.name+' | '+Path(maps.get('base','Untextured')).stem); mat.use_nodes=True
    nodes=mat.node_tree.nodes; links=mat.node_tree.links; bs=nodes.get('Principled BSDF'); bs.location=(300,100); nodes.get('Material Output').location=(650,100)
    if options.textures:
        for i,(r,filename) in enumerate(sorted(maps.items())):
            if r=='normal' and not options.normal_maps or r in ('light','packed') and not options.light_maps or r=='emission' and not options.emission_maps or r=='alpha' and not options.transparency: continue
            try:
                path=(root/filename.replace('\\','/')).resolve()
                if not path.is_relative_to(root.resolve()): raise ValueError('Texture outside mod directory')
                image=bpy.data.images.load(str(path),check_existing=True)
                space='sRGB' if r in ('base','emission') else 'Non-Color'
                if image.colorspace_settings.name!=space:
                    if image.users: image=image.copy()
                    image.colorspace_settings.name=space
                if options.pack_textures and not image.packed_file: image.pack()
                node=nodes.new('ShaderNodeTexImage'); node.image=image; node.label=r.upper()+(' (unmapped)' if r in ('light','packed') else ''); node.location=(-650,100-i*320)
                if r=='base':
                    links.new(node.outputs['Color'],bs.inputs['Base Color'])
                    if options.transparency and 'alpha' not in maps: links.new(node.outputs['Alpha'],bs.inputs['Alpha'])
                elif r=='normal':
                    normal=nodes.new('ShaderNodeNormalMap'); normal.location=(-120,100-i*320); links.new(node.outputs['Color'],normal.inputs['Color']); links.new(normal.outputs['Normal'],bs.inputs['Normal'])
                elif r=='alpha': links.new(node.outputs['Color'],bs.inputs['Alpha'])
                elif r=='emission': links.new(node.outputs['Color'],bs.inputs['Emission Color']); bs.inputs['Emission Strength'].default_value=1.0
            except Exception as e: warnings.append(f'{r}: {filename}: {e}')
    cache[key]=mat
    return mat
