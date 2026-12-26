"""Bounded translation-only tracker for local user-selected mask targets."""
import math, statistics, subprocess

W,H,FPS=144,96,6
FAIL='추적 단서가 부족해 마스크를 변경하지 않았어요.'


class TrackingFailure(ValueError):
    def __init__(self, message, sample, reason):
        super().__init__(message)
        self.sample=sample
        self.reason=reason

    def payload(self):
        detail={'sample':self.sample,'reason':self.reason}
        if self.sample is None:detail['phase']='preflight'
        else:detail['sampleRate']=FPS
        return {'error':str(self),'trackingFailure':detail}


def _recover_local_grid(score,frame,last_x,last_y,rx,ry,coarse,prior_best):
    """Resolve stride aliasing in the same bounded local rectangle.

    The old coarse winner can miss a thin/random-textured target centered on
    the unsampled phase. Compare the original reference on every integer
    center, not a wider search or an adapted template. Only a substantial,
    unique improvement can rescue an already-failing coarse query.
    """
    known={(xx,yy):v for v,xx,yy in coarse}
    candidates=[]
    for yy in range(max(ry,last_y-12),min(H-ry,last_y+13)):
        for xx in range(max(rx,last_x-14),min(W-rx,last_x+15)):
            value=known[(xx,yy)] if (xx,yy) in known else score(frame,xx,yy)
            candidates.append((value,xx,yy))
    if not candidates:return None
    value,bx,by=max(candidates)
    if ((bx,by) in known or value<.90 or value-prior_best<.10):
        return None
    far=max((v for v,xx,yy in candidates if abs(xx-bx)+abs(yy-by)>=7),default=-1)
    if value-far<.12:return None
    return value,bx,by


