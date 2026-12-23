"""Persistent artificial 3x1s 4K QA only; explicit invocations, never retry.
Fixed owner-private store, isolated native server each action. No path inputs.
"""
import argparse
import contextlib
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
import chunk_export_resource_guard as guard
import chunk_export_workbench_4k as workbench
from mask_extent_store import _dir,_read,decode

ROOT=Path('/private/tmp')/f'cut-studio-qa-4k-checkpoint-integrated-v1-{os.geteuid()}'
PROFILE=workbench.PROFILE_4K.name
JOBROOT=workbench.PROFILE_4K.root
PROJECT='qa-persistent-4k'
RECIPE='qa-persistent-4k-v1-three-1s-320x180-moving-hue-sine'
CAP=16*1024**2
FF='/opt/homebrew/bin/ffmpeg'
FP='/opt/homebrew/bin/ffprobe'

class Deferred(Exception):pass
def need(ok,code='QA_PERSISTENT_REFUSED'):
    if not ok:raise ValueError(code)

def sha(body):return hashlib.sha256(body).hexdigest()

def mark():
    return {'recipe':RECIPE,'profile':PROFILE,'harnessSha':sha(Path(__file__).read_bytes()),'state':'initializing'}

def write(fd,name,value,replace=False):
    workbench.write(fd,name,workbench.encoded(value),replace=replace)

@contextlib.contextmanager
def locked_root(create=False):
    if create:ROOT.mkdir(mode=0o700)
    fd=_dir(ROOT,True)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise ValueError('QA_PERSISTENT_BUSY') from None
        yield fd
    finally:os.close(fd)

def marker(fd,initializing=False):
    m=decode(_read(fd,'qa-owner.json',16384,True))
    need(type(m) is dict and m.get('recipe')==RECIPE and m.get('profile')==PROFILE
        and m.get('harnessSha')==sha(Path(__file__).read_bytes()))
    if initializing:need(m.get('state') in ('initializing','ready'))
    else:
        need(set(m)=={'recipe','profile','harnessSha','state','jobId','binding','revision','sources'}
            and m['state']=='ready' and workbench.matches(workbench.JOB,m['jobId'])
            and workbench.matches(workbench.SHA,m['binding']) and workbench.matches(workbench.SHA,m['revision'])
            and type(m['sources']) is list and len(m['sources'])==3)
    return m

def ensure_project(m):
    fd=_dir(ROOT/'projects',True)
    try:need(sha(_read(fd,PROJECT+'.cutstudio.json',2*1024**2,True))==m['revision'],'QA_PROJECT_CHANGED')
    finally:os.close(fd)
    fd=_dir(ROOT/'media',True)
    try:
        for row in m['sources']:
            need(type(row) is list and len(row)==3 and workbench.matches(workbench.ID,row[0])
                and all(workbench.matches(workbench.SHA,x) for x in row[1:]))
            aid,meta_hash,body_hash=row;raw=_read(fd,aid+'.json',65536,True);need(sha(raw)==meta_hash,'QA_SOURCE_CHANGED')
            meta=decode(raw);name=meta.get('filename')
            need(type(name) is str and Path(name).name==name and name==aid+'.mp4')
            need(sha(_read(fd,name,workbench.MAX_SOURCE,True))==body_hash,'QA_SOURCE_CHANGED')
    finally:os.close(fd)

def native_manifest(m):
    root=_dir(ROOT/JOBROOT,True)
    try:
        fd=workbench.job_fd(root,m['jobId'])
        try:
            token=workbench.CURRENT.set(workbench.PROFILE_4K)
            try:s=workbench.state_read(fd,m['jobId'],m['binding'])
            finally:workbench.CURRENT.reset(token)
            need(s['projectId']==PROJECT and s['revision']==m['revision'])
            for i,p in enumerate(s['parts']):
                b=_read(fd,f'part{i}.mp4',CAP,True)
                need(type(p) is dict and p.get('sha256')==sha(b) and p.get('size')==len(b),'QA_CHUNK_CHANGED')
            if s['final'] is not None:
                b=_read(fd,'output.mp4',CAP,True)
                need(s['final']=={'sha256':sha(b),'size':len(b)},'QA_FINAL_CHANGED')
            return s
        finally:os.close(fd)
    finally:os.close(root)

