"""Bounded project-local reference subclips, separate native format v3."""
import hashlib,json,math,os,re,stat,subprocess,time,unicodedata
from pathlib import Path
import fcpxml_opacity as held
import clip_groups

VERSION=3
KEY='subclips'
ERROR='서브클립의 원본 또는 프레임 구간이 일치하지 않아요.'
UNSUPPORTED='서브클립 프로젝트는 이 작업에서 지원하지 않아요. 네이티브 프로젝트로 저장하세요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')
SOURCE=re.compile(r'[0-9a-f]{32}')
HEX=re.compile(r'[0-9a-f]{64}')
RATES=(24,25,30,50,60)
MAX_ROWS=64
ROOT={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin',KEY}
# Optional root fields of the feature modules, filled by studio_features.load().
EXTRA_ROOT=set()
BIND_FIELDS={'assetId','fps','sourceFrames','sourceSha256','metadataSha256'}
ROW_FIELDS=BIND_FIELDS|{'id','name','inFrame','outFrame'}

def need(ok):
    if not ok:raise ValueError(ERROR)

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()

def revision(p):
    return hashlib.sha256(canonical(p)).hexdigest()

def name_ok(s):
    return (type(s)is str and 1<=len(s)<=48 and len(s.encode('utf8','strict'))<=192 and s==s.strip()
            and s==unicodedata.normalize('NFC',s) and all(c.isprintable() for c in s))

def valid_binding(b,fps):
    need(type(b)is dict and set(b)==BIND_FIELDS and type(fps)is int and fps in RATES
         and type(b['fps'])is int and b['fps']==fps and type(b['assetId'])is str and SOURCE.fullmatch(b['assetId'])
         and type(b['sourceFrames'])is int and 1<=b['sourceFrames']<=1800*fps
         and all(type(b[k])is str and HEX.fullmatch(b[k]) for k in ('sourceSha256','metadataSha256')))
    return dict(b)

def normalize(rows,assets,fps):
    # Retain stale ranges for explicit review/removal; insertion requires a
    # new exact source proof. Never trim or retarget stored subclip metadata.
    need(type(rows)is list and len(rows)<=MAX_ROWS and type(fps)is int and fps in RATES)
    need(type(assets)is list and all(type(a)is dict and ID.fullmatch(a.get('id','')) for a in assets))
    by={a['id']:a for a in assets};need(len(by)==len(assets))
    out=[];seen=set();names=set()
    for row in rows:
        need(type(row)is dict and set(row)==ROW_FIELDS and type(row['id'])is str and ID.fullmatch(row['id'])
             and row['id'] not in seen and name_ok(row['name']) and row['name'].casefold() not in names)
        b=valid_binding({k:row[k] for k in BIND_FIELDS},fps)
        need(b['assetId'] in by and by[b['assetId']].get('type')=='video')
        a,z=row['inFrame'],row['outFrame']
        need(type(a)is int and type(z)is int and 0<=a<z<=b['sourceFrames'])
        out.append(dict(row));seen.add(row['id']);names.add(row['name'].casefold())
    # First native rollout supports one registered source, with independent ranges.
    need(len({r['assetId'] for r in out})<=1)
    return out

def insertion(row,binding,fps):
    valid_binding(binding,fps)
    need(type(row)is dict and {k:row[k] for k in BIND_FIELDS}==binding)
    normalize([row],[{'id':binding['assetId'],'type':'video'}],fps)
    return {'assetId':row['assetId'],'inFrame':row['inFrame'],'frameCount':row['outFrame']-row['inFrame']}

def raw_scope(p):
    need(type(p)is dict and type(p.get('version'))is int and p['version']==VERSION and set(p)<=ROOT|EXTRA_ROOT
         and type(p.get('fps'))is int and type(p.get(KEY))is list)
    clip_groups.raw_scope(p)

def source_proof(raw,media,ffprobe,validate):
    need(type(raw)is dict and set(raw)=={'assetId','fps'} and type(raw['assetId'])is str and SOURCE.fullmatch(raw['assetId'])
         and type(raw['fps'])is int and raw['fps'] in RATES)
    aid=raw['assetId'];fps=raw['fps']
    try:
        # Reuse the already bounded native silent CFR held-source verifier.
        # Registry closes with complete hash/recheck of metadata and source.
        with held.registry(media,[aid],ffprobe,validate,held.probe_opacity_fd) as (read,_,known,verify,paths):
            asset,path=read(aid)
            need(path.suffix.lower()=='.mp4' and asset.get('hasAudio') is False)
            info=verify(aid,fps,(asset['width'],asset['height']))
            v=info['streams'][0];need(v.get('codec_name')=='h264' and not v.get('side_data_list'))
            n=int(v['nb_frames'])
            _,fd=paths[path];st=os.fstat(fd)
            need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=64*1024**2)
            os.lseek(fd,0,os.SEEK_SET);h=hashlib.sha256();left=st.st_size;limit=time.monotonic()+2
            while left:
                need(time.monotonic()<limit)
                data=os.read(fd,min(1<<20,left));need(data);h.update(data);left-=len(data)
            need(not os.read(fd,1))
            result=valid_binding({'assetId':aid,'fps':fps,'sourceFrames':n,'sourceSha256':h.hexdigest(),
                                  'metadataSha256':revision(asset)},fps)
        return result
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        raise ValueError(ERROR) from None
