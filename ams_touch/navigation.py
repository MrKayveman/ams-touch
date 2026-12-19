"""Locate the Device navigation tab, not arbitrary 'Device' text or coordinates."""
import base64
import csv
import io
import subprocess

import numpy as np

ANCHORS = ('Prepare', 'Preview', 'Device', 'Project')
ROLES = {'page tab', 'push button', 'button', 'label'}


def bounds(rect):
    x, y, w, h = (rect[k] for k in ('x', 'y', 'w', 'h'))
    if w <= 0 or h <= 0:
        raise ValueError('Empty bounds')
    return x, y, x + w, y + h


def inside(box, area):
    return area[0] <= box[0] < box[2] <= area[2] and area[1] <= box[1] < box[3] <= area[3]


def center(box):
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


def ordered_row(boxes, tolerance):
    centers = [center(b) for b in boxes]
    gaps = [b[0] - a[0] for a, b in zip(centers, centers[1:])]
    return (all(a[2] < b[0] for a, b in zip(boxes, boxes[1:]))
            and max(c[1] for c in centers) - min(c[1] for c in centers) <= tolerance
            and min(gaps) > 0 and max(gaps) <= 2.2 * min(gaps))


def walk(node):
    yield node
    for child in node.get('children', []):
        yield from walk(child)


def accessible_tab(tree, header):
    """Return (point, decisive). A disabled/ambiguous target may not be bypassed."""
    candidates = {name: [] for name in ANCHORS}
    for n in walk(tree):
        name = n.get('name')
        if name not in candidates or n.get('role') not in ROLES:
            continue
        try:
            b = bounds(n['bounds'])
        except (KeyError, TypeError, ValueError):
            # A named target with unusable geometry is not safe to click.
            if name == 'Device':
                return None, True
            continue
        if inside(b, header) and n.get('states', {}).get('showing'):
            candidates[name].append((n, b))
    targets = candidates['Device']
    if len(targets) > 1 or any(not n.get('states', {}).get('enabled') or
                               n.get('states', {}).get('selected') or
                               n.get('states', {}).get('checked')
                               for n, _ in targets):
        return None, True
    if all(len(candidates[name]) == 1 for name in ANCHORS):
        boxes = [candidates[name][0][1] for name in ANCHORS]
        if ordered_row(boxes, 20):
            return [round(v) for v in center(boxes[2])], True
    return None, False


def parse_toolbar(tsv, width, height, highlighted=None):
    """Require four exact, unique, aligned toolbar words; OCR cannot act alone."""
    rows = {}
    for r in csv.DictReader(io.StringIO(tsv), delimiter='\t'):
        name = r.get('text', '').strip()
        if r.get('level') != '5' or name not in ANCHORS:
            continue
        try:
            conf = float(r['conf'])
            x,y,w,h = (int(r[k]) for k in ('left','top','width','height'))
        except (ValueError, KeyError, TypeError):
            return None
        box = (x,y,x+w,y+h)
        if not inside(box,(0,0,width,height)):
            return None
        key = tuple(r.get(k) for k in ('page_num','block_num','par_num','line_num'))
        rows.setdefault(key, []).append((name,box,conf))
    matches = []
    for entries in rows.values():
        if len(entries)!=4 or {e[0] for e in entries} != set(ANCHORS):
            continue
        by_name = {e[0]: (e[1],e[2]) for e in entries}
        boxes = [by_name[name][0] for name in ANCHORS]
        # Any selected non-Device tab (not just Prepare) can be difficult to
        # OCR against its green background. Allow exactly one low-confidence
        # anchor only when the screenshot independently identifies its highlight.
        # Device itself always needs strong evidence and must not be selected.
        if by_name['Device'][1] < 60:
            continue
        weak = [n for n in ANCHORS if n != 'Device' and by_name[n][1] < 60]
        if weak and (len(weak) != 1 or by_name[weak[0]][1] < 15
                     or highlighted is None or not highlighted(by_name[weak[0]][0])):
            continue
        if ordered_row(boxes, height*.20):
            matches.append(boxes[2])
    return matches[0] if len(matches)==1 else None


def green_pixels(image):
    c=image.astype(np.int16)
    return (c[:,:,1]>c[:,:,0]+20)&(c[:,:,1]>c[:,:,2]+20)


