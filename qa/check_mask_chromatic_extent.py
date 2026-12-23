"""QA-only visible geometric component candidate; no application or media access.

Input is RGB bytes created by this module, not arbitrary files. No inpainting,
redaction reversal, identity or inferred occlusion geometry.
"""
import collections
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mask_tracking import track as translation, TrackingFailure
from mask_similarity import track as similarity

W,H=144,96


def chroma(pixel):
    r,g,b=pixel
    return r-g,b-g


def distance(a,b):
    return max(abs(a[0]-b[0]),abs(a[1]-b[1]))


def candidate(frames,seed):
    """All-frame evidence, conservative rectangle only, no partial output."""
    x0,y0,x1,y1=seed
    def pixel(f,x,y):
        i=(y*W+x)*3
        return chroma(f[i:i+3])
    inside=[pixel(frames[0],x,y) for y in range(y0+2,y1-2) for x in range(x0+2,x1-2)]
    if len(inside)<36:return None,'seed'
    center=tuple(statistics.median(p[k] for p in inside) for k in range(2))
    if max(distance(p,center) for p in inside)>12:return None,'seedVariation'
    if distance(center,(0,0))<40:return None,'seedNeutral'
    # Threshold is fixed, not learned from the test set or target ground truth.
    prior=seed; trajectory=[]
    for i,frame in enumerate(frames):
        match={(x,y) for y in range(H) for x in range(W) if distance(pixel(frame,x,y),center)<=16}
        if not match:return None,('missing',i)
        # No largest-component fallback: any substantial same-color response
        # elsewhere is ambiguous and must be left untouched.
        parts=[]
        while match:
            p=match.pop(); queue=collections.deque([p]); part=[p]
            while queue:
                x,y=queue.popleft()
                for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                    if q in match:
                        match.remove(q);queue.append(q);part.append(q)
            if len(part)>=9:parts.append(part)
        if len(parts)!=1:return None,('ambiguous',i)
        part=parts[0]
        xs,ys=zip(*part); box=min(xs),min(ys),max(xs)+1,max(ys)+1
        a,b,c,d=box
        if min(a,b,W-c,H-d)<2:return None,('boundary',i)
        if len(part)/(c-a)/(d-b)<.95 or min(c-a,d-b)<6:return None,('shape',i)
        p,q,r,s=prior
        if max(abs((a+c-p-r)/2),abs((b+d-q-s)/2))>12:return None,('motion',i)
        if not all(.8<=v<=1.25 for v in ((c-a)/(r-p),(d-b)/(s-q))):return None,('extentJump',i)
        if i==0 and box!=seed:return None,'seedBoundary'
        trajectory.append(box);prior=box
    return trajectory,None


def fixture(kind):
    """Frozen independent synthetic geometry; seed known, annotations not inspected by candidate."""
    frames=[];boxes=[]
    # Different colors, movement directions, dimensions and backgrounds.
    color=(220,40,70) if kind=='development' else (42,138,234)
    for i in range(12):
        if kind=='development': x,y,w,h=34+i,28+i,14+i,24-i
        else:x,y,w,h=84-i,25+i,30-i,12+i
        box=x,y,x+w,y+h;boxes.append(box)
        data=bytearray()
        for yy in range(H):
            for xx in range(W):
                bg=30+(xx*13+yy*7)%45
                delta=(xx+yy+i)%7-3
                if x<=xx<x+w and y<=yy<y+h:
                    p=tuple(v+delta for v in color)
                else:p=(bg,bg,bg)
                if kind=='duplicate' and i==6 and 8<=xx<20 and 8<=yy<20:p=color
                if kind=='occluded' and i==6 and x+w//3<=xx<x+w//3+4 and y<=yy<y+h:p=(bg,bg,bg)
                if kind=='neutral' and x<=xx<x+w and y<=yy<y+h:p=(156,156,156)
                data.extend(p)
        frames.append(bytes(data))
    return frames,boxes


def baseline(frames,seed):
    """Same generated opaque RGB source, actual native tracker functions."""
    x,y,u,v=seed
    cx=(x+u)/2/W;cy=(y+v)/2/H;w=(u-x)/W;h=(v-y)/H
    with tempfile.TemporaryDirectory() as d:
        dst=Path(d)/'visible-geometry.mkv'
        subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
            '-r','6','-i','-','-c:v','ffv1','-pix_fmt','bgr0','-threads','1',str(dst)],input=b''.join(frames),check=True)
        out={}
        for name,call in (
            ('translation',lambda:translation('ffmpeg',dst,[],0,2,cx,cy,w,h,first_frame=True)),
            ('similarity',lambda:similarity('ffmpeg',dst,[],0,2,cx,cy,w,h,W/H,source_size=(W,H)))):
            try:out[name]={'accepted':len(call())}
            except TrackingFailure as e:out[name]={'refused':e.reason,'sample':e.sample}
        return out


def main():
    report={}
    for kind in ('development','holdout','duplicate','occluded','neutral'):
        frames,boxes=fixture(kind)
        got,reason=candidate(frames,boxes[0])
        if kind in ('development','holdout'):
            assert got==boxes,(kind,got,reason)
            report[kind]={'exactBoxes':len(got),'baseline':baseline(frames,boxes[0])}
        else:
            assert got is None,(kind,got)
            report[kind]={'refusal':reason}
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
