"""Shared slot navigation and readback helpers."""
import re
import time
from .vision import detect, walk
from .timing import timed
from .gui import retrieval_dialog, PrinterInfoPending

def center(n):
    b=n['bounds']; return [b['x']+b['w']//2,b['y']+b['h']//2]

def inside(p,b): return b['x']<=p[0]<b['x']+b['w'] and b['y']<=p[1]<b['y']+b['h']

def parse_settings(text):
    p=re.search(r'label "Filament"\nlabel "([^"\n]+)"',text)
    c=re.search(r'label "Color"\nlabel "\((#[0-9A-Fa-f]{8})\)"',text)
    if not p or not c: raise RuntimeError('Cannot read material settings')
    return {'profile':p[1],'color':c[1].upper()}

def focused(client,wid):
    return any(w['id']==wid and w['focused'] and w['mapped'] for w in client.desktop()['windows'])

def wait_material(client,parent):
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        desktop=client.desktop()
        if retrieval_dialog(client,desktop,parent): raise PrinterInfoPending('Printer information is being retrieved')
        matches=[w for w in desktop['windows'] if w['title']=='Materials Setting' and w['parent']==parent and w['focused'] and w['mapped'] and w['app_id']=='BambuStudio']
        if len(matches)==1: return matches[0]['id']
        time.sleep(.25)
    raise RuntimeError('Expected Materials Setting dialog not found')

def close_readback(client,wid):
    # Match the tested three-button layout; only the rightmost Close is used.
    t=client.tree(wid); r=t['rect']; found=[]
    for node in walk(t['tree']):
        b=node['bounds']
        if (node['role']=='panel' and not node['name'] and not node['children']
            and node['states']['enabled'] and node['states']['showing']
            and b['y']>=r['y']+r['h']-65 and 70<=b['w']<=150 and 18<=b['h']<=45 and inside(center(node),r)):
            found.append(node)
    found.sort(key=lambda n:n['bounds']['x'])
    if len(found)!=3 or len({n['bounds']['y'] for n in found})!=1 or not focused(client,wid):
        raise RuntimeError('Cannot safely dismiss readback dialog; inspect UI')
    client.tool('click',at=center(found[-1]))
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        if not any(w['id']==wid and w['mapped'] for w in client.desktop()['windows']): return
        time.sleep(.25)
    raise RuntimeError('Readback dialog did not close; inspect UI')

class SlotDetectionUncertain(RuntimeError):
    """Pre-click detection failure; safe to re-detect without submitting a write."""

def open_slot(client,name):
    before,main,slots=detect(client); s=slots[name]; now=client.desktop()
    if before['outputs']!=now['outputs'] or before['windows']!=now['windows'] or s['similarity']<.90:
        raise SlotDetectionUncertain('Desktop changed or detection uncertain')
    client.tool('click',at=[s['x'],s['y']]); wid=wait_material(client,main)
    if not focused(client,wid): raise RuntimeError('Material dialog lost focus')
    return main,wid,s['similarity']

def read_slot(client,name):
    with timed("Read slot detection/open"):
        _,wid,similarity=open_slot(client,name)
    with timed("Read slot settings"):
        result=parse_settings(client.look(wid))
    with timed("Close readback dialog"):
        close_readback(client,wid)
    return {'slot':name,**result,'similarity':similarity}
