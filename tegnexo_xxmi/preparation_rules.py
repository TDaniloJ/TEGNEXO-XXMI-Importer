"""Conservative name-based suggestions; no automatic bone renaming."""
import re
import unicodedata

def tokens(name):
    name=re.sub(r'([a-z])([A-Z])',r'\1 \2',name)
    return re.findall(r'[a-z]+',unicodedata.normalize('NFKD',name).lower())

ROLE_WORDS={'BODY':{'body','skin','torso','corpo'},'FACE':{'face','head','rosto'},'HAIR':{'hair','cabelo'},'EYES':{'eye','eyes','iris','olhos'},'OUTFIT':{'outfit','cloth','clothes','dress','shirt','pants','skirt','shoe','shoes','costume'},'ACCESSORY':{'accessory','accessories','earring','necklace','hat','ribbon'}}

def suggest_role(name,materials=()):
    def matches(value):
        t=set(tokens(value)); return {r for r,words in ROLE_WORDS.items() if t & words or (r=='FACE' and '脸' in value) or (r=='HAIR' and '头发' in value)}
    found=matches(name)
    if not found: found=set().union(*(matches(m) for m in materials))
    return next(iter(found)) if len(found)==1 else 'OTHER'

ALIASES={'Hips':('hips','pelvis'),'Spine':('spine',),'Chest':('chest','spine1'),'UpperChest':('upperchest','spine2'),'Neck':('neck',),'Head':('head',)}
for side,short in [('Left','l'),('Right','r')]:
    for role,words in {'UpperArm':('upperarm','arm'),'LowerArm':('lowerarm','forearm'),'Hand':('hand',),'UpperLeg':('upperleg','thigh'),'LowerLeg':('lowerleg','calf','shin'),'Foot':('foot',),'Shoulder':('shoulder','clavicle'),'Toes':('toe','toes')}.items():
        ALIASES[side+role]=tuple(v for w in words for v in (side.lower()+w,w+side.lower(),short+w,w+short))

def bone_suggestions(names):
    def norm(n): return re.sub('[^a-z0-9]','',n.lower().removeprefix('mixamorig:'))
    return {role:[n for n in names if norm(n) in aliases] for role,aliases in ALIASES.items()}
