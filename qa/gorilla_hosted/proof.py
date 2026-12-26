"""Private disposable runner only; closed aggregate output and no media upload."""
import argparse, hashlib, http.client, io, json, os, platform, ssl, stat, sys, time
from pathlib import Path
import core as c
import mot9

HERE=Path(__file__).resolve().parent
GROUPS=tuple(c.CASES[i:i+2] for i in range(0,10,2))
ATTRIBUTION='GorillaWatch / Schall et al., Gorilla-SPAC-MoT, CC-BY-4.0, https://huggingface.co/datasets/gorilla-watch/Gorilla-SPAC-MoT'
WALL=480

def need(x):c.need(x)
def blob(b):return hashlib.sha1(f'blob {len(b)}'.encode()+b'\0'+b).hexdigest()
def verify(b,row):
    need(len(b)==row['size'] and (c.sha(b)==row['sha256'] if 'sha256' in row else blob(b)==row['gitBlob']))
    return c.sha(b)
def stamp(s):return (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def private_dir(p):
    s=p.lstat();need(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700)
    return (s.st_dev,s.st_ino)
def read(p,size,digest=None):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd);need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_size==size)
        with os.fdopen(fd,'rb',closefd=False) as r:b=r.read(size+1)
        need(len(b)==size and stamp(os.fstat(fd))==stamp(s)==stamp(p.lstat()) and (digest is None or c.sha(b)==digest))
        return b
    finally:os.close(fd)
def write(p,b):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb',closefd=False) as f:f.write(b);f.flush();os.fsync(fd)
    finally:os.close(fd)
def get(row,deadline,connection=http.client.HTTPSConnection):
    initial=c.SOURCE+'/resolve/'+c.REV+'/'+row['path'];url=initial
    for i in range(2):
        need(time.monotonic()<deadline)
        host,path=c.endpoint(url,initial if i==0 else None,row=row)
        con=connection(host,timeout=min(10,max(.1,deadline-time.monotonic())),context=ssl.create_default_context())
        try:
            con.request('GET',path,headers={'Accept-Encoding':'identity','User-Agent':'Cut-Studio-QA-fixture/1'})
            r=con.getresponse()
            if r.status in (301,302,303,307,308):
                need(i==0 and r.getheader('X-Linked-Size')==str(row['size']))
                url=r.getheader('Location');c.endpoint(url,row=row);continue
            need(r.status==200 and r.getheader('Content-Encoding','identity')=='identity')
            n=r.getheader('Content-Length');need(n is None or n==str(row['size']))
            remaining=row['size'];out=bytearray()
            while remaining:
                need(time.monotonic()<deadline);part=r.read1(min(remaining,256*1024));need(part and len(part)<=remaining)
                out.extend(part);remaining-=len(part)
            need(time.monotonic()<deadline and r.read(1)==b'');b=bytes(out);verify(b,row);return b
        finally:con.close()
    raise ValueError('redirect')

def case_receipt(path,case,rows,length):
    ident=private_dir(path);need(set(x.name for x in path.iterdir())=={n for n,_ in rows}|{'receipt.json'})
    p=path/'receipt.json';s=p.lstat();need(0<s.st_size<32768)
    body=read(p,s.st_size);d=json.loads(body,object_pairs_hook=c.unique)
    need(set(d)=={'case','manifest','revision','length','files'} and d['case']==case and d['manifest']==c.MANIFEST_SHA and d['revision']==c.REV and d['length']==length and len(d['files'])==14)
    data={}
    for (n,r),rec in zip(rows,d['files']):
        need(set(rec)=={'name','size','sha256','gitBlob'} and rec['name']==n and rec['size']==r['size'] and rec['gitBlob']==r['gitBlob'])
        b=read(path/n,r['size'],rec['sha256']);verify(b,r);data[n]=b
    need(private_dir(path)==ident and read(p,len(body),c.sha(body))==body)
    return data,c.sha(body)

def remove_case(path,rows):
    private_dir(path);allowed={n for n,_ in rows}|{'receipt.json'}
    for p in path.iterdir():
        need(p.name in allowed and stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink());p.unlink()
    path.rmdir()

def ingest(root,group,manifest):
    deadline=time.monotonic()+WALL;out=[]
    for case in group:
        length,rows=manifest[case];p=root/case;created=False
        try:
            need(time.monotonic()<deadline);p.mkdir(mode=0o700);created=True;records=[]
            for n,r in rows:
                b=get(r,deadline);write(p/n,b);records.append({'name':n,'size':len(b),'sha256':c.sha(b),'gitBlob':r['gitBlob']})
            body=json.dumps({'case':case,'manifest':c.MANIFEST_SHA,'revision':c.REV,'length':length,'files':records},sort_keys=True,separators=(',',':')).encode()
            write(p/'receipt.json',body);_,pin=case_receipt(p,case,rows,length)
            out.append({'case':case,'status':'admitted','receiptSha256':pin})
        except Exception:
            if created:remove_case(p,rows)
            out.append({'case':case,'status':'admissionRefused'})
    write(root/'admission.json',json.dumps(out,sort_keys=True,separators=(',',':')).encode())

def decode(data,Image):
    result=[]
    for n in c.FRAMES:
        b=data[f'{n:06d}.jpg'];c.jpeg_geometry(b)
        with Image.open(io.BytesIO(b),formats=['JPEG']) as im:
            need(im.format=='JPEG' and im.size==(1920,1080) and im.mode in ('L','RGB') and getattr(im,'n_frames',1)==1)
            im.load();raw=im.convert('L').resize((144,96),Image.Resampling.BOX,reducing_gap=None).tobytes();need(len(raw)==13824);result.append(raw)
    return b''.join(result),tuple(c.sha(b) for b in result)

