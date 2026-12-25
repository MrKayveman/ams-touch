"""Opt-in, bounded GUI geometry recovery. Never called during slot readback."""
import os
import re
import shlex
import time
from .vision import walk, AMSViewportError

def enabled(name):
    return os.environ.get(name,'false').strip().lower()=='true'

def rect4(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4 or any(type(v) is not int for v in value) or min(value[2:])<=0:
        raise AMSViewportError('Unrecognized window or display geometry')
    return tuple(value)

def inspect_geometry(client, desktop, main_id):
    """Only one focused, mapped Studio root, no other mapped Studio windows."""
    windows=[w for w in desktop['windows'] if w.get('mapped') and w.get('app_id')=='BambuStudio']
    if len(windows)!=1 or len(desktop['outputs'])!=1:
        raise AMSViewportError('Window recovery requires one Studio window and one display')
    main=windows[0]
    if (main.get('id')!=main_id or not main.get('focused') or main.get('parent') is not None
            or main.get('protocol')!='x11' or main.get('fullscreen') or main.get('modal')):
        raise AMSViewportError('Window recovery requires focused normal X11 Studio')
    output=desktop['outputs'][0]
    x,y,w,h=rect4(output['rect'])
    panes=[n['bounds'] for n in walk(client.tree(main_id)['tree'])
           if n.get('role')=='viewport' and n.get('states',{}).get('showing')]
    if len(panes)!=2:
        raise AMSViewportError('Window recovery requires recognized Device layout')
    roi=max(panes,key=lambda p:p['y'])
    vx,vy,vw,vh=rect4([roi[k] for k in ('x','y','w','h')])
    overflow=(max(0,x-vx),max(0,y-vy),max(0,vx+vw-x-w),max(0,vy+vh-y-h))
    if client.desktop()!=desktop:
        raise AMSViewportError('Desktop changed while inspecting viewport')
    return main,output,overflow

def shell_text(result):
    if result.get('failed') or not result.get('text','').startswith('exit code 0\nstdout:\n'):
        raise AMSViewportError('Window recovery command unavailable or unsuccessful')
    return result['text'].split('stdout:\n',1)[1]

def active_guard(main):
    # Verify actual X11 active window against Pelorus PID and title immediately
    # before changing its geometry. Pelorus IDs are not native XIDs.
    pid=main.get('pid'); title=main.get('title')
    if type(pid) is not int or pid<=0 or not isinstance(title,str) or not title:
        raise AMSViewportError('Window identity unavailable for recovery')
    return ('set -eu; target=$(xdotool getactivewindow); '
            '[ "$(xdotool getwindowpid "$target")" = '+str(pid)+' ]; '
            '[ "$(xdotool getwindowname "$target")" = '+shlex.quote(title)+' ]; '
            '[ "$(xdotool getactivewindow)" = "$target" ]; ')

def fit_window(client,desktop,main,output,before):
    work=rect4(output.get('workarea',output['rect']))
    frame=rect4(main['frame']); content=rect4(main['rect'])
    # Fit client size within work area after accounting for decorations.
    dw=frame[2]-content[2]; dh=frame[3]-content[3]
    x,y,w,h=work; w-=dw; h-=dh
    if min(w,h)<=0 or min(dw,dh)<0:
        raise AMSViewportError('Window decorations not identifiable')
    command=(active_guard(main)+'xdotool windowmove "$target" '+str(x)+' '+str(y)+'; '
             '[ "$(xdotool getactivewindow)" = "$target" ]; '
             'xdotool windowsize "$target" '+str(w)+' '+str(h)+'; printf "AMS_WINDOW_FIT\\n"')
    if client.desktop()!=desktop:
        raise AMSViewportError('Desktop changed before window fit')
    before()
    if shell_text(client.tool('shell',command=command,timeout=5)).strip()!='AMS_WINDOW_FIT':
        raise AMSViewportError('Window fit outcome uncertain')
    print('GUI preflight: fitted Studio window to current work area.',flush=True)

def xrandr_modes(text,current):
    """Accept only one connected normal, origin-zero output matching Pelorus."""
    headers=[line for line in text.splitlines() if re.match(r'^\S+ connected(?: |$)',line)]
    if len(headers)!=1:
        return None
    match=re.fullmatch(r'([A-Za-z0-9_.-]+) connected (?:primary )?(\d+)x(\d+)\+0\+0 \(normal[^)]*\)(?: .*?)?',headers[0])
    if not match or tuple(map(int,match.groups()[1:]))!=current:
        return None
    name=match[1]; modes=[]
    for line in text.splitlines():
        m=re.match(r'^\s+(\d+x\d+)\s+\d+(?:\.\d+)?',line)
        if m:
            w,h=map(int,m[1].split('x')); modes.append((w,h,m[1]))
    return name,modes

def growth_target(current,overflow):
    # Add a small clearance, not a fixed resolution. Preserve both dimensions.
    left,top,right,bottom=overflow
    if left or top or not (right or bottom):
        return None
    w,h=current
    return w+(right+32 if right else 0),h+(bottom+32 if bottom else 0)

def select_mode(modes,target,current):
    eligible=[m for m in modes if m[0]>=target[0] and m[1]>=target[1] and m[:2]!=current]
    return min(eligible,key=lambda m:(m[0]*m[1],m[0],m[1]),default=None)

def grow_display(client,desktop,main,output,overflow,before):
    x,y,w,h=rect4(output['rect'])
    target=growth_target((w,h),overflow)
    # Only a single origin-zero display; do not change any other output, orientation or scale.
    if x or y or not target or output.get('scale')!=1.0:
        raise AMSViewportError('Display geometry is not eligible for automatic growth')
    query=shell_text(client.tool('shell',command='xrandr --query',timeout=5))
    parsed=xrandr_modes(query,(w,h))
    if parsed is None:
        raise AMSViewportError('Cannot identify one matching XRandR output')
    name,modes=parsed
    if not re.fullmatch(r'HEADLESS-\d+|Virtual-\d+|VIRTUAL\d+|screen',name):
        raise AMSViewportError('Automatic resizing requires a recognized virtual output')
    mode=select_mode(modes,target,(w,h))
    if mode is not None:
        action='xrandr --output '+shlex.quote(name)+' --mode '+shlex.quote(mode[2])
        method='advertised virtual-display mode'
    elif re.fullmatch(r'HEADLESS-\d+',name):
        # Selkies' Wayland compositor exposes just the current and smaller
        # modes through Xwayland. Ask the native CLI for a custom size instead.
        # Extra clearance accommodates layout reflow; no fixed screen size.
        tw,th=target
        if tw>w: tw=(max(tw,w+128,w+2*overflow[2]+32)+1)//2*2
        if th>h: th=(max(th,h+128,h+2*overflow[3]+32)+1)//2*2
        limit=re.search(r'^Screen \d+: minimum \d+ x \d+, current \d+ x \d+, maximum (\d+) x (\d+)$',query,re.MULTILINE)
        # Bound a single growth attempt and never resize a physical output.
        if (not limit or tw>min(int(limit[1]),max(w,8192))
                or th>min(int(limit[2]),max(h,8192))
                or tw-w>2048 or th-h>2048):
            raise AMSViewportError('Required display growth exceeds safe bounds')
        action=('[ -n "${WAYLAND_DISPLAY:-}" ]; command -v selkies >/dev/null; '
                'selkies resize '+str(tw)+'x'+str(th)+' >/dev/null')
        method='native Selkies virtual display: '+str(tw)+'x'+str(th)
    else:
        raise AMSViewportError('Display has no sufficiently large advertised mode')
    command=(active_guard(main)+action+'; printf "AMS_DISPLAY_GROWN\\n"')
    if client.desktop()!=desktop:
        raise AMSViewportError('Desktop changed before display growth')
    before()
    try:
        result=shell_text(client.tool('shell',command=command,timeout=8))
    except (RuntimeError,OSError) as exc:
        raise AMSViewportError('Virtual display resize not supported or unsuccessful') from exc
    if 'AMS_DISPLAY_GROWN' not in result.splitlines():
        raise AMSViewportError('Display growth outcome uncertain')
    print('GUI preflight: requested '+method+'.',flush=True)

def wait_detection(client,main_id,verify,timeout=5):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        desktop=client.desktop()
        windows=[w for w in desktop['windows'] if w.get('app_id')=='BambuStudio' and w.get('mapped')]
        if len(windows)!=1 or windows[0].get('id')!=main_id or not windows[0].get('focused'):
            raise AMSViewportError('Studio focus or dialogs changed during recovery')
        try:
            detection=verify(client,main_id)
        except RuntimeError:
            time.sleep(.25)
            continue
        if detection[0]==desktop and client.desktop()==desktop:
            return detection
        time.sleep(.25)
    return None

def recover_viewport(client,desktop,main_id,verify,before):
    """At most one window fit and one display growth, with fresh detection."""
    main,output,overflow=inspect_geometry(client,desktop,main_id)
    if not any(overflow):
        raise AMSViewportError('No current off-screen viewport to recover')
    if enabled('AMS_GUI_AUTO_RECOVER_WINDOW') and not main.get('maximized'):
        fit_window(client,desktop,main,output,before)
        detection=wait_detection(client,main_id,verify)
        if detection is not None: return detection
        desktop=client.desktop()
        main,output,overflow=inspect_geometry(client,desktop,main_id)
    if enabled('AMS_GUI_AUTO_RESIZE_DISPLAY') and any(overflow):
        grow_display(client,desktop,main,output,overflow,before)
        detection=wait_detection(client,main_id,verify)
        if detection is not None: return detection
    raise AMSViewportError('Window recovery could not verify all AMS edit icons')
