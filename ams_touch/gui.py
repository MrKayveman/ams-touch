"""Conservative GUI checks; never treat desktop readiness as printer-idle telemetry."""
from .diagnostics import SetupError
import time
from .vision import detect, walk, AMSViewportError
from .navigation import locate_device_tab
from .window_recovery import enabled, recover_viewport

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
    if window['title']=='Materials Setting': return 'material'
    if exact_info(client,window): return 'info'
    return None

def material_close_point(t):
    """Recognize only the non-committing Close control in Materials Setting."""
    nodes=list(walk(t['tree'])); r=t['rect']
    visible_labels={n.get('name') for n in nodes if n.get('role')=='label'
                    and n.get('states',{}).get('showing')}
    if not {'Filament','Color'}<=visible_labels:
        raise GUIBlocked('Materials Setting fields not identifiable')
    def enabled_inside(n):
        st=n.get('states',{}); b=n.get('bounds',{})
        return (st.get('enabled') and st.get('showing')
                and all(k in b for k in ('x','y','w','h'))
                and b['w']>0 and b['h']>0
                and r['x']<=b['x'] and r['y']<=b['y']
                and b['x']+b['w']<=r['x']+r['w']
                and b['y']+b['h']<=r['y']+r['h'])
    def point(n):
        b=n['bounds']; return [b['x']+b['w']//2,b['y']+b['h']//2]
    # Some accessibility implementations expose the button by name. If a
    # named Close is present but disabled or ambiguous, do not guess.
    close=[n for n in nodes if n.get('role') in ('push button','button') and n.get('name')=='Close']
    if close:
        if len(close)==1 and enabled_inside(close[0]): return point(close[0])
        raise GUIBlocked('Materials Setting Close control unavailable')
    # Bambu Studio's custom buttons are usually exposed as unnamed panels.
    # Reuse the live-tested readback geometry: Reset | Confirm | Close.
    panels=[]
    for n in nodes:
        if n.get('role')!='panel' or n.get('name') or n.get('children') or not enabled_inside(n): continue
        b=n['bounds']
        if b['y']>=r['y']+r['h']-65 and 70<=b['w']<=150 and 18<=b['h']<=45:
            panels.append(n)
    panels.sort(key=lambda n:n['bounds']['x'])
    if (len(panels)!=3 or len({n['bounds']['y'] for n in panels})!=1
            or any(a['bounds']['x']+a['bounds']['w']>b['bounds']['x'] for a,b in zip(panels,panels[1:]))):
        raise GUIBlocked('Materials Setting Close control ambiguous')
    return point(panels[-1])

def retrieval_close_point(t):
    """Recognize the single custom OK panel in the exact retrieval notice.

    The observed 491x128 client area has one 58x24 unnamed leaf panel at
    its lower-right, with the message above it. Use relative bounds rather
    than absolute desktop coordinates; never guess in other dialogs.
    """
    nodes=list(walk(t['tree'])); r=t['rect']
    visible=[n for n in nodes if n.get('states',{}).get('showing')]
    labels=[n.get('name') for n in visible if n.get('role')=='label']
    if labels!=[RETRIEVING] or any(n.get('role') in ('push button','button') for n in nodes):
        raise GUIBlocked('Retrieval dialog controls not identifiable')
    # This fallback is limited to the observed compact informational layout.
    if not 350<=r['w']<=650 or not 95<=r['h']<=180:
        raise GUIBlocked('Retrieval dialog geometry not recognized')
    right=r['x']+r['w']; bottom=r['y']+r['h']
    panels=[]
    for n in visible:
        if n.get('role')!='panel' or n.get('name') or n.get('children'): continue
        b=n.get('bounds',{})
        if not all(k in b for k in ('x','y','w','h')): continue
        if not (40<=b['w']<=100 and 18<=b['h']<=40): continue
        if not (r['x']+r['w']/2<=b['x'] and bottom-55<=b['y']
                and 0<=right-b['x']-b['w']<=55 and 0<=bottom-b['y']-b['h']<=25): continue
        panels.append(n)
    if len(panels)!=1 or not panels[0].get('states',{}).get('enabled'):
        raise GUIBlocked('Retrieval dialog OK control ambiguous or unavailable')
    b=panels[0]['bounds']
    return [b['x']+b['w']//2,b['y']+b['h']//2]


def dismiss(client,desktop,main,window,kind):
    # Use only a recognized enabled, visible control. No blind Escape,
    # titlebar clicks or generic confirmation. Refuse if the desktop changes.
    if (window['parent']!=main['id'] and not (kind=='info' and window['parent'] is None)) or not window['focused']:
        raise GUIBlocked('Blocking dialog is not a focused direct child')
    t=client.tree(window['id']); r=t['rect']
    names={'Close','OK'} if kind=='about' else {'OK'}
    # Never search for OK/Confirm in Materials Setting; only its Close.
    candidates=[material_close_point(t)] if kind=='material' else []
    for n in (() if kind=='material' else walk(t['tree'])):
        if n.get('role') not in ('push button','button') or n.get('name') not in names: continue
        st=n.get('states',{}); b=n.get('bounds',{})
        if not(st.get('enabled') and st.get('showing')): continue
        if not all(k in b for k in ('x','y','w','h')) or b['w']<=0 or b['h']<=0: continue
        if not(r['x']<=b['x'] and r['y']<=b['y'] and b['x']+b['w']<=r['x']+r['w'] and b['y']+b['h']<=r['y']+r['h']): continue
        candidates.append([b['x']+b['w']//2,b['y']+b['h']//2])
    if kind=='info' and not candidates and window['title']==INFO:
        candidates=[retrieval_close_point(t)]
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

def preflight(client,before_recovery=None,before_action=None,navigation_timeout=15.0):
    for _ in range(5):
        desktop=client.desktop(); main,children=layout(desktop)
        if not children:
            if not main['focused']: raise GUIBlocked('Focus Bambu Studio Device tab')
            options={} if before_action is None else {'before_action':before_action,'timeout':navigation_timeout}
            return ensure_device(client,desktop,main['id'],before_recovery=before_recovery,**options)
        known=[(w,known_dialog(client,w)) for w in children]
        if any(kind is None or (w['parent']!=main['id'] and not (kind=='info' and w['parent'] is None)) for w,kind in known):
            raise GUIBlocked('Unknown blocking dialog; close it manually')
        focused=[(w,kind) for w,kind in known if w['focused']]
        if len(focused)!=1: raise GUIBlocked('Blocking dialog focus is uncertain')
        if before_action is not None: before_action()
        dismiss(client,desktop,main,*focused[0])
    raise GUIBlocked('Too many blocking dialogs')

def verify_device(client,main_id):
    try:
        detection=detect(client); _,wid,slots=detection
    except (AMSViewportError, SetupError): raise
    except Exception as exc: raise GUIBlocked('Device tab or AMS not ready') from exc
    if wid!=main_id or any(slots.get(s,{}).get('similarity',0)<.90 for s in ('A1','A2','A3','A4')):
        raise GUIBlocked('Device tab or AMS not ready')
    return detection

def ensure_device(client,desktop,main_id,timeout=15.0,before_recovery=None,before_action=None):
    """Initial preflight only; never navigate during assignment/readback."""
    try:
        return verify_device(client,main_id)
    except AMSViewportError:
        if before_recovery is not None and (enabled('AMS_GUI_AUTO_RECOVER_WINDOW') or enabled('AMS_GUI_AUTO_RESIZE_DISPLAY')):
            return recover_viewport(client,desktop,main_id,verify_device,before_recovery)
        raise
    except GUIBlocked:
        pass
    if client.desktop()!=desktop:
        raise GUIBlocked('Desktop changed before Device navigation')
    point=locate_device_tab(client,desktop,main_id)
    if point is None:
        raise GUIBlocked('Device tab or AMS not ready; navigation not identifiable')
    if client.desktop()!=desktop:
        raise GUIBlocked('Desktop changed before Device navigation')
    print('GUI preflight: switching to Device tab',flush=True)
    # Exactly one click; never retry a click after a transport failure.
    if before_action is not None: before_action()
    client.tool('click',at=point)
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if before_action is not None and before_recovery is not None: before_recovery()
        current=client.desktop(); main,children=layout(current)
        if main['id']!=main_id or not main['focused'] or children:
            raise GUIBlocked('Bambu Studio focus or dialogs changed during Device navigation')
        try:
            detection=verify_device(client,main_id)
        except AMSViewportError:
            if before_recovery is not None and (enabled('AMS_GUI_AUTO_RECOVER_WINDOW') or enabled('AMS_GUI_AUTO_RESIZE_DISPLAY')):
                return recover_viewport(client,current,main_id,verify_device,before_recovery)
            raise
        except GUIBlocked:
            time.sleep(.5)
            continue
        if client.desktop()!=current:
            raise GUIBlocked('Desktop changed after Device navigation')
        if time.monotonic()<deadline:
            print('GUI preflight: Device tab and AMS verified',flush=True)
            return detection
    raise GUIBlocked('Device tab or AMS did not become ready after navigation')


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
                detection=verify_device(client,main_id)
                if detection[0]==desktop and client.desktop()==desktop and time.monotonic()<deadline: return detection
                since=None
        else:
            since=None
        previous=desktop
        time.sleep(.25)
    raise GUIBlocked('Device tab did not settle after confirmation')