def evaluate_case(data,length,case,Image,old,new):
    try:
        info=mot9.parse_seqinfo(data['seqinfo.ini'],case,length);need((info['width'],info['height'])==(1920,1080))
        rows=mot9.parse_mot9(data['gt.txt'],length);seed=c.first_seed(rows)
    except (ValueError,KeyError):return {'status':'annotationOrSeedRefused'}
    try:seeds={o:c.box(seed,o) for o in c.ORIGINS}
    except ValueError:return {'status':'originGeometryNotEvaluable'}
    try:
        raw,pins=decode(data,Image);need(len(raw)==c.BYTES and decode(data,Image)==(raw,pins));pin=c.sha(raw)
    except Exception:return {'status':'decodeRefused'}
    variants={name:{o:c.track(src,source_pin,raw,seeds[o],pin) for o in c.ORIGINS} for name,src,source_pin in [('baseline',old,c.BASELINE_PIN),('phase',new,c.CANDIDATE_PIN)]}
    try:refs={o:c.sample_refs(rows,seed.track_id,o) for o in c.ORIGINS}
    except ValueError:return {'status':'originGeometryNotEvaluable'}
    result={}
    for name,v in variants.items():
        scores={o:c.score(v[o],seeds[o],*refs[o]) for o in c.ORIGINS}
        # Do not output individual labeled metrics or native key hashes.
        summaries={o:{k:scores[o][k] for k in ('status','keyCount','medianIoU','maxCenterPx','missFrames','unavailableFrames')} for o in c.ORIGINS}
        result[name]={'hypotheses':summaries,'conservative':c.conservative(scores)}
    return {'status':'observed','rawSha256':pin,'frameSha256':pins,'comparison':result}

def evaluate(root,group,manifest):
    import PIL
    from PIL import Image,ImageFile,features
    need(PIL.__version__=='12.2.0' and features.check('jpg') and not ImageFile.LOAD_TRUNCATED_IMAGES and Image.MAX_IMAGE_PIXELS is not None)
    old=(HERE.parent.parent/'mask_tracking.py').read_bytes();new=(HERE/'phase.py').read_bytes();need(c.sha(old)==c.BASELINE_PIN and c.sha(new)==c.CANDIDATE_PIN)
    p=root/'admission.json';s=p.lstat();need(0<s.st_size<4096);admitted=json.loads(read(p,s.st_size),object_pairs_hook=c.unique)
    need([r['case'] for r in admitted]==list(group));out=[]
    for entry in admitted:
        case=entry['case'];length,rows=manifest[case];p=root/case
        if entry['status']!='admitted':need(entry=={'case':case,'status':'admissionRefused'} and not p.exists());out.append(entry);continue
        try:
            need(set(entry)=={'case','status','receiptSha256'});data,pin=case_receipt(p,case,rows,length);need(pin==entry['receiptSha256'])
            result=evaluate_case(data,length,case,Image,old,new);need(case_receipt(p,case,rows,length)==(data,pin));out.append({'case':case,'receiptSha256':pin,**result})
        except Exception:out.append({'case':case,'status':'evaluationRefused'})
    need(c.sha((HERE/'manifest.json').read_bytes())==c.MANIFEST_SHA and c.sha((HERE/'phase.py').read_bytes())==c.CANDIDATE_PIN and c.sha((HERE.parent.parent/'mask_tracking.py').read_bytes())==c.BASELINE_PIN)
    for case in group:
        p=root/case
        if p.exists():remove_case(p,manifest[case][1])
    (root/'admission.json').unlink();need(not list(root.iterdir()))
    print(json.dumps({'status':'sampledHostedDiagnostic','attribution':ATTRIBUTION,'revision':c.REV,'manifestSha256':c.MANIFEST_SHA,'decoder':'Pillow12.2.0-L-BOX','grid':[144,96],'comparisonScale':[320,180],'sourceFrames':c.FRAMES,'nominalFps':6,'cases':out,'nativeMac':False,'ffmpeg':False,'canonicalOrigin':False,'visibility':False,'occlusion':False,'nativeUI':False,'mcp':False,'continuousTracking':False,'fullMSK05':False},sort_keys=True),flush=True)

def main():
    try:
        a=argparse.ArgumentParser();a.add_argument('mode',choices=['ingest','evaluate']);a.add_argument('group',type=int,choices=range(5));args=a.parse_args()
        need(os.environ.get('CUT_GORILLA_HOSTED')=='1' and sys.version_info[:3]==(3,13,17) and platform.machine()=='arm64' and sys.platform=='darwin')
        root=Path.cwd();private_dir(root);manifest=c.parse_manifest((HERE/'manifest.json').read_bytes())
        if args.mode=='ingest':need(not list(root.iterdir()));ingest(root,GROUPS[args.group],manifest)
        else:evaluate(root,GROUPS[args.group],manifest)
        return 0
    except Exception:
        print(json.dumps({'status':'blocked','reason':'scopeOrProofRefused','cases':[{'case':case,'status':'notEvaluated'} for case in GROUPS[args.group]] if 'args' in locals() else []},sort_keys=True),flush=True);return 75
if __name__=='__main__':sys.exit(main())
