"""Executed in the stock Bambu Studio X11 session through Pelorus shell.
Only scrolls a uniquely matched profile pane; never clicks/selects/commits.
"""
import json
import math
import subprocess
import sys
import time


def jump(target_bounds, pane_bounds, read_value, write_value, guard, lo, hi):
    """Use measured displacement to refine an initially estimated jump."""
    if not all(math.isfinite(v) for v in (lo, hi)) or hi <= lo:
        return 'unsupported', 0
    initial_pane = pane_bounds()
    scale = 10.0  # seed from live test, not an assumed invariant
    for attempt in range(3):
        guard()
        if pane_bounds() != initial_pane:
            raise RuntimeError('Profile pane moved')
        x, y, w, h = target_bounds()
        px, py, pw, ph = initial_pane
        if min(w, h, pw, ph) <= 0 or not px <= x+w/2 < px+pw:
            raise RuntimeError('Unexpected target geometry')
        cy = y+h/2
        if py+8 <= cy < py+ph-8:
            return 'visible', attempt
        old = read_value()
        if not math.isfinite(old) or not lo <= old <= hi:
            raise RuntimeError('Invalid scrollbar position')
        dest = max(lo, min(hi, round(old+(cy-(py+ph/2))/scale)))
        if dest == old:
            return 'fallback', attempt
        guard()
        accepted = write_value(dest)
        time.sleep(.15)
        guard()
        if pane_bounds() != initial_pane:
            raise RuntimeError('Profile pane moved')
        new = read_value()
        after = target_bounds()
        if not math.isfinite(new) or not lo <= new <= hi:
            raise RuntimeError('Invalid updated scrollbar position')
        if not accepted or new == old or after[1] == y:
            return 'fallback', attempt+1
        scale = (y-after[1])/(new-old)
        if not math.isfinite(scale) or scale <= 0:
            raise RuntimeError('Unexpected scrollbar displacement')
    guard()
    x,y,w,h=target_bounds(); px,py,pw,ph=initial_pane
    return ('visible' if px <= x+w/2 < px+pw and py+8 <= y+h/2 < py+ph-8 else 'fallback'), 3


def main():
    import gi
    gi.require_version('Atspi', '2.0')
    from gi.repository import Atspi
    Atspi.init()
    profile, expected_target, expected_pane = json.loads(sys.argv[1])
    def xdo(*args):
        return subprocess.check_output(['xdotool', *args], text=True, timeout=2).strip()
    xid=xdo('getwindowfocus')
    def guard():
        if xdo('getwindowfocus') != xid or xdo('getwindowname',xid) != 'Select Filament':
            raise RuntimeError('Selector lost X11 focus')
    def walk(node, depth=0):
        if depth>30: return
        yield node
        for i in range(node.get_child_count()):
            child=node.get_child_at_index(i)
            if child is not None: yield from walk(child,depth+1)
    def bounds(node):
        r=node.get_component_iface().get_extents(Atspi.CoordType.SCREEN)
        return (r.x,r.y,r.width,r.height)
    def result(status,attempts=0):
        print('AMS_SCROLL_RESULT '+json.dumps({'status':status,'jumps':attempts},separators=(',',':')),flush=True)
    guard()
    # Exact label, enclosing selector and both rectangles must agree with
    # the fresh Pelorus tree. Do not operate on similarly named other panes.
    matches=[]
    desktop=Atspi.get_desktop(0)
    # Top-level AT-SPI windows are normally direct children of applications.
    # Limit discovery depth rather than walking every unrelated control.
    def dialogs(node, depth=0):
        if node.get_name()=='Select Filament':
            yield node; return
        if depth>=3: return
        for i in range(node.get_child_count()):
            child=node.get_child_at_index(i)
            if child is not None: yield from dialogs(child,depth+1)
    for dialog in dialogs(desktop):
        for node in walk(dialog):
            if node.get_role_name()!='label' or node.get_name()!=profile: continue
            if bounds(node)!=tuple(expected_target): continue
            parent=node.get_parent()
            while parent is not None:
                if parent.get_role_name()=='scroll pane':
                    if bounds(parent)==tuple(expected_pane): matches.append((node,parent))
                    break
                if parent.get_name()=='Select Filament': break
                parent=parent.get_parent()
    if len(matches)!=1:
        guard(); result('unsupported'); return
    target,pane=matches[0]
    bars=[]
    for node in walk(pane):
        if node.get_role_name()!='scroll bar' or 'Value' not in node.get_interfaces(): continue
        v=node.get_value_iface(); lo=v.get_minimum_value(); hi=v.get_maximum_value()
        if math.isfinite(lo) and math.isfinite(hi) and hi>lo: bars.append((v,lo,hi))
    if len(bars)!=1:
        guard(); result('unsupported'); return
    v,lo,hi=bars[0]
    guard()
    if bounds(target)!=tuple(expected_target) or bounds(pane)!=tuple(expected_pane):
        raise RuntimeError('Target changed before direct scroll')
    status,attempts=jump(lambda:bounds(target),lambda:bounds(pane),v.get_current_value,v.set_current_value,guard,lo,hi)
    guard(); result(status,attempts)

if __name__=='__main__':
    main()
