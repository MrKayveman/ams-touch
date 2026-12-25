"""Read-only print-control recognition using Bambu Studio SVG geometry."""
import base64
import cv2
import numpy as np
from .nozzle import corroborate, read_nozzle

# BambuStudio v02.09.02.62 resources/images/print_control_{pause,stop,resume}.svg
# Active colors and normalized shape proportions. Hover variants use the same
# proportions/colors. Disabled gray icons cannot establish printer idle.
def components(mask):
    count,_,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    for x,y,w,h,area in stats[1:count]:
        if 5<=h<=64 and 1<=w<=64 and area>=5:
            yield (int(x),int(y),int(w),int(h),float(area)/(w*h))


def classify(image):
    """Classify the full Device screenshot; unknown is never authorization."""
    if image is None or image.ndim!=3 or image.shape[2]!=3 or min(image.shape[:2])<200:
        return {'state':'unknown','reason':'Invalid screenshot'}
    h,w=image.shape[:2]
    # Print controls are in the lower-left printing progress region, not the
    # AMS, camera or toolbar. Unsupported layouts may produce unknown.
    x0,y0=int(w*.12),int(h*.65)
    roi=image[y0:int(h*.99),x0:int(w*.74)]
    b,g,r=np.moveaxis(roi.astype(np.int16),-1,0)
    orange=(r>110)&(r-g>20)&(g-b>15)&(g>45)
    red=(r>100)&(r-g>40)&(r-b>35)&(abs(g-b)<65)
    green=(g>95)&(g-r>35)&(g-b>20)
    # Pause SVG: two tall rectangles, each width/height .20, separated by
    # three rectangle widths. Stop SVG: filled square. Resume: right triangle.
    bars=[c for c in components(orange) if .10<=c[2]/c[3]<=.42 and c[4]>=.58]
    pauses=[]
    for a in bars:
        for z in bars:
            if a[0]<z[0] and abs(a[1]-z[1])<=max(2,a[3]*.24) and .72<=z[3]/a[3]<=1.35 and .55<=(z[0]-a[0])/a[3]<=1.05:
                pauses.append((a[0],a[1],z[0]+z[2]-a[0],max(a[3],z[3]),1.0))
    stops=[c for c in components(red) if .72<=c[2]/c[3]<=1.38 and c[4]>=.75]
    resumes=[]
    for c in components(green):
        x,y,cw,ch,fill=c
        if .65<=cw/ch<=1.35 and .32<=fill<=.72:
            p=green[y:y+ch,x:x+cw]; mid=max(1,cw//2)
            if p[:,:mid].mean()>p[:,mid:].mean()+.20: resumes.append(c)
    def paired(left,right):
        x,y,cw,ch,_=left; xx,yy,ww,hh,_=right
        return .65<=hh/ch<=1.65 and abs((y+ch/2)-(yy+hh/2))<=max(3,ch*.4) and 0<xx-(x+cw)<=ch*3
    running=[(a,z) for a in pauses for z in stops if paired(a,z)]
    paused=[(a,z) for a in resumes for z in stops if paired(a,z)]
    if running and not paused: state,reason='running','Active pause and stop SVG shapes'
    elif paused and not running: state,reason='paused','Active resume and stop SVG shapes'
    elif pauses or stops or running or paused: state,reason='busy','Active control candidate; state uncertain'
    else: state,reason='unknown','No verified active controls; not evidence of idle'
    return {'state':state,'reason':reason,'pause_candidates':len(pauses),'stop_candidates':len(stops),'resume_candidates':len(resumes)}


def inspect(client,detection=None):
    """Read only: require a clear focused Device view, then inspect screenshot."""
    from .vision import detect
    try:
        if detection is not None and client.desktop()!=detection[0]:
            detection=None
        before,_,slots=detect(client) if detection is None else detection
        encoded=client.tool('screenshot')['image']
        if encoded.startswith('data:'): encoded=encoded.split(',',1)[1]
        image=cv2.imdecode(np.frombuffer(base64.b64decode(encoded),np.uint8),cv2.IMREAD_COLOR)
        if client.desktop()!=before: return corroborate({'state':'unknown','reason':'Desktop changed'},None)
        # Layout validation uses the already recognized first AMS edit icon.
        ox,oy,dw,dh=before['outputs'][0]['rect']
        a1=slots['A1']
        anchor=((a1['x']-ox)/dw,(a1['y']-oy)/dh)
        return corroborate(classify(image),read_nozzle(image,anchor))
    except Exception:
        return corroborate({'state':'unknown','reason':'Device view unavailable or uncertain'},None)
