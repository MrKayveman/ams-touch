"""Experimental write path ported from live-tested ams_slot.py.
One dedicated GUI session, one CLI operation at a time.
"""
import os
import json
import shlex
from pathlib import Path
import re
import time
from .slots import center, inside, focused, open_slot, close_readback, parse_settings, color_icon, SettingsUnreadable, SlotDetectionUncertain, slot_label
from .vision import walk
from .gui import require_material_only, wait_for_ready, dismiss_retrieval, PrinterInfoPending, layout
from .timing import timed

class UnverifiedWrite(RuntimeError):
    pass

class PendingSettingsError(RuntimeError):
    """The pending settings could not be verified; Confirm was not clicked."""

def require_focus(client,wid):
    if not focused(client,wid): raise RuntimeError('Target dialog lost focus')

def wait_dialog(client,title,parent):
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        matches=[w for w in client.desktop()['windows'] if w['title']==title and w['parent']==parent and w['focused'] and w['mapped'] and w['app_id']=='BambuStudio']
        if len(matches)==1: return matches[0]['id']
        time.sleep(.25)
    raise RuntimeError('Expected dialog: '+title)

def click(client,wid,point,settle=True):
    # The tree query is read-only; focus is checked immediately before clicking.
    if not inside(point,client.tree(wid)['rect']): raise RuntimeError('Point outside target window')
    require_focus(client,wid)
    client.tool('click',at=point)
    if settle: time.sleep(.4)

def refclick(client,wid,ref,settle=True):
    require_focus(client,wid)
    client.tool('click',ref=ref)
    if settle: time.sleep(.4)

def icon(text,pattern):
    m=re.search(pattern,text)
    if not m: raise RuntimeError('Expected icon not found')
    return m[1]

def buttons(client,wid,count):
    t=client.tree(wid); r=t['rect']; found=[]
    for n in walk(t['tree']):
        b=n['bounds']
        if (n['role']=='panel' and not n['name'] and not n['children'] and n['states']['enabled'] and n['states']['showing'] and b['y']>=r['y']+r['h']-65 and 70<=b['w']<=150 and 18<=b['h']<=45 and inside(center(n),r)):
            found.append(n)
    found.sort(key=lambda n:n['bounds']['x'])
    if len(found)!=count or len({n['bounds']['y'] for n in found})!=1:
        raise RuntimeError('Unexpected confirmation button layout')
    return found

def settings(client,wid):
    require_focus(client,wid)
    text=client.look(wid)
    return parse_settings(text),text

def profile_scroll_amount(point,b,fast,previous_direction=None):
    direction='down' if point[1]>=b['y']+b['h']-8 else 'up'
    distance=max(0,point[1]-(b['y']+b['h']-8),b['y']+8-point[1])
    # Wheel units are UI-dependent. Use modest larger steps only for distant
    # targets and revert to the original step on direction reversal.
    amount=3
    if fast and b['h']>0 and previous_direction in (None,direction):
        if distance>=2*b['h']: amount=9
        elif distance>=b['h']: amount=6
    return direction,amount

def adaptive_scroll(point,b,pixels_per_step=None,previous_direction=None):
    # Aim at the middle of the pane, learning actual wheel displacement.
    # A reversal uses a small step to avoid oscillating around the target.
    direction='down' if point[1]>=b['y']+b['h']-8 else 'up'
    distance=abs(point[1]-(b['y']+b['h']/2))
    if previous_direction is not None and direction!=previous_direction:
        return direction,1
    if pixels_per_step and pixels_per_step>0:
        return direction,max(1,min(30,round(distance/pixels_per_step)))
    return profile_scroll_amount(point,b,True,previous_direction)

def profile_target(tree,profile):
    matches=[n for n in walk(tree['tree']) if n['role']=='label' and n['name']==profile]
    if not matches: return None
    if len(matches)!=1: raise RuntimeError('Target profile ambiguous')
    target=matches[0]
    panes=[n for n in walk(tree['tree']) if n['role']=='scroll pane' and any(x is target for x in walk(n))]
    if len(panes)!=1: raise RuntimeError('Profile pane ambiguous')
    return target,panes[0]

