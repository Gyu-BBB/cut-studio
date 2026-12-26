"""Opt-in, bounded multi-anchor similarity tracking. No learned model or drift.

Every anchor keeps its initial template. A successful frame requires several
independent, spatially distributed observations of the same similarity pose.
Occluded or ambiguous anchors can be ignored, but an insufficient/competing
consensus refuses the whole operation; no predicted output is emitted.
"""
import math
import statistics
import subprocess
import threading
import time
from itertools import combinations

from mask_tracking import FPS, TrackingFailure

FAIL='다중 영역 추적 근거가 부족해 마스크를 변경하지 않았어요.'
INVALID='다중 영역 추적은 0.67~6초의 사각형·타원 영상 마스크에서 사용할 수 있어요.'
MATCH=.78
MARGIN=.08
COMPETITOR=.70
RESIDUAL=1.75
SEARCH=10
MAX_FRAMES=36
MAX_PATCH_SAMPLES=9_000_000
MAX_CALL_SECONDS=30
MAX_ANALYSIS_SECONDS=12
ANALYSIS_GATE=threading.BoundedSemaphore(1)
BUDGET_FAIL='다중 영역 추적의 시간 또는 작업량 제한을 초과해 마스크를 변경하지 않았어요.'
BUSY='다른 다중 영역 추적이 진행 중이에요. 완료 후 다시 시도하세요.'
CYCLE_INVALID='왕복 검증 추적은 0.67~3초의 사각형·타원 영상 마스크에서 사용할 수 있어요.'
CYCLE_FAIL='앞뒤 프레임의 왕복 추적이 일치하지 않아 마스크를 변경하지 않았어요.'
CYCLE_SEARCH=6
CYCLE_MATCH=.82
CYCLE_RETURN=1.5
CYCLE_MAX_DURATION=3
CYCLE_TAIL_EPSILON=1e-9  # seconds, floating-point boundary noise only


def cycle_span(source_in,duration,asset_duration):
    # Explicit opt-in must cover the requested interval, not an interval
    # silently shortened or clamped by inherited route normalization.
    def finite(v):
        if type(v) not in (int,float):return False
        try:return math.isfinite(v)
        except OverflowError:return False
    if (not all(finite(v) for v in (source_in,duration,asset_duration))
        or not 0<=source_in<=asset_duration or not .67<=duration<=CYCLE_MAX_DURATION
        or duration-(asset_duration-source_in)>CYCLE_TAIL_EPSILON):
        raise ValueError(CYCLE_INVALID)
    return source_in,duration


class Budget:
    def __init__(self,deadline):
        self.deadline=deadline
        self.remaining=MAX_PATCH_SAMPLES
        self.sample=0

    def check(self,work=0):
        self.remaining-=work
        if self.remaining<0 or time.monotonic()>=self.deadline:
            raise TrackingFailure(BUDGET_FAIL,self.sample,'analysisBudget')


def fail(sample,reason):
    raise TrackingFailure(FAIL,sample,reason)


def grid(source_size,aspect):
    if (not isinstance(source_size,(tuple,list)) or len(source_size)!=2 or
        any(type(v) is not int or v<=0 for v in source_size) or
        type(aspect) not in (int,float) or not .5<=aspect<=2.4 or
        abs(source_size[0]/source_size[1]-aspect)>1e-6):
        fail(None,'seedResolution')
    w=min(192,source_size[0],int(source_size[1]*aspect))
    h=round(w/aspect)
    if w<96 or h<54 or h>384 or h>source_size[1]:fail(None,'seedResolution')
    return w,h