def tab_highlight(image, box):
    """OCR boxes are in 3x pixels. Check the surrounding original screenshot."""
    x,y=(round(v/3) for v in center(box))
    sample=image[max(0,y-8):y+9,max(0,x-24):x+25]
    green=green_pixels(sample)
    return bool(green.size and green.mean()>.35)


def toolbar_pgm(image, contrast=False):
    gray = image.astype(np.float32).mean(axis=2)
    low, high = gray.min(), gray.max()
    if high - low < 12:
        return None
    if contrast:
        # For the tested dark theme, attenuate the colored tab fill without
        # throwing away its lighter anti-aliased label. The normal pass is
        # retained for light themes and layouts without green highlighting.
        green=green_pixels(image)
        bright=gray.max()
        if not green.any() or np.median(gray)>127:
            return None
        floor=float(np.median(gray[green]))
        if bright-floor<20:
            return None
        gray=(255-np.clip((gray-floor)*255/(bright-floor),0,255)).astype(np.uint8)
    else:
        gray = ((gray-low)*255/(high-low)).astype(np.uint8)
        if np.median(gray)<127:
            gray=255-gray
    h,w = gray.shape
    xs=(np.arange(w*3)+.5)/3-.5
    ys=(np.arange(h*3)+.5)/3-.5
    up=np.array([np.interp(xs,np.arange(w),row) for row in gray])
    up=np.array([np.interp(ys,np.arange(h),col) for col in up.T]).T.round().astype(np.uint8)
    return f'P5\n{w*3} {h*3}\n255\n'.encode('ascii')+up.tobytes()


def ocr_tab(image):
    """Find Device independent of the selected page, without blind coordinates."""
    h,w=image.shape[:2]
    # Both OCR passes use the same four exact, ordered labels and confidence
    # rules. The second is only a visual-contrast fallback, never a guess.
    for contrast in (False, True):
        pgm=toolbar_pgm(image,contrast=contrast)
        if pgm is None:
            continue
        try:
            result=subprocess.run(
                ['tesseract','stdin','stdout','--psm','6','-l','eng','tsv'],
                input=pgm,capture_output=True,timeout=5,check=False)
        except (OSError,subprocess.TimeoutExpired):
            return None
        if result.returncode:
            return None
        box=parse_toolbar(result.stdout.decode('utf-8',errors='replace'),w*3,h*3,
                          highlighted=lambda b:tab_highlight(image,b))
        if box is None:
            continue
        # An already selected Device with no detectable AMS must not be clicked.
        if tab_highlight(image,box):
            return None
        return tuple(round(v/3) for v in center(box))
    return None


def locate_device_tab(client, desktop, main_id):
    """Prefer accessibility; otherwise inspect only a bounded toolbar crop."""
    try:
        tree=client.tree(main_id)
        x,y,x2,y2=bounds(tree['rect'])
        ox,oy,dw,dh=desktop['outputs'][0]['rect']
        screen=(ox,oy,ox+dw,oy+dh)
        if not inside((x,y,x2,y2),screen):
            return None
        # Only the top-left navigation toolbar, not the page body or print controls.
        header=(x,y,min(x2,x+max(1000,round((x2-x)*.5))), min(y2,y+90))
        point,decisive=accessible_tab(tree['tree'],header)
        if decisive:
            return point
        import cv2
        encoded=client.tool('screenshot')['image']
        if encoded.startswith('data:'):
            encoded=encoded.split(',',1)[1]
        image=cv2.imdecode(np.frombuffer(base64.b64decode(encoded),np.uint8),cv2.IMREAD_COLOR)
        if image is None:
            return None
        sx,sy=image.shape[1]/dw,image.shape[0]/dh
        if abs(sx/sy-1)>.03:
            return None
        px1,py1,px2,py2=(round((header[0]-ox)*sx),round((header[1]-oy)*sy),
                         round((header[2]-ox)*sx),round((header[3]-oy)*sy))
        if not inside((px1,py1,px2,py2),(0,0,image.shape[1],image.shape[0])):
            return None
        point=ocr_tab(image[py1:py2,px1:px2])
        if point is None:
            return None
        x,y=round(ox+(point[0]+px1)/sx),round(oy+(point[1]+py1)/sy)
        if header[0]<=x<header[2] and header[1]<=y<header[3]:
            return [x,y]
    except Exception:
        # Unavailable or malformed accessibility/screenshot/OCR data is not a
        # license to guess the coordinates of a printer control.
        return None
    return None