def wait_profile_target(client,selector,profile,fast,expected_profiles=None):
    deadline=time.monotonic()+3
    while True:
        require_focus(client,selector)
        t=client.tree(selector); result=profile_target(t,profile)
        if result is not None:
            target,pane=result
            names=[n['name'] for n in walk(pane) if n['role']=='label' and n.get('name')]
            if expected_profiles is None or (len(names)==len(expected_profiles) and set(names)==expected_profiles):
                return t,target,pane
        if not fast or time.monotonic()>=deadline:
            raise RuntimeError('Target profile or manufacturer list not verified; NOT committed' if expected_profiles is not None else 'Target profile missing')
        time.sleep(.12)

def direct_scroll(client,selector,profile,target,pane):
    require_focus(client,selector)
    def rect(node):
        b=node['bounds']; return [b[k] for k in ('x','y','w','h')]
    script=Path(__file__).with_name('_atspi_jump.py').read_text()
    args=json.dumps([profile,rect(target),rect(pane)],ensure_ascii=True)
    command='python3 -c '+shlex.quote(script)+' '+shlex.quote(args)
    response=client.tool('shell',command=command,timeout=20)
    match=re.fullmatch(r'exit code 0\s+stdout:\s+AMS_SCROLL_RESULT (\{[^\n]+\})\s*',response.get('text',''))
    if response.get('failed') or not match:
        raise RuntimeError('Direct scrollbar result uncertain; inspect selector; NOT committed')
    result=json.loads(match[1])
    if result.get('status') not in ('visible','fallback','unsupported') or type(result.get('jumps')) is not int or not 0<=result['jumps']<=3:
        raise RuntimeError('Invalid direct scrollbar result; NOT committed')
    require_focus(client,selector)
    print(f"Profile direct scroll: {result['status']}, {result['jumps']} jumps",flush=True)
    return result

def wait_manufacturer(client,selector,pattern):
    """Poll the accessibility look after the single preset-tab click."""
    deadline=time.monotonic()+3
    while True:
        require_focus(client,selector)
        text=client.look(selector)
        matches=re.findall(pattern,text)
        if len(matches)==1: return text
        if len(matches)>1: raise RuntimeError('Manufacturer ambiguous; NOT committed')
        if time.monotonic()>=deadline: raise RuntimeError('Manufacturer not ready; NOT committed')
        time.sleep(.12)


