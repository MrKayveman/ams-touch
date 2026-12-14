"""Manual, read-only catalog refresh; no scheduler or printer writes."""
import json, os, re, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from .assign import buttons, click, icon, refclick, require_focus, wait_dialog, wait_closed
from .slots import center, open_slot, close_readback
from .vision import walk

BRAND = re.compile(r'label "([^"\n]+)"\n\[(e\d+)\] icon')

def brands(text):
    pairs=BRAND.findall(text)
    if not pairs or len(dict(pairs))!=len(pairs):
        raise RuntimeError('Manufacturer list missing or ambiguous')
    return dict(pairs)

def profiles(tree, names):
    candidates=[]
    for pane in walk(tree['tree']):
        if pane['role']!='scroll pane': continue
        labels=[n['name'] for n in walk(pane) if n['role']=='label' and n['name']]
        if labels and not set(labels).intersection(names):
            candidates.append(labels)
    if len(candidates)!=1 or len(set(candidates[0]))!=len(candidates[0]):
        raise RuntimeError('Profile list missing or ambiguous')
    return candidates[0]

def snapshot(client,wid,names):
    require_focus(client,wid)
    return profiles(client.tree(wid),names)

def scan(client,progress=None):
    main,material,_=open_slot(client,'A1')
    text=client.look(material)
    refclick(client,material,icon(text,r'label "Filament"\nlabel "[^"]+"\n\[(e\d+)\] icon'))
    wid=wait_dialog(client,'Select Filament',material)
    # Explicitly select System presets using the tested two-tab layout.
    t=client.tree(wid); r=t['rect']
    tabs=[n for n in walk(t['tree']) if n['role']=='panel' and not n['children'] and abs(n['bounds']['y']-r['y'])<=2 and n['bounds']['w']>100 and 25<=n['bounds']['h']<=60 and n['states']['enabled']]
    tabs.sort(key=lambda n:n['bounds']['x'])
    if len(tabs)!=2: raise RuntimeError('Unexpected preset tab layout')
    click(client,wid,center(tabs[1]))
    names=list(brands(client.look(wid)))
    result={}
    for i,name in enumerate(names+[names[0]],1):
        if progress: progress('Scanning '+name+'…',i,len(names)+1)
        require_focus(client,wid)
        refs=brands(client.look(wid))
        if list(refs)!=names: raise RuntimeError('Manufacturer list changed during scan')
        refclick(client,wid,refs[name])
        time.sleep(.6)
        first=snapshot(client,wid,names)
        time.sleep(.4)
        second=snapshot(client,wid,names)
        if first!=second: raise RuntimeError('Unstable list for '+name)
        if name in result and result[name]!=second: raise RuntimeError('Repeat scan differs')
        if name not in result and second in result.values(): raise RuntimeError('Identical lists across manufacturers; selection uncertain')
        result[name]=second
        print(f'{name}: {len(second)} profiles',file=sys.stderr,flush=True)
    # Cancel selector, then close material dialog without committing.
    click(client,wid,center(buttons(client,wid,2)[-1]))
    wait_closed(client,wid)
    if wait_dialog(client,'Materials Setting',main)!=material: raise RuntimeError('Material dialog changed')
    close_readback(client,material)
    return {'last_sync':datetime.now(timezone.utc).isoformat(),'manufacturer_count':len(result),'profile_count':sum(map(len,result.values())),'manufacturers':result}

def save_catalog(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False,encoding='utf-8') as f:
            temp=f.name; json.dump(data,f,indent=2,ensure_ascii=False); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp and os.path.exists(temp): os.unlink(temp)