def emit_state(s,**extra):
    print(json.dumps({'profile':PROFILE,'committedSegments':len(s['parts']),
        'nativeFinalRecorded':s['final'] is not None,'manifestHashesChecked':True,
        'freshDecodeClaimed':False,**extra}),flush=True)

def quiet():
    # Gate before a native server is launched; route gates each large child too.
    with tempfile.TemporaryDirectory(prefix='qa-persistent-quiet-') as temp:
        sample=guard.sample(Path(temp));print(json.dumps({'startup':sample}),flush=True)
        try:guard.enforce(sample,True)
        except ValueError:raise Deferred() from None

class Native:
    def __init__(self):self.port=None;self.proc=None
    def __enter__(self):
        env={**os.environ,'CUT_STUDIO_DATA':str(ROOT),'CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT_4K':'1',
            'CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT':'0','CUT_STUDIO_QA_LOOPBACK_ONLY':'1','PYTHONDONTWRITEBYTECODE':'1'}
        self.log=tempfile.TemporaryFile()
        self.proc=subprocess.Popen(['/usr/bin/nice','-n','15',sys.executable,'-B',str(APP/'server.py'),'--port','0'],
            cwd=APP,env=env,stdout=subprocess.PIPE,stderr=self.log,stdin=subprocess.DEVNULL,start_new_session=True)
        try:
            reader=selectors.DefaultSelector();reader.register(self.proc.stdout,selectors.EVENT_READ)
            text=b'';end=time.monotonic()+15
            try:
                while time.monotonic()<end and self.proc.poll() is None:
                    if reader.select(.2):
                        text+=os.read(self.proc.stdout.fileno(),4096)
                        need(len(text)<=32768)
                        hit=re.search(rb'http://127\.0\.0\.1:(\d+)/',text)
                        if hit:
                            self.port=int(hit[1]);return self
                raise ValueError('QA_NATIVE_START_FAILED')
            finally:reader.close()
        except BaseException:self.__exit__(None,None,None);raise
    def __exit__(self,*_):
        if self.proc and self.proc.poll() is None:
            # This isolated process group contains only our server/children.
            with contextlib.suppress(ProcessLookupError):os.killpg(self.proc.pid,signal.SIGINT)
            try:self.proc.wait(5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):os.killpg(self.proc.pid,signal.SIGKILL)
                self.proc.wait()
        if self.proc and self.proc.stdout:self.proc.stdout.close()
        self.log.close()
    def request(self,route,value=None,*,upload=None):
        headers={'X-Cut-Studio':'local'}
        if upload is not None:
            headers.update({'Content-Type':'application/octet-stream','X-Filename':upload})
            body=value
        elif value is not None:
            headers['Content-Type']='application/json';body=workbench.encoded(value)
        else:body=None
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=300)
        try:
            c.request('POST' if body is not None else 'GET',route,body=body,headers=headers)
            r=c.getresponse();blob=r.read(CAP+1);need(len(blob)<=CAP)
            if r.status==409 and decode(blob).get('error')=='CHUNK_4K_RESOURCE_UNAVAILABLE':
                raise Deferred()
            need(200<=r.status<300,'QA_NATIVE_REFUSED')
            return blob if r.getheader('Content-Type','').startswith('video/mp4') else decode(blob)
        finally:c.close()
    def action(self,action,value):
        return self.request('/api/chunk-export-4k/'+action,value)

def command(args,timeout=30,cap=CAP):
    out=subprocess.run(['/usr/bin/nice','-n','15',*map(str,args)],capture_output=True,check=True,timeout=timeout).stdout
    need(len(out)<=cap)
    return out

