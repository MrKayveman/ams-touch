"""Conservative name-based RGB suggestions; no printer access."""
import json
import re
from pathlib import Path
from .catalog import save_catalog

PALETTE = {
    'olive green':'#556B2F', 'sand':'#C2B280', 'bright pink':'#FF69B4',
    'superbright green':'#39FF14', 'super bright green':'#39FF14',
    'true green':'#057748', 'forest green':'#228B22', 'lime green':'#32CD32',
    'light blue':'#ADD8E6', 'dark blue':'#00008B', 'navy blue':'#000080',
    'sky blue':'#87CEEB', 'hot pink':'#FF69B4', 'off white':'#F0F0F0',
    'dark gray':'#555555', 'light gray':'#CCCCCC', 'army green':'#4B5320',
    'black':'#000000', 'white':'#FFFFFF', 'red':'#FF0000', 'green':'#008000',
    'blue':'#0000FF', 'yellow':'#FFFF00', 'orange':'#FFA500', 'purple':'#800080',
    'pink':'#FFC0CB', 'brown':'#8B4513', 'gray':'#808080', 'silver':'#C0C0C0',
    'gold':'#FFD700', 'beige':'#F5F5DC', 'tan':'#D2B48C', 'cyan':'#00FFFF',
    'teal':'#008080', 'magenta':'#FF00FF', 'violet':'#EE82EE', 'navy':'#000080',
    'ivory':'#FFFFF0', 'cream':'#FFFDD0', 'maroon':'#800000', 'olive':'#808000',
    'bronze':'#CD7F32', 'copper':'#B87333', 'lavender':'#E6E6FA', 'turquoise':'#40E0D0',
}
AMBIGUOUS = re.compile(r'\b(?:rainbow|multicolor|multi color|dual color|tri color|gradient|color shift|transparent|clear|natural|random|tricolor|bicolor|dual|tri|multicolour)\b')

def rgb(value):
    if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?',value):
        raise ValueError('Expected #RRGGBB or #RRGGBBAA')
    return value[:7].upper()

def load_overrides(path):
    try: data=json.loads(Path(path).read_text())
    except FileNotFoundError: return {}
    if not isinstance(data,dict) or any(not isinstance(v,dict) for v in data.values()): raise ValueError('Invalid color overrides file')
    for profiles in data.values():
        for v in profiles.values(): rgb(v)
    return data

def remember(path,manufacturer,profile,color):
    data=load_overrides(path)
    data.setdefault(manufacturer,{})[profile]=rgb(color)
    save_catalog(path,data)

def suggest(manufacturer,profile,current=None,overrides=None):
    if current is not None: current=rgb(current)
    saved=(overrides or {}).get(manufacturer,{}).get(profile)
    if saved is not None: return {'color':rgb(saved),'source':'remembered'}
    name=re.sub(r'[^a-z0-9]+',' ',profile.casefold()).strip()
    prefix=re.sub(r'[^a-z0-9]+',' ',manufacturer.casefold()).strip()
    if prefix and name.startswith(prefix+' '): name=name[len(prefix)+1:]
    name=re.sub(r'\bgrey\b','gray',name)
    if not AMBIGUOUS.search(name):
        hits=[]
        for phrase in sorted(PALETTE,key=len,reverse=True):
            pattern=r'\b'+re.escape(phrase)+r'\b'
            matches=re.findall(pattern,name)
            if matches:
                hits.extend([PALETTE[phrase]]*len(matches)); name=re.sub(pattern,' ',name)
        if len(set(hits))==1: return {'color':hits[0],'source':'profile-name'}
    return {'color':current,'source':'keep-current' if current else 'needs-color'}