def track(ffmpeg,source,options,src,duration,x,y, width,height,*,first_frame=False):
    if not .5<=duration<=8:
        raise ValueError('자동 추적은 0.5~8초 영상 구간에서 사용할 수 있어요.')
    # Decode a bounded grayscale ROI reference sequence. Output dimensions are fixed.
    args=[ffmpeg,'-v','error','-nostdin',*options,'-ss',str(src),'-t',str(duration),'-i',str(source),
          '-an','-vf',f'fps={FPS}'+(':round=up' if first_frame else '')+f',scale={W}:{H}:flags=area,format=gray','-frames:v',str(math.ceil(duration*FPS)),
          '-f','rawvideo','-']
    proc=subprocess.run(args,capture_output=True,timeout=25)
    if proc.returncode or len(proc.stdout)<W*H*3:
        raise ValueError('추적할 영상 프레임을 읽지 못했어요.')
    frames=[memoryview(proc.stdout)[i:i+W*H] for i in range(0,len(proc.stdout)-W*H+1,W*H)]
    rx=max(3,min(11,round(width*W*.25)));ry=max(3,min(9,round(height*H*.25)))
    offsets=[(i,j) for j in range(-ry,ry+1,2) for i in range(-rx,rx+1,2)]
    lx,ly=round(x*(W-1)),round(y*(H-1))
    if not (rx+1<=lx<W-rx-1 and ry+1<=ly<H-ry-1):
        raise ValueError('영상 가장자리에서는 자동 추적을 시작할 수 없어요.')
    def reference(patch):
        return [frames[0][(ly+j)*W+lx+i] for i,j in patch]
    template=reference(offsets)
    if statistics.pstdev(template)<10:
        # The stride-2 seed sees only one checkerboard phase. Thin real features
        # can fall between its samples even when the same ROI has ample contrast.
        # Retry the very same footprint densely; the match gates do not change.
        offsets=[(i,j) for j in range(-ry,ry+1) for i in range(-rx,rx+1)]
        template=reference(offsets)
        if statistics.pstdev(template)<10:
            raise TrackingFailure(FAIL,0,'weakSeed')
    center=statistics.mean(template)
    ref=[v-center for v in template]
    norm=math.sqrt(sum(v*v for v in ref))
    points=[(lx,ly)]
    qualities=[1.]
    rescues=0
    grid_attempts=0
    def score(f,cx,cy):
        data=[f[(cy+j)*W+cx+i] for i,j in offsets]
        mean=sum(data)/len(data)
        variance=sum((v-mean)**2 for v in data)
        if variance<len(data)*18:return -1
        return sum(q*v for q,v in zip(ref,data))/(norm*math.sqrt(variance))
    def rescue(f,last_x,last_y):
        # Keep the original template; only a strong, unique hit on the
        # independently predicted path can recover one missed local search.
        if first_frame or len(points)<3 or rescues>=4 or min(qualities[-2:])<.78:return None
        vx=last_x-points[-2][0];vy=last_y-points[-2][1]
        px=points[-2][0]-points[-3][0];py=points[-2][1]-points[-3][1]
        if vx*px+vy*py<=0 or abs(vx)+abs(vy)<8:return None
        # No long-distance scan, nor a hop away from the recent direction.
        want_x=last_x+max(-22,min(22,vx+max(-6,min(6,vx-px))))
        want_y=last_y+max(-20,min(20,vy+max(-6,min(6,vy-py))))
        candidates=[]
        for yy in range(max(ry,last_y-24),min(H-ry,last_y+25)):
            for xx in range(max(rx,last_x-26),min(W-rx,last_x+27)):
                candidates.append((score(f,xx,yy),xx,yy))
        if not candidates:return None
        val,bx,by=max(candidates)
        if (val<.90 or abs(bx-want_x)>5 or abs(by-want_y)>5
            or abs(bx-last_x)>22 or abs(by-last_y)>20
            or (bx-last_x)*vx+(by-last_y)*vy<=0
            or (abs(bx-last_x)<=14 and abs(by-last_y)<=12)):
            return None
        far=max((v for v,xx,yy in candidates if abs(xx-bx)+abs(yy-by)>=7),default=-1)
        if val-far<.12:return None
        return val,bx,by
    for f in frames[1:]:
        last_x,last_y=lx,ly
        coarse=[]
        for cy in range(max(ry,ly-12),min(H-ry,ly+13),2):
            for cx in range(max(rx,lx-14),min(W-rx,lx+15),2):
                coarse.append((score(f,cx,cy),cx,cy))
        coarse.sort(reverse=True)
        best,bx,by=coarse[0]
        for cy in range(max(ry,by-2),min(H-ry,by+3)):
            for cx in range(max(rx,bx-2),min(W-rx,bx+3)):
                a=score(f,cx,cy)
                if a>best:best=a;lx,ly=cx,cy
        if best==coarse[0][0]:lx,ly=bx,by
        far=next((v for v,xx,yy in coarse if abs(xx-lx)+abs(yy-ly)>=7),-1)
        if far>.65 and best-far<.055:
            # An existing ambiguity is still an immediate refusal.
            raise TrackingFailure(FAIL,len(points),'ambiguous')
        if best<.69:
            # Preserve all results that the previous tracker could return,
            # including its independent, higher-displacement velocity rescue.
            recovered=rescue(f,last_x,last_y)
            if recovered is not None:
                best,lx,ly=recovered
                rescues+=1
            else:
                # Only a true legacy weakMatch refusal may try the missing
                # lattice phase. Neither the previous rescue budget nor the
                # extra-scan budget is consumed by an accepted legacy query.
                if not first_frame and grid_attempts<4 and qualities[-1]>=.78:
                    grid_attempts+=1
                    recovered=_recover_local_grid(score,f,last_x,last_y,rx,ry,coarse,best)
                if recovered is None:raise TrackingFailure(FAIL,len(points),'weakMatch')
                best,lx,ly=recovered
        points.append((lx,ly))
        qualities.append(best)
    picks={round(i*(len(points)-1)/min(14,len(points)-1)) for i in range(min(14,len(points)-1)+1)}
    return [{'t':i/(FPS*duration),'x':px/(W-1),'y':py/(H-1),'ease':'linear'} for i,(px,py) in enumerate(points) if i in picks]


def polygon_seed(raw):
    """Choose a reproducible, interior patch from 3–12 normalized vertices."""
    fail='다각형 안에 자동 추적에 쓸 충분한 영역이 없어요.'
    if not isinstance(raw,list) or not 3<=len(raw)<=12:
        raise ValueError(fail)
    if any(not isinstance(p,list) or len(p)!=2 or any(type(v) not in (int,float) or not 0<=v<=1 for v in p) for p in raw):
        raise ValueError(fail)
    vertices=[(x*(W-1),y*(H-1)) for x,y in raw]
    edges=[]
    for (x,y),(u,v) in zip(vertices,vertices[1:]+vertices[:1]):
        dx,dy=u-x,v-y
        den=dx*dx+dy*dy
        if den:edges.append((x,y,dx,dy,den))
    if len(edges)<3:raise ValueError(fail)
    def margin(px,py):
        inside=False; d2=W*W+H*H
        for x,y,dx,dy,den in edges:
            ax,ay=px-x,py-y
            if (y>py)!=(y+dy>py) and ax<ay*dx/dy:inside=not inside
            u=max(0,min(1,(dx*ax+dy*ay)/den))
            d2=min(d2,(ax-u*dx)**2+(ay-u*dy)**2)
        return math.sqrt(d2) if inside else -1
    safe,px,py=max((margin(x,y),x,y) for x in range(6,W-6,2) for y in range(6,H-6,2))
    if safe<5:raise ValueError(fail)
    rx=min(11,max(3,int((safe-.5)/math.sqrt(2))),px-1,W-px-2)
    ry=min(9,rx,py-1,H-py-2)
    return px/(W-1),py/(H-1),rx*4/W,ry*4/H
