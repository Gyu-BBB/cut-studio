"""Opt-in bounded similarity tracking and mask alpha (no extra dependencies)."""
import math
import statistics
import subprocess
from mask_tracking import FPS, TrackingFailure


def normalize(value):
    if not isinstance(value,list) or not 2 <= len(value) <= 15:
        return None
    out=[]
    for row in value:
        if not isinstance(row,dict):
            return None
        t,a,s=(row.get(k) for k in ('t','angle','scale'))
        if any(type(v) not in (float,int) or not lo <= v <= hi for v,lo,hi in
               ((t,0,1),(a,-90,90),(s,.65,1.65))):
            return None
        t=round(t,8)
        if out and t<=out[-1]['t']:
            return None
        out.append({'t':t,'angle':round(a,6),'scale':round(s,6)})
    return out if out[0]=={'t':0,'angle':0,'scale':1} else None


def alpha_coordinates(keys,start,duration,cx,cy):
    def axis(key):
        result=f'{keys[-1][key]:.9f}'
        for a,b in reversed(list(zip(keys,keys[1:]))):
            lo=start+duration*a['t']; hi=start+duration*b['t']
            delta=b[key]-a[key]
            value=f'{a[key]:.9f}'
            if delta:
                value=f'({value}+({delta:.9f})*clip((T-({lo:.12f}))/{hi-lo:.12f},0,1))'
            result=f'if(lt(T,{hi:.12f}),{value},{result})'
        return result
    # Angle is positive clockwise in image-space coordinates; inverse sample the matte.
    return [f'st(6,({axis("angle")})*PI/180)',f'st(7,{axis("scale")})',
            f'st(8,X+.5-({cx})*W)',f'st(9,Y+.5-({cy})*H)'], \
           '(cos(ld(6))*ld(8)+sin(ld(6))*ld(9))', '(-sin(ld(6))*ld(8)+cos(ld(6))*ld(9))'


MAX_RENDER_PIXELS=90_000_000
FAIL='회전·크기를 안정적으로 추적하지 못해 마스크를 변경하지 않았어요.'


def track(ffmpeg,source,options,src,duration,x,y,mask_width,mask_height,aspect,*,source_size=None):
    if not .67<=duration<=6 or not .5<=aspect<=2.4:
        raise ValueError('회전·크기 추적은 0.67~6초, 가로세로 비율 0.5~2.4인 영상 구간에서 사용할 수 있어요.')
    w=128; h=max(54,round(w/aspect))
    if min(int(mask_width*w*.38),int(mask_height*h*.38))<5:
        # Recover real samples only for a mask too small for the old grid.
        # Do not broaden a rejected normal-size search or manufacture pixels.
        # The thresholds, search and minimum sampled radius stay unchanged.
        detail_w,detail_h=256,max(106,round(256/aspect))
        if (not source_size or source_size[0]<detail_w or source_size[1]<detail_h
            or min(int(mask_width*detail_w*.38),int(mask_height*detail_h*.38))<5):
            raise TrackingFailure(FAIL,None,'seedResolution')
        w,h=detail_w,detail_h
    rx=min(20,int(mask_width*w*.38));ry=min(20,int(mask_height*h*.38))
    lx=x*w-.5;ly=y*h-.5
    if min(rx,ry)<5:
        raise TrackingFailure(FAIL,None,'seedResolution')
    if not (rx+1<=lx<w-rx-1 and ry+1<=ly<h-ry-1):
        raise TrackingFailure(FAIL,None,'seedBoundary')
    fps=FPS; area=w*h
    args=[ffmpeg,'-v','error','-nostdin',*options,'-ss',str(src),'-t',str(duration),'-i',str(source),
          '-an','-vf',f'fps={fps}:round=up,scale={w}:{h}:flags=area,format=gray',
          '-frames:v',str(math.ceil(duration*fps)),'-f','rawvideo','-']
    proc=subprocess.run(args,capture_output=True,timeout=25)
    frames=[memoryview(proc.stdout)[i:i+area] for i in range(0,len(proc.stdout)-area+1,area)]
    if proc.returncode or len(frames)<4:
        raise ValueError(FAIL)
    offsets=[(i,j) for j in range(-ry,ry+1,2) for i in range(-rx,rx+1,2)
             if (i/rx)**2+(j/ry)**2<=1]
    # Undo the small aspect skew introduced when making decode dimensions integral.
    anisotropy=w/(h*aspect)

    def score_factory(frame,template=None):
        def score(cx,cy,a,s):
            co=math.cos(math.radians(a))*s; si=math.sin(math.radians(a))*s
            data=[]; total=ss=0.
            for dx,dy in offsets:
                xx=cx+co*dx-si*dy*anisotropy; yy=cy+si*dx/anisotropy+co*dy
                if not (0<=xx<w-1 and 0<=yy<h-1):return -1.
                u=int(xx);v=int(yy);f=xx-u;g=yy-v;p=v*w+u
                value=(frame[p]*(1-f)+frame[p+1]*f)*(1-g)+(frame[p+w]*(1-f)+frame[p+w+1]*f)*g
                data.append(value); total+=value; ss+=value*value
            if template is None:return data
            variance=ss-total*total/len(data)
            if variance<36*len(data):return -1.
            return sum(q*v for q,v in zip(template,data))/math.sqrt(variance)
        return score
    template=score_factory(frames[0])(lx,ly,0,1)
    if not isinstance(template,list) or statistics.pstdev(template)<12:
        raise TrackingFailure(FAIL,0,'weakSeed')
    avg=statistics.mean(template); normal=math.sqrt(sum((p-avg)**2 for p in template))
    template=[(p-avg)/normal for p in template]
    angle,scale=0,1
    points=[(lx,ly,angle,scale)]
    for frame in frames[1:]:
        score=score_factory(frame,template)
        coarse=[]
        # Simultaneous coarse position/angle/scale search, then subpixel refinements.
        for dy in range(-8,9,4):
            for dx in range(-8,9,4):
                for da in (-12,0,12):
                    for ds in (-.16,0,.16):
                        a=angle+da; s=scale+ds
                        if -90<=a<=90 and .65<=s<=1.65:
                            pose=(lx+dx,ly+dy,a,s)
                            coarse.append((score(*pose),pose))
        best,pose=max(coarse)
        far=max((v for v,p in coarse if abs(p[0]-pose[0])+abs(p[1]-pose[1])>=10),default=-1)
        for steps in ((2,6,.08),(1,3,.04),(.5,1.5,.02)):
            dp,da,ds=steps
            xx,yy,aa,ss=pose
            for dy in (-dp,0,dp):
                for dx in (-dp,0,dp):
                    for az in (-da,0,da):
                        for sz in (-ds,0,ds):
                            trial=(xx+dx,yy+dy,aa+az,round(ss+sz,5))
                            if not (-90<=trial[2]<=90 and .65<=trial[3]<=1.65):continue
                            quality=score(*trial)
                            if quality>best:best,pose=quality,trial
        if best<.74 or (far>.70 and best-far<.055):
            reason='ambiguous' if far>.70 and best-far<.055 else 'weakMatch'
            raise TrackingFailure(FAIL,len(points),reason)
        lx,ly,angle,scale=pose
        points.append(pose)
    picks=sorted({round(i*(len(points)-1)/min(14,len(points)-1)) for i in range(min(14,len(points)-1)+1)})
    return ([{'t':i/(fps*duration),'x':(points[i][0]+.5)/w,'y':(points[i][1]+.5)/h,'ease':'linear'} for i in picks],
            [{'t':i/(fps*duration),'angle':points[i][2],'scale':points[i][3]} for i in picks])
