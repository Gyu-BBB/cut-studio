"""One frozen QA-only evaluation of the chromatic component candidate.

Only three previously reviewed, SHA-bound rights-cleared geometric clips.
No arbitrary media, render, edit, or new labels.
"""
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
import sys
from check_mask_chromatic_extent import candidate,W,H

FIX=Path(__file__).resolve().parent/'fixtures'
CASES=('ball','pendula','pivot')

def run(case,file):
    f=json.loads((FIX/f'msk05-camera-{case}.json').read_text())
    data=Path(file)
    if not data.is_file() or data.stat().st_size>32*1024*1024:
        raise ValueError('Fixture unavailable or outside byte cap')
    if hashlib.sha256(data.read_bytes()).hexdigest()!=f['originalSHA256']:
        raise ValueError('Fixture checksum mismatch')
    c=f['clip']
    # Same source span, cadence, dimensions and encoding as frozen native QA.
    with tempfile.TemporaryDirectory() as temp:
        clip=Path(temp)/'fixture.mp4'
        subprocess.run(['ffmpeg','-v','error','-ss',str(c['sourceIn']),'-i',str(data),
            '-t',str(c['duration']),'-an','-vf',f"fps={c['fps']},scale={c['width']}:{c['height']}",
            '-c:v','libx264','-crf','15','-threads','1','-pix_fmt','yuv420p',str(clip)],check=True,timeout=25)
        raw=subprocess.run(['ffmpeg','-v','error','-i',str(clip),'-an',
            '-vf',f'fps=6:round=up,scale={W}:{H}:flags=area,format=rgb24',
            '-frames:v',str(math.ceil(c['duration']*6)),'-threads','1','-f','rawvideo','-'],
            capture_output=True,check=True,timeout=15).stdout
    size=W*H*3
    assert raw and len(raw)%size==0
    frames=[raw[i:i+size] for i in range(0,len(raw),size)]
    seed=tuple(round(v*(W/c['width'] if i%2==0 else H/c['height'])) for i,v in enumerate(f['trackerSeed']))
    boxes,reason=candidate(frames,seed)
    result={'case':case,'frames':len(frames),'native':'both modes refused (frozen browser QA)'}
    if boxes is None:
        return {**result,'outcome':'refused','reason':reason}
    # Use original independent 30 fps annotations; interpolate the 6 fps
    # samples onto their actual frame times; do not exclude first labels.
    vals=[];miss=[]
    for n,*ref in f['annotations']:
        t=n*6/c['fps'];lo=int(t);hi=min(lo+1,len(boxes)-1);u=t-lo
        assert lo<len(boxes) and ref[0] is not None
        a,b,cx,d=[((1-u)*v+u*w)*(c['width']/W if i%2==0 else c['height']/H)
            for i,(v,w) in enumerate(zip(boxes[lo],boxes[hi]))]
        x,y,z,h=ref
        inter=max(0,min(cx,z)-max(a,x))*max(0,min(d,h)-max(b,y))
        iou=inter/((cx-a)*(d-b)+(z-x)*(h-y)-inter)
        err=math.hypot((a+cx-x-z)/2,(b+d-y-h)/2)
        if iou<.65 or err>10:miss.append(n)
        vals.append((iou,err))
    return {**result,'outcome':'accepted','medianIoU':statistics.median(v[0] for v in vals),
        'maxCenterPx':max(v[1] for v in vals),'missFrames':miss}

if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Provide frozen approved ball, pendula, pivot originals in that order')
    print(json.dumps([run(case,file) for case,file in zip(CASES,sys.argv[1:])]))
