"""Short source-plane camera stabilization, fixed-reference translation only."""
import json
import math
import statistics
import subprocess
from fractions import Fraction

W,H=120,72
MAX_X,MAX_Y=10,7
RATES=(24,25,30)
INVALID='안정화는 24·25·30fps 프로젝트의 0.5~2초 일반 속도 영상에서 사용할 수 있어요.'
LOW='움직임 단서가 부족하거나 장면 전환이 의심돼요. 컷을 나누고 다시 분석하세요.'
FRAME_RATE='원본 영상과 프로젝트의 고정 프레임 속도를 맞춘 뒤 안정화하세요.'
INTERCHANGE='안정화 데이터는 편집 교환 파일에 보존할 수 없어요. 합성으로 내보내세요.'


def normalize(data,clip,fps):
    if data is None:return None
    span=round(clip['duration']*fps)
    if (not isinstance(data,dict) or clip['kind']!='video' or fps not in RATES or
        not .5<=clip['duration']<=2 or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None or clip.get('reverseVideo') or clip.get('speedCurve')
        or data.get('fps')!=fps or data.get('assetId')!=clip.get('assetId') or data.get('sourceIn')!=clip['sourceIn']):
        raise ValueError(INVALID)
    offsets=data.get('offsets')
    if not isinstance(offsets,list) or len(offsets)!=span or offsets[0]!=[0,0] or any(
        not isinstance(p,list) or len(p)!=2 or any(type(v)!=int or abs(v)>m for v,m in zip(p,(MAX_X,MAX_Y))) for p in offsets):
        raise ValueError(INVALID)
    return {'assetId':data['assetId'],'sourceIn':data['sourceIn'],'fps':fps,'offsets':offsets}


def require_frame_rate(ffprobe,source,options,fps):
    p=subprocess.run([ffprobe,'-v','error',*options,'-select_streams','v:0','-show_entries',
        'stream=r_frame_rate,avg_frame_rate','-of','json',str(source)],capture_output=True,timeout=20)
    try:
        stream=json.loads(p.stdout)['streams'][0]
        match=not p.returncode and all(Fraction(stream[key])==fps for key in ('r_frame_rate','avg_frame_rate'))
    except (KeyError,IndexError,ValueError,TypeError,ZeroDivisionError):
        match=False
    if not match:raise ValueError(FRAME_RATE)


def analyze(ffmpeg,source,options,src,duration,fps):
    if fps not in RATES or not .5<=duration<=2:raise ValueError(INVALID)
    count=round(duration*fps)
    p=subprocess.run([ffmpeg,'-v','error','-nostdin',*options,'-ss',str(src),'-t',str(duration+.15),
        '-i',str(source),'-an','-vf',f'fps={fps}:start_time=0:round=up,scale={W}:{H}:flags=area,format=gray',
        '-frames:v',str(count),'-f','rawvideo','-'],capture_output=True,timeout=25)
    area=W*H
    if p.returncode or len(p.stdout)!=area*count:raise ValueError(INVALID)
    coords=[y*W+x for y in range(12,H-12,3) for x in range(17,W-17,4)]
    f0=p.stdout[:area]
    samples=[f0[k] for k in coords]
    if statistics.pstdev(samples)<14:raise ValueError(LOW)
    mean=statistics.mean(samples)
    norm=math.sqrt(sum((v-mean)**2 for v in samples))
    template=[(v-mean)/norm for v in samples]
    out=[[0,0]]
    for start in range(area,len(p.stdout),area):
        f=memoryview(p.stdout)[start:start+area]
        def score(x,y):
            j=y*W+x
            values=[f[k+j] for k in coords]
            mean=sum(values)/len(values)
            energy=sum((v-mean)**2 for v in values)
            if energy<64*len(values):return -1
            return sum(a*b for a,b in zip(template,values))/math.sqrt(energy)
        candidates=sorted(((score(x,y),x,y) for y in range(-MAX_Y+1,MAX_Y,2) for x in range(-MAX_X,MAX_X+1,2)),reverse=True)
        positions={(x,y) for _,px,py in candidates[:3] for y in range(max(-MAX_Y,py-2),min(MAX_Y,py+2)+1)
                   for x in range(max(-MAX_X,px-2),min(MAX_X,px+2)+1)}
        best,x,y=max((score(x,y),x,y) for x,y in positions)
        far=max((v for v,u,w in candidates if abs(u-x)+abs(w-y)>=7),default=-1)
        if best<.73 or far>.67 and best-far<.08 or abs(x)==MAX_X or abs(y)==MAX_Y:raise ValueError(LOW)
        out.append([x,y])
    return out


def crop(offsets):
    """Analyzed offsets are the input sampling position, not output translation."""
    peaks=[max(abs(p[j]) for p in offsets) for j in (0,1)]
    margin=max((p+2)/size if p else 0 for p,size in zip(peaks,(W,H)))
    span=f'{1-2*margin:.12f}'
    def axis(j,size):
        expr='+'.join(f'{p[j]}*eq(n,{i})' for i,p in enumerate(offsets) if p[j])
        return f'({expr})/{size}' if expr else '0'
    x,y=axis(0,W),axis(1,H)
    return f"crop=w='2*trunc(iw*{span}/2)':h='2*trunc(ih*{span}/2)':x='(iw-ow)/2+iw*({x})':y='(ih-oh)/2+ih*({y})':exact=1"
