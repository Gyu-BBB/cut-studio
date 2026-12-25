"""Explicit scoped data-only witness for public audio-copy loss prevention.

No HTTP listener, socket, worker, FFmpeg/FFprobe, SDK, plugin or host.
The actual native Handler operates on in-memory request/response streams.
Only privately authored silent WAVs and synthetic JSON registrations are used.
The process audit is a test assertion, not a replacement OS sandbox.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import wave
import zipfile

MODE='CUT_STUDIO_QA_AUDIO_COPY_INTERCHANGE_DATA_WITNESS'
SOURCE=Path(__file__).resolve().parents[1]
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
SPEC=('appleEq','appleHighpass','appleDynamics','fixedVst3Gain')
FRAMES=24000
RATE=48000
ROUTES={'/api/save','/api/relink','/api/project-migration/check','/api/project-migration/copy'}
ERROR='AUDIO_COPY_DATA_WITNESS_REFUSED'


def need(condition):
    if not condition:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def json_bytes(value):return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def silent(bits):
    need(bits in (16,24))
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setparams((2,bits//8,RATE,0,'NONE','not compressed'))
        w.writeframes(bytes(FRAMES*2*(bits//8)))
    return out.getvalue()


def registration(ident,bits,key=None):
    need(key is None or key in SPEC)
    value={'id':ident,'name':ident+'.wav','filename':ident+'.wav','url':'/media/'+ident,
           'type':'audio','width':0,'height':0,'duration':.5,'hasAudio':True,
           'appleEqPcmSource':{'frames':FRAMES,'bits':bits},'nativeWavSamples':FRAMES,
           'aafStereoSource':True,'aafStereoPcmSource':{'samples':FRAMES,'bits':bits}}
    if key:
        recipe={'sourceId':'source','frames':FRAMES}
        if key=='appleEq':recipe.update(recipeVersion=2,gainDb=6,centerHz=1000,bandwidthOctaves=.5,inputPcmSha256=sha(bytes(FRAMES*8)))
        elif key=='appleHighpass':recipe.update(recipeVersion=2,cutoffHz=120,inputPcmSha256=sha(bytes(FRAMES*8)))
        elif key=='appleDynamics':recipe.update(recipeVersion=1,thresholdDb=-25,inputPcmSha256=sha(bytes(FRAMES*8)))
        else:recipe.update(schema='cut-studio.fixed-vst3-gain-copy.v1',stateHex='4353473102000000',
                           inputPcmSha256=sha(bytes(FRAMES*4)),outputPcmSha256=sha(bytes(FRAMES*6)))
        value[key]=recipe
    return value


def draft(ident,assets,clip_asset):
    return {'id':ident,'version':1,'name':ident,'width':1280,'height':720,'fps':25,
            'tracks':[{'id':'audio','type':'audio','name':'Audio'}],
            'assets':[{'id':aid} for aid in assets],
            'clips':[{'id':'clip','kind':'audio','trackId':'audio','assetId':clip_asset,
                      'start':0,'sourceIn':.04,'duration':.2,'volume':1}]}


def boundary():
    f=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and f.isolated and f.no_site and f.dont_write_bytecode and not f.optimize
         and Path(sys.executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and SOURCE.parent==Path('/private/tmp') and SOURCE.name=='cut-au-copy-loss-181'
         and os.environ.get(MODE)=='1' and 'site' not in sys.modules
         and not any(k.startswith('CUT_STUDIO_') and k!=MODE for k in os.environ))


def audit_policy(root,source,prefix):
    denied=[]
    def audit(event,args):
        bad=(event.startswith(('socket.','subprocess.','ctypes.')) or event in
             ('os.exec','os.system','os.fork','os.forkpty','os.posix_spawn','os.spawn','pty.spawn'))
        if event=='open':
            name,_,flags=args
            if isinstance(name,int):
                # fdopen for the exact metadata descriptor; inherited stdio
                # not used as a data source by this witness.
                bad=name<3 or not stat.S_ISREG(os.fstat(name).st_mode)
            else:
                path=Path(os.fsdecode(name)).resolve(strict=False)
                own=path.is_relative_to(root)
                stdlib=path.is_relative_to(prefix/'lib') and 'site-packages' not in path.parts
                checkout=(path.parent==source and (path.suffix=='.py' or path.name=='VERSION')
                          or path.parent==source/'__pycache__' and path.suffix=='.pyc' and not path.exists())
                writing=bool(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
                bad=not own and (writing or not (stdlib or checkout))
        if bad:
            denied.append(event)
            raise RuntimeError(ERROR)
    return audit,denied


def call(server,route,value=None,*,get=False,revision=None):
    # Fixed route allowlist. No real socket/connection is created.
    need((get and route.startswith('/api/project/')) or (not get and route in ROUTES))
    body=b'' if get else json_bytes(value)
    need(len(body)<=128*1024)
    h=object.__new__(server.Handler)
    h.server=SimpleNamespace(server_port=18879)
    h.command='GET' if get else 'POST'
    h.path=route
    h.headers={'Host':'127.0.0.1:18879','X-Cut-Studio':'local','Content-Length':str(len(body))}
    if revision is not None:h.headers['X-Cut-Revision']=revision
    h.rfile=io.BytesIO(body);h.wfile=io.BytesIO()
    status=[]
    h.send_response=lambda code:status.append(code)
    h.send_header=lambda *_:None
    h.end_headers=lambda:None
    (server.Handler.do_GET if get else server.Handler.do_POST)(h)
    need(len(status)==1 and len(h.wfile.getvalue())<=256*1024)
    return status[0],json.loads(h.wfile.getvalue())


def inventory(root):
    # All paths are generated fixture-owned paths. No general disk scan.
    rows={}
    for directory in ('media','projects'):
        for p in (root/directory).iterdir():
            st=p.lstat()
            need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
                 and not st.st_mode&0o077 and 0<st.st_size<=256*1024)
            rows[directory+'/'+p.name]=sha(p.read_bytes())
    need(len(rows)<=40)
    return rows


def refused(thunk,message):
    try:thunk()
    except ValueError as exc:need(str(exc)==message)
    else:raise ValueError(ERROR)


def write_registration(root,record,bits):
    ident=record['id']
    (root/'media'/(ident+'.json')).write_bytes(json_bytes(record))
    (root/'media'/(ident+'.wav')).write_bytes(silent(bits))


def observe(server,root):
    import project_package
    import audio_copy_provenance as provenance
    need(server.DATA==root and server.MEDIA==root/'media' and server.PROJECTS==root/'projects')
    for name in ('media','projects','exports','recovery'):(root/name).mkdir(mode=0o700)
    for ident in ('source','replacement'):write_registration(root,registration(ident,16),16)
    for i,key in enumerate(SPEC):
        write_registration(root,registration('derived'+str(i),24,key),24)
    proof={'ordinaryPackageExact':False,'nativeSaveReopen':0,'zipRefusals':0,'exchangeRefusals':0,
           'sameRegistryMigrationExact':0,'alteredMigrationRefused':0,'missingDerivedRefused':0,
           'derivedReplacementRefused':0,'ordinaryRelinkUnchanged':False,'refusalsUnchanged':True,
           'fixtureOnly':True,'workerExecuted':False,'browserVerified':False,'hostVerified':False,
           'renderVerified':False,'mcpVerified':False}
    ordinary=draft('ordinary',['source'],'source')
    normalized=server.validate(ordinary)
    out=root/'ordinary.zip'
    project_package.export(out,normalized,server.read_asset,{'.wav'})
    with zipfile.ZipFile(out) as z:
        manifest=json.loads(z.read('manifest.json'))
        need(set(z.namelist())=={'manifest.json','media/000.wav'}
             and manifest['project']==normalized|{'assets':[{'id':'source'}]}
             and z.read('media/000.wav')==silent(16))
    proof['ordinaryPackageExact']=True
    for i,key in enumerate(SPEC):
        aid='derived'+str(i);raw=draft('fixture'+str(i),['source',aid],aid)
        real,path=server.read_asset(aid)
        need(path.read_bytes()==silent(24) and real==registration(aid,24,key))
        status,body=call(server,'/api/save',raw)
        need(status==200 and body['project']['assets'][1][key]==real[key])
        native=body['project']
        need(call(server,'/api/project/'+raw['id'],get=True)==(200,{'project':native}))
        proof['nativeSaveReopen']+=1
        message=provenance.VST3_DEPEND if key=='fixedVst3Gain' else provenance.APPLE_DEPEND
        before=inventory(root)
        for form in (raw,native):
            target=root/'refused.zip'
            refused(lambda:project_package.export(target,form,server.read_asset,{'.wav'}),message)
            need(not target.exists() and inventory(root)==before)
            proof['zipRefusals']+=1
            refused(lambda:server.exchange_project(form),message)
            need(inventory(root)==before);proof['exchangeRefusals']+=1
        status,report=call(server,'/api/project-migration/check',native)
        need(status==200 and report['canCopy'] is True)
        status,copied=call(server,'/api/project-migration/copy',native,revision=report['revision'])
        need(status==201 and copied['project']['id']!=native['id']
             and copied['project']==native|{'id':copied['project']['id']})
        need(call(server,'/api/project/'+copied['project']['id'],get=True)==(200,copied))
        proof['sameRegistryMigrationExact']+=1
        altered=json.loads(json_bytes(native));altered['assets'][1][key]['sourceId']='different'
        before=inventory(root)
        status,report=call(server,'/api/project-migration/check',altered)
        need(status==200 and report['canCopy'] is False)
        status,_=call(server,'/api/project-migration/copy',altered,revision=report['revision'])
        need(status==409 and inventory(root)==before)
        proof['alteredMigrationRefused']+=1
        # Write deliberately stripped saved metadata as a separate, owned
        # project fixture. Normal save would restore canonical metadata.
        stripped=json.loads(json_bytes(native));stripped['id']='missing'+str(i)
        del stripped['assets'][1][key]
        (root/'projects'/(stripped['id']+'.cutstudio.json')).write_bytes(json_bytes(stripped))
        held=root/'held.wav'
        path.rename(held)
        try:
            need(server.read_relink_asset_metadata(aid)==real)
            before=inventory(root)
            status,error=call(server,'/api/relink',{'id':stripped['id'],'mapping':{aid:'replacement'}})
            need(status==400 and error['error']==message and inventory(root)==before)
            proof['missingDerivedRefused']+=1
        finally:held.rename(path)
        plain=server.validate(draft('missing-source'+str(i),['source'],'source'))
        (root/'projects'/(plain['id']+'.cutstudio.json')).write_bytes(json_bytes(plain))
        original=root/'media/source.wav';original.rename(held)
        try:
            before=inventory(root)
            status,error=call(server,'/api/relink',{'id':plain['id'],'mapping':{'source':aid}})
            need(status==400 and error['error']==message and inventory(root)==before)
            proof['derivedReplacementRefused']+=1
            if i==0:
                status,answer=call(server,'/api/relink',{'id':plain['id'],'mapping':{'source':'replacement'}})
                need(status==200 and answer['project']['clips'][0]['assetId']=='replacement'
                     and inventory(root)==before)
                proof['ordinaryRelinkUnchanged']=True
        finally:held.rename(original)
    need(proof==EXPECTED)
    return proof


EXPECTED={'ordinaryPackageExact':True,'nativeSaveReopen':4,'zipRefusals':8,'exchangeRefusals':8,
          'sameRegistryMigrationExact':4,'alteredMigrationRefused':4,'missingDerivedRefused':4,
          'derivedReplacementRefused':4,'ordinaryRelinkUnchanged':True,'refusalsUnchanged':True,
          'fixtureOnly':True,'workerExecuted':False,'browserVerified':False,'hostVerified':False,
          'renderVerified':False,'mcpVerified':False}


def cleanup_owned(root,identity):
    # Absolute path operations only; no fd-relative open after audit.
    # Never follow a symlink or traverse a replacement directory identity.
    count=0
    need((root.lstat().st_dev,root.lstat().st_ino)==identity)
    def clean(path,depth):
        nonlocal count
        count+=1
        st=path.lstat()
        need(depth<=3 and count<=64 and st.st_uid==os.geteuid() and st.st_dev==identity[0])
        if stat.S_ISDIR(st.st_mode):
            need(not st.st_mode&0o077)
            for child in path.iterdir():clean(child,depth+1)
            path.rmdir()
        else:
            need(stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode))
            path.unlink()
    clean(root,0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-private-data-only-audio-interchange',action='store_true')
    args=parser.parse_args()
    need(args.approve_private_data_only_audio_interchange)
    boundary()
    os.umask(0o077)
    root=Path(tempfile.mkdtemp(prefix='cut-audio-copy-data-',dir='/private/tmp')).resolve()
    identity=(root.lstat().st_dev,root.lstat().st_ino)
    try:
        need(root.parent==Path('/private/tmp') and stat.S_IMODE(root.lstat().st_mode)==0o700)
        audit,denied=audit_policy(root,SOURCE,PREFIX)
        # Scope server global DATA before import; no user stores are accessed.
        os.environ['CUT_STUDIO_DATA']=str(root)
        sys.path.insert(0,str(SOURCE))
        sys.addaudithook(audit)
        import server
        proof=observe(server,root)
        need(not denied)
    finally:cleanup_owned(root,identity)
    need(not root.exists() and not denied)
    print(json.dumps({'proof':proof,'ownedScratchRemoved':True,'noProcessOrSocketAttempts':True},sort_keys=True))


if __name__=='__main__':main()
