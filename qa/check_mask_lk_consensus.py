"""QA-only LK candidate. Run controlled synthetic smoke before frozen scoring."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile

W, H, STEP = 320, 180, 6
NAMES = ('duck','ball','dive','pivot','caterpillar','snail','rabbit','butterfly','pendula','squirrels')
FIXTURES = Path(__file__).resolve().parent / 'fixtures'
FF = os.environ.get('FFMPEG','/opt/homebrew/bin/ffmpeg')
ENGINE = Path(__file__).with_name('mask_lk_consensus.cpp')


def run(command, raw=None, timeout=30):
    return subprocess.run(command,input=raw,check=True,capture_output=True,timeout=timeout).stdout


def track(binary, raw, center, width, height):
    area = W*H
    assert len(raw)%area==0 and len(raw)//area<=48
    return json.loads(run([binary,str(len(raw)//area),*map(str,(*center,width,height))],raw))


def control(binary):
    rng=random.Random(846137)
    grid=[rng.randrange(28,240) for _ in range(21*17)]
    texture=bytearray(77*61)
    for y in range(61):
        gy,v=divmod(y,4)
        for x in range(77):
            gx,u=divmod(x,4);k=gy*21+gx
            texture[y*77+x]=((4-u)*(4-v)*grid[k]+u*(4-v)*grid[k+1]+(4-u)*v*grid[k+21]+u*v*grid[k+22])//16
    bases=[]
    expected=[]
    for i in range(14):
        x,y=122+2*i,84-i
        a,s=.033*i,1+.006*i
        co,si=math.cos(a)/s,math.sin(a)/s
        f=bytearray([16])*(W*H)
        for row in range(max(0,y-50),min(H,y+51)):
            for col in range(max(0,x-55),min(W,x+56)):
                dx,dy=col-x,row-y
                tx,ty=round(38+co*dx+si*dy),round(30-si*dx+co*dy)
                if 0<=tx<77 and 0<=ty<61:f[row*W+col]=texture[ty*77+tx]
        bases.append(f)
        expected.append((x,y,math.degrees(a),s))
    args=((122,84),74,58)
    result=track(binary,b''.join(bases),*args)
    assert result['ok'],result
    centers=[math.hypot(x-rx,y-ry) for (x,y,_,_),(rx,ry,_,_) in zip(result['poses'],expected)]
    angles=[abs(a-ra) for (_,_,a,_),(_,_,ra,_) in zip(result['poses'],expected)]
    scales=[abs(s-rs) for (_,_,_,s),(_,_,_,rs) in zip(result['poses'],expected)]
    assert max(centers)<=2 and max(angles)<=3 and max(scales)<=.07, (max(centers),max(angles),max(scales))
    bases[7]=bytes([48])*(W*H)
    refusal=track(binary,b''.join(bases),*args)
    assert not refusal['ok'] and refusal['sample']==7,refusal
    return {'syntheticMaxCenterPx':round(max(centers),3),'syntheticMaxAngleDeg':round(max(angles),3),
            'syntheticMaxScaleError':round(max(scales),4),'syntheticOcclusionRefused':refusal,'firstPoints':result['seedPoints'],'lastPoints':result['finalPoints']}


def decodes(source, spec, target):
    clip=spec['clip']
    # Match the existing Chrome corpus' transcoded first frame and 6 Hz
    # similarity decoding. Preserve full frozen input geometry; no crop/relabel.
    assert (clip['width'],clip['height'],clip['fps'])==(W,H,30)
    run([FF,'-v','error','-nostdin','-ss',str(clip['sourceIn']),'-i',str(source),'-t',str(clip['duration']),'-an',
         '-vf',f'fps=30,scale={W}:{H}','-c:v','libx264','-crf','15','-threads','1','-pix_fmt','yuv420p',str(target)])
    return run([FF,'-v','error','-nostdin','-threads','1','-i',str(target),'-an',
                '-vf',f'fps={STEP}:round=up,format=gray','-frames:v',str(math.ceil(clip['duration']*STEP)),
                '-threads','1','-f','rawvideo','-'])


def score(name,spec,out,width,height):
    if not out['ok']:
        return {'name':name,'status':'refused','sample':out['sample'],'reason':out['reason']}
    poses=out['poses']
    # Same pick budget (max 15 keys) and sample positions as production. Angles
    # are in degrees from OpenCV, convert exactly once before AABB enclosure.
    picks=sorted({round(i*(len(poses)-1)/min(14,len(poses)-1)) for i in range(min(14,len(poses)-1)+1)})
    def sample(n):
        at=n*STEP/spec['clip']['fps']
        hi=next((i for i in picks if i>=at),picks[-1])
        lo=next((i for i in reversed(picks) if i<=at),picks[0])
        weight=(at-lo)/(hi-lo) if lo!=hi else 0
        return [a+(b-a)*weight for a,b in zip(poses[lo],poses[hi])]
    rows=[]
    occluded=[]
    for n,*box in spec['annotations']:
        if box[0] is None:
            occluded.append(n)
            continue
        x,y,angle,scale=sample(n)
        angle=math.radians(angle)
        cx,cy=abs(math.cos(angle)),abs(math.sin(angle))
        a,b=scale*(cx*width+cy*height)/2,scale*(cy*width+cx*height)/2
        sx,sy,ex,ey=box
        inter=max(0,min(x+a,ex)-max(x-a,sx))*max(0,min(y+b,ey)-max(y-b,sy))
        iou=inter/(4*a*b+(ex-sx)*(ey-sy)-inter)
        error=math.hypot(x-(sx+ex)/2,y-(sy+ey)/2)
        rows.append((n,iou,error))
    misses=[n for n,iou,err in rows if iou<.65 or err>10]
    return {'name':name,'status':'partial' if misses or occluded else 'complete','medianIoU':round(statistics.median(i for _,i,_ in rows),3),
            'maxCenterPx':round(max(e for _,_,e in rows),3),'missFrames':misses,'unsuppressedOccludedFrames':occluded,
            **({'firstPoints':out['seedPoints'],'lastPoints':out['finalPoints']} if 'seedPoints' in out
               else {'minAppearance':round(out['minAppearance'],4)})}


def corpus(binary, files):
    results=[]
    for path,name in zip(files,NAMES):
        spec=json.loads((FIXTURES / ('msk05-real-camera.json' if name=='duck' else f'msk05-camera-{name}.json')).read_text())
        source=Path(path)
        assert source.is_file() and source.stat().st_size<=32*1024*1024
        assert hashlib.sha256(source.read_bytes()).hexdigest()==spec['originalSHA256'],name
        extent=spec.get('trackerSeed') or spec['annotations'][0][1:]
        x,y,u,v=extent
        with tempfile.TemporaryDirectory(prefix='cut-lk-qa-') as folder:
            raw=decodes(source,spec,Path(folder)/'canonical.mp4')
        out=track(binary,raw,((x+u)/2,(y+v)/2),u-x,v-y)
        row=score(name,spec,out,u-x,v-y)
        results.append(row)
        print(json.dumps(row),flush=True)
    return {key:sum(row['status']==key for row in results) for key in ('complete','partial','refused')}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('binary', help='locally built QA-only probe')
    parser.add_argument('corpus',nargs='*',help='optional ten frozen originals: '+' '.join(NAMES))
    args=parser.parse_args()
    assert len(args.corpus) in (0,len(NAMES))
    print(json.dumps({'sourceSha256':hashlib.sha256(ENGINE.read_bytes()).hexdigest(),
                      'control':control(args.binary)}),flush=True)
    if args.corpus:print(json.dumps({'totals':corpus(args.binary,args.corpus)}),flush=True)


if __name__=='__main__':main()
