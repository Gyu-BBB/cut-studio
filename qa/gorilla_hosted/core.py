"""Fixed hosted public dataset metadata and algorithm proof; no local Mac paths."""
import hashlib,json,re,math,statistics,subprocess
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote,urlsplit
from contextlib import contextmanager

MANIFEST_SHA='8739503096c2b0dce745eb0757a9b93b09ed5898ac62108d10cafc4fd809deb9'
REV='4410ffa44954c97476dbc6105422b519ada08162'
SOURCE='https://huggingface.co/datasets/gorilla-watch/Gorilla-SPAC-MoT'
FRAMES=(1,5,9,14,18,22,26,30,34,39,43,47)
CASES=('R035_20221113_068','R035_20230210_174','R106_20220925_460','Trc143_20220815_023',
       'R018_20220808_113','R019_20220705_061','R103_20230101_080','R105_20230122_268',
       'R108_20230214_330','R118_20220104_154')
CDN=frozenset(('cdn-lfs.huggingface.co','cdn-lfs-us-1.hf.co','cdn-lfs-eu-1.hf.co','cas-bridge.xethub.hf.co','us.aws.cdn.hf.co'))
MAX_CASE=18*1024**2
MAX_FILE=4*1024**2
BASELINE_PIN='e427307a96deb531dce0d6b40bf9c817cec642400c9562ed2fd09a9203dc96d2'
CANDIDATE_PIN='d4aca28cae52abbf19b91eb2ec2c2a7d5ec58c2a6cf8a4d4cb2682f39e584f86'
SOURCE_W,SOURCE_H=1920,1080
VW,VH=320,180
ORIGINS=('zeroBased','oneBased')
DURATION=2.
BYTES=144*96*12
def need(ok):
    if not ok:raise ValueError('GORILLA_ADMISSION_REFUSED')

FAILURE_STAGES=frozenset(('preflight','manifest','root','checkpoint','deadline',
    'transport','httpStatus','redirectLimit','redirectProtocol','redirectHost','header',
    'size','hash','files','publish','cleanup','unknown',
    'fileOpen','fileWrite','fileSync','fileExpectedSize','receiptEncode',
    'receiptOpen','receiptWrite','receiptSync','finalList','finalOpen',
    'finalMetadata','finalRead','finalIdentity','finalHash','receiptFinalOpen',
    'receiptFinalMetadata','receiptFinalRead','receiptFinalIdentity','receiptFinalHash'))

class Refused(ValueError):
    def __init__(self,stage):
        if stage not in FAILURE_STAGES:stage='unknown'
        self.stage=stage
        super().__init__('GORILLA_ADMISSION_REFUSED')

@contextmanager
def diagnostic(stage):
    try:yield
    except Refused:raise
    except Exception:raise Refused(stage) from None

def sha(b):return hashlib.sha256(b).hexdigest()

def unique(pairs):
    d=dict(pairs);need(len(d)==len(pairs));return d

def parse_manifest(raw):
    need(type(raw) is bytes and len(raw)==26856 and sha(raw)==MANIFEST_SHA)
    d=json.loads(raw,object_pairs_hook=unique)
    need(set(d)=={'cases','framesOneBased','labelsDownloaded','license','mediaDownloaded','nominalEvaluationFps',
                 'revision','schema','selection','source','sourceFps','totalBytes'})
    need(d['revision']==REV and d['source']==SOURCE and d['schema']=='cut-studio.msk05-independent-gorilla-metadata.v1'
         and d['license']=='CC-BY-4.0' and d['sourceFps']==25 and d['nominalEvaluationFps']==6
         and d['labelsDownloaded'] is False and d['mediaDownloaded'] is False and tuple(d['framesOneBased'])==FRAMES
         and d['totalBytes']==138953609 and d['selection']=='all four Easy test clips, earliest Hard test per unique camera group; smallest valid initial track ID, no substitutions')
    need(type(d['cases']) is list and len(d['cases'])==10)
    total=0;out={}
    for name,c in zip(CASES,d['cases']):
        need(set(c)=={'expectedLength','images','labels','seqinfo','sequence'} and c['sequence']==name
             and type(c['expectedLength']) is int and 47<=c['expectedLength']<=10000 and len(c['images'])==12)
        rows=[]
        for r,f in zip(c['images'],FRAMES):
            need(set(r)=={'gitBlob','path','sha256','size'} and r['path']==f'test/{name}/img1/{f:06d}.jpg'
                 and re.fullmatch('[0-9a-f]{64}',r['sha256']))
            rows.append((f'{f:06d}.jpg',r))
        for key,local,suffix in [('labels','gt.txt','gt/gt.txt'),('seqinfo','seqinfo.ini','seqinfo.ini')]:
            r=c[key];need(set(r)=={'gitBlob','path','size'} and r['path']==f'test/{name}/{suffix}')
            rows.append((local,r))
        for _,r in rows:need(type(r['size']) is int and 0<r['size']<=MAX_FILE and re.fullmatch('[0-9a-f]{40}',r['gitBlob']))
        size=sum(r['size'] for _,r in rows);need(size<=MAX_CASE);total+=size
        out[name]=(c['expectedLength'],tuple(rows))
    need(total==d['totalBytes'])
    return out