def create(fd):
    write(fd,'qa-owner.json',mark())
    with Native() as native,tempfile.TemporaryDirectory(prefix='qa-persistent-sources-') as directory:
        assets=[]
        for i in range(3):
            path=Path(directory)/f'source{i}.mp4'
            command([FF,'-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=320x180:r=30',
                '-f','lavfi','-i',f'sine=frequency={250+100*i}:sample_rate=48000','-t','1',
                '-vf',f'hue=h={i*60}','-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',
                '-c:a','aac','-movflags','+faststart',path],timeout=10)
            assets.append(native.request('/api/assets',path.read_bytes(),upload=path.name)['asset'])
        doc={'id':PROJECT,'name':'QA synthetic three 4K cuts','version':1,'width':3840,'height':2160,'fps':30,
            'tracks':[{'id':'v','name':'Synthetic','type':'visual'}],'assets':assets,
            'clips':[{'id':f'c{i}','trackId':'v','assetId':a['id'],'kind':'video','start':i,'sourceIn':0,'duration':1}
                for i,a in enumerate(assets)]}
        saved=native.request('/api/save',doc)['project']
        need([(c['start'],c['duration'],c['sourceIn']) for c in saved['clips']]==[(i,1,0) for i in range(3)])
        plan=native.action('preflight',{'id':PROJECT})
        need(plan['profile']==PROFILE and plan['frames']==90 and plan['pixelIdentical'] is False)
        job=native.action('create',{'id':PROJECT,'revision':plan['revision'],'binding':plan['binding'],'approve':True})
        need(job['completedSegments']==0 and job['binding']==plan['binding'])
        m=mark()|{'state':'ready','jobId':job['jobId'],'binding':job['binding'],'revision':plan['revision'],'sources':[]}
        media=_dir(ROOT/'media',True)
        try:
            for a in assets:
                aid=a['id'];raw=_read(media,aid+'.json',65536,True);name=decode(raw)['filename']
                need(name==aid+'.mp4')
                m['sources'].append([aid,sha(raw),sha(_read(media,name,workbench.MAX_SOURCE,True))])
        finally:os.close(media)
        ensure_project(m);write(fd,'qa-owner.json',m,replace=True)
        emit_state(native_manifest(m),created=True)

def action_args(m):return {'jobId':m['jobId'],'binding':m['binding'],'approve':True}

def one_step(m):
    ensure_project(m);before=native_manifest(m)
    need(len(before['parts'])<3 and before['final'] is None,'QA_ALREADY_READY')
    quiet()
    try:
        with Native() as native:r=native.action('step',action_args(m))
    except Deferred:
        after=native_manifest(m);need(after==before,'QA_STATE_CHANGED_ON_DENIAL')
        emit_state(after,deferred=True,retryScheduled=False);raise
    after=native_manifest(m);need(len(after['parts'])==len(before['parts'])+1
        and after['parts'][:-1]==before['parts'] and r['completedSegments']==len(after['parts']))
    ensure_project(m);emit_state(after,stepVerified=True)

def receipt_status(fd,s):
    try:raw=_read(fd,'verified-receipt.json',16384,True)
    except FileNotFoundError:return False
    receipt=decode(raw)
    body=_read(fd,'verified-output.mp4',CAP,True)
    need(type(receipt) is dict and receipt.get('sha256')==sha(body)
        and receipt.get('size')==len(body) and receipt.get('frames')==90
        and s['final']=={'sha256':sha(body),'size':len(body)},'QA_RECEIPT_CHANGED')
    return True