def geometry(w,h,x,y,width,height):
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in (x,y,width,height)):
        fail(None,'seedResolution')
    rx=min(30,int(width*w*.43));ry=min(30,int(height*h*.43))
    if min(rx,ry)<9:fail(None,'seedResolution')
    cx=x*w-.5;cy=y*h-.5
    if not (rx+1<=cx<w-rx-1 and ry+1<=cy<h-ry-1):fail(None,'seedBoundary')
    radius=min(4,max(2,min(rx,ry)//4))
    # One centre and six ring anchors. Adjacent patches do not overlap
    # significantly, and the entire seed footprint stays inside the
    # user's ellipse even if a rectangle was selected.
    loc=[(0.,0.)]+[(round(.60*rx*math.cos(i*math.pi/3),3),
                    round(.60*ry*math.sin(i*math.pi/3),3)) for i in range(6)]
    offsets=[(i,j) for j in range(-radius,radius+1) for i in range(-radius,radius+1)]
    if any(((dx+i)/rx)**2+((dy+j)/ry)**2>1 for dx,dy in loc for i,j in offsets):fail(None,'seedResolution')
    return cx,cy,rx,ry,loc,offsets


def pose_xy(p,dx,dy,anis):
    x,y,a,b=p
    return x+a*dx-b*dy*anis,y+(b*dx+a*dy*anis)/anis


def sample_patch(frame,w,h,px,py,a,b,anis,offsets,*,budget=None):
    if budget is not None:budget.check(len(offsets))
    vals=[]
    for i,j in offsets:
        x=px+a*i-b*j*anis;y=py+(b*i+a*j*anis)/anis
        if not (0<=x<w-1 and 0<=y<h-1):return None
        u=int(x);v=int(y);fx=x-u;fy=y-v;k=v*w+u
        vals.append((frame[k]*(1-fx)+frame[k+1]*fx)*(1-fy)+(frame[k+w]*(1-fx)+frame[k+w+1]*fx)*fy)
    return vals


def normal_template(vals):
    if vals is None or statistics.pstdev(vals)<12:return None
    mean=sum(vals)/len(vals);v=[x-mean for x in vals]
    norm=math.sqrt(sum(x*x for x in v))
    return tuple(x/norm for x in v)


def score(vals,ref):
    if vals is None:return -1.
    total=sum(vals);variance=sum(v*v for v in vals)-total*total/len(vals)
    if variance<36*len(vals):return -1.
    return sum(a*b for a,b in zip(vals,ref))/math.sqrt(variance)


def match(frame,w,h,p,anchor,anis,offsets,*,budget=None):
    dx,dy,ref=anchor;px,py=pose_xy(p,dx,dy,anis)
    _,_,a,b=p
    # Use prior accepted local rotation/scale, not an updated template.
    # Full bounded integer-displacement search around the fractional anchor
    # avoids losing odd-pixel motions on one checkerboard sampling phase.
    visited={}
    def add(x,y):
        if abs(x-px)>SEARCH or abs(y-py)>SEARCH:return
        if (x,y) not in visited:
            visited[x,y]=score(sample_patch(frame,w,h,x,y,a,b,anis,offsets,budget=budget),ref)
    for j in range(-SEARCH,SEARCH+1):
        for i in range(-SEARCH,SEARCH+1):add(px+i,py+j)
    if not visited:return None
    bx,by=max(visited,key=lambda pt:visited[pt]);best=visited[bx,by]
    far=max((q for (x,y),q in visited.items() if math.hypot(x-bx,y-by)>=5),default=-1.)
    if best<MATCH or (far>COMPETITOR and best-far<MARGIN):return None
    return bx,by,best


def reverse_match(previous_frame,w,h,previous,anchor,current_ref,anis,offsets,*,budget):
    # Template now comes from the independently sampled accepted current
    # frame, not the initial seed. Search the preceding observed frame using
    # its own scale/rotation. An inconsistent or competing backward match
    # never produces a new forward pose.
    dx,dy,_=anchor;px,py=pose_xy(previous,dx,dy,anis);a,b=previous[2:]
    visited={}
    for j in range(-CYCLE_SEARCH,CYCLE_SEARCH+1):
        for i in range(-CYCLE_SEARCH,CYCLE_SEARCH+1):
            xx,yy=px+i,py+j
            visited[xx,yy]=score(sample_patch(previous_frame,w,h,xx,yy,a,b,anis,offsets,budget=budget),current_ref)
    bx,by=max(visited,key=visited.get);best=visited[bx,by]
    far=max((q for (xx,yy),q in visited.items() if math.hypot(xx-bx,(yy-by)*anis)>=4),default=-1.)
    if best<CYCLE_MATCH or (far>COMPETITOR and best-far<MARGIN):return None
    if math.hypot(bx-px,(by-py)*anis)>CYCLE_RETURN:return None
    return bx,by,best


def cycle_indices(previous_frame,current_frame,w,h,previous,current,anchors,checked,previous_checked,anis,offsets,*,budget):
    # Do not use a previously unobserved/occluded anchor as cycle evidence.
    # Current and previous local templates use their own poses. The initial
    # seed remains the immutable forward reference in the old analyzer.
    verified=[]
    for i in checked:
        if i not in previous_checked:continue
        dx,dy,_=anchors[i];px,py=pose_xy(current,dx,dy,anis)
        ref=normal_template(sample_patch(current_frame,w,h,px,py,current[2],current[3],anis,offsets,budget=budget))
        if ref is not None and reverse_match(previous_frame,w,h,previous,anchors[i],ref,anis,offsets,budget=budget) is not None:
            verified.append(i)
    return verified


def distributed(anchors,indices,rx,ry):
    if len(indices)<4:return False
    points=[anchors[i][:2] for i in indices]
    xs,ys=zip(*points)
    if max(xs)-min(xs)<.65*rx or max(ys)-min(ys)<.65*ry:return False
    # Refuse nearly collinear observations (translation may be measurable,
    # but a scale/rotation estimate from them is not robust).
    area=max(abs((q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])) for p,q,r in combinations(points,3))
    return area>=.20*rx*ry


def fit(anchors,matches,indices,anis):
    # Least-squares similarity in aspect-correct image coordinates:
    # x' = tx+a*x-b*y, y' = ty+b*x+a*y.
    source=[(anchors[i][0],anchors[i][1]*anis) for i in indices]
    target=[(matches[i][0],matches[i][1]*anis) for i in indices]
    sx=sum(x for x,y in source)/len(source);sy=sum(y for x,y in source)/len(source)
    tx=sum(x for x,y in target)/len(target);ty=sum(y for x,y in target)/len(target)
    den=sum((x-sx)**2+(y-sy)**2 for x,y in source)
    if den<1:return None
    a=sum((x-sx)*(u-tx)+(y-sy)*(v-ty) for (x,y),(u,v) in zip(source,target))/den
    b=sum((x-sx)*(v-ty)-(y-sy)*(u-tx) for (x,y),(u,v) in zip(source,target))/den
    return tx-a*sx+b*sy,(ty-b*sx-a*sy)/anis,a,b


def angle_scale(p):
    return math.degrees(math.atan2(p[3],p[2])),math.hypot(p[2],p[3])


def valid(p,previous,w,h):
    if p is None or not all(math.isfinite(v) for v in p):return False
    angle,scale=angle_scale(p);old_angle,old_scale=angle_scale(previous)
    return (0<=p[0]<w-1 and 0<=p[1]<h-1 and -90<=angle<=90 and .65<=scale<=1.65
            and math.hypot(p[0]-previous[0],p[1]-previous[1])<=14
            and abs(angle-old_angle)<=15 and abs(scale-old_scale)<=.16)


def residuals(p,anchors,matches,anis):
    out={}
    for i,(x,y,q) in matches.items():
        px,py=pose_xy(p,*anchors[i][:2],anis)
        error=math.hypot(x-px,(y-py)*anis)
        if error<=RESIDUAL:out[i]=error
    return out


def consensus(anchors,matches,previous,rx,ry,w,h,anis,*,budget=None):
    # Count against the original textured anchors, not just this frame's
    # successful matches. At least two-thirds, four patches and broad 2-D
    # support are required. Missing/occluded patches never become evidence.
    minimum=max(4,math.ceil(len(anchors)*2/3))
    if len(matches)<minimum:return None,'weakMatch'
    models=[]
    for i,j in combinations(matches,2):
        if budget is not None:budget.check(1)
        if math.dist(anchors[i][:2],anchors[j][:2])<7:continue
        p=fit(anchors,matches,(i,j),anis)
        if not valid(p,previous,w,h):continue
        inliers=residuals(p,anchors,matches,anis)
        if len(inliers)<minimum or not distributed(anchors,inliers,rx,ry):continue
        p=fit(anchors,matches,tuple(inliers),anis)
        if not valid(p,previous,w,h):continue
        inliers=residuals(p,anchors,matches,anis)
        if len(inliers)<minimum or not distributed(anchors,inliers,rx,ry):continue
        merit=(len(inliers),sum(matches[k][2] for k in inliers),-sum(inliers.values()))
        models.append((merit,p,inliers))
    if not models:return None,'weakMatch'
    models.sort(key=lambda row:row[0],reverse=True)
    merit,p,inliers=models[0];angle,scale=angle_scale(p)
    # A competing, equally supported but physically different pose is not
    # resolved by arbitrary tie-breaking. Numerically close fits are one pose.
    for other,q,_ in models[1:]:
        if other[0]<merit[0]:break
        qa,qs=angle_scale(q)
        if math.hypot(p[0]-q[0],p[1]-q[1])>2.5 or abs(angle-qa)>4 or abs(scale-qs)>.06:
            return None,'ambiguous'
    return (p,inliers,minimum),None


def analyze(frames,w,h,aspect,duration,x,y,width,height,*,budget=None,cycle_check=False):
    if (type(w) is not int or type(h) is not int or not 96<=w<=192 or not 54<=h<=384
        or type(aspect) not in (int,float) or not .5<=aspect<=2.4
        or abs(h-round(w/aspect))>1):fail(None,'seedResolution')
    cx,cy,rx,ry,loc,offsets=geometry(w,h,x,y,width,height)
    if (type(duration) not in (int,float) or not .67<=duration<=6):raise ValueError(INVALID)
    if type(cycle_check) is not bool or cycle_check and duration>CYCLE_MAX_DURATION:raise ValueError(CYCLE_INVALID)
    expected=math.ceil(duration*FPS)
    if (not 4<=expected<=MAX_FRAMES or len(frames)!=expected or
        any(len(f)!=w*h for f in frames)):raise ValueError(FAIL)
    if budget is None:budget=Budget(time.monotonic()+MAX_ANALYSIS_SECONDS)
    budget.check()
    anis=w/(h*aspect);anchors=[]
    for dx,dy in loc:
        ref=normal_template(sample_patch(frames[0],w,h,cx+dx,cy+dy,1.,0.,anis,offsets,budget=budget))
        if ref is not None:anchors.append((dx,dy,ref))
    if not distributed(anchors,range(len(anchors)),rx,ry):fail(0,'weakSeed')
    points=[(cx,cy,1.,0.)]
    previous_checked=set(range(len(anchors)))
    for frame in frames[1:]:
        budget.sample=len(points);budget.check()
        last=points[-1]
        matches={i:m for i,anchor in enumerate(anchors) if (m:=match(frame,w,h,last,anchor,anis,offsets,budget=budget)) is not None}
        result,reason=consensus(anchors,matches,last,rx,ry,w,h,anis,budget=budget)
        if reason:fail(len(points),reason)
        p,inliers,minimum=result
        # Verify every accepted anchor under the newly fitted transform,
        # rather than trusting local matches made under the preceding pose.
        checked=[]
        for i in inliers:
            dx,dy,ref=anchors[i];px,py=pose_xy(p,dx,dy,anis)
            if score(sample_patch(frame,w,h,px,py,p[2],p[3],anis,offsets,budget=budget),ref)>=MATCH:
                checked.append(i)
        if len(checked)<minimum or not distributed(anchors,checked,rx,ry):fail(len(points),'weakMatch')
        if cycle_check:
            backward=cycle_indices(frames[len(points)-1],frame,w,h,last,p,anchors,checked,previous_checked,anis,offsets,budget=budget)
            if len(backward)<minimum or not distributed(anchors,backward,rx,ry):
                raise TrackingFailure(CYCLE_FAIL,len(points),'cycleInconsistent')
            # Newly observed anchors may participate on the next transition
            # only if actually forward-verified in this frame.
            previous_checked=set(checked)
        points.append(p)
    budget.check()
    picks=sorted({round(i*(len(points)-1)/min(14,len(points)-1)) for i in range(min(14,len(points)-1)+1)})
    keys=[];similarity=[]
    for i in picks:
        p=points[i];a,s=angle_scale(p)
        keys.append({'t':i/(FPS*duration),'x':(p[0]+.5)/w,'y':(p[1]+.5)/h,'ease':'linear'})
        similarity.append({'t':i/(FPS*duration),'angle':a,'scale':s})
    budget.check()
    return keys,similarity


def track(ffmpeg,source,options,src,duration,x,y,width,height,aspect,*,source_size=None,cycle_check=False):
    if type(duration) not in (int,float) or not .67<=duration<=6:raise ValueError(INVALID)
    if type(cycle_check) is not bool or cycle_check and duration>CYCLE_MAX_DURATION:raise ValueError(CYCLE_INVALID)
    w,h=grid(source_size,aspect);geometry(w,h,x,y,width,height)
    if not ANALYSIS_GATE.acquire(blocking=False):raise ValueError(BUSY)
    try:
        deadline=time.monotonic()+MAX_CALL_SECONDS
        max_frames=math.ceil(duration*FPS);area=w*h
        args=[ffmpeg,'-v','error','-nostdin',*options,'-ss',str(src),'-t',str(duration),'-i',str(source),
              '-an','-vf',f'fps={FPS}:round=up,scale={w}:{h}:flags=area,format=gray','-frames:v',str(max_frames),
              '-f','rawvideo','-']
        try:p=subprocess.run(args,capture_output=True,timeout=25)
        except subprocess.TimeoutExpired:raise TrackingFailure(BUDGET_FAIL,None,'analysisBudget') from None
        # Exact terminal sample coverage: never hold a partially observed
        # mask pose across a truncated decode or an unobserved clip tail.
        if p.returncode or len(p.stdout)!=max_frames*area:raise ValueError(FAIL)
        budget=Budget(min(deadline,time.monotonic()+MAX_ANALYSIS_SECONDS));budget.check()
        frames=[memoryview(p.stdout)[i:i+area] for i in range(0,len(p.stdout),area)]
        if cycle_check:return analyze(frames,w,h,aspect,duration,x,y,width,height,budget=budget,cycle_check=True)
        return analyze(frames,w,h,aspect,duration,x,y,width,height,budget=budget)
    finally:
        ANALYSIS_GATE.release()