def endpoint(url,initial=None,*,row=None):
    with diagnostic('redirectProtocol'):
        need(type(url) is str and 0<len(url)<=8192 and all(32<ord(c)<127 for c in url))
        u=urlsplit(url)
        if initial is None and row is not None and 'sha256' not in row:
            # Official immutable ordinary Git blob cache path only; a relative
            # path cannot change the origin. Preserve, but never emit, query.
            prefix='/api/resolve-cache/datasets/gorilla-watch/Gorilla-SPAC-MoT/'+REV+'/'
            need(not u.scheme and not u.netloc and not u.fragment
                 and re.fullmatch(r'[A-Za-z0-9_./-]+(?:%2[Ff][A-Za-z0-9_./-]+)*',u.path)
                 and unquote(u.path)==prefix+row['path'] and u.query)
            return 'huggingface.co',u.path+'?'+u.query
        need(u.scheme=='https' and not u.username and not u.password and not u.fragment
                            and u.port is None and u.netloc==u.hostname and u.path.startswith('/'))
    with diagnostic('redirectHost'):
        if initial is not None:need(url==initial and u.hostname=='huggingface.co' and not u.query)
        else:need(row is not None and 'sha256' in row and u.hostname in CDN)
    return u.hostname,u.path+('?' + u.query if u.query else '')

def jpeg_geometry(data):
    """Conservative JPEG envelope, no orientation-bearing app metadata.
    Unrecognized metadata/markers refuse; never guess orientation.
    Full entropy validity is independently checked by copied decoder.
    """
    need(type(data) is bytes and 4<len(data)<=MAX_FILE and data[:2]==b'\xff\xd8')
    i=2;scans=0;markers=0;geometry=None;entropy=False
    while i<len(data):
        if entropy:
            pos=data.find(b'\xff',i);need(pos>=0);i=pos
        need(data[i]==255)
        while i<len(data) and data[i]==255:i+=1
        need(i<len(data));mark=data[i];i+=1
        if entropy and (mark==0 or 0xd0<=mark<=0xd7):continue
        entropy=False;markers+=1;need(markers<=4096)
        if mark==0xd9:
            need(i==len(data) and scans>0 and geometry==(1920,1080))
            return geometry
        # Reject APP1 EXIF/XMP and any other unverified app metadata.
        need(mark in (0xc0,0xc1,0xc2,0xc4,0xda,0xdb,0xdd,0xe0,0xee,0xfe))
        need(i+2<=len(data));n=int.from_bytes(data[i:i+2],'big')
        need(n>=2 and i+n<=len(data));segment=data[i+2:i+n];i+=n
        if mark==0xe0:need(segment.startswith(b'JFIF\0') and len(segment)>=14)
        if mark==0xee:need(segment.startswith(b'Adobe') and len(segment)==12)
        if mark in (0xc0,0xc1,0xc2):
            need(geometry is None and scans==0 and len(segment)>=6)
            components=segment[5];need(segment[0]==8 and components in (1,3) and len(segment)==6+3*components)
            h=int.from_bytes(segment[1:3],'big');w=int.from_bytes(segment[3:5],'big')
            need((w,h)==(1920,1080));geometry=(w,h)
        if mark==0xda:
            need(geometry is not None and len(segment)>=4 and segment[0] in (1,2,3)
                 and len(segment)==4+2*segment[0]);scans+=1;entropy=True
    raise ValueError('GORILLA_JPEG_REFUSED')


def first_seed(rows):
    initial=[r for r in rows if r.frame==1 and r.conf==1]
    need(initial and all(r.track_id>0 for r in initial) and len({r.track_id for r in initial})==len(initial))
    return min(initial,key=lambda r:r.track_id)

def box(row,origin):
    need(origin in ORIGINS and row.conf==1)
    offset=0 if origin=='zeroBased' else 1
    x,y,w,h=row.x-offset,row.y-offset,row.w,row.h
    need(x>=0 and y>=0 and w>0 and h>0 and x+w<=SOURCE_W and y+h<=SOURCE_H)
    return tuple(float(v/6) for v in (x,y,w,h))


def sample_refs(rows,target,origin):
    # Score labels only after both origins and both pinned trackers ran.
    by={r.frame:r for r in rows if r.track_id==target}
    need(len(by)==sum(r.track_id==target for r in rows))
    refs={};unavailable=[]
    for frame in FRAMES:
        r=by.get(frame)
        if r is None or r.conf!=1:unavailable.append(frame)
        else:refs[frame]=box(r,origin)
    return refs,unavailable


