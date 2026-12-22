"""Run the fixed QA-only CSRT forward/backward candidate on generated and frozen media."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random

from check_mask_lk_consensus import W,H,NAMES,corpus,track


def controls(binary):
    rng=random.Random(98987)
    # Axis-aligned high-contrast marking on a rigid object, with known
    # translations and gradual scale change; no project or frozen labels.
    grid=[rng.randrange(29,233) for _ in range(19*15)]
    frames,expected=[],[]
    for i in range(13):
        x,y=103+i*3,78+i
        scale=1+i*.012
        expected.append((x,y,scale))
        frame=bytearray([18])*(W*H)
        for row in range(y-39,y+40):
            for col in range(x-47,x+48):
                xx,yy=(col-x)/scale+34,(row-y)/scale+26
                if not 0<=xx<68 or not 0<=yy<52:continue
                gx,gy=int(xx)//4,int(yy)//4;u,v=xx/4-gx,yy/4-gy;k=gy*19+gx
                frame[row*W+col]=round((1-u)*(1-v)*grid[k]+u*(1-v)*grid[k+1]+(1-u)*v*grid[k+19]+u*v*grid[k+20])
        frames.append(frame)
    args=((103,78),68,52)
    output=track(binary,b''.join(frames),*args)
    assert output['ok'],output
    errors=[math.hypot(x-rx,y-ry) for (x,y,_,_),(rx,ry,_) in zip(output['poses'],expected)]
    scales=[abs(s-rs) for (_,_,_,s),(_,_,rs) in zip(output['poses'],expected)]
    assert max(errors)<=3 and max(scales)<=.12,(max(errors),max(scales))
    frames[7]=bytes([48])*(W*H)
    refusal=track(binary,b''.join(frames),*args)
    assert not refusal['ok'] and refusal['sample']==7,refusal
    return {'syntheticMaxCenterPx':round(max(errors),3),'syntheticMaxScaleError':round(max(scales),4),
            'syntheticOcclusionRefused':refusal,'minAppearance':round(output['minAppearance'],4)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('binary',help='locally built QA-only CSRT probe')
    parser.add_argument('corpus',nargs='*',help='optional ten frozen originals: '+' '.join(NAMES))
    args=parser.parse_args()
    assert len(args.corpus) in (0,len(NAMES))
    source=Path(__file__).with_name('mask_csrt_consensus.cpp')
    print(json.dumps({'sourceSha256':hashlib.sha256(source.read_bytes()).hexdigest(),'controls':controls(args.binary)}),flush=True)
    if args.corpus:print(json.dumps({'totals':corpus(args.binary,args.corpus)}),flush=True)


if __name__=='__main__':main()
