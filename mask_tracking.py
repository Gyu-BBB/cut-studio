"""Bounded translation-only tracker for local user-selected mask targets."""
import math, statistics, subprocess

W,H,FPS=144,96,6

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
            raise ValueError('추적 단서가 부족해 마스크를 변경하지 않았어요.')
    center=statistics.mean(template)
    ref=[v-center for v in template]
    norm=math.sqrt(sum(v*v for v in ref))
    points=[(lx,ly)]
    def score(f,cx,cy):
        data=[f[(cy+j)*W+cx+i] for i,j in offsets]
        mean=sum(data)/len(data)
        variance=sum((v-mean)**2 for v in data)
        if variance<len(data)*18:return -1
        return sum(q*v for q,v in zip(ref,data))/(norm*math.sqrt(variance))
    for f in frames[1:]:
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
        if best<.69 or (far>.65 and best-far<.055):
            raise ValueError('추적 단서가 부족해 마스크를 변경하지 않았어요.')
        points.append((lx,ly))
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