def track(source,pin,raw,seed,raw_pin):
    need(type(source) is bytes and len(source)<=32768 and sha(source)==pin
         and pin in (BASELINE_PIN,CANDIDATE_PIN))
    need(len(raw)==BYTES and sha(raw)==raw_pin)
    ns={'__name__':'_cut_studio_fixed_gorilla_tracker'}
    exec(compile(source,'<pinned tracker>','exec'),ns)
    need((ns['W'],ns['H'],ns['FPS'])==(144,96,6))
    calls=[]
    expected=['fixed-ffmpeg','-v','error','-nostdin','-protocol_whitelist','file','-f','mov',
              '-ss','0.0','-t','2.0','-i','fixed-sampled-jpeg-array','-an',
              '-vf','fps=6,scale=144:96:flags=area,format=gray','-frames:v','12','-f','rawvideo','-']
    def supplied(args,**kw):
        need(not calls and args==expected and kw=={'capture_output':True,'timeout':25})
        calls.append(True);return SimpleNamespace(returncode=0,stdout=raw,stderr=b'')
    ns['subprocess']=SimpleNamespace(run=supplied)
    x,y,w,h=seed
    try:
        keys=ns['track']('fixed-ffmpeg','fixed-sampled-jpeg-array',['-protocol_whitelist','file','-f','mov'],
                         0.,DURATION,(x+w/2)/VW,(y+h/2)/VH,max(.05,w/VW),max(.05,h/VH))
    except ns['TrackingFailure'] as fail:
        need(len(calls)==1 and type(fail.sample) is int and 0<=fail.sample<12
             and fail.reason in ('weakSeed','weakMatch','ambiguous'))
        return {'status':'refused','reason':fail.reason,'failedSample':fail.sample}
    except ValueError as error:
        need(len(calls)==1 and str(error)=='영상 가장자리에서는 자동 추적을 시작할 수 없어요.')
        return {'status':'refused','reason':'seedBoundary','failedSample':None}
    need(len(calls)==1 and type(keys) is list and len(keys)==12)
    normalized=[]
    for i,k in enumerate(keys):
        need(type(k) is dict and set(k)=={'t','x','y','ease'} and k['ease']=='linear'
             and all(type(k[a]) in (int,float) and math.isfinite(k[a]) and 0<=k[a]<=1 for a in ('t','x','y'))
             and abs(k['t']-i/12)<1e-12)
        normalized.append(tuple(round(k[a],8) for a in ('t','x','y')))
    return {'status':'keys','keys':normalized}


def score(result,seed,refs,unavailable):
    if result['status']=='refused':
        return {**result,'keyCount':0,'medianIoU':None,'maxCenterPx':None,
                'missFrames':list(refs),'unavailableFrames':unavailable,'labeledMetrics':[]}
    keys=result['keys'];need(len(keys)==12)
    _,_,w,h=seed;nw,nh=max(.05*VW,w),max(.05*VH,h)
    def overlap(cx,cy,ww,hh,ref):
        a,b,rw,rh=ref
        inter=max(0.,min(cx+ww/2,a+rw)-max(cx-ww/2,a))*max(0.,min(cy+hh/2,b+rh)-max(cy-hh/2,b))
        return inter/(ww*hh+rw*rh-inter)
    metrics=[];miss=[];seed_miss=[];native_miss=[]
    for i,frame in enumerate(FRAMES):
        if frame not in refs:continue
        t=i/12
        for a,b in zip(keys,keys[1:]):
            if t<=b[0]:
                k=max(0.,min(1.,(t-a[0])/(b[0]-a[0])))
                cx,cy=(a[1]+k*(b[1]-a[1]))*VW,(a[2]+k*(b[2]-a[2]))*VH
                break
        else:cx,cy=keys[-1][1]*VW,keys[-1][2]*VH
        ref=refs[frame];x,y,rw,rh=ref
        err=math.hypot(cx-x-rw/2,cy-y-rh/2)
        original=overlap(cx,cy,w,h,ref);native=overlap(cx,cy,nw,nh,ref)
        if original<.65 or err>10:seed_miss.append(frame)
        if native<.65 or err>10:native_miss.append(frame)
        if min(original,native)<.65 or err>10:miss.append(frame)
        metrics.append({'frame':frame,'seedIoU':original,'nativeIoU':native,'centerPx':err})
    need(metrics)
    return {'status':'partial' if miss or unavailable else 'diagnosticPass','keyCount':len(keys),
            'keysSha256':sha(json.dumps(keys,separators=(',',':')).encode()),
            'medianIoU':statistics.median(min(r['seedIoU'],r['nativeIoU']) for r in metrics),
            'maxCenterPx':max(r['centerPx'] for r in metrics),'missFrames':miss,
            'seedExtentMissFrames':seed_miss,'nativeExtentMissFrames':native_miss,
            'unavailableFrames':unavailable,'labeledMetrics':metrics}


def conservative(results):
    need(set(results)==set(ORIGINS))
    rows=list(results.values())
    refused=any(r['status']=='refused' for r in rows)
    miss=sorted(set().union(*(r['missFrames'] for r in rows)))
    unavailable=sorted(set().union(*(r['unavailableFrames'] for r in rows)))
    return {'status':'refused' if refused else ('partial' if miss or unavailable else 'diagnosticPass'),
            'minimumMedianIoU':None if refused else min(r['medianIoU'] for r in rows),
            'maximumCenterPx':None if refused else max(r['maxCenterPx'] for r in rows),
            'unionMissFrames':miss,'unionUnavailableFrames':unavailable,
            'occlusionEvaluated':False,'canonicalOriginVerified':False}