def verify(m,fd):
    ensure_project(m);s=native_manifest(m);need(len(s['parts'])==3,'QA_NOT_READY')
    need(not receipt_status(fd,s),'QA_ALREADY_VERIFIED')
    quiet()
    try:
        with Native() as native:
            if s['final'] is None:
                result=native.action('finalize',action_args(m));need(result['downloadReady'] is True)
            # Never write final download until native certificates and an independent
            # lightweight packet/audio comparison pass. Internal route validates full
            # decoded 4K hashes across all three certified chunks; no second 4K encode.
            body=native.action('download',action_args(m));need(type(body) is bytes)
            s=native_manifest(m);need(s['final']=={'sha256':sha(body),'size':len(body)})
            with tempfile.TemporaryDirectory(prefix='qa-persistent-verify-',dir=ROOT) as directory:
                directory=Path(directory);out=directory/'checkpoint.mp4';out.write_bytes(body)
                proof=json.loads(command([FP,'-v','error','-select_streams','v','-show_streams','-show_packets',
                    '-show_entries','stream=width,height,codec_name,avg_frame_rate,time_base,nb_frames,color_space,color_range,color_transfer,color_primaries,chroma_location,sample_aspect_ratio:packet=pts,duration','-of','json',out]))
                v=proof['streams'][0];need((v['codec_name'],v['width'],v['height'],v['nb_frames'],v['time_base'],v['avg_frame_rate'])==
                    ('hevc',3840,2160,'90','1/15360','30/1'))
                need(sorted((x['pts'],x['duration']) for x in proof['packets'])==[(i*512,512) for i in range(90)])
                fields=('color_space','color_range','color_transfer','color_primaries','chroma_location','sample_aspect_ratio')
                need(all(v.get(k)==s['parts'][0]['cert']['stream'].get(k) for k in fields))
                # Use the original native audio mix at 720p; only PCM is compared,
                # never claim that separately encoded video pixels match.
                projects=_dir(ROOT/'projects',True)
                try:doc=decode(_read(projects,PROJECT+'.cutstudio.json',2*1024**2,True))
                finally:os.close(projects)
                job=native.request('/api/render',doc|{'width':1280,'height':720,'exportFormat':'hevc'})
                completed=None
                try:
                    for _ in range(120):
                        status=native.request('/api/render/'+job['id'])
                        if status['state']=='complete':completed=status;break
                        need(status['state'] in ('queued','rendering'),'QA_REFERENCE_FAILED')
                        time.sleep(.25)
                    need(completed is not None,'QA_REFERENCE_TIMEOUT')
                finally:
                    if completed is None:
                        with contextlib.suppress(Exception):native.request('/api/render-cancel',{'id':job['id']})
                name=completed['filename'];need(type(name) is str and Path(name).name==name)
                reference=ROOT/'exports'/name
                pcm=lambda path:command([FF,'-v','error','-nostdin','-i',path,'-vn','-ac','2','-ar','48000','-f','s16le','pipe:1'])
                a,b=pcm(out),pcm(reference);need(a==b and 144000<=len(a)//4<=145024,'QA_PCM_MISMATCH')
                ensure_project(m)
                try:previous=_read(fd,'verified-output.mp4',CAP,True)
                except FileNotFoundError:workbench.write(fd,'verified-output.mp4',body,replace=False)
                else:need(previous==body,'QA_VERIFIED_OUTPUT_CHANGED')
                write(fd,'verified-receipt.json',{'sha256':sha(body),'size':len(body),'frames':90,'PCMFrames':len(a)//4,
                    'packetPTSExact':True,'colorMatchesCertifiedChunks':True,'nativePCMExact':True,
                    'monolithicPixelIdentityClaimed':False})
                emit_state(s,verified=True,frames=90,decodedStereoPCMFrames=len(a)//4,packetPTSExact=True,
                    colorMatchesCertifiedChunks=True,nativePCMExact=True)
    except Deferred:
        emit_state(native_manifest(m),deferred=True,retryScheduled=False);raise

def discard(fd):
    m=marker(fd,initializing=True)
    if m['state']=='ready':
        with Native() as native:need(native.action('discard',action_args(m))['discarded'] is True)
    # Exact fixed store, marker and inode verified; Python's fd-safe recursive
    # removal does not follow symlinks. Never accept a supplied path.
    st=os.fstat(fd);current=ROOT.lstat()
    need((st.st_dev,st.st_ino)==(current.st_dev,current.st_ino))
    need(shutil.rmtree.avoids_symlink_attacks,'QA_SAFE_REMOVE_UNAVAILABLE')
    shutil.rmtree(ROOT)
    print(json.dumps({'discarded':True}),flush=True)

def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    for command_name in ('create','one-step','verify','status','discard'):
        group.add_argument('--'+command_name,action='store_const',dest='action',const=command_name)
    args=parser.parse_args();old=os.umask(0o077)
    try:
        with locked_root(create=args.action=='create') as fd:
            if args.action=='create':create(fd);return
            if args.action=='discard':discard(fd);return
            m=marker(fd)
            if args.action=='status':
                ensure_project(m);s=native_manifest(m);emit_state(s,verificationReceiptHashChecked=receipt_status(fd,s));return
            if args.action=='one-step':one_step(m);return
            if args.action=='verify':verify(m,fd);return
    except Deferred:raise SystemExit(75)
    finally:os.umask(old)

if __name__=='__main__':main()
