"""Conservative GUI checks; never treat desktop readiness as printer-idle telemetry."""
import time
from .vision import detect, walk

ABOUT={'About Bambu Studio','About BambuStudio'}
INFO='Bambu Studio info'
RETRIEVING='Retrieving printer information, please try again later.'

class GUIBlocked(RuntimeError):
    pass

class PrinterInfoPending(RuntimeError):
    """Exact known informational dialog appeared after opening a slot."""

def layout(desktop):
    windows=[w for w in desktop['windows'] if w['mapped'] and w['app_id']=='BambuStudio']
    roots=[w for w in windows if w['parent'] is None and w['title'] not in ABOUT|{INFO,'Materials Setting'}]
    if len(roots)!=1 or len(desktop['outputs'])!=1 or roots[0]['title'] in ABOUT|{INFO,'Materials Setting'}:
        raise GUIBlocked('Expected one Bambu Studio main window and one display')
    main=roots[0]
    children=[w for w in windows if w['id']!=main['id']]
    return main,children

def exact_info(client,window):
    if window['title']!=INFO: return False
    nodes=list(walk(client.tree(window['id'])['tree']))
    return any(n.get('name')==RETRIEVING and n.get('states',{}).get('showing') for n in nodes)

def known_dialog(client,window):
    if window['title'] in ABOUT: return 'about'
    if exact_info(client,window): return 'info'
    return None

def dismiss(client,desktop,main,window,kind):
    # Use only a uniquely named, enabled, visible accessible button. No blind Escape,
    # titlebar clicks or generic confirmation. Refuse if the desktop changes.
    if (window['parent']!=main['id'] and not (kind=='info' and window['parent'] is None)) or not window['focused']:
        raise GUIBlocked('Blocking dialog is not a focused direct child')
    t=client.tree(window['id']); r=t['rect']
    names={'Close','OK'} if kind=='about' else {'OK'}
    candidates=[]
    for n in walk(t['tree']):
        if n.get('role') not in ('push button','button') or n.get('name') not in names: continue
        st=n.get('states',{}); b=n.get('bounds',{})
        if not(st.get('enabled') and st.get('showing')): continue
        if not all(k in b for k in ('x','y','w','h')) or b['w']<=0 or b['h']<=0: continue
        if not(r['x']<=b['x'] and r['y']<=b['y'] and b['x']+b['w']<=r['x']+r['w'] and b['y']+b['h']<=r['y']+r['h']): continue
        candidates.append([b['x']+b['w']//2,b['y']+b['h']//2])
    if len(candidates)>1 or (kind=='info' and (len(candidates)!=1 or not any(n.get('name')==RETRIEVING and n.get('states',{}).get('showing') for n in walk(t['tree'])))):
        raise GUIBlocked('Cannot identify a safe dismissal control')
    if client.desktop()!=desktop: raise GUIBlocked('Desktop changed before dismissal')
    if candidates:
        client.tool('click',at=candidates[0])
    elif kind=='about' and window['title'] in ABOUT:
        # Upstream About has no normal Close button. Send a window-manager close
        # only to the focused, exactly named X11 window, never the main window.
        command=("set -eu; target=$(xdotool getwindowfocus); "
                 "title=$(xdotool getwindowname \"$target\"); "
                 "case \"$title\" in 'About Bambu Studio'|'About BambuStudio') ;; *) exit 1;; esac; "
                 "[ \"$(xdotool getwindowfocus)\" = \"$target\" ]; "
                 "xdotool windowclose \"$target\"; printf 'AMS_ABOUT_CLOSED\\n'")
        result=client.tool('shell',command=command,timeout=5)
        if result.get('failed') or 'AMS_ABOUT_CLOSED' not in result.get('text',''):
            raise GUIBlocked('Cannot safely close About dialog')
    else: raise GUIBlocked('Cannot identify a safe dismissal control')
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        if not any(w['id']==window['id'] and w['mapped'] for w in client.desktop()['windows']): return
        time.sleep(.25)
    raise GUIBlocked('Dialog did not close')

def preflight(client):
    for _ in range(5):
        desktop=client.desktop(); main,children=layout(desktop)
        if not children:
            if not main['focused']: raise GUIBlocked('Focus Bambu Studio Device tab')
            verify_device(client,main['id']); return
        known=[(w,known_dialog(client,w)) for w in children]
        if any(kind is None or (w['parent']!=main['id'] and not (kind=='info' and w['parent'] is None)) for w,kind in known):
            raise GUIBlocked('Unknown blocking dialog; close it manually')
        focused=[(w,kind) for w,kind in known if w['focused']]
        if len(focused)!=1: raise GUIBlocked('Blocking dialog focus is uncertain')
        dismiss(client,desktop,main,*focused[0])
    raise GUIBlocked('Too many blocking dialogs')

def verify_device(client,main_id):
    try: _,wid,slots=detect(client)
    except Exception as exc: raise GUIBlocked('Device tab or AMS not ready') from exc
    if wid!=main_id or any(slots.get(s,{}).get('similarity',0)<.90 for s in ('A1','A2','A3','A4')):
        raise GUIBlocked('Device tab or AMS not ready')

def require_material_only(client,main_id,material_id):
    main,children=layout(client.desktop())
    if main['id']!=main_id or len(children)!=1:
        raise GUIBlocked('Unexpected dialog before commit; NOT committed')
    w=children[0]
    if w['id']!=material_id or w['parent']!=main_id or w['title']!='Materials Setting' or not w['focused']:
        raise GUIBlocked('Expected material dialog not focused; NOT committed')


def retrieval_dialog(client,desktop,main_id):
    main,children=layout(desktop)
    if main['id']!=main_id or len(children)!=1: return None
    w=children[0]
    if w['focused'] and w['parent'] in (None,main_id) and exact_info(client,w): return w
    return None

def dismiss_retrieval(client,main_id):
    desktop=client.desktop(); main,_=layout(desktop)
    w=retrieval_dialog(client,desktop,main_id)
    if w is None: raise GUIBlocked('Expected retrieval dialog no longer identifiable')
    dismiss(client,desktop,main,w,'info')

def wait_for_ready(client,main_id,stable_seconds=3.0,timeout=20.0):
    # GUI stability is not proof of live printer idle or synchronization.
    # Wait without clicking; only an exact transient after readback is retryable.
    deadline=time.monotonic()+timeout; since=None; previous=None
    while time.monotonic()<deadline:
        desktop=client.desktop(); main,children=layout(desktop)
        if main['id']!=main_id: raise GUIBlocked('Bambu Studio window changed')
        if not children and main['focused']:
            now=time.monotonic()
            if desktop!=previous or since is None: since=now
            if now-since>=stable_seconds:
                verify_device(client,main_id)
                if client.desktop()==desktop and time.monotonic()<deadline: return
                since=None
        else:
            since=None
        previous=desktop
        time.sleep(.25)
    raise GUIBlocked('Device tab did not settle after confirmation')