def select_profile(client,main,material,manufacturer,profile,text,expected_profiles=None):
    fast=os.environ.get('AMS_FAST_PROFILE','false').lower()=='true'
    ready=fast and expected_profiles is not None and os.environ.get('AMS_PROFILE_READY_POLL','false').lower()=='true'
    if ready: expected_profiles=frozenset(expected_profiles)
    with timed('Profile selector open'):
        refclick(client,material,icon(text,r'label "Filament"\nlabel "[^"]+"\n\[(e\d+)\] icon'),settle=not fast)
        selector=wait_dialog(client,'Select Filament',material)
    pattern=r'label "'+re.escape(manufacturer)+r'"\n\[(e\d+)\] icon'
    with timed('Profile manufacturer lookup'):
        with timed('Manufacturer initial accessibility look'):
            text=client.look(selector)
        if not re.search(pattern,text):
            with timed('Manufacturer preset tab tree'):
                t=client.tree(selector); r=t['rect']
            tabs=[n for n in walk(t['tree']) if n['role']=='panel' and not n['children'] and abs(n['bounds']['y']-r['y'])<=2 and n['bounds']['w']>100 and 25<=n['bounds']['h']<=60 and n['states']['enabled']]
            tabs.sort(key=lambda n:n['bounds']['x'])
            if len(tabs)!=2: raise RuntimeError('Unexpected preset tab layout')
            with timed('Manufacturer switch preset tab'):
                if ready: click(client,selector,center(tabs[1]),settle=False)
                else: click(client,selector,center(tabs[1]))
            with timed('Manufacturer preset tab look'):
                text=wait_manufacturer(client,selector,pattern) if ready else client.look(selector)
        # Early navigation is allowed only with a unique catalog fingerprint.
        # Do not click again if a transition is late or the list has changed.
        with timed('Manufacturer expand and settle'):
            if ready:
                if len(re.findall(pattern,text))!=1: raise RuntimeError('Manufacturer ambiguous; NOT committed')
                refclick(client,selector,icon(text,pattern),settle=False)
            else:
                refclick(client,selector,icon(text,pattern))
        if ready: print('Profile readiness: polling exact manufacturer catalog list.',flush=True)
    scrolls=0; previous_direction=None
    adaptive=fast and os.environ.get('AMS_ADAPTIVE_SCROLL','false').lower()=='true'
    prior=None; pixels_per_step=None; stalled=0
    direct=fast and os.environ.get('AMS_DIRECT_SCROLL','false').lower()=='true'
    direct_attempted=False
    with timed('Profile target navigation'):
        for _ in range(30):
            if ready: t,target,pane=wait_profile_target(client,selector,profile,fast,expected_profiles)
            else: t,target,pane=wait_profile_target(client,selector,profile,fast)
            p=center(target); b=pane['bounds']
            if adaptive and prior is not None:
                old_y, old_amount, old_pane_y, old_pane_h=prior
                if (b['y'],b['h'])!=(old_pane_y,old_pane_h):
                    raise RuntimeError('Profile pane moved during scrolling; inspect UI')
                movement=(old_y-p[1])*(1 if previous_direction=='down' else -1)
                if os.environ.get('AMS_TIMING','false').lower()=='true':
                    print(f'Profile scroll {scrolls}: {previous_direction} {old_amount} steps, target moved {movement} px',flush=True)
                if movement>0:
                    pixels_per_step=movement/old_amount; stalled=0
                elif movement==0:
                    stalled+=1
                    if stalled>=3: raise RuntimeError('Profile scroll made no progress; inspect UI; NOT committed')
                    pixels_per_step=None
                else:
                    raise RuntimeError('Profile scroll moved in unexpected direction; inspect UI; NOT committed')
            if inside(p,b) and inside(p,t['rect']) and b['y']+8<=p[1]<b['y']+b['h']-8:
                click(client,selector,p); break
            if direct and not direct_attempted:
                direct_attempted=True
                with timed('Profile direct scrollbar'):
                    direct_scroll(client,selector,profile,target,pane)
                # Always reacquire the exact target and pane before clicking or
                # falling back. No coordinates from the shell are trusted.
                prior=None; pixels_per_step=None; previous_direction=None
                continue
            direction,amount=(adaptive_scroll(p,b,pixels_per_step,previous_direction) if adaptive else profile_scroll_amount(p,b,fast,previous_direction))
            if adaptive: prior=(p[1],amount,b['y'],b['h'])
            require_focus(client,selector)
            client.tool('scroll',at=center(pane),direction=direction,amount=amount)
            scrolls+=1; previous_direction=direction
            time.sleep(.4)
        else: raise RuntimeError('Could not scroll target profile into view')
    if os.environ.get('AMS_TIMING','false').lower()=='true':
        print(f'Profile scroll actions: {scrolls}',flush=True)
    with timed('Profile confirm and verify'):
        click(client,selector,center(buttons(client,selector,2)[0]),settle=not fast)
        if wait_dialog(client,'Materials Setting',main)!=material: raise RuntimeError('Material dialog changed')
        current,text=settings(client,material)
        if current['profile']!=profile: raise RuntimeError('Profile verification failed')
    return current,text

def batch_tabs(client,picker,count,expected_xid=None):
    # Only fixed, internal navigation counts and validated numeric XIDs enter shell.
    if count not in (9,22) or (expected_xid is not None and not re.fullmatch(r'[0-9]+',expected_xid)):
        raise ValueError('Invalid keyboard batch')
    # Fixed opt-in pacing, never interpolate arbitrary environment text into shell.
    quick = os.environ.get('AMS_QUICK_TABS','false').lower() == 'true'
    key_delay, settle = (10, '0.02') if quick else (30, '0.05')
    require_focus(client,picker)
    command = ("set -eu; target=$(xdotool getwindowfocus); "
               "[ \"$(xdotool getwindowname \"$target\")\" = 'Choose colour' ]; ")
    if expected_xid is not None:
        command += f'[ "$target" = "{expected_xid}" ]; '
    command += (f'i=0; while [ "$i" -lt {count} ]; do '
                '[ "$(xdotool getwindowfocus)" = "$target" ]; '
                f'xdotool key --delay {key_delay} Tab; sleep {settle}; i=$((i+1)); done; '
                '[ "$(xdotool getwindowfocus)" = "$target" ]; '
                'printf "AMS_TABS_OK %s\\n" "$target"')
    result=client.tool('shell',command=command,timeout=8)
    match=re.fullmatch(r'exit code 0\s+stdout:\s+AMS_TABS_OK ([0-9]+)\s*',result.get('text',''))
    if result.get('failed') or not match or (expected_xid is not None and match[1]!=expected_xid):
        raise RuntimeError('Fast keyboard batch failed; inspect colour picker; NOT committed')
    require_focus(client,picker)
    return match[1]

