"""Game labels are user metadata, not proof of binary compatibility."""
PROFILES=(('AUTO','Auto / layout only','Detect supported buffer layout; game remains unknown'),('ZZZ','Zenless Zone Zero','Existing split-buffer importer'),('GI','Genshin Impact','Experimental: supported split layout only'),('HSR','Honkai: Star Rail','Experimental: supported split layout only'),('WW','Wuthering Waves','Experimental: supported split layout only'),('HI3','Honkai Impact 3rd','Experimental: supported split layout only'),('OTHER','Other XXMI game','Supported split layout only'))
LAYOUTS={'split_40_20_32':{'position':40,'texcoord':20,'blend':32,'position_fmt':'<10f','texcoord_fmt':'<4B8e','blend_fmt':'<4f4I'}}
def detect_layout(position,texcoord,blend):
    for name,layout in LAYOUTS.items():
        if tuple(str(layout[k]) for k in ('position','texcoord','blend')) == (position.get('stride'),texcoord.get('stride'),blend.get('stride')):
            return name
    return None

def profile_label(key):
    return next((label for code,label,_ in PROFILES if code==key),'Unknown')
