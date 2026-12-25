"""Detector ported from the live-tested development script; one AMS + external spool."""
import base64
import cv2
import numpy as np
from .timing import timed

def walk(node):
    yield node
    for child in node.get('children', []):
        yield from walk(child)

def pencil_mask():
    s = 8
    mask = np.zeros((21*s, 19*s), np.uint8)
    for polygon in [[(1.064,9.280),(1.075,11.392),(3.215,11.403)],
                    [(1.076,9.29),(3.204,11.391),(12.606,2.112),(10.478,0.011)]]:
        points = np.rint((np.array(polygon)+3)*s).astype(np.int32)
        cv2.fillPoly(mask,[points],255)
    a=(int(5.05957*s),int(16.4785*s)); b=(15*s,a[1])
    cv2.line(mask,a,b,255,2*s)
    cv2.circle(mask,a,s,255,-1); cv2.circle(mask,b,s,255,-1)
    return mask

def match_icons(gray):
    mask=pencil_mask(); hits=[]
    for scale in np.arange(.65,2.51,.05):
        t=cv2.resize(mask,(round(19*scale),round(21*scale)),interpolation=cv2.INTER_AREA)
        if t.shape[0]>gray.shape[0] or t.shape[1]>gray.shape[1]: continue
        scores=np.abs(cv2.matchTemplate(gray,t,cv2.TM_CCOEFF_NORMED))
        maxima=cv2.dilate(scores,np.ones((7,7),np.uint8))
        ys,xs=np.where((scores>=.80)&(scores==maxima))
        for y,x in zip(ys,xs):
            hits.append((float(scores[y,x]),float(x+t.shape[1]/2),float(y+t.shape[0]/2),float(scale)))
    unique=[]
    for h in sorted(hits,reverse=True):
        if all(np.hypot(h[1]-k[1],h[2]-k[2])>10*max(h[3],k[3]) for k in unique): unique.append(h)
    unique.sort(key=lambda h:h[1])
    if len(unique)!=5: raise RuntimeError(f'Expected five edit icons; found {len(unique)}')
    gaps=np.diff([h[1] for h in unique]); spacing=float(np.median(gaps[:3]))
    if not all(abs(g-spacing)<spacing*.15 for g in gaps[:3]): raise RuntimeError('Unexpected AMS spacing')
    if gaps[3]<spacing*1.5: raise RuntimeError('External spool not distinguishable')
    if np.ptp([h[2] for h in unique])>spacing*.15: raise RuntimeError('Edit icons not aligned')
    return unique

class AMSViewportError(RuntimeError):
    """The visible AMS viewport cannot safely support icon detection."""


def visible_viewport(roi, output_rect, image_shape):
    """Intersect a desktop-space viewport with the screenshot, at its actual scale."""
    ox,oy,dw,dh=output_rect
    ih,iw=image_shape[:2]
    if min(dw,dh,iw,ih,roi['w'],roi['h'])<=0:
        raise AMSViewportError('Invalid AMS viewport or display dimensions')
    sx=iw/dw; sy=ih/dh
    if abs(sx/sy-1)>.03:
        raise AMSViewportError('Unexpected screenshot scaling')
    x1=round((roi['x']-ox)*sx); y1=round((roi['y']-oy)*sy)
    x2=round((roi['x']+roi['w']-ox)*sx); y2=round((roi['y']+roi['h']-oy)*sy)
    raw=(x1,y1,x2,y2)
    visible=(max(0,x1),max(0,y1),min(iw,x2),min(ih,y2))
    a,b,c,d=visible
    if not (0<=a<c<=iw and 0<=b<d<=ih):
        raise AMSViewportError('AMS viewport has no visible area')
    return visible,sx,sy,visible!=raw


def detect(client):
    desktop=client.desktop()
    main=[w for w in desktop['windows'] if w['app_id']=='BambuStudio' and w['parent'] is None and w['focused'] and w['mapped']]
    if len(main)!=1 or len(desktop['outputs'])!=1: raise RuntimeError('Focus main Bambu Studio Device tab; one display required')
    if any(w['app_id']=='BambuStudio' and w['parent'] is not None and w['mapped'] for w in desktop['windows']):
        raise RuntimeError('Close existing Bambu Studio dialogs')
    wid=main[0]['id']; tree=client.tree(wid)
    panes=[n['bounds'] for n in walk(tree['tree']) if n['role']=='viewport' and n['states']['showing']]
    if len(panes)!=2: raise RuntimeError('Unexpected Device tab layout')
    roi=max(panes,key=lambda p:p['y'])
    with timed('Detection screenshot transfer'):
        encoded=client.tool('screenshot')['image']
    if encoded.startswith('data:'): encoded=encoded.split(',',1)[1]
    image=cv2.imdecode(np.frombuffer(base64.b64decode(encoded),np.uint8),cv2.IMREAD_COLOR)
    if image is None: raise RuntimeError('Screenshot decoding failed')
    ox,oy,dw,dh=desktop['outputs'][0]['rect']
    (x1,y1,x2,y2),sx,sy,clipped=visible_viewport(roi,(ox,oy,dw,dh),image.shape)
    if clipped:
        print('Detection: AMS viewport partially outside screen; matching only visible area.',flush=True)
    gray=cv2.cvtColor(image[y1:y2,x1:x2],cv2.COLOR_BGR2GRAY)
    slots={}
    with timed('Detection image matching'):
        try:
            hits=match_icons(gray)
        except RuntimeError as exc:
            if clipped:
                raise AMSViewportError('Clipped AMS viewport: all five edit icons must be visible and aligned') from exc
            raise
    if clipped and (len(hits)!=5 or any(h[0]<.90 for h in hits[:4])):
        raise AMSViewportError('Clipped AMS viewport: edit icon confidence insufficient')
    for name,(score,x,y,scale) in zip(['A1','A2','A3','A4','External'],hits):
        px=round((x+x1)/sx+ox); py=round((y+y1)/sy+oy)
        if not (0<=x<x2-x1 and 0<=y<y2-y1 and ox<=px<ox+dw and oy<=py<oy+dh):
            raise AMSViewportError('AMS edit icon outside visible desktop')
        slots[name]={'x':px,'y':py,'similarity':round(score,4)}
    return desktop,wid,slots