def hex_shortcut(client,picker):
    # User-confirmed accelerator for the English colour picker; opt-in only.
    require_focus(client,picker)
    command = ("set -eu; target=$(xdotool getwindowfocus); "
               "[ \"$(xdotool getwindowname \"$target\")\" = 'Choose colour' ]; "
               '[ "$(xdotool getwindowfocus)" = "$target" ]; '
               'xdotool key --delay 10 alt+n; '
               '[ "$(xdotool getwindowfocus)" = "$target" ]; '
               'printf "AMS_HEX_OK %s\\n" "$target"')
    result=client.tool('shell',command=command,timeout=5)
    match=re.fullmatch(r'exit code 0\s+stdout:\s+AMS_HEX_OK ([0-9]+)\s*',result.get('text',''))
    if result.get('failed') or not match:
        raise RuntimeError('HEX shortcut failed; inspect colour picker; NOT committed')
    require_focus(client,picker)
    return match[1]

def direct_hex_entry(client,picker,xid,color):
    """Use the already focused HEX field; never retry ambiguous input."""
    if not re.fullmatch(r'[0-9]+',xid) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):
        raise ValueError('Invalid picker XID or HEX color')
    require_focus(client,picker)
    check = ('[ "$(xdotool getwindowfocus)" = "$target" ]; '
             "[ \"$(xdotool getwindowname \"$target\")\" = 'Choose colour' ]; ")
    command = ("set -eu; target=$(xdotool getwindowfocus); "
               f'[ "$target" = "{xid}" ]; ' + check +
               'xdotool key --clearmodifiers --delay 10 ctrl+a; ' + check +
               'xdotool type --clearmodifiers --delay 0 ' + shlex.quote(color) + '; ' + check +
               'xdotool key --clearmodifiers --delay 10 Return; ' + check +
               'printf "AMS_DIRECT_HEX_OK\\n"')
    result=client.tool('shell',command=command,timeout=5)
    if result.get('failed') or not re.fullmatch(r'exit code 0\s+stdout:\s+AMS_DIRECT_HEX_OK\s*',result.get('text','')):
        raise RuntimeError('Direct HEX input failed; inspect colour picker; NOT committed')
    require_focus(client,picker)

def select_shortcut(client,picker,xid):
    if not re.fullmatch(r'[0-9]+',xid):
        raise ValueError('Invalid picker XID')
    require_focus(client,picker)
    command = ("set -eu; target=$(xdotool getwindowfocus); "
               f'[ "$target" = "{xid}" ]; '
               "[ \"$(xdotool getwindowname \"$target\")\" = 'Choose colour' ]; "
               '[ "$(xdotool getwindowfocus)" = "$target" ]; '
               'xdotool key --delay 10 alt+s; printf "AMS_SELECT_OK\\n"')
    result=client.tool('shell',command=command,timeout=5)
    if result.get('failed') or not re.fullmatch(r'exit code 0\s+stdout:\s+AMS_SELECT_OK\s*',result.get('text','')):
        raise RuntimeError('Picker shortcut failed; inspect colour picker; NOT committed')

def select_color(client,main,material,color,text):
    start=time.monotonic()
    fast=os.environ.get('AMS_FAST_COLOR','false').lower()=='true'
    if fast and os.environ.get('AMS_ALT_HEX','false').lower()=='true' and os.environ.get('AMS_ALT_SELECT','false').lower()!='true':
        raise ValueError('AMS_ALT_HEX requires AMS_ALT_SELECT=true')
    with timed('Picker open'):
        refclick(client,material,color_icon(text))
        picker=wait_dialog(client,'Choose colour',material)
    alt_hex=fast and os.environ.get('AMS_ALT_HEX','false').lower()=='true'
    if alt_hex:
        with timed('Picker Alt+N'):
            xid=hex_shortcut(client,picker)
    elif fast:
        with timed("Picker first Tab batch"):
            xid=batch_tabs(client,picker,9)
    else:
        for _ in range(9):
            require_focus(client,picker); client.tool('key',keys='Tab')
    with timed('Picker HEX entry'):
        if alt_hex and os.environ.get('AMS_DIRECT_HEX_ENTRY','false').lower()=='true':
            direct_hex_entry(client,picker,xid,color)
        else:
            require_focus(client,picker); client.tool('type',text=color,replace=True,enter=True)
    shortcut=fast and os.environ.get('AMS_ALT_SELECT','false').lower()=='true'
    if shortcut:
        with timed('Picker Alt+S and return'):
            select_shortcut(client,picker,xid)
            if wait_dialog(client,'Materials Setting',main)!=material: raise RuntimeError('Material dialog changed')
        print(f'Color picker ({"Alt+N / Alt+S" if alt_hex else "Alt+S"}): {time.monotonic()-start:.2f}s',flush=True)
        return
    if fast:
        with timed("Picker second Tab batch"):
            batch_tabs(client,picker,22,xid)
    else:
        for _ in range(22):
            require_focus(client,picker); client.tool('key',keys='Tab')
    with timed('Picker select and return'):
        require_focus(client,picker); client.tool('key',keys='space')
        if wait_dialog(client,'Materials Setting',main)!=material: raise RuntimeError('Material dialog changed')
    print(f'Color picker ({"batched" if fast else "standard"}): {time.monotonic()-start:.2f}s',flush=True)

