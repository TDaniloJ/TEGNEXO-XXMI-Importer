"""Game labels are user metadata, not proof of binary compatibility."""
PROFILES=(('AUTO','Auto / layout only','Detect supported buffer layout; game remains unknown'),('ZZZ','Zenless Zone Zero','Existing split-buffer importer'),('GI','Genshin Impact','Experimental: supported split layout only'),('HSR','Honkai: Star Rail','Experimental: supported split layout only'),('WW','Wuthering Waves','Experimental: supported split layout only'),('HI3','Honkai Impact 3rd','Experimental: supported split layout only'),('OTHER','Other XXMI game','Supported split layout only'))
LAYOUTS={'split_40_20_32':{'position':40,'texcoord':20,'blend':32,'position_fmt':'<10f','texcoord_fmt':'<4B8e','blend_fmt':'<4f4I'}}
for stride, fmt in ((8,'<4B2e'),(12,'<4B2f'),(24,'<4B10e'),(28,'<4B12e')):
    LAYOUTS[f'split_40_{stride}_32'] = dict(LAYOUTS['split_40_20_32'],texcoord=stride,texcoord_fmt=fmt)
LAYOUTS['compact_12_16_8']={'position':12,'texcoord':16,'blend':8,'position_fmt':'<3f','texcoord_fmt':'<8e','blend_fmt':'<8B'}
def detect_layout(position,texcoord,blend):
    for name,layout in LAYOUTS.items():
        if tuple(str(layout[k]) for k in ('position','texcoord','blend')) == (position.get('stride'),texcoord.get('stride'),blend.get('stride')):
            return name
    return None

def profile_label(key):
    return next((label for code,label,_ in PROFILES if code==key),'Unknown')