def wait_closed(client,wid):
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        if not any(w['id']==wid and w['mapped'] for w in client.desktop()['windows']): return
        time.sleep(.25)
    raise RuntimeError('Commit dialog still mapped after timeout')

def open_verification_slot(client,slot,attempts=5,*,detection=None,expected_main=None):
    # Only retry explicitly pre-click detection failures. A failed click or
    # unexpected dialog is ambiguous and must not trigger further GUI actions.
    for attempt in range(attempts):
        try:
            return open_slot(client,slot,detection=detection,expected_main=expected_main)
        except SlotDetectionUncertain:
            detection=None # Never reuse a snapshot after a rejected pre-click check.
            if attempt+1==attempts: raise
            print(f'Verification detection unstable; retrying ({attempt+2}/{attempts})...',flush=True)
            time.sleep(.75*(attempt+1))

def readback_settle_seconds(env=None):
    env=os.environ if env is None else env
    if env.get('AMS_FAST_READBACK','true').lower()!='true':
        return 3.0
    try:
        value=float(env.get('AMS_READBACK_SETTLE_SECONDS','1.5'))
        if not .5<=value<=3.0:
            raise ValueError()
        return value
    except (ValueError,TypeError):
        print('Invalid AMS_READBACK_SETTLE_SECONDS; using 1.5s.',flush=True)
        return 1.5

def verify_after_commit(client,main,slot,mqtt_check=None):
    # Benchmark fast readback without removing the verification or the single-commit rule.
    fast=os.environ.get('AMS_FAST_READBACK','true').lower()=='true'
    with timed('Readback GUI settle and detection'):
        detection=wait_for_ready(client,main,stable_seconds=readback_settle_seconds())
    # Check again before any readback click, sharing the ordinary GUI wait.
    if mqtt_check is not None:
        observed=mqtt_check()
        if observed is not None: return observed
    try:
        with timed('Readback open verified slot'):
            return open_verification_slot(client,slot,detection=detection if fast else None,expected_main=main)
    except PrinterInfoPending:
        # Recognized transient: use the original conservative settle window once,
        # then one read-only retry. An ambiguous click never triggers a retry.
        dismiss_retrieval(client,main)
        with timed('Readback conservative retry settle'):
            detection=wait_for_ready(client,main,stable_seconds=3.0)
        if mqtt_check is not None:
            observed=mqtt_check()
            if observed is not None: return observed
        return open_verification_slot(client,slot,detection=detection if fast else None,expected_main=main)

def assign_slot(client,slot,manufacturer,profile,color,confirm,overrides=None,expected=None,progress=None,before_commit=None,after_commit_click=None,verify_committed=None,expected_profiles=None):
    if slot not in ('A1','A2','A3','A4') or not manufacturer or not profile or not (color=='auto' or re.fullmatch(r'#[0-9a-fA-F]{6}',color)):
        raise ValueError('Invalid slot, manufacturer, profile or RGB color')
    notify=progress or (lambda message,step,total: None)
    notify('Checking '+slot_label(slot)+' and current settings…',1,6)
    with timed("Initial slot detection/open"):
        main,material,_=open_slot(client,slot)
    current,text=settings(client,material)
    if expected is not None and current!=expected:
        close_readback(client,material)
        raise RuntimeError("Slot changed since preview; read AMS again")
    if color=='auto':
        from .colors import suggest
        suggestion=suggest(manufacturer,profile,current['color'],overrides)
        color=suggestion['color']
        print(f"Automatic color: {color} ({suggestion['source']})",flush=True)
    desired={'profile':profile,'color':color.upper()+'FF'}
    print(f'{slot} starting settings: {current}',flush=True)
    if current==desired:
        close_readback(client,material)
        return {'slot':slot,**current,'status':'no-change'}
    print(f'Requested: {desired}',flush=True)
    if not confirm():
        close_readback(client,material)
        return {'slot':slot,**current,'status':'cancelled'}
    verified,text=settings(client,material)
    if verified!=current: raise RuntimeError('Starting settings changed; aborting')
    notify('Selecting filament profile…',2,6)
    if current['profile']!=profile:
        with timed("Profile selection"):
            if expected_profiles is not None:
                current,text=select_profile(client,main,material,manufacturer,profile,text,expected_profiles=expected_profiles)
            else:
                current,text=select_profile(client,main,material,manufacturer,profile,text)
    notify('Setting filament color…',3,6)
    if os.environ.get('AMS_TIMING','false').lower()=='true':
        print(f"Color after profile selection: {current['color']}; requested {desired['color']}; picker {'needed' if current['color']!=desired['color'] else 'skipped'}",flush=True)
    if current['color']!=desired['color']:
        select_color(client,main,material,color.upper(),text)
    notify('Verifying pending settings…',4,6)
    with timed("Pending settings verification"):
        try:
            observed,_=settings(client,material)
        except SettingsUnreadable:
            print('Pending material fields unreadable; NOT committed',flush=True)
            raise PendingSettingsError('Pending material fields unreadable; NOT committed') from None
        if observed!=desired:
            print(f'Pending settings mismatch: {observed}; expected {desired}; NOT committed',flush=True)
            raise PendingSettingsError('Final verification failed; NOT committed')
    print(f'Verified pending settings: {desired}',flush=True)
    point=center(buttons(client,material,3)[1])
    require_material_only(client,main,material)
    if before_commit is not None: before_commit()
    print(f'Committing to {slot} (single attempt)...',flush=True)
    try:
        notify('Committing once; waiting for Bambu Studio…',5,6)
        with timed("Commit and wait for close"):
            with timed("Commit click including safety checks"):
                click(client,material,point,settle=False)
            # Clear reports only after the actual click has returned.
            mqtt_ready=False
            if after_commit_click is not None and verify_committed is not None:
                try:
                    after_commit_click()
                    mqtt_ready=True
                except Exception:
                    pass # No shortcut without a successful invalidation.
            with timed("Wait for committed dialog to close"):
                wait_closed(client,material)
        notify('Waiting for printer synchronization and verifying saved settings…',6,6)
        def check_mqtt():
            with timed('Passive MQTT assignment verification'):
                try:
                    active,children=layout(client.desktop())
                    observed=verify_committed(slot,desired) if active['id']==main and active['focused'] and not children else None
                except Exception:
                    observed=None
            if observed==desired:
                return {'slot':slot,**observed,'status':'verified-readback','verification_source':'mqtt'}
            return None
        retry_mqtt=mqtt_ready and os.environ.get('AMS_MQTT_VERIFY_DURING_READBACK','false').lower()=='true'
        if mqtt_ready:
            result=check_mqtt()
            if result is not None:
                print(f'SUCCESS: {slot} MQTT readback: {desired}',flush=True)
                return result
            print('MQTT assignment readback unavailable or different; preparing GUI.',flush=True)
        with timed("Readback slot detection/open"):
            readback=verify_after_commit(client,main,slot,mqtt_check=check_mqtt) if retry_mqtt else verify_after_commit(client,main,slot)
        if isinstance(readback,dict) and readback.get('verification_source')=='mqtt':
            print(f'SUCCESS: {slot} MQTT readback during GUI preparation: {desired}',flush=True)
            return readback
        _,wid,_=readback
        with timed("Readback settings check"):
            observed,_=settings(client,wid)
        if observed!=desired: raise RuntimeError(f'Readback mismatch: {observed}')
    except Exception as exc:
        raise UnverifiedWrite(f'{exc}. Inspect UI and read slot again; do not resend blindly.') from exc
    print(f'SUCCESS: {slot} Bambu Studio readback: {observed}',flush=True)
    with timed("Close readback dialog"):
        close_readback(client,wid)
    return {'slot':slot,**observed,'status':'verified-readback'}
